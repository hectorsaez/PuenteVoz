"""Referencia determinista de extracción contextual para PuenteVoz."""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
import math


INTENCIONES_ACTIVIDAD = {"solicitar_actividad", "proporcionar_preferencia"}
INTENCIONES_DATOS = {"proporcionar_dato", "corregir_dato"}
DATOS_ADMITIDOS = {
    "nombre", "apellidos", "nombre_completo", "dni", "documento", "fecha_nacimiento", "edad",
    "telefono", "email", "direccion", "codigo_postal", "localidad", "provincia",
    "numero_plazas", "preferencia_contacto",
}
MESES = {m: i for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1
)}
NUMEROS = dict(zip("cero uno dos tres cuatro cinco seis siete ocho nueve".split(), "0123456789"))
LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"
IDIOMAS = ("ingles", "italiano", "frances", "aleman", "valenciano", "catalan",
           "castellano", "espanol", "portugues", "chino", "japones", "ruso")
CENTROS_MAYORES = re.compile(r"\b(?:cmapm|centros?(?: municipales?)? (?:de|para) (?:personas )?mayores)\b")
INCIERTO = re.compile(r"\b(?:no se|no recuerdo|no estoy seguro|no estoy segura|"
                      r"creo que|quizas|tal vez|no me acuerdo|puede que)\b")
EXPRESION_EXCLUIDA = re.compile(r"\b(?:contrasena|iban|pin bancario|tarjeta bancaria|"
                                r"clave bancaria|diagnostico|medicacion)\b")


def normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                   if not unicodedata.combining(c))


