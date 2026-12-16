"""Nomenclátor municipal compartido por la extracción y el recomendador."""

import json
import re
import unicodedata
from pathlib import Path


def normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                   if not unicodedata.combining(c))


def clave(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", normalizar(texto)).split())

CIUDADES = {
    "valencia": "València", "madrid": "Madrid", "alicante": "Alicante", "castellon": "Castellón",
    "barcelona": "Barcelona", "torrent": "Torrent", "gandia": "Gandía",
    "alboraya": "Alboraia", "alboraia": "Alboraia",
    "xirivella": "Xirivella", "chirivella": "Xirivella",
    "quart de poblet": "Quart de Poblet", "cuart de poblet": "Quart de Poblet",
    "manises": "Manises", "burjassot": "Burjassot", "burjasot": "Burjassot",
}


def _nombres(registro):
    for nombre in (registro["nombre"], *registro.get("alias", ())):
        identificador = clave(nombre)
        yield identificador
        sin_articulo = re.sub(r"^(?:el|la|los|las|els|les|l) ", "", identificador)
        if sin_articulo != identificador:
            yield sin_articulo


_ruta = Path(__file__).resolve().parents[3] / "datasets" / "actividades" / "zonas_valencia.json"
_distritos = json.loads(_ruta.read_text(encoding="utf-8"))["distritos"]
_barrios = [barrio for distrito in _distritos for barrio in distrito["barrios"]]
BARRIOS_POR_ALIAS = {alias: barrio["nombre"] for barrio in _barrios for alias in _nombres(barrio)}
DISTRITOS_POR_ALIAS = {alias: distrito["nombre"] for distrito in _distritos for alias in _nombres(distrito)}
DISTRITOS_POR_BARRIO = {barrio["nombre"]: distrito["nombre"]
                      for distrito in _distritos for barrio in distrito["barrios"]}
DISTRITOS_POR_CODIGO = {str(distrito["id"]): distrito["nombre"] for distrito in _distritos}

_nombres_por_longitud = sorted(BARRIOS_POR_ALIAS.keys() | DISTRITOS_POR_ALIAS.keys(), key=lambda s: (-len(s), s))
TOPONIMOS = re.compile(r"(?=\b(" + "|".join(re.escape(n) for n in _nombres_por_longitud) + r")\b)")


def barrio_oficial(nombre: str) -> str | None:
    return BARRIOS_POR_ALIAS.get(clave(nombre))


def distrito_oficial(nombre: str) -> str | None:
    return DISTRITOS_POR_ALIAS.get(clave(nombre))
