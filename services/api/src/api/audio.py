"""Adaptador entre los bytes de audio recibidos y un STT."""

from contextvars import ContextVar
from datetime import datetime
import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Callable

logger = logging.getLogger(__name__)
guardar_audio_pruebas: ContextVar[bool] = ContextVar("guardar_audio_pruebas", default=True)


def transcriptor_de_stt(stt, leer_audio: Callable[[bytes], tuple], *, medir: bool = False,
                        guardar: Path | None = None) -> Callable[[bytes], str]:
    """Devuelve `bytes de WAV → texto`. Un audio ilegible se notifica como ValueError (→ HTTP 422).

    `guardar`: carpeta donde dejar el WAV de cada turno y su transcripción (solo en modo pruebas y
    con permiso de quien habla; nunca en modo privado). Sirve para repetir las comparativas de STT.
    """
    if guardar is not None:
        guardar.mkdir(parents=True, exist_ok=True)

    def transcribir(audio: bytes) -> str:
        try:
            muestras, frecuencia = leer_audio(audio)
        except Exception as e:  # soundfile/scipy lanzan tipos distintos según el formato
            raise ValueError("formato de audio no reconocido; se espera un WAV") from e
        inicio = perf_counter()
        texto = stt.transcribir(muestras, frecuencia)
        ms = (perf_counter() - inicio) * 1000
        if medir:
            logger.info("STT %.0f ms", ms)
        if guardar is not None and guardar_audio_pruebas.get():
            nombre = f"{datetime.now():%H%M%S_%f}.wav"
            (guardar / nombre).write_bytes(audio)
            crudo = getattr(getattr(stt, "modelo", None), "ultimo_crudo", None)
            with (guardar / "turnos.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"audio": nombre, "texto": texto, "whisper_crudo": crudo,
                                    "stt": getattr(stt, "nombre", None), "ms": round(ms)},
                                   ensure_ascii=False) + "\n")
        return texto

    return transcribir
