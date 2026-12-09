"""Clientes de Anthropic y Tavily. Se crean la primera vez que se usan, no al importar el módulo."""
from __future__ import annotations

import os
from functools import cache
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from pydantic import BaseModel

if TYPE_CHECKING:
    import anthropic
    from tavily import TavilyClient

MODELO = "claude-haiku-5-5"


class FaltaClave(RuntimeError):
    pass


def _clave(nombre: str) -> str:
    load_dotenv()  # busca .env subiendo desde este fichero hasta la raíz del repo
    valor = os.getenv(nombre)
    if not valor:
        raise FaltaClave(f"Falta {nombre}: defínela en el .env de la raíz o en el entorno")
    return valor


@cache
def claude() -> anthropic.Anthropic:
    import anthropic
    return anthropic.Anthropic(api_key=_clave("ANTHROPIC_API_KEY"))


@cache
def tavily() -> TavilyClient:
    from tavily import TavilyClient
    return TavilyClient(api_key=_clave("TAVILY_API_KEY"))


def llamar_json(system: str, user: str, modelo_pydantic: type[BaseModel]):
    # Haiku 5.5: sin temperature ni tool_choice forzado; salida JSON por output_config.
    r = claude().messages.create(
        model=MODELO, max_tokens=1024, system=system,
        output_config={"effort": "low", "format": {"type": "json_schema",
                       "schema": {**modelo_pydantic.model_json_schema(), "additionalProperties": False}}},
        messages=[{"role": "user", "content": user}],
    )
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason inesperado: {r.stop_reason}")
    texto = next(b.text for b in r.content if b.type == "text")
    return modelo_pydantic.model_validate_json(texto)
