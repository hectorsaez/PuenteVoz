"""Datos personales dictados por voz: lectura tolerante y validación estricta.

Cada función devuelve (valor, motivo). Si el valor es válido, motivo es None; si no, el motivo dice
qué ha fallado («documento_letra_no_coincide», «telefono_faltan_cifras»…) para que el diálogo pueda
explicarlo con una frase concreta en lugar de un «no te he entendido».

Lo que se acepta:
- Números dichos cifra a cifra («seis uno dos»), en grupos («seiscientos doce, treinta y cuatro»),
  «doble cinco», con espacios, puntos, comas o guiones.
- DNI (8 cifras + letra), NIE (X/Y/Z + 7 cifras + letra) y NIF especiales de personas físicas
  (K, L o M + 7 cifras + letra). La letra de control se comprueba siempre.
- Correos con letras deletreadas («be de Barcelona»), cifras habladas y los símbolos que admite un
  correo (# $ % & ' * + - / = ? ^ _ ` { | } ~), dichos por su nombre.
- Nombres y apellidos con tildes, ñ, ç, guiones, apóstrofos y partículas («de la», «del», «y»).
"""
from __future__ import annotations

import re
import unicodedata

LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"

UNIDADES = dict(zip("cero uno dos tres cuatro cinco seis siete ocho nueve".split(), range(10)))
UNIDADES |= {"un": 1, "una": 1}
ESPECIALES = {
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
    "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintiun": 21,
    "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
    "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
}
DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
           "noventa": 90}
CENTENAS = {"cien": 100, "ciento": 100, "doscientos": 200, "trescientos": 300, "cuatrocientos": 400,
            "quinientos": 500, "seiscientos": 600, "setecientos": 700, "ochocientos": 800, "novecientos": 900}
CENTENAS |= {k.replace("os", "as"): v for k, v in CENTENAS.items() if k.endswith("os")}
REPETIDORES = {"doble": 2, "triple": 3}
PALABRAS_NUMERO = set(UNIDADES) | set(ESPECIALES) | set(DECENAS) | set(CENTENAS)


def normalizar(texto: str) -> str:
    """Minúsculas sin tildes; la ñ y la ç se conservan."""
    texto = texto.lower().replace("ñ", "\0").replace("ç", "\1")
    texto = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return texto.replace("\0", "ñ").replace("\1", "ç")


def _decenas(fichas: list[str], i: int) -> tuple[int | None, int]:
    if i >= len(fichas):
        return None, i
    f = fichas[i]
    if f in ESPECIALES:
        return ESPECIALES[f], i + 1
    if f in DECENAS:
        valor = DECENAS[f]
        if fichas[i + 1:i + 2] == ["y"] and i + 2 < len(fichas) and fichas[i + 2] in UNIDADES \
                and UNIDADES[fichas[i + 2]] > 0:
            return valor + UNIDADES[fichas[i + 2]], i + 3
        return valor, i + 1
    if f in UNIDADES:
        return UNIDADES[f], i + 1
    return None, i


def numero_en_cifras(fichas: list[str], i: int) -> tuple[str | None, int]:
    """Lee un grupo hablado desde la ficha i. Devuelve sus cifras («612», «34», «0») y dónde sigue."""
    f = fichas[i]
    if f in REPETIDORES and i + 1 < len(fichas) and fichas[i + 1] in UNIDADES:
        return str(UNIDADES[fichas[i + 1]]) * REPETIDORES[f], i + 2
    if f in CENTENAS:
        valor = CENTENAS[f]
        resto, j = _decenas(fichas, i + 1)
        if resto is not None and f != "cien":
            return str(valor + resto), j
        return (str(valor), i + 1) if f != "ciento" else (None, i)
    valor, j = _decenas(fichas, i)
    if valor is None:
        return None, i
    return (str(valor) if f != "cero" else "0"), j


def cifras_habladas(texto: str, *, relleno: frozenset[str] = frozenset()) -> str | None:
    """Todo el texto como una cadena de cifras, o None si hay algo que no es un número."""
    fichas = [f for f in re.findall(r"[a-zñ]+|\d+", normalizar(texto)) if f not in relleno]
    if not fichas:
        return None
    salida, i = [], 0
    while i < len(fichas):
        if fichas[i].isdigit():
            salida.append(fichas[i])
            i += 1
            continue
        cifras, i_nuevo = numero_en_cifras(fichas, i)
        if cifras is None:
            return None
        salida.append(cifras)
        i = i_nuevo
    return "".join(salida)


