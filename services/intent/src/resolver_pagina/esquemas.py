"""Modelos de datos del flujo (también son los esquemas JSON que se piden al LLM)."""
from typing import Literal

from pydantic import BaseModel, Field


class Entidad(BaseModel):
    evento: str = Field(description="Nombre o tema del evento o trámite, sin verbos como inscribirse o solicitar")
    fecha: str | None = Field(description="Fecha ISO YYYY-MM-DD si se puede deducir, si no null")
    ciudad: str | None = Field(description="Ciudad si se menciona, si no null")
    tipo: Literal["con_entradas", "actividad_municipal", "tramite_administrativo"] = Field(description=(
        "con_entradas: conciertos, carreras, congresos, espectáculos (se compra entrada o dorsal). "
        "actividad_municipal: cursos, talleres o deporte de ayuntamientos y servicios públicos, "
        "p. ej. actividades para mayores, polideportivos, escuelas municipales. "
        "tramite_administrativo: gestiones con la administración (renovar el DNI o el pasaporte, "
        "cita previa, empadronamiento, certificados, tasas, licencias)"))
    organismo: str | None = Field(default=None, description=(
        "Solo en trámites administrativos: organismo español competente, p. ej. 'Policía Nacional' "
        "(DNI, pasaporte, NIE), 'Ayuntamiento' (padrón), 'Seguridad Social', 'Agencia Tributaria', "
        "'Dirección General de Tráfico'. Si no se sabe, null"))


class Eleccion(BaseModel):
    indice: int | None = Field(description="Índice (0-based) del resultado elegido, o null si ninguno sirve")
    confianza: float = Field(description="0 a 1")
    motivo: str
    recinto: str | None = Field(default=None, description=(
        "Nombre o dirección literal del recinto donde se celebra el evento pedido, en el resultado elegido. "
        "Null si la petición es genérica, la sede es ambigua, o el resultado solo da la ciudad o el organizador."))


class Plazo(BaseModel):
    estado: Literal["abierto", "cerrado", "desconocido"] = Field(description=(
        "cerrado SOLO si la página indica que el plazo o la venta de este evento ya terminó y no queda ninguna "
        "otra convocatoria abierta; abierto si indica que se puede inscribir ahora; si hay duda, desconocido"))
    hasta: str | None = Field(description="Fecha ISO YYYY-MM-DD de fin de plazo si aparece, si no null")
    motivo: str
