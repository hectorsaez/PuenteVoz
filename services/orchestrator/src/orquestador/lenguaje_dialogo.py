"""Referencias breves ligadas al diálogo y redacción de las respuestas de voz."""

import re


REFERENCIA_FORMULARIO = re.compile(
    r"(?:por favor )?(?:(?:muestra|ensena|abre|trae)(?:me)?l[ao]|"
    r"(?:puedes|podrias|quiero) (?:mostrar|ensenar|abrir|traer|ver)(?:me)?l[ao]|"
    r"(?:me )?l[ao] (?:puedes|podrias) (?:mostrar|ensenar|abrir|traer))(?: por favor)?"
)
PREGUNTA_CAMPOS = re.compile(
    r"(?:(?:me puedes decir|dime) )?que (?:datos|campos|casillas|informacion) "
    r"(?:pide|solicita|requiere|hay)(?: (?:el|la) (?:formulario|ficha|solicitud))?(?: por favor)?"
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
PETICION_ABIERTA = re.compile(
    r"(?:por favor )?(?:recomiendame|sugiereme|proponme|(?:me )?(?:puedes|podrias) "
    r"(?:recomendar|sugerir|proponer)(?:me)?|(?:quiero|quisiera|me gustaria|busco)(?: hacer)?) "
    r"(?:una|alguna) actividad" + SUFIJO_PREFERENCIA + r"(?: por favor)?"
)
CAMPOS_PREFERENCIA = {
    "ubicacion": "¿Qué barrio, distrito o centro te viene mejor? También puedes decir un código postal o «cualquier zona».",
    "horario": "¿Te viene mejor por la mañana o por la tarde? Puedes decir «cualquier horario».",
}
PREFERENCIA_LIBRE = re.compile(
    r"(?:(?:me da igual (?:el |la )?|cualquier )(?P<campo>zona|barrio|distrito|centro|municipio|ciudad|horario)|"
    r"me da igual|indiferente|cualquiera|sin preferencias?)(?: por favor)?"
)
PREFIJO_ACTIVIDAD = re.compile(
    r"^(?:busco|recomiendame|sugiereme|proponme)\b|\b(?:quiero|quisiera|me gustaria|prefiero) "
    r"(?:un[ao]?|hacer|practicar|buscar|ver|visitar|asistir|participar|reservar|"
    r"(?:ir|apuntarme|inscribirme) (?:a|al|de|en))\b"
)
PREGUNTA_LUGAR = re.compile(r"(?:dime )?(?:donde (?:es|se hace|se celebra)|(?:en )?que (?:centro|lugar)|cual es la direccion)")
PREGUNTA_HORARIO = re.compile(r"(?:dime )?(?:a que hora(?: es| empieza)?|cuando (?:es|empieza)|que horario tiene)")
CATEGORIA_ACTIVIDAD = re.compile(
    r"(?:quiero |quisiera |me gustaria |prefiero |busco |mejor )?(?:hacer )?"
    r"(?:algo de |un |una actividad de )?(deporte|cultura|taller(?:es)?)"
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


def para_voz(texto, motivo, siguiente, estado, intentos, *, pendiente=False, bloqueado=False):
    """Hace más útil una repetición sin modificar lo que realmente puede hacer el sistema."""
    if siguiente or motivo in {"confirmar_apertura", "confirmar_aviso_municipal"}:
        return texto
    if motivo == "abstencion_semantica" and (texto.startswith("¿Te refieres a ") or intentos <= 1):
        return texto
    if motivo == "peticion_fuera_de_alcance":
        return "Con eso no puedo ayudarte. Puedo buscar actividades o guiarte para revisar un formulario."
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
        if intentos <= 1:
            return "No he entendido qué buscas. ¿Me dices el nombre de la actividad o del trámite?"
        if intentos == 2:
            return "Vamos paso a paso. Dime solo qué quieres hacer; el lugar y la hora los vemos después."
        return "Si no recuerdas el nombre, dime si buscas una actividad o un trámite. También podemos empezar de nuevo."
    if motivo in REPARACIONES and estado == "espera_aceptacion" and intentos >= 2:
        if intentos == 2:
            return "No sé si te interesa mi propuesta. Puedes decir que sí, que no, o decirme qué otra cosa buscas."
        return "No voy a elegir por ti. Si quieres buscar otra cosa, dime cuál."
    if motivo in SIN_RESULTADO:
        if intentos >= 2:
            return ("Tampoco he encontrado una opción comprobada. Podemos probar en otro horario, otro lugar "
                    "o buscar una actividad diferente.")
        if motivo == "plazo_cerrado":
            return "La inscripción para esa actividad ya cerró. Puedo buscarte otra."
        if motivo == "plazo_no_abierto":
            return "La inscripción todavía no ha empezado. Si quieres, podemos buscar algo que esté abierto."
        if motivo == "restriccion_no_soportada":
            return "No puedo comprobar ese requisito. Si quieres, dime qué otra opción te serviría."
        return ("No he encontrado una opción que pueda comprobar. "
                "¿Puedes repetir el nombre o describirme la actividad?")
    if motivo == "bloqueo_municipal" and intentos >= 2:
        if intentos == 2:
            return "El aviso sigue pendiente. Puedes pedirme que te lleve al portal para revisarlo."
        return "Si prefieres dejarlo, di «cancela». No he aceptado nada en tu nombre."
    if motivo in ("listado_municipal", "formulario_en_curso") and intentos >= 2 and not bloqueado:
        if pendiente:
            return "El portal aún no ha devuelto el formulario. Puedes esperar o decir «cancela»."
        if intentos == 2:
            return "No me queda claro si quieres ver la ficha o buscar otra actividad. Si es la ficha, di «muéstrame el formulario»."
        return "El formulario no se ha enviado. Puedes pedirme que lo abra o decir «cancela»."
    if motivo == "formulario_disponible" and intentos >= 2 and not bloqueado:
        return "La ficha sigue aquí. Puedo leerte todos los campos."
    return texto
