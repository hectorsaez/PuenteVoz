"""Cercanía entre barrios de València sin coordenadas: un mapa de vecindad entre los centros.

datasets/actividades/barrios_vecinos.csv dice qué barrios lindan (hecho a mano a partir de la
geografía de los distritos; aproximado y revisable). La distancia es el número de barrios que
hay que cruzar: 0 el mismo, 1 un vecino, 2 el vecino de un vecino. Hasta 2 se considera «cerca».
Si no se conoce el barrio del usuario ni el del centro, se usa el código postal como antes.
"""

from __future__ import annotations

from collections import deque
import csv
from functools import lru_cache
from pathlib import Path
from typing import Any

from .ubicacion import CENTROS_CSV, clave

VECINOS_CSV = Path(__file__).resolve().parents[4] / "datasets" / "actividades" / "barrios_vecinos.csv"
CERCA = 2  # barrios de distancia que se consideran cerca
LEJOS = 99


@lru_cache(maxsize=1)
def grafo() -> dict[str, set[str]]:
    vecinos: dict[str, set[str]] = {}
    if VECINOS_CSV.is_file():
        with VECINOS_CSV.open(encoding="utf-8", newline="") as f:
            for fila in csv.DictReader(f):
                a, b = clave(fila["barrio_a"]), clave(fila["barrio_b"])
                vecinos.setdefault(a, set()).add(b)
                vecinos.setdefault(b, set()).add(a)
    return vecinos


@lru_cache(maxsize=1)
def barrios_por_cp() -> dict[str, set[str]]:
    por_cp: dict[str, set[str]] = {}
    if CENTROS_CSV.is_file():
        with CENTROS_CSV.open(encoding="utf-8", newline="") as f:
            for fila in csv.DictReader(f):
                if fila.get("codigo_postal"):
                    por_cp.setdefault(fila["codigo_postal"].strip(), set()).add(clave(fila["nombre"]))
    return por_cp


@lru_cache(maxsize=4096)
def saltos(origen: str, destino: str) -> int:
    """Barrios de distancia entre dos barrios (LEJOS si no están en el mapa o no se conectan)."""
    a, b = clave(origen), clave(destino)
    if a == b:
        return 0
    g = grafo()
    if a not in g or b not in g:
        return LEJOS
    vistos, cola = {a}, deque([(a, 0)])
    while cola:
        nodo, d = cola.popleft()
        for v in g[nodo]:
            if v == b:
                return d + 1
            if v not in vistos:
                vistos.add(v)
                cola.append((v, d + 1))
    return LEJOS


def origenes(ubicacion: dict[str, Any]) -> set[str]:
    """Barrios desde los que medir: el barrio dicho o los barrios de su código postal."""
    if ubicacion.get("barrio"):
        return {clave(ubicacion["barrio"])}
    return set(barrios_por_cp().get(str(ubicacion.get("codigo_postal") or ""), ()))


def distancia(actividad: dict[str, Any], ubicacion: dict[str, Any]) -> tuple[int, int]:
    """(barrios de distancia, diferencia de código postal) para ordenar de más a menos cerca."""
    cp = str(ubicacion.get("codigo_postal") or "")
    propio = str(actividad.get("codigo_postal") or "")
    dif_cp = abs(int(propio) - int(cp)) if propio.isdigit() and cp.isdigit() else LEJOS
    desde = origenes(ubicacion)
    if not desde:
        return (0 if not cp else (0 if propio == cp else LEJOS), dif_cp if cp else 0)
    centro = actividad.get("centro_nombre") or ""
    return (min(saltos(o, centro) for o in desde), dif_cp)
