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
import time
import unicodedata

from .datos import (AUTORIZO, BORRAR_DATOS, CAMPOS_SOLICITUD, ES_CORRECTO, NO_CORRECTO, OFERTA_NO, OMITIR,
                    dice_no, empieza_por_no, leer_en_voz)


logger = logging.getLogger(__name__)


class Estado(str, Enum):
    INICIO = "inicio"
    ESPERA_PREFERENCIA = "espera_preferencia"
    ESPERA_ACEPTACION = "espera_aceptacion"
    ACTIVIDAD_ACEPTADA = "actividad_aceptada"
    PORTAL_LOCALIZADO = "portal_localizado"
    ESPERA_AUTORIZACION_DATOS = "espera_autorizacion_datos"
    ESPERA_DATO = "espera_dato"
    ESPERA_CONFIRMACION_DATO = "espera_confirmacion_dato"
    DATOS_LISTOS = "datos_listos"
    CANCELADO = "cancelado"


# Estados en los que el usuario dicta datos personales: el registro --depurar no escribe su texto.
ESTADOS_DATOS = frozenset({Estado.ESPERA_AUTORIZACION_DATOS, Estado.ESPERA_DATO, Estado.ESPERA_CONFIRMACION_DATO})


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
    campos: tuple[str, ...] = ()


class Localizador(Protocol):
    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion: ...


class Extraccion(Protocol):
    estado: str
    filtros: dict[str, Any]
    datos: dict[str, Any]


class ExtractorContextual(Protocol):
    def extraer(self, texto: str, intencion: str, *, contexto: str,
                confianza: float | None, fecha_referencia: date,
                campo_esperado: str | None = None) -> Extraccion: ...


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
    revision_dialogo: int = 0  # orden de las respuestas HTTP de una sesión
    peticion: str = ""
    filtros: dict[str, Any] = field(default_factory=dict)
    propuesta: Propuesta | None = None
    tipos_rechazados: set[str] = field(default_factory=set)
    url_portal: str | None = None
    campos_formulario: tuple[str, ...] = ()
    listado_municipal: bool = False
    confirmacion_apertura: bool = False
    apertura_municipal: str | None = None
    bloqueo_municipal: str | None = None
    aviso_municipal: tuple[str, str, str, float] | None = None
    confirmacion_aviso: bool = False
    # Datos personales dictados: solo en memoria y fuera del repr para no filtrarlos a un log.
    datos: dict[str, Any] = field(default_factory=dict, repr=False)
    dato_pendiente: tuple[str, Any] | None = field(default=None, repr=False)
    campos_pendientes: list[str] = field(default_factory=list)
    omitidos: list[str] = field(default_factory=list)
    intentos_dato: int = 0

    @property
    def recogiendo_datos(self) -> bool:
        return self.estado in ESTADOS_DATOS

    def olvidar_datos(self) -> bool:
        """Borra todo dato personal de la sesión. Devuelve si había alguno."""
        habia = bool(self.datos or self.dato_pendiente)
        self.datos.clear()
        self.dato_pendiente = None
        self.campos_pendientes.clear()
        self.omitidos.clear()
        self.intentos_dato = 0
        return habia


@dataclass(frozen=True)
class Respuesta:
    sesion_id: str
    estado: Estado
    texto: str
    propuesta: Propuesta | None = None
    siguiente_modulo: str | None = None
    motivo: str | None = None
    url_portal: str | None = None

    campos_formulario: tuple[str, ...] = ()
    apertura_municipal: str | None = None
    campos_confirmados: tuple[str, ...] = ()
    bloqueo_municipal: str | None = None
    aviso_autorizado: str | None = None

    def como_dict(self) -> dict[str, Any]:
        dato = asdict(self)
        dato["estado"] = self.estado.value
        return dato


# En búsqueda abierta, la intención no debe cambiar por la redacción del último error.
CONTEXTO_BUSQUEDA = "¿En qué puedo ayudarte?"
CONTEXTO_PREFERENCIA = "¿Qué actividad, centro u horario te interesaría? Puedes cambiar la búsqueda."
CONFIANZA_PREFERENCIA_ESTRUCTURADA = .70
# Referencias deícticas a la entidad ya activa. Evita tratar una pregunta
# sobre sus atributos como una orden para buscar y desecharla.
REFERENCIA_ACTUAL = re.compile(
    r"\b(?:est[ea]s?|es[ea]s?|aquel(?:la)?s?) (?:mism[oa]s? )?"
    r"(?:actividad(?:es)?|evento(?:s)?|propuesta(?:s)?|tramite(?:s)?|formulario(?:s)?|"
    r"solicitud(?:es)?|inscripcion(?:es)?|portal(?:es)?|borrador(?:es)?)\b"
)


