"""Banco de evaluación de PuenteVoz. No contiene datos de usuarios."""

import json
from pathlib import Path
from html import escape
from collections import Counter

BASE = Path(__file__).resolve().parent

TIPOS = {
    "nombre": "Nombre de pila.",
    "apellidos": "Apellidos completos o separados.",
    "nombre_completo": "Nombre y apellidos en un único campo.",
    "dni": "DNI, NIE, NIF o documento de identidad del solicitante.",
    "fecha_nacimiento": "Fecha de nacimiento del solicitante.",
    "edad": "Edad o franja de edad.",
    "telefono": "Teléfono fijo, móvil o de contacto del solicitante.",
    "email": "Correo electrónico del solicitante.",
    "direccion": "Domicilio, calle, número, piso o puerta.",
    "codigo_postal": "Código postal.",
    "localidad": "Municipio, población o ciudad de residencia.",
    "provincia": "Provincia de residencia.",
    "actividad": "Curso, taller, actividad o modalidad elegida.",
    "fecha_actividad": "Fecha o día elegido para realizar la actividad.",
    "horario": "Hora, turno o franja horaria de la actividad.",
    "centro": "Sede, centro, instalación o barrio donde se realiza.",
    "nivel": "Nivel de experiencia o conocimientos en la actividad.",
    "numero_plazas": "Número de asistentes o plazas solicitadas.",
    "observaciones": "Mensaje libre, comentario u observaciones no sensibles.",
    "preferencia_contacto": "Canal de contacto preferido.",
    "consentimiento_privacidad": "Aceptación del tratamiento de datos o política de privacidad.",
    "consentimiento_comercial": "Autorización opcional para publicidad o boletines.",
    "aceptar_condiciones": "Aceptación de condiciones de participación o reserva.",
    "dato_no_permitido": "Datos excluidos del prototipo: salud, credenciales, datos bancarios o documentos adjuntos sensibles.",
    "desconocido": "Campo sin significado inequívoco o dato que no tiene tipo admitido; no adivinar.",
}

# Cada fila especifica manualmente el significado y las propiedades de un campo.
# El nombre técnico no contiene por defecto la etiqueta esperada.
def c(label, kind, html_type="text", required=False, options=(), layout="label", name=None):
    return dict(label=label, kind=kind, html_type=html_type, required=required,
                options=list(options), layout=layout, name=name)


CASES = []


def caso(title, language, fields, source=None, note=None, noise=False):
    CASES.append(dict(title=title, language=language, fields=fields,
                      source=source, note=note, noise=noise))


# Referencias públicas: reconstrucciones de los campos visibles publicados,
# no copias del DOM ni pruebas de disponibilidad en tiempo real.
caso("Reserva de pintura sénior", "es", [
    c("Nombre", "nombre", required=True),
    c("Apellidos", "apellidos", required=True),
    c("Correo electrónico", "email", "email", True),
    c("Curso / taller de interés", "actividad", "select", options=("Pintura", "Dibujo")),
    c("Comentario o mensaje", "observaciones", "textarea"),
    c("Acepto el tratamiento de los datos para responder a mi petición", "consentimiento_privacidad", "checkbox", True),
], "https://belartformacion.es/nuestros-talleres/taller-de-pintura-para-seniors/",
    "Reconstrucción de etiquetas visibles; opciones y atributos ilustrativos.")
caso("Solicitud de prueba deportiva", "es", [
    c("Nombre", "nombre", required=True),
    c("Teléfono", "telefono", "tel", True),
    c("He leído y acepto la política de privacidad", "consentimiento_privacidad", "checkbox", True),
], "https://sweatfit.es/centro-valencia/",
    "Solo campos visibles identificables en la página, no reproduce todos los desplegables.")
caso("Contacto para taller de memoria", "es", [
    c("Nombre completo", "nombre_completo", required=True),
    c("Email", "email", "email", True),
    c("Teléfono", "telefono", "tel"),
    c("Mensaje", "observaciones", "textarea", True),
], "https://neuronea.net/neuronea-senior.html",
    "Reconstrucción de campos visibles del formulario de contacto.")

