"""Compara una intervención con referencias de significado en el espacio de E5."""

import numpy as np


class ClasificadorSemantico:
    def __init__(self, codificar, referencias, salidas, *, umbral: float, margen: float, vecinos: int = 1):
        ejemplos = [(clase, texto) for clase, frases in referencias.items() for texto in frases]
        self.etiquetas = np.asarray([clase for clase, _ in ejemplos])
        self.clases = tuple(referencias)
        self.salidas = frozenset(salidas)
        self.umbral = umbral
        self.margen = margen
        self.vecinos = vecinos
        self.codificar = codificar
        self.vectores = codificar([f"query: {texto}" for _, texto in ejemplos], normalize_embeddings=True)

    def interpretar(self, texto: str) -> str | None:
        vector = self.codificar([f"query: {texto.strip()}"], normalize_embeddings=True)[0]
        similitudes = self.vectores @ vector
        if not np.isfinite(similitudes).all():
            return None
        mejores = sorted(((float(np.sort(similitudes[self.etiquetas == clase])[-self.vecinos:].mean()), clase)
                          for clase in self.clases), reverse=True)
        puntuacion, clase = mejores[0]
        if clase in self.salidas and puntuacion >= self.umbral and puntuacion - mejores[1][0] >= self.margen:
            return clase
        return None