# --- DNI, NIE y NIF ------------------------------------------------------------------------

NOMBRES_LETRA = {
    "a": "a", "be": "b", "ce": "c", "de": "d", "e": "e", "efe": "f", "ge": "g", "hache": "h", "i": "i",
    "jota": "j", "ka": "k", "ca": "k", "ele": "l", "eme": "m", "ene": "n", "eñe": "ñ", "o": "o", "pe": "p",
    "cu": "q", "erre": "r", "ere": "r", "ese": "s", "te": "t", "u": "u", "uve": "v", "ve": "v",
    "equis": "x", "ye": "y", "zeta": "z", "zeda": "z", "ceta": "z",
}
TIPO_VIA = re.compile(
    r"^(?:(?:calle|callej[oó]n|avenida|avinguda|carrer|plaza|plaça|paseo|passeig|camino|camí|carretera|"
    r"ronda|traves[ií]a|glorieta|bulevar|pasaje|partida|avda)(?!\w)\.?|c\s*/|av\.)\s*",
    re.I,
)
PRESENTACION_DIRECCION = re.compile(
    r"^(?:(?:mi\s+)?(?:direcci[oó]n(?:\s+postal)?|domicilio)\s*(?:(?:es|est[aá]\s+en)\s+|:\s*))?"
    r"(?:(?:el|la)\s+)?", re.I,
)
MARCA_NUMERO_VIA = r"(?:n[uú]mero|n[uú]m\.?|n\s*\.?\s*[º°])"


def numero_via(texto: str) -> str | None:
    """Interpreta el número de portal sin extraer cifras de otros campos."""
    limpio = re.sub(rf"^(?:(?:el|mi)\s+)?{MARCA_NUMERO_VIA}(?!\w)"
                    r"(?:\s+(?:del portal|de la v[ií]a|de casa))?\s*(?:es\s+|:\s*)?",
                    "", texto.strip(), flags=re.I)
    if re.fullmatch(r"sin n[uú]mero|s\s*/\s*n", limpio, re.I):
        return "S/N"
    if literal := re.fullmatch(r"(\d{1,5})(?:\s*([a-z]|bis|ter))?", limpio, re.I):
        return literal[1] + (literal[2] or "").upper()
    if not re.fullmatch(r"[a-záéíóúüñ0-9\s]+", limpio, re.I):
        return None
    partes = normalizar(limpio).split()
    if partes and (cifras := cifras_habladas(limpio)) and len(cifras) <= 5:
        return cifras
    if len(partes) >= 2:
        sufijo = NOMBRES_LETRA.get(partes[-1], partes[-1])
        fin_cifras = -2 if partes[-2] == "letra" else -1
        cifras = cifras_habladas(" ".join(partes[:fin_cifras]))
        if cifras and len(cifras) <= 5 and re.fullmatch(r"[a-z]|bis|ter", sufijo):
            return cifras + sufijo.upper()
    return None


def direccion(texto: str, *, solo_via: bool = False) -> str | None:
    """Conserva el domicilio y separa el número cuando hay una casilla propia."""
    limpio = PRESENTACION_DIRECCION.sub("", texto.strip(), count=1)
    tipo = TIPO_VIA.match(limpio)
    if (not tipo or len(limpio) > 160
            or not re.fullmatch(r"[\w\s.,ºª/’'\-]+", limpio, re.UNICODE)):
        return None
    nombre = limpio[tipo.end():]
    separador = re.search(rf"(?:,\s*|\s+){MARCA_NUMERO_VIA}\s+|,\s*", nombre, re.I)
    if separador:
        resto = nombre[separador.end():]
        parte_numero, coma, complementos = resto.partition(",")
        if numero := numero_via(parte_numero):
            via = limpio[:tipo.end() + separador.start()].rstrip(" ,")
            return via if solo_via else f"{via}, {numero}{coma}{complementos}"
    if solo_via:
        portal = re.search(r"\s+(?:\d{1,5}(?:\s*(?:[a-z]|bis|ter))?|s/n|sin n[uú]mero)(?:,.*)?$", nombre, re.I)
        if portal:
            return limpio[:tipo.end() + portal.start()].rstrip(" ,")
    if not re.search(r"[^\W_]", nombre) or normalizar(nombre) in {"de", "del", "de la", "de les"}:
        return None
    return limpio


