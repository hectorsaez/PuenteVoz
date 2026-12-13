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
    ("documento", "tu número de documento", "¿Cuál es tu número de documento? Puedes dictar un DNI o NIE con todas "
     "sus cifras y letras. Si tienes otro tipo de documento, di «saltar».", "número de documento"),
    ("telefono", "tu teléfono", "¿Cuál es tu teléfono de contacto?", "teléfono"),
    ("codigo_postal", "tu código postal", "¿Cuál es tu código postal? Puedes decir las cinco cifras por separado.",
     "código postal"),
    ("email", "tu correo electrónico", "¿Cuál es tu correo electrónico? Puedes decir arroba y punto.", "correo"),
    ("nombre", "tu nombre", "¿Cuál es tu nombre de pila?", "nombre"),
    ("primer_apellido", "tu primer apellido", "¿Cuál es tu primer apellido?", "primer apellido"),
    ("segundo_apellido", "tu segundo apellido", "¿Cuál es tu segundo apellido?", "segundo apellido"),
    ("apellidos", "tus apellidos", "¿Cuáles son tus apellidos?", "apellidos"),
    ("edad", "tu edad", "¿Cuántos años tienes?", "edad"),
    ("fecha_nacimiento", "tu fecha de nacimiento", "¿Cuál es tu fecha de nacimiento?", "fecha de nacimiento"),
    ("direccion", "tu dirección", "¿Cuál es tu dirección?", "dirección"),
    ("localidad", "tu localidad", "¿En qué localidad vives?", "localidad"),
    ("provincia", "tu provincia", "¿En qué provincia vives?", "provincia"),
    ("numero_plazas", "el número de plazas", "¿Cuántas plazas quieres pedir?", "número de plazas"),
    ("preferencia_contacto", "tu medio de contacto", "¿Prefieres que contacten por teléfono, correo o SMS?", "medio de contacto"),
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
CONFIRMA_NOMBRE_COMPUESTO = {"es un nombre compuesto", "si es un nombre compuesto", "es mi nombre de pila",
                            "si es mi nombre de pila"}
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


DIGITOS_EN_VOZ = dict(zip("0123456789", "cero uno dos tres cuatro cinco seis siete ocho nueve".split()))
LETRAS_EN_VOZ = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                         ("a", "be", "ce", "de", "e", "efe", "ge", "hache", "i", "jota", "ka", "ele", "eme",
                          "ene", "o", "pe", "cu", "erre", "ese", "te", "u", "uve", "doble uve", "equis", "ye", "zeta")))


def _leer_grupo(cifras: str) -> str:
    return " ".join(DIGITOS_EN_VOZ[cifra] for cifra in cifras)


def leer_en_voz(campo: str, valor: object) -> str:
    """Da a los valores normalizados una lectura estable, con pausa entre grupos."""
    v = str(valor)
    if campo == "telefono":
        return ", ".join(_leer_grupo(v[i:i + 3]) for i in range(0, len(v), 3))
    if campo == "codigo_postal":
        return f"{_leer_grupo(v[:2])}, {_leer_grupo(v[2:])}"
    if campo in {"dni", "documento"}:
        grupos = []
        if v[0] in "XYZ":
            grupos.append(f"letra {LETRAS_EN_VOZ[v[0]]}")
            v = v[1:]
        cifras, letra = v[:-1], v[-1]
        grupos.extend((_leer_grupo(cifras[:4]), _leer_grupo(cifras[4:]), f"letra {LETRAS_EN_VOZ[letra]}"))
        return ", ".join(grupos)
    if campo == "email":
        for signo, palabra in (("@", " arroba "), (".", " punto "), ("_", " guion bajo "), ("-", " guion ")):
            v = v.replace(signo, palabra)
        return " ".join(v.split())
    return v