CONFIANZA_PETICION_NUEVA = 0.9  # para reabrir la conversación una vez localizado el portal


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
AGRADECIMIENTOS = {"gracias", "muchas gracias", "muy amable", "se lo agradezco"}
CANCELACIONES = {"cancelar", "cancela", "quiero cancelar", "no quiero continuar"}
CONSULTAR_CAMPOS = "consultar_campos_formulario"
ABRIR_FORMULARIO = "abrir_formulario"
ACCION_NO_DISPONIBLE = "accion_no_disponible"
PETICION_AMBIGUA = "peticion_ambigua"
MIN_CONFIANZA_DIAGNOSTICO = 0.65
# La clasificación nunca concede permiso para operar en el portal.
CONFIRMACIONES_APERTURA = {"si", "si por favor", "si adelante", "confirmo", "si confirmo", "adelante"}
CONFIRMACIONES_AVISO = CONFIRMACIONES_APERTURA | {"si acepto", "acepto"}
CONTEXTO_BLOQUEO = "El formulario no está disponible todavía. Puedes pedirme que te lo muestre."
# Comandos de control acotados al aviso actual, no sustituyen al clasificador
# de intenciones. Nunca se usan para autorizar otras operaciones.
PETICION_AVISO = re.compile(
    r"(?:(?:me puedes|puedes|podrias) )?"
    r"(?:acepta(?:r)?|cierra|cerrar|quita(?:r)?|continua(?:r)?(?: con)?)"
    r" (?:el |ese |este )?(?:aviso|mensaje)(?: por favor)?"
)