RELLENO_DOCUMENTO = frozenset({"letra", "con", "numero", "el", "la", "mi", "es", "dni", "nie", "nif",
                               "documento", "guion", "espacio", "final", "y", "termina", "en"})
PASAPORTE = re.compile(r"\bpasaporte\b")
ABREVIATURA_NUMERO = re.compile(r"\bn\s*\.?\s*[º°]\.?\s*")
SIGLA_DOCUMENTO = re.compile(r"\b(?:d\s*\.\s*n\s*\.\s*i|n\s*\.\s*i\s*\.\s*[ef])\b\.?")
PRESENTACION_DOCUMENTO = re.compile(
    r"^\s*(?:(?:te\s+|le\s+)?(?:doy|paso|escribo|indico|facilito)\s+)?"
    r"(?:(?:el|mi)\s+)?(?:(?:numero|num\.?)\s+(?:(?:de|del)\s+)?(?:mi\s+)?)?"
    r"(?:dni|nie|nif|documento(?:\s+de\s+identidad)?)\b"
    r"(?:\s+es\b)?(?:\s+(?:(?:el|la)\s+siguiente\b|est[ea]\b))?\s*[:=]?\s*"
)


def _fichas_documento(texto: str) -> list[str] | None:
    """Convierte el dictado en fichas de una cifra o una letra; None si hay palabras extrañas."""
    limpio = ABREVIATURA_NUMERO.sub("numero ", normalizar(texto))
    limpio = SIGLA_DOCUMENTO.sub(lambda m: re.sub(r"[.\s]", "", m[0]), limpio)
    limpio = PRESENTACION_DOCUMENTO.sub("", limpio, count=1)
    palabras = re.findall(r"[a-zñ]+|\d+", unicodedata.normalize("NFKC", limpio))
    fichas, i = [], 0
    while i < len(palabras):
        p = palabras[i]
        siguiente = palabras[i + 1:i + 2]
        if p == "y" and not fichas:  # NIE que empieza por Y
            fichas.append("y")
            i += 1
        elif p == "y" and i == len(palabras) - 1 and sum(f.isdigit() for f in fichas) >= 7:
            fichas.append("y")  # «… cinco uno Y»: tras las cifras, la «y» final es la letra
            i += 1
        elif p == "doble" and siguiente in (["ve"], ["uve"]):
            fichas.append("w")
            i += 2
        elif p == "i" and siguiente == ["griega"]:
            fichas.append("y")
            i += 2
        elif p in PALABRAS_NUMERO or (p in REPETIDORES and palabras[i + 1:i + 2] and palabras[i + 1] in UNIDADES):
            # «y» une «treinta y cuatro»; fuera de eso es relleno («ocho y la letra zeta»).
            cifras, j = numero_en_cifras(palabras, i)
            if cifras is None:
                return None
            fichas.extend(cifras)
            i = j
        elif p in RELLENO_DOCUMENTO:
            i += 1
        elif p in ("uve", "ve") and siguiente == ["doble"]:
            fichas.append("w")  # «uve doble», como se dice en España (también «doble uve», arriba)
            i += 2
        elif p in NOMBRES_LETRA or (len(p) == 1 and p.isalpha()):
            letra = NOMBRES_LETRA.get(p, p)
            fichas.append(letra)
            i += 1
            # «zeta de Zaragoza», «be de burro»: la palabra de ejemplo confirma la letra.
            if palabras[i:i + 1] == ["de"] and i + 1 < len(palabras) and palabras[i + 1][:1] == letra \
                    and len(palabras[i + 1]) > 2:
                i += 2
        elif re.fullmatch(r"\d+", p):
            fichas.extend(str(unicodedata.decimal(c)) for c in p)
            i += 1
        else:
            return None
    return fichas


def letra_control(cifras: str) -> str:
    return LETRAS_DNI[int(cifras) % 23]


