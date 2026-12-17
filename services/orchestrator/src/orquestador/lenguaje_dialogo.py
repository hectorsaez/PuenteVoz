"""Referencias breves ligadas al diálogo y redacción de las respuestas de voz."""

import re


REFERENCIA_FORMULARIO = re.compile(
    r"(?:por favor )?(?:(?:muestra|ensena|abre|trae)(?:me)?l[ao]|"
    r"(?:puedes|podrias|quiero) (?:mostrar|ensenar|abrir|traer|ver)(?:me)?l[ao]|"
    r"(?:me )?l[ao] (?:puedes|podrias) (?:mostrar|ensenar|abrir|traer))(?: por favor)?"
)
PETICION_FORMULARIO = re.compile(
    r"(?:por favor )?(?:(?:muestra|ensena|abre|trae)(?:me)?|"
    r"(?:(?:me )?(?:puedes|podrias)|quiero|quisiera|me gustaria) (?:mostrar|ensenar|abrir|traer|ver)(?:me)?|"
    r"(?:quiero|quisiera|me gustaria) que (?:me )?(?:muestres|ensenes|abras|traigas)) "
    r"(?:el |la |ese |esa |este |esta )?(?:formulario|ficha|hoja|solicitud|impreso)"
    r"(?: de (?:inscripcion|la actividad))?(?: aqui)?(?: por favor)?"
)
PREGUNTA_CAMPOS = re.compile(
    r"(?:(?:me puedes decir|dime) )?que (?:datos|campos|casillas|informacion) "
    r"(?:pide|solicita|requiere|hay|son obligatori[oa]s)(?: (?:el|la) (?:formulario|ficha|solicitud))?(?: por favor)?"
)
PETICION_AYUDA_DATOS = re.compile(
    r"(?:(?:si|vale|claro|de acuerdo) )?(?:(?:(?:me )?(?:puedes|podrias) )?ayuda(?:r)?me|"
    r"me (?:(?:puedes|podrias) ayudar|ayudas))"
    r"(?: (?:a|para) (?:preparar|rellenar|poner) (?:mis datos|los datos|el borrador|el formulario))?"
    r"(?: por favor)?"
)
AFIRMACION_AYUDA = re.compile(
    r"(?:si(?: (?:claro|gracias|adelante|por favor))?|vale|de acuerdo|claro|por supuesto|adelante)"
)
SUFIJO_PREFERENCIA = r"(?: (?:en|por|cerca de|con|para) .+)?"
DESEO_ACTIVIDAD = r"(?:quiero|quisiera|me gustaria|me apetece|busco)"
PETICION_ABIERTA = re.compile(
    r"(?:por favor )?(?:recomiendame|sugiereme|proponme|(?:me )?(?:puedes|podrias) "
    r"(?:recomendar|sugerir|proponer)(?:me)?|" + DESEO_ACTIVIDAD + r"(?: hacer)?) "
    r"(?:(?:una|alguna) actividad|(?:un|algun) plan|algo)" + SUFIJO_PREFERENCIA + r"(?: por favor)?"
)
SALIDA_SIN_ACTIVIDAD = re.compile(DESEO_ACTIVIDAD + r" salir(?: un rato)?" + SUFIJO_PREFERENCIA)
DUDA_SOBRE_ACTIVIDAD = re.compile(
    r"(?:[,.;]\s*|\s+)(?:pero\s+)?no (?:sé|se|se me ocurre) qu[ée] "
    r"(?:hacer|actividad elegir)[.!?\s]*$", re.I,
)
CAMPOS_PREFERENCIA = {
    "ubicacion": "¿Por qué zona te viene bien? Puedes decir el barrio, el código postal o «me da igual».",
    "horario": "¿Te viene mejor por la mañana o por la tarde? Puedes decir «cualquier horario».",
}
CAMPOS_OMITIBLES = r"zona|sitio|lugar|barrio|distrito|centro|municipio|ciudad|horario|hora"
PREFERENCIA_LIBRE = re.compile(
    rf"(?:(?:me da igual (?:el |la )?|(?:en )?cualquier )(?P<campo>{CAMPOS_OMITIBLES})|"
    rf"(?:el |la )?(?P<antepuesto>{CAMPOS_OMITIBLES}) (?:me da igual|me es indiferente|no me importa)|"
    r"(?P<lugar>(?:en )?donde sea|en cualquier parte)|"
    r"me da igual|indiferente|cualquiera|sin preferencias?)(?: por favor)?"
)
SEPARADOR_PREFERENCIA = re.compile(r"(?:[,;]\s*(?:(?:pero|y)\s+)?|\s+(?:pero|y)\s+)", re.I)
CONDICION_PREFERENCIA = re.compile(
    r"^\s*(?:(?:s[ií]|vale|de acuerdo)\s*,?\s*pero\s+(?P<tras_si>(?:(?:solo )?si|siempre que)\s+)?|"
    r"(?P<directa>(?:solo si|siempre que)\s+))", re.I,
)
PREFIJO_PREFERENCIA = re.compile(r"^(?:mejor|prefiero|para|por|desde|hasta|manana|hoy|pasado manana|gratis|sin coste)\b")
DIAS_SEMANA = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
PREFERENCIA_DIA = re.compile(
    r"(?:mejor |para )?(?:el )?(?P<referencia>este |proximo )?(?P<dia>" + "|".join(DIAS_SEMANA) + r")"
    r"(?P<siguiente> que viene)?(?P<turno> por la (?:manana|tarde|noche))?"
)
PREFIJO_ACTIVIDAD = re.compile(
    r"^(?:busco|recomiendame|sugiereme|proponme)\b|\b(?:quiero|quisiera|me gustaria|me apetece|prefiero) (?:mas )?"
    r"(?:un[ao]?|hacer|practicar|buscar|ver|visitar|asistir|participar|reservar|"
    r"(?:ir|apuntarme|inscribirme) (?:a|al|de|en))\b"
)
REFERENTE_ACTIVIDAD = r"(?:eso|esto|(?:el|la|ese|esa|este|esta) (?:actividad|evento|taller|propuesta))"
INTRO_DETALLE = (
    r"(?:no )?(?:y )?(?:(?:me puedes decir|dime|(?:lo que )?quiero saber(?: es)?|solo queria saber) )?"
    rf"(?:{REFERENTE_ACTIVIDAD} )?"
)
FIN_DETALLE = rf"(?: {REFERENTE_ACTIVIDAD})?"
PREGUNTA_DESCRIPCION = re.compile(
    INTRO_DETALLE + r"(?:en que consiste|de que (?:va|trata)|que se hace)" + FIN_DETALLE
)
PREGUNTA_LUGAR = re.compile(
    INTRO_DETALLE + r"(?:donde (?:es|queda|esta|se hace|se celebra|se realiza)|"
    r"(?:en )?que (?:centro|lugar|calle)(?: es| se celebra)?|cual es la direccion)" + FIN_DETALLE
)
PREGUNTA_HORARIO = re.compile(
    INTRO_DETALLE + r"(?:a que hora(?: es| empieza| se celebra)?|cuando (?:es|empieza|se celebra)|que horario tiene)"
    + FIN_DETALLE
)
PREGUNTA_PRECIO = re.compile(INTRO_DETALLE + r"(?:cuanto (?:cuesta|vale)|(?:si )?es (?:gratis|gratuit[oa]))"
                             + FIN_DETALLE)
