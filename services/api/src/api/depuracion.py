"""Registro opcional (--depurar) de lo que oye y decide el sistema.

Escribe en el log las transcripciones y las predicciones de BETO, es decir, lo que dice
el usuario. Por eso está desactivado por defecto y no se debe usar con datos reales de terceros.
"""

import logging

logger = logging.getLogger("api.depuracion")


class ClasificadorRegistrado:
    """Envuelve un clasificador y registra cada predicción con su contexto."""

    def __init__(self, clasificador):
        self.clasificador = clasificador

    def clasificar(self, texto: str, contexto: str):
        p = self.clasificador.clasificar(texto, contexto)
        logger.info("BETO %s %.2f | texto=%r | contexto=%r", p.intencion, p.confianza, texto, contexto[:70])
        return p


def transcriptor_registrado(transcriptor):
    def transcribir(audio: bytes) -> str:
        texto = transcriptor(audio)
        logger.info("STT %r (%d bytes de audio)", texto, len(audio))
        return texto

    return transcribir
