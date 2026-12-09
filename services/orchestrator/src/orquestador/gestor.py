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
    peticion: str = ""
    filtros: dict[str, Any] = field(default_factory=dict)
    propuesta: Propuesta | None = None
    tipos_rechazados: set[str] = field(default_factory=set)
    url_portal: str | None = None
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

    def como_dict(self) -> dict[str, Any]:
        dato = asdict(self)
        dato["estado"] = self.estado.value
        return dato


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
CANCELACIONES = {"cancelar", "cancela", "quiero cancelar", "no quiero continuar"}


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
                    siguiente: str | None = None) -> Respuesta:
        s.pregunta = texto
        return Respuesta(s.id, s.estado, texto, s.propuesta, siguiente, motivo, s.url_portal)

    def _cancelar(self, s: Sesion) -> Respuesta:
        s.estado = Estado.CANCELADO
        s.peticion = ""
        s.filtros.clear()
        s.propuesta = None
        s.url_portal = None
        s.tipos_rechazados.clear()
        borrados = s.olvidar_datos()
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
                # Sin portal verificado no hay nada pendiente: se vuelve a admitir una búsqueda
                # (si no, la sesión quedaría atascada en "actividad aceptada").
                s.propuesta = None
                s.estado = Estado.ESPERA_PREFERENCIA
                return self._responder(s, "Has elegido la actividad, pero no he podido verificar su portal de inscripción. No se ha enviado ninguna solicitud.",
                                       localizacion.motivo)
            s.url_portal = localizacion.url
            s.estado = Estado.PORTAL_LOCALIZADO
            if p.tramite:
                return self._responder(s, f"Aquí tienes la página oficial de {p.nombre}. Puedes abrirla para hacer el trámite o pedir cita. No se ha enviado ninguna solicitud." + self._oferta(),
                                       siguiente="mostrar_portal")
            return self._responder(s, f"He localizado {p.nombre} en su portal de inscripción. Puedes consultar su inscripción. No se ha enviado ninguna solicitud ni se han confirmado plazas." + self._oferta(),
                                   siguiente="mostrar_portal")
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

    # --- recogida de datos personales (solo en memoria; ver datos.py) -----------------------

    def _oferta(self) -> str:
        return " Si quieres, puedo ayudarte a preparar tus datos para la solicitud. ¿Quieres?" if self.recoger_datos else ""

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
        nombres = ", ".join(c[3] for c in CAMPOS_SOLICITUD[:-1]) + " y " + CAMPOS_SOLICITUD[-1][3]
        return self._responder(s, f"Para preparar la solicitud necesito tu {nombres}. Solo los usaré en esta "
                                  "conversación y los borraré al terminar. ¿Me autorizas a usarlos?")

    def _siguiente_campo(self, s: Sesion, prefijo: str = "") -> Respuesta:
        if s.campos_pendientes:
            s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
            return self._responder(s, prefijo + self._campo(s.campos_pendientes[0])[2])
        s.estado = Estado.DATOS_LISTOS
        recogidos = [c[3] for c in CAMPOS_SOLICITUD if c[0] in s.datos]
        resumen = "Ya tengo tu " + ", ".join(recogidos) if recogidos else "No tengo ningún dato tuyo"
        return self._responder(s, f"{resumen}. Los conservo solo mientras dure esta conversación y no se ha "
                                  "enviado nada. Puedes decir «borra mis datos» cuando quieras.", "datos_listos")

    def _extraer_dato(self, s: Sesion, campo: str, texto: str) -> Any | None:
        """Valor validado por el extractor para el campo esperado, o None. La intención la fija el estado."""
        try:
            r = self.extractor.extraer(texto, "proporcionar_dato", campo_esperado=campo, contexto=s.pregunta,
                                       confianza=None, fecha_referencia=self.reloj())
        except Exception:
            return None
        return r.datos.get(campo) if r.estado == "extraido" else None

    def _confirmar_dato(self, s: Sesion, campo: str, valor: Any) -> Respuesta:
        s.dato_pendiente = (campo, valor)
        s.estado = Estado.ESPERA_CONFIRMACION_DATO
        return self._responder(s, f"He entendido {leer_en_voz(campo, valor)}. ¿Es correcto?")

    def _procesar_datos(self, s: Sesion, texto: str, literal: str) -> Respuesta:
        # La autorización se decide solo con frases literales; BETO no interviene.
        if s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            if literal in AUTORIZO:
                s.campos_pendientes = [c[0] for c in CAMPOS_SOLICITUD]
                s.omitidos.clear()
                return self._siguiente_campo(s, "Gracias. ")
            if dice_no(literal):  # cualquier «no» es un rechazo; el permiso solo se concede con un sí claro
                s.estado = Estado.PORTAL_LOCALIZADO
                return self._responder(s, "De acuerdo, no usaré tus datos. Tienes la página por si la necesitas.",
                                       "datos_rechazados")
            return self._aclarar(s, "autorizacion_no_clara")
        # En el resto, BETO solo vigila la cancelación; el valor lo decide el estado y su formato.
        try:
            pred = self.clasificador.clasificar(texto, s.pregunta)
            if (pred.intencion == "cancelar_proceso" and math.isfinite(pred.confianza)
                    and pred.confianza >= self.confianza_minima):
                return self._cancelar(s)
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
            return self._aclarar(s, "confirmacion_no_clara")
        campo = s.campos_pendientes[0]  # ESPERA_DATO
        if literal in OMITIR:
            s.omitidos.append(campo)
            s.campos_pendientes.pop(0)
            return self._siguiente_campo(s, "De acuerdo, lo omito. ")
        valor = self._extraer_dato(s, campo, texto)
        if valor is not None:
            return self._confirmar_dato(s, campo, valor)
        s.intentos_dato += 1
        return self._responder(s, f"No he podido entender {self._campo(campo)[1]}. Repítelo despacio o di «saltar» para omitirlo.",
                               "dato_no_valido")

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
        if literal in BORRAR_DATOS:
            return self._borrar_datos(s)
        # Una negativa inequívoca nunca se convierte en una aceptación aunque
        # BETO cometa un error. No otorga permisos ni inicia una inscripción.
        if s.estado == Estado.ESPERA_ACEPTACION and literal in NEGATIVAS:
            return self._rechazar(s)
        if not literal:
            return self._aclarar(s, "texto_vacio")
        if s.estado in ESTADOS_DATOS:
            return self._procesar_datos(s, texto, literal)
        if self.recoger_datos and s.estado == Estado.PORTAL_LOCALIZADO:
            if literal in AFIRMATIVAS:
                return self._pedir_autorizacion(s)
            if literal in OFERTA_NO or empieza_por_no(literal):
                return self._responder(s, "De acuerdo, no te pediré ningún dato. Tienes la página por si la necesitas.",
                                       "datos_rechazados")
        try:
            pred = self.clasificador.clasificar(texto, s.pregunta)
        except Exception:
            return self._aclarar(s, "error_clasificador")
        if (not math.isfinite(pred.confianza) or not 0 <= pred.confianza <= 1
                or pred.confianza < self.confianza_minima):
            return self._aclarar(s, "confianza_insuficiente")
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
            return self._responder(s, "Ya tienes el portal de inscripción. No se ha enviado ninguna solicitud.",
                                   "portal_ya_localizado")
        if s.estado == Estado.ACTIVIDAD_ACEPTADA and not nueva_peticion:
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
            s.olvidar_datos()  # una petición nueva no hereda los datos de la anterior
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
