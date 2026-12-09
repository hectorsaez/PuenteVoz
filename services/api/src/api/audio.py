"""Adaptador entre los bytes de audio recibidos y un STT."""

from typing import Callable


def transcriptor_de_stt(stt, leer_audio: Callable[[bytes], tuple]) -> Callable[[bytes], str]:
    """Devuelve `bytes de WAV → texto`. Un audio ilegible se notifica como ValueError (→ HTTP 422)."""

    def transcribir(audio: bytes) -> str:
        try:
            muestras, frecuencia = leer_audio(audio)
        except Exception as e:  # soundfile/scipy lanzan tipos distintos según el formato
            raise ValueError("formato de audio no reconocido; se espera un WAV") from e
        return stt.transcribir(muestras, frecuencia)

    return transcribir