PREGUNTA_PLAZO = re.compile(
    INTRO_DETALLE + r"(?:hasta (?:cuando|que dia) (?:me puedo|puedo|se puede|hay que) (?:apuntar|inscribir)(?:me|se)?|"
    r"hasta cuando (?:es|esta abierto|dura) el plazo|cuando (?:termina|acaba|cierra|se cierra) "
    r"(?:el plazo|la inscripcion)|(?:que|cual es el) plazo(?: hay| tengo)?(?: para apuntarme)?)" + FIN_DETALLE
)
PREGUNTA_PLAZAS = re.compile(
    INTRO_DETALLE + r"(?:(?:aun |todavia )?(?:quedan|hay) plazas(?: libres)?|(?:esta|estara) (?:llen[oa]|complet[oa]))"
    + FIN_DETALLE
)
REPETIR_RESPUESTA = re.compile(
    r"(?:por favor )?(?:(?:me )?(?:lo )?(?:puedes|podrias) (?:repetir|decir)(?:me)?(?:lo)?|"
    r"(?:me )?(?:lo )?repites|repite(?:me)?(?:lo)?|(?:(?:habla|hablame) )?mas (?:despacio|lento))"
    r"(?: eso| lo ultimo)?(?: otra vez| de nuevo)?(?: mas (?:despacio|lento))?(?: por favor)?"
)
INDICIO_REPETICION = re.compile(
    r"\b(?:rep(?:it|et)\w*|otra vez|de nuevo|no (?:(?:te|lo) )?(?:he|habia) (?:oido|entendido|escuchado))\b"
)
VOLVER_UN_PASO = re.compile(
    r"(?:por favor )?(?:(?:podemos|puedes|quiero|me gustaria) )?(?:volver|vuelve|retrocede(?:r)?) "
    r"(?:un paso(?: atras)?|al paso anterior|atras)(?: por favor)?"
)
CATEGORIA_ACTIVIDAD = re.compile(
    rf"(?:(?:{DESEO_ACTIVIDAD}|prefiero|mejor) )?(?:hacer )?"
    r"(?:(?:algo|un|algun|(?:una|alguna) actividad)(?: de)? )?"
    r"(?:(?P<deporte>deportes?)|(?P<cultura>cultura)|(?P<taller>taller(?:es)?))"
    + SUFIJO_PREFERENCIA + r"(?: por favor)?"
)

REPARACIONES = frozenset({
    "confianza_insuficiente", "respuesta_ambigua", "peticion_ambigua", "texto_vacio",
    "intencion_no_permitida_en_estado", "intencion_incoherente", "falta_peticion_inicial",
    "abstencion_semantica", "extraccion_ambigua", "referencia_a_propuesta",
})
SIN_RESULTADO = frozenset({"mejor_tipo_no_disponible", "sin_oferta_disponible", "sin_referencia", "no_encontrado",
                           "plazo_cerrado", "plazo_no_abierto", "restriccion_no_soportada"})
