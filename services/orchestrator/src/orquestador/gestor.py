"""De la petición de actividad a la localización de su portal de inscripción."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Any, Callable, Protocol
from uuid import uuid4
import logging
import math
import re
import unicodedata


logger = logging.getLogger(__name__)


class Estado(str, Enum):
    INICIO = "inicio"
    ESPERA_PREFERENCIA = "espera_preferencia"
    ESPERA_ACEPTACION = "espera_aceptacion"
    ACTIVIDAD_ACEPTADA = "actividad_aceptada"
    PORTAL_LOCALIZADO = "portal_localizado"
    CANCELADO = "cancelado"


@dataclass(frozen=True)
class Prediccion:
    intencion: str
    confianza: float


@dataclass(frozen=True)
class Propuesta:
    id: str
    tipo: str
    nombre: str
    centro: str | None
    fecha_inicio: str | None
    url_fuente: str
    url_tramite: str | None
    similitud: float
    tramite: bool = False  # gestión administrativa (DNI, cita previa…), no una inscripción


@dataclass(frozen=True)
class ResultadoBusqueda:
    propuesta: Propuesta | None
    motivo: str


@dataclass(frozen=True)
class ResultadoLocalizacion:
    url: str | None
    motivo: str


class Localizador(Protocol):
    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion: ...


class Extraccion(Protocol):
    estado: str
    filtros: dict[str, Any]
    datos: dict[str, Any]


class ExtractorContextual(Protocol):
    def extraer(self, texto: str, intencion: str, *, contexto: str,
                confianza: float, fecha_referencia: date) -> Extraccion: ...


class Clasificador(Protocol):
    def clasificar(self, texto: str, contexto: str) -> Prediccion: ...


class Recomendador(Protocol):
    def buscar(self, peticion: str, filtros: dict[str, Any],
               tipos_rechazados: set[str]) -> ResultadoBusqueda: ...

    def vigente(self, propuesta: Propuesta, filtros: dict[str, Any]) -> bool: ...


@dataclass
class Sesion:
    id: str = field(default_factory=lambda: str(uuid4()))
    estado: Estado = Estado.INICIO
    pregunta: str = ""
    peticion: str = ""
    filtros: dict[str, Any] = field(default_factory=dict)
    propuesta: Propuesta | None = None
    tipos_rechazados: set[str] = field(default_factory=set)
    url_portal: str | None = None
    campos_formulario: list[str] = field(default_factory=list)
    campos_confirmados: list[str] = field(default_factory=list)
    datos_recogidos: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Respuesta:
    sesion_id: str
    estado: Estado
    texto: str
    propuesta: Propuesta | None = None
    siguiente_modulo: str | None = None
    motivo: str | None = None
    url_portal: str | None = None
    campos_formulario: list[str] = field(default_factory=list)
    campos_confirmados: list[str] = field(default_factory=list)

    def como_dict(self) -> dict[str, Any]:
        dato = asdict(self)
        dato["estado"] = self.estado.value
        return dato


def normalizar_respuesta(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


# Confirmaciones inequívocas de una actividad, NO del uso o almacenamiento de
# datos. La primera fase no implementa ninguna autorización de datos.
AFIRMATIVAS = {
    "si", "si gracias", "si por favor", "si me interesa", "si quiero",
    "acepto", "acepto la actividad", "quiero apuntarme", "me interesa",
    "de acuerdo", "si quiero apuntarme", "si me gustaria", "si adelante",
}
NEGATIVAS = {
    "no", "no gracias", "no me interesa", "no quiero", "otra",
    "otra actividad", "otra opcion", "prefiero otra", "quiero otra actividad",
}
CANCELACIONES = {"cancelar", "cancela", "quiero cancelar", "no quiero continuar"}


class Orquestador:
    """Estado y control independientes de la inferencia de los modelos."""

    def __init__(self, clasificador: Clasificador, recomendador: Recomendador,
                 confianza_minima: float = 0.8, *,
                 extractor: ExtractorContextual | None = None,
                 localizador: Localizador | None = None,
                 reloj: Callable[[], date] = date.today):
        if not math.isfinite(confianza_minima) or not 0 <= confianza_minima <= 1:
            raise ValueError("La confianza mínima debe estar entre 0 y 1.")
        self.clasificador = clasificador
        self.recomendador = recomendador
        self.extractor = extractor
        self.localizador = localizador
        self.reloj = reloj
        # Barrera operativa provisional, no umbral calibrado de BETO.
        self.confianza_minima = confianza_minima

    @staticmethod
    def crear_sesion() -> Sesion:
        return Sesion()

    @staticmethod
    def _responder(s: Sesion, texto: str, motivo: str | None = None,
                    siguiente: str | None = None) -> Respuesta:
        s.pregunta = texto
        return Respuesta(s.id, s.estado, texto, s.propuesta, siguiente, motivo, s.url_portal, list(s.campos_formulario), list(s.campos_confirmados))

    def _cancelar(self, s: Sesion) -> Respuesta:
        s.estado = Estado.CANCELADO
        s.peticion = ""
        s.filtros.clear()
        s.propuesta = None
        s.url_portal = None
        s.campos_formulario.clear()
        s.campos_confirmados.clear()
        s.datos_recogidos.clear()
        s.tipos_rechazados.clear()
        return self._responder(s, "De acuerdo, he cancelado la búsqueda. No se realizará ninguna inscripción.")

    def _aclarar(self, s: Sesion, motivo: str) -> Respuesta:
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta and s.propuesta.tramite:
            texto = f"¿Quieres que te muestre la página de {s.propuesta.nombre}? Puedes decir sí, no, o pedir otra cosa."
        elif s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            texto = f"¿Te interesa {s.propuesta.nombre}? Puedes decir sí, no, o pedir otra actividad."
        elif s.estado == Estado.ESPERA_PREFERENCIA:
            texto = "¿Qué actividad, centro u horario te interesaría? Puedes cambiar la búsqueda."
        elif s.estado == Estado.ACTIVIDAD_ACEPTADA:
            texto = "La actividad está elegida. Falta localizar y verificar el formulario."
        elif s.estado == Estado.PORTAL_LOCALIZADO:
            texto = "Ya tienes el portal de inscripción. No se ha enviado ninguna solicitud."
        else:
            texto = "¿Qué actividad te gustaría realizar?"
        return self._responder(s, texto, motivo)

    def _buscar(self, s: Sesion) -> Respuesta:
        s.propuesta = None
        s.url_portal = None
        s.estado = Estado.ESPERA_PREFERENCIA
        try:
            resultado = self.recomendador.buscar(
                s.peticion, dict(s.filtros), set(s.tipos_rechazados)
            )
        except Exception:
            logger.exception("Error en el recomendador (sesión %s)", s.id)
            return self._responder(s, "No he podido consultar las actividades. Puedes repetir o cancelar.",
                                   "error_recomendador")
        if resultado.propuesta is None:
            texto = ("No puedo recomendarte una actividad compatible y con inscripción abierta verificada. "
                     "¿Quieres contarme alguna otra preferencia?")
            if resultado.motivo == "plazo_no_abierto":
                texto = "El plazo de inscripción de la actividad que buscas aún no ha comenzado. ¿Quieres buscar otra actividad?"
            elif resultado.motivo == "plazo_cerrado":
                texto = "El plazo de inscripción de la actividad que buscas ya ha terminado. ¿Quieres buscar otra actividad?"
            elif resultado.motivo == "restriccion_no_soportada":
                texto = "No puedo verificar uno de los requisitos que has indicado. ¿Quieres buscar con otras preferencias?"
            return self._responder(s, texto, resultado.motivo)
        s.propuesta = resultado.propuesta
        s.estado = Estado.ESPERA_ACEPTACION
        p = s.propuesta
        lugar = f" en {p.centro}" if p.centro else ""
        if p.tramite:
            return self._responder(s, f"He encontrado la página oficial de {p.nombre}. ¿Quieres que te la muestre?")
        return self._responder(s, f"Te propongo {p.nombre}{lugar}. ¿Te gustaría apuntarte?")

    def _rechazar(self, s: Sesion) -> Respuesta:
        if s.propuesta:
            s.tipos_rechazados.add(s.propuesta.tipo)
        return self._buscar(s)

    def _aceptar(self, s: Sesion) -> Respuesta:
        p = s.propuesta
        try:
            vigente = p is not None and self.recomendador.vigente(p, dict(s.filtros))
        except Exception:
            vigente = False
        if not vigente:
            s.propuesta = None
            s.estado = Estado.ESPERA_PREFERENCIA
            return self._responder(s, "No he podido confirmar que la inscripción siga abierta. ¿Buscamos otra actividad?",
                                   "vigencia_no_confirmada")
        s.estado = Estado.ACTIVIDAD_ACEPTADA
        if self.localizador is not None:
            try:
                localizacion = self.localizador.localizar(p)
            except Exception:
                localizacion = ResultadoLocalizacion(None, "error_localizador")
            if not localizacion.url:
                return self._responder(s, "Has elegido la actividad, pero no he podido verificar su portal de inscripción. No se ha enviado ninguna solicitud.",
                                       localizacion.motivo)
            s.url_portal = localizacion.url
            s.estado = Estado.PORTAL_LOCALIZADO
            if p.tramite:
                return self._responder(s, f"Aquí tienes la página oficial de {p.nombre}. Puedes abrirla para hacer el trámite o pedir cita. No se ha enviado ninguna solicitud.",
                                       siguiente="mostrar_portal")
            s.campos_formulario = ["Nombre completo", "DNI o NIE", "Teléfono"]
            s.campos_confirmados = []
            s.datos_recogidos = {}
            return self._responder(s, f"He localizado {p.nombre} y he preparado el borrador de inscripción. Para rellenarlo, dime primero tu nombre y apellidos.",
                                   siguiente="recoger_datos")
        return self._responder(s, f"De acuerdo. Has elegido {p.nombre}. El siguiente paso será localizar su formulario.",
                               siguiente="localizador_formulario")

    def _extraer_filtros(self, s: Sesion, texto: str, pred: Prediccion,
                         filtros: dict[str, Any] | None) -> tuple[dict[str, Any] | None, str | None]:
        """Extrae únicamente preferencias; nunca solicita ni persiste datos personales."""
        externos = dict(filtros or {})
        if self.extractor is None:
            return externos, None
        try:
            resultado = self.extractor.extraer(texto, pred.intencion, contexto=s.pregunta,
                                               confianza=pred.confianza, fecha_referencia=self.reloj())
        except Exception:
            return None, "error_extractor"
        if resultado.estado not in {"extraido", "sin_datos"} or resultado.datos:
            return None, "extraccion_bloqueada" if resultado.estado == "bloqueado" else "extraccion_ambigua"
        if any(k in externos and externos[k] != valor for k, valor in resultado.filtros.items()):
            return None, "filtros_contradictorios"
        return {**externos, **resultado.filtros}, None

    def _pedir_aclaracion_filtros(self, s: Sesion, nueva_peticion: bool, motivo: str) -> Respuesta:
        # Una preferencia sin resolver invalida la propuesta anterior.
        s.propuesta = None
        if nueva_peticion:
            s.peticion = ""
            s.filtros.clear()
            s.tipos_rechazados.clear()
        s.estado = Estado.ESPERA_PREFERENCIA
        return self._responder(s, "No he podido interpretar esa preferencia con seguridad. ¿Puedes decirme de nuevo qué actividad o requisito te interesa?", motivo)

    def procesar(self, s: Sesion, texto: str,
                 filtros: dict[str, Any] | None = None) -> Respuesta:
        """Procesa una intervención de voz ya transcrita.

        Los filtros son atributos estructurados por un componente de extracción,
        no intenciones ni valores dictados sin verificar. No se persiste la sesión.
        """
        if s.estado == Estado.CANCELADO:
            return self._responder(s, "La búsqueda está cancelada. Inicia otra cuando quieras.")
        literal = normalizar_respuesta(texto)
        if literal in CANCELACIONES:
            return self._cancelar(s)
        # Una negativa inequívoca nunca se convierte en una aceptación aunque
        # BETO cometa un error. No otorga permisos ni inicia una inscripción.
        if s.estado == Estado.ESPERA_ACEPTACION and literal in NEGATIVAS:
            return self._rechazar(s)
        if not literal:
            return self._aclarar(s, "texto_vacio")
        try:
            pred = self.clasificador.clasificar(texto, s.pregunta)
        except Exception:
            return self._aclarar(s, "error_clasificador")
        if (not math.isfinite(pred.confianza) or not 0 <= pred.confianza <= 1
                or pred.confianza < self.confianza_minima):
            return self._aclarar(s, "confianza_insuficiente")
        if pred.intencion == "cancelar_proceso":
            return self._cancelar(s)
        if s.estado == Estado.PORTAL_LOCALIZADO:
            pendientes = [c for c in s.campos_formulario if c not in s.campos_confirmados]
            if not pendientes:
                return self._responder(s, "Ya tienes todos los datos confirmados en el borrador. Puedes abrir el portal oficial para revisar y enviar. No se ha enviado ninguna solicitud.", "borrador_completo")
            campo_actual = pendientes[0]
            if pred.intencion in {"proporcionar_datos", "confirmar_datos"} or len(literal.split()) >= 1:
                s.datos_recogidos[campo_actual] = texto.strip()
                s.campos_confirmados.append(campo_actual)
                restantes = [c for c in s.campos_formulario if c not in s.campos_confirmados]
                if restantes:
                    return self._responder(s, f"Anotado {campo_actual}: {texto.strip()}. Ahora dime tu {restantes[0].lower()}.", siguiente="recoger_datos")
                return self._responder(s, f"Anotado {campo_actual}: {texto.strip()}. El borrador está completo. Pulsa Abrir portal oficial para revisar. No se ha enviado ninguna solicitud.", siguiente="mostrar_portal")
            return self._responder(s, f"Para completar el borrador necesito tu {campo_actual.lower()}.", "faltan_datos")
        if s.estado == Estado.ACTIVIDAD_ACEPTADA:
            # El traspaso se emite una sola vez; una nueva intervención no lo
            # repite ni autoriza acciones posteriores.
            return self._responder(s, "La actividad ya está elegida. Falta localizar y verificar el formulario.",
                                   "fase_pendiente")
        if pred.intencion == "solicitar_actividad":
            if literal in AFIRMATIVAS or literal in NEGATIVAS:
                return self._aclarar(s, "intencion_incoherente")
            extraidos, motivo = self._extraer_filtros(s, texto, pred, filtros)
            if motivo:
                return self._pedir_aclaracion_filtros(s, True, motivo)
            s.peticion = texto
            s.filtros = extraidos or {}
            s.tipos_rechazados.clear()
            return self._buscar(s)
        if pred.intencion == "proporcionar_preferencia" and s.estado in (
            Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION
        ):
            if not s.peticion:
                return self._aclarar(s, "falta_peticion_inicial")
            extraidos, motivo = self._extraer_filtros(s, texto, pred, filtros)
            if motivo:
                return self._pedir_aclaracion_filtros(s, False, motivo)
            s.peticion = f"{s.peticion}. Preferencia: {texto}"
            s.filtros.update(extraidos or {})
            return self._buscar(s)
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            if pred.intencion == "rechazar_actividad" and literal not in AFIRMATIVAS:
                return self._rechazar(s)
            if pred.intencion == "aceptar_actividad" and literal in AFIRMATIVAS:
                return self._aceptar(s)
        # Incluye intenciones de datos, confirmaciones, permisos y desconocida.
        return self._aclarar(s, "intencion_no_permitida_en_estado")
