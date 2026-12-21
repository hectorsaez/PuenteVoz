"""De la petición de actividad a la localización de su portal de inscripción."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from difflib import SequenceMatcher
from enum import Enum
from typing import Any, Callable, Protocol
from uuid import uuid4
import logging
import math
import re
import time
import unicodedata

from . import ubicacion
from .parecido import actividad_parecida
from .afirmaciones import es_si_en
from .muletillas import es_si_hablado, quitar_muletillas
from .lenguaje_dialogo import (AFIRMACION_AYUDA, CAMPOS_PREFERENCIA, CATEGORIA_ACTIVIDAD, CONDICION_PREFERENCIA, DIAS_SEMANA,
                              DUDA_SOBRE_ACTIVIDAD, INDICIO_REPETICION, PETICION_ABIERTA, PETICION_AYUDA_DATOS,
                              PETICION_FORMULARIO, PREFERENCIA_DIA, PREFERENCIA_LIBRE, PREFIJO_ACTIVIDAD, PREFIJO_PREFERENCIA,
                              PREGUNTA_CAMPOS, PREGUNTA_DESCRIPCION, PREGUNTA_HORARIO, PREGUNTA_LUGAR,
                              PREGUNTA_PLAZAS, PREGUNTA_PLAZO, PREGUNTA_PRECIO,
                              REFERENCIA_FORMULARIO, REPETIR_RESPUESTA, SALIDA_SIN_ACTIVIDAD, SEPARADOR_PREFERENCIA,
                              VOLVER_UN_PASO, familia_de_respuesta, para_voz)

from .datos import AYUDA_DATO, AYUDA_INSISTENTE, CORREGIR_SIN_CAMPO, PETICION_CORREGIR, campo_dicho, parece_dato
from .datos import (AUTORIZO, BORRAR_DATOS, CAMPOS_SOLICITUD, CONFIRMA_NOMBRE_COMPUESTO, ES_CORRECTO, LETRAS_EN_VOZ,
                    NO_CORRECTO, OFERTA_NO, OMITIR, dice_no, empieza_por_no, leer_en_voz)
from .formularios import CODIGOS, TIPOS_DICTABLES, CampoPortal, codigos_formulario
from . import compra_entradas as entradas
from . import cine


logger = logging.getLogger(__name__)
# Pasos del cine (cine, película, día y hora; nunca datos personales): el servidor lo activa con --cines-abc.
registro_cine = logging.getLogger("orquestador.cine")


class Estado(str, Enum):
    INICIO = "inicio"
    ESPERA_UBICACION = "espera_ubicacion"
    ESPERA_PREFERENCIA = "espera_preferencia"
    ESPERA_ACEPTACION = "espera_aceptacion"
    ACTIVIDAD_ACEPTADA = "actividad_aceptada"
    PORTAL_LOCALIZADO = "portal_localizado"
    ESPERA_AUTORIZACION_DATOS = "espera_autorizacion_datos"
    ESPERA_DATO = "espera_dato"
    ESPERA_CONFIRMACION_DATO = "espera_confirmacion_dato"
    DATOS_LISTOS = "datos_listos"
    BORRADOR_INCOMPLETO = "borrador_incompleto"
    CANCELADO = "cancelado"


# Estados en los que el usuario dicta datos personales: el registro --depurar no escribe su texto.
ESTADOS_DATOS = frozenset({Estado.ESPERA_AUTORIZACION_DATOS, Estado.ESPERA_DATO, Estado.ESPERA_CONFIRMACION_DATO})
ESTADOS_BORRADOR_FINALIZADO = frozenset({Estado.DATOS_LISTOS, Estado.BORRADOR_INCOMPLETO})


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
    municipio: str | None = None
    direccion: str | None = None
    horarios: tuple[str, ...] = ()
    descripcion: str | None = None
    precio_euros: float | None = None
    fecha_limite_inscripcion: str | None = None
    destino: str | None = None
    tipo_tramite: str | None = None
    entidad: str | None = None


@dataclass(frozen=True)
class ResultadoBusqueda:
    propuesta: Propuesta | None
    motivo: str
    candidata_aclaracion: Propuesta | None = None
    url_informacion: str | None = None
    # Para plazo_cerrado / plazo_no_abierto: {"nombres": [...], "fecha": "AAAA-MM-DD"}.
    detalle: dict[str, Any] | None = None


@dataclass(frozen=True)
class ResultadoLocalizacion:
    url: str | None
    motivo: str
    campos: tuple[str | tuple[str, str], ...] = ()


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
               tipos_rechazados: set[str], *, fichas_rechazadas: frozenset[str] = frozenset()) -> ResultadoBusqueda: ...

    def vigente(self, propuesta: Propuesta, filtros: dict[str, Any]) -> bool: ...


@dataclass
class Sesion:
    id: str = field(default_factory=lambda: str(uuid4()))
    estado: Estado = Estado.INICIO
    pregunta: str = field(default="", repr=False)
    texto_voz: str | None = field(default=None, repr=False)
    voz_lenta: bool = False
    contexto_modelo: str = field(default="", repr=False)
    familia_respuesta: tuple[str, str] | None = None
    intentos_dialogo: int = 0
    revision_dialogo: int = 0  # orden de las respuestas HTTP de una sesión
    peticion: str = ""
    categoria_pendiente: bool = False
    filtros: dict[str, Any] = field(default_factory=dict)
    preferencia_pendiente: str | None = None
    preferencias_omitidas: set[str] = field(default_factory=set)
    propuesta: Propuesta | None = None
    candidata_aclaracion: Propuesta | None = None
    tipos_rechazados: set[str] = field(default_factory=set)
    fichas_rechazadas: set[str] = field(default_factory=set)
    url_portal: str | None = None
    campos_formulario: tuple[str, ...] = ()
    mapa_campos: dict[str, str | None] = field(default_factory=dict)
    campos_extra: dict[str, CampoPortal] = field(default_factory=dict)
    listado_municipal: bool = False
    confirmacion_apertura: bool = False
    apertura_municipal: str | None = None
    fallo_apertura: str | None = None
    intentos_apertura: int = 0
    bloqueo_municipal: str | None = None
    aviso_municipal: tuple[str, str, str, float] | None = None
    confirmacion_aviso: bool = False
    oferta_datos_pendiente: bool = False
    # Datos personales dictados: solo en memoria y fuera del repr para no filtrarlos a un log.
    datos: dict[str, Any] = field(default_factory=dict, repr=False)
    dato_pendiente: tuple[str, Any] | None = field(default=None, repr=False)
    campos_pendientes: list[str] = field(default_factory=list)
    omitidos: list[str] = field(default_factory=list)
    intentos_dato: int = 0
    # Dónde busca el usuario (municipio, código postal, barrio). Se conserva entre búsquedas
    # de la misma sesión para no volver a preguntarlo; vive solo en memoria.
    ubicacion: dict[str, Any] = field(default_factory=dict, repr=False)
    ubicacion_preguntada: bool = False
    intentos_ubicacion: int = 0
    motivo_previo: str | None = None  # motivo de la última respuesta
    tema: str | None = None  # actividad de la que se habla, para recordarla en las respuestas
    actividad_corregida: bool = False  # el intérprete ya corrigió la actividad de esta petición
    quiere_recomendacion: bool = False  # pidió «recomiéndame algo»; se lista tras saber el lugar
    opciones_listadas: list[str] = field(default_factory=list)  # para «la primera», «la segunda»…
    # Inscripción desde el servidor (resolver_pagina/inscripcion.py). Una vez rellenada, la página
    # contiene datos personales: se cierra al olvidar los datos, al cambiar de búsqueda o al caducar.
    portal_servidor: Any = field(default=None, repr=False)
    declaraciones_pendientes: list[int] = field(default_factory=list)
    declaraciones_aceptadas: set[int] = field(default_factory=set)
    confirmacion_declaracion: bool = False
    confirmacion_envio: bool = False
    eligiendo_correccion: bool = False  # preguntó «¿qué dato quieres cambiar?»
    reclamados: set[str] = field(default_factory=set)  # obligatorios omitidos que ya se volvieron a pedir
    # Compra de entradas (compra_entradas.py): cantidad, día y hora elegidos en la página de compra.
    compra: entradas.CompraEnCurso | None = field(default=None, repr=False)
    # Ir al cine (cine.py): película, día y sesión elegidos por voz; las butacas las elige la persona.
    cine: cine.CineEnCurso | None = field(default=None, repr=False)
    # Página de butacas ya enseñada (para «ya he elegido las butacas»): película, cine, día y hora, enlace.
    # Tras «ya he elegido», «fase» dice qué se espera: «correo», «confirmar_correo» o «condiciones».
    cine_abierta: dict[str, Any] | None = field(default=None, repr=False)

    @property
    def recogiendo_datos(self) -> bool:
        # El correo para el cine también es un dato personal: el registro no debe verlo.
        return (self.estado in ESTADOS_DATOS or self.oferta_datos_pendiente
                or bool(self.cine_abierta and self.cine_abierta.get("fase")))

    def olvidar_datos(self) -> bool:
        """Borra todo dato personal de la sesión. Devuelve si había alguno."""
        habia = bool(self.datos or self.dato_pendiente or self.declaraciones_aceptadas)
        self.cerrar_portal()
        self.datos.clear()
        self.dato_pendiente = None
        self.campos_pendientes.clear()
        self.omitidos.clear()
        self.intentos_dato = 0
        return habia

    def cerrar_portal(self) -> None:
        """Cierra la página del portal (y con ella lo rellenado). La plaza reservada se libera."""
        portal, self.portal_servidor = self.portal_servidor, None
        self.declaraciones_pendientes.clear()
        self.declaraciones_aceptadas.clear()
        self.confirmacion_declaracion = self.confirmacion_envio = False
        self.reclamados.clear()
        self.compra = None
        if portal is not None:
            try:
                portal.cerrar()
            except Exception:
                pass


@dataclass(frozen=True)
class Respuesta:
    sesion_id: str
    estado: Estado
    texto: str = field(repr=False)
    propuesta: Propuesta | None = None
    siguiente_modulo: str | None = None
    motivo: str | None = None
    url_portal: str | None = None

    campos_formulario: tuple[str, ...] = ()
    apertura_municipal: str | None = None
    campos_confirmados: tuple[str, ...] = ()
    bloqueo_municipal: str | None = None
    aviso_autorizado: str | None = None
    valores_confirmados: dict[str, str] = field(default_factory=dict, repr=False)
    texto_voz: str | None = field(default=None, repr=False)
    campos_editables: tuple[str, ...] = ()
    # Una entrada recién comprada o apartada, para «Mis entradas» del dispositivo (solo en esa respuesta).
    entrada: dict[str, Any] | None = None
    # Lista anidada para la pantalla (cartelera, sesiones): [{titulo, elementos: [{texto, decir}]}]. Tocar un
    # elemento equivale a decir su «decir».
    lista: tuple[dict[str, Any], ...] = ()
    # Lo que la app escribe en la página del cine («Confirmar»): {correo, aceptar}. Solo en esa respuesta.
    rellenar: dict[str, Any] | None = field(default=None, repr=False)

    def como_dict(self) -> dict[str, Any]:
        dato = asdict(self)
        dato["estado"] = self.estado.value
        return dato


SALUDO = re.compile(r"(?:(?:hola|holi|buenas|buenos dias|buenas tardes|buenas noches|hey|oye|que tal|"
                    r"como estas|como esta|como te va|como va|que hay|saludos|puentevoz)\s*)+")


def es_saludo(texto: str) -> bool:
    return bool(SALUDO.fullmatch(normalizar_respuesta(texto)))


# Intérprete LLM: dónde puede intervenir y ante qué respuestas (nunca en la fase de datos).
ESTADOS_INTERPRETE = frozenset({"inicio", "espera_ubicacion", "espera_preferencia", "espera_aceptacion", "portal_localizado"})
MOTIVOS_INTERPRETE = frozenset({
    "confianza_insuficiente", "respuesta_ambigua", "peticion_ambigua", "intencion_no_permitida_en_estado",
    "intencion_incoherente", "falta_peticion_inicial", "abstencion_semantica", "extraccion_ambigua",
    "referencia_a_propuesta", "ubicacion_no_entendida", "peticion_fuera_de_alcance",
})
SIN_RESULTADO_INTERPRETABLE = frozenset({"mejor_tipo_no_disponible", "sin_oferta_disponible", "sin_referencia",
                                         "abstencion_semantica"})
GENERICAS_PETICION = {"quiero", "hacer", "apuntarme", "actividad", "actividades", "algo", "cosa", "cosas",
                      "curso", "cursos", "taller", "talleres", "clase", "clases", "gustaria", "busco", "ser"}


def palabras_distintivas_peticion(texto: str) -> set[str]:
    """Palabras con contenido; sin ellas («quiero hacer actividades») no hay nada que corregir."""
    return {p for p in normalizar_respuesta(texto).split() if len(p) >= 4 and p not in GENERICAS_PETICION}


def actividad_en_conversacion(peticion: str, titulo: str | None) -> str:
    """Reutiliza la mención breve de la persona cuando coincide con la actividad identificada."""
    originales = re.findall(r"[^\W_]+", peticion)
    consulta = [normalizar_respuesta(p) for p in originales]
    nombre = normalizar_respuesta(titulo or "").split()
    distintivas = palabras_distintivas_peticion(peticion)
    coincidencias = [b for b in SequenceMatcher(a=consulta, b=nombre, autojunk=False).get_matching_blocks()
                      if 0 < b.size <= 5 and distintivas.intersection(consulta[b.a:b.a + b.size])]
    if not coincidencias:
        return "esa actividad"
    bloque = max(coincidencias, key=lambda b: b.size)
    palabras = originales[bloque.a:bloque.a + bloque.size]
    anterior = consulta[bloque.a - 1] if bloque.a else ""
    if anterior in {"el", "la", "los", "las", "un", "una", "al", "del"}:
        palabras.insert(0, "el" if anterior in {"al", "del"} else anterior)
    return " ".join(palabras)


RECOMENDAR = re.compile(
    r"\b(recomienda\w*|recomendar\w*|recomendacion\w*|sugier\w+|sugerencia\w*|aconseja\w*|"
    r"que (hay|teneis|tienes|tienen|me ofreces|ofreceis|actividades hay|opciones hay)|"
    r"(varias|mas|otras|algunas) opciones|que mas (hay|tienes|teneis)|dime opciones|"
    r"no se (que|cual) (hacer|elegir|escoger)|sorprendeme|lo que tengas)\b")
ORDINALES = {"primer": 0, "primera": 0, "primero": 0, "segunda": 1, "segundo": 1,
             "tercera": 2, "tercero": 2, "tercer": 2, "ultima": -1, "ultimo": -1}


def pide_recomendacion(texto: str) -> bool:
    return bool(RECOMENDAR.search(normalizar_respuesta(texto)))


def ordinal(texto: str) -> int | None:
    palabras = normalizar_respuesta(texto).split()
    if len(palabras) > 5:
        return None
    return next((ORDINALES[p] for p in palabras if p in ORDINALES), None)


def lista_en_texto(elementos: list[str]) -> str:
    return elementos[0] if len(elementos) == 1 else ", ".join(elementos[:-1]) + " y " + elementos[-1]


# Respuestas que terminan en «¿Buscamos otra?» o «¿Te digo las que sí?».
OFRECE_OTRA = frozenset({"plazo_cerrado", "plazo_no_abierto", "varias_cerradas"})
OFERTAS_LOCALES = {
    "fuera_de_cobertura": "buscar la misma actividad en otro barrio o municipio",
    "sin_oferta_ubicacion": "buscar la misma actividad en otro barrio o municipio",
    "alternativas_misma_categoria": "ver actividades parecidas con inscripción abierta",
    "alternativas_otra_categoria": "ver actividades de otro tipo con inscripción abierta",
    "sin_plazas": "buscar otra actividad con inscripción abierta",
}
OFERTAS_CAMBIO_ZONA = {"fuera_de_cobertura", "sin_oferta_ubicacion"}
MESES_TEXTO = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre")


def fecha_en_texto(d: date, hoy: date | None = None) -> str:
    """«25 de mayo»; el año solo si no es el actual («10 de enero de 2027»)."""
    texto = f"{d.day} de {MESES_TEXTO[d.month - 1]}"
    return texto if hoy is not None and d.year == hoy.year else f"{texto} de {d.year}"


# En búsqueda abierta, la intención no debe cambiar por la redacción del último error.
CONTEXTO_BUSQUEDA = "¿En qué puedo ayudarte?"
CONTEXTO_PREFERENCIA = "¿Qué actividad, centro u horario te interesaría? Puedes cambiar la búsqueda."
CONFIANZA_PREFERENCIA_ESTRUCTURADA = .70
FILTROS_UBICACION = frozenset({"municipio", "zona", "distrito", "centro_id", "centro", "codigo_postal"})
LUGAR = FILTROS_UBICACION | {"barrio"}
CATEGORIAS_EN_VOZ = {"deporte": "actividades deportivas", "cultura": "actividades culturales", "taller": "talleres"}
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
# «Vale, me interesa», «Sí, claro, de acuerdo»: frases hechas solo de piezas afirmativas.
AFIRMACION_FUERTE = frozenset({"si", "vale", "claro", "venga", "interesa", "acuerdo", "apuntarme", "apuntame",
                               "perfecto", "adelante", "ok", "okey", "acepto"})
AFIRMACION_RELLENO = frozenset({"me", "de", "por", "favor", "gracias", "bueno", "pues", "quiero", "eso", "es",
                                "muy", "bien", "genial", "estupendo", "gustaria", "mucho", "esa", "actividad",
                                # entradas: «Sí, ese mismo», «Vale, quiero sacar la entrada», «Sí, quiero ir»
                                "ese", "mismo", "misma", "ir", "sacar", "comprar", "la", "las", "entrada", "entradas"})
NEGADORES = frozenset({"no", "nada", "tampoco", "otra", "otro", "nunca", "ni"})


def es_afirmacion(literal: str) -> bool:
    """Sí claro compuesto: todas las palabras son afirmativas o de relleno, hay al menos una
    afirmación fuerte y ninguna negación. «Vale, me interesa» sí; «no me interesa» o «vale, yoga» no."""
    palabras = set(literal.split())
    return (bool(palabras & AFIRMACION_FUERTE) and not palabras & NEGADORES
            and palabras <= AFIRMACION_FUERTE | AFIRMACION_RELLENO)


NEGATIVAS = {
    "no", "no gracias", "no me interesa", "no quiero", "otra", "esa no", "ese no", "esa clase no",
    "otra actividad", "otra opcion", "prefiero otra", "quiero otra actividad",
}
CAMBIAR_ACTIVIDAD = re.compile(r"(?:(?:quiero |prefiero |vamos a )?(?:hacer |buscar |probar )?|busca |busquemos )"
                              r"(?:otra actividad|otra cosa|algo distinto)")
RECHAZO_EXPLICITO = re.compile(
    r"no (?:quiero|me gusta|me interesa|me apetece) "
    r"(?:(?:hacer|ver|probar|seguir con|ir a(?:l)?|asistir a(?:l)?|apuntarme a(?:l)?|inscribirme en) )?(.+)"
)
CAMBIO_SIN_CONTINUACION = re.compile(
    r"(?:(?:mira|bueno|oye) )?(?:(?:ya )?(?:cambie|he cambiado) de idea|"
    r"(?:deja|dejemos|olvida(?:te de)?) (?:eso|esta actividad|esa actividad|la busqueda))"
)
AGRADECIMIENTOS = {"gracias", "muchas gracias", "muy amable", "se lo agradezco"}
CANCELACIONES = {"cancelar", "cancela", "quiero cancelar", "no quiero continuar"}
CONSULTAR_CAMPOS = "consultar_campos_formulario"
ABRIR_FORMULARIO = "abrir_formulario"
ACCION_NO_DISPONIBLE = "accion_no_disponible"
PETICION_AMBIGUA = "peticion_ambigua"
MIN_CONFIANZA_DIAGNOSTICO = 0.65
# La clasificación nunca concede permiso para operar en el portal.
CONFIRMACIONES_APERTURA = {"si", "si por favor", "si adelante", "confirmo", "si confirmo", "adelante",
                           "si apuntame", "apuntame", "si apuntame por favor", "apuntame por favor"}
CONFIRMACIONES_AVISO = CONFIRMACIONES_APERTURA | {"si acepto", "acepto"}
# Inscripción desde el servidor: solo frases literales; ningún modelo concede estos permisos.
TIPO_NIE = re.compile(r"\b(?:nie|soy extranjer[oa]|tarjeta de residencia|numero de extranjero)\b")
TIPO_NIF = re.compile(r"\bnif\b")
# PuenteVoz no maneja datos de tarjeta: al llegar al pago se detiene y la persona sigue por su cuenta.
TEXTO_TARJETA = ("No uso datos de tarjeta, así que no me los digas. El pago lo haces tú en la página; "
                 "yo no pago nada.")
TEXTO_PAGO = ("Ahora la página pide el pago. Ese paso lo haces tú: yo no manejo datos de tarjeta "
              "y no he pagado nada. Te muestro la página.")
TIPO_DOCUMENTO = re.compile(r"\btipo (?:de )?(?:documento|identificacion|doc)\b|\bdocumento de identidad\b")
CONFIRMACIONES_DECLARACION = {"si", "si es cierto", "es cierto", "si es verdad", "es verdad", "confirmo",
                              "si confirmo", "lo confirmo", "si lo confirmo", "si acepto", "acepto",
                              "si lo acepto", "si correcto", "correcto", "si claro", "claro que si",
                              "si lo he leido", "lo he leido", "si la he leido", "he leido", "si leido"}
CONFIRMACIONES_ENVIO = {"si", "si enviala", "enviala", "si envia", "si por favor", "si adelante",
                        "adelante", "confirmo", "si confirmo", "si apuntame", "apuntame", "si inscribeme",
                        "inscribeme", "si mandala", "mandala", "si compralas", "compralas", "si compralo",
                        "compralo", "si compra", "compra", "si sacalas", "sacalas", "si compra las entradas",
                        "si compralas por favor", "compralas por favor"}
PETICION_ENVIO = re.compile(r"(?:si )?(?:enviala|envia(?:la)? (?:la )?solicitud|mandala|apuntame(?: ya)?|"
                            r"inscribeme(?: ya)?|termina (?:la )?inscripcion)(?: por favor)?")
NOMBRES_SIN_CONFIRMACION = frozenset({"nombre", "nombre_completo", "apellidos", "primer_apellido",
                                     "segundo_apellido"})
UMBRAL_PETICION_EN_NOMBRE = .95
RECHAZO_USO_DATOS = re.compile(r"\bno (?:autorizo|te autorizo|te doy permiso|uses|guardes|almacenes)\b")
CONTEXTO_BLOQUEO = "El formulario no está disponible todavía. Puedes pedirme que te lo muestre."
# Comandos de control acotados al aviso actual, no sustituyen al clasificador
# de intenciones. Nunca se usan para autorizar otras operaciones.
RECHAZO_PORTAL = re.compile(
    r"\b(?:(?:mejor |prefiero )?no (?:(?:lo|la|me) )?(?:abras|aceptes|cierres|sigas|continues|muestres)|"
    r"no (?:quiero|hace falta que) (?:abrir(?:l[oa])?|aceptar(?:l[oa])?|cerrar|seguir|continuar|abras|aceptes)|"
    r"(?:mejor|prefiero) no (?:abrir(?:l[oa])?|aceptar(?:l[oa])?|seguir|continuar)|"
    r"deja(?:lo|la) cerrad[oa]|(?:ahora|todavia|aun|por el momento|por ahora|de momento) no)\b"
)
CORTE_DE_TAREA = re.compile(
    r"^(?:(?:por favor |me puedes |puedes ))?(?:cancela(?:r|lo|la)?|abandona(?:r|lo|la)?|"
    r"dejalo|dejala|para(?:r)?|no quiero (?:seguir|continuar))(?: |$)"
)
CORTESIA_AISLADA = re.compile(
    r"(?:muchas |muchisimas )?gracias(?: de verdad| por (?:la (?:ayuda|informacion)|"
    r"(?:explicar|contar|buscar)(?:me)?(?:lo|la)?))?|(?:te |se lo )agradezco(?: la ayuda)?"
)
PREFIJO_CAMBIO = re.compile(
    r"^\s*(?:pensandolo mejor|ahora que lo pienso|despues de pensarlo|"
    r"en (?:vez|lugar) de (?:eso|esto|lo anterior|ir alli|es[ae] (?:actividad|plan|propuesta))|"
    r"cambiando de (?:asunto|tema)|mejor dicho|por otra parte|"
    r"(?:he cambiado de idea|no era eso|sobre eso no|me he explicado mal|"
    r"dejemos (?:eso|(?:es[ae]|est[ae]) (?:plan|actividad|propuesta))|"
    r"(?:olvida(?:te de)?|deja|dejemos) (?:eso|lo (?:de|del) [^,.;:!?]+)))\s*[,.;:]\s*(.+)$"
)


def variantes_transcripcion(texto: str) -> tuple[str, ...]:
    """Variantes superficiales; conserva palabras, negaciones, tildes y nombres."""
    limpio = texto.strip()
    if not limpio:
        return ()
    mayuscula = re.sub(r"^([¿¡]*)([a-záéíóúüñ])", lambda m: m[1]+m[2].upper(), limpio, count=1)
    con_cierre = limpio + "." if limpio[-1].isalnum() else limpio
    normal = mayuscula + "." if mayuscula[-1].isalnum() else mayuscula
    return tuple(dict.fromkeys(t for t in (normal, mayuscula, con_cierre) if t != limpio))


INTERROGATIVOS = dict(zip(("que", "cual", "cuales", "quien", "quienes", "como",
                           "cuando", "donde", "cuanto", "cuanta", "cuantos", "cuantas"),
                          ("Qué", "Cuál", "Cuáles", "Quién", "Quiénes", "Cómo",
                           "Cuándo", "Dónde", "Cuánto", "Cuánta", "Cuántos", "Cuántas")))


def pregunta_de_transcripcion(texto: str) -> str | None:
    """Restaura una marca interrogativa probable sin agregar palabras ni acciones."""
    limpio = texto.strip()
    if "?" in limpio or "¿" in limpio or len(limpio.split()) < 4:
        return None
    inicio, resto = limpio.split(maxsplit=1)
    interrogativo = INTERROGATIVOS.get(normalizar_respuesta(inicio))
    return f"¿{interrogativo} {resto.rstrip('. ')}?" if interrogativo else None


# Normalización composicional: una acción de consulta con un documento como
# objeto directo. No reconoce intenciones por sí sola ni cambia el turno original.
VISTA_DOCUMENTO = re.compile(
    r"\b(?:revisar|consultar|examinar|inspeccionar|visualizar|ojear|mirar)"
    r"(?:\s+(?:ahora|primero|aquí))?\s+(?:(?:el|la|ese|esa|este|esta|un|una)\s+)?"
    r"(?:formulario|ficha|impreso|solicitud)(?:\s+(?:de (?:alta|inscripción)|municipal))?\b",
    re.IGNORECASE,
)
NEGACION_VISTA = re.compile(r"\b(?:no|nunca|tampoco|sin)\b", re.IGNORECASE)
OTRA_OPERACION = re.compile(
    r"\b(?:envi[aeo]\w*|mand[aeo]\w*|present[ae]\w*|rellen[ae]\w*|"
    r"complet[ae]\w*|pag[aeo]\w*|firm[aeo]\w*|confirm[aeo]\w*|guard[aeo]\w*)\b",
    re.IGNORECASE,
)


def reformular_vista_documento(texto: str) -> str | None:
    literal = normalizar_respuesta(texto)
    palabras = literal.split()
    if (not palabras or palabras[0] in INTERROGATIVOS or palabras[0] == "ya"
            or NEGACION_VISTA.search(texto) or OTRA_OPERACION.search(texto)):
        return None
    documento = VISTA_DOCUMENTO.search(texto)
    if not documento:
        return None
    anterior = normalizar_respuesta(texto[:documento.start()]).split()
    resto = normalizar_respuesta(texto[documento.end():]).split()
    # No equiparar referencias a otro trámite o a un documento ya tramitado
    # con el formulario que PuenteVoz tiene pendiente.
    if (anterior and anterior[-1] in {"al", "si", "tras", "cuando"}
            or resto and resto[0] in {"distinta", "distinto", "ajena", "ajeno", "anterior", "ya"}):
        return None
    return texto[:documento.start()] + "ver el formulario" + texto[documento.end():]


def clausula_nueva(texto: str) -> str | None:
    texto = re.sub(r"^\s*(?:mira|bueno|oye)\s*[,.;:]\s*", "", texto, flags=re.I)
    plano = "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c))
    cambio = PREFIJO_CAMBIO.fullmatch(plano.strip())
    if not cambio or len(cambio[1].split()) < 2:
        return None
    return re.split(r"[,.;:]", texto, maxsplit=1)[1].strip()


def es_cortesia(literal: str) -> bool:
    return literal in AGRADECIMIENTOS or bool(CORTESIA_AISLADA.fullmatch(literal))


def rechaza_el_paso(literal: str) -> bool:
    # Dudar o no recordar un nombre retira ese turno de permiso, sin cancelar la tarea.
    return literal in NEGATIVAS or bool(RECHAZO_PORTAL.search(literal))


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
                 recoger_datos: bool = False,
                 preguntar_ubicacion: bool = False,
                 interprete: Any = None,
                 portal: Any = None,
                 cines: Any = None,

                 interpretar_detalle: Callable[[str], str | None] | None = None):
        if not math.isfinite(confianza_minima) or not 0 <= confianza_minima <= 1:
            raise ValueError("La confianza mínima debe estar entre 0 y 1.")
        self.clasificador = clasificador
        self.recomendador = recomendador
        if recoger_datos and extractor is None:
            raise ValueError("Recoger datos exige un extractor.")
        self.extractor = extractor
        self.recoger_datos = recoger_datos
        # Antes de la primera búsqueda, pregunta dónde está el usuario para proponer lo más cercano.
        self.preguntar_ubicacion = preguntar_ubicacion
        # Intérprete LLM local de respaldo (opcional): solo traduce frases que no se entienden.
        self.interprete = interprete
        # Navegador del servidor para inscribir sin que la persona toque el portal (opcional).
        self.portal = portal
        # Cartelera y sesiones de los Cines ABC (resolver_pagina.cines_abc.CarteleraABC); None: sin cine.
        self.cines = cines
        self.localizador = localizador
        self.reloj = reloj
        self.interpretar_detalle = interpretar_detalle
        # Barrera operativa provisional, no umbral calibrado de BETO.
        self.confianza_minima = confianza_minima

    @staticmethod
    def crear_sesion() -> Sesion:
        return Sesion()

    def _responder(self, s: Sesion, texto: str, motivo: str | None = None,
                    siguiente: str | None = None, aviso_autorizado: str | None = None,
                    *, texto_usuario: str | None = None, detallado: bool = False,
                    ofrecer_datos: bool = False, texto_voz: str | None = None) -> Respuesta:
        oferta = (" ¿Me autorizas a usar tus datos solo en esta conversación para preparar el borrador?"
                  if ofrecer_datos else "")
        s.contexto_modelo = texto + oferta
        s.motivo_previo = motivo
        familia = familia_de_respuesta(motivo, siguiente, s.estado.value)
        s.intentos_dialogo = (s.intentos_dialogo + 1 if familia == s.familia_respuesta else 1) if familia else 0
        s.familia_respuesta = familia
        texto = para_voz(texto_usuario if texto_usuario is not None else texto,
                         motivo, siguiente, s.estado.value, s.intentos_dialogo,
                         pendiente=bool(s.apertura_municipal), bloqueado=bool(s.bloqueo_municipal),
                         detallado=detallado, tema=s.tema)
        texto += oferta
        s.pregunta = texto
        s.texto_voz = texto_voz + oferta if texto_voz else None
        s.oferta_datos_pendiente = ofrecer_datos
        s.voz_lenta = False
        return self._respuesta(s, motivo, siguiente, aviso_autorizado)

    def _respuesta(self, s: Sesion, motivo: str | None, siguiente: str | None = None,
                   aviso_autorizado: str | None = None) -> Respuesta:
        confirmados = tuple(etiqueta for etiqueta in s.campos_formulario
                            if Orquestador._codigo_campo(s, etiqueta) in s.datos)
        valores = {etiqueta: valor for etiqueta in confirmados
                   if CampoPortal.leer(etiqueta).obligatorio
                   and (valor := Orquestador._valor_para(s, etiqueta)) is not None}
        ocultar_url = siguiente != "mostrar_portal" and (
            s.fallo_apertura or (s.listado_municipal and motivo in {"repetir_respuesta", "detalle_actividad"}))
        url = None if ocultar_url else s.url_portal
        return Respuesta(s.id, s.estado, s.pregunta, s.propuesta, siguiente, motivo, url,
                         s.campos_formulario, s.apertura_municipal, confirmados, s.bloqueo_municipal,
                         aviso_autorizado, valores_confirmados=valores, texto_voz=s.texto_voz,
                         campos_editables=self.campos_editables(s))

    def _repetir(self, s: Sesion, *, despacio: bool) -> Respuesta:
        if s.confirmacion_aviso and not self._aviso_vigente(s):
            s.confirmacion_aviso = False
            return self._explicar_bloqueo(s)
        s.pregunta = s.pregunta or CONTEXTO_BUSQUEDA
        s.voz_lenta = despacio or s.voz_lenta
        return self._respuesta(s, "repetir_respuesta")

    @staticmethod
    def _desvincular_propuesta(s: Sesion) -> None:
        s.propuesta = None
        s.candidata_aclaracion = None
        s.url_portal = None
        s.campos_formulario = ()
        s.mapa_campos.clear()
        s.campos_extra.clear()
        s.listado_municipal = False
        s.apertura_municipal = None
        s.fallo_apertura = None
        s.intentos_apertura = 0
        s.bloqueo_municipal = None
        s.aviso_municipal = None
        s.confirmacion_aviso = False
        s.confirmacion_apertura = False
        s.oferta_datos_pendiente = False
        s.preferencia_pendiente = None
        s.cerrar_portal()

    def _reiniciar_busqueda(self, s: Sesion) -> bool:
        self._desvincular_propuesta(s)
        s.peticion = ""
        s.categoria_pendiente = False
        s.actividad_corregida = False
        s.filtros.clear()
        s.preferencias_omitidas.clear()
        s.tipos_rechazados.clear()
        s.fichas_rechazadas.clear()
        s.opciones_listadas.clear()
        s.quiere_recomendacion = False
        s.cine = None
        s.cine_abierta = None
        return s.olvidar_datos()

    def _cancelar(self, s: Sesion, *, nueva_busqueda: bool = False) -> Respuesta:
        if s.estado == Estado.ESPERA_UBICACION and not s.ubicacion:
            s.ubicacion_preguntada = False
        s.estado = Estado.INICIO if nueva_busqueda else Estado.CANCELADO
        borrados = self._reiniciar_busqueda(s)
        s.tema = None
        if nueva_busqueda:
            return self._responder(s, "De acuerdo. ¿En qué más puedo ayudarte?", "busqueda_descartada")
        return self._responder(s, "De acuerdo, he cancelado la búsqueda. No se realizará ninguna inscripción."
                                  + (" He borrado tus datos." if borrados else ""))

    def _aclarar(self, s: Sesion, motivo: str) -> Respuesta:
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta and s.propuesta.tramite:
            texto = f"¿Quieres que te muestre la página de {s.propuesta.nombre}? Puedes decir sí, no, o pedir otra cosa."
        elif s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            texto = f"¿Te interesa {s.propuesta.nombre}? Dime sí o no."
        elif s.estado == Estado.ESPERA_PREFERENCIA:
            texto = "¿Qué actividad, centro u horario te interesaría? Puedes cambiar la búsqueda."
        elif s.estado == Estado.ACTIVIDAD_ACEPTADA:
            texto = "La actividad está elegida. Falta localizar y verificar el formulario."
        elif s.estado == Estado.PORTAL_LOCALIZADO:
            texto = "No he entendido qué necesitas. ¿Quieres revisar la inscripción, preguntar por la actividad o buscar otra?"
        elif s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            texto = "¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no."
        elif s.estado == Estado.ESPERA_DATO and s.campos_pendientes:
            texto = f"{self._campo(s, s.campos_pendientes[0])[2]} También puedes decir «saltar» para omitirlo."
        elif s.estado == Estado.ESPERA_CONFIRMACION_DATO:
            texto = "¿Es correcto lo que he entendido? Puedes decir sí o no."
        elif s.estado == Estado.BORRADOR_INCOMPLETO:
            return self._resumir_borrador(s)
        elif s.estado == Estado.DATOS_LISTOS:
            texto = "Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa."
        else:
            texto = "¿Qué actividad te gustaría realizar?"
        return self._responder(s, texto, motivo)

    def _siguiente_paso_portal(self, s: Sesion) -> Respuesta:
        if s.fallo_apertura:
            return self._explicar_fallo_apertura(s)
        if s.bloqueo_municipal:
            return self._explicar_bloqueo(s)
        if s.campos_formulario:
            return self._responder(s, "El borrador está disponible para revisar.", "formulario_disponible",
                                   ofrecer_datos=self._puede_recoger_datos(s))
        if s.listado_municipal:
            return self._responder(s, "La actividad ya está elegida. Puedes pedirme que te muestre el formulario.",
                                   "listado_municipal",
                                   texto_usuario="¿Quieres ver la ficha de inscripción, preguntar algo de la actividad o buscar otra?")
        return self._responder(s, "Ya tienes la página para apuntarte. Aún no se ha enviado nada.",
                               "portal_ya_localizado")

    def _buscar(self, s: Sesion) -> Respuesta:
        self._desvincular_propuesta(s)
        s.opciones_listadas.clear()
        if (self.preguntar_ubicacion and "ubicacion" not in s.preferencias_omitidas
                and not s.ubicacion and not (LUGAR & s.filtros.keys())):
            encontrada = ubicacion.interpretar(s.peticion, en_peticion=True)
            if encontrada:
                s.ubicacion, s.ubicacion_preguntada = encontrada, True
        falta_ubicacion = (self.preguntar_ubicacion and not s.ubicacion_preguntada and not s.ubicacion
                           and not (LUGAR & s.filtros.keys()) and "ubicacion" not in s.preferencias_omitidas
                           and not ubicacion.es_tramite(s.peticion)
                           and not (s.peticion and getattr(self.recomendador, "sede_unica", lambda _: False)(s.peticion)))
        buscar_antes_de_preguntar = (falta_ubicacion and bool(s.peticion) and not s.quiere_recomendacion
                                    and "categoria_actividad" not in s.filtros and not s.categoria_pendiente
                                    and getattr(self.recomendador, "web", None) is not None)
        if falta_ubicacion and not buscar_antes_de_preguntar:
            return self._preguntar_ubicacion(s)
        s.estado = Estado.ESPERA_PREFERENCIA
        filtros = self._filtros_lugar(s)
        if s.quiere_recomendacion:
            return self._recomendar(s)
        varias = getattr(self.recomendador, "nombra_actividades", None)
        nombres = varias(s.peticion) if varias and s.peticion else []
        if len(nombres) >= 2:
            return self._varias(s, nombres, filtros)
        try:
            exclusiones = {"fichas_rechazadas": frozenset(s.fichas_rechazadas)} if s.fichas_rechazadas else {}
            faltantes = ()
            consultar_preferencias = getattr(self.recomendador, "preferencias", None)
            if self.extractor is not None and consultar_preferencias:
                otras = {"tipos_rechazados": frozenset(s.tipos_rechazados)} if s.tipos_rechazados else {}
                faltantes = consultar_preferencias(s.peticion, filtros, **exclusiones, **otras)
                omitir_zona = buscar_antes_de_preguntar or s.ubicacion_preguntada or bool(s.ubicacion)
                omitidas = s.preferencias_omitidas | ({"ubicacion"} if omitir_zona else set())
                s.preferencia_pendiente = next((p for p in faltantes if p not in omitidas), None)
                if s.preferencia_pendiente:
                    return self._preguntar_preferencia(s)
            resultado = self.recomendador.buscar(s.peticion, filtros, set(s.tipos_rechazados), **exclusiones)
        except Exception:
            logger.exception("Error en el recomendador (sesión %s)", s.id)
            return self._responder(s, "No he podido consultar las actividades. Puedes repetir o cancelar.",
                                   "error_recomendador")
        if buscar_antes_de_preguntar:
            propuesta = resultado.propuesta
            sede_fijada = propuesta is not None and (
                bool(propuesta.destino)
                or ("ubicacion" not in faltantes and bool(propuesta.centro or propuesta.direccion))
            )
            if not sede_fijada:
                return self._preguntar_ubicacion(s)
        municipio = filtros.get("municipio")
        if resultado.propuesta is None and (resultado.motivo == "actividad_sin_oferta_local" or (
                municipio not in (None, ubicacion.VALENCIA) and resultado.candidata_aclaracion is None
                and resultado.motivo in SIN_RESULTADO_INTERPRETABLE | {"no_encontrado", "municipio_no_verificado"})):
            s.tema = self._tema(s, resultado)
            actividad = actividad_en_conversacion(s.peticion, s.tema)
            lugar = self._nombre_zona(filtros)
            return self._responder(s, f"No he encontrado inscripciones abiertas para {actividad} en {lugar}. "
                                   "¿Quieres que busque la misma actividad en otro barrio o municipio?",
                                   "fuera_de_cobertura", detallado=True)
        sin_oferta_en_zona = (resultado.propuesta is None and resultado.candidata_aclaracion is None
                             and bool(FILTROS_UBICACION & filtros.keys()) and resultado.motivo in {
                                 "sin_oferta_categoria", "sin_oferta_disponible", "sin_referencia",
                                 "mejor_tipo_no_disponible", "sin_oferta_ubicacion", "abstencion_semantica",
                                 "no_encontrado", "municipio_no_verificado",
                             })
        if (not sin_oferta_en_zona and resultado.propuesta is None
                and resultado.motivo in SIN_RESULTADO_INTERPRETABLE and resultado.candidata_aclaracion is None):
            corregida = self._corregir_actividad(s)
            if corregida:
                return corregida
        s.tema = self._tema(s, resultado)
        if resultado.propuesta is None:
            s.url_portal = resultado.url_informacion
            texto = ("No he encontrado un resultado que pueda verificar para esa petición. "
                     "Puedes cambiar alguna preferencia o pedirme otra cosa.")
            if resultado.motivo == "plazo_no_abierto":
                texto = "El plazo de inscripción de la actividad que buscas aún no ha comenzado. ¿Quieres buscar otra actividad?"
            elif resultado.motivo == "plazo_cerrado":
                texto = "El plazo de inscripción de la actividad que buscas ya ha terminado. ¿Quieres buscar otra actividad?"
                if resultado.url_informacion:
                    texto = "El plazo de inscripción de esa convocatoria ya ha terminado. Puedes consultar la página de la actividad."
            elif resultado.motivo == "plazo_no_verificado":
                texto = "He encontrado la página de la actividad. Puedes consultar allí si hay inscripciones disponibles."
            elif resultado.motivo == "consulta_plaza":
                texto = "Puedes consultar por una plaza en el formulario de contacto del centro."
            elif resultado.motivo == "reserva_externa":
                texto = "Puedes consultar los horarios y reservar en la web del club. La disponibilidad se confirma allí."
            elif resultado.motivo == "abstencion_semantica":
                texto = "No he entendido bien el nombre de la actividad. ¿Puedes repetirlo o describirme qué quieres hacer?"
            elif resultado.motivo == "restriccion_no_soportada":
                texto = "No puedo verificar uno de los requisitos que has indicado. ¿Quieres buscar con otras preferencias?"
            elif resultado.motivo == "sin_oferta_categoria":
                categoria = CATEGORIAS_EN_VOZ.get(s.filtros.get("categoria_actividad"), "actividades de ese tipo")
                texto = f"No he encontrado inscripciones abiertas para {categoria} en el catálogo."
                if s.filtros.keys() - {"categoria_actividad"}:
                    texto = f"No he encontrado inscripciones abiertas para {categoria} con tus preferencias."
                if not FILTROS_UBICACION & s.filtros.keys():
                    texto += " ¿Qué otro tipo de actividad te apetece?"
            if sin_oferta_en_zona:
                s.preferencia_pendiente = "ubicacion"
                lugar = self._nombre_zona(filtros)
                if resultado.motivo != "sin_oferta_categoria":
                    actividad = actividad_en_conversacion(s.peticion, s.tema)
                    texto = f"No he encontrado inscripciones abiertas para {actividad} en {lugar}."
                else:
                    texto = f"No he encontrado inscripciones abiertas para {categoria} en {lugar} con tus preferencias."
                return self._responder(s, texto + " ¿Quieres que busque en otro barrio o municipio?",
                                       "sin_oferta_categoria" if resultado.motivo == "sin_oferta_categoria"
                                       else "sin_oferta_ubicacion")
            if resultado.motivo == "abstencion_semantica" and resultado.candidata_aclaracion is not None:
                candidata = resultado.candidata_aclaracion
                if self.interprete is not None:
                    lectura = self._interpretar(s, s.peticion, "¿Qué actividad busca la persona?",
                                                candidata=candidata.nombre)
                    if (lectura and lectura.tipo == "pedir_actividad"
                            and normalizar_respuesta(lectura.actividad) == normalizar_respuesta(candidata.nombre)):
                        return self._ofrecer_propuesta(s, candidata)
                s.candidata_aclaracion = candidata
                return self._preguntar_candidata(s, candidata)
            if resultado.detalle and resultado.motivo in ("plazo_cerrado", "plazo_no_abierto"):
                return self._responder(s, texto, resultado.motivo,
                                       texto_usuario=self._texto_plazo(resultado.motivo, resultado.detalle,
                                                                      resultado.url_informacion),
                                       detallado=True)
            return self._responder(s, texto, resultado.motivo)
        return self._ofrecer_propuesta(s, resultado.propuesta)

    def _tema(self, s: Sesion, resultado: ResultadoBusqueda) -> str | None:
        """Nombre corto de la actividad buscada, para recordarla si una frase posterior falla."""
        if resultado.propuesta is not None:
            return resultado.propuesta.nombre
        if resultado.detalle and resultado.detalle.get("nombres"):
            return resultado.detalle["nombres"][0]
        nombra = getattr(self.recomendador, "nombra_actividad", None)
        try:
            return nombra(s.peticion) if nombra and s.peticion else None
        except Exception:
            return None

    def _texto_plazo(self, motivo: str, detalle: dict[str, Any], url: str | None = None) -> str:
        # Frases cortas: pensadas para escucharse, sobre todo por personas mayores.
        nombres = detalle.get("nombres", [])[:2]
        lista = " y ".join(nombres) or "Esa actividad"
        try:
            fecha = fecha_en_texto(date.fromisoformat(detalle["fecha"]), self.reloj())
        except (KeyError, ValueError):
            fecha = None
        if motivo == "plazo_cerrado":
            cuando = f"cerró el {fecha}" if fecha else "ya cerró"
            siguiente = "Puedes consultar la página de la actividad." if url else "¿Buscamos otra?"
            return f"La inscripción de {lista} {cuando}. {siguiente}"
        cuando = f"abre el {fecha}" if fecha else "aún no ha abierto"
        return f"La inscripción de {lista} {cuando}. ¿Buscamos otra?"

    @staticmethod
    def _filtros_lugar(s: Sesion) -> dict[str, Any]:
        """Filtros de la búsqueda más el lugar donde vive el usuario.

        El municipio filtra. El barrio y el código postal de la persona van en `cerca_de`:
        solo ordenan por cercanía, no excluyen (a diferencia de la zona pedida, que sí filtra).
        Lo dicho en la petición («en Malilla») manda sobre la ubicación general.
        """
        if LUGAR & s.filtros.keys():
            return dict(s.filtros)
        cerca = {k: v for k, v in s.ubicacion.items() if k != "municipio"}
        municipio = {"municipio": s.ubicacion["municipio"]} if "municipio" in s.ubicacion else {}
        return {**municipio, **({"cerca_de": cerca} if cerca else {}), **s.filtros}

    @staticmethod
    def _nombre_zona(filtros: dict[str, Any]) -> str:
        if zona := filtros.get("zona") or filtros.get("centro"):
            return zona
        if distrito := filtros.get("distrito"):
            return f"el distrito de {distrito}"
        if codigo := filtros.get("codigo_postal"):
            return f"el código postal {codigo}"
        return filtros.get("municipio") or "la zona indicada"

    def _abiertas(self, s: Sesion, *, filtros: dict[str, Any] | None = None, **kwargs) -> list[dict[str, Any]]:
        abiertas = getattr(self.recomendador, "abiertas", None)
        try:
            if s.fichas_rechazadas:
                kwargs["fichas_rechazadas"] = frozenset(s.fichas_rechazadas)
            if s.tipos_rechazados:
                kwargs["tipos_rechazados"] = frozenset(s.tipos_rechazados)
            return abiertas(self._filtros_lugar(s) if filtros is None else filtros, **kwargs) if abiertas else []
        except Exception:
            logger.exception("Error al listar actividades abiertas (sesión %s)", s.id)
            return []

    def _recomendar(self, s: Sesion) -> Respuesta:
        """«Recomiéndame algo» / «¿qué hay?»: hasta tres actividades abiertas, la más cercana primero."""
        excluir = {s.propuesta.nombre} if s.propuesta else set()
        s.quiere_recomendacion = False
        self._desvincular_propuesta(s)
        s.estado = Estado.ESPERA_PREFERENCIA
        return self._mostrar_abiertas(s, self._abiertas(s, excluir=excluir))

    def _mostrar_abiertas(self, s: Sesion, opciones: list[dict[str, Any]]) -> Respuesta:
        opciones = opciones[:3]
        s.opciones_listadas = [o["nombre"] for o in opciones]
        if not opciones:
            return self._responder(s, "No he encontrado actividades con inscripción abierta que encajen con la búsqueda. "
                                   "¿Quieres cambiar alguna preferencia?",
                                   "recomendacion_vacia")
        con_lugar = bool(s.ubicacion) and all(o.get("centro") for o in opciones)
        partes = [f"{o['nombre']} en {o['centro']}" if con_lugar else o["nombre"] for o in opciones]
        inicio = "Cerca de ti tengo" if con_lugar else "Tengo abiertas"
        return self._responder(s, f"{inicio}: {lista_en_texto(partes)}. ¿Cuál te interesa?", "recomendacion",
                               detallado=True)

    def _alternativas_locales(self, s: Sesion) -> tuple[str | None, list[dict[str, Any]], list[dict[str, Any]]]:
        filtros = self._filtros_lugar(s)
        categoria = filtros.pop("categoria_actividad", None)
        abiertas = self._abiertas(s, filtros=filtros)
        if not abiertas:
            return None, [], []
        identificar = getattr(self.recomendador, "categoria_alternativa", None)
        if not categoria and identificar:
            categoria = identificar(s.peticion)
        mismo_tipo = self._abiertas(s, filtros={**filtros, "categoria_actividad": categoria}) if categoria else []
        nombres = {o["nombre"] for o in mismo_tipo}
        return categoria, mismo_tipo, [o for o in abiertas if o["nombre"] not in nombres]

    def _ofrecer_alternativas_locales(self, s: Sesion, *, descartar_categoria: bool = False) -> Respuesta:
        filtros = self._filtros_lugar(s)
        donde = f" en {self._nombre_zona(filtros)}" if FILTROS_UBICACION & filtros.keys() else ""
        categoria, mismo_tipo, otras = self._alternativas_locales(s)
        if mismo_tipo and not descartar_categoria:
            nombre = CATEGORIAS_EN_VOZ.get(categoria, "actividades parecidas")
            return self._responder(s, f"¿Quieres ver otras {nombre} con inscripción abierta{donde}?",
                                   "alternativas_misma_categoria", detallado=True)
        if otras:
            return self._responder(s, f"¿Quieres ver actividades de otro tipo con inscripción abierta{donde}?",
                                   "alternativas_otra_categoria", detallado=True)
        return self._cancelar(s, nueva_busqueda=True)

    def _cambiar_lugar(self, s: Sesion, lugar: dict[str, Any]) -> Respuesta:
        zona_solicitada = (s.estado == Estado.ESPERA_UBICACION and not s.quiere_recomendacion
                           or s.motivo_previo in OFERTAS_CAMBIO_ZONA | {"cambiar_zona"})
        if s.opciones_listadas and not s.peticion:
            s.quiere_recomendacion = True
        s.ubicacion, s.ubicacion_preguntada = lugar, True
        for clave_lugar in LUGAR:
            s.filtros.pop(clave_lugar, None)
        if zona_solicitada:
            if barrio := lugar.get("barrio"):
                s.filtros["zona"] = barrio
            elif cp := lugar.get("codigo_postal"):
                s.filtros["codigo_postal"] = cp
            if lugar and "municipio" in lugar:
                s.filtros["municipio"] = lugar["municipio"]
        return self._buscar(s)

    def _decidir_oferta_local(self, s: Sesion, aceptar: bool) -> Respuesta:
        motivo = s.motivo_previo
        if motivo == "sin_plazas":
            return self._recomendar(s) if aceptar else self._cancelar(s, nueva_busqueda=True)
        misma_categoria = motivo == "alternativas_misma_categoria"
        if motivo in OFERTAS_CAMBIO_ZONA:
            s.preferencia_pendiente = None
            if aceptar:
                return self._responder(s, "¿En qué barrio o municipio busco?", "cambiar_zona")
            return self._ofrecer_alternativas_locales(s)
        if aceptar:
            _, cercanas, otras = self._alternativas_locales(s)
            return self._mostrar_abiertas(s, cercanas if misma_categoria else otras)
        if misma_categoria:
            return self._ofrecer_alternativas_locales(s, descartar_categoria=True)
        return self._cancelar(s, nueva_busqueda=True)

    def _varias(self, s: Sesion, nombres: list[str], filtros: dict[str, Any]) -> Respuesta:
        """El usuario nombra varias actividades: decir cuáles están abiertas."""
        abiertas = self._abiertas(s, nombres=set(nombres))
        if len(abiertas) == 1:
            s.peticion = abiertas[0]["nombre"]
            return self._buscar(s)
        s.opciones_listadas = [o["nombre"] for o in abiertas[:3]]
        s.tema = None
        if not abiertas:
            return self._responder(s, f"{lista_en_texto(nombres[:3])} tienen la inscripción cerrada. "
                                      "¿Te digo las que están abiertas?", "varias_cerradas", detallado=True)
        return self._responder(s, f"De esas, tengo abiertas {lista_en_texto(s.opciones_listadas)}. "
                                  "¿Cuál prefieres?", "varias_abiertas", detallado=True)

    def _preguntar_ubicacion(self, s: Sesion) -> Respuesta:
        s.estado = Estado.ESPERA_UBICACION
        s.ubicacion_preguntada = True
        s.intentos_ubicacion = 0
        pregunta = ("¿En qué barrio o código postal vives?" if s.quiere_recomendacion
                    else "¿En qué barrio o municipio quieres buscar?")
        return self._responder(s, f"{pregunta} Si te da igual, dímelo.", "pedir_ubicacion")

    @staticmethod
    def _omitir_ubicacion(s: Sesion) -> None:
        s.ubicacion, s.ubicacion_preguntada = {}, True
        s.preferencias_omitidas.add("ubicacion")
        for campo in LUGAR:
            s.filtros.pop(campo, None)

    def _recibir_ubicacion(self, s: Sesion, texto: str, filtros: dict[str, Any] | None = None) -> Respuesta:
        if ubicacion.sin_preferencia(texto):
            self._omitir_ubicacion(s)
            return self._buscar(s)
        encontrada = ubicacion.solo_lugar(texto)
        if encontrada:
            return self._cambiar_lugar(s, encontrada)
        cambio = clausula_nueva(texto)
        consulta = cambio or texto
        literal = normalizar_respuesta(consulta)
        if (cambio or PREFIJO_ACTIVIDAD.search(literal)) and not empieza_por_no(literal):
            pred = self._intencion_busqueda_neutra(consulta, literal)
            if pred is not None:
                return self._iniciar_peticion(s, consulta, pred, filtros)
        if self.interprete is not None and (r := self._con_interprete(s, texto, s.pregunta, filtros)) is not None:
            return r
        encontrada = ubicacion.interpretar(texto)
        if encontrada:
            return self._cambiar_lugar(s, encontrada)
        s.intentos_ubicacion += 1
        if s.intentos_ubicacion >= 2:
            # No insistir: se busca sin ubicación.
            return self._buscar(s)
        return self._responder(s, "No te he entendido. Dime un barrio, un municipio o un código postal.",
                               "ubicacion_no_entendida")
    def _preguntar_preferencia(self, s: Sesion) -> Respuesta:
        campo = s.preferencia_pendiente
        return self._responder(s, CAMPOS_PREFERENCIA[campo], f"pedir_{campo}")

    def _volver_en_busqueda(self, s: Sesion) -> Respuesta:
        anterior = s.preferencia_pendiente
        self._desvincular_propuesta(s)
        s.estado = Estado.ESPERA_PREFERENCIA
        if anterior == "horario":
            s.preferencia_pendiente = "ubicacion"
            return self._preguntar_preferencia(s)
        if s.categoria_pendiente:
            return self._preguntar_tipo_actividad(s)
        return self._responder(s, "Seguimos con tu búsqueda. ¿Qué quieres cambiar de la actividad?",
                               "volver_a_busqueda")

    def _preguntar_candidata(self, s: Sesion, candidata: Propuesta) -> Respuesta:
        return self._responder(s, "No he podido identificar la actividad con seguridad.",
                               "abstencion_semantica",
                               texto_usuario=f"¿Te refieres a {candidata.nombre}?")

    def _ofrecer_propuesta(self, s: Sesion, p: Propuesta, *, identificada: bool = False) -> Respuesta:
        """Presenta la actividad, el lugar o la entidad y la fecha, cuando constan."""
        s.propuesta = p
        s.estado = Estado.ESPERA_ACEPTACION
        if p.tramite:
            return self._responder(s, f"He encontrado la página oficial de {p.nombre}. ¿Quieres que te la muestre?")
        pedido = s.ubicacion.get("barrio") or s.filtros.get("centro")
        cambia_centro = pedido and p.centro and ubicacion.clave(pedido) != ubicacion.clave(p.centro)
        partes = []
        if cambia_centro:
            # Pidió un barrio concreto y no hay esa actividad allí: decirlo antes de proponer otro centro.
            partes.append(f"En {pedido} no hay {p.nombre}.")
        sede = p.destino or p.centro or p.entidad
        tema = p.nombre
        if sede and not cambia_centro and f" {ubicacion.clave(sede)} " not in f" {ubicacion.clave(tema)} ":
            tema += f" en {sede}"
        partes.append(f"Te propongo {tema}.")
        if cambia_centro:
            partes.append(f"Lo organiza el centro {p.centro}." if p.destino else f"Es en {p.centro}.")
        if p.fecha_inicio:
            partes.append(f"Es el {self._fecha_propuesta(p.fecha_inicio)}.")
        partes.append("¿Quieres ver cómo apuntarte?" if identificada else "¿Te interesa?")
        texto = " ".join(partes)
        return self._responder(s, texto, texto_voz=texto)

    def _fecha_propuesta(self, valor: str) -> str:
        """«15 de enero de 2027» (sin el año si es el actual), mejor que «15/01/2027» para oírlo."""
        try:
            return fecha_en_texto(date.fromisoformat(valor), self.reloj())
        except (TypeError, ValueError):
            return valor

    @staticmethod
    def _precio_propuesta(p: Propuesta) -> str:
        if p.precio_euros is None:
            return ""
        return "Es gratis." if p.precio_euros == 0 else f"Cuesta {p.precio_euros:g} euros."

    def _plazo_propuesta(self, p: Propuesta) -> str:
        if not p.fecha_limite_inscripcion:
            return ""
        return f"Puedes apuntarte hasta el {self._fecha_propuesta(p.fecha_limite_inscripcion)}."

    @staticmethod
    def _lugar_propuesta(p: Propuesta) -> str:
        return (p.destino or ", ".join(dict.fromkeys(valor for valor in (p.centro, p.direccion) if valor))
                or p.municipio or "")

    def _horario_propuesta(self, p: Propuesta) -> str:
        if p.horarios:
            return ". ".join(h.rstrip(".") for h in p.horarios) + "."
        if p.fecha_inicio:
            return f"Es el {self._fecha_propuesta(p.fecha_inicio)}."
        return ""

    def _detalle_propuesta(self, s: Sesion, literal: str) -> Respuesta | None:
        for patron, detalle in ((PREGUNTA_DESCRIPCION, "descripcion"), (PREGUNTA_LUGAR, "lugar"),
                                (PREGUNTA_HORARIO, "horario"), (PREGUNTA_PRECIO, "precio"),
                                (PREGUNTA_PLAZO, "plazo"), (PREGUNTA_PLAZAS, "plazas")):
            if patron.fullmatch(literal):
                return self._responder_detalle(s, detalle)
        return None

    def _responder_detalle(self, s: Sesion, detalle: str) -> Respuesta | None:
        p = s.propuesta
        if p is None or p.tramite:
            return None
        if detalle == "descripcion":
            texto = p.descripcion or "La ficha solo indica el nombre de la actividad."
        elif detalle == "lugar":
            lugar = self._lugar_propuesta(p)
            texto = f"Es en {lugar}." if lugar else "La ficha no dice dónde es."
            if p.destino and p.centro:
                texto += f" Lo organiza el centro {p.centro}."
        elif detalle == "horario":
            texto = self._horario_propuesta(p)
            if not p.horarios:
                texto = f"{texto} La ficha no dice la hora.".strip()
        elif detalle == "precio":
            texto = self._precio_propuesta(p) or "No he podido confirmar el precio."
        elif detalle == "plazo":
            texto = self._plazo_propuesta(p) or "La ficha no dice hasta cuándo puedes apuntarte."
        elif detalle == "plazas":
            texto = " ".join(t for t in ("No puedo saber si quedan plazas.", self._plazo_propuesta(p)) if t)
        elif detalle == "repetir":
            return self._repetir(s, despacio=False)
        elif detalle == "inscripcion":
            return self._responder(s, "Puedo buscarte la página para apuntarte. ¿Quieres que la busque?",
                                   "orientacion_inscripcion")
        else:
            return None
        if s.estado == Estado.ESPERA_ACEPTACION:
            texto += " ¿Te interesa?"
        return self._responder(s, texto, "detalle_actividad")

    @staticmethod
    def _rechaza_tipo(p: Propuesta, literal: str) -> bool:
        if CAMBIAR_ACTIVIDAD.fullmatch(literal):
            return True
        negacion = RECHAZO_EXPLICITO.fullmatch(literal)
        if negacion is None:
            return False
        nombre = re.sub(r"^(?:(?:el|la|las|los) |clases? de |taller de )+", "", negacion[1])
        variantes = {normalizar_respuesta(p.tipo), normalizar_respuesta(p.nombre)}
        nombrada = palabras_distintivas_peticion(nombre)
        return nombre in variantes or any(
            nombrada and nombrada <= palabras_distintivas_peticion(variante) for variante in variantes
        )

    def _rechazar(self, s: Sesion, literal: str = "") -> Respuesta:
        if s.propuesta and self._rechaza_tipo(s.propuesta, literal):
            s.tipos_rechazados.add(s.propuesta.tipo)
            s.peticion = ""
            return self._recomendar(s)
        if s.propuesta:
            s.fichas_rechazadas.add(s.propuesta.id)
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
        if p.tipo_tramite in ("compra_entradas", "informacion_sin_venta_online"):
            return self._aceptar_entradas(s)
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
                return self._responder(s, "No he podido comprobar su página de inscripción. No he enviado nada.",
                                       localizacion.motivo)
            s.url_portal = localizacion.url
            s.estado = Estado.PORTAL_LOCALIZADO
            s.fallo_apertura = None
            self._registrar_campos(s, localizacion.campos)
            if s.campos_formulario:
                return self._mostrar_formulario(s)
            s.listado_municipal = localizacion.motivo == "listado_municipal"
            if s.listado_municipal:
                return self._preguntar_apertura(s)
            elif localizacion.motivo == "fuente_no_verificada":
                return self._responder(s, "Ahora no he podido comprobar la página de inscripción. "
                                       "Puedes consultar la ficha oficial desde este enlace.",
                                       localizacion.motivo, "mostrar_portal")
            elif localizacion.motivo == "requiere_identificacion":
                texto = "La página del Ayuntamiento pide entrar con usuario y contraseña."
            elif localizacion.motivo == "navegador_no_disponible":
                texto = "Ahora no puedo comprobar la página del Ayuntamiento."
            elif localizacion.motivo in {"portal_sin_respuesta", "formulario_no_verificado"}:
                s.intentos_apertura += 1
                s.fallo_apertura = ("portal_sin_respuesta" if localizacion.motivo == "portal_sin_respuesta"
                                    else "campos_no_verificados")
                return self._explicar_fallo_apertura(s)
            else:
                texto = "He encontrado la página, pero no he podido verificar el formulario de esta actividad."
            return self._responder(s, texto + " Puedes abrir la página. No se ha enviado ninguna solicitud.",
                                   localizacion.motivo, "mostrar_portal")
        return self._responder(s, f"De acuerdo. Has elegido {p.nombre}. El siguiente paso será localizar su formulario.",
                               siguiente="localizador_formulario")

    # --- compra de entradas (museos y eventos) -------------------------------------------------

    def _compra_en_servidor(self) -> bool:
        return bool(getattr(self.portal, "compra_entradas", False))

    def _aceptar_entradas(self, s: Sesion) -> Respuesta:
        """Museos y eventos con entrada: nunca se pasa por el localizador (que miraría la web real)."""
        p = s.propuesta
        s.url_portal = p.url_tramite
        if p.tipo_tramite == "informacion_sin_venta_online":
            s.estado = Estado.INICIO
            return self._responder(s, f"En la web de museos no se venden entradas en línea para {p.nombre}. "
                                   "Te muestro su página.", "sin_venta_online", "mostrar_portal")
        if not self._compra_en_servidor():
            s.estado = Estado.INICIO
            return self._responder(s, f"Las entradas de {p.nombre} se compran en su página. Te la muestro; "
                                   "yo no compro nada.", "compra_en_pagina", "mostrar_portal")
        s.estado = Estado.PORTAL_LOCALIZADO
        s.listado_municipal = True
        s.fallo_apertura = None
        return self._preguntar_apertura(s)

    def _abrir_compra(self, s: Sesion) -> Respuesta:
        p = s.propuesta
        try:
            sesion = self.portal.abrir_entradas(p.url_tramite, p.nombre)
        except Exception:
            sesion = None
        if sesion is None or sesion.estado.fase != "entradas":
            if sesion is not None:
                sesion.cerrar()
            s.apertura_municipal = None
            return self._responder(s, "No he podido abrir la página de compra. No he comprado nada.",
                                   "portal_no_disponible", "mostrar_portal")
        s.portal_servidor = sesion
        s.compra = entradas.CompraEnCurso.desde_pagina(sesion.info)
        # La apertura queda en la compra hasta llegar a los datos: así nadie la toma por un formulario pendiente.
        s.compra.apertura, s.apertura_municipal = s.apertura_municipal, None
        return self._pedir_cantidad(s)

    def _responder_lista(self, s: Sesion, texto: str, motivo: str, lista: list[dict]) -> Respuesta:
        return replace(self._responder(s, texto, motivo), lista=tuple(lista))

    def _pedir_cantidad(self, s: Sesion, prefijo: str = "") -> Respuesta:
        """Cuántas entradas y de qué tipo; los tipos, separados por precio en la pantalla."""
        respuesta = self._responder(s, prefijo + entradas.pregunta_cantidad(s.compra), "pedir_cantidad_entradas")
        return replace(respuesta, lista=tuple(entradas.lista_tipos(s.compra)))

    # --- Ir al cine (Cines ABC) -------------------------------------------------------------------
    # Primero el cine, luego su cartelera (solo la de ese cine), la película y la sesión; elegida la sesión, se
    # enseña la página de butacas del cine. Desde ahí la persona elige las butacas, confirma y paga sola: el
    # servidor no abre esa página.

    def _responder_cine(self, s: Sesion, texto: str, motivo: str, *, lista: list[dict] | tuple = (),
                        url: str | None = None, voz: str | None = None) -> Respuesta:
        s.estado = Estado.INICIO
        s.url_portal = url
        c = s.cine
        registro_cine.info("Cine: %s%s%s%s", motivo, f" · {cine.CINES.get(c.cine, (c.cine,))[0]}" if c and c.cine else "",
                           f" · {c.titulo}" if c and c.titulo else "", f" → {url}" if url else "")
        respuesta = self._responder(s, texto, motivo, "mostrar_portal" if url else None, detallado=True,
                                    texto_voz=voz)
        s.url_portal = None
        return replace(respuesta, lista=tuple(lista))

    def _empezar_cine(self, s: Sesion, texto: str, literal: str) -> Respuesta:
        self._reiniciar_busqueda(s)
        dichos = cine.cines_dichos(literal)
        cines = dichos or set(cine.CINES_VALENCIA)
        try:
            peliculas = self.cines.peliculas(cines)
        except Exception as error:
            logger.warning("Cines ABC: no se pudo leer la cartelera (%s).", type(error).__name__)
            return self._responder_cine(
                s, "Ahora mismo no puedo leer la cartelera de los Cines ABC. Te dejo su página para que la mires.",
                "cine_sin_cartelera", url="https://www.cinesabc.com/")
        if not peliculas:
            return self._responder_cine(s, f"No encuentro películas en cartelera en {cine.nombre_cines(cines)}.",
                                        "cine_sin_cartelera")
        s.cine = cine.CineEnCurso("cine", cines, peliculas)
        # «Quiero ver Dune en el cine»: si ya dice la película, se salta la cartelera.
        titulos = cine.elegir_pelicula(texto, s.cine.titulos())
        if titulos:
            return self._cine_titulos(s, titulos, literal)
        con_cartelera = {p.subdominio for p in peliculas}
        if len(con_cartelera) == 1:
            return self._mostrar_cartelera(s, next(iter(con_cartelera)))
        return self._preguntar_cine(s)

    def _preguntar_cine(self, s: Sesion, prefijo: str = "", titulo: str | None = None) -> Respuesta:
        """«¿A qué cine quieres ir?»: un botón por cine (con cuántas películas tiene, o la película elegida)."""
        c = s.cine
        c.fase, c.cine, c.titulo, c.sesiones, c.pendientes, c.dia = "cine", None, titulo, [], [], None
        peliculas = [p for p in c.peliculas if titulo is None or p.titulo == titulo]
        cines = [sub for sub in cine.CINES if any(p.subdominio == sub for p in peliculas)]
        nombres = cine.lista_en_texto([cine.CINES[sub][0] for sub in cines])
        if titulo:
            texto = f"{prefijo}{titulo} la ponen en {nombres}. ¿A qué cine quieres ir?"
        else:
            texto = f"{prefijo}¿A qué cine quieres ir? Tienes {nombres}."
        return self._responder_cine(s, texto, "cine_elegir_cine", lista=cine.lista_cines(peliculas, titulo))

    def _mostrar_cartelera(self, s: Sesion, subdominio: str, prefijo: str = "", *, leer: bool = False) -> Respuesta:
        c = s.cine
        c.fase, c.cine, c.candidatas, c.titulo, c.sesiones, c.pendientes, c.dia = (
            "pelicula", subdominio, [], None, [], [], None)
        nombre = cine.CINES.get(subdominio, (subdominio,))[0]
        texto = (f"{prefijo}En {nombre} hay {len(c.titulos())} películas en cartelera. "
                 "¿Cuál te gusta? Dime el título o tócala en la lista.")
        # Si la pide («muéstrame las recomendaciones», «léemelas»), también se leen los títulos.
        voz = (f"{prefijo}En {nombre} hay estas películas: {cine.lista_en_texto(c.titulos())}. ¿Cuál te gusta?"
               if leer else None)
        return self._responder_cine(s, texto, "cine_cartelera", lista=cine.lista_cartelera(c.del_cine()), voz=voz)

    def _turno_cine(self, s: Sesion, texto: str, literal: str) -> Respuesta | None:
        """Un turno dentro del cine. None: la frase no es del cine y sigue el diálogo normal."""
        c = s.cine
        if literal in CANCELACIONES or entradas.pide_cancelar(texto) or literal in BORRAR_DATOS:
            s.cine = None
            return self._cancelar(s)
        dichos = cine.cines_dichos(literal)
        if dichos and not dichos <= c.cines:  # otro cine u otra ciudad: se empieza con esa cartelera
            return self._empezar_cine(s, texto, literal)
        if c.fase != "cine" and cine.OTRO_CINE.search(literal):
            return self._preguntar_cine(s)
        if c.fase == "cine":
            titulos = cine.elegir_pelicula(texto, c.titulos()) if c.titulo is None else []
            if titulos:  # «Ahora los suegros son ellos en el Park»: película y cine a la vez
                return self._cine_titulos(s, titulos, literal)
            elegidos = [sub for sub in (dichos or ()) if any(p.subdominio == sub and (c.titulo is None
                        or p.titulo == c.titulo) for p in c.peliculas)]
            posicion = cine.ordinal_dicho(literal)
            if not elegidos and posicion is not None:  # «el primero»: en el orden en que se han dicho
                ofrecidos = [sub for sub in cine.CINES if any(p.subdominio == sub and (c.titulo is None
                             or p.titulo == c.titulo) for p in c.peliculas)]
                if -len(ofrecidos) <= posicion < len(ofrecidos):
                    elegidos = [ofrecidos[posicion]]
            if len(elegidos) == 1:
                c.intentos = 0
                if c.titulo:
                    c.cine = elegidos[0]
                    return self._cine_titulos(s, [c.titulo], literal)
                return self._mostrar_cartelera(s, elegidos[0])
            c.intentos += 1
            if c.intentos >= 3:
                s.cine = None  # no se insiste: se atiende la frase como una petición cualquiera
                return None
            return self._preguntar_cine(s, "No te he entendido. ", c.titulo)
        if c.fase == "pelicula" and cine.pide_lista(literal) and not cine.elegir_pelicula(texto, c.titulos()):
            if re.search(r"\bcines\b", literal) or c.cine is None:
                return self._preguntar_cine(s)
            return self._mostrar_cartelera(s, c.cine, leer=True)
        if c.fase == "cine" and cine.pide_lista(literal) and not dichos:
            return self._preguntar_cine(s)
        if c.fase == "pelicula":
            opciones = c.candidatas or c.titulos()
            titulos = cine.elegir_pelicula(texto, opciones)
            if not titulos and c.candidatas:
                titulos = cine.elegir_pelicula(texto, c.titulos())
            if titulos:
                return self._cine_titulos(s, titulos, literal)
            if dichos and len(dichos) == 1 and next(iter(dichos)) != c.cine:
                return self._mostrar_cartelera(s, next(iter(dichos)))
            c.intentos += 1
            if c.intentos >= 3:
                s.cine = None
                return None
            if c.candidatas:
                return self._responder_cine(s, f"¿Cuál de estas: {cine.lista_en_texto(c.candidatas)}?",
                                            "cine_elegir_pelicula", lista=self._lista_candidatas(c))
            return self._responder_cine(
                s, "No encuentro esa película en la cartelera. Dime el título o tócala en la lista.",
                "cine_pelicula_no_entendida", lista=cine.lista_cartelera(c.del_cine()))
        # Eligiendo la sesión.
        if cine.OTRA_PELICULA.search(literal):
            return self._mostrar_cartelera(s, c.cine) if c.cine else self._preguntar_cine(s)
        hoy = self.reloj()
        eleccion = cine.elegir_sesion(texto, c, hoy)
        if eleccion.tipo == "nada":
            otra = [t for t in cine.elegir_pelicula(texto, c.titulos()) if t != c.titulo]
            if otra:
                return self._cine_titulos(s, otra, literal)
            c.intentos += 1
            if c.intentos >= 3:
                s.cine = None
                return None
            return self._preguntar_dia_cine(s, "No te he entendido. ")
        c.intentos = 0
        if eleccion.tipo == "elegida":
            pelicula, sesion = eleccion.sesiones[0]
            if sesion.libres is not None and sesion.libres <= 0:
                return self._preguntar_dia_cine(s, "Esa sesión está completa. ", dia=sesion.fecha)
            return self._cine_butacas(s, pelicula, sesion)
        if eleccion.tipo == "dia":
            return self._preguntar_dia_cine(s, dia=eleccion.dia)
        if eleccion.tipo == "sin_sesiones_dia":
            return self._preguntar_dia_cine(s, f"{cine.nombre_dia(eleccion.dia, hoy).capitalize()} no hay sesiones. ")
        if eleccion.tipo == "varias":
            c.pendientes = list(eleccion.sesiones)
            if eleccion.dia:
                c.dia = eleccion.dia
            cuando = cine.nombre_dia(eleccion.dia, hoy) if eleccion.dia else ""
            texto_r = f"{cuando.capitalize() + ' hay' if cuando else 'Hay'} sesión {cine.horas_del_dia(c.pendientes)}."
            texto_r += " ¿Te vale?" if len(c.pendientes) == 1 else " ¿Cuál quieres?"
            return self._responder_cine(s, texto_r, "cine_elegir_sesion",
                                        lista=cine.lista_sesiones(c.pendientes, hoy))
        # «no_hay»: a esa hora no hay; se dicen las que sí.
        return self._preguntar_dia_cine(s, "A esa hora no hay sesión. ", dia=eleccion.dia)

    @staticmethod
    def _lista_candidatas(c: cine.CineEnCurso) -> list[dict]:
        return cine.lista_cartelera([p for p in c.del_cine() if p.titulo in c.candidatas])

    def _cine_titulos(self, s: Sesion, titulos: list[str], literal: str) -> Respuesta:
        c = s.cine
        c.intentos = 0
        if len(titulos) > 1:
            c.fase, c.candidatas = "pelicula", titulos[:6]
            return self._responder_cine(s, f"¿Cuál de estas: {cine.lista_en_texto(c.candidatas)}?",
                                        "cine_elegir_pelicula", lista=self._lista_candidatas(c))
        titulo = titulos[0]
        peliculas = [p for p in c.peliculas if p.titulo == titulo]
        dichos = cine.cines_dichos(literal)
        if dichos and any(p.subdominio in dichos for p in peliculas):
            peliculas = [p for p in peliculas if p.subdominio in dichos]
        elif c.cine and any(p.subdominio == c.cine for p in peliculas):
            peliculas = [p for p in peliculas if p.subdominio == c.cine]
        if len({p.subdominio for p in peliculas}) > 1:  # la ponen en varios cines: se pregunta en cuál
            return self._preguntar_cine(s, titulo=titulo)
        pelicula = peliculas[0]
        c.cine = pelicula.subdominio
        try:
            sesiones = [(pelicula, x) for x in self.cines.sesiones(pelicula)]
        except Exception as error:
            logger.warning("Cines ABC: no se pudieron leer las sesiones (%s).", type(error).__name__)
            s.cine = None
            return self._responder_cine(
                s, f"No he podido leer las sesiones de {titulo}. Te abro su página en {pelicula.cine}: allí "
                   "eliges la sesión y las butacas, y pagas tú.", "cine_sesiones_en_pagina", url=pelicula.url)
        sesiones.sort(key=lambda x: x[1].momento)
        c.fase, c.candidatas, c.titulo, c.sesiones = "sesion", [], titulo, sesiones
        if not sesiones:
            return self._mostrar_cartelera(s, c.cine, f"{titulo} no tiene sesiones a la venta en {pelicula.cine} "
                                                      "ahora mismo. ")
        hoy = self.reloj()
        dia = hoy if any(x[1].fecha == hoy for x in sesiones) else sesiones[0][1].fecha
        prefijo = f"{titulo}. "
        if dia != hoy:
            prefijo += "Hoy ya no quedan sesiones. "
        return self._preguntar_dia_cine(s, prefijo, dia=dia)

    def _preguntar_dia_cine(self, s: Sesion, prefijo: str = "", *, dia: date | None = None) -> Respuesta:
        """«¿Qué día quieres ir? Para hoy hay…»: las sesiones de un día y la lista de la semana."""
        c = s.cine
        hoy = self.reloj()
        if dia is None or not any(x[1].fecha == dia for x in c.sesiones):
            dia = next((x[1].fecha for x in c.sesiones if x[1].fecha >= (dia or hoy)), c.sesiones[0][1].fecha)
        c.dia = dia
        c.pendientes = [x for x in c.sesiones if x[1].fecha == dia and x[1].libres != 0]
        if not c.pendientes:
            c.pendientes = [x for x in c.sesiones if x[1].fecha == dia]
        cuando = cine.nombre_dia(dia, hoy)
        horas = cine.horas_del_dia(c.pendientes)
        if dia == hoy:
            texto = f"{prefijo}¿Qué día quieres ir? Para hoy hay sesión {horas}."
        else:
            texto = f"{prefijo}¿Qué día quieres ir? {cuando.capitalize()} hay sesión {horas}."
        texto += " Elige una o dime otro día."
        return self._responder_cine(s, texto, "cine_elegir_sesion", lista=cine.lista_sesiones(c.sesiones, hoy))

    def _cine_butacas(self, s: Sesion, pelicula: Any, sesion: Any) -> Respuesta:
        hoy = self.reloj()
        s.cine = None
        detalle = f"sala {sesion.sala}" if sesion.sala else ""
        libres = f", quedan {sesion.libres} butacas libres" if sesion.libres else ""
        texto = (f"Perfecto: {pelicula.titulo}, {cine.nombre_dia(sesion.fecha, hoy)} a las {sesion.hora} en "
                 f"{pelicula.cine}{' (' + detalle + ')' if detalle else ''}{libres}. Te abro la página del cine: "
                 "toca en el plano las butacas que quieras. Cuando las tengas, pulsa «Cerrar» y dime «ya he "
                 "elegido las butacas», y te llevo a confirmar. El pago lo haces tú: yo no veo ni guardo tu tarjeta.")
        respuesta = self._responder_cine(s, texto, "cine_butacas", url=sesion.url_butacas)
        s.cine_abierta = {"titulo": pelicula.titulo, "cine": pelicula.cine, "url": sesion.url_butacas}
        return respuesta

    def _cine_continuar(self, s: Sesion) -> Respuesta:
        """«Ya he elegido las butacas»: la app pulsa «Comprar entradas» en la página del cine guardada (sin
        enseñarla; lleva a «Confirmar») y aquí se pide el correo que el cine pide para mandar las entradas."""
        abierta = s.cine_abierta
        abierta.update(fase="correo", intentos=0)
        abierta.pop("correo", None)
        texto = (f"Muy bien. Paso tus butacas de {abierta['cine']} a «Confirmar». Para enviarte las entradas, "
                 "el cine pide tu correo electrónico. ¿Cuál es? Dímelo así: «pepe arroba gmail punto com».")
        return self._responder_cine(s, texto, "cine_continuar", url=abierta["url"])

    def _turno_confirmar_cine(self, s: Sesion, texto: str, literal: str) -> Respuesta:
        """Correo y condiciones de «Confirmar» en el cine. El correo solo va a la app (que lo escribe en la
        página del cine): ni se registra ni se guarda tras este paso. Las casillas de condiciones solo se marcan
        si la persona lo acepta; la de publicidad, nunca. Pagar lo hace ella."""
        abierta = s.cine_abierta
        fase = abierta["fase"]
        if literal in CANCELACIONES or re.fullmatch(r"(?:no quiero|ya no quiero|dejalo|deja(?:lo)? estar)"
                                                    r"(?: (?:comprar|ir|las entradas|nada))*", literal):
            s.cine_abierta = None
            return self._responder_cine(s, "De acuerdo, lo dejo. Las butacas se liberan solas en unos minutos.",
                                        "cine_cancelado")
        if fase != "condiciones" and cine.ya_elegidas(literal):
            return self._cine_continuar(s)
        if fase == "correo":
            try:
                from dictado import email as dictar_email
            except ImportError:
                dictar_email = None
            valor = dictar_email(texto)[0] if dictar_email else None
            if valor is None:
                abierta["intentos"] = abierta.get("intentos", 0) + 1
                if abierta["intentos"] >= 3:
                    return self._cine_rellenar(s, None, aceptar=False)
                return self._responder_cine(
                    s, "No he entendido bien el correo. Dímelo despacio, por ejemplo «pepe arroba gmail punto com». "
                       "También puedes escribirlo.", "cine_pedir_correo")
            abierta.update(fase="confirmar_correo", correo=valor)
            if tld := self._gmail_corregido(texto, valor):
                aviso = (f"Has dicho gmail punto {tld}, pero los correos de Gmail acaban siempre en punto com. "
                         f"He puesto «{valor}». ¿Es correcto?")
                return self._responder_cine(s, aviso, "cine_confirmar_correo",
                                            voz=aviso.replace(f"«{valor}»", leer_en_voz("email", valor)))
            return self._responder_cine(s, f"He entendido «{valor}». ¿Es correcto?", "cine_confirmar_correo",
                                        voz=f"He entendido {leer_en_voz('email', valor)}. ¿Es correcto?")
        no = literal in NO_CORRECTO or dice_no(literal)
        si = not no and (literal in ES_CORRECTO or es_si_en("declaracion", texto)
                         or bool(re.match(r"(?:si|vale|claro|de acuerdo|acepta|aceptalas|aceptalo|adelante)\b", literal)))
        if fase == "confirmar_correo":
            if si:
                abierta["fase"] = "condiciones"
                return self._responder_cine(
                    s, "Para comprar, el cine pide aceptar sus condiciones de compra y su política de privacidad, "
                       "y que declares que tienes más de 14 años. ¿Las acepto por ti? La casilla de publicidad la "
                       "dejo sin marcar.", "cine_condiciones")
            if no:
                abierta.update(fase="correo", intentos=0)
                abierta.pop("correo", None)
                return self._responder_cine(s, "Vale. Dime otra vez tu correo, despacio.", "cine_pedir_correo")
            return self._responder_cine(s, f"¿El correo «{abierta['correo']}» es correcto? Di «sí» o «no».",
                                        "cine_confirmar_correo",
                                        voz=f"¿El correo {leer_en_voz('email', abierta['correo'])} es correcto? "
                                            "Di sí o no.")
        # fase == "condiciones"
        if si:
            return self._cine_rellenar(s, abierta["correo"], aceptar=True)
        if no:
            return self._cine_rellenar(s, abierta["correo"], aceptar=False)
        return self._responder_cine(s, "¿Acepto por ti las condiciones de compra y la política de privacidad del "
                                       "cine? Di «sí» o «no».", "cine_condiciones")

    def _cine_rellenar(self, s: Sesion, correo: str | None, *, aceptar: bool) -> Respuesta:
        abierta, s.cine_abierta = s.cine_abierta, None  # el correo no se queda en la sesión
        if correo is None:
            texto = (f"No consigo entender el correo. Te abro la página de {abierta['cine']}: escríbelo tú en "
                     "«Escribe tu email», marca las dos casillas de condiciones y pulsa «Comprar entradas».")
        elif aceptar:
            texto = ("Hecho. Pongo tu correo, acepto las condiciones y te llevo al pago del banco. Revisa allí el "
                     "precio y paga tú: yo no veo ni guardo tu tarjeta.")
        else:
            texto = ("De acuerdo, no las acepto. Te pongo el correo y te abro la página: si quieres comprar, marca tú "
                     "las dos casillas de condiciones y pulsa «Comprar entradas».")
        respuesta = self._responder_cine(s, texto, "cine_rellenar")
        return replace(respuesta, rellenar={"correo": correo or "", "aceptar": bool(correo and aceptar)})

    def _turno_compra(self, s: Sesion, texto: str) -> Respuesta:
        c = s.compra
        if entradas.pide_cancelar(texto):
            return self._cancelar(s)
        if c.fase == "cantidad":
            cantidades = None
            dicho = entradas.tipo_dicho(texto, c.tipos)
            pendiente = next((t for t in c.tipos if t["id"] == c.tipo_pendiente), None)
            n = entradas.cantidad_dicha(texto, c.tipos)
            if pendiente and n is not None and dicho in (None, pendiente):
                # Tras tocar un tipo («Estudiantes»), basta el número.
                if not pendiente["minimo"] <= n <= pendiente["maximo"]:
                    return self._responder_lista(s, f"Esa entrada es para entre {pendiente['minimo']} y "
                                                    f"{pendiente['maximo']} personas. ¿Cuántas quieres?",
                                                 "pedir_cantidad_entradas", entradas.lista_cuantas(pendiente))
                cantidades = {pendiente["id"]: n}
            if cantidades is None:
                cantidades = entradas.entender_cantidad(texto, c.tipos)
            if not cantidades:
                if dicho is not None and n is None:  # el tipo sin cuántas: se pregunta solo eso
                    c.tipo_pendiente = dicho["id"]
                    return self._responder_lista(s, entradas.pregunta_cuantas(dicho), "pedir_cantidad_entradas",
                                                 entradas.lista_cuantas(dicho))
                return self._pedir_cantidad(s, "No he entendido cuántas entradas. ")
            c.tipo_pendiente = None
            c.cantidades, c.fase = cantidades, "dia"
            return self._responder(s, entradas.pregunta_dia(c), "pedir_dia_entradas")
        if c.fase == "dia":
            hoy = self.reloj()
            dia = entradas.entender_dia(texto, hoy)
            prefijo_dia = ""
            if dia is None and entradas.pide_lo_antes_posible(texto):
                dia = self._dia_mas_cercano(s, hoy)
                if dia is None:
                    return self._responder(s, "En las próximas dos semanas no queda sitio. ¿Quieres otro día?",
                                           "pedir_dia_entradas")
                cuando = ("hoy" if dia == hoy else "mañana" if dia == hoy + timedelta(days=1)
                          else entradas.fecha_hablada(dia))
                prefijo_dia = f"El día más cercano con sitio es {cuando}. "
            if dia is None:
                return self._responder(s, entradas.pregunta_dia(c, "No he entendido el día. "), "pedir_dia_entradas")
            if dia < hoy:
                return self._responder(s, entradas.pregunta_dia(c, "Esa fecha ya ha pasado. "), "pedir_dia_entradas")
            if c.fechas and dia not in c.fechas:
                cuando = entradas.fecha_hablada(dia)
                return self._responder(s, entradas.pregunta_dia(c, f"{cuando[0].upper()}{cuando[1:]} no hay sesión. "),
                                       "pedir_dia_entradas")
            estado = s.portal_servidor.elegir(c.cantidades, dia)
            if estado.fase != "franjas":
                sin_visitas = any("no hay horarios" in e.casefold() for e in estado.errores or ())
                return self._responder(s, entradas.pregunta_dia(
                    c, "Ese día no hay visitas. " if sin_visitas else "La página no admite ese día. "),
                    "pedir_dia_entradas")
            c.fecha, c.libres = dia, dict(estado.libres)
            # Las horas salen en el paso 2 (en la web real dependen del día): se toman de la página.
            c.franjas = [h for h, _ in estado.libres] or c.franjas
            libres = [h for h in c.franjas if c.libres.get(h, 0) >= c.total]
            if not libres:
                return self._responder(s, "Ese día ya no quedan plazas. ¿Qué otro día quieres ir?", "pedir_dia_entradas")
            if len(c.franjas) == 1:
                return self._elegir_hora(s, libres[0], f"{prefijo_dia}La sesión es a las {libres[0]}. ")
            c.fase = "hora"
            if entradas.dice_hora(texto, c):  # «pasado mañana al mediodía»: se sigue con la hora dicha
                return self._turno_compra(s, texto)
            return self._responder(s, entradas.pregunta_hora(c, prefijo_dia), "pedir_hora_entradas")
        hora = entradas.entender_hora(texto, c.franjas)
        if hora is None and (momento := entradas.momento_del_dia(texto, c)):
            nombre, encajan = momento
            if len(encajan) == 1:  # una sola sesión a esa hora del día: se elige y se dice
                return self._elegir_hora(s, encajan[0], f"{nombre.capitalize()} es a las {encajan[0]}. ")
            if encajan:
                opciones = (" y ".join(f"a las {h}" for h in encajan) if len(encajan) <= 4
                            else f"de {encajan[0]} a {encajan[-1]}, cada media hora" if all(
                                int(b[:2]) * 60 + int(b[3:]) - int(a[:2]) * 60 - int(a[3:]) == 30
                                for a, b in zip(encajan, encajan[1:])) else f"de {encajan[0]} a {encajan[-1]}")
                return self._responder(s, f"{nombre.capitalize()} hay sitio {opciones}. ¿A qué hora quieres ir?",
                                       "pedir_hora_entradas")
            else:
                return self._responder(s, entradas.pregunta_hora(c, f"{nombre.capitalize()} no hay sesión. "),
                                       "pedir_hora_entradas")
        if hora is None:
            return self._responder(s, entradas.pregunta_hora(c, "No he entendido la hora. "), "pedir_hora_entradas")
        if c.libres.get(hora, 0) < c.total:
            return self._responder(s, entradas.otras_horas(c, hora), "hora_sin_plazas")
        return self._elegir_hora(s, hora)

    def _dia_mas_cercano(self, s: Sesion, hoy: date) -> date | None:
        """«El día más cercano»: el primero de las dos próximas semanas con sitio para todas las entradas."""
        c = s.compra
        for n in range(15):
            dia = hoy + timedelta(days=n)
            if c.fechas and dia not in c.fechas:
                continue
            estado = s.portal_servidor.elegir(c.cantidades, dia)
            if estado.fase == "franjas" and any(libres >= c.total for _, libres in dict(estado.libres).items()):
                return dia
        return None

    def _elegir_hora(self, s: Sesion, hora: str, prefijo: str = "") -> Respuesta:
        c = s.compra
        estado = s.portal_servidor.elegir_hora(hora)
        if estado.fase != "formulario":
            if any("no deja apartar" in e for e in estado.errores or ()):  # la web real dice «Tope alcanzado»
                return self._responder(s, f"La página del museo no me deja apartar la plaza de las {hora}, "
                                       "aunque dice que hay sitio. ¿Probamos otra hora u otro día?",
                                       "hora_sin_plazas")
            c.libres[hora] = 0
            return self._responder(s, entradas.otras_horas(c, hora), "hora_sin_plazas")
        c.hora, c.fase, c.prefijo = hora, "datos", prefijo
        s.apertura_municipal = c.apertura
        return self._tras_portal(s, estado)

    def _cambiar_hora_compra(self, s: Sesion, literal: str) -> Respuesta | None:
        """«Mejor a las seis» ante el resumen: se cambia la hora en la página y se vuelve a resumir."""
        c = s.compra
        if c is None or c.fase != "datos" or not entradas.CAMBIO_HORA.search(literal):
            return None
        hora = entradas.entender_hora(literal, c.franjas)
        if hora is None:
            return None
        s.confirmacion_envio = s.confirmacion_declaracion = False
        if c.libres.get(hora, 0) < c.total or s.portal_servidor.elegir_hora(hora).fase != "formulario":
            return self._responder(s, f"A las {hora} no quedan plazas. Sigo con las {c.hora}. "
                                   "¿Compro las entradas? Dime sí o no.", "hora_sin_plazas")
        c.hora = hora
        return self._pedir_confirmacion_envio(s)

    def _preguntar_apertura(self, s: Sesion, prefijo: str = "") -> Respuesta:
        s.confirmacion_apertura = True
        if s.propuesta and s.propuesta.tipo_tramite == "compra_entradas":
            return self._responder(s, prefijo + "¿Quieres que abra la página de compra de entradas? "
                                   "Aún no se comprará nada." + (" Dime sí o no." if prefijo else ""),
                                   "confirmar_apertura")
        if s.propuesta and s.propuesta.tipo_tramite == "solicitud_clase_prueba":
            return self._responder(s, prefijo + "¿Quieres que abra el formulario de la clase de prueba? "
                                   "La solicitud se envía desde la web del centro." + (" Dime sí o no." if prefijo else ""),
                                   "confirmar_apertura")
        if prefijo:
            return self._responder(s, prefijo + "¿Quieres que abra el formulario de esta actividad? "
                                   "Aún no se enviará la inscripción. Dime sí o no.", "confirmar_apertura")
        return self._responder(s, "Abrir el formulario puede guardarte la plaza un rato. "
                               "Aún no se enviará la inscripción. "
                               "¿Quieres que abra el formulario de esta actividad?", "confirmar_apertura")

    def _solicitar_apertura(self, s: Sesion) -> Respuesta:
        if s.bloqueo_municipal:
            return self._preguntar_aviso(s) if self._aviso_vigente(s) else self._explicar_bloqueo(s, enfocar=True)
        if s.apertura_municipal:
            return self._responder(s, "Sigo buscando el formulario.", "formulario_en_curso")
        if s.fallo_apertura == "campos_no_verificados" or s.intentos_apertura >= 2:
            return self._explicar_fallo_apertura(s)
        return self._preguntar_apertura(s)

    def _confirmar_apertura(self, s: Sesion, revision_vista: int | None) -> Respuesta:
        if revision_vista not in (None, s.revision_dialogo):
            return self._preguntar_apertura(s)
        s.confirmacion_apertura = False
        s.apertura_municipal = str(uuid4())
        s.intentos_apertura += 1
        s.fallo_apertura = None
        if self._inscribe_en_servidor(s):
            return self._abrir_en_servidor(s)
        return self._responder(s, "Estoy buscando el formulario para mostrarlo aquí.",
                               "listado_municipal", "abrir_formulario_municipal",
                               texto_usuario="De acuerdo. Estoy buscando la ficha en la página de la actividad.")

    def _mostrar_formulario(self, s: Sesion) -> Respuesta:
        if s.portal_servidor is not None:
            if not self._puede_recoger_datos(s):
                return self._preparar_envio(s)
            s.estado = Estado.ESPERA_AUTORIZACION_DATOS
            if s.compra is not None:
                return self._responder(s, s.compra.prefijo + f"Para la compra, la página pide {self._datos_en_voz(s)}. "
                                       "¿Me das permiso para usar tus datos solo en esta compra? "
                                       "Los borraré al terminar.", "formulario_verificado", "mostrar_formulario")
            return self._responder(s, "Ya está aquí el formulario. Aún no he enviado nada. "
                                   "¿Me das permiso para usar tus datos solo en esta inscripción? "
                                   "Los borraré al terminar.", "formulario_verificado", "mostrar_formulario")
        return self._responder(s, "Ya está aquí el formulario. Aún no se ha enviado nada.",
                               "formulario_verificado", "mostrar_formulario",
                               ofrecer_datos=self._puede_recoger_datos(s))

    @staticmethod
    def _leer_campos(campos: tuple[str, ...]) -> str:
        obligatorios = [campo.etiqueta for entrada in campos if (campo := CampoPortal.leer(entrada)).obligatorio]
        if not obligatorios:
            return "No he encontrado casillas marcadas como obligatorias."
        if len(obligatorios) == 1:
            return f"La casilla obligatoria es {lista_en_texto(obligatorios)}."
        return f"Las casillas obligatorias son {lista_en_texto(obligatorios)}."

    def _pregunta_por_formulario(self, texto: str) -> bool:
        leer = getattr(self.clasificador, "clasificar_lectura", None)
        if leer is None:
            return False
        try:
            return leer(texto) is not None
        except Exception:
            return False

    def _consultar_campos(self, s: Sesion) -> Respuesta:
        texto = (self._leer_campos(s.campos_formulario) if s.campos_formulario else
                 "Todavía no tengo un formulario verificado. Primero necesitamos localizarlo.")
        if s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            texto += " ¿Me autorizas a usar tus datos solo en esta conversación?"
        return self._responder(s, texto, CONSULTAR_CAMPOS, ofrecer_datos=s.oferta_datos_pendiente)

    def _explicar_bloqueo(self, s: Sesion, *, enfocar: bool = False) -> Respuesta:
        if enfocar:
            return self._responder(s, "Te llevo a la pestaña del Ayuntamiento para que revises el aviso. "
                                   "No he aceptado nada.", "bloqueo_municipal", "enfocar_portal_municipal")
        detalle = {
            "identificacion": "La página del Ayuntamiento pide entrar con usuario y contraseña.",
            "verificacion": "La página del Ayuntamiento pide comprobar que eres una persona.",
            "condicion": "La página del Ayuntamiento muestra unas condiciones que debes leer.",
            "aviso": "La página del Ayuntamiento muestra un aviso antes de seguir.",
        }[s.bloqueo_municipal]
        return self._responder(s, detalle + " No he aceptado nada ni enviado la solicitud. "
                               "Puedo llevarte a la página del Ayuntamiento para que revises el aviso.",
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
        if s.portal_servidor is not None:
            return self._responder(s, f"El Ayuntamiento avisa: «{texto}». ¿Sigo adelante? Dime sí o no.",
                                   "confirmar_aviso_municipal")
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

    def _explicar_fallo_apertura(self, s: Sesion) -> Respuesta:
        if s.fallo_apertura == "extension_no_disponible":
            return self._responder(s, "En este navegador falta la ayuda de PuenteVoz para la página del Ayuntamiento. Pide a alguien que la active.",
                                   s.fallo_apertura)
        if s.fallo_apertura == "portal_sin_respuesta" and s.intentos_apertura < 2:
            s.confirmacion_apertura = True
            return self._responder(s, "Aún no he podido abrir el formulario. Puedes consultar la página oficial "
                                   "desde este enlace. ¿Lo intento otra vez?", s.fallo_apertura, "mostrar_portal")
        return self._responder(s, "No he podido mostrar el formulario aquí. Puedes consultar la página oficial "
                               "desde este enlace. ¿Buscamos otra actividad?", s.fallo_apertura, "mostrar_portal")

    def _alternativa_al_formulario(self, s: Sesion) -> Respuesta:
        if s.propuesta:
            s.fichas_rechazadas.add(s.propuesta.id)
        s.peticion = ""
        return self._recomendar(s)

    def reanudar_formulario(self, s: Sesion, extension_disponible: bool) -> Respuesta | None:
        if s.estado != Estado.PORTAL_LOCALIZADO or s.fallo_apertura != "extension_no_disponible":
            return None
        if not extension_disponible:
            return self._explicar_fallo_apertura(s)
        s.fallo_apertura = None
        return self._responder(s, "Ya puedes usar la extensión. Di «abre el formulario» para continuar.",
                               "listado_municipal", detallado=True)

    def recibir_formulario_municipal(self, s: Sesion, apertura: str,
                                    campos: tuple[str | tuple[str, str], ...], fallo: str | None = None) -> Respuesta | None:
        if s.estado != Estado.PORTAL_LOCALIZADO or not s.listado_municipal or s.apertura_municipal != apertura:
            return None
        s.apertura_municipal = None
        s.bloqueo_municipal = None
        s.aviso_municipal = None
        s.confirmacion_aviso = False
        s.confirmacion_apertura = False
        self._registrar_campos(s, () if fallo else campos)
        if not s.campos_formulario:
            s.fallo_apertura = fallo or "campos_no_verificados"
            if fallo == "extension_no_disponible":
                s.intentos_apertura = max(0, s.intentos_apertura - 1)
            return self._explicar_fallo_apertura(s)
        s.fallo_apertura = None
        s.listado_municipal = False
        if not s.propuesta or s.propuesta.tipo_tramite != "solicitud_clase_prueba":
            s.url_portal = None
        return self._mostrar_formulario(s)

    # --- inscripción desde el servidor (resolver_pagina/inscripcion.py) --------------------------

    def _inscribe_en_servidor(self, s: Sesion) -> bool:
        """El navegador del servidor solo sabe inscribir en fichas del portal municipal."""
        if s.propuesta is not None and s.propuesta.tipo_tramite == "compra_entradas":
            return self._compra_en_servidor()
        return (self.portal is not None and getattr(self.portal, "inscripcion_municipal", True)
                and s.propuesta is not None
                and s.propuesta.tipo_tramite in (None, "solicitud_inscripcion_online"))

    def _abrir_en_servidor(self, s: Sesion) -> Respuesta:
        """Abre la ficha en el navegador del servidor. Ya hay un «sí» literal a la apertura."""
        if s.propuesta.tipo_tramite == "compra_entradas":
            return self._abrir_compra(s)
        try:
            sesion_portal = self.portal.abrir(s.propuesta.nombre, s.propuesta.centro)
        except Exception:
            sesion_portal = None
        if sesion_portal is None:
            s.apertura_municipal = None
            return self._responder(s, "No he podido abrir la página del Ayuntamiento. No se ha enviado nada.",
                                   "portal_no_disponible")
        s.portal_servidor = sesion_portal
        return self._tras_portal(s, sesion_portal.estado)

    def _tras_portal(self, s: Sesion, estado) -> Respuesta:
        apertura, nombre = s.apertura_municipal, s.propuesta.nombre
        if estado.fase == "formulario":
            respuesta = self.recibir_formulario_municipal(s, apertura, estado.campos)
            if respuesta is not None:
                return respuesta
        if estado.fase == "aviso" and estado.aviso_texto and estado.aviso_boton:
            respuesta = self.informar_bloqueo_municipal(s, apertura, estado.bloqueo,
                                                        (str(uuid4()), estado.aviso_texto, estado.aviso_boton))
            if respuesta is not None and s.aviso_municipal is not None:
                return respuesta
        s.cerrar_portal()
        s.apertura_municipal = None
        s.bloqueo_municipal = None
        s.aviso_municipal = None
        s.confirmacion_aviso = False
        if estado.fase == "sin_plazas":
            if s.propuesta is not None:
                s.fichas_rechazadas.add(s.propuesta.id)
            self._desvincular_propuesta(s)
            s.olvidar_datos()
            s.estado = Estado.ESPERA_PREFERENCIA
            return self._responder(s, f"Lo siento, ya no quedan plazas en {nombre}. No se ha enviado nada. "
                                   "¿Quieres buscar otra actividad?", "sin_plazas")
        if estado.fase == "pago":
            return self._responder(s, TEXTO_PAGO, "pago_municipal", "mostrar_portal")
        if estado.fase == "bloqueo":
            que = "pide iniciar sesión" if estado.bloqueo == "identificacion" else "pide una verificación"
            return self._responder(s, f"La página del Ayuntamiento {que}, y eso no puedo hacerlo por ti. "
                                   "No se ha enviado nada. Puedes abrir la página con ayuda de alguien.",
                                   "bloqueo_municipal", "mostrar_portal")
        if estado.fase == "aviso":
            return self._responder(s, "La página del Ayuntamiento muestra un aviso que no puedo aceptar por ti. "
                                   "No se ha enviado nada. Puedes abrir la página para revisarlo.",
                                   "bloqueo_municipal", "mostrar_portal")
        return self._responder(s, f"No he encontrado el formulario de {nombre} en la página del Ayuntamiento. "
                               "No se ha enviado nada.", "formulario_no_verificado", "mostrar_portal")

    def _valor_control(self, s: Sesion, control) -> list[str] | None:
        """Lo que se escribe en un control, con formatos alternativos por si el formulario exige otro."""
        if control.tipo == "lista":
            if not TIPO_DOCUMENTO.search(normalizar_respuesta(control.etiqueta)):
                return None
            numero = s.datos.get("documento") or s.datos.get("dni")
            if not numero:
                return None
            from dictado import tipo_documento
            tipo = tipo_documento(numero)
            buscar = {"nie": ("nie",), "nif": ("nif",), "dni": ("dni", "nif")}[tipo]
            for palabra in buscar:
                for opcion in control.opciones:
                    if re.search(rf"\b{palabra}\b", normalizar_respuesta(opcion)):
                        return [opcion]
            return None
        valor = self._valor_para(s, control.etiqueta)
        if valor is None:
            return None
        campo = self._codigo_campo(s, control.etiqueta)
        formatos = [valor]
        if campo == "telefono":
            formatos += [f"{valor[:3]} {valor[3:6]} {valor[6:]}", "+34" + valor, f"+34 {valor}"]
        elif campo in {"dni", "documento"}:
            formatos += [f"{valor[:-1]}-{valor[-1]}", valor.lower(), valor[:-1]]
        elif campo == "email":
            formatos += [valor.lower()]
        elif campo in {"nombre", "primer_apellido", "segundo_apellido", "nombre_completo"}:
            formatos += [valor.upper()]
        return list(dict.fromkeys(formatos))

    @staticmethod
    def _valor_para(s: Sesion, etiqueta: str) -> str | None:
        campo = Orquestador._codigo_campo(s, etiqueta)
        if campo is None:
            return None
        valor = s.datos.get(campo)
        if valor is None and campo == "documento":
            valor = s.datos.get("dni")
        if valor is None and campo == "dni":
            valor = s.datos.get("documento")
        return None if valor is None else str(valor)

    def _no_se_puede_enviar(self, s: Sesion, motivo_texto: str) -> Respuesta:
        s.cerrar_portal()
        return self._responder(s, motivo_texto + " No he enviado nada. Puedes abrir la página con ayuda "
                               "de alguien para terminarla.", "envio_no_posible", "mostrar_portal")

    def _preparar_envio(self, s: Sesion) -> Respuesta:
        portal = s.portal_servidor
        if portal is None or portal.formulario is None:
            return self._no_se_puede_enviar(s, "El formulario ya no está abierto.")
        estado = portal.formulario
        faltan = [c.etiqueta.strip("* ") for c in estado.controles
                  if c.tipo != "casilla" and c.obligatorio and self._valor_control(s, c) is None]
        if faltan:
            return self._no_se_puede_enviar(s, f"El formulario pide «{faltan[0]}», y eso no sé rellenarlo.")
        if not estado.se_puede_enviar:
            return self._no_se_puede_enviar(s, "El formulario tiene opciones que no sé completar.")
        # Solo se preguntan las declaraciones obligatorias; las optativas (boletines,
        # publicidad) se dejan sin marcar. Las ya confirmadas no se repiten tras una corrección.
        s.declaraciones_pendientes = [c.indice for c in estado.declaraciones
                                      if c.obligatorio and c.indice not in s.declaraciones_aceptadas]
        return self._siguiente_declaracion(s)

    def _siguiente_declaracion(self, s: Sesion, prefijo: str = "") -> Respuesta:
        if not s.declaraciones_pendientes:
            return self._pedir_confirmacion_envio(s)
        control = s.portal_servidor.formulario.controles[s.declaraciones_pendientes[0]]
        s.confirmacion_declaracion = True
        frase = control.etiqueta.strip("* ")
        quien = "La página" if s.compra is not None else "El Ayuntamiento"
        return self._responder(s, f"{prefijo}{quien} pide que confirmes esto: «{frase}». "
                               "¿Es así? Dime sí o no.", "confirmar_declaracion")

    def _pedir_confirmacion_envio(self, s: Sesion) -> Respuesta:
        portal = s.portal_servidor
        if portal is None or portal.formulario is None:
            return self._no_se_puede_enviar(s, "El formulario ya no está abierto.")
        controles = portal.formulario.controles
        valores = {c.indice: v for c in controles
                   if c.obligatorio and c.tipo != "casilla" and (v := self._valor_control(s, c)) is not None}
        estado = portal.rellenar(valores, s.declaraciones_aceptadas)
        if estado.fase != "formulario":
            return self._no_se_puede_enviar(s, "No he podido rellenar el formulario.")
        if estado.invalidos:
            # El propio formulario no acepta el valor: se vuelve a pedir esa casilla.
            control = controles[estado.invalidos[0]]
            campo = self._codigo_campo(s, control.etiqueta)
            if campo is None or campo not in s.datos:
                return self._no_se_puede_enviar(s, f"El formulario no acepta lo que tengo en «{control.etiqueta.strip('* ')}».")
            return self._corregir(s, [campo], f"El formulario no acepta tu {self._campo(s, campo)[3]} así. ",
                                  anunciar=False)
        s.confirmacion_envio = True
        p = s.propuesta
        if s.compra is not None:
            texto = entradas.resumen(s.compra, p.nombre) + " ¿Compro las entradas? Dime sí o no."
            return self._responder(s, texto, "confirmar_envio")
        donde = f" en {p.centro}" if p.centro else ""
        resumen = ", ".join(f"{c.etiqueta.strip('* ')}: {self._valor_para(s, c.etiqueta) or valores[c.indice][0]}"
                            for c in controles if c.indice in valores)
        return self._responder(s, f"Ya está todo listo para apuntarte a {p.nombre}{donde}. "
                               "¿Envío la solicitud? Dime sí o no.", "confirmar_envio",
                               texto_usuario=f"Ya está todo listo para apuntarte a {p.nombre}{donde}. "
                                             f"Voy a enviar: {resumen}. ¿Envío la solicitud? Dime sí o no.",
                               texto_voz=f"Ya está todo listo para apuntarte a {p.nombre}{donde}. "
                                         "¿Envío la solicitud? Dime sí o no.")

    def _enviar_solicitud(self, s: Sesion) -> Respuesta:
        nombre = s.propuesta.nombre
        compra = s.compra
        estado = s.portal_servidor.enviar()
        if compra is not None:
            return self._tras_compra(s, compra, estado)
        if estado.fase == "rechazada":
            error = (estado.errores[0] if estado.errores else "sin explicación").rstrip(". ")
            campos = self._campos_del_error(s, error)
            if campos and s.portal_servidor.formulario is not None:
                return self._corregir(s, campos, f"El Ayuntamiento dice: «{error}». Vamos a corregirlo. ",
                                      anunciar=False)
            s.cerrar_portal()
            return self._responder(s, f"El Ayuntamiento no ha aceptado la solicitud. Dice: «{error}». "
                                   "No estás apuntado todavía.", "solicitud_rechazada")
        # Tras pulsar «Enviar», los datos ya no hacen falta: se borran pase lo que pase.
        s.olvidar_datos()
        s.estado = Estado.INICIO
        if estado.fase == "pago":
            return self._responder(s, "He enviado tus datos. " + TEXTO_PAGO + " He borrado tus datos.",
                                   "pago_municipal", "mostrar_portal")
        if estado.fase != "enviada":
            return self._responder(s, "No he podido confirmar si el Ayuntamiento ha recibido la solicitud. "
                                   "Antes de intentarlo otra vez, mira si te ha llegado un correo.",
                                   "envio_sin_confirmar")
        texto = f"Listo. He enviado tu solicitud para {nombre}."
        voz = texto
        if estado.localizador:
            texto += f" El número de solicitud es {estado.localizador}."
            deletreado = ", ".join(ch for ch in estado.localizador if ch.isalnum())
            voz += f" El número de solicitud es {deletreado}."
        texto += " Te llegará un correo del Ayuntamiento. He borrado tus datos."
        voz += " Te llegará un correo del Ayuntamiento."
        return self._responder(s, texto, "solicitud_enviada", texto_voz=voz)

    def _tras_compra(self, s: Sesion, compra: entradas.CompraEnCurso, estado) -> Respuesta:
        nombre = s.propuesta.nombre
        if estado.fase == "rechazada":
            error = (estado.errores[0] if estado.errores else "sin explicación").rstrip(". ")
            s.cerrar_portal()
            return self._responder(s, f"La página no ha aceptado la compra. Dice: «{error}». No he comprado nada.",
                                   "solicitud_rechazada")
        s.olvidar_datos()  # tras pulsar, los datos ya no hacen falta
        s.estado = Estado.INICIO
        sede = s.propuesta.centro
        if estado.fase == "pago":
            s.url_portal = estado.url
            r = self._responder(s, "He puesto tus datos y las entradas están apartadas. " + TEXTO_PAGO
                                + " Cuando pagues, la entrada aparecerá en «Mis entradas». He borrado tus datos.",
                                "pago_municipal", "mostrar_portal")
            s.url_portal = None  # el enlace va solo en esta respuesta
            # En el clon la pasarela lleva el localizador al final; el enlace a la pasarela real es solo un código.
            localizador = (None if (estado.url or "").startswith("/pasarela-museos/")
                           else (estado.url or "").rstrip("/").rsplit("/", 1)[-1] or None)
            return replace(r, entrada=entradas.ficha_entrada(compra, nombre, sede, localizador, pagada=False))
        if estado.fase != "enviada":
            return self._responder(s, "No he podido confirmar la compra. Antes de intentarlo otra vez, mira si te "
                                   "ha llegado un correo.", "envio_sin_confirmar")
        s.url_portal = estado.url
        n = compra.total
        cuantas = "tu entrada" if n == 1 else f"tus {n} entradas"
        cuando = f"{entradas.fecha_hablada(compra.fecha)} a las {compra.hora}"
        texto = (f"Listo. Ya tienes {cuantas} para {nombre}, {cuando}. La he guardado en «Mis entradas» y te "
                 "la muestro para descargarla o imprimirla. He borrado tus datos.")
        voz = texto  # el localizador va en la pantalla y en la entrada; en voz sería una retahíla
        if estado.localizador:
            texto = texto.replace(" La he guardado", f" El localizador es {estado.localizador}. La he guardado")
        r = self._responder(s, texto, "entradas_compradas", "mostrar_portal", texto_voz=voz)
        s.url_portal = None  # el enlace va solo en esta respuesta
        return replace(r, entrada=entradas.ficha_entrada(compra, nombre, sede, estado.localizador, pagada=True))

    def _reclamar_obligatorio(self, s: Sesion, etiqueta: str) -> Respuesta:
        """Un obligatorio que la persona saltó: se le vuelve a pedir una vez; si no, no se puede enviar."""
        campo = self._codigo_campo(s, etiqueta)
        if campo is None:
            return self._no_se_puede_enviar(s, f"El formulario pide «{etiqueta}», y eso no sé rellenarlo.")
        nombre = self._campo(s, campo)[3]
        if campo in s.reclamados:
            return self._no_se_puede_enviar(s, f"Sin tu {nombre} el Ayuntamiento no admite la solicitud.")
        s.reclamados.add(campo)
        return self._corregir(s, [campo], f"Para apuntarte, el Ayuntamiento necesita tu {nombre}. ",
                              anunciar=False)

    def _campos_dichos(self, s: Sesion, dicho: str) -> list[str]:
        """Campos del formulario a los que se refiere «el teléfono», «el DNI», «los apellidos»…"""
        dicho = dicho.replace("carne", "carnet")
        if dicho.startswith("nombre completo"):
            candidatos = ["nombre_completo", "nombre"]
        elif dicho.startswith("nombre"):
            candidatos = ["nombre", "nombre_completo"]
        elif dicho == "primer apellido":
            candidatos = ["primer_apellido"]
        elif dicho == "segundo apellido":
            candidatos = ["segundo_apellido"]
        elif dicho.startswith("apellido"):
            candidatos = ["primer_apellido", "segundo_apellido"]
        elif dicho in {"dni", "nie", "nif", "documento", "carnet", "numero de documento"}:
            candidatos = ["documento", "dni"]
        elif dicho in {"telefono", "movil", "numero de telefono"}:
            candidatos = ["telefono"]
        elif dicho in {"codigo postal", "c p", "cp"}:
            candidatos = ["codigo_postal"]
        else:
            candidatos = ["email"]
        del_formulario = {self._codigo_campo(s, e) for e in s.campos_formulario if CampoPortal.leer(e).obligatorio}
        presentes = [c for c in candidatos if c in del_formulario]
        if dicho.startswith("apellido") or not presentes:
            return presentes
        return presentes[:1]

    def _corregir(self, s: Sesion, campos: list[str], prefijo: str = "", *, anunciar: bool = True) -> Respuesta:
        """Vuelve a pedir esas casillas sin perder el resto. Lo ya confirmado se queda."""
        for campo in campos:
            s.datos.pop(campo, None)
            if campo in s.omitidos:
                s.omitidos.remove(campo)
        s.dato_pendiente = None
        s.campos_pendientes = campos + [c for c in s.campos_pendientes if c not in campos]
        s.confirmacion_envio = s.confirmacion_declaracion = s.eligiendo_correccion = False
        s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
        if anunciar:
            prefijo += f"Vale, cambiamos tu {self._campo(s, campos[0])[3]}. "
        return self._responder(s, prefijo + self._campo(s, campos[0])[2], "corregir_dato")

    def _peticion_correccion(self, s: Sesion, literal: str) -> Respuesta | None:
        """«Cambia mi teléfono», «el DNI está mal»… en cualquier punto del formulario, sin reiniciar."""
        en_formulario = bool(s.campos_formulario) and (
            s.estado in (ESTADOS_DATOS - {Estado.ESPERA_AUTORIZACION_DATOS}) | ESTADOS_BORRADOR_FINALIZADO
            or s.portal_servidor is not None and s.estado != Estado.ESPERA_AUTORIZACION_DATOS)
        if not en_formulario or not literal:
            s.eligiendo_correccion = False
            return None
        dicho = campo_dicho(literal)
        if dicho is None and s.eligiendo_correccion:
            m = re.fullmatch(r"(?:(?:el|la|los|mi|mis) )?(.+?)(?: por favor)?", literal)
            dicho = campo_dicho("cambiar el " + m[1]) if m else None
        if dicho is not None:
            campos = self._campos_dichos(s, dicho)
            if not campos:
                s.eligiendo_correccion = False
                return self._responder(s, "Ese dato no lo pide este formulario. ¿Qué dato quieres cambiar?",
                                       "corregir_dato")
            return self._corregir(s, campos)
        s.eligiendo_correccion = False
        if CORREGIR_SIN_CAMPO.fullmatch(literal):
            s.eligiendo_correccion = True
            s.confirmacion_envio = s.confirmacion_declaracion = False
            return self._responder(s, "No pasa nada. ¿Qué dato quieres cambiar? Por ejemplo, el teléfono o el correo.",
                                   "elegir_correccion")
        return None

    def _campos_del_error(self, s: Sesion, error: str) -> list[str]:
        n = normalizar_respuesta(error)
        for patron, dicho in ((r"\b(?:nif|nie|dni|documento)\b", "documento"), (r"\btelefono|movil\b", "telefono"),
                              (r"\b(?:correo|email|e mail)\b", "email"), (r"\bcodigo postal\b", "codigo postal"),
                              (r"\bsegundo apellido\b", "segundo apellido"), (r"\bapellido", "primer apellido"),
                              (r"\bnombre\b", "nombre")):
            if re.search(patron, n):
                return self._campos_dichos(s, dicho)
        return []

    def _respuesta_envio(self, s: Sesion, literal: str, revision_vista: int | None) -> Respuesta | None:
        """Correcciones y respuestas a «¿Lo confirmas?» y «¿Envío la solicitud?» (solo en el turno siguiente)."""
        cambio = self._cambiar_hora_compra(s, literal)
        if cambio is not None:
            return cambio
        correccion = self._peticion_correccion(s, literal)
        if correccion is not None:
            return correccion
        if s.portal_servidor is None:
            return None
        desfasada = revision_vista is not None and revision_vista != s.revision_dialogo
        if s.confirmacion_declaracion:
            s.confirmacion_declaracion = False
            if desfasada:
                return self._siguiente_declaracion(s)
            if literal in CONFIRMACIONES_DECLARACION:
                s.declaraciones_aceptadas.add(s.declaraciones_pendientes.pop(0))
                return self._siguiente_declaracion(s)
            if literal in NEGATIVAS or rechaza_el_paso(literal):
                s.cerrar_portal()
                return self._responder(s, "De acuerdo. Sin esa confirmación el Ayuntamiento no admite la "
                                       "solicitud, así que no la envío.", "declaracion_rechazada")
            return self._siguiente_declaracion(s, "Necesito que me digas sí o no. ")
        if s.confirmacion_envio:
            s.confirmacion_envio = False
            if desfasada:
                return self._pedir_confirmacion_envio(s)
            if literal in CONFIRMACIONES_ENVIO:
                return self._enviar_solicitud(s)
            if literal in NEGATIVAS or rechaza_el_paso(literal):
                if s.compra is not None:
                    return self._responder(s, "De acuerdo, no compro nada. Si cambias de idea, di «cómpralas».",
                                           "envio_rechazado")
                return self._responder(s, "De acuerdo, no la envío. Si cambias de idea, di «envíala».",
                                       "envio_rechazado")
            if (s.compra is not None and len(literal.split()) <= 4
                    and not re.search(r"\b(?:borra|cancela|cambia|corrige|esta mal|equivocad|hora)", literal)):
                # «Si, Compla» (Whisper, 17/12): no es un «sí» claro, así que no se compra; pero se vuelve a
                # preguntar en vez de soltar la compra y tomar lo siguiente como una búsqueda nueva.
                s.confirmacion_envio = True
                return self._responder(s, "No te he entendido bien. ¿Compro las entradas? Dime sí o no.",
                                       "confirmar_envio")
            return None
        if s.estado == Estado.DATOS_LISTOS and PETICION_ENVIO.fullmatch(literal):
            return self._preparar_envio(s)
        return None

    def _extraer_filtros(self, s: Sesion, texto: str, pred: Prediccion,
                         filtros: dict[str, Any] | None, *, campo: str | None = None
                         ) -> tuple[dict[str, Any], str | None, str]:
        """Extrae únicamente preferencias; nunca solicita ni persiste datos personales."""
        externos = dict(filtros or {})
        if self.extractor is None:
            return externos, None, texto
        try:
            opciones = {"campo_esperado": campo} if campo is not None else {}
            resultado = self.extractor.extraer(texto, pred.intencion, contexto=s.contexto_modelo or s.pregunta,
                                               confianza=pred.confianza, fecha_referencia=self.reloj(), **opciones)
        except Exception:
            return {}, "error_extractor", texto
        if resultado.estado not in {"extraido", "sin_datos"} or resultado.datos:
            motivo = "extraccion_bloqueada" if resultado.estado == "bloqueado" else "extraccion_ambigua"
            return {}, motivo, texto
        if any(k in externos and externos[k] != valor for k, valor in resultado.filtros.items()):
            return {}, "filtros_contradictorios", texto
        return {**externos, **resultado.filtros}, None, getattr(resultado, "consulta", None) or texto

    @staticmethod
    def _actualizar_filtros(s: Sesion, filtros: dict[str, Any]) -> None:
        if FILTROS_UBICACION & filtros.keys():
            for clave in FILTROS_UBICACION:
                s.filtros.pop(clave, None)
            s.preferencias_omitidas.discard("ubicacion")
        if "horario" in filtros:
            s.preferencias_omitidas.discard("horario")
        s.filtros.update(filtros)

    def _aplicar_preferencia(self, s: Sesion, filtros: dict[str, Any]) -> Respuesta:
        self._actualizar_filtros(s, filtros)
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

    def campos_editables(self, s: Sesion) -> tuple[str, ...]:
        if (not self.recoger_datos or s.apertura_municipal or s.listado_municipal
                or s.estado not in {Estado.PORTAL_LOCALIZADO} | ESTADOS_DATOS | ESTADOS_BORRADOR_FINALIZADO):
            return ()
        return tuple(etiqueta for etiqueta in s.campos_formulario
                     if CampoPortal.leer(etiqueta).obligatorio and s.mapa_campos.get(etiqueta))

    def leer_casilla(self, s: Sesion, etiqueta: str, texto: str, *, escrito: bool) -> Any:
        campo = s.mapa_campos[etiqueta]
        # En una casilla de documento siempre se exige la letra, también al dictarla.
        valor, motivo = self._extraer_dato_motivo(s, campo, texto, escrito=escrito or campo in {"dni", "documento"})
        if valor is None:
            raise ValueError(self._ayuda_dato(s, campo, texto, motivo, escrito=escrito))
        return valor

    def editar_campo(self, s: Sesion, etiqueta: str, texto: str) -> Respuesta:
        """Guarda el dato escrito en memoria y deja pendiente cualquier envío."""
        campo = s.mapa_campos[etiqueta]
        if texto:
            s.datos[campo] = self.leer_casilla(s, etiqueta, texto, escrito=True)
        else:
            s.datos.pop(campo, None)
        s.dato_pendiente = None
        s.campos_pendientes.clear()
        s.omitidos.clear()
        s.eligiendo_correccion = s.confirmacion_envio = s.confirmacion_declaracion = False
        s.declaraciones_pendientes.clear()
        s.declaraciones_aceptadas.clear()
        if s.compra is not None and s.compra.fase == "datos" and s.portal_servidor is not None:
            # En una compra, el dato escrito en la casilla deja seguir: la casilla de protección de datos y el
            # «sí» al resumen se preguntan igual. No hace falta decir «envíala» (Whisper lo oye «En Viala»).
            return self._resumir_borrador(s)
        return self._resumir_borrador(s, preparar_portal=False)

    def _registrar_campos(self, s: Sesion, campos: tuple[str | tuple[str, str], ...]) -> None:
        unicos = {}
        for entrada in campos:
            campo = CampoPortal.leer(entrada)
            clave = normalizar_respuesta(campo.etiqueta)
            anterior = unicos.get(clave)
            if campo.etiqueta and (anterior is None or campo.obligatorio and not anterior.obligatorio):
                unicos[clave] = campo
        s.campos_formulario = tuple(c.rotulo for c in unicos.values())
        s.mapa_campos.clear()
        s.campos_extra.clear()
        codigos = codigos_formulario(list(unicos.values()))
        pendientes = [c.etiqueta for c in unicos.values()
                      if c.obligatorio and c.admite_dictado and codigos[c.rotulo] is None]
        clasificar = getattr(self.extractor, "clasificar_campos", None)
        try:
            sugerencias = clasificar(pendientes, CODIGOS) if clasificar and pendientes else {}
        except Exception as error:
            logger.warning("Falló el reconocimiento de campos del formulario (%s).", type(error).__name__)
            sugerencias = {}
        for indice, campo in enumerate(unicos.values()):
            codigo = codigos[campo.rotulo]
            if codigo is None and campo.admite_dictado:
                sugerido = sugerencias.get(campo.etiqueta)
                if sugerido in CODIGOS:
                    codigo = sugerido
                elif campo.tipo in TIPOS_DICTABLES and not TIPO_DOCUMENTO.search(normalizar_respuesta(campo.etiqueta)):
                    codigo = f"formulario:{indice}"
                    s.campos_extra[codigo] = campo
            s.mapa_campos[campo.rotulo] = codigo

    @staticmethod
    def _codigo_campo(s: Sesion, etiqueta: str) -> str | None:
        if etiqueta in s.mapa_campos:
            return s.mapa_campos[etiqueta]
        # Las casillas del navegador del servidor pueden venir sin la marca de obligatorio.
        leida = CampoPortal.leer(etiqueta)
        for rotulo, codigo in s.mapa_campos.items():
            if normalizar_respuesta(CampoPortal.leer(rotulo).etiqueta) == normalizar_respuesta(leida.etiqueta):
                return codigo
        return leida.codigo

    def _campos_por_preparar(self, s: Sesion) -> list[str]:
        etiquetas = (e for e in s.campos_formulario if CampoPortal.leer(e).obligatorio)
        return list(dict.fromkeys(campo for etiqueta in etiquetas
                                  if (campo := self._codigo_campo(s, etiqueta)) is not None and campo not in s.datos))

    def _datos_en_voz(self, s: Sesion) -> str:
        """«tu correo»; «tu nombre, tus apellidos, tu DNI, tu teléfono y tu correo»: todo lo que se va a pedir."""
        nombres = [self._campo(s, c)[3] for c in self._campos_por_preparar(s)] or ["correo"]
        return lista_en_texto([("tus " if n.endswith("s") else "tu ") + n for n in dict.fromkeys(nombres)])

    def _puede_recoger_datos(self, s: Sesion) -> bool:
        return (self.recoger_datos and s.estado in (Estado.PORTAL_LOCALIZADO, Estado.BORRADOR_INCOMPLETO)
                and bool(self._campos_por_preparar(s)))

    @staticmethod
    def _campo(s: Sesion, campo: str) -> tuple[str, str, str, str]:
        if extra := s.campos_extra.get(campo):
            return campo, f"el dato para «{extra.etiqueta}»", f"¿Qué quieres poner en «{extra.etiqueta}»?", extra.etiqueta
        return next(c for c in CAMPOS_SOLICITUD if c[0] == campo)

    def _borrar_datos(self, s: Sesion) -> Respuesta:
        habia = s.olvidar_datos()
        if s.estado in ESTADOS_DATOS | ESTADOS_BORRADOR_FINALIZADO:
            s.estado = Estado.PORTAL_LOCALIZADO
        return self._responder(s, "He borrado tus datos." if habia else "No tenía ningún dato tuyo guardado.",
                               "datos_borrados")

    def _pedir_autorizacion(self, s: Sesion) -> Respuesta:
        s.estado = Estado.ESPERA_AUTORIZACION_DATOS
        nombres = ", ".join(self._campo(s, c)[3] for c in self._campos_por_preparar(s))
        return self._responder(s, f"Para preparar la solicitud necesito tu {nombres}. Solo los usaré en esta "
                                  "conversación y los borraré al terminar. ¿Me autorizas a usarlos?")

    def _empezar_dictado(self, s: Sesion) -> Respuesta:
        s.campos_pendientes = self._campos_por_preparar(s)
        s.omitidos.clear()
        return self._siguiente_campo(s, "Gracias. ")

    def _siguiente_campo(self, s: Sesion, prefijo: str = "") -> Respuesta:
        if s.campos_pendientes:
            s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
            return self._responder(s, prefijo + self._campo(s, s.campos_pendientes[0])[2])
        return self._resumir_borrador(s)

    def _etiqueta_cubierta(self, s: Sesion, etiqueta: str) -> bool:
        campo = self._codigo_campo(s, etiqueta)
        if campo is not None:
            return campo in s.datos
        # «Tipo de documento» se deduce del propio número (DNI, NIE o NIF).
        return bool(TIPO_DOCUMENTO.search(normalizar_respuesta(etiqueta))) and bool(
            s.datos.get("documento") or s.datos.get("dni"))

    def _obligatorio(self, s: Sesion, campo: str) -> bool:
        return any(CampoPortal.leer(e).obligatorio and self._codigo_campo(s, e) == campo
                   for e in s.campos_formulario)

    def _resumir_borrador(self, s: Sesion, *, preparar_portal: bool = True) -> Respuesta:
        obligatorios = [CampoPortal.leer(etiqueta).etiqueta for etiqueta in s.campos_formulario
                        if CampoPortal.leer(etiqueta).obligatorio and not self._etiqueta_cubierta(s, etiqueta)]
        if obligatorios and preparar_portal and s.portal_servidor is not None:
            return self._reclamar_obligatorio(s, obligatorios[0])
        if obligatorios:
            s.estado = Estado.BORRADOR_INCOMPLETO
            if not preparar_portal:
                return self._responder(s, "Borrador guardado. Puedes seguir completándolo aquí.", "borrador_incompleto")
            detalle = ", ".join(f"«{campo}»" for campo in obligatorios)
            falta = "Falta el campo obligatorio" if len(obligatorios) == 1 else "Faltan los campos obligatorios"
            return self._responder(s, f"{falta} {detalle}. Puedes revisar el borrador aquí. "
                                   "No se ha enviado nada.", "borrador_incompleto",
                                   ofrecer_datos=self._puede_recoger_datos(s))
        s.estado = Estado.DATOS_LISTOS
        if not preparar_portal:
            texto = "Borrador guardado."
            if s.portal_servidor is not None:
                texto += " Para revisar el envío, di «envíala»."
            return self._responder(s, texto, "datos_listos")
        if s.portal_servidor is not None:
            return self._preparar_envio(s)
        recogidos = [self._campo(s, codigo)[3] for codigo in s.datos]
        resumen = "Ya tengo tu " + ", ".join(recogidos) if recogidos else "No tengo ningún dato tuyo"
        return self._responder(s, f"{resumen}. Puedes revisar el borrador aquí y no se ha enviado nada. "
                                  "Puedes decir «borra mis datos» cuando quieras.", "datos_listos")

    def _extraer_dato(self, s: Sesion, campo: str, texto: str) -> Any | None:
        return self._extraer_dato_motivo(s, campo, texto)[0]

    def _extraer_dato_motivo(self, s: Sesion, campo: str, texto: str, *, escrito: bool = False) -> tuple[Any | None, str | None]:
        """Valor validado por el extractor para el campo esperado y, si falla, por qué. La intención la fija el estado."""
        if escrito and campo in {"dni", "documento"}:
            from dictado import documento

            return documento(texto, exigir_letra=True)
        try:
            if extra := s.campos_extra.get(campo):
                extraer = getattr(self.extractor, "extraer_campo_formulario", None)
                return (extraer(texto, extra.etiqueta, extra.tipo) if extraer else None), None
            r = self.extractor.extraer(texto, "proporcionar_dato", campo_esperado=campo, contexto=s.contexto_modelo or s.pregunta,
                                       confianza=None, fecha_referencia=self.reloj())
        except Exception:
            return None, None
        if r.estado == "extraido":
            return r.datos.get(campo), None
        return None, (r.motivos[1] if len(r.motivos) > 1 else None)

    @staticmethod
    def _gmail_corregido(texto: str, valor: str) -> str | None:
        try:
            from dictado import gmail_corregido
        except ImportError:  # sin el servicio de intención no hay dictado que corrija nada
            return None
        return gmail_corregido(texto, valor)

    def _confirmar_dato(self, s: Sesion, campo: str, valor: Any, texto: str = "") -> Respuesta:
        s.dato_pendiente = (campo, valor)
        s.estado = Estado.ESPERA_CONFIRMACION_DATO
        if campo == "email" and texto and (tld := self._gmail_corregido(texto, valor)):
            # Nunca cambiar en silencio lo que ha dicho la persona: se dice y se pregunta.
            aviso = (f"Has dicho gmail punto {tld}, pero los correos de Gmail acaban siempre en punto com. "
                     f"He puesto «{valor}». ¿Es correcto?")
            return self._responder(s, aviso, texto_voz=aviso.replace(f"«{valor}»", leer_en_voz(campo, valor)))
        if campo == "nombre" and " " in valor:
            return self._responder(s, f"He entendido «{valor}». ¿Es todo tu nombre de pila? "
                                   "Si incluye un apellido, dime solo tu nombre de pila.", "aclarar_nombre")
        return self._responder(s, f"He entendido «{valor}». ¿Es correcto?",
                               texto_voz=f"He entendido {leer_en_voz(campo, valor)}. ¿Es correcto?")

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
            protegidas = {ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, CONSULTAR_CAMPOS, ABRIR_FORMULARIO, "cancelar_proceso"}
            if len(literal.split()) >= 2 and p.intencion not in protegidas and (
                    p.intencion == "intencion_desconocida" or p.confianza < self.confianza_minima):
                for forma in variantes_transcripcion(texto):
                    alternativa = clasificar(forma, CONTEXTO_BUSQUEDA, revisar_ambiguedad=True)
                    if alternativa.intencion == "solicitar_actividad" and self.confianza_minima <= alternativa.confianza <= 1:
                        return alternativa
                    if alternativa.intencion in protegidas:
                        break
        except Exception:
            return None
        return p if p.intencion == "solicitar_actividad" and self.confianza_minima <= p.confianza <= 1 else None

    def _iniciar_peticion(self, s: Sesion, texto: str, pred: Prediccion,
                         filtros: dict[str, Any] | None, *, actividad: str | None = None) -> Respuesta:
        pendiente = s.categoria_pendiente
        peticion_anterior = s.peticion
        consulta, zona_libre = ubicacion.separar_zona_libre(texto)
        extraidos, motivo, consulta = self._extraer_filtros(s, consulta or actividad or texto, pred, filtros)
        if motivo:
            if pendiente and motivo in {"extraccion_ambigua", "filtros_contradictorios"}:
                return self._preguntar_tipo_actividad(s)
            return self._pedir_aclaracion_filtros(s, True, motivo)
        consulta = actividad or consulta
        anteriores = dict(s.filtros) if pendiente else {}
        omitidas = s.preferencias_omitidas.copy() if pendiente else set()
        categoria = self._interpretar_categoria(s, consulta) if s.estado == Estado.INICIO else None
        if s.estado == Estado.ESPERA_UBICACION and not s.ubicacion:
            s.ubicacion_preguntada = False
        self._reiniciar_busqueda(s)
        s.filtros.update(anteriores)
        if zona_libre:
            self._omitir_ubicacion(s)
        if categoria:
            return self._aplicar_categoria(s, categoria, extraidos, descripcion=consulta)
        s.peticion = consulta
        resultado = self._aplicar_preferencia(s, extraidos)
        if pendiente and resultado.motivo == "abstencion_semantica" and s.candidata_aclaracion is None:
            s.categoria_pendiente = True
            s.peticion = peticion_anterior
            s.filtros = anteriores
            s.preferencias_omitidas = omitidas
            return self._preguntar_tipo_actividad(s)
        return resultado

    @staticmethod
    def _peticion_abierta(texto: str) -> bool:
        """«Quiero salir con mi nieta pero no sé qué hacer»: se pregunta el tipo de actividad."""
        abierta = normalizar_respuesta(DUDA_SOBRE_ACTIVIDAD.sub("", texto).strip())
        return bool(PETICION_ABIERTA.fullmatch(abierta) or SALIDA_SIN_ACTIVIDAD.fullmatch(abierta))

    def _iniciar_busqueda_abierta(self, s: Sesion, texto: str, filtros: dict[str, Any] | None) -> Respuesta:
        consulta, zona_libre = ubicacion.separar_zona_libre(texto)
        extraidos, motivo, consulta = self._extraer_filtros(s, consulta or texto, Prediccion("solicitar_actividad", 1), filtros)
        if motivo:
            return self._pedir_aclaracion_filtros(s, True, motivo)
        categoria = self._interpretar_categoria(s, consulta)
        self._reiniciar_busqueda(s)
        if zona_libre:
            self._omitir_ubicacion(s)
        if categoria:
            return self._aplicar_categoria(s, categoria, extraidos, descripcion=consulta)
        s.peticion = consulta
        s.categoria_pendiente = True
        s.filtros = extraidos
        s.estado = Estado.ESPERA_PREFERENCIA
        return self._preguntar_tipo_actividad(s)

    def _preguntar_tipo_actividad(self, s: Sesion) -> Respuesta:
        return self._responder(s, "¿Te apetece algo de deporte, cultura o un taller? "
                               "También puedes decirme otra actividad.", "pedir_tipo_actividad")

    def _interpretar_categoria(self, s: Sesion, consulta: str) -> str | None:
        interpretar = getattr(self.recomendador, "interpretar_categoria", None)
        if interpretar is None:
            return None
        try:
            return interpretar(consulta)
        except Exception:
            logger.exception("Error al interpretar la categoría (sesión %s)", s.id)
            return None

    def _elegir_categoria(self, s: Sesion, texto: str, categoria: str | None,
                          filtros: dict[str, Any] | None) -> Respuesta | None:
        consulta, zona_libre = ubicacion.separar_zona_libre(texto)
        extraidos, motivo, consulta = self._extraer_filtros(s, consulta or texto, Prediccion("solicitar_actividad", 1), filtros)
        if motivo:
            if categoria is None:
                return None
            return self._pedir_aclaracion_filtros(s, False, motivo)
        if categoria is None:
            categoria = self._interpretar_categoria(s, consulta)
            if categoria is None:
                return None
        descripcion = s.peticion if s.categoria_pendiente and re.search(r"\b(?:con|para) ", s.peticion, re.I) else ""
        if not s.filtros.get("categoria_actividad") and not s.categoria_pendiente:
            self._reiniciar_busqueda(s)
        if zona_libre:
            self._omitir_ubicacion(s)
        return self._aplicar_categoria(s, categoria, extraidos, descripcion=descripcion)

    def _aplicar_categoria(self, s: Sesion, categoria: str, filtros: dict[str, Any],
                          *, descripcion: str) -> Respuesta:
        s.peticion = f"{categoria}. {descripcion}" if descripcion else categoria
        s.categoria_pendiente = False
        s.tipos_rechazados.clear()
        s.fichas_rechazadas.clear()
        return self._aplicar_preferencia(s, {**filtros, "categoria_actividad": categoria})

    @staticmethod
    def _separar_preferencia_omitida(texto: str, pendiente: str | None) -> tuple[str | None, str]:
        restante, zona_libre = ubicacion.separar_zona_libre(texto)
        if zona_libre:
            return "ubicacion", restante
        partes = SEPARADOR_PREFERENCIA.split(texto, maxsplit=1)
        candidatas = [(texto, "")]
        if len(partes) == 2:
            candidatas.extend(zip(partes, reversed(partes)))
        for clausula, restante in candidatas:
            libre = PREFERENCIA_LIBRE.fullmatch(normalizar_respuesta(clausula))
            if libre:
                referido = libre["campo"] or libre["antepuesto"] or libre["lugar"]
                campo = ("horario" if referido in {"hora", "horario"} else "ubicacion") if referido else pendiente
                if campo:
                    return campo, restante
        return None, texto

    def _entender_preferencia(self, s: Sesion, texto: str, literal: str,
                             filtros: dict[str, Any] | None) -> Respuesta | None:
        pendiente = s.preferencia_pendiente
        if (re.search(r"[?¿]", texto) or clausula_nueva(texto)
                or any(p.fullmatch(literal) for p in (PREGUNTA_LUGAR, PREGUNTA_HORARIO, PREGUNTA_PRECIO))):
            return None
        omitida, restante = self._separar_preferencia_omitida(texto, pendiente)
        if PREFIJO_ACTIVIDAD.search(normalizar_respuesta(restante)):
            return None
        condicion = CONDICION_PREFERENCIA.match(restante)
        if condicion:
            restante = restante[condicion.end():]
        reformulada = re.sub(r"^\s*no(?:[,.:]\s*(?=mejor\b|en\b|por\b)|\s+(?=mejor\b))",
                             "", restante, flags=re.I)
        literal_preferencia = normalizar_respuesta(reformulada)
        dia = PREFERENCIA_DIA.fullmatch(literal_preferencia)
        if dia:
            hoy = self.reloj()
            dias = (DIAS_SEMANA.index(dia["dia"]) - hoy.weekday()) % 7
            if dias == 0 and not dia["referencia"] and not dia["siguiente"]:
                self._desvincular_propuesta(s)
                s.estado = Estado.ESPERA_PREFERENCIA
                return self._responder(s, "¿Te refieres a hoy o a ese mismo día de la semana que viene?",
                                       "aclarar_fecha")
            siguiente = dia["referencia"] == "proximo " or bool(dia["siguiente"])
            fecha = hoy + timedelta(days=7 if dias == 0 and siguiente else dias)
            reformulada = f"{fecha.isoformat()}{dia['turno'] or ''}"
        campos = FILTROS_UBICACION | {"horario"}
        if omitida or condicion or dia or PREFIJO_PREFERENCIA.search(literal_preferencia):
            campos |= {"fecha_actividad", "precio_maximo"}
        respuesta, motivo = dict(filtros or {}), None
        if reformulada:
            respuesta, motivo, _ = self._extraer_filtros(s, reformulada, Prediccion("proporcionar_preferencia", 1),
                                                        filtros, campo="ubicacion")
        cambia = campos & respuesta.keys()
        explicita = condicion and (condicion["tras_si"] or condicion["directa"])
        if (explicita or (omitida and restante)) and (motivo or not cambia):
            self._desvincular_propuesta(s)
            s.estado = Estado.ESPERA_PREFERENCIA
            return self._responder(s, "¿Qué condición quieres que tenga en cuenta para esta actividad?",
                                   "aclarar_preferencia")
        if not omitida and not cambia:
            return None
        if omitida:
            claves = FILTROS_UBICACION if omitida == "ubicacion" else {"horario"}
            if claves & respuesta.keys():
                self._desvincular_propuesta(s)
                s.estado = Estado.ESPERA_PREFERENCIA
                s.preferencia_pendiente = omitida
                return self._preguntar_preferencia(s)
            if pendiente and pendiente != omitida and not (claves & s.filtros.keys() or cambia):
                return self._preguntar_preferencia(s)
            s.preferencias_omitidas.add(omitida)
            if omitida == "ubicacion":
                s.ubicacion = {}
                s.ubicacion_preguntada = True
            for clave in claves:
                s.filtros.pop(clave, None)
        self._actualizar_filtros(s, respuesta)
        if s.categoria_pendiente:
            return self._preguntar_tipo_actividad(s)
        return self._buscar(s)

    def _parece_peticion(self, texto: str) -> bool:
        """Una pregunta o una búsqueda clara para BETO (≥ 0,95; los nombres no pasan de 0,85) no es un nombre."""
        if "?" in texto or "¿" in texto:
            return True
        try:
            p = self.clasificador.clasificar_contextual(texto, CONTEXTO_BUSQUEDA, revisar_ambiguedad=True)
        except Exception:
            return False
        return p.intencion == "solicitar_actividad" and p.confianza >= UMBRAL_PETICION_EN_NOMBRE

    def _cambiar_desde_datos(self, s: Sesion, texto: str, literal: str, campo: str | None = None) -> Respuesta | None:
        # Un dato mal oído («Arrobajemail.com») no es una búsqueda nueva: se pide otra vez con su ayuda.
        if campo and parece_dato(campo, texto, getattr(s.campos_extra.get(campo), "tipo", "")):
            return None
        if self._intencion_busqueda_neutra(texto, literal) is None:
            return None
        # No usar el turno capturado como dato para una búsqueda, ni siquiera si
        # parece un cambio de intención: podría contener información personal.
        self._reiniciar_busqueda(s)
        s.estado = Estado.INICIO
        return self._responder(s, "Dejo el borrador anterior y sus datos. Dime de nuevo qué quieres buscar, "
                               "sin dictar datos personales.", "cambio_desde_datos")

    def _procesar_datos(self, s: Sesion, texto: str, literal: str, revision_vista: int | None, *, escrito: bool) -> Respuesta:
        # La autorización se decide solo con frases literales; BETO no interviene.
        if s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            if literal in AUTORIZO:
                if revision_vista is not None and revision_vista != s.revision_dialogo:
                    return self._aclarar(s, "autorizacion_no_clara")
                return self._empezar_dictado(s)
            if dice_no(literal):  # cualquier «no» es un rechazo; el permiso solo se concede con un sí claro
                s.estado = Estado.PORTAL_LOCALIZADO
                return self._responder(s, "De acuerdo, no usaré tus datos. Tienes la página por si la necesitas.",
                                       "datos_rechazados")
            return self._cambiar_desde_datos(s, texto, literal) or self._aclarar(s, "autorizacion_no_clara")
        campo_pendiente, anterior = s.dato_pendiente or (None, None)
        nombre_compuesto = campo_pendiente == "nombre" and " " in anterior
        if s.estado == Estado.ESPERA_CONFIRMACION_DATO and (
                literal in ES_CORRECTO or (nombre_compuesto and literal in CONFIRMA_NOMBRE_COMPUESTO)):
            if revision_vista is not None and revision_vista != s.revision_dialogo:
                return self._confirmar_dato(s, campo_pendiente, anterior)
            s.datos[campo_pendiente] = anterior
            s.dato_pendiente = None
            s.campos_pendientes.remove(campo_pendiente)
            return self._siguiente_campo(s, "Perfecto. ")
        # Una consulta de campos es de lectura. No confundirla con un valor de
        # la ficha, ni con una orden de búsqueda si el nombre no pasa el filtro.
        try:
            leer = getattr(self.clasificador, "clasificar_lectura", None)
            if s.campos_formulario and leer and leer(texto) is not None:
                return self._consultar_campos(s)
            pred = self.clasificador.clasificar(texto, s.contexto_modelo or s.pregunta)
            if math.isfinite(pred.confianza) and self.confianza_minima <= pred.confianza <= 1:
                if pred.intencion == "cancelar_proceso":
                    return self._cancelar(s)
                if pred.intencion == CONSULTAR_CAMPOS:
                    return self._consultar_campos(s)
        except Exception:
            pass
        if s.estado == Estado.ESPERA_CONFIRMACION_DATO:
            dato = re.sub(r"^\s*no\s*[,.:]\s*", "", texto, flags=re.I) if nombre_compuesto else texto
            valor = None if literal in NO_CORRECTO else self._extraer_dato_motivo(s, campo_pendiente, dato, escrito=escrito)[0]
            if valor is not None:
                return self._confirmar_dato(s, campo_pendiente, valor, dato)
            if literal in NO_CORRECTO or empieza_por_no(literal):
                s.dato_pendiente = None
                s.estado, s.intentos_dato = Estado.ESPERA_DATO, 0
                return self._responder(s, self._campo(s, campo_pendiente)[2] if nombre_compuesto else "Vale, repítelo, por favor.")
            return (self._cambiar_desde_datos(s, texto, literal, campo_pendiente)
                    or self._aclarar(s, "confirmacion_no_clara"))
        if revision_vista is not None and revision_vista != s.revision_dialogo:
            return self._responder(s, self._campo(s, s.campos_pendientes[0])[2])
        campo = s.campos_pendientes[0]  # ESPERA_DATO
        if literal in OMITIR:
            s.omitidos.append(campo)
            s.campos_pendientes.pop(0)
            return self._siguiente_campo(s, "De acuerdo, lo omito. ")
        valor, motivo = self._extraer_dato_motivo(s, campo, texto, escrito=escrito)
        if valor is not None:
            # «¿Hay clases de pilates cerca?» puede pasar por un nombre: si parece una petición, primero se
            # mira si es un cambio de tema y, si no, se pide confirmar en lugar de guardarlo sin preguntar.
            sospechosa = campo in NOMBRES_SIN_CONFIRMACION and self._parece_peticion(texto)
            if sospechosa and (cambio := self._cambiar_desde_datos(s, texto, literal, campo)) is not None:
                return cambio
            if (not sospechosa and campo in NOMBRES_SIN_CONFIRMACION and isinstance(valor, str)
                    and not (campo == "nombre" and " " in valor)
                    and literal == normalizar_respuesta(valor)):
                s.datos[campo] = valor
                s.campos_pendientes.pop(0)
                return self._siguiente_campo(s)
            return self._confirmar_dato(s, campo, valor, texto)
        cambio = self._cambiar_desde_datos(s, texto, literal, campo)
        if cambio is not None:
            return cambio
        s.intentos_dato += 1
        return self._responder(s, self._ayuda_dato(s, campo, texto, motivo, escrito=escrito), "dato_no_valido")

    def _ayuda_dato(self, s: Sesion, campo: str, entrada: str, motivo: str | None, *, escrito: bool) -> str:
        """Una frase que dice qué ha fallado y cómo decirlo, en lugar de un «no te he entendido»."""
        if campo == "direccion_via":
            return "Dime el tipo y el nombre de la vía, por ejemplo, «calle de la Paz». El número va aparte."
        if campo == "numero_via":
            return "Dime solo el número del portal, por ejemplo, «12» o «12 B»."
        if escrito and campo in {"dni", "documento"}:
            if motivo == "documento_letra_no_coincide":
                from dictado import letra_final_documento

                letra = letra_final_documento(entrada)
                return (f"He leído la letra {letra}. No coincide con las cifras que has escrito. "
                        "Copia el número y la letra tal como aparecen en tu documento.")
            if motivo == "documento_pasaporte":
                return "Este formulario pide DNI o NIE. Si no tienes ninguno, puedes escribir «saltar»."
            if motivo == "documento_sin_letra":
                return "Me falta la letra final. Escribe el número completo con la letra de tu documento."
            return ("Escribe el documento tal como aparece en la tarjeta. El DNI lleva ocho cifras y una letra. "
                    "El NIE lleva una letra, siete cifras y otra letra.")
        if campo in {"dni", "documento"} and motivo in {None, "documento_formato"}:
            literal = normalizar_respuesta(entrada)
            if TIPO_NIE.search(literal):
                return ("Vale, es un NIE. Dime primero su letra: equis, i griega o zeta. "
                        "Después los siete números y la letra del final.")
            if TIPO_NIF.search(literal):
                return ("Dime el NIF con los ocho números y la letra. Si empieza por una letra, "
                        "como ka, ele o eme, dímela primero.")
            if motivo == "documento_formato":
                return ("Hay una parte del documento que no pude reconocer. Lee cada cifra por separado y termina "
                        "con la letra. Si lo prefieres, puedes escribirlo.")
        texto = AYUDA_DATO.get(motivo) or f"No he podido entender {self._campo(s, campo)[1]}. Repítelo despacio."
        if motivo == "documento_letra_no_coincide":
            from dictado import letra_final_documento

            letra = LETRAS_EN_VOZ.get(letra_final_documento(entrada))
            if letra:
                texto = f"He leído la letra {letra}. {texto}"
        if s.intentos_dato >= 2:
            texto += AYUDA_INSISTENTE.get(campo, "")
        if motivo not in AYUDA_DATO and not self._obligatorio(s, campo):
            texto += " Si prefieres no decirlo, di «saltar»."
        return texto

    def procesar(self, s: Sesion, texto: str,
                 filtros: dict[str, Any] | None = None, *, revision_vista: int | None = None,
                 escrito: bool = False) -> Respuesta:
        """Procesa una intervención; si no se entiende y hay intérprete, le pide una segunda lectura."""
        # «Eh, sí, sí, ¿eh?» se entiende como «Sí.». «…, creo» ante un permiso es una duda y se deja.
        permiso = self._permiso_pendiente(s)
        texto = quitar_muletillas(texto, permiso_pendiente=permiso, dictando=s.estado == Estado.ESPERA_DATO)
        if s.estado != Estado.ESPERA_DATO and es_si_hablado(texto, permiso_pendiente=permiso):
            texto = "Sí."  # «Vale...», «Ok», «Okey, vale», «Sí, claro»: valen lo mismo que «Sí.» en cualquier pregunta
        elif es_si_en(self._pregunta_si_no(s), texto):
            texto = "Sí."  # «Sí, ese museo», «Sí, ábrela», «Sí, te los doy», «Vale, lo acepto», «Sí, cómpralas»
        apertura_pendiente = s.confirmacion_apertura and s.estado == Estado.PORTAL_LOCALIZADO
        r = self._procesar_turno(s, texto, filtros, revision_vista=revision_vista, escrito=escrito)
        if (apertura_pendiente and r.motivo in MOTIVOS_INTERPRETE | {"texto_vacio"}
                and s.estado == Estado.PORTAL_LOCALIZADO and not s.confirmacion_apertura
                and not (s.apertura_municipal or s.bloqueo_municipal or s.fallo_apertura)
                and self._intento_de_respuesta(texto)):
            # No se ha entendido la respuesta a «¿Abro la página?»: se vuelve a preguntar lo mismo, en vez de
            # cambiar de pregunta y dejar que el «sí» siguiente ya no abra nada. Si pide otra cosa
            # («¿Puedes mostrar otra actividad?»), se atiende como antes.
            return self._preguntar_apertura(
                s, "No te he oído bien. " if r.motivo == "texto_vacio" else "No te he entendido bien. ")
        return r

    def _procesar_turno(self, s: Sesion, texto: str, filtros: dict[str, Any] | None, *,
                        revision_vista: int | None, escrito: bool) -> Respuesta:
        estado_previo = s.estado
        pregunta_previa = s.pregunta
        turno_contextual = ((s.listado_municipal and s.confirmacion_apertura)
                            or s.motivo_previo in OFERTAS_LOCALES or s.motivo_previo == "cambiar_zona"
                            or bool(s.opciones_listadas)
                            or estado_previo == Estado.ESPERA_UBICACION)
        r = self._procesar_base(s, texto, filtros, revision_vista=revision_vista, escrito=escrito)
        if not (estado_previo in ESTADOS_INTERPRETE and s.estado in ESTADOS_INTERPRETE
                and r.motivo in MOTIVOS_INTERPRETE and s.candidata_aclaracion is None):
            return r
        # Segunda lectura de lo no entendido: primero por cómo suena (sin LLM), después el intérprete.
        if s.estado not in (Estado.ESPERA_UBICACION, Estado.PORTAL_LOCALIZADO):
            nombre = actividad_parecida(texto, self._nombres_actividades())
            if nombre:
                _, zona_libre = ubicacion.separar_zona_libre(texto)
                nueva = self._iniciar_peticion(s, texto if zona_libre else nombre,
                                              Prediccion("solicitar_actividad", self.confianza_minima), None,
                                              actividad=nombre)
                s.actividad_corregida = True
                return self._anunciar(s, nombre, nueva)
        if self.interprete is not None and not turno_contextual and estado_previo != Estado.ESPERA_ACEPTACION:
            return self._con_interprete(s, texto, pregunta_previa, filtros, revision_vista=revision_vista) or r
        return r

    @staticmethod
    def _intento_de_respuesta(texto: str) -> bool:
        """Corto, sin preguntar y sin pedir otra cosa: «Sí, creo», «Patata frita azul». Nunca concede nada."""
        literal = normalizar_respuesta(texto)
        return (len(literal.split()) <= 4 and not re.search(r"[¿?]", texto)
                and not re.search(r"\botr[oa]s?\b", literal) and not OTRA_OPERACION.search(texto))

    @staticmethod
    def _permiso_pendiente(s: Sesion) -> bool:
        """Hay una pregunta cuyo «sí» autoriza algo: abrir, aceptar un aviso, usar datos, confirmar o comprar."""
        return (s.confirmacion_apertura or s.confirmacion_aviso or s.confirmacion_envio
                or s.confirmacion_declaracion or s.oferta_datos_pendiente
                or s.estado in (Estado.ESPERA_AUTORIZACION_DATOS, Estado.ESPERA_CONFIRMACION_DATO))

    @staticmethod
    def _pregunta_si_no(s: Sesion) -> str | None:
        """Qué pregunta de sí o no está esperando respuesta (para entender «Sí, ábrela» o «Sí, te los doy»)."""
        if s.confirmacion_envio:
            return "compra"
        if s.confirmacion_declaracion:
            return "declaracion"
        if s.estado == Estado.ESPERA_AUTORIZACION_DATOS:
            return "permiso"
        if s.estado == Estado.ESPERA_CONFIRMACION_DATO:
            return "dato"
        if s.confirmacion_apertura and s.estado == Estado.PORTAL_LOCALIZADO:
            return "apertura"
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            return "aceptacion"
        return None

    def _anunciar(self, s: Sesion, nombre: str, r: Respuesta) -> Respuesta:
        """Decir lo que se ha entendido, para que el usuario pueda corregirlo."""
        return self._responder(s, r.texto, r.motivo, r.siguiente_modulo, detallado=True,
                               texto_usuario=f"Creo que dices {nombre}. {r.texto}")

    # --- Interpretación contextual de turnos que las reglas no resuelven ---

    def _nombres_actividades(self) -> list[str]:
        nombres = getattr(self.recomendador, "nombres_actividades", None)
        try:
            return list(nombres()) if nombres else []
        except Exception:
            return []

    def _actividad_valida(self, nombre: str) -> str | None:
        import difflib
        if not nombre:
            return None
        catalogo = {ubicacion.clave(n): n for n in self._nombres_actividades()}
        k = ubicacion.clave(nombre)
        if k in catalogo:
            return catalogo[k]
        parecida = difflib.get_close_matches(k, list(catalogo), n=1, cutoff=.85)
        return catalogo[parecida[0]] if parecida else None

    @staticmethod
    def _lugar_valido(lugar: str) -> dict[str, Any] | None:
        return (ubicacion.interpretar(lugar) or ubicacion.aproximado(lugar)) if lugar else None

    def _interpretar(self, s: Sesion, texto: str, pregunta: str | None = None, *, candidata: str | None = None,
                     paso: str = ""):
        if s.estado in ESTADOS_DATOS:
            return None
        try:
            actividades = self._nombres_actividades()
            if candidata and candidata not in actividades:
                actividades.insert(0, candidata)
            return self.interprete.interpretar(
                texto, pregunta=pregunta if pregunta is not None else s.pregunta,
                tema=s.propuesta.nombre if s.propuesta else s.tema,
                actividades=actividades, barrios=[n for _, n, _ in ubicacion._barrios()], paso=paso)
        except Exception:
            logger.exception("Error en el intérprete (sesión %s)", s.id)
            return None

    def _corregir_actividad(self, s: Sesion) -> Respuesta | None:
        """Búsqueda sin resultado: ¿la petición era una actividad del catálogo mal oída?"""
        if s.actividad_corregida or not s.peticion or not palabras_distintivas_peticion(s.peticion):
            return None
        s.actividad_corregida = True
        nombre = actividad_parecida(s.peticion, self._nombres_actividades())
        if nombre is None and self.interprete is not None:
            lectura = self._interpretar(s, s.peticion, "¿Qué actividad te gustaría hacer?")
            nombre = self._actividad_valida(lectura.actividad) if lectura and lectura.tipo == "pedir_actividad" else None
        if not nombre or ubicacion.clave(nombre) in ubicacion.clave(s.peticion):
            return None
        s.peticion = nombre
        return self._anunciar(s, nombre, self._buscar(s))

    def _con_interprete(self, s: Sesion, texto: str, pregunta: str, filtros: dict[str, Any] | None,
                        *, revision_vista: int | None = None, apertura_pendiente: bool = False) -> Respuesta | None:
        oferta_local = s.estado == Estado.ESPERA_PREFERENCIA and s.motivo_previo in OFERTAS_LOCALES
        paso = OFERTAS_LOCALES[s.motivo_previo] if oferta_local else ""
        if s.opciones_listadas:
            paso = "elegir entre las actividades que se ofrecen o cambiar la búsqueda"
        if apertura_pendiente:
            paso = "decidir si abrir el formulario de la actividad, con posible reserva temporal"
        lectura = self._interpretar(s, texto, pregunta, paso=paso)
        if lectura is None:
            return None
        literal = normalizar_respuesta(texto)
        if oferta_local:
            if (lectura.tipo == "aceptar" and lectura.aceptacion_clara and not empieza_por_no(literal)
                    and not re.search(r"[¿?]", texto)):
                return self._decidir_oferta_local(s, aceptar=True)
            if lectura.tipo == "rechazar":
                return self._decidir_oferta_local(s, aceptar=False)
        if apertura_pendiente:
            if lectura.tipo == "rechazar":
                s.confirmacion_apertura = False
                return self._responder(s, "De acuerdo. No he abierto el formulario.", "apertura_rechazada")
            if (lectura.tipo in {"aceptar", "ver_formulario"} and lectura.aceptacion_clara
                    and not NEGACION_VISTA.search(texto) and not OTRA_OPERACION.search(texto)
                    and not CONDICION_PREFERENCIA.match(texto)
                    and (lectura.tipo != "aceptar" or not re.search(r"[¿?]", texto))):
                return self._confirmar_apertura(s, revision_vista)
        if s.estado == Estado.PORTAL_LOCALIZADO:
            if lectura.tipo == "leer_campos" and (s.campos_formulario or apertura_pendiente):
                return self._consultar_campos(s)
            if (lectura.tipo == "ver_formulario" and s.listado_municipal
                    and not NEGACION_VISTA.search(texto) and not OTRA_OPERACION.search(texto)):
                return self._consultar_campos(s) if s.campos_formulario else self._solicitar_apertura(s)
        if (lectura.tipo == "descartar_busqueda" and s.peticion
                and s.estado in {Estado.ESPERA_UBICACION, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION}):
            return self._cancelar(s, nueva_busqueda=True)
        if lectura.tipo == "pedir_actividad" and not empieza_por_no(literal):
            nombre = self._actividad_valida(lectura.actividad)
            if nombre:
                return self._iniciar_peticion(s, texto, Prediccion("solicitar_actividad", self.confianza_minima),
                                              filtros, actividad=nombre)
        if lectura.tipo == "dar_lugar" and (s.peticion or s.opciones_listadas):
            lugar = self._lugar_valido(lectura.lugar)
            if lugar:
                return self._cambiar_lugar(s, lugar)
        if (lectura.tipo == "sin_preferencia_lugar" and (s.peticion or s.opciones_listadas)
                and s.estado in {Estado.ESPERA_UBICACION, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION}):
            s.preferencias_omitidas.add("ubicacion")
            return self._cambiar_lugar(s, {})
        if lectura.tipo == "detalle_actividad" and s.propuesta:
            return self._responder_detalle(s, lectura.detalle)
        if lectura.tipo == "ajustar_preferencia" and s.peticion:
            pred = Prediccion("proporcionar_preferencia", self.confianza_minima)
            extraidos, motivo, _ = self._extraer_filtros(s, texto, pred, filtros)
            if extraidos and motivo is None:
                return self._aplicar_preferencia(s, extraidos)
            if s.estado == Estado.ESPERA_UBICACION:
                return None
            return self._responder(s, "¿Qué condición quieres que tenga en cuenta para esta actividad?",
                                   "aclarar_preferencia")
        if lectura.tipo == "aceptar" and s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            # Resolver el interés por la propuesta permite localizar la ficha. Abrirla,
            # usar datos y enviar la inscripción se autorizan en sus propios estados.
            if (lectura.aceptacion_clara and revision_vista in (None, s.revision_dialogo)
                    and not re.search(r"[¿?]", texto) and not empieza_por_no(literal)):
                if s.peticion:
                    preferencia = self._entender_preferencia(s, texto, literal, filtros)
                    if preferencia is not None:
                        return preferencia
                if not CONDICION_PREFERENCIA.match(texto):
                    return self._aceptar(s)
            return self._responder(s, f"¿Quieres seguir con {s.propuesta.nombre} o prefieres otra actividad?",
                                   "confirmar_aceptacion", detallado=True)
        if lectura.tipo == "rechazar" and s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            if revision_vista not in (None, s.revision_dialogo):
                return self._aclarar(s, "respuesta_ambigua")
            return self._rechazar(s, normalizar_respuesta(texto))
        if lectura.tipo == "saludo" and s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA):
            pregunta = f"¿Seguimos con {s.tema}?" if s.tema else "¿Qué actividad te gustaría hacer?"
            return self._responder(s, f"¡Hola! {pregunta}", "saludo")
        return None

    def _procesar_base(self, s: Sesion, texto: str,
                       filtros: dict[str, Any] | None = None, *, revision_vista: int | None = None,
                       escrito: bool = False) -> Respuesta:
        """Procesa una intervención de voz ya transcrita.

        Los filtros son atributos estructurados por un componente de extracción,
        no intenciones ni valores dictados sin verificar. No se persiste la sesión.
        """
        literal = normalizar_respuesta(texto)
        if s.estado == Estado.ESPERA_ACEPTACION and literal not in AFIRMATIVAS and es_afirmacion(literal):
            # Respuesta a «¿Te interesa?»: «Vale, me interesa» es un sí, no una búsqueda nueva.
            texto, literal = "Sí.", "si"
        if REPETIR_RESPUESTA.fullmatch(literal):
            return self._repetir(s, despacio="mas despacio" in literal or "mas lento" in literal)
        if entradas.habla_de_tarjeta(texto):
            # Ni se dicta ni se guarda: ni siquiera se repite lo dicho. Y ningún «sí» pendiente sobrevive a
            # este turno: el siguiente «sí» no puede abrir, aceptar un aviso ni enviar.
            s.confirmacion_apertura = s.confirmacion_aviso = False
            s.confirmacion_envio = s.confirmacion_declaracion = False
            return self._responder(s, TEXTO_TARJETA, "tarjeta_no_se_usa")
        if s.cine is None and s.cine_abierta and s.cine_abierta.get("fase") and s.compra is None:
            return self._turno_confirmar_cine(s, texto, literal)
        if (s.cine is None and s.cine_abierta and not s.recogiendo_datos and s.compra is None
                and cine.ya_elegidas(literal)):
            return self._cine_continuar(s)
        if s.cine is not None:
            respuesta = self._turno_cine(s, texto, literal)
            if respuesta is not None:
                return respuesta
        elif (self.cines is not None and not s.recogiendo_datos and s.compra is None and s.portal_servidor is None
              and cine.pide_cine(literal)):
            return self._empezar_cine(s, texto, literal)
        if s.compra is not None and s.compra.fase in ("cantidad", "dia", "hora") and literal not in BORRAR_DATOS:
            return self._turno_compra(s, texto)
        if s.estado == Estado.CANCELADO:
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
            return self._responder(s, "La búsqueda está cancelada. Dime qué quieres buscar cuando quieras.")
        if literal in CANCELACIONES:
            return self._cancelar(s)
        if literal in BORRAR_DATOS:
            s.confirmacion_apertura = False
            s.confirmacion_aviso = False
            return self._borrar_datos(s)
        if s.estado in {Estado.ESPERA_UBICACION, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION}:
            if CAMBIO_SIN_CONTINUACION.fullmatch(literal):
                return self._cancelar(s, nueva_busqueda=True)
            if s.estado == Estado.ESPERA_UBICACION and CAMBIAR_ACTIVIDAD.fullmatch(literal):
                return self._cancelar(s, nueva_busqueda=True)
            if rechazo := RECHAZO_EXPLICITO.fullmatch(literal):
                nombrada = palabras_distintivas_peticion(rechazo[1])
                actual = palabras_distintivas_peticion(s.peticion)
                if s.propuesta:
                    if self._rechaza_tipo(s.propuesta, literal):
                        return self._rechazar(s, literal)
                elif (nombrada and nombrada <= actual) or (s.peticion and REFERENCIA_ACTUAL.fullmatch(rechazo[1])):
                    return self._cancelar(s, nueva_busqueda=True)
                if PREFIJO_ACTIVIDAD.search(literal):
                    if s.estado == Estado.ESPERA_UBICACION:
                        return self._preguntar_ubicacion(s)
                    return self._aclarar(s, "respuesta_ambigua")
        if s.estado == Estado.PORTAL_LOCALIZADO and s.fallo_apertura:
            if (not s.listado_municipal and s.confirmacion_apertura and literal in CONFIRMACIONES_APERTURA):
                if revision_vista is not None and revision_vista != s.revision_dialogo:
                    return self._explicar_fallo_apertura(s)
                s.confirmacion_apertura = False
                return self._aceptar(s)
            if (CAMBIAR_ACTIVIDAD.fullmatch(literal) or (literal in AFIRMATIVAS and not s.confirmacion_apertura
                    and s.fallo_apertura in {"campos_no_verificados", "portal_sin_respuesta"}
                    and (revision_vista is None or revision_vista == s.revision_dialogo))):
                return self._alternativa_al_formulario(s)
            if literal in NEGATIVAS or literal in {"dejalo", "salir"}:
                return self._cancelar(s, nueva_busqueda=True)
            if literal in {"reintenta", "reintentar", "intentalo otra vez", "vuelve a intentarlo"}:
                return self._solicitar_apertura(s)
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta and (
                literal in NEGATIVAS or self._rechaza_tipo(s.propuesta, literal)):
            return self._rechazar(s, literal)
        if s.estado == Estado.ESPERA_UBICACION:
            return self._recibir_ubicacion(s, texto, filtros)
        if (s.estado == Estado.ESPERA_PREFERENCIA and s.peticion
                and s.motivo_previo in OFERTAS_CAMBIO_ZONA | {"cambiar_zona"}
                and literal not in NEGATIVAS and ubicacion.sin_preferencia(texto)):
            self._omitir_ubicacion(s)
            return self._buscar(s)
        if s.estado == Estado.ESPERA_PREFERENCIA and s.opciones_listadas:
            n = ordinal(texto)
            if n is not None and -len(s.opciones_listadas) <= n < len(s.opciones_listadas):
                s.peticion = s.opciones_listadas[n]
                s.opciones_listadas.clear()
                s.filtros.pop("categoria_actividad", None)
                return self._buscar(s)
        if ((s.peticion or s.opciones_listadas) and s.candidata_aclaracion is None
                and (self.preguntar_ubicacion and not (FILTROS_UBICACION & s.filtros.keys())
                     or s.motivo_previo in OFERTAS_LOCALES or s.motivo_previo == "cambiar_zona")
                and s.preferencia_pendiente != "ubicacion"
                and s.estado in (Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION)):
            lugar = ubicacion.solo_lugar(texto)
            if lugar:
                return self._cambiar_lugar(s, lugar)
        if s.estado == Estado.ESPERA_PREFERENCIA:
            if (literal and literal == normalizar_respuesta(s.peticion)
                    and (s.motivo_previo in OFERTAS_LOCALES or s.opciones_listadas)):
                return self._buscar(s)
            if s.motivo_previo in OFERTAS_LOCALES:
                if literal in AFIRMATIVAS or es_afirmacion(literal):
                    return self._decidir_oferta_local(s, aceptar=True)
                if literal in NEGATIVAS:
                    return self._decidir_oferta_local(s, aceptar=False)
            if (self.interprete is not None and literal
                    and (s.motivo_previo in OFERTAS_LOCALES or s.motivo_previo == "cambiar_zona" or s.opciones_listadas)):
                r = self._con_interprete(s, texto, s.pregunta, filtros, revision_vista=revision_vista)
                if r is not None:
                    return r
        estado_busqueda = s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION)
        consulta, zona_libre = ubicacion.separar_zona_libre(texto) if estado_busqueda else (texto, False)
        nombra = getattr(self.recomendador, "nombra_actividad", None)
        if (estado_busqueda and pide_recomendacion(consulta) and not (nombra and nombra(consulta))
                and getattr(self.recomendador, "abiertas", None)
                and not self._peticion_abierta(consulta)):
            # Si el recomendador no sabe listar las abiertas, se pregunta el tipo de actividad.
            s.quiere_recomendacion = True
            if zona_libre:
                self._omitir_ubicacion(s)
                return self._recomendar(s)
            if self.preguntar_ubicacion and not s.ubicacion_preguntada and not s.ubicacion:
                return self._preguntar_ubicacion(s)
            return self._recomendar(s)
        varias = getattr(self.recomendador, "nombra_actividades", None)
        if estado_busqueda and varias and len(varias(consulta)) >= 2:
            # «Yoga o pilates»: el extractor no admite disyunciones; se buscan por nombre.
            self._reiniciar_busqueda(s)
            s.peticion, s.actividad_corregida = consulta, False
            if zona_libre:
                self._omitir_ubicacion(s)
            return self._buscar(s)
        if s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA) and es_saludo(texto):
            pregunta = f"¿Seguimos con {s.tema}?" if s.tema else "¿Qué actividad te gustaría hacer?"
            cortesia = "Muy bien, gracias. " if re.search(r"\bcomo (estas|esta|te va)\b", normalizar_respuesta(texto)) else ""
            return self._responder(s, f"¡Hola! {cortesia}{pregunta}", "saludo")
        if (s.estado == Estado.ESPERA_PREFERENCIA and s.candidata_aclaracion is None and s.motivo_previo in OFRECE_OTRA
                and normalizar_respuesta(texto) in AFIRMATIVAS | {"vale", "claro", "venga", "bueno", "si vale", "vale si"}):
            # «Sí» a «¿Quieres buscar otra actividad?»: falta saber cuál.
            # «¿Buscamos otra?» → sí: proponer directamente las que están abiertas.
            return self._recomendar(s)
        espera_categoria = s.categoria_pendiente or (
            s.estado == Estado.ESPERA_PREFERENCIA and not s.preferencia_pendiente and "categoria_actividad" in s.filtros
        )
        interpretar_propuesta = (s.estado == Estado.ESPERA_ACEPTACION and s.propuesta is not None
                                 and self.interprete is not None)
        if estado_busqueda:
            if s.peticion and VOLVER_UN_PASO.fullmatch(literal):
                return self._volver_en_busqueda(s)
            exploratoria = DUDA_SOBRE_ACTIVIDAD.sub("", consulta).strip()
            abierta = normalizar_respuesta(exploratoria)
            if PETICION_ABIERTA.fullmatch(abierta) or SALIDA_SIN_ACTIVIDAD.fullmatch(abierta):
                return self._iniciar_busqueda_abierta(s, DUDA_SOBRE_ACTIVIDAD.sub("", texto).strip(), filtros)
            categoria = CATEGORIA_ACTIVIDAD.fullmatch(normalizar_respuesta(consulta))
            if categoria:
                return self._elegir_categoria(s, texto, categoria.lastgroup, filtros)
            if (s.peticion and literal and s.estado != Estado.INICIO and not espera_categoria
                    and (not interpretar_propuesta or CONDICION_PREFERENCIA.match(texto))):
                entendida = self._entender_preferencia(s, texto, literal, filtros)
                if entendida is not None:
                    return entendida
        if s.estado == Estado.ESPERA_PREFERENCIA and s.candidata_aclaracion is not None:
            candidata = s.candidata_aclaracion
            if (literal in AFIRMATIVAS | NEGATIVAS and revision_vista is not None
                    and revision_vista != s.revision_dialogo):
                return self._preguntar_candidata(s, candidata)
            # La aclaración es válida solo en el siguiente turno y solo
            # identifica una ficha. No concede permiso para acceder al portal.
            s.candidata_aclaracion = None
            if literal in AFIRMATIVAS:
                try:
                    vigente = self.recomendador.vigente(candidata, dict(s.filtros))
                except Exception:
                    vigente = False
                if vigente:
                    return self._ofrecer_propuesta(s, candidata, identificada=True)
                return self._responder(s, "Esa inscripción ya no está disponible. ¿Quieres buscar otra?",
                                       "vigencia_no_confirmada")
            if literal in NEGATIVAS:
                return self._responder(s, "Vale, no era esa. ¿Recuerdas el nombre o algún otro detalle?",
                                       "candidata_descartada")
        if s.estado == Estado.ESPERA_PREFERENCIA and literal in NEGATIVAS:
            return self._cancelar(s, nueva_busqueda=True)
        # Una negativa inequívoca nunca se convierte en una aceptación aunque
        # BETO cometa un error. No otorga permisos ni inicia una inscripción.
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            # Un sí inequívoco responde a la propuesta activa: no depende de la
            # confianza de BETO y no concede permiso para abrir ni enviar nada.
            if literal in AFIRMATIVAS:
                return self._aceptar(s)
            if es_cortesia(literal) or (s.peticion and literal == normalizar_respuesta(s.peticion)):
                return self._aclarar(s, "respuesta_ambigua")
        envio = self._respuesta_envio(s, literal, revision_vista)
        if envio is not None:
            return envio
        municipal = s.estado == Estado.PORTAL_LOCALIZADO and s.listado_municipal
        if (revision_vista is not None and revision_vista != s.revision_dialogo
                and municipal and s.confirmacion_aviso and literal in CONFIRMACIONES_AVISO):
            # El aviso pudo llegar mientras el usuario hablaba. Un sí grabado
            # antes de verlo no se convierte en permiso para ese aviso.
            return self._preguntar_aviso(s)
        if s.confirmacion_aviso:
            s.confirmacion_aviso = False
            if municipal and self._aviso_vigente(s) and literal in CONFIRMACIONES_AVISO:
                aviso_id, texto_aviso, boton, _ = s.aviso_municipal
                s.aviso_municipal = None
                if s.portal_servidor is not None:
                    return self._tras_portal(s, s.portal_servidor.cerrar_aviso(texto_aviso, boton))
                return self._responder(s, "Voy a continuar para intentar leer el formulario. "
                                       "No se enviará la solicitud.", "aviso_autorizado",
                                       "aceptar_aviso_municipal", aviso_id)
        referencia_actual = s.propuesta is not None and bool(REFERENCIA_ACTUAL.search(literal))
        peticion_formulario = re.sub(r"^(?:si|vale|claro|de acuerdo) ", "", literal)
        referencia_formulario = (REFERENCIA_FORMULARIO.fullmatch(peticion_formulario)
                                 or PETICION_FORMULARIO.fullmatch(peticion_formulario))
        esperaba_apertura = s.confirmacion_apertura
        if esperaba_apertura:
            # La confirmación solo vale en el turno inmediatamente posterior a la pregunta.
            s.confirmacion_apertura = False
            # «Sí, quiero ir», «Vale, quiero sacar la entrada»: un sí compuesto por regla fija, sin modelo y
            # sin negaciones (es_afirmacion); «Sí, creo» no lo es y se vuelve a preguntar.
            permiso = (literal in CONFIRMACIONES_APERTURA or es_afirmacion(literal)
                       or AFIRMACION_AYUDA.fullmatch(literal) or referencia_formulario)
            if municipal and not s.apertura_municipal and permiso:
                return self._confirmar_apertura(s, revision_vista)
            if municipal and rechaza_el_paso(literal):
                return self._responder(s, "De acuerdo. No he abierto el formulario.", "apertura_rechazada")
            if (municipal and self.interprete is not None and literal and not es_cortesia(literal)
                    and not (s.apertura_municipal or s.bloqueo_municipal or s.fallo_apertura)):
                detalle = self._detalle_propuesta(s, literal)
                if detalle is not None:
                    return detalle
                r = self._con_interprete(s, texto, s.pregunta, filtros, revision_vista=revision_vista,
                                         apertura_pendiente=True)
                if r is not None:
                    return r
        if not literal:
            return self._responder(s, "No he oído bien lo que has dicho. ¿Puedes repetirlo?", "texto_vacio")
        if s.campos_formulario and (PREGUNTA_CAMPOS.fullmatch(literal) or referencia_formulario):
            return self._consultar_campos(s)
        if municipal and referencia_formulario:
            return self._solicitar_apertura(s)
        menciona_documento = re.search(r"\b(formulario|ficha|impreso|solicitud|hoja|documento)\b", literal)
        if esperaba_apertura and not referencia_actual and not menciona_documento:
            # La pregunta de permiso ya caducó. Otra petición válida se lee como
            # tal, no como una respuesta al permiso que acabamos de retirar.
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if s.estado in ESTADOS_DATOS:
            return self._procesar_datos(s, texto, literal, revision_vista, escrito=escrito)
        if s.propuesta and s.estado in (Estado.ESPERA_ACEPTACION, Estado.PORTAL_LOCALIZADO):
            detalle = self._detalle_propuesta(s, literal)
            if detalle is not None:
                return detalle
            if interpretar_propuesta:
                continuacion = self._con_interprete(s, texto, s.pregunta, filtros, revision_vista=revision_vista)
                if continuacion is not None:
                    return continuacion
                if s.peticion and not espera_categoria and not CONDICION_PREFERENCIA.match(texto):
                    preferencia = self._entender_preferencia(s, texto, literal, filtros)
                    if preferencia is not None:
                        return preferencia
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
            if rechaza_el_paso(literal):
                s.apertura_municipal = None
                s.bloqueo_municipal = None
                s.aviso_municipal = None
                s.confirmacion_aviso = False
                return self._responder(s, "De acuerdo. No he aceptado nada. He cerrado este intento.",
                                       "apertura_rechazada")
            if literal in AFIRMATIVAS:
                return self._explicar_bloqueo(s)
        # Un cambio explícito tras una introducción no hereda la actividad.
        # Tras un aviso, una autorización o durante el dictado mandan sus controles.
        if (s.estado in {Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION,
                         Estado.ACTIVIDAD_ACEPTADA, Estado.PORTAL_LOCALIZADO} | ESTADOS_BORRADOR_FINALIZADO
                and not (s.bloqueo_municipal or s.apertura_municipal or esperaba_apertura)):
            nueva_clausula = clausula_nueva(texto)
            if nueva_clausula:
                cambio = self._intencion_busqueda_neutra(nueva_clausula, normalizar_respuesta(nueva_clausula))
                if cambio is not None:
                    return self._iniciar_peticion(s, nueva_clausula, cambio, filtros)
        if municipal and (literal in NEGATIVAS or empieza_por_no(literal)):
            return self._responder(s, "De acuerdo. No iniciaré otra apertura.", "apertura_rechazada")
        oferta_datos = self._puede_recoger_datos(s)
        if oferta_datos:
            if (literal in OFERTA_NO or rechaza_el_paso(literal)
                    or (s.oferta_datos_pendiente and RECHAZO_USO_DATOS.search(literal))):
                return self._responder(s, "De acuerdo, no te pediré ningún dato. Puedes revisar el formulario.",
                                       "datos_rechazados")
            if s.oferta_datos_pendiente and literal in AUTORIZO:
                if revision_vista is not None and revision_vista != s.revision_dialogo:
                    return self._siguiente_paso_portal(s)
                return self._empezar_dictado(s)
            if PETICION_AYUDA_DATOS.fullmatch(literal):
                return self._pedir_autorizacion(s)
            if s.oferta_datos_pendiente and AFIRMACION_AYUDA.fullmatch(literal):
                if revision_vista is not None and revision_vista != s.revision_dialogo:
                    return self._siguiente_paso_portal(s)
                return self._pedir_autorizacion(s)
        if s.estado == Estado.PORTAL_LOCALIZADO and (
            literal in AFIRMATIVAS or es_cortesia(literal) or
            (s.peticion and literal == normalizar_respuesta(s.peticion))
        ):
            # Un sí sin pregunta de permiso no abre ni cancela nada.
            return self._siguiente_paso_portal(s)
        try:
            clasificar_contextual = getattr(self.clasificador, "clasificar_contextual", None)
            if clasificar_contextual:
                busqueda_abierta = s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA)
                contexto = (CONTEXTO_BUSQUEDA if busqueda_abierta else
                            CONTEXTO_BLOQUEO if s.bloqueo_municipal else s.contexto_modelo or s.pregunta)
                pred = clasificar_contextual(consulta or texto, contexto, municipal=municipal,
                                              revisar_ambiguedad=busqueda_abierta)
                # Si el reconocimiento omitió la puntuación final, probamos una
                # segunda lectura solo para pedir permiso, nunca para concederlo.
                limpio = texto.rstrip()
                if (municipal and not s.bloqueo_municipal and not s.apertura_municipal
                        and len(literal.split()) >= 2
                        and not empieza_por_no(literal) and limpio[-1].isalnum()
                        and (pred.intencion == "intencion_desconocida" or
                             (pred.confianza < self.confianza_minima and
                              pred.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA,
                                                     CONSULTAR_CAMPOS, "cancelar_proceso", ABRIR_FORMULARIO)))):
                    for forma in variantes_transcripcion(texto):
                        relectura = clasificar_contextual(forma, contexto, municipal=True,
                                                         revisar_ambiguedad=False)
                        if relectura.intencion == ABRIR_FORMULARIO:
                            pred = relectura
                            break
                        if relectura.intencion in {ACCION_NO_DISPONIBLE, CONSULTAR_CAMPOS, "cancelar_proceso"}:
                            break
                if (municipal and not s.bloqueo_municipal and not s.apertura_municipal
                        and not rechaza_el_paso(literal)
                        and pred.intencion not in {ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, ABRIR_FORMULARIO,
                                                   CONSULTAR_CAMPOS, "cancelar_proceso"}):
                    reformulada = reformular_vista_documento(texto)
                    if reformulada:
                        vista = clasificar_contextual(reformulada, contexto, municipal=True,
                                                     revisar_ambiguedad=False)
                        if vista.intencion != ABRIR_FORMULARIO:
                            for forma in variantes_transcripcion(reformulada):
                                vista = clasificar_contextual(forma, contexto, municipal=True,
                                                             revisar_ambiguedad=False)
                                if vista.intencion in {ABRIR_FORMULARIO, ACCION_NO_DISPONIBLE,
                                                      CONSULTAR_CAMPOS, "cancelar_proceso"}:
                                    break
                        if vista.intencion == ABRIR_FORMULARIO:
                            pred = vista
                # Una petición nueva fiable gana siempre. Cuando falta, prueba si una
                # búsqueda existente puede refinarse con un dato estructurado validado.
                if (s.estado == Estado.ESPERA_PREFERENCIA and s.peticion and not espera_categoria
                        and self.extractor is not None
                        and pred.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, ABRIR_FORMULARIO,
                                                   CONSULTAR_CAMPOS, "cancelar_proceso")
                        and not (pred.intencion == "solicitar_actividad" and
                                 self.confianza_minima <= pred.confianza <= 1)):
                    preferencia = clasificar_contextual(texto, CONTEXTO_PREFERENCIA)
                    if (preferencia.intencion == "proporcionar_preferencia" and
                            CONFIANZA_PREFERENCIA_ESTRUCTURADA <= preferencia.confianza <= 1):
                        extraidos, motivo, _ = self._extraer_filtros(s, texto, preferencia, filtros)
                        if extraidos and motivo is None:
                            return self._aplicar_preferencia(s, extraidos)
            else:
                contexto = CONTEXTO_BLOQUEO if s.bloqueo_municipal else s.contexto_modelo or s.pregunta
                apertura = getattr(self.clasificador, "clasificar_apertura", None) if municipal else None
                pred = apertura(texto, contexto) if apertura else None
                if pred is None:
                    pred = self.clasificador.clasificar(consulta or texto, contexto)
        except Exception:
            return self._responder(s, "Ahora mismo no he podido interpretar la petición. ¿Lo intentamos otra vez?", "error_clasificador")
        if (self.interpretar_detalle is not None and s.estado == Estado.ESPERA_ACEPTACION
                and s.propuesta is not None and not s.propuesta.tramite
                and pred.intencion not in (ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS, "cancelar_proceso")):
            try:
                tema = self.interpretar_detalle(texto)
            except Exception:
                logger.exception("Error al interpretar la consulta sobre la actividad (sesión %s)", s.id)
            else:
                # Una duda sobre qué actividad se quería buscar no equivale a pedir que la repitamos.
                repeticion_clara = tema != "repetir" or re.search(r"[?¿]", texto) or INDICIO_REPETICION.search(literal)
                if tema is not None and repeticion_clara:
                    detalle = self._responder_detalle(s, tema)
                    if detalle is not None:
                        return detalle
        if (s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA, Estado.ESPERA_ACEPTACION)
                and s.candidata_aclaracion is None
                and not (pred.intencion == "solicitar_actividad" and pred.confianza >= self.confianza_minima)
                and pred.intencion not in ("cancelar_proceso", CONSULTAR_CAMPOS, ABRIR_FORMULARIO)):
            nombra = getattr(self.recomendador, "nombra_actividad", None)
            if nombra and nombra(texto):
                # La frase es el nombre de una actividad del catálogo: es una petición.
                return self._iniciar_peticion(s, texto, Prediccion("solicitar_actividad", self.confianza_minima), filtros)
        if espera_categoria and pred.intencion not in (
            ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS, "cancelar_proceso"
        ):
            entendida = self._elegir_categoria(s, texto, None, filtros)
            if entendida is None:
                entendida = self._entender_preferencia(s, texto, literal, filtros)
            if entendida is not None:
                return entendida
            if pred.intencion in ("intencion_desconocida", PETICION_AMBIGUA) or pred.confianza < self.confianza_minima:
                return self._preguntar_tipo_actividad(s)
        if s.estado == Estado.INICIO and pred.intencion == "intencion_desconocida" and clasificar_contextual:
            # La transcripción de una petición inicial puede empezar en minúscula.
            # Solo recuperamos búsquedas fiables: nunca confirmaciones ni acciones.
            limpio = texto.lstrip()
            if limpio and limpio[0].islower() and len(literal.split()) >= 3:
                con_mayuscula = limpio[0].upper() + limpio[1:]
                nueva = self._intencion_busqueda_neutra(con_mayuscula, literal)
                if nueva is not None:
                    return self._iniciar_peticion(s, texto, nueva, filtros)
        # El contexto de una tarea en curso no puede bloquear indefinidamente
        # las peticiones nuevas. La segunda lectura no autoriza ni abre nada;
        # conserva las negativas, las consultas y las restricciones del primer pase.
        fase_ocupada = s.estado in {Estado.ESPERA_ACEPTACION, Estado.ACTIVIDAD_ACEPTADA,
                                    Estado.PORTAL_LOCALIZADO} | ESTADOS_BORRADOR_FINALIZADO
        hay_peticion = (pred.intencion == "solicitar_actividad" and
                        CONFIANZA_PETICION_NUEVA <= pred.confianza <= 1)
        # Una cláusula nueva y autónoma tras una transición discursiva no
        # arrastra la petición previa, y requiere confirmación semántica.
        if (fase_ocupada or s.estado == Estado.ESPERA_PREFERENCIA) and not referencia_actual and not hay_peticion and pred.intencion not in (
            ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS
        ):
            clause = clausula_nueva(texto)
            if clause:
                # Mantener tildes y nombres originales; la parte anterior no es material de búsqueda.
                otra = self._intencion_busqueda_neutra(clause, normalizar_respuesta(clause))
                if otra is not None:
                    return self._iniciar_peticion(s, clause, otra, filtros)
        if s.campos_formulario and not hay_peticion and pred.intencion not in (
                ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS, "cancelar_proceso"):
            pregunta = pregunta_de_transcripcion(texto)
            leer = getattr(self.clasificador, "clasificar_lectura", None)
            if leer and pregunta is not None:
                try:
                    lectura = leer(pregunta)
                except Exception:
                    lectura = None
                if lectura is not None:
                    return self._consultar_campos(s)
        if fase_ocupada and not referencia_actual and not hay_peticion and pred.intencion not in (
            ACCION_NO_DISPONIBLE, ABRIR_FORMULARIO, CONSULTAR_CAMPOS, "cancelar_proceso"
        ) and not (s.estado == Estado.ESPERA_ACEPTACION and pred.intencion == "proporcionar_preferencia"
                   and self.confianza_minima <= pred.confianza <= 1):
            # Con la ficha verificada delante, una pregunta sobre ella («cuéntame qué pide la solicitud
            # antes de apuntarme») no es una búsqueda nueva: leída sin contexto lo parecería y se perdería la ficha.
            if s.campos_formulario and self._pregunta_por_formulario(texto):
                return self._consultar_campos(s)
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if (s.estado in (Estado.INICIO, Estado.ESPERA_PREFERENCIA) and pred.confianza < self.confianza_minima
                and pred.intencion not in (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, CONSULTAR_CAMPOS, "cancelar_proceso")
                and len(literal.split()) >= 3 and texto.rstrip()[-1].isalnum()):
            nueva = self._intencion_busqueda_neutra(texto, literal)
            if nueva is not None:
                return self._iniciar_peticion(s, texto, nueva, filtros)
        if s.campos_formulario and pred.intencion in (ACCION_NO_DISPONIBLE, "intencion_desconocida", "solicitar_actividad"):
            leer = getattr(self.clasificador, "clasificar_lectura", None)
            try:
                lectura = leer(texto) if leer else None
                if leer and lectura is None and pred.intencion != ACCION_NO_DISPONIBLE and (
                        pred.intencion == "intencion_desconocida" or pred.confianza < self.confianza_minima):
                    for forma in variantes_transcripcion(texto):
                        lectura = leer(forma)
                        if lectura is not None:
                            break
            except Exception:
                lectura = None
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
        if s.preferencia_pendiente and pred.intencion not in (ACCION_NO_DISPONIBLE, "cancelar_proceso") and (
                pred.intencion != "solicitar_actividad" or not umbral <= pred.confianza <= 1):
            return self._preguntar_preferencia(s)
        if not math.isfinite(pred.confianza) or not umbral <= pred.confianza <= 1:
            if s.estado == Estado.PORTAL_LOCALIZADO and (s.fallo_apertura or s.bloqueo_municipal or s.apertura_municipal):
                return self._siguiente_paso_portal(s)
            if fase_ocupada:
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
                return self._responder(s, "No hay ninguna hoja de inscripción pendiente de abrir.", "sin_apertura_pendiente")
            if not (s.bloqueo_municipal or s.apertura_municipal) and rechaza_el_paso(literal):
                return self._responder(s, "De acuerdo. No he abierto el formulario.", "apertura_rechazada")
            return self._solicitar_apertura(s)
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
            if CORTE_DE_TAREA.search(literal):
                return self._cancelar(s)
            if s.estado == Estado.PORTAL_LOCALIZADO:
                return self._siguiente_paso_portal(s)
            return self._aclarar(s, "respuesta_ambigua")
        # Una petición nueva cierra el asunto anterior y empieza otra búsqueda (la rama de
        # solicitar_actividad reinicia propuesta y portal); sin esto la sesión quedaría atascada.
        # Se exige confianza alta: tras el portal, un "gracias" suelto sale como petición con ~0,7.
        nueva_peticion = (pred.intencion == "solicitar_actividad" and pred.confianza >= CONFIANZA_PETICION_NUEVA
                          and literal not in AFIRMATIVAS and literal not in NEGATIVAS)
        if s.estado in ESTADOS_BORRADOR_FINALIZADO and not nueva_peticion:
            return self._aclarar(s, s.estado.value)
        if s.estado == Estado.PORTAL_LOCALIZADO and not nueva_peticion:
            if s.campos_formulario or s.fallo_apertura or s.bloqueo_municipal or s.apertura_municipal:
                return self._siguiente_paso_portal(s)
            return self._aclarar(s, "respuesta_ambigua")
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
            extraidos, motivo, _ = self._extraer_filtros(s, texto, pred, filtros)
            if motivo:
                return self._pedir_aclaracion_filtros(s, False, motivo)
            return self._aplicar_preferencia(s, extraidos) if extraidos else self._aclarar(s, "respuesta_ambigua")
        if s.estado == Estado.ESPERA_ACEPTACION and s.propuesta:
            if pred.intencion == "rechazar_actividad" and literal not in AFIRMATIVAS:
                return self._rechazar(s, literal)
            if pred.intencion == "aceptar_actividad":
                # BETO puede confundir una preferencia breve de fecha u hora con un sí.
                # Solo se recupera si el extractor devuelve filtros claros y ningún dato personal.
                if s.peticion and self.extractor is not None and not empieza_por_no(literal):
                    datos_preferencia = Prediccion("proporcionar_preferencia", pred.confianza)
                    extraidos, motivo, _ = self._extraer_filtros(s, texto, datos_preferencia, None)
                    if extraidos and motivo is None:
                        return self._aplicar_preferencia(s, extraidos)
        # Incluye intenciones de datos, confirmaciones, permisos y desconocida.
        return self._aclarar(s, "intencion_no_permitida_en_estado")
