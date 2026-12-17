"""Recogida por voz de los datos de una solicitud: campos, frases literales y lectura en voz alta.

Los datos personales viven solo en la sesión (memoria): nunca se escriben en disco ni en los
logs, y se borran al cancelar, al pedir "borra mis datos", al empezar otra búsqueda y al
cerrarse o caducar la sesión. La autorización y las confirmaciones se deciden SOLO con frases
literales: ningún modelo puede conceder un permiso por sí solo.
"""

from __future__ import annotations

import re

# (campo del extractor, cómo se nombra, pregunta, nombre corto para el resumen)
CAMPOS_SOLICITUD = (
    ("nombre_completo", "tu nombre completo", "¿Cuál es tu nombre completo?", "nombre"),
    ("dni", "tu DNI", "¿Cuál es tu DNI? Puedes decirlo con números y la letra.", "DNI"),
    ("documento", "tu número de documento", "¿Cuál es tu número de documento? Dime el DNI con los ocho números y "
     "la letra. Si es un NIE, empieza por su letra: equis, i griega o zeta.", "número de documento"),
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
    ("direccion_via", "el nombre de la vía", "¿En qué calle, avenida o vía vives?", "calle o vía"),
    ("numero_via", "el número del portal", "¿Cuál es el número del portal?", "número del portal"),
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
    "no quiero decirlo", "no te lo digo", "no se lo digo", "no tengo", "no lo tengo", "no tengo de eso",
    "no tengo segundo apellido", "solo tengo un apellido", "no tengo correo", "no tengo email",
    "no tengo correo electronico", "no tengo movil", "no tengo telefono",
}

# Señales de que el turno intenta dar el dato pedido aunque llegue mal oído («Arrobajemail.com»).
# Con ellas, un dato no válido recibe su ayuda («Me falta la arroba…») y nunca se toma como una
# búsqueda nueva, que borraría el borrador.
SENAL_CORREO = re.compile(
    r"@|arroba|\b(?:g\s?mail|gemail|jemail|hotmail|jotmail|outlook|yahoo|icloud)"
    r"|\w\.(?:com|es|net|org|eu|cat)\b|\bpunto\s+(?:com|es|net|org|eu|cat)\b", re.I)
CAMPOS_NUMERICOS = {"dni", "documento", "telefono", "codigo_postal"}
TIPO_A_CAMPO = {"email": "email", "tel": "telefono"}


def parece_dato(campo: str, texto: str, tipo: str = "") -> bool:
    """¿El turno lleva señales inequívocas del dato que se está pidiendo?"""
    campo = TIPO_A_CAMPO.get(tipo, campo)
    if campo == "email":
        return bool(SENAL_CORREO.search(texto))
    if campo in CAMPOS_NUMERICOS:
        return len(re.findall(r"\d", texto)) >= 4
    return False


# Qué decir cuando un dato no es válido, según el motivo que da el extractor (services/intent/src/dictado.py).
AYUDA_DATO = {
    "documento_letra_no_coincide": "La letra del final no cuadra con los números. Comprueba los números y la letra "
                                   "en tu documento y vuelve a introducirlos.",
    "documento_faltan_cifras": "Me faltan números. El DNI tiene ocho números y una letra; el NIE, una letra, "
                               "siete números y otra letra. Dímelo otra vez.",
    "documento_sobran_cifras": "Me sobran números. El DNI tiene ocho números y una letra. Dímelo otra vez, despacio.",
    "documento_sin_letra": "Necesito también la letra del final. Dímelo entero, por favor.",
    "documento_pasaporte": "Este formulario pide DNI o NIE. Si no tienes ninguno, di «saltar».",
    "telefono_faltan_cifras": "Me faltan números. Un teléfono tiene nueve cifras. Dímelo otra vez.",
    "telefono_sobran_cifras": "Me sobran números. Un teléfono tiene nueve cifras. Dímelo otra vez, despacio.",
    "telefono_no_valido": "Los teléfonos de España empiezan por seis, siete, ocho o nueve. Dímelo otra vez.",
    "telefono_especial": "Ese número es de un servicio, no personal. Dime tu móvil o tu fijo.",
    "email_sin_arroba": "Me falta la arroba. Dímelo así: tu nombre, arroba, gmail, punto, com.",
    "email_varias_arrobas": "He oído más de una arroba. Dímelo otra vez, con una sola arroba.",
    "email_sin_nombre": "Me falta lo que va antes de la arroba. Dímelo entero.",
    "email_sin_dominio": "Me falta lo que va después de la arroba, por ejemplo gmail punto com.",
    "email_puntos": "Hay un punto mal puesto. Dímelo otra vez, despacio.",
    "email_caracter_no_valido": "Hay un símbolo que no vale en un correo. Dímelo otra vez; "
                                "puedes deletrearlo letra a letra.",
    "email_en_frase": "Dime solo el correo, sin nada más. Por ejemplo: pepe, arroba, gmail, punto, com.",
    "email_dominio_no_valido": "Lo que va después de la arroba no parece correcto. Dímelo otra vez.",
    "codigo_postal_cifras": "Un código postal tiene cinco cifras. Dímelo otra vez.",
    "codigo_postal_no_valido": "Ese código postal no existe. Dímelo otra vez.",
    "nombre_con_cifras": "Un nombre no lleva números. Dímelo otra vez.",
    "nombre_frase": "Dime solo el nombre, sin más palabras.",
    "nombre_inicial": "Necesito el nombre entero, no la inicial.",
    "nombre_largo": "Es demasiado largo para esta casilla. Dime solo lo que te pido.",
}
# Ayuda extra tras dos intentos fallidos.
AYUDA_INSISTENTE = {
    "email": " Si te resulta más fácil, deletréalo letra a letra.",
    "dni": " Puedes decirlo de dos en dos: doce, treinta y cuatro…",
    "documento": " Puedes decirlo de dos en dos: doce, treinta y cuatro…",
    "telefono": " Puedes decirlo de tres en tres.",
}

