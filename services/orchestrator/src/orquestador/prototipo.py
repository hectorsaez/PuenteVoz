"""Composición de los componentes reales de la primera demo por texto."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from .adaptadores import (Calibracion, ClasificadorBETO, LocalizadorCatalogo, LocalizadorCompuesto,
                          LocalizadorWeb, RecomendadorCompuesto, RecomendadorE5, RecomendadorWeb)
from .dictado import ExtractorDictado
from .gestor import Orquestador

FUENTES_CANDIDATAS = Path(__file__).resolve().parents[4] / "datasets/actividades/fuentes_candidatas.json"


def dominios_seleccionados(ruta: Path = FUENTES_CANDIDATAS) -> frozenset[str]:
    fuentes = json.loads(ruta.read_text(encoding="utf-8"))
    urls = (urlparse(fuente["url"]) for fuente in fuentes
            if fuente.get("estado_revision_equipo") == "seleccionada_prototipo")
    return frozenset(url.hostname for url in urls if url.scheme == "https" and url.hostname)


def fecha_valencia():
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


def crear_orquestador_prototipo(checkpoint: Path, catalogo: Path, calibracion: Calibracion,
                                dispositivo_beto: str = "cpu", *,
                                modelo_e5_local: Path | None = None,
                                web: bool = True, preguntar_ubicacion: bool = False,
                                reloj=fecha_valencia, interprete=None) -> Orquestador:
    from .detalles_actividad import InterpretadorDetalles

    recomendador = RecomendadorE5.desde_catalogo(catalogo, calibracion, reloj=reloj,
                                                 modelo_e5_local=modelo_e5_local)
    detalles = InterpretadorDetalles(recomendador.motor.modelo.encode)
    localizador = LocalizadorCatalogo()
    if web:
        recomendador = RecomendadorCompuesto(
            recomendador, RecomendadorWeb(dominios_preferidos=dominios_seleccionados()))
        localizador = LocalizadorCompuesto(LocalizadorWeb(), localizador)
    return Orquestador(
        ClasificadorBETO(checkpoint, dispositivo_beto), recomendador,
        extractor=ExtractorDictado(), localizador=localizador, reloj=reloj, recoger_datos=True,
        preguntar_ubicacion=preguntar_ubicacion, interprete=interprete,
        interpretar_detalle=detalles.interpretar,
    )
