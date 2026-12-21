"""Quita los datos personales de la frase antes de mandarla a un servicio de fuera (Gemini o Claude).

Solo lo que identifica a una persona y no sirve para buscar un evento: DNI/NIE, teléfono, correo, tarjeta o
cuenta, números largos dictados en palabras y el nombre tras «me llamo» / «mi nombre es». Se dejan las fechas,
las horas, los códigos postales (sirven para buscar cerca) y los nombres propios sueltos: quitarlos estropearía
búsquedas como «el concierto de Rosalía» o «el museo Benlliure». Cada dato se cambia por «[dato]».
"""
from __future__ import annotations

import re

MARCA = "[dato]"
_CIFRA = r"(?:cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|\d)"
_PATRONES = (
    # Correo escrito o dictado («pepe arroba gmail punto com»).
    re.compile(r"\S+@\S+"),
    re.compile(r"(?:\b(?!(?:es|mi|correo|email|mail|electronico|electrónico|el|de)\b)[\wáéíóúñ.]+\s+){1,3}"
               r"a\s?r+o[bv]a\s+[\wáéíóúñ]+(?:\s+(?:punto|\.)\s*[a-z]{2,6}){0,2}", re.IGNORECASE),
    # Correo dictado sin la arroba, que Whisper casi nunca escribe («pepe gmail punto com»).
    re.compile(r"(?:\b(?!(?:es|mi|correo|email|mail|electronico|electrónico|el|de)\b)[\wáéíóúñ.]+\s+){1,2}"
               r"(?:g\s?mail|hotmail|jotmail|outlook|yahoo|icloud|telefonica)(?:\s*(?:punto|\.)\s*[a-z]{2,4})+\b",
               re.IGNORECASE),
    # IBAN y tarjetas (13-19 cifras, con espacios o guiones).
    re.compile(r"\b[A-Z]{2}\d{2}(?:[\s-]?[\dA-Z]{4}){4,7}\b"),
    re.compile(r"\b(?:\d[\s-]?){12,18}\d\b"),
    # DNI y NIE.
    re.compile(r"\b\d{8}[\s-]?[A-Za-z]\b"),
    re.compile(r"\b[XYZxyz][\s-]?\d{7}[\s-]?[A-Za-z]\b"),
    # Teléfono (9 cifras que empiezan por 6, 7, 8 o 9; con +34 delante o no).
    re.compile(r"(?:\+|\b00)?(?:34[\s.-]?)?\b[6-9](?:[\s.-]?\d){8}\b"),
    # Siete o más cifras dictadas en palabras («seis tres cinco ocho…»).
    re.compile(rf"\b{_CIFRA}(?:[\s,.-]+{_CIFRA}){{6,}}\b", re.IGNORECASE),
)
# «Me llamo Rosa García López», «mi nombre es…», «soy Rosa García»: hasta tres palabras en mayúscula o, si no
# hay mayúsculas (Whisper), hasta la siguiente palabra de enlace.
_NOMBRE = re.compile(
    r"\b(me llamo|mi nombre es|mis apellidos son|mi apellido es)\s+"
    r"((?:(?!y\b|e\b|quiero\b|quisiera\b|para\b|de\b|que\b|y\b)[\wáéíóúüñÁÉÍÓÚÜÑ'-]+\s*){1,4})",
    re.IGNORECASE)


def sin_datos_personales(texto: str) -> str:
    """La frase sin datos personales, para mandarla fuera."""
    limpio = _NOMBRE.sub(lambda m: f"{m[1]} {MARCA} ", texto)
    for patron in _PATRONES:
        limpio = patron.sub(MARCA, limpio)
    return " ".join(limpio.split())
