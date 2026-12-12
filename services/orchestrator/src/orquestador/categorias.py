"""Reconoce elecciones de categoría por similitud semántica con E5."""

from __future__ import annotations

from .clasificacion_semantica import ClasificadorSemantico


REFERENCIAS = {
    "cultura": (
        "Ocio y entretenimiento cultural",
        "Una actividad de arte, espectáculos o patrimonio",
        "Un plan para disfrutar de la cultura, el arte o una exposición",
        "Ver algún espectáculo, cualquiera que esté programado",
        "Algo artístico o cultural para pasar el rato",
    ),
    "deporte": (
        "Deporte y actividad física",
        "Una actividad deportiva para moverme",
        "Hacer un poco de ejercicio físico",
        "Una actividad que me ayude a mantenerme en forma",
    ),
    "taller": (
        "Un curso o un taller para aprender",
        "Un taller para hacer manualidades",
        "Una actividad práctica para aprender haciendo",
        "Hacer o crear algo con mis propias manos",
        "Algún taller para aprender algo nuevo o pasar el rato",
    ),
    "actividad_concreta": (
        "Quiero ir a ver una película",
        "Quiero hacer yoga",
        "Me gustaría apuntarme a clases de guitarra",
        "Busco el circo",
        "Quiero jugar al pádel",
        "Quiero ir al teatro",
        "Busco un taller de fotografía",
        "Me interesa el taller de lectura",
        "Vamos a hacer una visita al museo",
        "Quiero hacer pintura al óleo",
        "Quiero ir al concierto de la banda municipal",
    ),
    "otra_respuesta": (
        "No sé qué hacer",
        "Me da igual el tipo de actividad",
        "Solo si es gratis",
        "Mejor en otro barrio",
        "¿Dónde es?",
        "Por la tarde",
        "Quiero renovar el DNI",
        "¿Me lo puedes repetir?",
        "¿Qué diferencia hay?",
        "Gracias por explicármelo",
        "¿Hay que inscribirse?",
        "No quiero ninguna actividad",
    ),
}
CATEGORIAS_PUBLICAS = frozenset({"cultura", "deporte", "taller"})
UMBRAL = .88
MARGEN = .006


class InterpretadorCategorias(ClasificadorSemantico):
    """Compara la respuesta con categorías, peticiones concretas y otros turnos."""

    def __init__(self, codificar):
        super().__init__(codificar, REFERENCIAS, CATEGORIAS_PUBLICAS, umbral=UMBRAL, margen=MARGEN)
