"""Registro opcional (--depurar) de lo que oye y decide el sistema.

Escribe en el log las transcripciones y las predicciones de BETO, es decir, lo que dice
el usuario. Por eso está desactivado por defecto y no se debe usar con datos reales de terceros.
"""

import logging
from contextvars import ContextVar

logger = logging.getLogger("api.depuracion")

# La API lo activa en los turnos en que el usuario dicta datos personales (DNI, teléfono…):
# entonces el registro no escribe ni la transcripción ni el texto, solo la intención y la confianza.
sensible: ContextVar[bool] = ContextVar("sensible", default=False)


class ClasificadorRegistrado:
    """Envuelve un clasificador y registra cada predicción con su contexto."""

    def __init__(self, clasificador):
        self.clasificador = clasificador

    def clasificar_apertura(self, texto: str, contexto: str):
        clasificar = getattr(self.clasificador, "clasificar_apertura", None)
        pred = clasificar(texto, contexto) if clasificar else None
        if pred is not None:
            logger.info("BETO %s %.2f", pred.intencion, pred.confianza)
        return pred

    def clasificar_contextual(self, texto: str, contexto: str, *, municipal=False, revisar_ambiguedad=False):
        clasificar = getattr(self.clasificador, "clasificar_contextual", None)
        if clasificar:
            pred = clasificar(texto, contexto, municipal=municipal, revisar_ambiguedad=revisar_ambiguedad)
            return self._registrar(pred, texto, contexto)
        pred = self.clasificar_apertura(texto, contexto) if municipal else None
        return pred if pred is not None else self.clasificar(texto, contexto)

    def clasificar_lectura(self, texto: str):
        leer = getattr(self.clasificador, "clasificar_lectura", None)
        p = leer(texto) if leer else None
        return self._registrar(p, texto, "Campos del formulario") if p is not None else None

    def clasificar(self, texto: str, contexto: str):
        return self._registrar(self.clasificador.clasificar(texto, contexto), texto, contexto)

    def _registrar(self, p, texto: str, contexto: str):
        if sensible.get():
            logger.info("BETO %s %.2f | (datos personales: texto oculto)", p.intencion, p.confianza)
        else:
            logger.info("BETO %s %.2f | texto=%r | contexto=%r", p.intencion, p.confianza, texto, contexto[:70])
        return p


def transcriptor_registrado(transcriptor):
    def transcribir(audio: bytes) -> str:
        texto = transcriptor(audio)
        if sensible.get():
            logger.info("STT (datos personales: texto oculto) (%d bytes de audio)", len(audio))
        else:
            logger.info("STT %r (%d bytes de audio)", texto, len(audio))
        return texto

    return transcribir
