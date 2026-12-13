"""Respuestas de voz breves. No cambia la intención, los permisos ni el estado de negocio."""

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
    if motivo == "abstencion_semantica" and texto.startswith("¿Te refieres a "):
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
            return "No me queda claro si quieres ver la ficha o buscar otra actividad. Si es la ficha, di «muéstrame el formulario»."
        return "El formulario no se ha enviado. Puedes pedirme que lo abra o decir «cancela»."
    if motivo == "formulario_disponible" and intentos >= 2 and not bloqueado:
        return "La ficha sigue aquí. Puedo decirte qué datos pide o ayudarte a buscar otra actividad."
    return texto