def letra_final_documento(texto: str) -> str | None:
    fichas = _fichas_documento(texto)
    if fichas and fichas[-1].isalpha():
        return fichas[-1].upper()
    return None


def documento(texto: str, *, exigir_letra: bool = False) -> tuple[str | None, str | None]:
    """DNI, NIE o NIF de persona física. Sin letra se calcula (salvo `exigir_letra`): quien dicta la
    oye al confirmar. Una letra presente que no cuadra se rechaza."""
    if PASAPORTE.search(normalizar(texto)):
        return None, "documento_pasaporte"
    fichas = _fichas_documento(texto)
    if not fichas:
        return None, "documento_formato"
    valor = "".join(fichas).upper()
    # Inicial de NIE (X, Y, Z) o de NIF especial (K, L, M).
    inicial = valor[0] if valor[0] in "XYZKLM" else ""
    cuerpo = valor[len(inicial):]
    m = re.fullmatch(r"(\d+)([A-Z]?)", cuerpo)
    if not m:
        return None, "documento_formato"
    cifras, letra = m.groups()
    esperadas = 7 if inicial else 8
    if inicial == "X" and len(cifras) == 8 and cifras[0] == "0":  # NIE antiguo: X0 + 7 cifras
        cifras = cifras[1:]
    if not inicial and len(cifras) == 7 and letra:  # DNI antiguo sin el cero inicial
        cifras = "0" + cifras
    if len(cifras) < esperadas:
        return None, "documento_faltan_cifras"
    if len(cifras) > esperadas:
        return None, "documento_sobran_cifras"
    if exigir_letra and not letra:
        return None, "documento_sin_letra"
    base = str("XYZ".index(inicial)) + cifras if inicial in ("X", "Y", "Z") else cifras
    esperada = letra_control(base)
    if letra and letra != esperada:
        return None, "documento_letra_no_coincide"
    return inicial + cifras + esperada, None


def tipo_documento(valor: str) -> str:
    """«nie», «nif» (K, L, M) o «dni»."""
    return "nie" if valor[:1] in "XYZ" else "nif" if valor[:1] in "KLM" else "dni"


# --- Teléfono --------------------------------------------------------------------------------

PREFIJO_PAIS = re.compile(r"^\s*(?:\+\s*34|00\s*34|(?:mas|prefijo) (?:treinta y cuatro|34))[\s,.-]*")
PREFIJOS_ESPECIALES = ("900", "901", "902", "905", "803", "806", "807", "118", "112")


def telefono(texto: str) -> tuple[str | None, str | None]:
    n = normalizar(texto).strip(" .,;")
    n = PREFIJO_PAIS.sub("", n)
    cifras = cifras_habladas(n, relleno=frozenset({"telefono", "movil", "mi", "es", "el", "numero", "fijo"}))
    if cifras is None:
        return None, "telefono_formato"
    if len(cifras) == 11 and cifras.startswith("34"):
        cifras = cifras[2:]
    if len(cifras) == 18 and cifras[:9] == cifras[9:]:  # lo dijo dos veces
        cifras = cifras[:9]
    if len(cifras) < 9:
        return None, "telefono_faltan_cifras"
    if len(cifras) > 9:
        return None, "telefono_sobran_cifras"
    if cifras[0] not in "6789":
        return None, "telefono_no_valido"
    if cifras.startswith(PREFIJOS_ESPECIALES):
        return None, "telefono_especial"
    return cifras, None


def _grupo_entero(fichas: list[str]) -> int | None:
    """Un solo grupo hablado que ocupa todas las fichas («cuarenta y seis», «ciento veinte»), o None."""
    if not fichas:
        return None
    cifras, j = numero_en_cifras(fichas, 0)
    return int(cifras) if cifras is not None and j == len(fichas) else None


def numero_con_mil(texto: str, *, relleno: frozenset[str] = frozenset()) -> int | None:
    """«cuarenta y seis mil diez» → 46010; «mil doscientos» → 1200. None si no lleva «mil» o no es un número."""
    fichas = [f for f in re.findall(r"[a-zñ]+|\d+", normalizar(texto)) if f not in relleno]
    if fichas.count("mil") != 1:
        return None
    k = fichas.index("mil")
    miles = _grupo_entero(fichas[:k]) if k else 1
    resto = _grupo_entero(fichas[k + 1:]) if k + 1 < len(fichas) else 0
    if miles is None or resto is None or not 1 <= miles <= 999 or resto > 999:
        return None
    return miles * 1000 + resto


