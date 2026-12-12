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
             detallado=False):
    """Hace más útil una repetición sin modificar lo que realmente puede hacer el sistema.

    `detallado`: el texto ya explica el caso concreto (p. ej. el plazo con su fecha) y no se
    sustituye por una fórmula genérica.
    """
    if siguiente or detallado or motivo in {"confirmar_apertura", "confirmar_aviso_municipal"}:
        return texto
    if motivo == "abstencion_semantica" and texto.startswith("¿Te refieres a "):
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
            if motivo == "abstencion_semantica":
                return "No he encontrado una coincidencia segura. ¿Qué tipo de actividad buscas?"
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
        return "No he encontrado una opción que pueda comprobar. ¿Quieres cambiar el lugar, la hora o la actividad?"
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
