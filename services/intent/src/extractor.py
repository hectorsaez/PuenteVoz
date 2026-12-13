"""Referencia determinista de extracción contextual para PuenteVoz."""

from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
import math

from geografia_valencia import (BARRIOS_POR_ALIAS, DISTRITOS_POR_ALIAS, DISTRITOS_POR_BARRIO,
                                DISTRITOS_POR_CODIGO, TOPONIMOS, clave, normalizar)


INTENCIONES_ACTIVIDAD = {"solicitar_actividad", "proporcionar_preferencia"}
INTENCIONES_DATOS = {"proporcionar_dato", "corregir_dato"}
DATOS_ADMITIDOS = {
    "nombre", "apellidos", "primer_apellido", "segundo_apellido", "nombre_completo", "dni", "documento", "fecha_nacimiento", "edad",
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
CENTROS_MAYORES = re.compile(r"\b(?:cmapm|centros?(?: municipal(?:es)?)? (?:de|para) (?:personas )?mayores)\b")
ALIAS_CENTROS = {
    "Benimaclet": ("Beni Maclet", "Benimaclé", "Beni Maclé"),
    "Benimàmet": ("Beni Mamet",),
    "El Cabanyal-El Canyamelar": ("El Cabanyal", "Cabanyal", "El Cabañal", "Cabañal", "El Canyamelar", "Canyamelar"),
    "El Carme": ("El Carmen",),
    "Els Orriols": ("Orriols", "Los Orriols"),
    "La Malva-Rosa": ("La Malvarrosa", "Malvarrosa", "Malva Rosa"),
    "Marxalenes": ("Marchalenes",),
    "Natzaret": ("Nazaret",),
    "Russafa": ("Ruzafa", "Rusafa"),
}
PREFIJO_CENTRO = re.compile(
    r"\bcentro(?: municipal)?(?: del?)?"
    r"(?: (?:la|el|los|las))?\s*$"
)
PREFIJO_ZONA = re.compile(
    r"\b(?:(?:(?:en|por) (?:el |la )?)?(?P<clase>barrio|distrito|zona)(?: del?)?"
    r"|en|por|cerca del?)(?: (?:la|el|los|las|les|els))?\s*$"
)
RESPUESTA_ZONA = re.compile(r"(?:(?:mejor|prefiero|a ser posible|a poder ser|si puede ser|si es posible|"
                           r"me (?:va|viene) mejor|"
                           r"me (?:pilla|queda) mas cerca) )?")
DISTRITOS_DICTADOS = {nombre: str(n) for n, nombre in enumerate(
    "uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
    "dieciseis diecisiete dieciocho diecinueve".split(), start=1,
)}
NUMERO_DISTRITO = re.compile(
    r"\b(?:(?:en|por) (?:el )?)?distrito (?:numero )?(\d{1,2}|" + "|".join(DISTRITOS_DICTADOS) + r")\b"
)
CIUDADES = {
    "valencia": "València", "madrid": "Madrid", "alicante": "Alicante", "castellon": "Castellón",
    "barcelona": "Barcelona", "torrent": "Torrent", "gandia": "Gandía",
    "alboraya": "Alboraia", "alboraia": "Alboraia",
    "xirivella": "Xirivella", "chirivella": "Xirivella",
    "quart de poblet": "Quart de Poblet", "cuart de poblet": "Quart de Poblet",
    "manises": "Manises", "burjassot": "Burjassot", "burjasot": "Burjassot",
}
PREFIJO_CP = r"(?:en (?:el )?)?(?:codigo postal|c\s*p) (?:de |es )?"
DIGITO_DICTADO = r"(?:" + "|".join(NUMEROS) + r")"
CODIGO_POSTAL = re.compile(
    rf"\b(?:{PREFIJO_CP}|en )(?P<cifras>\d{{5}})\b|\b{PREFIJO_CP}(?P<dictado>{DIGITO_DICTADO}(?: {DIGITO_DICTADO}){{4}})\b"
)
LUGAR_EXPLICITO = re.compile(
    r"\b(?:en|cerca de(?:l)?|(?:barrio|zona|distrito) de(?:l)?) (?P<lugar>.+?)"
    r"(?= (?:en|por la(?:s)?|por el|de (?:manana|tarde|noche)|hoy|manana|y en|gratis|"
    r"gratuit[oa]s?|presencial|online|por favor)\b|$)"
)
COMPLEMENTO_NO_GEOGRAFICO = re.compile(
    r"^(?:(?:el |la |los |las |un |una )?(?:centros?(?: municipal(?:es)?)? (?:de|para) (?:personas )?mayores|"
    r"cualquier (?:sede|zona|sitio|lugar)|mi (?:barrio|zona)|familia|grupo|pareja|equipo|linea|persona|"
    r"silla de ruedas|directo|casa|turno|internet|comisaria|oficina|sede electronica|pagina web|"
    r"verano|invierno|primavera|otono|navidad|"
    + "|".join((*MESES, *IDIOMAS)) + r"|\d{1,4})\b)"
)
VERBO_CON_EN = re.compile(
    r"\b(?:apuntar(?:me|nos|se)|inscribir(?:me|nos|se)|participar|matricular(?:me|nos|se))\s*$"
)
INCIERTO = re.compile(r"\b(?:no se|no recuerdo|no estoy seguro|no estoy segura|"
                      r"creo que|quizas|tal vez|no me acuerdo|puede que)\b")
EXPRESION_EXCLUIDA = re.compile(r"\b(?:contrasena|iban|pin bancario|tarjeta bancaria|"
                                r"clave bancaria|diagnostico|medicacion)\b")


@dataclass(frozen=True)
class Resultado:
    estado: str
    filtros: dict[str, Any] = field(default_factory=dict)
    datos: dict[str, Any] = field(default_factory=dict)
    motivos: tuple[str, ...] = ()
    requiere_confirmacion: bool = False
    consulta: str | None = None

    def como_dict(self) -> dict[str, Any]:
        r = asdict(self)
        r.pop("consulta")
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
        r"^(?:no\s*[,.:]\s*)?(?:(?:mis?\s+(?:nombre completo|nombre|(?:primer|segundo) apellido|apellidos|documento|numero de (?:telefono|documento|plazas)|dni|nie|"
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


def documento_dictado(texto: str) -> tuple[str, str] | None:
    """Separa las cifras y la letra oída de un DNI/NIE, sin corregir la letra."""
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
    return (m[1], m[2]) if m else None


def _documento(texto: str, *, exigir_letra: bool = False) -> str | None:
    """Verifica la letra o la calcula para el DNI cuando el usuario no la dicta."""
    partes = documento_dictado(texto)
    if partes is None:
        return None
    numero, letra = partes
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
        self.alias_centros = sorted(
            ((clave(alias), id_) for id_, nombre in centros.items() for alias in (nombre, *ALIAS_CENTROS.get(nombre, ()))),
            key=lambda p: -len(p[0]),
        )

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
        if campo in {"nombre", "apellidos", "primer_apellido", "segundo_apellido", "nombre_completo", "localidad", "provincia"}:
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

        codigos_postales = list(CODIGO_POSTAL.finditer(n))
        valores_postales = {m["cifras"] or _digitos(m["dictado"]) for m in codigos_postales}
        if len(valores_postales) > 1:
            return aclaracion("varios_codigos_postales")
        if valores_postales:
            filtros["codigo_postal"] = valores_postales.pop()
        elif campo == "ubicacion" and (cifras := _digitos(texto.strip(" .!?¿¡"))) and len(cifras) == 5:
            filtros["codigo_postal"] = cifras

        tramos_postales = {m.span() for m in codigos_postales}
        ubicacion, tramos, motivo = self._ubicacion(n, campo, tramos_postales)
        if motivo:
            return aclaracion(motivo)
        filtros.update(ubicacion)

        turnos = []
        for turno, patron in (("mañana", r"\b(?:por las? mananas?|de mananas?|matutino)\b"),
                              ("tarde", r"\b(?:por las? tardes?|de tardes?|vespertino)\b"),
                              ("noche", r"\b(?:por las? noches?|de noches?)\b")):
            marcas = list(re.finditer(patron, n))
            if marcas or (campo in {"horario", "ubicacion"} and n == clave(turno)):
                turnos.append(turno)
                tramos.update(m.span() for m in marcas)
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
        consulta = self._sin_preferencias(n, tramos) if tramos else None
        return Resultado("extraido", filtros=filtros, consulta=consulta) if filtros else Resultado("sin_datos")

    def _ubicacion(self, n: str, campo: str | None, tramos_postales: set[tuple[int, int]]
                   ) -> tuple[dict[str, Any], set[tuple[int, int]], str | None]:
        tramos = set(tramos_postales)
        ubicaciones: dict[str, set] = {}
        self._menciones_centros(n, campo, ubicaciones, tramos)
        if campo == "centro" and "centro_id" not in ubicaciones:
            return {}, set(), "centro_no_identificado"
        for m in NUMERO_DISTRITO.finditer(n):
            distrito = DISTRITOS_POR_CODIGO.get(DISTRITOS_DICTADOS.get(m[1], m[1].lstrip("0")))
            if not distrito:
                return {}, set(), "distrito_no_identificado"
            ubicaciones.setdefault("distrito", set()).add(distrito)
            tramos.add(m.span())
        if self._menciones_barrios(n, campo, ubicaciones, tramos):
            return {}, set(), "tipo_de_zona_no_coincide"
        ciudades = "|".join(CIUDADES)
        patron = rf"\b(?:en|municipio de|en mi ciudad) (?P<ciudad>{ciudades})\b"
        for m in re.finditer(patron, n):
            if any(m.start() >= a and m.end() <= b for a, b in tramos):
                continue
            ubicaciones.setdefault("municipio", set()).add(CIUDADES[m["ciudad"]])
            tramos.add(m.span())
        suelta = re.fullmatch(rf"(?:mejor |prefiero )?(?P<ciudad>{ciudades})", n)
        if suelta and campo in {"municipio", "ubicacion"}:
            ubicaciones.setdefault("municipio", set()).add(CIUDADES[suelta["ciudad"]])
            tramos.add(suelta.span())
        for m in LUGAR_EXPLICITO.finditer(n):
            lugar = m["lugar"]
            if (any(m.start() < b and m.end() > a for a, b in tramos)
                    or VERBO_CON_EN.search(n[:m.start()]) or COMPLEMENTO_NO_GEOGRAFICO.search(lugar)):
                continue
            ubicaciones.setdefault("zona", set()).add(re.sub(r"^(?:el |la |los |las )", "", lugar))
            tramos.add(m.span())
        if not ubicaciones and re.search(r"\bcentro(?: municipal)? de\b", n) and not CENTROS_MAYORES.search(n):
            return {}, set(), "centro_no_identificado"
        if any(len(valores) > 1 for valores in ubicaciones.values()):
            return {}, set(), "varias_ubicaciones"
        filtros = {k: next(iter(v)) for k, v in ubicaciones.items()}
        distrito_de_zona = DISTRITOS_POR_BARRIO.get(filtros.get("zona"))
        if distrito_de_zona and filtros.get("distrito", distrito_de_zona) != distrito_de_zona:
            return {}, set(), "barrios_y_distritos_incompatibles"
        return filtros, tramos, None

    def _menciones_centros(self, n, campo, ubicaciones, tramos):
        for alias, id_ in self.alias_centros:  # primero los nombres más largos
            for m in re.finditer(r"\b" + re.escape(alias) + r"\b", n):
                if any(m.start() >= a and m.end() <= b for a, b in tramos):
                    continue
                prefijo = n[:m.start()]
                centro = PREFIJO_CENTRO.search(prefijo)
                zona = PREFIJO_ZONA.search(prefijo)
                es_toponimo = alias in BARRIOS_POR_ALIAS or alias in DISTRITOS_POR_ALIAS
                respuesta_breve = campo == "ubicacion" and RESPUESTA_ZONA.fullmatch(prefijo)
                centro_sin_barrio = not es_toponimo and (zona or n == alias or respuesta_breve)
                if not (centro or campo == "centro" or centro_sin_barrio):
                    continue
                inicio = (centro or zona).start() if centro or zona else m.start()
                if centro and (en_centro := re.search(r"\ben (?:el )?$", n[:inicio])):
                    inicio = en_centro.start()
                tramos.add((inicio, m.end()))
                ubicaciones.setdefault("centro_id", set()).add(id_)

    @staticmethod
    def _menciones_barrios(n, campo, ubicaciones, tramos):
        for m in TOPONIMOS.finditer(n):
            inicio, fin = m.span(1)
            if any(inicio < b and fin > a for a, b in tramos):
                continue
            prefijo = n[:inicio]
            zona = PREFIJO_ZONA.search(prefijo)
            if not (zona or (inicio == 0 and fin == len(n))
                    or (campo == "ubicacion" and RESPUESTA_ZONA.fullmatch(prefijo))):
                continue
            if zona and zona.start() and VERBO_CON_EN.search(n[:zona.start()]):
                continue
            clase = zona["clase"] if zona else None
            alias = m[1]
            if alias in {"centro", "el centro"} and re.match(
                r" (?:de|del|para|municipal|comercial|social|cultural)\b", n[fin:]
            ):
                continue
            barrio = BARRIOS_POR_ALIAS.get(alias)
            distrito = DISTRITOS_POR_ALIAS.get(alias)
            if barrio and clase != "distrito":
                ubicaciones.setdefault("zona", set()).add(barrio)
            elif distrito and clase != "barrio":
                ubicaciones.setdefault("distrito", set()).add(distrito)
            else:
                return True
            tramos.add((zona.start() if zona else inicio, fin))
        return False

    @staticmethod
    def _sin_preferencias(texto: str, tramos: set[tuple[int, int]]) -> str | None:
        partes = []
        cursor = 0
        for inicio, fin in sorted(tramos):
            if inicio > cursor:
                partes.append(texto[cursor:inicio].strip())
            cursor = max(cursor, fin)
        partes.append(texto[cursor:].strip())
        consulta = " ".join(p for p in partes if p)
        return consulta or None