def codigo_postal(texto: str) -> tuple[str | None, str | None]:
    relleno = frozenset({"codigo", "postal", "cp", "c", "p", "mi", "es", "el"})
    if (entero := numero_con_mil(texto, relleno=relleno)) is not None:
        cifras = str(entero).zfill(5)  # «tres mil uno» → 03001 (Alicante)
    else:
        cifras = cifras_habladas(texto, relleno=relleno)
    if cifras is None:
        return None, "codigo_postal_formato"
    if len(cifras) != 5:
        return None, "codigo_postal_cifras"
    if not 1 <= int(cifras[:2]) <= 52:
        return None, "codigo_postal_no_valido"
    return cifras, None


# --- Correo electrónico ------------------------------------------------------------------------

# Símbolos que admite la parte local de un correo, dichos por su nombre. El orden importa:
# las expresiones largas antes que sus partes («barra baja» antes que «barra»).
SIMBOLOS_DICTADOS = (
    (r"guion bajo|barra baja|subrayado|guion abajo", "_"),
    (r"guion medio|guion alto|guion|menos", "-"),
    (r"barra vertical|pleca", "|"),
    (r"barra(?: inclinada)?", "/"),
    (r"almohadilla|almoadilla|numeral|hashtag|hastag|signo de numero", "#"),
    (r"signo de dolar|dolar|dolares", "$"),
    (r"porcentaje|por ciento|signo de porcentaje", "%"),
    (r"y comercial|ampersand|ampersan", "&"),
    (r"apostrofo|apostrofe|comilla simple", "'"),
    (r"asterisco", "*"),
    (r"signo mas|mas", "+"),
    (r"signo igual|igual", "="),
    (r"(?:signo de )?(?:cierre de )?interrogacion", "?"),
    (r"(?:acento )?circunflejo", "^"),
    (r"acento grave", "`"),
    (r"abre llave|llave abierta|llave de apertura", "{"),
    (r"cierra llave|llave cerrada|llave de cierre", "}"),
    (r"virgulilla|tilde de la ene|virgula", "~"),
    (r"punto", "."),
)
DOMINIOS_DICTADOS = (  # cómo suele escribir Whisper estos nombres al oírlos, y erratas comunes
    (r"\b(?:g\s?mail|gemail|ge mail|g\s?meil|gimeil|gmeil|yimeil|jimeil|gmal|gmial|gamil|gmai|gemeil|jemail)\b", "gmail"),
    (r"\b(?:jota?\s?meil|jota\s?mail|hot\s?mail|jotmail|hotmeil|hotmal|hotmial|hotmai|otmail)\b", "hotmail"),
    (r"\b(?:aut\s?luk|out\s?look|outluk|outlok|autlook)\b", "outlook"),
    (r"\b(?:yahoo|yajú|yaju|yaho|yajoo)\b", "yahoo"),
    (r"\b(?:i\s?cloud|aicloud|icloud)\b", "icloud"),
    (r"\b(?:telefonica|telefónica)\b", "telefonica"),
)
DOMINIOS_COM = {"gmail", "hotmail", "outlook", "yahoo", "icloud", "live", "msn", "aol", "protonmail"}
PREFIJO_EMAIL = re.compile(r"^(?:(?:mi|el) (?:correo(?: electronico)?|email|e mail|mail) es|es) ")
# Fórmulas de dictado delante y cortesías detrás: no son parte del correo («anota pepe arroba…»).
INTRO_EMAIL = re.compile(r"^(?:para (?:el formulario|la ficha)[\s,.:]+)?(?:(?:el dato que quiero poner es|"
                         r"en esa casilla pon|aqui lo tienes|(?:puedes |me puedes )?(?:anotar|apuntar|poner)|"
                         r"anot[ae](?:lo|me)?|apunt[ae](?:lo|me)?|pon(?:lo|me)?)[\s,.:]+)?")
COLA_EMAIL = re.compile(r"(?:^|[\s,.;:]+)(?:por favor|muchas gracias|gracias)$")
MODIFICADORES_EMAIL = re.compile(r"\b(?:todo junto|todo seguido|sin espacios|en minusculas?|minusculas?|"
                                 r"en mayusculas?|mayusculas?|con mayusculas?)\b")
