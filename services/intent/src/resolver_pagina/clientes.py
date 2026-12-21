"""Clientes del buscador web y de los modelos que interpretan sus resultados."""
from __future__ import annotations

import os
import re
import time
from functools import cache
from typing import TYPE_CHECKING

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

if TYPE_CHECKING:
    import anthropic
    from tavily import TavilyClient

MODELO = "claude-haiku-5-5"
MODELO_GEMINI = "gemini-3.1-flash-lite"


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
    load_dotenv()
    proveedor = os.getenv("PUENTEVOZ_LLM_WEB", "claude").strip().lower()
    if proveedor == "gemini":
        return _llamar_gemini(system, user, modelo_pydantic)
    if proveedor != "claude":
        raise ValueError("PUENTEVOZ_LLM_WEB debe ser claude o gemini.")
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


def _llamar_gemini(system: str, user: str, modelo_pydantic: type[BaseModel]):
    clave = _clave("GEMINI_API_KEY")
    modelo = os.getenv("PUENTEVOZ_MODELO_GEMINI", MODELO_GEMINI).strip()
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]+", modelo):
        raise ValueError("PUENTEVOZ_MODELO_GEMINI debe ser un identificador de modelo Gemini.")
    for intento in range(3):  # Gemini da 503 en picos de demanda (visto el 21/12/2026): se reintenta un poco
        respuesta = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
            headers={"x-goog-api-key": clave},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "maxOutputTokens": 1024,
                    "responseMimeType": "application/json",
                    "responseJsonSchema": {**modelo_pydantic.model_json_schema(), "additionalProperties": False},
                },
            },
            timeout=httpx.Timeout(15.0, connect=5.0, read=30.0),
        )
        if respuesta.status_code not in (429, 503) or intento == 2:
            break
        time.sleep(1.0 + intento)
    respuesta.raise_for_status()
    candidatos = respuesta.json().get("candidates") or []
    candidato = candidatos[0] if candidatos else {}
    if candidato.get("finishReason") != "STOP":
        raise RuntimeError(f"Gemini no terminó la respuesta: {candidato.get('finishReason') or 'sin candidato'}.")
    partes = candidato.get("content", {}).get("parts", [])
    texto = "".join(parte.get("text", "") for parte in partes if not parte.get("thought"))
    return modelo_pydantic.model_validate_json(texto)
