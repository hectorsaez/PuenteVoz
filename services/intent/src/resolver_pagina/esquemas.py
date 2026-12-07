"""Modelos de datos del flujo (también son los esquemas JSON que se piden al LLM)."""
from typing import Literal

from pydantic import BaseModel, Field


class Entidad(BaseModel):
    evento: str = Field(description="Nombre o tema del evento, sin verbos de inscripción")
    fecha: str | None = Field(description="Fecha ISO YYYY-MM-DD si se puede deducir, si no null")
    ciudad: str | None = Field(description="Ciudad si se menciona, si no null")
    tipo: Literal["con_entradas", "actividad_municipal"] = Field(description=(
        "con_entradas: conciertos, carreras, congresos, espectáculos (se compra entrada o dorsal). "
        "actividad_municipal: cursos, talleres o deporte de ayuntamientos y servicios públicos, "
        "p. ej. actividades para mayores, polideportivos, escuelas municipales"))


class Eleccion(BaseModel):
    indice: int | None = Field(description="Índice (0-based) del resultado elegido, o null si ninguno sirve")
    confianza: float = Field(description="0 a 1")
    motivo: str


class Plazo(BaseModel):
    estado: Literal["abierto", "cerrado", "desconocido"] = Field(description=(
        "cerrado SOLO si la página indica que el plazo o la venta de este evento ya terminó y no queda ninguna "
        "otra convocatoria abierta; abierto si indica que se puede inscribir ahora; si hay duda, desconocido"))
    hasta: str | None = Field(description="Fecha ISO YYYY-MM-DD de fin de plazo si aparece, si no null")
    motivo: str