# Muletillas de quien dicta: no son parte del correo. Solo las claras, y solo donde no pueden ser un dato
# («pues» al principio, «que es» u «o sea» junto a la arroba, «eso», «o sea» o «¿sabes?» al final).
MULETILLAS = re.compile(r"\b(?:e+h+|e+m+|e+h+m+|m{2,}|u+h+|u+m+|hum+)\b")
INICIO_RELLENO = re.compile(r"^(?:(?:pues|bueno|vale|mira|a ver|o sea|vamos a ver|es|son|"
                            r"el de|la de|el mio es|el mio|que es)\s+)+")
CIERRE_LOCAL = re.compile(r"(?:\s+(?:que es|y es|y luego|y despues|luego|despues|pues|o sea))+$")
INICIO_DOMINIO = re.compile(r"^(?:(?:y luego|y despues|luego|despues|que es|es|pues|o sea|y)\s+)+")
CIERRE_RELLENO = re.compile(r"(?:\s+(?:eso es|eso|ya esta|y ya|nada mas|ya|vale|creo|o sea|sabes))+$")
LOCAL_VALIDO = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+")
DOMINIO_VALIDO = re.compile(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}")


# Whisper casi nunca escribe la arroba que se dice («pepe gmail punto com»): delante de un dominio de correo
# corriente se pone sola. Separado por espacio, cualquiera de ellos; pegado a lo anterior («pepegmail.com»), solo
# los que no pueden ser el final de un nombre («live» sí podría: «olive»).
_DOMINIO_FINAL = r"(?=\s*(?:\.|\bpunto\b)\s*[a-z]{2,4}\b\s*(?:(?:\.|\bpunto\b)\s*[a-z]{2,4}\b\s*)?$|\s*$)"
_DOMINIO_SUELTO = re.compile(r"(?<=\s)(?:gmail|hotmail|outlook|yahoo|icloud|live|msn|aol|protonmail|telefonica|"
                             r"ymail)" + _DOMINIO_FINAL)
_DOMINIO_PEGADO = re.compile(r"(?<=[a-z0-9])(?:gmail|hotmail|outlook|yahoo|icloud|protonmail)" + _DOMINIO_FINAL)


def arroba_ante_dominio(n: str) -> str:
    """«pepe gmail punto com» → «pepe @ gmail punto com». Sin cambios si no acaba en un dominio corriente."""
    for patron, dominio in DOMINIOS_DICTADOS:
        n = re.sub(patron, dominio, n)
    n = " ".join(n.split())
    m = _DOMINIO_SUELTO.search(n) or _DOMINIO_PEGADO.search(n)
    if not m or not n[:m.start()].strip(" .,;:"):
        return n
    return n[:m.start()].rstrip(" .,;:") + " @ " + n[m.start():]


def _corregir_dominio(dominio: str) -> str:
    nombre, _, tld = dominio.rpartition(".")
    if not nombre:
        return dominio + ".com" if dominio in DOMINIOS_COM else dominio
    if nombre in DOMINIOS_COM and tld in {"con", "cm", "co", "comm", "cmo", "om", "vom", "xom"}:
        return nombre + ".com"
    if nombre == "gmail" and tld != "com":  # gmail solo existe como .com
        return "gmail.com"
    return dominio


# Lo que va detrás de «gmail» tal como se dijo («gmail punto es», «gmail.es»).
_GMAIL_DICHO = re.compile(r"\bgmail\s*(?:\.|\bpunto\b)\s*([a-z]{2,6})\b")
_TLD_MAL_OIDO = {"com", "con", "cm", "co", "comm", "cmo", "om", "vom", "xom"}


def gmail_corregido(texto: str, valor: str) -> str | None:
    """Terminación que se dijo tras «gmail» si se ha cambiado por «.com» (Gmail solo existe como .com):
    «pepe arroba gmail punto es» → «es». None si no se cambió nada o era «com» mal oído («con»)."""
    if not valor.lower().endswith("@gmail.com"):
        return None
    m = _GMAIL_DICHO.search(normalizar(texto.lower()))
    return m[1] if m and m[1] not in _TLD_MAL_OIDO else None