def clave(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", normalizar(texto)).split())


@dataclass(frozen=True)
class Resultado:
    estado: str
    filtros: dict[str, Any] = field(default_factory=dict)
    datos: dict[str, Any] = field(default_factory=dict)
    motivos: tuple[str, ...] = ()
    requiere_confirmacion: bool = False

    def como_dict(self) -> dict[str, Any]:
        r = asdict(self)
        r["motivos"] = list(self.motivos)
        return r


def aclaracion(motivo: str) -> Resultado:
    # No entregar valores parciales ambiguos como filtros ni datos utilizables.
    return Resultado("aclaracion", motivos=(motivo,))


def _fecha_literal(texto: str) -> date | None:
    n = normalizar(texto).strip()
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", n)
    corto = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", n)
    largo = re.fullmatch(r"(\d{1,2}) de ([a-z]+) de (\d{4})", n)
    try:
        if iso:
            return date(*map(int, iso.groups()))
        if corto:
            d, m, y = map(int, corto.groups())
            return date(y, m, d)
        if largo and largo[2] in MESES:
            return date(int(largo[3]), MESES[largo[2]], int(largo[1]))
    except ValueError:
        return None
    return None


def _quitar_prefijo(texto: str) -> str:
    return re.sub(
        r"^(?:no\s*[,.:]\s*)?(?:(?:mis?\s+(?:nombre completo|nombre|apellidos|documento|numero de (?:telefono|documento)|dni|nie|"
        r"fecha de nacimiento|telefono|movil|correo electronico|correo|email|direccion|"
        r"codigo postal|c\s*\.?\s*p\.?|localidad|provincia|edad)|el correcto|la correcta|el nuevo|la nueva)"
        r"\s+(?:es|son)\s+|me llamo\s+|naci el\s+|vivo en\s+|tengo\s+|"
        r"es\s+|son\s+)",
        "", texto, count=1, flags=re.IGNORECASE,
    )


def _digitos(texto: str) -> str | None:
    partes = re.split(r"[\s.,-]+", normalizar(texto).strip())
    if not partes or any(not p for p in partes):
        return None
    salida = []
    for p in partes:
        if p in NUMEROS:
            salida.append(NUMEROS[p])
        elif p.isascii() and p.isdigit():
            salida.append(p)
        else:
            return None
    return "".join(salida)


# Letras dictadas por su nombre («zeta», «erre»…), tal como las escribe Whisper.
NOMBRES_LETRA = {
    "a": "a", "be": "b", "ce": "c", "de": "d", "e": "e", "efe": "f", "ge": "g", "hache": "h", "i": "i",
    "jota": "j", "ka": "k", "ele": "l", "eme": "m", "ene": "n", "o": "o", "pe": "p", "cu": "q", "erre": "r",
    "ese": "s", "te": "t", "u": "u", "uve": "v", "ve": "v", "equis": "x", "ye": "y", "zeta": "z", "zeda": "z",
}
RELLENO_DOCUMENTO = {"letra", "con", "y", "numero"}


def _letra_dni(numero: str) -> str:
    return LETRAS_DNI[int(numero) % 23]


def _documento(texto: str, *, exigir_letra: bool = False) -> str | None:
    """DNI/NIE dictado: acepta cifras con espacios, comas o puntos, cifras y letra dichas con palabras
    («uno dos… zeta»), y un documento sin letra (se calcula; el usuario lo confirma al oírlo).
    Una letra presente que no cuadra con las cifras se rechaza: es la comprobación contra errores de oído."""
    fichas = []
    palabras = re.findall(r"[a-z0-9]+", normalizar(texto))
    i = 0
    while i < len(palabras):
        p = palabras[i]
        if p in RELLENO_DOCUMENTO:
            i += 1
        elif p in NUMEROS:
            fichas.append(NUMEROS[p])
            i += 1
        elif p == "doble" and palabras[i + 1:i + 2] in (["ve"], ["uve"]):
            fichas.append("w")
            i += 2
        elif p == "i" and palabras[i + 1:i + 2] == ["griega"]:
            fichas.append("y")
            i += 2
        elif p in NOMBRES_LETRA:
            fichas.append(NOMBRES_LETRA[p])
            i += 1
        elif re.fullmatch(r"[0-9]+[a-z]?|[xyz][0-9]+[a-z]?|[a-z]", p):
            fichas.append(p)
            i += 1
        else:
            return None
    valor = "".join(fichas).upper()
    m = re.fullmatch(r"([0-9]{8}|[XYZ][0-9]{7})([A-Z]?)", valor)
    if not m:
        return None
    numero, letra = m.groups()
    if exigir_letra and not letra:
        return None
    cifras = str("XYZ".index(numero[0])) + numero[1:] if numero[0] in "XYZ" else numero
    esperada = _letra_dni(cifras)
    return numero + esperada if letra in ("", esperada) else None


DOMINIOS_DICTADOS = (  # cómo suele escribir Whisper estos nombres al oírlos
    (r"\b(?:g\s?mail|gemail|g\s?meil|gimeil|gmeil|yimeil|jimeil|gmal)\b", "gmail"),
    (r"\b(?:jot\s?meil|hot\s?mail|jotmail|hotmeil)\b", "hotmail"),
    (r"\b(?:aut\s?luk|out\s?look|outluk)\b", "outlook"),
    (r"\b(?:yahoo|yajú|yaju)\b", "yahoo"),
    (r"\b(?:i\s?cloud|aicloud)\b", "icloud"),
)


def _email(texto: str) -> str | None:
    """Correo dictado: «hector arroba gmail punto com», letras sueltas, cifras con palabras y errores
    habituales de Whisper («g mail», «a roba»). Las palabras de símbolo solo se convierten si aparece «arroba»."""
    if "@" in texto:  # ya viene escrito: se respeta tal cual (mayúsculas incluidas), sin espacios
        valor = re.sub(r"\s+", "", texto.strip(" .,;"))
    else:
        valor = normalizar(texto).strip(" .,;")
        valor, n = re.subn(r"\ba\s?r+o[bv]a\b", "@", valor)
        if n != 1:
            return None
        valor = re.sub(r"\bguion bajo\b|\bbarra baja\b", "_", valor)
        valor = re.sub(r"\bguion\b|\bmenos\b", "-", valor)
        valor = re.sub(r"\bpunto\b", ".", valor)
        for patron, dominio in DOMINIOS_DICTADOS:
            valor = re.sub(patron, dominio, valor)
        valor = re.sub(r"\b(" + "|".join(NUMEROS) + r")\b", lambda m: NUMEROS[m[1]], valor)
        valor = re.sub(r"\s+", "", valor)  # las letras dictadas llegan separadas: h e c t o r
    if valor.lower().endswith("@gmail"):
        valor += ".com"  # gmail solo existe como .com
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]*@[A-Za-z0-9][A-Za-z0-9.\-]*\.[A-Za-z]{2,}", valor):
        return None
    if ".." in valor or valor.split("@")[0].endswith("."):
        return None
    return valor


