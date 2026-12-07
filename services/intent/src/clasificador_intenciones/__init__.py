"""clasificador_intenciones: detecta si lo que dice el usuario es `signup`, `recommend` u `otro`."""
from .datos import EJEMPLOS, INTENCIONES, ejemplos
from .modelo import ClasificadorIntenciones, Evaluacion, Prediccion, evaluar, normalizar

__all__ = ["ClasificadorIntenciones", "Prediccion", "Evaluacion", "evaluar", "normalizar",
           "EJEMPLOS", "INTENCIONES", "ejemplos"]