def _deletreo(fichas: list[str]) -> list[str]:
    """«be de Barcelona» → «b»; las letras dichas por su nombre solo junto a otras letras sueltas."""
    salida, i = [], 0
    while i < len(fichas):
        f = fichas[i]
        letra = NOMBRES_LETRA.get(f) if len(f) > 1 else (f if f.isalpha() else None)
        if letra and fichas[i + 1:i + 2] == ["de"] and i + 2 < len(fichas) and fichas[i + 2][:1] == letra \
                and len(fichas[i + 2]) > 2:
            salida.append(letra)
            i += 3
            continue
        salida.append(f)
        i += 1
    return salida


def _quitar_muletillas(n: str) -> str:
    """«pues es pepe … arroba y luego jemail punto com, eso» → «pepe … @ jemail punto com»."""
    n = re.sub(r"[¿?¡!]", " ", n)  # «…, ¿sabes?»: un correo dictado no lleva estos signos
    local, _, dominio = MULETILLAS.sub(" ", n).partition("@")
    local = CIERRE_LOCAL.sub("", INICIO_RELLENO.sub("", " ".join(local.split())))
    dominio = CIERRE_RELLENO.sub("", INICIO_DOMINIO.sub("", " ".join(dominio.split())))
    return f"{local} @ {dominio}"


def email(texto: str) -> tuple[str | None, str | None]:
    """Correo escrito o dictado. Las palabras de símbolo solo se convierten si aparece «arroba»."""
    bruto = texto.strip().strip(" .,;:")
    if "@" in bruto and not re.search(r"\s(?:arroba|punto)\s", normalizar(bruto)):
        # Ya viene escrito: se respeta (mayúsculas incluidas). Solo vale solo o tras una fórmula conocida
        # («mi correo es…»); dentro de otra frase («el de prueba era…, el mío…») no se adivina.
        escritos = re.findall(r"\S+@\S+", bruto)
        resto = bruto.replace(escritos[0], " ", 1) if len(escritos) == 1 else bruto
        resto = COLA_EMAIL.sub("", INTRO_EMAIL.sub("", normalizar(resto).strip(" .,;:"), count=1))
        resto = PREFIJO_EMAIL.sub("", resto.strip(" .,;:") + " ").strip(" .,;:")
        if len(escritos) != 1 or resto:
            return None, "email_en_frase"
        valor = escritos[0].strip(" .,;:")
    else:
        n = COLA_EMAIL.sub("", INTRO_EMAIL.sub("", normalizar(bruto), count=1)).strip(" .,;:")
        n = MODIFICADORES_EMAIL.sub(" ", PREFIJO_EMAIL.sub("", n))
        n = n.replace("ñ", "n").replace("ç", "c")  # un correo no lleva ñ: «Núñez» se escribe «nunez»
        n = n.replace(",", " ")  # las comas de Whisper son pausas: un correo dictado no lleva comas
        n = re.sub(r"\ba\s?r+o[bv]a(?=[a-z]{2})", "arroba ", n)  # Whisper la pega a lo que sigue: «arrobagmail»
        n = re.sub(r"\ba\s?r+o[bv]a\b|@", " @ ", n)
        if n.count("@") == 0:
            n = arroba_ante_dominio(n)
        if n.count("@") == 0:
            return None, "email_sin_arroba"
        if n.count("@") > 1:
            return None, "email_varias_arrobas"
        n = _quitar_muletillas(n)
        for patron, simbolo in SIMBOLOS_DICTADOS:
            n = re.sub(r"\b(?:" + patron + r")\b", f" {simbolo} ", n)
        for patron, dominio in DOMINIOS_DICTADOS:
            n = re.sub(patron, dominio, n)
        fichas = _deletreo(n.split())
        if "@" in fichas:
            # Lo que va entre la arroba y el primer punto es un solo nombre («gmail») o letras sueltas.
            # Varias palabras («lo de google») son una frase: no se adivina el dominio.
            tras_arroba = fichas[fichas.index("@") + 1:]
            nombre = tras_arroba[:tras_arroba.index(".")] if "." in tras_arroba else tras_arroba
            if len(nombre) > 1 and not all(len(f) == 1 or f in NOMBRES_LETRA for f in nombre):
                return None, "email_en_frase"
        if "@" in fichas:  # «hache e ce te o erre»: si casi todo son letras sueltas, se leen como letras
            arroba = fichas.index("@")
            local = fichas[:arroba]
            sueltas = [f for f in local if len(f) == 1 or f in NOMBRES_LETRA]
            if len(local) >= 3 and len(sueltas) >= .6 * len(local):
                fichas = [NOMBRES_LETRA.get(f, f) for f in local] + fichas[arroba:]
        partes, i = [], 0
        while i < len(fichas):
            if fichas[i] in PALABRAS_NUMERO or (fichas[i] in REPETIDORES and fichas[i + 1:i + 2]
                                                and fichas[i + 1] in UNIDADES):
                cifras, j = numero_en_cifras(fichas, i)
                if cifras is not None:
                    partes.append(cifras)
                    i = j
                    continue
            partes.append(fichas[i])
            i += 1
        valor = "".join(partes)  # las letras dictadas llegan separadas: h e c t o r
    if valor.count("@") != 1:
        return None, "email_varias_arrobas" if valor.count("@") > 1 else "email_sin_arroba"
    local, dominio = valor.split("@")
    if not local:
        return None, "email_sin_nombre"
    if not dominio:
        return None, "email_sin_dominio"
    dominio = _corregir_dominio(dominio.lower())
    if not LOCAL_VALIDO.fullmatch(local) or re.search(r"[^\x00-\x7f]", local):
        return None, "email_caracter_no_valido"
    if local.startswith(".") or local.endswith(".") or ".." in local or len(local) > 64:
        return None, "email_puntos"
    if "." not in dominio:
        return None, "email_sin_dominio"
    if not DOMINIO_VALIDO.fullmatch(dominio) or len(local) + len(dominio) + 1 > 254:
        return None, "email_dominio_no_valido"
    return f"{local}@{dominio}", None


