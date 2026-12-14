"""Pasarela REST (FastAPI) entre la app Android y los servicios de PuenteVoz."""

from __future__ import annotations

import math
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Añadir rutas internas del monorepo sin requerir PYTHONPATH manual
RAIZ = Path(__file__).resolve().parents[2]
for ruta in (
    RAIZ / "services" / "intent" / "src",
    RAIZ / "services" / "orchestrator" / "src",
    RAIZ / "services" / "asr" / "src",
    RAIZ / "services" / "tts" / "src",
    RAIZ / "shared",
):
    ruta_str = str(ruta)
    if ruta_str not in sys.path:
        sys.path.insert(0, ruta_str)

from extractor import Extractor  # noqa: E402
from orquestador.adaptadores import (  # noqa: E402
    Calibracion,
    ClasificadorBETO,
    FILTROS_IMPLEMENTADOS,
    LocalizadorCatalogo,
    LocalizadorCompuesto,
    LocalizadorWeb,
    RecomendadorE5,
    preferencias_cmapm,
    propuesta_catalogo,
    tipos_cmapm,
)
from orquestador.prototipo import fecha_valencia  # noqa: E402
from orquestador.gestor import (  # noqa: E402
    AFIRMATIVAS,
    CANCELACIONES,
    Estado,
    NEGATIVAS,
    Orquestador,
    Prediccion,
    Propuesta,
    ResultadoBusqueda,
    Sesion,
    normalizar_respuesta,
)
from recomendar import Recomendador as MotorRecomendador, cargar_catalogo, compatible  # noqa: E402


# --- Esquemas HTTP alineados con PuenteVozApi.kt ---

class PeticionTexto(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64)
    user_id: str = Field(..., min_length=1, max_length=64)
    texto: str = Field(..., min_length=1, max_length=500)


class ActividadOut(BaseModel):
    id: str
    tipo: str
    nombre: str
    centro: str | None = None
    municipio: str | None = None
    direccion: str | None = None
    destino: str | None = None
    fecha_inicio: str | None = None
    url_fuente: str
    url_tramite: str | None = None
    similitud: float | None = None


class RespuestaOut(BaseModel):
    session_id: str
    estado_flujo: str
    transcripcion_usuario: str | None = None
    intencion_detectada: str | None = None
    texto_respuesta: str
    audio_url: str | None = None
    siguiente_modulo: str | None = None
    motivo: str | None = None
    actividad_propuesta: ActividadOut | None = None
    formulario_preparado: dict[str, Any] | None = None
    url_portal: str | None = None
    campos_formulario: list[str] = Field(default_factory=list)
    campos_confirmados: list[str] = Field(default_factory=list)


# --- Adaptadores de respaldo cuando aún no están los checkpoints privados ---

class ClasificadorRespaldo:
    """Clasificador determinista compatible con las 13 intenciones de BETO."""

    PALABRAS_SOLICITUD = {
        "quiero", "busco", "apuntarme", "inscribirme", "curso", "taller",
        "actividad", "actividades", "gimnasia", "yoga", "taichi", "baile",
        "informatica", "pintura", "teatro", "excursion", "musica", "memoria",
        "natacion", "hacer", "recomiendame", "recomienda", "planes",
    }
    PALABRAS_PREFERENCIA = {
        "centro", "cerca", "manana", "tarde", "noche", "online", "presencial",
        "gratis", "gratuita", "gratuito", "euros", "prefiero", "horario",
        "silla", "valencia", "patraix", "benicalap", "ruzafa", "campanar",
    }

    def clasificar(self, texto: str, contexto: str) -> Prediccion:
        lit = normalizar_respuesta(texto)
        if not lit:
            return Prediccion("intencion_desconocida", 0.0)
        if lit in CANCELACIONES:
            return Prediccion("cancelar_proceso", 0.98)

        en_confirmacion = "¿Te gustaría apuntarte?" in contexto or "¿Te interesa " in contexto
        if en_confirmacion:
            if lit in AFIRMATIVAS:
                return Prediccion("aceptar_actividad", 0.95)
            if lit in NEGATIVAS:
                return Prediccion("rechazar_actividad", 0.95)

        palabras = set(lit.split())
        en_busqueda = bool(contexto) and (
            en_confirmacion
            or "preferencia" in contexto.lower()
            or "No puedo recomendarte" in contexto
        )
        if en_busqueda and (palabras & self.PALABRAS_PREFERENCIA) and not (palabras & {"quiero", "busco"}):
            return Prediccion("proporcionar_preferencia", 0.90)

        if palabras & self.PALABRAS_SOLICITUD:
            return Prediccion("solicitar_actividad", 0.92)

        return Prediccion("intencion_desconocida", 0.45)