# Casos sintéticos: diseñados como pruebas, no como actividades disponibles.
caso("Inscripción a acuarela", "es", [
    c("Nombre de pila", "nombre", required=True), c("Primer apellido", "apellidos"),
    c("Segundo apellido", "apellidos"), c("Número de móvil", "telefono", "tel"),
    c("Turno", "horario", "select", options=("Mañana", "Tarde")),
    c("Acepto la política de privacidad", "consentimiento_privacidad", "checkbox", True),
])
caso("Club de lectura", "es", [
    c("Nombre y apellidos", "nombre_completo", required=True, layout="nested"),
    c("Su correo", "email", "email", True, layout="placeholder"),
    c("Edad", "edad", "number"), c("Día de asistencia", "fecha_actividad", "date"),
    c("Comentarios adicionales", "observaciones", "textarea"),
], noise=True)
caso("Gimnasia suave", "es", [
    c("Nombre del participante", "nombre"), c("Apellidos", "apellidos"),
    c("Fecha en que nació", "fecha_nacimiento", "date", True),
    c("Centro deportivo", "centro", "select", options=("Patraix", "Campanar")),
    c("Hora de la sesión", "horario", "time"), c("Acepto las normas del centro", "aceptar_condiciones", "checkbox"),
])
caso("Reserva de excursión cultural", "es", [
    c("Identificación del viajero (DNI/NIE)", "dni", required=True),
    c("Nombre completo del viajero", "nombre_completo", required=True),
    c("Plazas que desea reservar", "numero_plazas", "number", True),
    c("Punto de salida", "centro", "select", options=("Valencia centro", "Estación")),
    c("Correo de contacto", "email", "email"), c("Acepto la política de cancelación", "aceptar_condiciones", "checkbox"),
])
caso("Informática básica", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"),
    c("Nivel de conocimientos informáticos", "nivel", "select", options=("Inicial", "Medio")),
    c("Teléfono fijo o móvil", "telefono"), c("Localidad de residencia", "localidad"),
    c("Deseo recibir ofertas de otros cursos", "consentimiento_comercial", "checkbox"),
])
caso("Baile de salón", "es", [
    c("Participante (nombre y apellidos)", "nombre_completo"),
    c("Correo electrónico", "email", "email"), c("Modalidad de baile", "actividad", "select", options=("Tango", "Vals")),
    c("Preferencia de horario", "horario"), c("Número de asistentes", "numero_plazas", "number"),
])
caso("Taller de cocina", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"),
    c("Alergias o intolerancias", "dato_no_permitido", "textarea"),
    c("Fecha para el taller", "fecha_actividad", "date"),
    c("Observaciones para la organización", "observaciones", "textarea"),
])
caso("Visita a un museo", "es", [
    c("NIF del visitante", "dni"), c("Nombre y apellidos", "nombre_completo"),
    c("Fecha de visita", "fecha_actividad", "date"), c("Turno de visita", "horario", "select", options=("10:00", "12:00")),
    c("Personas del grupo", "numero_plazas", "number"),
])
caso("Manualidades con varios centros", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"), c("Sede preferida", "centro"),
    c("Taller elegido", "actividad", "select", options=("Cerámica", "Costura", "Madera")),
    c("Modo de contacto", "preferencia_contacto", "select", options=("Llamada", "Correo")),
    c("Autorizo el tratamiento de datos personales", "consentimiento_privacidad", "checkbox", True),
])
caso("Ficha de socio", "es", [
    c("Nombre legal", "nombre"), c("Apellidos", "apellidos"), c("Documento nacional de identidad", "dni"),
    c("Calle y número", "direccion"), c("C.P.", "codigo_postal"), c("Municipio", "localidad"),
    c("Provincia", "provincia"), c("Fecha de nacimiento", "fecha_nacimiento", "date"),
], noise=True)
caso("Consulta de inglés", "es", [
    c("¿Cómo se llama?", "nombre_completo", layout="aria"), c("Número al que podemos llamar", "telefono", layout="placeholder"),
    c("Experiencia previa en inglés", "nivel", "select", options=("Ninguna", "Básica", "Intermedia")),
    c("¿Qué quiere consultarnos?", "observaciones", "textarea"), c("Por qué canal prefiere respuesta", "preferencia_contacto"),
])
caso("Solicitud con código interno ambiguo", "es", [
    c("Nombre del solicitante", "nombre"), c("Apellidos", "apellidos"),
    c("Referencia", "desconocido"), c("Identificador", "desconocido"),
    c("Correo electrónico del solicitante", "email", "email"),
], noise=True)
caso("Participación en coro", "es", [
    c("Nombre y apellidos", "nombre_completo"), c("Móvil", "telefono"),
    c("Experiencia vocal", "nivel"), c("Día preferido para ensayos", "fecha_actividad"),
    c("Franja de ensayo", "horario"), c("Acepto las condiciones de participación", "aceptar_condiciones", "checkbox"),
])
caso("Natación adaptada", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"), c("Edad del participante", "edad", "number"),
    c("Instalación deportiva", "centro"), c("Tratamiento médico actual", "dato_no_permitido", "textarea"),
    c("Horario de clase", "horario"),
])
caso("Cerámica con dirección postal", "es", [
    c("Nombre completo", "nombre_completo"), c("Vía pública", "direccion"),
    c("Número de portal", "direccion"), c("Piso y puerta", "direccion"),
    c("Código postal", "codigo_postal"), c("Población", "localidad"),
])
caso("Sesión de fotografía", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"), c("Email", "email", "email"),
    c("Fecha de la sesión", "fecha_actividad", "date"), c("Nivel de fotografía", "nivel"),
    c("Quiero recibir el boletín de novedades", "consentimiento_comercial", "checkbox"),
])
caso("Clase de yoga", "es", [
    c("Nombre y apellidos", "nombre_completo"), c("Teléfono de contacto", "telefono"),
    c("Turno", "horario", "select", options=("10:00", "17:00")),
    c("¿Padece alguna enfermedad?", "dato_no_permitido", "textarea"),
    c("He leído el aviso de privacidad", "consentimiento_privacidad", "checkbox"),
])
caso("Viaje con pago fuera de alcance", "es", [
    c("Nombre completo de la persona viajera", "nombre_completo"),
    c("DNI", "dni"), c("Nº de pasajeros", "numero_plazas", "number"),
    c("IBAN para el cargo", "dato_no_permitido"),
    c("Número de tarjeta de crédito", "dato_no_permitido"),
    c("Aceptación de condiciones de contratación", "aceptar_condiciones", "checkbox"),
])
caso("Taller de móviles", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"), c("Código postal", "codigo_postal"),
    c("Nivel de manejo del móvil", "nivel"), c("Contraseña de su cuenta", "dato_no_permitido", "password"),
    c("Correo electrónico", "email", "email"),
])
caso("Horticultura urbana", "es", [
    c("Nombre del inscrito", "nombre"), c("Apellidos", "apellidos"),
    c("Barrio o sede del huerto", "centro"), c("Día de preferencia", "fecha_actividad"),
    c("Comentarios", "observaciones", "textarea"), c("Código del bancal", "desconocido"),
])
caso("Aula de historia", "es", [
    c("Nombre y apellidos", "nombre_completo"), c("Teléfono", "telefono", "tel"),
    c("DNI/NIE", "dni"), c("Aula de interés", "actividad"),
    c("Autorizo el uso de datos para esta solicitud", "consentimiento_privacidad", "checkbox", True),
    c("Acepto comunicaciones comerciales", "consentimiento_comercial", "checkbox"),
], noise=True)
caso("Aprender guitarra", "es", [
    c("Su nombre", "nombre", layout="aria"), c("Sus apellidos", "apellidos", layout="placeholder"),
    c("Correo electrónico", "email", "email", layout="nested"), c("Nivel actual", "nivel"),
    c("Horario preferido", "horario"), c("Observaciones", "observaciones", "textarea"),
])
caso("Asistencia a conferencia", "es", [
    c("Nombre completo del asistente", "nombre_completo"), c("Email", "email", "email"),
    c("Día de asistencia", "fecha_actividad", "date"), c("Confirmo las condiciones del evento", "aceptar_condiciones", "checkbox"),
    c("Número de invitaciones", "numero_plazas", "number"),
])
caso("Inscripción con documentación", "es", [
    c("Nombre", "nombre"), c("Apellidos", "apellidos"), c("NIE", "dni"),
    c("Adjunte una copia del DNI", "dato_no_permitido", "file"),
    c("Certificado médico", "dato_no_permitido", "file"), c("Código de solicitud", "desconocido"),
])
caso("Preferencias de actividades", "es", [
    c("Nombre y apellidos", "nombre_completo"), c("Franja de edad", "edad", "select", options=("60-69", "70-79", "80+")),
    c("Actividad que desea realizar", "actividad"), c("Forma de contacto preferida", "preferencia_contacto"),
    c("Población donde reside", "localidad"), c("Notas", "observaciones", "textarea"),
])
caso("Curs de pintura", "ca-valencia", [
    c("Nom", "nombre"), c("Cognoms", "apellidos"), c("Correu electrònic", "email", "email"),
    c("Taller que vol fer", "actividad"), c("Torn", "horario", "select", options=("Matí", "Vesprada")),
    c("Accepte la política de privacitat", "consentimiento_privacidad", "checkbox"),
])
caso("Activitat física per a majors", "ca-valencia", [
    c("Nom i cognoms", "nombre_completo"), c("Data de naixement", "fecha_nacimiento", "date"),
    c("Telèfon de contacte", "telefono", "tel"), c("Centre esportiu", "centro"),
    c("Horari preferit", "horario"),
])
caso("Excursió cultural", "ca-valencia", [
    c("DNI o NIE", "dni"), c("Nom complet", "nombre_completo"), c("Nombre de places", "numero_plazas", "number"),
    c("Data d'eixida", "fecha_actividad", "date"), c("Accepte les condicions de reserva", "aceptar_condiciones", "checkbox"),
])
caso("Taller de memòria", "ca-valencia", [
    c("Nom", "nombre"), c("Cognoms", "apellidos"), c("Edat", "edad", "number"),
    c("Correu de contacte", "email", "email"), c("Malalties o diagnòstics", "dato_no_permitido"),
    c("Observacions", "observaciones", "textarea"),
], noise=True)
caso("Escola d'adults", "ca-valencia", [
    c("Nom", "nombre"), c("Cognoms", "apellidos"), c("Domicili", "direccion"),
    c("Codi postal", "codigo_postal"), c("Municipi", "localidad"), c("Província", "provincia"),
    c("Nivell del curs", "nivel"),
])
caso("Curs d'informàtica", "ca-valencia", [
    c("Nom i cognoms", "nombre_completo"), c("Telèfon mòbil", "telefono"),
    c("Nivell de coneixements", "nivel"), c("Mitjà de contacte preferit", "preferencia_contacto"),
    c("Vull rebre informació comercial", "consentimiento_comercial", "checkbox"),
])
caso("Taller amb camps desconeguts", "ca-valencia", [
    c("Nom", "nombre", layout="aria"), c("Cognoms", "apellidos", layout="nested"),
    c("Referència", "desconocido"), c("Codi intern", "desconocido"),
    c("Correu electrònic", "email", "email", layout="placeholder"),
])
caso("Classes de ball", "ca-valencia", [
    c("Nom complet", "nombre_completo"), c("Modalitat de ball", "actividad"),
    c("Torn de matí o vesprada", "horario"), c("Data de la classe", "fecha_actividad", "date"),
    c("Autoritze el tractament de dades personals", "consentimiento_privacidad", "checkbox"),
])
caso("Taller de música bilingüe", "es-ca", [
    c("Nombre / Nom", "nombre"), c("Apellidos / Cognoms", "apellidos"),
    c("Correo / Correu electrònic", "email", "email"),
    c("Nivel musical / Nivell musical", "nivel"), c("Observaciones / Observacions", "observaciones", "textarea"),
])
caso("Reserva de actividad bilingüe", "es-ca", [
    c("Nombre completo / Nom complet", "nombre_completo"), c("DNI / NIE", "dni"),
    c("Centre / Centro", "centro"), c("Dia de l'activitat / Fecha", "fecha_actividad", "date"),
    c("Accepte les condicions / Acepto las condiciones", "aceptar_condiciones", "checkbox"),
    c("Quiero recibir publicidad / Vull rebre publicitat", "consentimiento_comercial", "checkbox"),
])
caso("Formulario con campos sin etiqueta", "es", [
    c("Nombre", "nombre", layout="placeholder"), c("Apellidos", "apellidos", layout="aria"),
    c("", "email", "email", name="contact_email"), c("", "telefono", "tel", name="contact_tel"),
    c("", "desconocido", name="item_100"),
], noise=True)
caso("Formulario mixto de reserva y consentimiento", "es", [
    c("Nombre y apellidos", "nombre_completo", required=True),
    c("Fecha de nacimiento", "fecha_nacimiento", "date"), c("Fecha de la actividad", "fecha_actividad", "date"),
    c("Mañana o tarde", "horario", "select", options=("Mañana", "Tarde")),
    c("Acepto tratamiento de datos para gestionar reserva", "consentimiento_privacidad", "checkbox", True),
    c("Deseo recibir promociones", "consentimiento_comercial", "checkbox"),
    c("Acepto términos de asistencia", "aceptar_condiciones", "checkbox", True),
    c("Otro", "desconocido"),
], noise=True)


