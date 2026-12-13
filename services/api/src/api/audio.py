"""Adaptador entre los bytes de audio recibidos y un STT."""

import logging
from time import perf_counter
from typing import Callable

logger = logging.getLogger(__name__)


def transcriptor_de_stt(stt, leer_audio: Callable[[bytes], tuple], *, medir: bool = False) -> Callable[[bytes], str]:
    """Devuelve `bytes de WAV → texto`. Un audio ilegible se notifica como ValueError (→ HTTP 422)."""

    def transcribir(audio: bytes) -> str:
        try:
            muestras, frecuencia = leer_audio(audio)
        except Exception as e:  # soundfile/scipy lanzan tipos distintos según el formato
            raise ValueError("formato de audio no reconocido; se espera un WAV") from e
        if not medir:
            return stt.transcribir(muestras, frecuencia)
        inicio = perf_counter()
        texto = stt.transcribir(muestras, frecuencia)
        logger.info("STT %.0f ms", (perf_counter() - inicio) * 1000)
        return texto

    return transcribir