class RecomendadorTFIDFAdapter:
    """Adapta el motor TF-IDF del catálogo municipal al protocolo de Orquestador."""

    def __init__(self, ruta_catalogo: Path):
        acts = cargar_catalogo(ruta_catalogo) + cargar_catalogo(RAIZ / "datasets/recomendacion/catalogo_pruebas.json")
        self.motor = MotorRecomendador(acts, backend="tfidf")

    def preferencias(self, peticion, filtros, *, fichas_rechazadas=frozenset(), tipos_rechazados=frozenset()):
        fichas = [a for a in self.motor.actividades if a["id"] not in fichas_rechazadas
                  and a.get("actividad_tipo_id") not in tipos_rechazados]
        return preferencias_cmapm(fichas, peticion, filtros, fecha_valencia())

    def buscar(
        self,
        peticion: str,
        filtros: dict[str, Any],
        tipos_rechazados: set[str],
        *, fichas_rechazadas=frozenset(),
    ) -> ResultadoBusqueda:
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return ResultadoBusqueda(None, "restriccion_no_soportada")
        if not peticion.strip():
            return ResultadoBusqueda(None, "peticion_vacia")

        puntuaciones = self.motor.puntuar(peticion)
        orden = np.argsort(-puntuaciones, kind="stable")
        tipos = tipos_cmapm(self.motor.actividades, peticion)
        for idx in orden:
            act = self.motor.actividades[int(idx)]
            tipo = act.get("actividad_tipo_id") or act.get("categoria") or act["id"]
            if act["id"] in fichas_rechazadas or not tipo or tipo in tipos_rechazados or (tipos and tipo not in tipos):
                continue
            if not compatible(act, filtros, permitir_pruebas=True):
                continue
            score = float(puntuaciones[int(idx)])
            if not math.isfinite(score):
                continue
            return ResultadoBusqueda(propuesta_catalogo(act, tipo, round(score, 4)), "propuesta")
        motivo = "sin_oferta_categoria" if filtros.get("categoria_actividad") else "sin_oferta_disponible"
        return ResultadoBusqueda(None, motivo)

    def vigente(self, propuesta: Propuesta, filtros: dict[str, Any]) -> bool:
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return False
        return any(
            a["id"] == propuesta.id
            and (a.get("actividad_tipo_id") or a.get("categoria") or a["id"]) == propuesta.tipo
            and (a.get("url_fuente") or "https://www.valencia.es") == propuesta.url_fuente
            and a.get("nombre") == propuesta.nombre
            and compatible(a, filtros, permitir_pruebas=True)
            for a in self.motor.actividades
        )


# --- Inicialización de motores y almacén de sesiones en RAM ---

CATALOGO_PATH = RAIZ / "datasets" / "actividades" / "catalogo_cmapm.json"
CHECKPOINT_BETO = RAIZ / "models" / "BETO"
CALIBRACION_E5 = RAIZ / "data" / "calibracion_e5.json"

MODO_NLU = "reglas_respaldo"
MODO_REC = "tfidf_catalogo"

if CHECKPOINT_BETO.is_dir():
    try:
        clasificador: Any = ClasificadorBETO(CHECKPOINT_BETO)
        MODO_NLU = "beto_local"
    except Exception:
        clasificador = ClasificadorRespaldo()
else:
    clasificador = ClasificadorRespaldo()

if CALIBRACION_E5.is_file():
    try:
        recomendador: Any = RecomendadorE5.desde_catalogo(
            CATALOGO_PATH, Calibracion.desde_benchmark(CALIBRACION_E5)
        )
        MODO_REC = "e5_calibrado"
    except Exception:
        recomendador = RecomendadorTFIDFAdapter(CATALOGO_PATH)
else:
    recomendador = RecomendadorTFIDFAdapter(CATALOGO_PATH)

extractor = Extractor()

try:
    localizador = LocalizadorCompuesto(LocalizadorWeb(), LocalizadorCatalogo())
except Exception:
    localizador = None

try:
    gestor = Orquestador(
        clasificador=clasificador,
        recomendador=recomendador,
        extractor=extractor,
        localizador=localizador,
        recoger_datos=True,
    )
except TypeError:
    gestor = Orquestador(
        clasificador=clasificador,
        recomendador=recomendador,
        extractor=extractor,
        localizador=localizador,
    )

