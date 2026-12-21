"""Inscripción en el portal municipal desde el navegador del servidor (Playwright).

PuenteVoz abre la ficha, lee el formulario, lo rellena con los datos dictados y lo envía, para que
la persona no tenga que tocar el portal. Reglas:

- Cada conversación tiene su propio contexto de navegador, efímero (sin disco) y cerrado al terminar.
- Solo se habla con el origen del portal (www.valencia.es); todo lo demás se bloquea.
- Ninguna acción con efecto se hace sola: abrir la ficha (puede reservar plaza), cerrar un aviso,
  marcar declaraciones y enviar los decide el diálogo tras un «sí» literal de la persona.
- Captcha, contraseña o controles desconocidos: se para y se informa; nunca se intenta saltar.

Con `portal_simulado` las páginas del portal se sirven desde disco (datasets/portal_simulado) y no
sale ninguna petición a internet: así se desarrolla y se prueba sin crear inscripciones reales.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parents[4]
PORTAL_JS = RAIZ / "services/api/extension-municipal/portal.js"
SERVIDOR_JS = Path(__file__).with_name("portal_servidor.js")
NAVEGADORES = RAIZ / "models/playwright"
ORIGEN_PORTAL = "https://www.valencia.es"
LISTADO = ORIGEN_PORTAL + "/apuntate-online/actividades.xhtml"
ORIGEN_MUSEOS = "https://museosvalencia.omesa.es"  # venta de entradas de museos (solo con museos_real)


@dataclass(frozen=True)
class Control:
    indice: int
    etiqueta: str
    tipo: str  # "texto", "lista" o "casilla"
    obligatorio: bool
    opciones: tuple[str, ...] = ()


@dataclass(frozen=True)
class EstadoPortal:
    """Lo que hay en pantalla. `fase` resume el paso: ficha_no_encontrada, aviso, bloqueo,
    sin_plazas, formulario, enviada, rechazada, pago o error. «pago»: la página pide datos de tarjeta;
    ahí PuenteVoz se detiene y la persona sigue por su cuenta."""
    fase: str
    campos: tuple[tuple[str, str], ...] = ()
    controles: tuple[Control, ...] = ()
    bloqueo: str | None = None
    aviso_texto: str | None = None
    aviso_boton: str | None = None
    localizador: str | None = None
    errores: tuple[str, ...] = ()
    se_puede_enviar: bool = False
    invalidos: tuple[int, ...] = ()  # controles cuyo valor no acepta el propio formulario
    url: str | None = None  # pasarela de pago o justificante, para que la persona siga desde ahí
    libres: tuple[tuple[str, int], ...] = ()  # compra de entradas: (hora, plazas libres)

    @property
    def declaraciones(self) -> tuple[Control, ...]:
        return tuple(c for c in self.controles if c.tipo == "casilla")


def _script() -> str:
    return SERVIDOR_JS.read_text(encoding="utf-8").replace("/*PORTAL_JS*/", PORTAL_JS.read_text(encoding="utf-8"))


def _campos_dictables(campos) -> tuple[tuple[str, str], ...]:
    """(etiqueta, tipo) de cada campo leído por portal.js. Las casillas (declaraciones, condiciones) se
    preguntan aparte, una a una, así que no van con los datos que se dictan."""
    pares = []
    for c in campos:
        etiqueta, tipo = (c["etiqueta"], c["tipo"]) if isinstance(c, dict) else (c, "") if isinstance(c, str) else c
        if tipo not in {"checkbox", "radio", "file"}:
            pares.append((etiqueta, tipo))
    return tuple(pares)


class NavegadorMunicipal:
    """Dueño del navegador. Todas las llamadas a Playwright pasan por un único hilo."""

    def __init__(self, *, portal_simulado: Path | None = None, espera: float = 15.0,
                 cualquier_actividad: bool = False, clon_museos: str | None = None, museos_real: bool = False,
                 inscripcion_municipal: bool = True):
        self.portal_simulado = Path(portal_simulado) if portal_simulado else None
        # False: el navegador solo compra entradas de museos; las fichas municipales se abren en el
        # navegador de la persona (PUENTEVOZ_INSCRIPCION=no con la web real o el clon de museos).
        self.inscripcion_municipal = inscripcion_municipal
        # Compra de entradas: contra el clon local (scripts/clon_museos.py) o, solo si se pide a propósito
        # (`museos_real`), contra la web real de entradas de museos. Nunca las dos a la vez.
        self.origen_clon = None
        self.origen_museos_real = None
        if clon_museos and museos_real:
            raise ValueError("O el clon de museos o la web real, no las dos.")
        if clon_museos:
            u = urlparse(clon_museos)
            if u.hostname not in ("127.0.0.1", "localhost"):
                raise ValueError("El clon de museos tiene que estar en este equipo (127.0.0.1).")
            self.origen_clon = f"{u.scheme}://{u.netloc}"
        if museos_real:
            self.origen_museos_real = ORIGEN_MUSEOS
        # Solo con el portal simulado: añade la actividad pedida al listado de pruebas, para
        # recorrer la inscripción por voz en la tablet con cualquier actividad del catálogo.
        self.cualquier_actividad = cualquier_actividad
        self.espera = espera
        self._hilo = ThreadPoolExecutor(max_workers=1, thread_name_prefix="navegador-municipal")
        self._pw = self._navegador = None
        self._script = _script()
        # Lo que el portal simulado ha recibido (solo pruebas; en el real no se guarda nada).
        self.envios_simulados: list[dict] = []
        self.reservas_simuladas: list[str] = []

    # --- hilo propio -------------------------------------------------------------------
    def _en_hilo(self, funcion, *args, timeout: float | None = 60):
        return self._hilo.submit(funcion, *args).result(timeout=timeout)

    def _arrancar(self):
        if self._navegador is None:
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._navegador = self._pw.chromium.launch()
        return self._navegador

    def disponible(self) -> bool:
        try:
            self._en_hilo(self._arrancar, timeout=60)
            return True
        except Exception:
            return False

    def cerrar(self):
        def _cerrar():
            if self._navegador is not None:
                self._navegador.close()
                self._pw.stop()
                self._navegador = self._pw = None
        try:
            self._en_hilo(_cerrar, timeout=30)
        finally:
            self._hilo.shutdown(wait=False)

    # --- sesiones ------------------------------------------------------------------------
    @property
    def compra_entradas(self) -> bool:
        """Se compran entradas contra el clon local o, si se arrancó así a propósito, contra la web real."""
        return self.origen_clon is not None or self.origen_museos_real is not None

    def abrir_entradas(self, url_tramite: str, nombre: str):
        """Abre la página de compra (en el clon, la misma ruta que en la web real). No compra nada."""
        if not self.compra_entradas:
            raise RuntimeError("Sin clon de museos ni web real activada no se abre ninguna compra.")
        from .entradas import SesionEntradas
        u = urlparse(url_tramite)
        ruta = u.path + (f"?{u.query}" if u.query else "")
        if self.origen_clon is not None:
            sesion = SesionEntradas(self, nombre, self.origen_clon + ruta, self.origen_clon)
        else:
            if f"{u.scheme}://{u.netloc}" != ORIGEN_MUSEOS or not u.path.startswith("/apps/tickets/"):
                raise ValueError("Esa dirección no es una compra de la web de entradas de museos.")
            sesion = SesionEntradas(self, nombre, ORIGEN_MUSEOS + ruta, ORIGEN_MUSEOS)
        sesion._ejecutar(sesion._abrir)
        return sesion

    def abrir(self, nombre: str, centro: str | None) -> "SesionPortal":
        """Abre la ficha de la actividad en un contexto nuevo. Puede reservar plaza: solo tras el «sí»."""
        sesion = SesionPortal(self, nombre, centro)
        sesion._ejecutar(sesion._abrir)
        return sesion

    def _servir_simulado(self, ruta, sesion: "SesionPortal"):
        req = ruta.request
        camino = urlparse(req.url).path
        if req.method == "POST" and camino == "/apuntate-online/reservar":
            self.reservas_simuladas.append(req.post_data or "")
            return ruta.fulfill(status=200, body="ok")
        if req.method == "POST" and camino == "/apuntate-online/registrar":
            self.envios_simulados.append(json.loads(req.post_data or "{}"))
            return ruta.fulfill(status=200, body=f"PV-{len(self.envios_simulados):04d}")
        pagina = {"/apuntate-online/actividades.xhtml": "actividades.html",
                  "/apuntate-online/solicitud.xhtml": "solicitud.html"}.get(camino)
        if req.method == "GET" and pagina:
            html = (self.portal_simulado / pagina).read_text(encoding="utf-8")
            if self.cualquier_actividad:
                extra = json.dumps({"nombre": sesion.nombre, "centro": sesion.centro or ""}).replace("</", "<\\/")
                html = html.replace("<head>", f"<head><script>window.CURSO_EXTRA = {extra};</script>", 1)
            return ruta.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
        return ruta.fulfill(status=404, body="")


class SesionPortal:
    """Un intento de inscripción de una conversación. No guarda datos personales: los recibe al
    rellenar y quedan solo en la página, que se destruye al cerrar."""

    def __init__(self, navegador: NavegadorMunicipal, nombre: str, centro: str | None):
        self.navegador, self.nombre, self.centro = navegador, nombre, centro
        self.id = str(uuid.uuid4())
        self.estado = EstadoPortal("error")
        # El último formulario leído: sigue en la página tras un rechazo, para corregir y reenviar.
        self.formulario: EstadoPortal | None = None
        self._contexto = self._pagina = None
        self._enviando = False
        self._cerrada = False

    # Todo lo que empieza por _ corre en el hilo del navegador.
    def _evaluar(self, accion: str, **extra):
        return self._pagina.evaluate(self.navegador._script, {"accion": accion, "nombre": self.nombre,
                                                              "centro": self.centro, **extra})

    def _filtrar(self, ruta):
        req = ruta.request
        if urlparse(req.url).scheme + "://" + (urlparse(req.url).hostname or "") != ORIGEN_PORTAL:
            return ruta.abort()
        if req.resource_type in {"image", "media", "font"}:
            return ruta.abort()
        if self.navegador.portal_simulado is not None:
            return self.navegador._servir_simulado(ruta, self)
        return ruta.continue_()

    def _abrir(self) -> EstadoPortal:
        nav = self.navegador._arrancar()
        self._contexto = nav.new_context(service_workers="block", accept_downloads=False, locale="es-ES")
        self._contexto.route("**/*", self._filtrar)
        self._pagina = self._contexto.new_page()
        # Ventanas emergentes: fuera. La inscripción sigue en una sola página.
        self._contexto.on("page", lambda p: p.close() if p is not self._pagina else None)
        self._pagina.set_default_timeout(8000)
        self._pagina.goto(LISTADO + "?programa=4", wait_until="domcontentloaded", timeout=20000)
        return self._esperar_formulario(pulsar=True)

    def _esperar_formulario(self, *, pulsar: bool) -> EstadoPortal:
        limite = time.monotonic() + self.navegador.espera
        pulsada = not pulsar
        seguido = False
        while time.monotonic() < limite:
            try:
                e = self._evaluar("estado")
            except Exception:  # navegación en curso
                self._pagina.wait_for_timeout(300)
                continue
            if e.get("pago"):
                return EstadoPortal("pago")
            if e["campos"]:
                return self._leer_formulario(e)
            if e["bloqueo"]:
                b = e["bloqueo"]
                if b["bloqueo"] in {"identificacion", "verificacion"}:
                    return EstadoPortal("bloqueo", bloqueo=b["bloqueo"])
                if e["sinPlazas"]:
                    return EstadoPortal("sin_plazas")
                return EstadoPortal("aviso", bloqueo=b["bloqueo"], aviso_texto=b["texto"], aviso_boton=b["boton"])
            if e["sinPlazas"]:
                return EstadoPortal("sin_plazas")
            if not pulsada:
                if e["fichas"] > 1:
                    return EstadoPortal("ficha_no_encontrada")
                if e["fichas"] == 1 and self._evaluar("pulsar_ficha"):
                    pulsada = True
            elif e["enlace"] and not seguido:
                seguido = True
                self._pagina.goto(e["enlace"], wait_until="domcontentloaded", timeout=20000)
                continue
            self._pagina.wait_for_timeout(300)
        return EstadoPortal("ficha_no_encontrada" if not pulsada else "error")

    def _leer_formulario(self, e) -> EstadoPortal:
        marcado = self._evaluar("marcar")
        if not marcado:
            return EstadoPortal("error")
        controles = tuple(Control(i, c["etiqueta"], c["tipo"], bool(c["obligatorio"]), tuple(c["opciones"]))
                          for i, c in enumerate(marcado["controles"]))
        self.formulario = EstadoPortal("formulario", campos=_campos_dictables(e["campos"]), controles=controles,
                                       se_puede_enviar=bool(marcado["envio"]) and not marcado["raros"])
        return self.formulario

    def _cerrar_aviso(self, texto: str, boton: str) -> EstadoPortal:
        if not self._evaluar("cerrar_aviso", texto=texto, boton=boton):
            return EstadoPortal("error")
        return self._esperar_formulario(pulsar=False)

    def _rellenar(self, valores: dict[int, list[str]], casillas: set[int]) -> EstadoPortal:
        """Escribe cada valor; si el formulario no lo acepta (patrón, longitud, tipo), prueba los formatos
        alternativos en orden. Lo que no acepta en ningún formato se devuelve en `invalidos`."""
        anterior = self.formulario
        if anterior is None:
            return EstadoPortal("error", errores=("No hay formulario.",))
        actual = self._leer_formulario({"campos": anterior.campos})
        if actual.fase != "formulario" or [c.etiqueta for c in actual.controles] != [
                c.etiqueta for c in anterior.controles]:
            return EstadoPortal("error", errores=("El formulario ha cambiado.",))
        invalidos = []
        for c in actual.controles:
            loc = self._pagina.locator(f'[data-pv-control="{c.indice}"]')
            if c.tipo == "casilla":
                self._marcar_casilla(loc, c.indice in casillas)
                continue
            formatos = valores.get(c.indice)
            if not formatos:
                continue
            if isinstance(formatos, str):
                formatos = [formatos]
            valido = False
            for formato in formatos:
                if c.tipo == "lista":
                    loc.select_option(label=formato)
                else:
                    loc.fill(formato)
                if loc.evaluate("el => el.checkValidity()"):
                    valido = True
                    break
            if not valido:
                if c.tipo != "lista":
                    loc.fill(formatos[0])
                invalidos.append(c.indice)
        return EstadoPortal("formulario", campos=actual.campos, controles=actual.controles,
                            se_puede_enviar=actual.se_puede_enviar, invalidos=tuple(invalidos))

    def _marcar_casilla(self, loc, marcar: bool):
        try:
            loc.set_checked(marcar, timeout=2000)
        except Exception:  # casilla tapada por otro elemento: el clic va a lo que la tapa
            loc.set_checked(marcar, force=True)

    def _enviar(self) -> EstadoPortal:
        boton = self._pagina.locator('[data-pv-control="enviar"]')
        if boton.count() != 1:
            return EstadoPortal("error", errores=("No encuentro el botón de envío.",))
        antes = tuple(self._evaluar("resultado")["errores"])  # avisos de un envío anterior
        boton.click()
        limite = time.monotonic() + self.navegador.espera
        ultimos: tuple[str, ...] = ()
        while time.monotonic() < limite:
            self._pagina.wait_for_timeout(400)
            try:
                r = self._evaluar("resultado")
            except Exception:
                continue
            if r.get("pago"):
                return EstadoPortal("pago", localizador=r["localizador"])
            if r["exito"]:
                return EstadoPortal("enviada", localizador=r["localizador"])
            ultimos = tuple(r["errores"])
            if ultimos and ultimos != antes:
                return EstadoPortal("rechazada", errores=ultimos)
            if not ultimos:
                antes = ()  # el portal limpió el aviso anterior: lo próximo que salga es nuevo
        if ultimos:  # el mismo aviso otra vez
            return EstadoPortal("rechazada", errores=ultimos)
        return EstadoPortal("error", errores=("El portal no ha confirmado la solicitud.",))

    def _cerrar(self):
        if self._contexto is not None:
            self._contexto.close()
            self._contexto = self._pagina = None

    # --- API pública (desde cualquier hilo) --------------------------------------------------
    def _ejecutar(self, funcion, *args) -> EstadoPortal:
        if self._cerrada:
            return EstadoPortal("error", errores=("La sesión del portal está cerrada.",))
        try:
            self.estado = self.navegador._en_hilo(funcion, *args, timeout=self.navegador.espera + 30)
        except Exception as e:  # solo el tipo y la primera línea: sin valores escritos
            logging.getLogger(__name__).warning("Navegador del servidor: %s falló (%s: %s).",
                                                getattr(funcion, "__name__", "?"), type(e).__name__,
                                                str(e).splitlines()[0][:200] if str(e) else "")
            self.estado = EstadoPortal("error")
        return self.estado

    def cerrar_aviso(self, texto: str, boton: str) -> EstadoPortal:
        return self._ejecutar(self._cerrar_aviso, texto, boton)

    def rellenar(self, valores: dict[int, list[str] | str], casillas: set[int]) -> EstadoPortal:
        return self._ejecutar(self._rellenar, valores, set(casillas))

    def enviar(self) -> EstadoPortal:
        return self._ejecutar(self._enviar)

    def cerrar(self):
        if self._cerrada:
            return
        self._cerrada = True
        try:
            self.navegador._en_hilo(self._cerrar, timeout=30)
        except Exception:
            pass