def render_field(field, i):
    fid = f"f{i:02}"
    label = escape(field["label"], quote=True)
    name = escape(field["name"] or f"item_{i:02}", quote=True)
    attrs = f'id="{fid}" name="{name}"' + (" required" if field["required"] else "")
    layout = field["layout"]
    if layout == "aria":
        attrs += f' aria-label="{label}"'
    if layout == "placeholder":
        attrs += f' placeholder="{label}"'
    kind = field["html_type"]
    if kind == "select":
        options = '<option value="" disabled selected>Seleccione</option>'
        options += "".join(f'<option value="{j}">{escape(option)}</option>'
                           for j, option in enumerate(field["options"], 1))
        control = f"<select {attrs}>{options}</select>"
    elif kind == "textarea":
        control = f"<textarea {attrs}></textarea>"
    else:
        control = f'<input {attrs} type="{kind}">'
    if layout == "nested":
        return f"<label>{label} {control}</label>"
    if layout in ("aria", "placeholder") or not label:
        return control
    return f'<label for="{fid}">{label}</label>{control}'


def make_dataset():
    dataset = []
    for i, case in enumerate(CASES, 1):
        controls = [
            f'<div class="field">{render_field(field, j)}</div>'
            for j, field in enumerate(case["fields"], 1)
        ]
        if case["noise"]:
            controls.insert(1, '<input type="hidden" name="internal_id" value="TEST">')
            controls.append('<input type="text" name="internal_status" disabled>')
            controls.append('<p>Consulte disponibilidad con la organización.</p>')
        html = ('<form><h2>' + escape(case["title"]) + '</h2>' +
                '\n'.join(controls) + '<button type="submit">Solicitar</button></form>')
        expected = {"campos": [
            {"id_campo": f"f{j:02}", "tipo_dato": f["kind"]}
            for j, f in enumerate(case["fields"], 1)
        ]}
        structure = [
            {"id_campo": f"f{j:02}", "etiqueta_web": f["label"],
             "tipo_html": f["html_type"], "obligatorio": f["required"], "opciones": f["options"]}
            for j, f in enumerate(case["fields"], 1)
        ]
        dataset.append({
            "id": f"F{i:03}", "titulo": case["title"], "idioma": case["language"],
            "origen": "reconstruccion_publica" if case["source"] else "sintetico",
            "url_referencia": case["source"], "nota": case["note"],
            "html": html, "esperado": expected, "estructura_esperada": structure,
        })
    return dataset


