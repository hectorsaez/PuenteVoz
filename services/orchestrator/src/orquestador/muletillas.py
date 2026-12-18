"""Muletillas en los bordes de lo que se dice: «Eh, sí, sí, ¿eh?» → «sí».

Solo se quita lo que va delante o detrás de lo dicho, nunca lo de en medio: «Sí... bueno, no, mejor no» sigue
siendo una duda. «Creo» al final es una duda, no una muletilla: si hay un permiso pendiente se deja, para que
PuenteVoz vuelva a preguntar en vez de tomarlo por un sí. «Mira» y «bueno» sueltos no se quitan: «Mira» es un
apellido y «Bueno.» puede ser la respuesta entera.
"""

from __future__ import annotations

import re
import unicodedata

SEPARADOR = r"(?:\s*[,.…]+\s*|\s+)"
INICIO = re.compile(r"^\s*(?:(?:e+h+|e+m+|m{2,}|a ver|pues mira|bueno,? pues|pues|o sea)\b" + SEPARADOR + r")+",
                    re.IGNORECASE)
COLETILLA = re.compile(r"(?:\s*,?\s*(?:¿\s*(?:eh|sabes)\s*\?|o sea|eh)|\s*(?:\.{2,}|…))\s*[.…]*\s*$", re.IGNORECASE)
DUDA_FINAL = re.compile(r"\s*,?\s*creo\s*[.…]*\s*$", re.IGNORECASE)
CIFRA = re.compile(r"\d|\b(?:cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|"
                   r"quince|dieci\w+|veint\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|"
                   r"cien\w*|doscient\w+|trescient\w+|cuatrocient\w+|quinient\w+|seiscient\w+|setecient\w+|"
                   r"ochocient\w+|novecient\w+|mil)\b", re.IGNORECASE)


def _plano(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join(re.sub(r"[^a-z0-9ñ ]", " ", "".join(c for c in texto if not unicodedata.combining(c))).split())


def _sin_repeticiones(texto: str) -> str:
    """«Sí, sí» → «Sí»; «mañana, mañana» → «mañana». Las cifras repetidas se dejan: pueden ser parte de un número."""
    trozos = [t for t in re.split(r"\s*,\s*", texto) if t]
    quedan: list[str] = []
    for trozo in trozos:
        if quedan and _plano(trozo) == _plano(quedan[-1]) and not CIFRA.search(trozo):
            continue
        quedan.append(trozo)
    return ", ".join(quedan)


def quitar_muletillas(texto: str, *, permiso_pendiente: bool = False, dictando: bool = False) -> str:
    """Lo dicho sin las muletillas de los bordes. Si no queda nada, se devuelve tal cual.

    `permiso_pendiente`: «…, creo» se deja (es una duda ante un permiso). `dictando`: no se juntan repeticiones
    (un dato dictado puede repetir trozos)."""
    limpio = texto.strip()
    while True:
        antes = limpio
        limpio = INICIO.sub("", limpio, count=1)
        limpio = COLETILLA.sub("", limpio, count=1)
        if not permiso_pendiente:
            limpio = DUDA_FINAL.sub("", limpio, count=1)
        limpio = limpio.strip(" ,")
        if limpio == antes or not _plano(limpio):
            break
    if not _plano(limpio):
        return texto
    if not dictando:
        limpio = _sin_repeticiones(limpio)
    if limpio == texto.strip():
        return texto
    i = 1 if limpio.startswith(("¿", "¡")) else 0
    limpio = limpio[:i] + limpio[i:i + 1].upper() + limpio[i + 1:]
    return limpio if limpio.endswith(("?", ".", "!")) else limpio + "."


# Formas de decir sí: «Vale.», «Ok.», «Okey, vale.», «Sí, claro.», «Venga, adelante.». Solo si TODO lo dicho son
# estas formas: «Vale, pero otro día» o «Ok, no» no lo son. «Ya» a secas también es «ya veo»: ante un permiso
# no basta (se vuelve a preguntar); acompañado de otra forma («Ya, vale», «Sí, ya») sí.
FORMAS_SI = frozenset({"si", "vale", "ok", "okey", "okay", "oki", "claro", "venga", "perfecto", "adelante",
                       "bien", "estupendo", "genial", "exacto", "eso", "ya"})
FRASES_SI = re.compile(r"\b(?:de acuerdo|por supuesto|claro que si|muy bien|desde luego|eso es)\b")


def es_si_hablado(texto: str, *, permiso_pendiente: bool = False) -> bool:
    """«Vale...», «Ok», «Okey, vale», «Sí, claro», «Ya, vale»: la respuesta entera es un sí."""
    plano = _plano(texto)
    palabras = FRASES_SI.sub(" si ", plano).split()
    if not palabras or not set(palabras) <= FORMAS_SI:
        return False
    if set(palabras) <= {"ya", "eso", "bien"}:  # «Ya.», «Eso.», «Bien.» a secas: no autorizan nada
        return not permiso_pendiente and "ya" in palabras
    return True
