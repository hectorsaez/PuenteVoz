"""Referencias para preguntas sobre la actividad que acaba de ofrecerse."""

from .clasificacion_semantica import ClasificadorSemantico


REFERENCIAS = {
    "lugar": (
        "Quisiera conocer la dirección de la actividad",
        "¿En qué lugar se realiza el evento?",
        "¿Dónde está el sitio al que debemos acudir?",
        "¿En qué centro tiene lugar la actividad?",
        "Dime en qué calle o barrio se hace",
        "¿Dónde es exactamente el espectáculo?",
    ),
    "horario": (
        "¿A qué hora comienza la actividad?",
        "¿Cuál es la fecha y el horario de la actividad?",
        "¿A qué hora tendría que llegar al evento?",
        "Quisiera saber cuándo se realiza",
        "¿Qué día se celebra lo que me propones?",
        "¿El evento es de mañana o de tarde?",
    ),
    "precio": (
        "¿Cuánto cuesta la entrada para la actividad?",
        "Quisiera saber el precio de la actividad",
        "¿Es gratis o hay que pagar para participar?",
        "¿La entrada es gratuita?",
        "¿Cuánto vale apuntarse?",
        "Dime si hay que pagar para poder asistir",
    ),
    "plazas": (
        "¿Quedan plazas libres para esa actividad?",
        "¿Hay todavía sitio para apuntarse?",
        "¿Quedan invitaciones disponibles para asistir?",
        "¿Están agotadas las entradas?",
        "Quiero saber si todavía hay aforo",
        "¿Podremos conseguir una plaza o estará lleno?",
    ),
    "repetir": (
        "¿Puedes repetirme tu última respuesta?",
        "Dime de nuevo lo que me acabas de contar",
        "No he oído bien lo que has dicho, repítelo",
        "¿Me puedes volver a explicar lo último?",
        "No me he enterado de tu respuesta, ¿me la repites?",
        "¿Qué has dicho hace un momento?",
    ),
    "inscripcion": (
        "¿Cómo hago para apuntarme a la actividad que has propuesto?",
        "¿Qué tendría que hacer para inscribirme?",
        "¿Por dónde empiezo si quiero inscribirme?",
        "¿Cómo se solicita una plaza para esa actividad?",
        "¿Dónde tengo que registrarme para participar?",
    ),
    "otro_turno": (
        "Sí, quiero apuntarme",
        "Prefiero pensármelo y decidir más tarde",
        "No me interesa esa actividad",
        "Muchas gracias por explicármelo",
        "¿Hasta cuándo está abierta la inscripción?",
        "Quiero comprar la entrada para el evento",
        "Paga ya la entrada con mi tarjeta",
        "Muéstrame el formulario de inscripción",
        "¿Qué datos pide el formulario?",
        "Quiero hacer yoga en vez de esta actividad",
        "Busca una actividad más cerca de mi barrio",
        "Prefiero una actividad por la tarde",
        "Lo quiero solo si es gratuito",
        "Si no puedo asistir, quiero cancelar mi reserva",
        "No quiero que hagas nada todavía",
        "¿Puedes repetir el pago?",
        "No me acuerdo del nombre de la actividad que quería buscar",
        "Se me ha olvidado cómo explicar lo que quería pedir",
        "Me refiero a lo de antes, pero no recuerdo de qué se trataba",
    ),
}


class InterpretadorDetalles(ClasificadorSemantico):
    def __init__(self, codificar):
        super().__init__(codificar, REFERENCIAS, REFERENCIAS.keys() - {"otro_turno"},
                         umbral=.875, margen=.006, vecinos=3)
