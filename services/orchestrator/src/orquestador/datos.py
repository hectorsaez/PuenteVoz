"""Recogida por voz de los datos de una solicitud: campos, frases literales y lectura en voz alta.

Los datos personales viven solo en la sesión (memoria): nunca se escriben en disco ni en los
logs, y se borran al cancelar, al pedir "borra mis datos", al empezar otra búsqueda y al
cerrarse o caducar la sesión. La autorización y las confirmaciones se deciden SOLO con frases
literales: ningún modelo puede conceder un permiso por sí solo.
"""

from __future__ import annotations

# (campo del extractor, cómo se nombra, pregunta, nombre corto para el resumen)
CAMPOS_SOLICITUD = (
    ("nombre_completo", "tu nombre completo", "¿Cuál es tu nombre completo?", "nombre"),
    ("dni", "tu DNI", "¿Cuál es tu DNI? Puedes decirlo con números y la letra.", "DNI"),
    ("telefono", "tu teléfono", "¿Cuál es tu teléfono de contacto?", "teléfono"),
    ("email", "tu correo electrónico", "¿Cuál es tu correo electrónico? Puedes decir arroba y punto.", "correo"),
    ("nombre", "tu nombre", "¿Cuál es tu nombre de pila?", "nombre"),
    ("primer_apellido", "tu primer apellido", "¿Cuál es tu primer apellido?", "primer apellido"),
    ("segundo_apellido", "tu segundo apellido", "¿Cuál es tu segundo apellido?", "segundo apellido"),
)

# Frases normalizadas (sin tildes ni puntuación, en minúsculas).
OFERTA_NO = {"no", "no gracias", "no quiero", "no me interesa", "ahora no"}
AUTORIZO = {
    "si", "si autorizo", "autorizo", "si lo autorizo", "si te autorizo", "si por favor", "si gracias",
    "claro", "si claro", "claro que si", "por supuesto", "si por supuesto", "de acuerdo", "vale", "adelante",
    "si adelante", "si puedes",
    "si puedes usarlos", "si te doy permiso", "doy mi permiso",
}
ES_CORRECTO = {
    "si", "si es correcto", "correcto", "es correcto", "si correcto", "exacto", "asi es", "eso es",
    "si es asi", "si es ese", "esta bien", "si esta bien", "vale", "de acuerdo", "si gracias", "si por favor",
}
NO_CORRECTO = {"no", "no es correcto", "incorrecto", "no es asi", "no es ese", "esta mal", "no esta bien", "mal"}
OMITIR = {
    "saltar", "salta", "saltalo", "omitir", "omite", "omitelo", "paso", "prefiero no decirlo",
    "no quiero decirlo", "no te lo digo", "no se lo digo",
}
BORRAR_DATOS = {
    "borra mis datos", "borrar mis datos", "olvida mis datos", "elimina mis datos", "borra los datos",
    "elimina los datos", "borralos", "olvidalos", "borra todo",
}


def dice_no(literal: str) -> bool:
    """Hay un «no» en la frase. Ante un permiso, cualquier «no» cuenta como rechazo (lado seguro)."""
    return "no" in literal.split()


def empieza_por_no(literal: str) -> bool:
    return literal.split()[:1] == ["no"]


def leer_en_voz(campo: str, valor: object) -> str:
    """Forma pronunciable de un valor para la confirmación (dígito a dígito, «arroba», «punto»)."""
    v = str(valor)
    if campo in {"dni", "telefono"}:
        return " ".join(v)
    if campo == "email":
        for signo, palabra in (("@", " arroba "), (".", " punto "), ("_", " guion bajo "), ("-", " guion ")):
            v = v.replace(signo, palabra)
        return " ".join(v.split())
    return v
