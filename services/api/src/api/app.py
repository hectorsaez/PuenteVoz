"""API HTTP: audio WAV del móvil → STT → orquestador → respuesta.

El audio y las transcripciones solo se procesan en memoria: no se guardan en
disco ni se escriben en los logs. Si se configura un token, todas las rutas
`/api/*` (salvo `/api/salud`) lo exigen como `Authorization: Bearer <token>`.
"""

from __future__ import annotations

import hmac
import re
import ipaddress
import threading
import time
from pathlib import Path
from typing import Annotated, Callable, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from .audio import guardar_audio_pruebas
from .depuracion import sensible

WEB = Path(__file__).parent / "web"
# Versión de la web servida (la «?v=» de app.js en index.html): va en cada respuesta como X-PuenteVoz-Web.
_VERSION = re.search(r"app\.js\?v=(\w+)", (WEB / "index.html").read_text(encoding="utf-8")) \
    if (WEB / "index.html").is_file() else None
VERSION_WEB = _VERSION[1] if _VERSION else None
PREGUNTA_INICIAL = "¿En qué puedo ayudarte?"


class CampoMunicipal(BaseModel):
    etiqueta: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    tipo: Literal["text", "email", "tel", "number", "date", "textarea", "select", "checkbox", "radio", "file"]


class FormularioMunicipal(BaseModel):
    apertura: UUID
    campos: list[Annotated[str, StringConstraints(max_length=100)] | CampoMunicipal] = Field(max_length=40)
    fallo: Literal["extension_no_disponible", "portal_sin_respuesta", "campos_no_verificados"] | None = None


class ReanudacionFormulario(BaseModel):
    extension_disponible: bool


class AvisoMunicipal(BaseModel):
    id: UUID
    texto: Annotated[str, StringConstraints(min_length=1, max_length=420)]
    boton: Annotated[str, StringConstraints(min_length=1, max_length=16)]


class BloqueoMunicipal(BaseModel):
    apertura: UUID
    bloqueo: Literal["identificacion", "verificacion", "condicion", "aviso"]
    aviso: AvisoMunicipal | None = None


class MensajeEscrito(BaseModel):
    """Lo que la persona escribe con el teclado en lugar de decirlo."""
    texto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    revision: int | None = Field(default=None, ge=0, le=10**12)


class EdicionBorrador(BaseModel):
    etiqueta: Annotated[str, StringConstraints(min_length=1, max_length=101)]
    valor: Annotated[str, StringConstraints(max_length=160)] = Field(repr=False)
    revision: int = Field(ge=0, le=10**12)


class _Almacen:
    """Sesiones en memoria con caducidad y bloqueo por sesión."""

    def __init__(self, gestor, ttl: float, maximo: int):
        self.gestor, self.ttl, self.maximo = gestor, ttl, maximo
        self._datos: dict[str, tuple[object, threading.Lock, list[float]]] = {}
        self._cerrojo = threading.Lock()

    def _purgar(self):
        limite = time.monotonic() - self.ttl
        for k in [k for k, (_, _, t) in self._datos.items() if t[0] < limite]:
            self._olvidar(self._datos.pop(k)[0])

    def crear(self):
        with self._cerrojo:
            self._purgar()
            if len(self._datos) >= self.maximo:
                raise HTTPException(503, "Demasiadas sesiones activas. Inténtalo más tarde.")
            s = self.gestor.crear_sesion()
            s.pregunta = PREGUNTA_INICIAL
            s.revision_dialogo = 0
            self._datos[s.id] = (s, threading.Lock(), [time.monotonic()])
            return s

    def obtener(self, sesion_id: str):
        with self._cerrojo:
            self._purgar()
            try:
                s, cerrojo, t = self._datos[sesion_id]
            except KeyError:
                raise HTTPException(404, "Sesión desconocida o caducada.") from None
            t[0] = time.monotonic()
            return s, cerrojo

    @staticmethod
    def _olvidar(s):
        """Borra los datos personales de la sesión antes de soltarla (si el gestor los recoge)."""
        olvidar = getattr(s, "olvidar_datos", None)
        if olvidar:
            olvidar()

    def borrar(self, sesion_id: str):
        with self._cerrojo:
            dato = self._datos.pop(sesion_id, None)
            if dato:
                self._olvidar(dato[0])