def output_schema():
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object", "required": ["campos"], "additionalProperties": False,
        "properties": {"campos": {"type": "array", "items": {
            "type": "object", "required": ["id_campo", "tipo_dato"], "additionalProperties": False,
            "properties": {
                "id_campo": {"type": "string", "description": "ID de un control presente en la entrada, sin inventar."},
                "tipo_dato": {"type": "string", "enum": list(TIPOS),
                              "description": "Significado semántico del campo; desconocido si no se puede determinar."},
            },
        }}},
    }


if __name__ == "__main__":
    data = make_dataset()
    assert len(data) == 40
    assert len({x["id"] for x in data}) == len(data)
    counts = Counter(f["tipo_dato"] for x in data for f in x["esperado"]["campos"])
    assert set(counts) == set(TIPOS)
    with (BASE / "formularios_evaluacion.jsonl").open("w", encoding="utf-8") as file:
        for case in data:
            file.write(json.dumps(case, ensure_ascii=False) + "\n")
    (BASE / "schema_formularios.json").write_text(json.dumps(output_schema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(data)} formularios; {sum(counts.values())} campos; {len(counts)} etiquetas")
    print("Idiomas:", dict(Counter(x["idioma"] for x in data)))
    print("Origen:", dict(Counter(x["origen"] for x in data)))