# «Quiero cambiar el teléfono», «el DNI está mal», «me he equivocado en el correo»…
_CAMPO_DICHO = (r"(?P<campo>nombre(?: completo| de pila)?|primer apellido|segundo apellido|apellidos?|"
                r"dni|nie|nif|documento|carne|carnet|numero de documento|telefono|movil|numero de telefono|"
                r"correo(?: electronico)?|email|e mail|mail|codigo postal|c p|cp)")
_ART = r"(?:(?:el|la|los|mi|mis|tu) )?"
PETICION_CORREGIR = re.compile(
    r"(?:no )?(?:(?:(?:quiero|quisiera|puedo|podemos|vamos a|necesito|me gustaria) )?"
    r"(?:cambiar|corregir|modificar|rectificar|arreglar|repetir|cambia|corrige|modifica|arregla|repite|"
    r"volver a (?:decir|dar|poner|rellenar)|vuelve a (?:pedirme|preguntarme|poner))(?: me| te)? "
    + _ART + _CAMPO_DICHO + r"(?: por favor)?"
    r"|" + _ART + _CAMPO_DICHO.replace("campo", "campo2") +
    r" (?:esta mal|no es (?:correcto|ese|esa|asi)|es incorrecto|no esta bien|lo he dicho mal|esta equivocado)"
    r"|me he equivocado (?:en|con) " + _ART + _CAMPO_DICHO.replace("campo", "campo3") + r")"
)
CORREGIR_SIN_CAMPO = re.compile(r"(?:me he equivocado|me equivoque|quiero (?:cambiar|corregir) (?:un|algun) dato|"
                                r"(?:hay )?un dato (?:esta )?mal|quiero corregir algo|me he confundido)")


def campo_dicho(literal: str) -> str | None:
    """El campo que se pide corregir («teléfono», «dni»…), en su forma dicha y normalizada."""
    m = PETICION_CORREGIR.fullmatch(literal)
    if not m:
        return None
    return m.group("campo") or m.group("campo2") or m.group("campo3")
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
        if v[0].isalpha():  # NIE (X, Y, Z) o NIF especial (K, L, M)
            grupos.append(f"letra {LETRAS_EN_VOZ[v[0]]}")
            v = v[1:]
        cifras, letra = v[:-1], v[-1]
        grupos.extend((_leer_grupo(cifras[:4]), _leer_grupo(cifras[4:]), f"letra {LETRAS_EN_VOZ[letra]}"))
        return ", ".join(grupos)
    if campo == "email":
        for signo, palabra in (("@", " arroba "), (".", " punto "), ("_", " guion bajo "), ("-", " guion "),
                               ("#", " almohadilla "), ("$", " dólar "), ("%", " porcentaje "), ("&", " y comercial "),
                               ("'", " apóstrofo "), ("*", " asterisco "), ("+", " más "), ("=", " igual "),
                               ("?", " interrogación "), ("^", " circunflejo "), ("`", " acento grave "),
                               ("{", " abre llave "), ("}", " cierra llave "), ("|", " barra vertical "),
                               ("/", " barra "), ("~", " virgulilla ")):
            v = v.replace(signo, palabra)
        return " ".join(v.split())
    return v
