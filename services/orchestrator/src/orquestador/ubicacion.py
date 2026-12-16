"""Interpreta dónde está el usuario (código postal, barrio o municipio) para buscar cerca.

Solo se usa para ordenar y filtrar actividades: no es un dato que se guarde ni se envíe
fuera, salvo el nombre del municipio en la búsqueda web. Sin coordenadas, la cercanía es
aproximada: mismo código postal primero y, después, el código postal más próximo.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from geografia_valencia import CIUDADES

VALENCIA = "València"
CENTROS_CSV = Path(__file__).resolve().parents[4] / "datasets" / "actividades" / "cmapm_centros.csv"

# Códigos postales de la ciudad de València (incluye Benimàmet).
CP_VALENCIA = {f"460{n:02d}" for n in range(1, 27)} | {"46035"}

# Municipios cercanos más habituales (código postal principal → nombre).
CP_MUNICIPIOS = {
    "46100": "Burjassot", "46110": "Godella", "46113": "Moncada", "46120": "Alboraya",
    "46200": "Paiporta", "46400": "Cullera", "46410": "Sueca", "46460": "Silla",
    "46470": "Catarroja", "46500": "Sagunto", "46600": "Alzira", "46700": "Gandia",
    "46900": "Torrent", "46920": "Mislata", "46930": "Quart de Poblet", "46940": "Manises",
    "46950": "Xirivella", "46960": "Aldaia", "46970": "Alaquàs", "46980": "Paterna",
}
OTRAS_CIUDADES = ("Madrid", "Barcelona", "Alicante", "Castellón", "Sevilla", "Zaragoza", "Murcia")

SIN_PREFERENCIA = {
    "no", "da igual", "me da igual", "cualquiera", "en cualquiera", "no importa", "no me importa",
    "no se", "no lo se", "donde sea", "en cualquier sitio", "cualquier sitio", "en cualquier lugar",
    "prefiero no decirlo", "no quiero decirlo", "paso", "sin preferencia", "lo que sea",
    "cualquier zona", "en cualquier zona", "cualquier barrio", "en cualquier barrio",
}
TIPO_ZONA = r"(?:zona|sitio|lugar|barrio|distrito|municipio|ciudad|parte)"
INDIFERENCIA = r"(?:me\s+d\s*a\s*igual|me\s+es\s+indiferente|no\s+me\s+importa)"
ZONA_LIBRE = re.compile(
    rf"\b(?P<negada>no\s+(?=me\b|(?:en\s+)?(?:cualquier|d[oó]nde)\b))?(?:"
    rf"{INDIFERENCIA}\s+(?:(?:el|la)\s+)?(?:d[oó]nde\s+sea|{TIPO_ZONA})|"
    rf"(?:(?:el|la)\s+)?{TIPO_ZONA}\s+{INDIFERENCIA}|"
    rf"(?:en\s+)?(?:d[oó]nde\s+sea|cualquier\s+{TIPO_ZONA})"
    r")\b", re.I,
)


def clave(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto.replace("’", "'").replace("'", " ")).split())


@lru_cache(maxsize=1)
def _barrios() -> tuple[tuple[str, str, str], ...]:
    """(clave del barrio, nombre, código postal) de los centros municipales de València."""
    if not CENTROS_CSV.is_file():
        return ()
    with CENTROS_CSV.open(encoding="utf-8", newline="") as f:
        filas = [(clave(r["nombre"]), r["nombre"], (r.get("codigo_postal") or "").strip())
                 for r in csv.DictReader(f)]
    # Primero los nombres más largos (Nou Benicalap antes que Benicalap).
    return tuple(sorted((f for f in filas if f[0]), key=lambda f: -len(f[0])))


@lru_cache(maxsize=1)
def _municipios() -> tuple[tuple[str, str], ...]:
    nombres = {VALENCIA, *CP_MUNICIPIOS.values(), *OTRAS_CIUDADES}
    alias = {clave(n): n for n in nombres}
    alias.update(CIUDADES)
    return tuple(sorted(alias.items(), key=lambda t: (-len(t[0]), t[0])))


def _codigo_postal(texto: str) -> str | None:
    """Un código postal español dictado como «46015», «46 015» o «4 6 0 1 5»."""
    # Whisper escribe «46.011», «46-011» o incluso «46-11» (se come el cero): en València,
    # «46» + dos cifras se lee como 460XX.
    m = re.search(r"(?<![\d.,-])46\s?[.,-]\s?(\d{2})(?![\d.,-]?\d)", texto)
    if m:
        return "460" + m[1]
    m = re.search(r"(?<!\d)((?:\d[\s.,-]?){4}\d)(?![\s.,-]?\d)", texto)
    if not m:
        return None
    cp = re.sub(r"[\s.,-]", "", m[1])
    return cp if 1 <= int(cp[:2]) <= 52 else None


def desde_codigo_postal(cp: str) -> dict[str, Any]:
    if cp in CP_VALENCIA:
        return {"municipio": VALENCIA, "codigo_postal": cp}
    if cp in CP_MUNICIPIOS:
        nombre = CP_MUNICIPIOS[cp]
        return {"municipio": CIUDADES.get(clave(nombre), nombre), "codigo_postal": cp}
    return {"codigo_postal": cp}


def interpretar(texto: str, *, en_peticion: bool = False) -> dict[str, Any] | None:
    """Devuelve {municipio, codigo_postal, barrio} con lo que se reconozca, o None.

    Con `en_peticion` (la frase pide una actividad) solo se aceptan lugares precedidos de
    «en», «cerca de» o «por», para no confundir el nombre de una actividad con un lugar.
    """
    n = clave(texto)
    if not n:
        return None
    cp = _codigo_postal(texto)
    if cp:
        return desde_codigo_postal(cp)
    previo = r"(?:\ben|\bcerca de|\bpor|\bzona de|\bbarrio de)\s+(?:el |la |los |las )?" if en_peticion else r"\b"
    for barrio_clave, barrio, cp_barrio in _barrios():
        if re.search(previo + re.escape(barrio_clave) + r"\b", n):
            resultado = {"municipio": VALENCIA, "barrio": barrio}
            if cp_barrio:
                resultado["codigo_postal"] = cp_barrio
            return resultado
    # Un municipio es inequívoco: en una petición también vale «el maratón de Valencia».
    previo_municipio = r"(?:\ben|\bcerca de|\bpor|\bde|\ba)\s+" if en_peticion else r"\b"
    for municipio_clave, municipio in _municipios():
        if re.search(previo_municipio + re.escape(municipio_clave) + r"\b", n):
            return {"municipio": municipio}
    return None


RELLENO = {"en", "el", "la", "los", "las", "de", "del", "cerca", "por", "zona", "barrio", "mejor", "pues",
           "entonces", "y", "vivo", "soy", "estoy", "busca", "buscalo", "buscala", "buscar", "mira",
           "prueba", "a", "ver", "por favor", "favor", "codigo", "postal", "ciudad", "municipio", "mi", "es",
           "vale", "ok", "si", "no", "con", "y", "pues", "bueno", "entonces", "que", "sea", "ahi", "quiero",
           "buscame", "puscame", "buscamelo", "busquese", "busqueme", "busque", "buscalo", "buscala",
           "intenta", "intentalo", "pruebalo", "allí", "alli", "aqui", "aquí"}


def aproximado(texto: str) -> dict[str, Any] | None:
    """Barrio o municipio mal transcrito («Benímarcab» → Benimaclet), si la frase no dice otra cosa."""
    import difflib
    resto = " ".join(p for p in clave(texto).split() if p not in RELLENO)
    if len(resto) < 5 or len(resto.split()) > 3:
        return None
    candidatos = [(b, {"municipio": VALENCIA, "barrio": n, **({"codigo_postal": cp} if cp else {})})
                  for b, n, cp in _barrios()] + [(m, {"municipio": n}) for m, n in _municipios()]
    notas = sorted(((difflib.SequenceMatcher(None, resto, c).ratio(), r) for c, r in candidatos),
                   key=lambda t: -t[0])
    # Parecido claro y sin empate con el segundo, para no adivinar entre dos barrios.
    if notas and notas[0][0] >= .7 and (len(notas) < 2 or notas[0][0] - notas[1][0] >= .05):
        return notas[0][1]
    return None


def solo_lugar(texto: str) -> dict[str, Any] | None:
    """Lugar, si la frase no dice nada más («en Valencia», «mejor en Benimaclet», «46020»)."""
    lugar = interpretar(texto)
    if not lugar:
        return aproximado(texto)
    resto = clave(texto)
    municipio = lugar.get("municipio")
    nombres = [lugar.get("barrio"), municipio, lugar.get("codigo_postal")]
    nombres.extend(alias for alias, nombre in _municipios() if nombre == municipio)
    for nombre in nombres:
        if nombre:
            resto = re.sub(r"\b" + re.escape(clave(nombre)) + r"\b", " ", resto)
    resto = re.sub(r"\d", " ", resto)
    return lugar if all(p in RELLENO for p in resto.split()) else None


TRAMITES = re.compile(r"\b(dni|nie|pasaporte|empadronamiento|empadronarme|padron|certificado|cita previa|"
                      r"seguridad social|tramite|tramites|renovar|carnet|licencia|ayuda|subvencion)\b")


def es_tramite(texto: str) -> bool:
    """Los trámites no dependen del barrio: no se pregunta la ubicación."""
    return bool(TRAMITES.search(clave(texto)))


def separar_zona_libre(texto: str) -> tuple[str, bool]:
    """Separa la renuncia a elegir zona sin perder la actividad ni sus demás condiciones."""
    partes = []
    inicio = 0
    for marca in ZONA_LIBRE.finditer(texto):
        if marca["negada"]:
            continue
        anterior = texto[inicio:marca.start()].strip(" ,.;:\t\n")
        anterior = re.sub(r"\b(?:y|pero)\s*$", "", anterior, flags=re.I).strip()
        if anterior:
            partes.append(anterior)
        inicio = marca.end()
    if not inicio:
        return texto, False
    resto = texto[inicio:].strip(" ,.;:\t\n")
    resto = re.sub(r"^(?:y|pero)\s+", "", resto, flags=re.I)
    if resto:
        partes.append(resto)
    return " ".join(partes), True


def sin_preferencia(texto: str) -> bool:
    resto, libre = separar_zona_libre(texto)
    return clave(texto) in SIN_PREFERENCIA or (libre and not resto)


def describir(ubicacion: dict[str, Any]) -> str:
    """Texto breve para la voz: «Benimaclet (València)», «46015», «Paterna»."""
    if ubicacion.get("barrio"):
        return f"{ubicacion['barrio']} ({ubicacion.get('municipio', VALENCIA)})"
    if ubicacion.get("codigo_postal") and ubicacion.get("municipio"):
        return f"el {ubicacion['codigo_postal']} ({ubicacion['municipio']})"
    if ubicacion.get("codigo_postal"):
        return f"el código postal {ubicacion['codigo_postal']}"
    return ubicacion.get("municipio", "")