SEGUIMIENTOS = frozenset({"listado_municipal", "portal_ya_localizado", "formulario_en_curso",
                          "formulario_disponible", "bloqueo_municipal", "formulario_no_verificado"})


def familia_de_respuesta(motivo, siguiente, estado):
    """Solo agrupa turnos sin progreso. Una acción o un cambio de fase salta este contador."""
    if siguiente:
        return None
    if motivo in REPARACIONES:
        return estado, "reparacion"
    if motivo in SIN_RESULTADO:
        return estado, "disponibilidad"
    if motivo in SEGUIMIENTOS:
        return estado, "seguimiento"
    return None


def para_voz(texto, motivo, siguiente, estado, intentos, *, pendiente=False, bloqueado=False,
             detallado=False, tema=None):
    """Hace más útil una repetición sin modificar lo que realmente puede hacer el sistema.

    `detallado`: el texto ya explica el caso concreto (p. ej. el plazo con su fecha) y no se
    sustituye por una fórmula genérica.
    `tema`: actividad de la que se habla. Las reparaciones la nombran para que el usuario vea
    que no se ha perdido el hilo.

    Frases cortas (una idea y una pregunta): se escuchan, a menudo por personas mayores.
    """
    if siguiente or detallado or motivo in {"confirmar_apertura", "confirmar_aviso_municipal"}:
        return texto
    if motivo == "abstencion_semantica" and (texto.startswith("¿Te refieres a ") or intentos <= 1):
        return texto
    if motivo == "peticion_fuera_de_alcance":
        return "Eso no lo sé hacer. Puedo buscarte actividades."
    if motivo == "accion_no_disponible":
        return ("No puedo hacer pagos, enviar solicitudes ni compartir tus datos. "
                "Sí puedo buscar la actividad y ayudarte a revisar el formulario.")
    if motivo == "busqueda_descartada":
        return "De acuerdo, dejamos esa búsqueda. ¿Qué quieres hacer ahora?"
    if motivo == "cambio_desde_datos":
        return "Dejo el borrador anterior y borro sus datos. Dime qué quieres buscar, sin datos personales."
    if motivo == "texto_vacio":
        if intentos < 2:
            return "No te he oído. ¿Puedes repetirlo?"
        return "Sigo sin oírte bien. Comprueba el micrófono o prueba con una frase corta."
    if motivo in REPARACIONES and estado in {"inicio", "espera_preferencia"}:
        if tema and estado == "espera_preferencia":
            # No perder el hilo: recordar de qué se hablaba.
            if intentos <= 1:
                return f"No te he entendido. Seguimos con {tema}. Dime un barrio u otra actividad."
            return f"Perdona, sigo sin entenderte. ¿Quieres {tema} u otra actividad?"
        if intentos <= 1:
            if motivo == "abstencion_semantica":
                return "No estoy seguro. ¿Qué actividad buscas?"
            return "No te he entendido. ¿Qué actividad o trámite buscas?"
        if intentos == 2:
            return "Dime solo el nombre de la actividad. Por ejemplo, yoga."
        return "Si quieres, empezamos de nuevo. Di «cancelar»."
    if motivo in REPARACIONES and estado == "espera_aceptacion" and intentos >= 2:
        if intentos == 2:
            return f"No te he entendido. ¿Quieres {tema}? Dime sí o no." if tema else "No te he entendido. Dime sí o no."
        return "Si no te interesa, dime otra actividad."
    if motivo in SIN_RESULTADO:
        if intentos >= 2:
            return "Tampoco lo encuentro. Prueba con otra actividad, por ejemplo yoga."
        if motivo == "plazo_cerrado":
            return "La inscripción ya cerró. ¿Buscamos otra?"
        if motivo == "plazo_no_abierto":
            return "La inscripción aún no ha abierto. ¿Buscamos otra?"
        if motivo == "restriccion_no_soportada":
            return "No puedo comprobar ese requisito. ¿Buscamos sin él?"
        if tema:
            return f"No encuentro {tema} disponible. ¿Buscamos otra actividad?"
        return "No lo encuentro. ¿Buscamos otra actividad?"
    if motivo == "bloqueo_municipal" and intentos >= 2:
        if intentos == 2:
            return "El aviso sigue pendiente. Puedes pedirme que te lleve al portal para revisarlo."
        return "Si prefieres dejarlo, di «cancela». No he aceptado nada en tu nombre."
    if motivo in ("listado_municipal", "formulario_en_curso") and intentos >= 2 and not bloqueado:
        if pendiente:
            return "El portal aún no ha devuelto el formulario. Puedes esperar o decir «cancela»."
        if intentos == 2:
            return "¿Quieres revisar la inscripción, saber algo de esta actividad o buscar otra?"
        return "El formulario no se ha enviado. Puedes pedirme que lo abra o decir «cancela»."
    if motivo == "formulario_disponible" and intentos >= 2 and not bloqueado:
        return "La ficha sigue aquí. Puedo leerte las casillas obligatorias."
    return texto
