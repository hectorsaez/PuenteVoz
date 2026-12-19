"""Catálogo de pruebas con museos: el de partida + catalogo_museos.json + los eventos de prueba del clon.

    PYTHONPATH=services/intent/src uv run --offline --no-sync python scripts/catalogo_eventos_museos.py <catalogo-base.json> <salida.json> [--sin-eventos]

Lo usa scripts/servidor_android.sh con PUENTEVOZ_CLON_MUSEOS=1. Los eventos de prueba son inventados: nunca
en modo privado ni en producción. Con PUENTEVOZ_MUSEOS_REAL=1 (web real) va con --sin-eventos: solo los museos
de verdad, porque los eventos inventados no existen en la web real.
"""
import json
import sys
from pathlib import Path

from resolver_pagina.clon_museos import fichas_eventos_prueba

MUSEOS = Path(__file__).resolve().parents[1] / "datasets/actividades/catalogo_museos.json"


def main(base: str, salida: str, *opciones: str):
    fichas = json.loads(Path(base).read_text(encoding="utf-8"))
    fichas += json.loads(MUSEOS.read_text(encoding="utf-8"))
    if "--sin-eventos" not in opciones:
        fichas += fichas_eventos_prueba()
    Path(salida).write_text(json.dumps(fichas, ensure_ascii=False), encoding="utf-8")
    print(f"Catálogo con museos: {len(fichas)} fichas.")


if __name__ == "__main__":
    main(*sys.argv[1:])