class Orquestador:
    """Estado y control independientes de la inferencia de los modelos."""

    def __init__(self, clasificador: Clasificador, recomendador: Recomendador,
                 confianza_minima: float = 0.8, *,
                 extractor: ExtractorContextual | None = None,
                 localizador: Localizador | None = None,
                 reloj: Callable[[], date] = date.today,
                 recoger_datos: bool = False):
        if not math.isfinite(confianza_minima) or not 0 <= confianza_minima <= 1:
            raise ValueError("La confianza mínima debe estar entre 0 y 1.")
        self.clasificador = clasificador
        self.recomendador = recomendador
        if recoger_datos and extractor is None:
            raise ValueError("Recoger datos exige un extractor.")
        self.extractor = extractor
        self.recoger_datos = recoger_datos
        self.localizador = localizador
        self.reloj = reloj
        # Barrera operativa provisional, no umbral calibrado de BETO.
        self.confianza_minima = confianza_minima

    @staticmethod
    def crear_sesion() -> Sesion:
        return Sesion()

    @staticmethod
    def _responder(s: Sesion, texto: str, motivo: str | None = None,
                    siguiente: str | None = None, aviso_autorizado: str | None = None) -> Respuesta:
        s.pregunta = texto
        confirmados = tuple(etiqueta for etiqueta in s.campos_formulario
                            if Orquestador._campo_por_etiqueta(etiqueta) in s.datos)
        return Respuesta(s.id, s.estado, texto, s.propuesta, siguiente, motivo, s.url_portal,
                         s.campos_formulario, s.apertura_municipal, confirmados, s.bloqueo_municipal,
                         aviso_autorizado)

    @staticmethod
    def _desvincular_propuesta(s: Sesion) -> None:
        s.propuesta = None
        s.url_portal = None
        s.campos_formulario = ()
        s.listado_municipal = False
        s.apertura_municipal = None
        s.bloqueo_municipal = None
        s.aviso_municipal = None
        s.confirmacion_aviso = False
        s.confirmacion_apertura = False

    def _reiniciar_busqueda(self, s: Sesion) -> bool:
        self._desvincular_propuesta(s)
        s.peticion = ""
        s.filtros.clear()
        s.tipos_rechazados.clear()
        return s.olvidar_datos()

    def _cancelar(self, s: Sesion, *, nueva_busqueda: bool = False) -> Respuesta:
        s.estado = Estado.INICIO if nueva_busqueda else Estado.CANCELADO
        borrados = self._reiniciar_busqueda(s)
        if nueva_busqueda:
            return self._responder(s, "De acuerdo. ¿En qué más puedo ayudarte?", "busqueda_descartada")
        return self._responder(s, "De acuerdo, he cancelado la búsqueda. No se realizará ninguna inscripción."
                                  + (" He borrado tus datos." if borrados else ""))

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
        elif s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            texto = "¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no."
        elif s.estado == Estado.ESPERA_DATO and s.campos_pendientes:
            texto = f"{self._campo(s.campos_pendientes[0])[2]} También puedes decir «saltar» para omitirlo."
        elif s.estado == Estado.ESPERA_CONFIRMACION_DATO:
            texto = "¿Es correcto lo que he entendido? Puedes decir sí o no."
        elif s.estado == Estado.DATOS_LISTOS:
            texto = "Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa."
        else:
            texto = "¿Qué actividad te gustaría realizar?"
        return self._responder(s, texto, motivo)

    def _siguiente_paso_portal(self, s: Sesion) -> Respuesta:
        if s.bloqueo_municipal:
            return self._explicar_bloqueo(s)
        if s.campos_formulario:
            return self._responder(s, "El borrador está disponible para revisar." + self._oferta(s),
                                   "formulario_disponible")
        if s.listado_municipal:
            return self._responder(s, "La actividad ya está elegida. Puedes pedirme que te muestre el formulario.",
                                   "listado_municipal")
        return self._responder(s, "Ya tienes el portal de inscripción. No se ha enviado ninguna solicitud.",
                               "portal_ya_localizado")

    def _buscar(self, s: Sesion) -> Respuesta:
        self._desvincular_propuesta(s)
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
            texto = ("No he encontrado un resultado que pueda verificar para esa petición. "
                     "Puedes cambiar alguna preferencia o pedirme otra cosa.")
            if resultado.motivo == "plazo_no_abierto":
                texto = "El plazo de inscripción de la actividad que buscas aún no ha comenzado. ¿Quieres buscar otra actividad?"
            elif resultado.motivo == "plazo_cerrado":
                texto = "El plazo de inscripción de la actividad que buscas ya ha terminado. ¿Quieres buscar otra actividad?"
            elif resultado.motivo == "abstencion_semantica":
                texto = "No he podido identificar la actividad. ¿Puedes decirme su nombre o en qué ciudad la buscas?"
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
                # Sin portal verificado no hay nada pendiente: se vuelve a admitir una búsqueda
                # (si no, la sesión quedaría atascada en "actividad aceptada").
                s.propuesta = None
                s.estado = Estado.ESPERA_PREFERENCIA
                return self._responder(s, "Has elegido la actividad, pero no he podido verificar su portal de inscripción. No se ha enviado ninguna solicitud.",
                                       localizacion.motivo)
            s.url_portal = localizacion.url
            s.estado = Estado.PORTAL_LOCALIZADO
            s.campos_formulario = localizacion.campos
            if localizacion.campos:
                return self._mostrar_formulario(s)
            s.listado_municipal = localizacion.motivo == "listado_municipal"
            if s.listado_municipal:
                return self._responder(s, "Puedo intentar traer el formulario aquí. El portal puede iniciar una reserva "
                                       "temporal al abrirlo. Puedes pedirme que te muestre el formulario.",
                                       "listado_municipal")
            elif localizacion.motivo == "requiere_identificacion":
                texto = "El portal pide iniciar sesión para continuar."
            elif localizacion.motivo == "navegador_no_disponible":
                texto = "El navegador de verificación no está disponible."
            else:
                texto = "He encontrado la página, pero no he podido verificar el formulario de esta actividad."
            return self._responder(s, texto + " Puedes abrir la página. No se ha enviado ninguna solicitud.",
                                   localizacion.motivo, "mostrar_portal")
        return self._responder(s, f"De acuerdo. Has elegido {p.nombre}. El siguiente paso será localizar su formulario.",
                               siguiente="localizador_formulario")

    def _mostrar_formulario(self, s: Sesion) -> Respuesta:
        campos = s.campos_formulario[:6]
        texto = f"He encontrado el formulario de {s.propuesta.nombre}. " + self._leer_campos(campos)
        if len(campos) < len(s.campos_formulario):
            texto += " Para oír la lista completa, di «dime qué datos pide el formulario»."
        return self._responder(s, texto + self._oferta(s), "formulario_verificado", "mostrar_formulario")

    @staticmethod
    def _leer_campos(campos: tuple[str, ...]) -> str:
        nombres = [campo.strip("* ") for campo in campos]
        return "Los campos que he identificado son " + ", ".join(nombres) + "."

    def _consultar_campos(self, s: Sesion) -> Respuesta:
        texto = (self._leer_campos(s.campos_formulario) if s.campos_formulario else
                 "Todavía no tengo un formulario verificado. Primero necesitamos localizarlo.")
        return self._responder(s, texto, CONSULTAR_CAMPOS)

    def _explicar_bloqueo(self, s: Sesion, *, enfocar: bool = False) -> Respuesta:
        if enfocar:
            return self._responder(s, "Te llevo a la pestaña del Ayuntamiento para que revises el aviso. "
                                   "No he aceptado nada.", "bloqueo_municipal", "enfocar_portal_municipal")
        detalle = {
            "identificacion": "El portal municipal pide iniciar sesión.",
            "verificacion": "El portal municipal pide que completes una verificación.",
            "condicion": "El portal municipal muestra una condición que debes revisar.",
            "aviso": "El portal municipal muestra un aviso antes de continuar.",
        }[s.bloqueo_municipal]
        return self._responder(s, detalle + " No he aceptado nada ni enviado la solicitud. "
                               "Di «muéstrame el formulario» o pulsa «Revisar en el portal» para ver esa pestaña.",
                               "bloqueo_municipal")

    @staticmethod
    def _aviso_vigente(s: Sesion) -> bool:
        return bool(s.aviso_municipal and s.apertura_municipal and time.monotonic() < s.aviso_municipal[3])

    def _preguntar_aviso(self, s: Sesion) -> Respuesta:
        if not self._aviso_vigente(s):
            s.aviso_municipal = None
            s.confirmacion_aviso = False
            return self._explicar_bloqueo(s, enfocar=True)
        _, texto, boton, _ = s.aviso_municipal
        s.confirmacion_aviso = True
        permiso = ("¿Me autorizas a cerrar el aviso e intentar mostrar el formulario? "
                   "Cerrar el aviso no declara que cumplas los requisitos. "
                   if normalizar_respuesta(boton) == "cerrar aviso" else
                   f"¿Me autorizas a pulsar «{boton}» solo para ver el formulario? ")
        return self._responder(s, f"El Ayuntamiento muestra este aviso: «{texto}». " + permiso +
                               "No enviaré la solicitud. Responde sí o no.", "confirmar_aviso_municipal")

    def informar_bloqueo_municipal(self, s: Sesion, apertura: str, bloqueo: str,
                                  aviso: tuple[str, str, str] | None = None) -> Respuesta | None:
        if (s.estado != Estado.PORTAL_LOCALIZADO or not s.listado_municipal
                or s.apertura_municipal != apertura
                or bloqueo not in {"identificacion", "verificacion", "condicion", "aviso"}):
            return None
        s.bloqueo_municipal = bloqueo
        s.confirmacion_aviso = False
        s.aviso_municipal = None
        if aviso and bloqueo in {"condicion", "aviso"}:
            aviso_id, texto, boton = aviso
            if (texto.strip() and len(texto) <= 420 and
                    normalizar_respuesta(boton) in {"aceptar", "acceptar", "continuar", "confirmar", "cerrar aviso"}):
                s.aviso_municipal = (aviso_id, texto, boton, time.monotonic() + 115)
                return self._preguntar_aviso(s)
        return self._explicar_bloqueo(s)

    def recibir_formulario_municipal(self, s: Sesion, apertura: str, campos: tuple[str, ...]) -> Respuesta | None:
        if s.estado != Estado.PORTAL_LOCALIZADO or not s.listado_municipal or s.apertura_municipal != apertura:
            return None
        s.apertura_municipal = None
        s.bloqueo_municipal = None
        s.aviso_municipal = None
        s.confirmacion_aviso = False
        s.campos_formulario = tuple(dict.fromkeys(" ".join(c.split()) for c in campos if c.strip()))
        if not s.campos_formulario:
            return self._responder(s, "No he podido verificar el formulario municipal de esta actividad. "
                                   "Puedes decir «abre el formulario» para volver a intentarlo.", "formulario_no_verificado")
        s.listado_municipal = False
        s.url_portal = None
        return self._mostrar_formulario(s)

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

    def _aplicar_preferencia(self, s: Sesion, texto: str, filtros: dict[str, Any]) -> Respuesta:
        s.peticion = f"{s.peticion}. Preferencia: {texto}"
        s.filtros.update(filtros)
        return self._buscar(s)

    def _pedir_aclaracion_filtros(self, s: Sesion, nueva_peticion: bool, motivo: str) -> Respuesta:
        # No dejar enlaces, campos ni permisos de la propuesta anterior.
        if nueva_peticion:
            self._reiniciar_busqueda(s)
        else:
            self._desvincular_propuesta(s)
        s.estado = Estado.ESPERA_PREFERENCIA
        return self._responder(s, "No he podido interpretar esa preferencia con seguridad. ¿Puedes decirme de nuevo qué actividad o requisito te interesa?", motivo)

    # --- recogida de datos personales (solo en memoria; ver datos.py) -----------------------

    @staticmethod
    def _campo_por_etiqueta(etiqueta: str) -> str | None:
        alias = {"nombre completo": "nombre_completo", "nombre": "nombre", "primer apellido": "primer_apellido",
                 "segundo apellido": "segundo_apellido", "dni": "dni", "nif": "dni", "nif nie cif": "dni",
                 "telefono": "telefono", "telefono de contacto": "telefono", "telefono movil": "telefono",
                 "email": "email", "correo electronico": "email", "e mail": "email"}
        return alias.get(normalizar_respuesta(etiqueta))

    def _campos_compatibles(self, s):
        return list(dict.fromkeys(campo for etiqueta in s.campos_formulario
                                  if (campo := self._campo_por_etiqueta(etiqueta)) is not None))

    def _oferta(self, s) -> str:
        return " ¿Quieres que te ayude a preparar tus datos?" if self.recoger_datos and self._campos_compatibles(s) else ""

    @staticmethod
    def _campo(campo: str) -> tuple[str, str, str, str]:
        return next(c for c in CAMPOS_SOLICITUD if c[0] == campo)

    def _borrar_datos(self, s: Sesion) -> Respuesta:
        habia = s.olvidar_datos()
        if s.estado in ESTADOS_DATOS or s.estado == Estado.DATOS_LISTOS:
            s.estado = Estado.PORTAL_LOCALIZADO
        return self._responder(s, "He borrado tus datos." if habia else "No tenía ningún dato tuyo guardado.",
                               "datos_borrados")

    def _pedir_autorizacion(self, s: Sesion) -> Respuesta:
        s.estado = Estado.ESPERA_AUTORIZACION_DATOS
        nombres = ", ".join(self._campo(c)[3] for c in self._campos_compatibles(s))
        return self._responder(s, f"Para preparar la solicitud necesito tu {nombres}. Solo los usaré en esta "
                                  "conversación y los borraré al terminar. ¿Me autorizas a usarlos?")

    def _siguiente_campo(self, s: Sesion, prefijo: str = "") -> Respuesta:
        if s.campos_pendientes:
            s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
            return self._responder(s, prefijo + self._campo(s.campos_pendientes[0])[2])
        s.estado = Estado.DATOS_LISTOS
        recogidos = [c[3] for c in CAMPOS_SOLICITUD if c[0] in s.datos]
        resumen = "Ya tengo tu " + ", ".join(recogidos) if recogidos else "No tengo ningún dato tuyo"
        return self._responder(s, f"{resumen}. Puedes revisar el borrador aquí y no se ha enviado nada. "
                                  "Puedes decir «borra mis datos» cuando quieras.", "datos_listos")

    def _extraer_dato(self, s: Sesion, campo: str, texto: str) -> Any | None:
        """Valor validado por el extractor para el campo esperado, o None. La intención la fija el estado."""
        try:
            campo_extractor = "apellidos" if campo in {"primer_apellido", "segundo_apellido"} else campo
            r = self.extractor.extraer(texto, "proporcionar_dato", campo_esperado=campo_extractor, contexto=s.pregunta,
                                       confianza=None, fecha_referencia=self.reloj())
        except Exception:
            return None
        return r.datos.get(campo_extractor) if r.estado == "extraido" else None

    def _confirmar_dato(self, s: Sesion, campo: str, valor: Any) -> Respuesta:
        s.dato_pendiente = (campo, valor)
        s.estado = Estado.ESPERA_CONFIRMACION_DATO
        return self._responder(s, f"He entendido {leer_en_voz(campo, valor)}. ¿Es correcto?")

    def _intencion_busqueda_neutra(self, texto: str, literal: str) -> Prediccion | None:
        if not literal or literal in AFIRMATIVAS | NEGATIVAS | AGRADECIMIENTOS:
            return None
        # Solo el modelo puede reconocer una petición nueva; las respuestas
        # breves se excluyen porque no llevan consigo el objeto de la búsqueda.
        clasificar = getattr(self.clasificador, "clasificar_contextual", None)
        if clasificar is None:
            return None
        try:
            p = clasificar(texto, CONTEXTO_BUSQUEDA, revisar_ambiguedad=True)
            # Whisper no siempre añade el signo final. Solo repetimos la
            # lectura cuando el texto crudo no da una decisión fiable.
            limpio = texto.rstrip()
            if (p.confianza < self.confianza_minima and
                    p.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, CONSULTAR_CAMPOS, "cancelar_proceso")
                    and len(literal.split()) >= 3 and limpio[-1].isalnum()):
                p = clasificar(limpio + ".", CONTEXTO_BUSQUEDA, revisar_ambiguedad=True)
        except Exception:
            return None
        return p if p.intencion == "solicitar_actividad" and self.confianza_minima <= p.confianza <= 1 else None

    def _iniciar_peticion(self, s: Sesion, texto: str, pred: Prediccion,
                         filtros: dict[str, Any] | None) -> Respuesta:
        extraidos, motivo = self._extraer_filtros(s, texto, pred, filtros)
        if motivo:
            return self._pedir_aclaracion_filtros(s, True, motivo)
        self._reiniciar_busqueda(s)
        s.peticion = texto
        s.filtros = extraidos or {}
        return self._buscar(s)

    def _cambiar_desde_datos(self, s: Sesion, texto: str, literal: str) -> Respuesta | None:
        if self._intencion_busqueda_neutra(texto, literal) is None:
            return None
        # No usar el turno capturado como dato para una búsqueda, ni siquiera si
        # parece un cambio de intención: podría contener información personal.
        self._reiniciar_busqueda(s)
        s.estado = Estado.INICIO
        return self._responder(s, "Dejo el borrador anterior y sus datos. Dime de nuevo qué quieres buscar, "
                               "sin dictar datos personales.", "cambio_desde_datos")

    def _procesar_datos(self, s: Sesion, texto: str, literal: str) -> Respuesta:
        # La autorización se decide solo con frases literales; BETO no interviene.
        if s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            if literal in AUTORIZO:
                s.campos_pendientes = self._campos_compatibles(s)
                s.omitidos.clear()
                return self._siguiente_campo(s, "Gracias. ")
            if dice_no(literal):  # cualquier «no» es un rechazo; el permiso solo se concede con un sí claro
                s.estado = Estado.PORTAL_LOCALIZADO
                return self._responder(s, "De acuerdo, no usaré tus datos. Tienes la página por si la necesitas.",
                                       "datos_rechazados")
            return self._cambiar_desde_datos(s, texto, literal) or self._aclarar(s, "autorizacion_no_clara")
        # Los datos siguen sujetos al campo esperado y a su formato.
        try:
            pred = self.clasificador.clasificar(texto, s.pregunta)
            if math.isfinite(pred.confianza) and self.confianza_minima <= pred.confianza <= 1:
                if pred.intencion == "cancelar_proceso":
                    return self._cancelar(s)
                if pred.intencion == CONSULTAR_CAMPOS:
                    return self._consultar_campos(s)
        except Exception:
            pass
        if s.estado == Estado.ESPERA_CONFIRMACION_DATO:
            campo, _ = s.dato_pendiente
            if literal in ES_CORRECTO:
                s.datos[campo] = s.dato_pendiente[1]
                s.dato_pendiente = None
                s.campos_pendientes.remove(campo)
                return self._siguiente_campo(s, "Perfecto. ")
            valor = None if literal in NO_CORRECTO else self._extraer_dato(s, campo, texto)  # corrige dictando
            if valor is not None:
                return self._confirmar_dato(s, campo, valor)
            if literal in NO_CORRECTO or empieza_por_no(literal):
                s.dato_pendiente = None
                s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
                return self._responder(s, "Vale, repítelo, por favor.")
            return self._cambiar_desde_datos(s, texto, literal) or self._aclarar(s, "confirmacion_no_clara")
        campo = s.campos_pendientes[0]  # ESPERA_DATO
        if literal in OMITIR:
            s.omitidos.append(campo)
            s.campos_pendientes.pop(0)
            return self._siguiente_campo(s, "De acuerdo, lo omito. ")
        valor = self._extraer_dato(s, campo, texto)
        if valor is not None:
            return self._confirmar_dato(s, campo, valor)
        cambio = self._cambiar_desde_datos(s, texto, literal)
        if cambio is not None:
            return cambio
        s.intentos_dato += 1
        return self._responder(s, f"No he podido entender {self._campo(campo)[1]}. Repítelo despacio o di «saltar» para omitirlo.",
                               "dato_no_valido")

    def procesar(self, s: Sesion, texto: str,
                 filtros: dict[str, Any] | None = None) -> Respuesta:
        """Procesa una intervención de voz ya transcrita.

        Los filtros son atributos estructurados por un componente de extracción,
        no intenciones ni valores dictados sin verificar. No se persiste la sesión.
        """
        literal = normalizar_respuesta(texto)
        if s.estado == Estado.CANCELADO:
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
            return self._responder(s, "La búsqueda está cancelada. Dime qué quieres buscar cuando quieras.")
        if literal in CANCELACIONES:
            return self._cancelar(s)
        if literal in BORRAR_DATOS:
            s.confirmacion_apertura = False
            return self._borrar_datos(s)
        if s.estado == Estado.ESPERA_PREFERENCIA and literal in NEGATIVAS:
            return self._cancelar(s, nueva_busqueda=True)
        # Una negativa inequívoca nunca se convierte en una aceptación aunque
        # BETO cometa un error. No otorga permisos ni inicia una inscripción.
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            if literal in NEGATIVAS:
                return self._rechazar(s)
            # Un sí inequívoco responde a la propuesta activa: no depende de la
            # confianza de BETO y no concede permiso para abrir ni enviar nada.
            if literal in AFIRMATIVAS:
                return self._aceptar(s)
            if literal in AGRADECIMIENTOS or (s.peticion and literal == normalizar_respuesta(s.peticion)):
                return self._aclarar(s, "respuesta_ambigua")
        municipal = s.estado == Estado.PORTAL_LOCALIZADO and s.listado_municipal
        if s.confirmacion_aviso:
            s.confirmacion_aviso = False
            if municipal and self._aviso_vigente(s) and literal in CONFIRMACIONES_AVISO:
                aviso_id = s.aviso_municipal[0]
                s.aviso_municipal = None
                return self._responder(s, "Voy a continuar para intentar leer el formulario. "
                                       "No se enviará la solicitud.", "aviso_autorizado",
                                       "aceptar_aviso_municipal", aviso_id)
        referencia_actual = s.propuesta is not None and bool(REFERENCIA_ACTUAL.search(literal))
        esperaba_apertura = s.confirmacion_apertura
        if esperaba_apertura:
            # La confirmación solo vale en el turno inmediatamente posterior a la pregunta.
            s.confirmacion_apertura = False
            if municipal and not s.apertura_municipal and literal in CONFIRMACIONES_APERTURA:
                s.apertura_municipal = str(uuid4())
                return self._responder(s, "Estoy buscando el formulario para mostrarlo aquí.",
                                       "listado_municipal", "abrir_formulario_municipal")
            if municipal and (literal in NEGATIVAS or dice_no(literal)):
                return self._responder(s, "De acuerdo. No he abierto el formulario.", "apertura_rechazada")
        if not literal:
            return self._responder(s, "No he oído bien lo que has dicho. ¿Puedes repetirlo?", "texto_vacio")
        if esperaba_apertura and not referencia_actual:
            # La pregunta de permiso ya caducó. Otra petición válida se lee como
            # tal, no como una respuesta al permiso que acabamos de retirar.
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if s.estado in ESTADOS_DATOS:
            return self._procesar_datos(s, texto, literal)
        if s.estado == Estado.PORTAL_LOCALIZADO and PETICION_AVISO.fullmatch(literal):
            if not s.bloqueo_municipal or not s.apertura_municipal:
                return self._responder(s, "No hay un aviso municipal pendiente en esta solicitud.",
                                       "aviso_no_pendiente")
            if self._aviso_vigente(s):
                return self._preguntar_aviso(s)
            return self._responder(s, "Entiendo que quieres continuar tras el aviso. "
                                   "No he podido verificar un control que pueda pulsar sin aceptar otros términos. "
                                   "Te llevo a la pestaña para revisarlo.", "bloqueo_municipal", "enfocar_portal_municipal")
        if municipal and s.bloqueo_municipal:
            if literal in NEGATIVAS or dice_no(literal):
                s.apertura_municipal = None
                s.bloqueo_municipal = None
                s.aviso_municipal = None
                s.confirmacion_aviso = False
                return self._responder(s, "De acuerdo. No he aceptado nada. He cerrado este intento.",
                                       "apertura_rechazada")
            if literal in AFIRMATIVAS:
                return self._explicar_bloqueo(s)
        if municipal and (literal in NEGATIVAS or empieza_por_no(literal)):
            return self._responder(s, "De acuerdo. No iniciaré otra apertura.", "apertura_rechazada")
        oferta_datos = self.recoger_datos and s.estado == Estado.PORTAL_LOCALIZADO and bool(self._campos_compatibles(s))
        if oferta_datos and literal in AFIRMATIVAS:
            return self._pedir_autorizacion(s)
        if oferta_datos and literal in OFERTA_NO:
            return self._responder(s, "De acuerdo, no te pediré ningún dato. Puedes revisar el formulario.",
                                   "datos_rechazados")
        if s.estado == Estado.PORTAL_LOCALIZADO and (
            literal in AGRADECIMIENTOS or (s.peticion and literal == normalizar_respuesta(s.peticion))
        ):
            return self._siguiente_paso_portal(s)
        try:
            clasificar_contextual = getattr(self.clasificador, "clasificar_contextual", None)
            if clasificar_contextual:
                busqueda_abierta = s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA)
                contexto = (CONTEXTO_BUSQUEDA if busqueda_abierta else
                            CONTEXTO_BLOQUEO if s.bloqueo_municipal else s.pregunta)
                pred = clasificar_contextual(texto, contexto, municipal=municipal,
                                              revisar_ambiguedad=busqueda_abierta)
                # Una petición nueva fiable gana siempre. Cuando falta, prueba si una
                # búsqueda existente puede refinarse con un dato estructurado validado.
                if (s.estado == Estado.ESPERA_PREFERENCIA and s.peticion and self.extractor is not None
                        and pred.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, ABRIR_FORMULARIO,
                                                   CONSULTAR_CAMPOS, "cancelar_proceso")
                        and not (pred.intencion == "solicitar_actividad" and
                                 self.confianza_minima <= pred.confianza <= 1)):
                    preferencia = clasificar_contextual(texto, CONTEXTO_PREFERENCIA)
                    if (preferencia.intencion == "proporcionar_preferencia" and
                            CONFIANZA_PREFERENCIA_ESTRUCTURADA <= preferencia.confianza <= 1):
                        extraidos, motivo = self._extraer_filtros(s, texto, preferencia, filtros)
                        if extraidos and motivo is None:
                            return self._aplicar_preferencia(s, texto, extraidos)
            else:
                contexto = CONTEXTO_BLOQUEO if s.bloqueo_municipal else s.pregunta
                apertura = getattr(self.clasificador, "clasificar_apertura", None) if municipal else None
                pred = apertura(texto, contexto) if apertura else None
                if pred is None:
                    pred = self.clasificador.clasificar(texto, contexto)
        except Exception:
            return self._responder(s, "Ahora mismo no he podido interpretar la petición. ¿Lo intentamos otra vez?", "error_clasificador")
        # El contexto de una tarea en curso no puede bloquear indefinidamente
        # las peticiones nuevas. La segunda lectura no autoriza ni abre nada;
        # conserva las negativas, las consultas y las restricciones del primer pase.
        fase_ocupada = s.estado in (Estado.ESPERA_ACEPTACION, Estado.ACTIVIDAD_ACEPTADA,
                                    Estado.PORTAL_LOCALIZADO, Estado.DATOS_LISTOS)
        hay_peticion = (pred.intencion == "solicitar_actividad" and
                        CONFIANZA_PETICION_NUEVA <= pred.confianza <= 1)
        if fase_ocupada and not referencia_actual and not hay_peticion and pred.intencion not in (
            ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS, "cancelar_proceso"
        ) and not (s.estado == Estado.ESPERA_ACEPTACION and pred.intencion == "proporcionar_preferencia"
                   and self.confianza_minima <= pred.confianza <= 1):
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if (s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA) and pred.confianza < self.confianza_minima
                and pred.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, CONSULTAR_CAMPOS, "cancelar_proceso")
                and len(literal.split()) >= 3 and texto.rstrip()[-1].isalnum()):
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if s.campos_formulario and pred.intencion in (ACCION_NO_DISPONIBLE, "intencion_desconocida"):
            leer = getattr(self.clasificador, "clasificar_lectura", None)
            if leer:
                lectura = leer(texto)
                if lectura is not None:
                    return self._consultar_campos(s)
        if fase_ocupada and referencia_actual and pred.intencion in ("solicitar_actividad", "intencion_desconocida"):
            if s.estado == Estado.PORTAL_LOCALIZADO and texto.lstrip().startswith("¿"):
                return self._responder(s, "No tengo verificado ese detalle de la actividad. "
                                       "Puedo indicarte el siguiente paso o buscar otra cosa.", "detalle_no_verificado")
            if s.estado == Estado.PORTAL_LOCALIZADO:
                return self._siguiente_paso_portal(s)
            return self._aclarar(s, "referencia_a_propuesta")
        # La cabeza de diagnóstico se calibra por separado. Sus salidas nunca disparan una acción.
        umbral = (MIN_CONFIANZA_DIAGNOSTICO if pred.intencion in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA)
                  else self.confianza_minima)
        if not math.isfinite(pred.confianza) or not umbral <= pred.confianza <= 1:
            if s.estado == Estado.PORTAL_LOCALIZADO:
                return self._siguiente_paso_portal(s)
            if s.estado in (Estado.ESPERA_ACEPTACION, Estado.ACTIVIDAD_ACEPTADA, Estado.DATOS_LISTOS):
                return self._aclarar(s, "confianza_insuficiente")
            return self._responder(s, "No estoy seguro de qué necesitas. ¿Puedes decirlo con otras palabras?", "confianza_insuficiente")
        if pred.intencion == ACCION_NO_DISPONIBLE:
            return self._responder(s, "No puedo hacer pagos, enviar inscripciones ni guardar o compartir tus datos "
                                   "para hacer trámites. Puedo ayudarte a buscar la actividad y preparar el borrador.",
                                   ACCION_NO_DISPONIBLE)
        if pred.intencion == PETICION_AMBIGUA:
            return self._responder(s, "No he entendido a qué actividad o trámite te refieres. "
                                   "¿Puedes decirme su nombre o describirlo un poco?", PETICION_AMBIGUA)
        if pred.intencion == ABRIR_FORMULARIO:
            if not municipal:
                return self._responder(s, "No hay un formulario municipal pendiente de abrir.", "sin_apertura_pendiente")
            if s.bloqueo_municipal:
                return self._preguntar_aviso(s) if self._aviso_vigente(s) else self._explicar_bloqueo(s, enfocar=True)
            if s.apertura_municipal:
                return self._responder(s, "Sigo buscando el formulario municipal.", "formulario_en_curso")
            s.confirmacion_apertura = True
            return self._responder(s, "¿Confirmas que abra el formulario? Puede iniciar una reserva temporal. "
                                   "No se enviará ninguna solicitud. Responde sí o no.", "confirmar_apertura")
        if pred.intencion == CONSULTAR_CAMPOS:
            return self._consultar_campos(s)
        if oferta_datos and empieza_por_no(literal):
            return self._responder(s, "De acuerdo, no te pediré ningún dato. Puedes revisar el formulario.",
                                   "datos_rechazados")
        if pred.intencion == "intencion_desconocida" and literal in {"mmm", "eh", "ah", "um"}:
            return self._aclarar(s, "respuesta_ambigua")
        if pred.intencion == "intencion_desconocida" and s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION):
            return self._responder(s, "Eso queda fuera de lo que puedo hacer. Puedo ayudarte a buscar actividades, "
                                   "formularios de inscripción o información sobre trámites.", "peticion_fuera_de_alcance")
        if pred.intencion == "cancelar_proceso":
            return self._cancelar(s)
        # Una petición nueva cierra el asunto anterior y empieza otra búsqueda (la rama de
        # solicitar_actividad reinicia propuesta y portal); sin esto la sesión quedaría atascada.
        # Se exige confianza alta: tras el portal, un "gracias" suelto sale como petición con ~0,7.
        nueva_peticion = (pred.intencion == "solicitar_actividad" and pred.confianza >= CONFIANZA_PETICION_NUEVA
                          and literal not in AFIRMATIVAS and literal not in NEGATIVAS)
        if s.estado == Estado.DATOS_LISTOS and not nueva_peticion:
            return self._aclarar(s, "datos_listos")
        if s.estado == Estado.PORTAL_LOCALIZADO and not nueva_peticion:
            return self._siguiente_paso_portal(s)
        if s.estado == Estado.ACTIVIDAD_ACEPTADA and not nueva_peticion:
            # El traspaso se emite una sola vez; una nueva intervención no lo
            # repite ni autoriza acciones posteriores.
            return self._responder(s, "La actividad ya está elegida. Falta localizar y verificar el formulario.",
                                   "fase_pendiente")
        if pred.intencion == "solicitar_actividad":
            if literal in AFIRMATIVAS or literal in NEGATIVAS:
                return self._aclarar(s, "intencion_incoherente")
            return self._iniciar_peticion(s, texto, pred, filtros)
        if pred.intencion == "proporcionar_preferencia" and s.estado in (
            Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION
        ):
            if not s.peticion:
                return self._aclarar(s, "falta_peticion_inicial")
            extraidos, motivo = self._extraer_filtros(s, texto, pred, filtros)
            if motivo:
                return self._pedir_aclaracion_filtros(s, False, motivo)
            return self._aplicar_preferencia(s, texto, extraidos or {})
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            if pred.intencion == "rechazar_actividad" and literal not in AFIRMATIVAS:
                return self._rechazar(s)
            if pred.intencion == "aceptar_actividad":
                # BETO puede confundir una preferencia breve de fecha u hora con un sí.
                # Solo se recupera si el extractor devuelve filtros claros y ningún dato personal.
                if s.peticion and self.extractor is not None and not empieza_por_no(literal):
                    datos_preferencia = Prediccion("proporcionar_preferencia", pred.confianza)
                    extraidos, motivo = self._extraer_filtros(s, texto, datos_preferencia, None)
                    if extraidos and motivo is None:
                        return self._aplicar_preferencia(s, texto, extraidos)
        # Incluye intenciones de datos, confirmaciones, permisos y desconocida.
        return self._aclarar(s, "intencion_no_permitida_en_estado")
