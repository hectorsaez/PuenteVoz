"""interprete: frase del usuario (salida del STT) → intención y, si quiere inscribirse, página de inscripción."""
from .interprete import clasificador_por_defecto, interpretar

__all__ = ["interpretar", "clasificador_por_defecto"]