# --- Nombres y apellidos --------------------------------------------------------------------------

PARTICULAS = {"de", "del", "la", "las", "los", "y", "i", "e", "da", "das", "do", "dos", "van", "von", "der",
              "di", "du", "le", "san", "santa"}
PALABRA_NOMBRE = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
NO_ES_NOMBRE = re.compile(r"\b(?:quiero|necesito|gusta|gustaria|puedo|puedes|tengo|hacer|dime|gracias|si|vale|"
                          r"cancelar|llamo|nombre|apellido|apellidos|es|soy)\b")
MAXIMO_PALABRAS = {"nombre": 3, "apellidos": 3, "primer_apellido": 3, "segundo_apellido": 3, "nombre_completo": 6, "localidad": 5, "provincia": 5}


def _capitalizar(palabra: str) -> str:
    if palabra.lower() in PARTICULAS:
        return palabra.lower()
    if palabra != palabra.lower() and palabra != palabra.upper():
        return palabra  # «McDonald», «DeLuca»: se respeta como lo escribió
    return re.sub(r"[^\W\d_]+", lambda m: m[0][:1].upper() + m[0][1:].lower(), palabra)


def nombre_propio(texto: str, campo: str) -> tuple[str | None, str | None]:
    limpio = re.sub(r"\s+", " ", texto.strip(" .,;:!?¡¿\"")).replace("’", "'")
    if not limpio:
        return None, "nombre_vacio"
    if re.search(r"\d", limpio):
        return None, "nombre_con_cifras"
    palabras = limpio.split()
    if not all(PALABRA_NOMBRE.fullmatch(p) for p in palabras):
        return None, "nombre_caracteres"
    if NO_ES_NOMBRE.search(normalizar(limpio)):
        return None, "nombre_frase"
    reales = [p for p in palabras if p.lower() not in PARTICULAS]
    minimo = 2 if campo == "nombre_completo" else 1
    if len(reales) < minimo:
        return None, "nombre_incompleto"
    if len(reales) > MAXIMO_PALABRAS.get(campo, 5) or len(palabras) > 8:
        return None, "nombre_largo"
    if any(len(p) == 1 for p in reales):
        return None, "nombre_inicial"
    if campo == "nombre" and palabras[0].lower() in PARTICULAS:
        return None, "nombre_caracteres"
    return " ".join(_capitalizar(p) for p in palabras), None