# Carga diferida de STT para no bloquear el arranque si falta whisper/torch
_stt_instancia: Any = None
_stt_error: str | None = None


def obtener_stt():
    global _stt_instancia, _stt_error
    if _stt_instancia is not None:
        return _stt_instancia
    if _stt_error is not None:
        raise RuntimeError(_stt_error)
    try:
        from asr import STT
        _stt_instancia = STT(nombre="small", dispositivo="auto")
        return _stt_instancia
    except Exception as exc:
        _stt_error = (
            f"Motor STT no disponible ({exc}). "
            "Instala 'openai-whisper' y 'torch' o usa la entrada de texto."
        )
        raise RuntimeError(_stt_error) from exc


MAX_SESIONES = 200
SESIONES: OrderedDict[str, Sesion] = OrderedDict()


def obtener_o_crear_sesion(session_id: str) -> Sesion:
    if session_id in SESIONES:
        SESIONES.move_to_end(session_id)
        return SESIONES[session_id]
    sesion = Sesion(id=session_id)
    SESIONES[session_id] = sesion
    if len(SESIONES) > MAX_SESIONES:
        SESIONES.popitem(last=False)
    return sesion


def ejecutar_turno(
    session_id: str,
    texto: str,
    transcripcion: str | None = None,
) -> RespuestaOut:
    sesion = obtener_o_crear_sesion(session_id)

    respuesta = gestor.procesar(sesion, texto)

    prop_out = None
    if respuesta.propuesta is not None:
        p = respuesta.propuesta
        prop_out = ActividadOut(
            id=p.id,
            tipo=p.tipo,
            nombre=p.nombre,
            centro=p.centro,
            municipio=p.municipio,
            direccion=p.direccion,
            destino=p.destino,
            fecha_inicio=p.fecha_inicio,
            url_fuente=p.url_fuente,
            url_tramite=p.url_tramite,
            similitud=p.similitud,
        )

    dic = respuesta.como_dict()

    return RespuestaOut(
        session_id=respuesta.sesion_id,
        estado_flujo=respuesta.estado.value,
        transcripcion_usuario=transcripcion,
        texto_respuesta=respuesta.texto,
        siguiente_modulo=respuesta.siguiente_modulo,
        motivo=respuesta.motivo,
        actividad_propuesta=prop_out,
        url_portal=dic.get("url_portal") or getattr(respuesta, "url_portal", None),
        campos_formulario=dic.get("campos_formulario") or getattr(respuesta, "campos_formulario", []),
        campos_confirmados=dic.get("campos_confirmados") or getattr(respuesta, "campos_confirmados", []),
    )


# --- Aplicación FastAPI ---

app = FastAPI(title="PuenteVoz API Local", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {
        "estado": "ok",
        "nlu": MODO_NLU,
        "recomendador": MODO_REC,
        "actividades_cargadas": len(recomendador.motor.actividades),
        "sesiones_activas": len(SESIONES),
    }


@app.post("/api/v1/texto", response_model=RespuestaOut)
def procesar_texto(peticion: PeticionTexto):
    return ejecutar_turno(peticion.session_id, peticion.texto)


@app.post("/api/v1/voz", response_model=RespuestaOut)
async def procesar_voz(
    session_id: str = Form(..., min_length=1, max_length=64),
    user_id: str = Form(..., min_length=1, max_length=64),
    audio: UploadFile = File(...),
):
    contenido = await audio.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo de audio está vacío.")
    if len(contenido) > 2_500_000:
        raise HTTPException(status_code=413, detail="El audio supera el límite de 2.5 MB.")

    try:
        stt = obtener_stt()
        texto_transcrito = stt.transcribir_archivo(contenido)
    except RuntimeError as exc:
        sesion = obtener_o_crear_sesion(session_id)
        return RespuestaOut(
            session_id=sesion.id,
            estado_flujo=sesion.estado.value,
            texto_respuesta=str(exc),
            motivo="stt_no_disponible",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Audio WAV inválido: {exc}") from exc

    if not texto_transcrito.strip():
        sesion = obtener_o_crear_sesion(session_id)
        return RespuestaOut(
            session_id=sesion.id,
            estado_flujo=sesion.estado.value,
            transcripcion_usuario="",
            texto_respuesta="No he podido oír ninguna palabra. Pulsa el botón azul y habla de nuevo.",
            motivo="audio_sin_voz",
        )

    return ejecutar_turno(session_id, texto_transcrito, transcripcion=texto_transcrito)
