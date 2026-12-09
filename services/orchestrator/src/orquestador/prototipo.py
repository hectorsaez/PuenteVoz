"""Composición de los componentes reales de la primera demo por texto."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .adaptadores import Calibracion, ClasificadorBETO, LocalizadorCatalogo, RecomendadorE5
from .gestor import Orquestador


def fecha_valencia():
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


def crear_orquestador_prototipo(checkpoint: Path, catalogo: Path, calibracion: Calibracion,
                                dispositivo_beto: str = "cpu", *,
                                modelo_e5_local: Path | None = None) -> Orquestador:
    from extractor import Extractor

    return Orquestador(
        ClasificadorBETO(checkpoint, dispositivo_beto),
        RecomendadorE5.desde_catalogo(catalogo, calibracion, reloj=fecha_valencia,
                                      modelo_e5_local=modelo_e5_local),
        extractor=Extractor(), localizador=LocalizadorCatalogo(), reloj=fecha_valencia,
    )