PREFIJO_CLON = "/clon-museos/"


def crear_app(transcriptor: Callable[[bytes], str], gestor, *, token: str | None = None,
              sintetizador: Callable[[str], bytes] | None = None,
              sintetizador_lento: Callable[[str], bytes] | None = None,
              max_bytes: int = 5 * 2**20, ttl: float = 1800, max_sesiones: int = 100,
              servir_web: bool = True, modo_privado: bool = False,
              redes_permitidas: list[str] | None = None, clon_museos: str | None = None) -> FastAPI:
    """`transcriptor` recibe los bytes de un WAV y devuelve el texto; `gestor` es un Orquestador.

    `sintetizador` (opcional) recibe un texto y devuelve los bytes de un WAV; sin él no hay voz.
    `modo_privado` impide que el navegador o un proxy guarden en caché las respuestas de la API.
    `redes_permitidas` (p. ej. ["192.168.18.0/24", "127.0.0.0/8"]) rechaza con 403 cualquier
    conexión que no venga de esas redes: sirve para abrir el puerto solo a la red local.
    `clon_museos` (URL en 127.0.0.1): las direcciones del clon que lleguen en `url_portal` (pasarela de pago,
    entrada en PDF) se cambian por enlaces de un solo uso del servidor, para abrirlas desde la tablet.
    """
    cerrojo_voz = threading.Lock()  # los motores TTS no son reentrantes
    almacen = _Almacen(gestor, ttl, max_sesiones)
    puente = None
    if clon_museos:
        from .puente_clon import PuenteClon
        puente = PuenteClon(clon_museos)

    def con_enlaces(respuesta: dict) -> dict:
        if puente is not None and respuesta.get("url_portal"):
            respuesta["url_portal"] = puente.reescribir(respuesta["url_portal"])
        entrada = respuesta.get("entrada")
        if entrada is not None:
            # «Mis entradas» del dispositivo baja el PDF por el mismo enlace de un solo uso: con la entrada
            # pagada (pasarela), el del justificante de esa compra; si no hay pago, el propio enlace.
            enlace = respuesta.get("url_portal") or ""
            if not enlace.startswith(PREFIJO_CLON):
                entrada["pdf"] = None
            elif entrada.get("estado") == "pendiente_pago" and entrada.get("localizador"):
                entrada["pdf"] = f"{enlace}/apps/tickets/descargar/{entrada['localizador']}.pdf"
            else:
                entrada["pdf"] = enlace
        return respuesta
    app = FastAPI(title="PuenteVoz", docs_url=None, redoc_url=None, openapi_url=None)

    if redes_permitidas:
        redes = [ipaddress.ip_network(r.strip(), strict=False) for r in redes_permitidas if r.strip()]

        def permitida(host: str | None) -> bool:
            try:
                ip = ipaddress.ip_address(host or "")
            except ValueError:
                return False
            if ip.version == 6 and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            return any(ip in red for red in redes)

        @app.middleware("http")
        async def solo_red_local(request: Request, call_next):
            if not permitida(request.client.host if request.client else None):
                return Response("Acceso permitido solo desde la red local.", status_code=403,
                                media_type="text/plain; charset=utf-8")
            return await call_next(request)

    @app.middleware("http")
    async def revalidar_web(request: Request, call_next):
        # La carcasa de la web (index, app.js, estilos) sin Cache-Control la guardaba el navegador horas por su
        # cuenta y, tras actualizar el servidor, seguía con el app.js viejo (21/12/2026: no salía el enlace de
        # pago). «no-cache» = se puede guardar, pero se comprueba siempre con el servidor (ETag) antes de usarla.
        respuesta = await call_next(request)
        if request.method == "GET" and not request.url.path.startswith("/api/") \
                and "cache-control" not in respuesta.headers:
            respuesta.headers["Cache-Control"] = "no-cache"
        if VERSION_WEB:  # la web abierta compara y, si es más vieja, se recarga al empezar otra conversación
            respuesta.headers["X-PuenteVoz-Web"] = VERSION_WEB
        return respuesta

    if modo_privado:
        @app.middleware("http")
        async def sin_cache(request: Request, call_next):
            respuesta = await call_next(request)
            if request.url.path.startswith("/api/"):
                respuesta.headers["Cache-Control"] = "no-store"
            return respuesta

    def autorizar(request: Request):
        if token is None:
            return
        cabecera = request.headers.get("authorization", "")
        esquema, _, valor = cabecera.partition(" ")
        if esquema.lower() != "bearer" or not hmac.compare_digest(valor.encode(), token.encode()):
            raise HTTPException(401, "Token ausente o incorrecto.")

    @app.get("/api/salud")
    def salud():
        return {"ok": True, "autenticacion": token is not None, "voz": sintetizador is not None,
                "modo_privado": modo_privado}

    @app.post("/api/sesiones", dependencies=[Depends(autorizar)])
    def crear_sesion():
        s = almacen.crear()
        return {"sesion_id": s.id, "pregunta": s.pregunta}

    @app.delete("/api/sesiones/{sesion_id}", dependencies=[Depends(autorizar)], status_code=204)
    def borrar_sesion(sesion_id: str):
        almacen.borrar(sesion_id)

    @app.post("/api/sesiones/{sesion_id}/formulario-municipal", dependencies=[Depends(autorizar)])
    def formulario_municipal(sesion_id: str, formulario: FormularioMunicipal, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        with cerrojo:
            campos = tuple(c if isinstance(c, str) else (c.etiqueta, c.tipo) for c in formulario.campos)
            respuesta = gestor.recibir_formulario_municipal(s, str(formulario.apertura), campos, formulario.fallo)
            if respuesta is None:
                raise HTTPException(409, "La apertura del formulario ya no está activa.")
            s.revision_dialogo += 1
            response.headers["Cache-Control"] = "no-store"
            return {**respuesta.como_dict(), "revision": s.revision_dialogo}

    @app.post("/api/sesiones/{sesion_id}/bloqueo-municipal", dependencies=[Depends(autorizar)])
    def bloqueo_municipal(sesion_id: str, aviso: BloqueoMunicipal, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        with cerrojo:
            dato = aviso.aviso
            copia = (str(dato.id), dato.texto, dato.boton) if dato else None
            respuesta = gestor.informar_bloqueo_municipal(s, str(aviso.apertura), aviso.bloqueo, copia)
            if respuesta is None:
                raise HTTPException(409, "La apertura del formulario ya no está activa.")
            s.revision_dialogo += 1
            response.headers["Cache-Control"] = "no-store"
            return {**respuesta.como_dict(), "revision": s.revision_dialogo}

    @app.post("/api/sesiones/{sesion_id}/reanudar-formulario", dependencies=[Depends(autorizar)])
    def reanudar_formulario(sesion_id: str, peticion: ReanudacionFormulario, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        with cerrojo:
            respuesta = gestor.reanudar_formulario(s, peticion.extension_disponible)
            if respuesta is None:
                raise HTTPException(409, "No hay un formulario pendiente por falta de extensión.")
            s.revision_dialogo += 1
            response.headers["Cache-Control"] = "no-store"
            return {**respuesta.como_dict(), "revision": s.revision_dialogo}

    # Solo se sintetiza la última respuesta de la sesión: el cliente no puede pedir texto arbitrario.
    @app.get("/api/sesiones/{sesion_id}/voz", dependencies=[Depends(autorizar)])
    def voz(sesion_id: str):
        if sintetizador is None:
            raise HTTPException(501, "Este servidor no tiene voz activada.")
        s, cerrojo = almacen.obtener(sesion_id)
        with cerrojo:
            texto = s.texto_voz or s.pregunta
            sintetizar = sintetizador_lento if s.voz_lenta and sintetizador_lento else sintetizador
        with cerrojo_voz:
            try:
                wav = sintetizar(texto)
            except ValueError as e:
                raise HTTPException(422, f"No he podido sintetizar la respuesta: {e}") from None
        return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    async def leer_audio(request: Request) -> bytes:
        declarado = request.headers.get("content-length")
        if declarado and declarado.isdigit() and int(declarado) > max_bytes:
            raise HTTPException(413, "El audio es demasiado largo.")
        cuerpo = bytearray()
        async for trozo in request.stream():
            cuerpo += trozo
            if len(cuerpo) > max_bytes:
                raise HTTPException(413, "El audio es demasiado largo.")
        if not cuerpo:
            raise HTTPException(400, "No se ha recibido audio.")
        return bytes(cuerpo)

    def transcribir(audio: bytes) -> str:
        try:
            return transcriptor(audio)
        except ValueError as e:
            raise HTTPException(422, f"No he podido usar ese audio: {e}") from None

    # La inferencia se ejecuta en un hilo para que no bloquee el servidor.
    @app.post("/api/sesiones/{sesion_id}/audio", dependencies=[Depends(autorizar)])
    async def enviar_audio(sesion_id: str, request: Request, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        audio = await leer_audio(request)
        from starlette.concurrency import run_in_threadpool

        cabecera_revision = request.headers.get("x-puentevoz-revision")
        revision = (None if cabecera_revision is None else
                    int(cabecera_revision) if cabecera_revision.isascii() and cabecera_revision.isdigit()
                    and len(cabecera_revision) <= 12 else -1)

        def procesar():
            with cerrojo:
                sensible.set(bool(getattr(s, "recogiendo_datos", False)))  # el registro no debe ver datos personales
                texto = transcribir(audio)
                respuesta = (gestor.procesar(s, texto) if revision is None else
                             gestor.procesar(s, texto, revision_vista=revision))
                s.revision_dialogo += 1
                return texto, con_enlaces({**respuesta.como_dict(), "revision": s.revision_dialogo})

        texto, respuesta = await run_in_threadpool(procesar)
        response.headers["Cache-Control"] = "no-store"
        return {"transcripcion": texto, "respuesta": respuesta}

    # El orquestador distingue el teclado del dictado al validar identificadores.
    @app.post("/api/sesiones/{sesion_id}/texto", dependencies=[Depends(autorizar)])
    def enviar_texto(sesion_id: str, mensaje: MensajeEscrito, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        texto = " ".join(mensaje.texto.split())  # sin saltos de línea ni espacios repetidos
        with cerrojo:
            sensible.set(bool(getattr(s, "recogiendo_datos", False)))  # el registro no debe ver datos personales
            respuesta = gestor.procesar(s, texto, revision_vista=mensaje.revision, escrito=True)
            s.revision_dialogo += 1
            resultado = con_enlaces({**respuesta.como_dict(), "revision": s.revision_dialogo})
        response.headers["Cache-Control"] = "no-store"
        return {"transcripcion": texto, "respuesta": resultado}

    if puente is not None:
        # Sin token de la API a propósito: lo abre el navegador al pulsar el enlace. El código de un solo
        # uso (aleatorio, 30 minutos) solo da esa página del clon y su hoja de estilos.
        @app.get(PREFIJO_CLON + "{codigo}")
        @app.get(PREFIJO_CLON + "{codigo}/{resto:path}")
        def pagina_clon(codigo: str, resto: str = ""):
            estado, cuerpo, cabeceras = puente.pedir(codigo, resto)
            return Response(cuerpo, status_code=estado, headers=cabeceras)

        # Solo el botón «Pagar» de la pasarela simulada: no lleva datos (la tarjeta nunca se envía).
        @app.post(PREFIJO_CLON + "{codigo}/{resto:path}")
        def pagar_clon(codigo: str, resto: str):
            estado, cuerpo, cabeceras = puente.pedir(codigo, resto, "POST")
            return Response(cuerpo, status_code=estado, headers=cabeceras)

    # Pasarela de pago de la web real de museos (resolver_pagina/pasarela.py): sin token de la API a propósito,
    # porque la abre el navegador al pulsar el enlace; el código aleatorio de un solo uso (30 minutos) hace de
    # llave y solo da esa página, que envía al banco el pedido que preparó la web del museo.
    @app.get("/pasarela-museos/{codigo}")
    def pasarela_museos(codigo: str):
        from resolver_pagina.pasarela import obtener, pagina_envio
        envio = obtener(codigo) if re.fullmatch(r"[\w-]{20,64}", codigo) else None
        if envio is None:
            return Response("Este enlace de pago ha caducado. Vuelve a PuenteVoz y pide la entrada otra vez.",
                            status_code=404, media_type="text/plain; charset=utf-8")
        return Response(pagina_envio(envio), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def comprobar_casilla(s, etiqueta: str, revision: int) -> None:
        if revision != s.revision_dialogo or etiqueta not in gestor.campos_editables(s):
            raise HTTPException(409, "El formulario cambió. Vuelve a abrir la casilla.", headers={"Cache-Control": "no-store"})

    @app.post("/api/sesiones/{sesion_id}/borrador/dictado", dependencies=[Depends(autorizar)])
    async def dictar_campo(sesion_id: str, request: Request, response: Response,
                          etiqueta: Annotated[str, Query(min_length=1, max_length=101)],
                          revision: Annotated[int, Query(ge=0, le=10**12)]):
        s, cerrojo = almacen.obtener(sesion_id)
        audio = await leer_audio(request)
        from starlette.concurrency import run_in_threadpool

        def previsualizar():
            with cerrojo:
                comprobar_casilla(s, etiqueta, revision)
                marca = sensible.set(True)
                marca_audio = guardar_audio_pruebas.set(False)
                try:
                    texto = " ".join(transcribir(audio).split())
                    if not texto:
                        raise ValueError("No he oído el dato. Vuelve a dictarlo o escríbelo.")
                    return str(gestor.leer_casilla(s, etiqueta, texto, escrito=False))
                except ValueError as error:
                    raise HTTPException(422, str(error), headers={"Cache-Control": "no-store"}) from None
                finally:
                    guardar_audio_pruebas.reset(marca_audio)
                    sensible.reset(marca)

        valor = await run_in_threadpool(previsualizar)
        response.headers["Cache-Control"] = "no-store"
        return {"valor": valor}

    @app.put("/api/sesiones/{sesion_id}/borrador/campo", dependencies=[Depends(autorizar)])
    def editar_campo(sesion_id: str, edicion: EdicionBorrador, response: Response):
        s, cerrojo = almacen.obtener(sesion_id)
        with cerrojo:
            comprobar_casilla(s, edicion.etiqueta, edicion.revision)
            marca = sensible.set(True)
            try:
                respuesta = gestor.editar_campo(s, edicion.etiqueta, " ".join(edicion.valor.split()))
            except ValueError as error:
                raise HTTPException(422, str(error), headers={"Cache-Control": "no-store"}) from None
            finally:
                sensible.reset(marca)
            s.revision_dialogo += 1
            response.headers["Cache-Control"] = "no-store"
            return {**respuesta.como_dict(), "revision": s.revision_dialogo}

    if servir_web:
        app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
