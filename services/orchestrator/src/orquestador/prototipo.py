"""Composición de los componentes reales de la primera demo por texto."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .adaptadores import (Calibracion, ClasificadorBETO, LocalizadorCatalogo, LocalizadorCompuesto,
                          LocalizadorWeb, RecomendadorCompuesto, RecomendadorE5, RecomendadorWeb)
from .gestor import Orquestador


def fecha_valencia():
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


def crear_orquestador_prototipo(checkpoint: Path, catalogo: Path, calibracion: Calibracion,
                                dispositivo_beto: str = "cpu", *,
                                modelo_e5_local: Path | None = None,
                                web: bool = True, preguntar_ubicacion: bool = False,
                                reloj=fecha_valencia, interprete=None) -> Orquestador:
    from extractor import Extractor

    recomendador = RecomendadorE5.desde_catalogo(catalogo, calibracion, reloj=reloj,
                                                 modelo_e5_local=modelo_e5_local)
    localizador = LocalizadorCatalogo()
    if web:  # vía principal: búsqueda en internet; el catálogo queda como respaldo
        recomendador = RecomendadorCompuesto(RecomendadorWeb(), recomendador)
        localizador = LocalizadorCompuesto(LocalizadorWeb(), localizador)
    return Orquestador(
        ClasificadorBETO(checkpoint, dispositivo_beto), recomendador,
        extractor=Extractor(), localizador=localizador, reloj=reloj, recoger_datos=True,
        preguntar_ubicacion=preguntar_ubicacion, interprete=interprete,
    )