class Extractor:
    def __init__(self, centros: dict[int, str] | None = None):
        if centros is None:
            ruta = Path(__file__).resolve().parents[3] / "datasets" / "actividades" / "cmapm_centros.csv"
            with ruta.open(encoding="utf-8", newline="") as f:
                centros = {int(r["centro_id"]): r["nombre"] for r in csv.DictReader(f)}
        self.centros = centros
        self.alias_centros = sorted(((clave(nombre), id_) for id_, nombre in centros.items()),
                                   key=lambda p: -len(p[0]))

    def extraer(self, texto: str, intencion: str, *,
                campo_esperado: str | None = None, contexto: str = "",
                confianza: float | None = None, fecha_referencia: date | None = None) -> Resultado:
        """BETO aporta intención; el servidor aporta campo esperado y contexto.

        No clasifica intenciones ni concede permisos. El contexto se conserva
        como parte del contrato; no se usa para inferir un campo personal.
        """
        if intencion not in INTENCIONES_ACTIVIDAD | INTENCIONES_DATOS:
            return Resultado("no_aplica", motivos=("intencion_sin_extraccion",))
        if confianza is not None and (not math.isfinite(confianza) or not .8 <= confianza <= 1):
            return aclaracion("intencion_poco_confiable")
        n = clave(texto)
        if not n:
            return aclaracion("texto_vacio")
        if INCIERTO.search(n):
            return aclaracion("respuesta_incierta")
        if EXPRESION_EXCLUIDA.search(n):
            return Resultado("bloqueado", motivos=("dato_excluido",))
        if intencion in INTENCIONES_DATOS:
            if campo_esperado is None:
                return aclaracion("falta_campo_esperado")
            if campo_esperado not in DATOS_ADMITIDOS:
                return Resultado("bloqueado", motivos=("campo_no_admitido",))
            return self._dato(texto, campo_esperado, fecha_referencia)
        if campo_esperado in DATOS_ADMITIDOS:
            return aclaracion("intencion_incoherente_con_campo")
        return self._actividad(texto, campo_esperado, fecha_referencia)

    def _dato(self, texto: str, campo: str, referencia: date | None) -> Resultado:
        original = texto.strip(" \t\r\n.,!?¡¿")
        # Aplicar prefijos usando una copia sin acentos de igual contenido
        # lógico, preservando la grafía original del valor.
        patron = normalizar(original)
        limpio_norm = _quitar_prefijo(patron)
        if limpio_norm != patron:
            salto = len(patron) - len(limpio_norm)
            original = original[salto:]
        rubro = clave(original)
        # «o», «no»… delatan una respuesta ambigua en texto libre; en un documento o un correo
        # deletreado son letras sueltas («m o n i c a»), así que ahí no se aplica.
        deletreable = campo in {"dni", "documento", "email"}
        if (not rubro or (not deletreable and re.search(r"\b(?:no|o|antes|anterior|otro|otra|"
                                                         r"prefiero no|no quiero)\b", rubro))
                or rubro in {"si", "vale", "de acuerdo", "gracias", "correcto"}):
            return aclaracion("valor_ambiguo")
        valor: Any = None
        if campo in {"nombre", "apellidos", "nombre_completo", "localidad", "provincia"}:
            palabras = original.split()
            minimo = 2 if campo == "nombre_completo" else 1
            maximo = {"nombre": 3, "apellidos": 5, "nombre_completo": 6}.get(campo, 5)
            if (minimo <= len(palabras) <= maximo
                    and not re.search(r"\b(?:quiero|necesito|gusta|gustaria|puedo|puedes|"
                                      r"tengo|hacer|dime|gracias|si|vale|cancelar)\b", rubro)
                    and all(re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", p, re.UNICODE)
                            for p in palabras)):
                valor = " ".join(palabras).strip()
        elif campo in {"dni", "documento"}:
            valor = _documento(original, exigir_letra=campo == "documento")
        elif campo == "telefono":
            sin_prefijo = re.sub(r"^\+34\s*|^0034\s*", "", original)
            numero = _digitos(sin_prefijo)
            if numero and re.fullmatch(r"[6789]\d{8}", numero):
                valor = numero
        elif campo == "email":
            valor = _email(original)
        elif campo == "codigo_postal":
            numero = _digitos(original)
            if numero and len(numero) == 5 and 1 <= int(numero[:2]) <= 52:
                valor = numero
        elif campo in {"edad", "numero_plazas"}:
            v = re.fullmatch(r"(\d{1,3})(?:\s*anos|\s*plazas|\s*personas)?", normalizar(original))
            if v:
                n = int(v[1])
                if 0 < n <= (120 if campo == "edad" else 50):
                    valor = n
        elif campo == "fecha_nacimiento":
            fecha = _fecha_literal(original)
            if fecha and referencia and referencia.year - 120 <= fecha.year <= referencia.year and fecha <= referencia:
                valor = fecha.isoformat()
        elif campo == "direccion":
            if re.fullmatch(r"(?:calle|avenida|plaza|paseo|camino|c/|av\.)\s+.{2,100}\d[\w\s,ºª/.-]*",
                            normalizar(original)):
                valor = original
        elif campo == "preferencia_contacto":
            canales = {"telefono": "telefono", "movil": "telefono",
                       "correo electronico": "email", "email": "email", "sms": "sms"}
            valor = canales.get(rubro)
        if valor is None:
            return aclaracion("valor_no_validado")
        return Resultado("extraido", datos={campo: valor}, requiere_confirmacion=True)

    def _actividad(self, texto: str, campo: str | None, referencia: date | None) -> Resultado:
        n = clave(texto)
        crudo = normalizar(texto)
        filtros: dict[str, Any] = {}
        resto = re.sub(r"\bno mas de\b", "hasta", n)
        if re.search(r"\b(?:no|excepto|menos de|o)\b", resto):
            return aclaracion("negacion_o_alternativas")
        if CENTROS_MAYORES.search(n):
            filtros["solo_cmapm"] = True

        codigo_postal = re.search(r"\b(?:codigo postal|c\s*p) (?:de |es )?(\d{5})\b", n)
        if codigo_postal:
            filtros["codigo_postal"] = codigo_postal[1]
        elif campo == "ubicacion" and (cifras := _digitos(texto.strip(" .!?¿¡"))) and len(cifras) == 5:
            filtros["codigo_postal"] = cifras

        # Preferir la coincidencia más larga (Nou Benicalap frente a Benicalap).
        encontrados = []
        usado: list[tuple[int, int]] = []
        for alias, id_ in self.alias_centros:
            for m in re.finditer(r"\b" + re.escape(alias) + r"\b", n):
                if any(m.start() >= a and m.end() <= b for a, b in usado):
                    continue
                prefijo = n[:m.start()]
                if (campo == "centro" or n == alias or (campo == "ubicacion" and not prefijo) or re.search(
                    r"(?:\bcentro(?: municipal)?(?: de)?|\ben(?: el)?|\bcerca de)\s*$", prefijo
                )):
                    encontrados.append(id_)
                    usado.append((m.start(), m.end()))
        if len(set(encontrados)) > 1:
            return aclaracion("varios_centros")
        if encontrados:
            filtros["centro_id"] = encontrados[0]
        elif re.search(r"\b(?:centro(?: municipal)? de|en el centro)\b", n) or campo == "centro":
            return aclaracion("centro_no_identificado")

        ciudad = re.search(r"\b(?:en|municipio de)\s+(valencia|madrid|alicante|castellon|"
                           r"barcelona|torrent|gandia)\b", n)
        if ciudad is None and campo in {"municipio", "ubicacion"}:
            ciudad = re.fullmatch(r"(valencia|madrid|alicante|castellon|barcelona|torrent|gandia)", n)
        if ciudad:
            filtros["municipio"] = "València" if ciudad[1] == "valencia" else ciudad[1].title()
        elif re.search(r"\bmunicipio de\b", n):
            return aclaracion("municipio_no_identificado")

        turnos = []
        for turno, patron in (("mañana", r"\b(?:por las? mananas?|de mananas?|matutino)\b"),
                              ("tarde", r"\b(?:por las? tardes?|de tardes?|vespertino)\b"),
                              ("noche", r"\b(?:por las? noches?|de noches?)\b")):
            if re.search(patron, n) or (campo in {"horario", "ubicacion"} and n == clave(turno)):
                turnos.append(turno)
        if len(turnos) > 1:
            return aclaracion("varios_horarios")
        if turnos:
            filtros["horario"] = turnos[0]
        modalidades = [modo for modo, patron in (
            ("online", r"\b(?:online|a distancia|por internet|(?:modalidad|curso|clases?|taller) en linea)\b"),
            ("presencial", r"\b(?:presencial|en persona)\b"),
            ("mixta", r"\b(?:mixta|hibrida)\b"),
        ) if re.search(patron, n)]
        if campo == "modalidad" and n == "en linea":
            modalidades.append("online")
        if len(modalidades) > 1:
            return aclaracion("varias_modalidades")
        if modalidades:
            filtros["modalidad"] = modalidades[0]

        importes = re.findall(r"\b(?:hasta|como maximo|maximo|no mas de|presupuesto de)\s+(\d+(?:[.,]\d{1,2})?)\s*(?:euros|€)", crudo)
        if not importes and campo == "precio_maximo":
            m = re.fullmatch(r"(\d+(?:[.,]\d{1,2})?)\s*(?:euros|€)?", crudo.strip())
            if m:
                importes.append(m[1])
        if re.search(r"\b(?:gratis|gratuit[oa]s?|sin coste)\b", n):
            importes.append("0")
        if len(set(importes)) > 1:
            return aclaracion("varios_precios")
        if importes:
            filtros["precio_maximo"] = float(importes[0].replace(",", "."))
        elif re.search(r"\b\d+(?:[.,]\d+)?\s*(?:euros|€)", crudo):
            return aclaracion("precio_no_interpretado")
        edad = re.search(r"\btengo\s+(\d{1,3})\s+anos\b", n)
        if edad:
            if not 0 < int(edad[1]) <= 120:
                return aclaracion("edad_invalida")
            filtros["edad"] = int(edad[1])
        lenguas = [idioma for idioma in IDIOMAS if n == idioma or (
            re.search(r"\b" + idioma + r"\b", n) and (campo == "idioma" or re.search(
                r"\b(?:aprender|hablar|conversar|idioma|lengua|clases? de|curso de|taller de|practicar)\b", n
            ))
        )]
        if len(lenguas) > 1:
            return aclaracion("varios_idiomas")
        if lenguas:
            filtros["idioma"] = "castellano" if lenguas[0] == "espanol" else lenguas[0]
        if re.search(r"\bacceso (?:para|en) silla de ruedas\b", n):
            filtros["accesibilidad"] = "acceso en silla de ruedas"

        fechas = re.findall(
            r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|"
            r"\d{1,2} de (?:" + "|".join(MESES) + r") de \d{4})\b", crudo)
        sin_turno = re.sub(r"\b(?:por las? mananas?|de mananas?)\b", "", n)
        if turnos and n == "manana":
            sin_turno = ""
        relativa = re.search(r"\b(pasado manana|manana|hoy)\b", sin_turno)
        if len(fechas) > 1 or (fechas and relativa):
            return aclaracion("varias_fechas")
        if fechas:
            f = _fecha_literal(fechas[0])
            if f is None:
                return aclaracion("fecha_invalida")
            filtros["fecha_actividad"] = f.isoformat()
        elif relativa:
            if referencia is None:
                return aclaracion("falta_fecha_referencia")
            desplazamiento = {"hoy": 0, "manana": 1, "pasado manana": 2}
            f = referencia + timedelta(days=desplazamiento[relativa[1]])
            filtros["fecha_actividad"] = f.isoformat()
        elif re.search(r"\b(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b", n):
            return aclaracion("dia_semana_sin_fecha")
        elif re.search(r"\b\d{1,2}[/-]\d{1,2}\b|\b\d{1,2} de (?:" + "|".join(MESES) + r")\b", crudo):
            return aclaracion("fecha_incompleta")
        if campo in {"centro", "horario", "fecha_actividad", "modalidad", "municipio", "precio_maximo", "idioma"}:
            esperado = "centro_id" if campo == "centro" else campo
            if esperado not in filtros:
                return aclaracion("preferencia_no_identificada")
        return Resultado("extraido", filtros=filtros) if filtros else Resultado("sin_datos")
