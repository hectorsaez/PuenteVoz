"""Cines ABC: lectura de la cartelera (API de su web) y de las sesiones (página de la película). Sin red."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import httpx
import pytest

from resolver_pagina import cines_abc as c

PAGINA = (Path(__file__).parent / "datos/reservaentradas_sesiones.html").read_text(encoding="utf-8")
URL = "https://www.reservaentradas.com/sesiones/valencia/abcpark/ahora-los-suegros-son-ellos/3604/"
HOY = date(2026, 12, 21)
BASE = "https://www.reservaentradas.com/entrada/valencia/abcpark/ahora-los-suegros-son-ellos"


def test_sesiones_de_la_pagina_real():
    sesiones = c.sesiones_en_pagina(PAGINA, HOY)
    assert [(s.id, s.fecha, s.hora, s.sala, s.libres, s.aforo) for s in sesiones] == [
        ("101239", date(2026, 12, 21), "18:00", "C1", 71, 78),
        ("101298", date(2026, 12, 22), "18:15", "D3", 93, 100),
        ("101355", date(2026, 12, 24), "18:05", "D2", 100, 100),
        ("101101", date(2026, 12, 25), "18:00", "C1", 68, 78),
    ]
    assert sesiones[0].url_butacas == f"{BASE}/101239/?step=2" and sesiones[0].formato == "DIGITAL"


def test_la_analitica_da_las_mismas_sesiones():
    pagina = c.sesiones_en_pagina(PAGINA, HOY)
    analitica = c.sesiones_en_analitica(PAGINA, URL)
    assert sorted((s.id, s.fecha, s.hora, s.url_butacas) for s in pagina) == \
        sorted((s.id, s.fecha, s.hora, s.url_butacas) for s in analitica)


def cliente(respuestas):
    def manejar(peticion):
        cuerpo = respuestas.get(str(peticion.url))
        if cuerpo is None:
            return httpx.Response(503)
        return httpx.Response(200, json=cuerpo) if isinstance(cuerpo, dict) else httpx.Response(200, text=cuerpo)
    return httpx.Client(transport=httpx.MockTransport(manejar))


def test_sesiones_ya_empezadas_no_se_ofrecen():
    sesiones = c.sesiones_de_pelicula(URL, datetime(2026, 12, 21, 18, 0), cliente({URL: PAGINA}))
    assert [s.id for s in sesiones] == ["101298", "101355", "101101"]


def test_solo_paginas_de_reservaentradas():
    with pytest.raises(ValueError):
        c.sesiones_de_pelicula("https://ejemplo.com/sesiones/valencia/abcpark/x/1/")


API_PARK = {"Nombre": "ABC PARK", "Localidad": "Valencia", "Eventos": [
    {"Id": 3604, "Titulo": "AHORA LOS SUEGROS SON ELLOS", "url_de_compra": URL},
    {"Id": 9, "Titulo": "DUNE: PARTE TRES", "url_de_compra":
        "https://www.reservaentradas.com/sesiones/valencia/abcpark/dune-parte-tres/9/"},
    {"Id": 10, "Titulo": "SIN ENLACE", "url_de_compra": "https://otra.web/compra"},
]}


def test_cartelera_por_cine_y_cine_caido():
    url_park = "https://abcpark.reservaentradas.com/abcpark/index?recinto=2&key=apirswebapp"
    cartelera = c.CarteleraABC(cliente=cliente({url_park: API_PARK}))
    peliculas = cartelera.peliculas({"abcpark", "abcelsaler"})  # el Saler no responde: se salta
    assert [(p.titulo, p.cine, p.subdominio) for p in peliculas] == [
        ("Ahora los suegros son ellos", "ABC Park", "abcpark"), ("Dune: Parte tres", "ABC Park", "abcpark")]
    with pytest.raises(ConnectionError):
        cartelera.peliculas({"abcelsaler"})


def test_cache_de_sesiones():
    pedidas = []

    def manejar(peticion):
        pedidas.append(str(peticion.url))
        return httpx.Response(200, text=PAGINA)
    cartelera = c.CarteleraABC(cliente=httpx.Client(transport=httpx.MockTransport(manejar)),
                               ahora=lambda: datetime(2026, 12, 21, 12, 0))
    p = c.Pelicula("Ahora los suegros son ellos", "ABC Park", "abcpark", "Valencia", URL)
    assert len(cartelera.sesiones(p)) == 4 and len(cartelera.sesiones(p)) == 4 and pedidas == [URL]
