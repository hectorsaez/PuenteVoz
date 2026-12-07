"""Datos de ejemplo: frases tal como las entrega un STT (sin puntuación, minúsculas, a veces con errores).

Sustituir por transcripciones reales del ASR cuando las haya.
"""
import pandas as pd

EJEMPLOS: dict[str, list[str]] = {
    "signup": [
        "buenos dias quiero apuntarme al concierto de mañana",
        "oiga me puede inscribir para el baile del sabado",
        "quiero reservar un sitio para la conferencia",
        "apuntame por favor al curso ese de informatica",
        "me gustaria ir a la excursion que hacen el domingo",
        "como puedo hacer para apuntarme al teatro",
        "reserveme dos plazas para el evento de esta tarde",
        "quiero participar en la actividad de los mayores",
        "me apunta usted a la clase de pintura",
        "quisiera inscribirme en el viaje a la montaña",
        "a ver si me puede anotar para el concierto de musica clasica",
        "quiero una plaza para el taller de cocina ese",
        "apuntame al evento que hay mañana por la mañana",
        "me quiero registrar para la charla de salud",
        "por favor guardeme un sitio para la excursión",
        "yo quiero ir a ese festival como me inscribo",
        "anotame para la partida de ajedrez del viernes",
        "necesito apuntarme al curso de aprender a usar el movil",
        "me reserva una plaza para el cine del miercoles",
        "quiero asistir a la reunion de vecinos apuntame",
        "pues eso que me quiero apuntar al evento",
        "a ver si me inscribe para el taller ese de fotografia",
        "reservar una plaza para mi para el sabado",
        "me puede apuntar a la actividad de esta semana",
        "quiero ir al concierto ese que anuncian por la radio"
    ],
    "recommend": [
        "oiga que cosas interesantes hay para hacer estos dias",
        "que me recomienda usted para pasar la tarde",
        "hay algun baile o alguna fiesta este fin de semana",
        "donde podria ir con mis nietos mañana",
        "me gustaria salir un rato que actividades hay",
        "que conciertos tenemos por aqui cerca",
        "hay alguna cosa bonita para visitar el domingo",
        "recomiendeme algun espectaculo que no sea muy caro",
        "que se puede hacer esta tarde por el pueblo",
        "hay alguna actividad para personas mayores",
        "me gustaria ir a escuchar musica en directo",
        "que planes hay para el sabado por la mañana",
        "diganme si hay alguna excursion interesante",
        "busco algo tranquilo para hacer con mi mujer",
        "hay algun evento de esos que son gratuitos",
        "que actividades hay para los niños pequeños",
        "me puede recomendar alguna obra de teatro",
        "donde hay algun concierto de pasodobles",
        "que podemos hacer mañana si hace buen tiempo",
        "hay alguna feria o mercado estos dias",
        "quiero salir de casa pero no se donde ir",
        "que cosas hay organizadas para esta semana",
        "recomiendeme algo que este cerca de donde vivo",
        "hay algun museo que se pueda visitar gratis",
        "que actividades culturales hay por aqui",
        "me gustaria ver algo de musica española",
        "que hay para hacer esta noche sin tener que andar mucho",
        "buscame algun plan para ir con los amigos",
        "que eventos hay para este mes de diciembre",
        "donde puedo llevar a mis nietos el fin de semana"
    ],
    "otro": [
        "buenos dias como funciona esto",
        "hola hola me escucha usted",
        "muchas gracias por su ayuda",
        "no no eso no era lo que queria decir",
        "repitame eso otra vez que no lo he entendido",
        "como se vuelve para atras",
        "uy me he equivocado",
        "esto para que sirve exactamente",
        "no se como se utiliza este aparato",
        "puede hablar un poco mas despacio",
        "que hora tenemos ahora",
        "va a llover mañana por aqui",
        "muchas gracias que tenga usted buen dia",
        "quiero salir de esta pantalla",
        "como puedo borrar lo que he dicho",
        "no funciona esto o soy yo que no me aclaro",
        "espere un momento que estoy pensando",
        "bueno pues nada hasta luego",
        "quien esta hablando conmigo",
        "me he perdido vuelva a empezar",
        "no quiero hacer eso cancelelo",
        "como se sube el volumen de la voz",
        "esto me esta escuchando ahora mismo",
        "a ver voy a intentarlo otra vez",
        "perdone he hablado demasiado bajo",
        "no me reconoce las palabras que digo",
        "donde esta el boton para terminar",
        "puede repetir la ultima informacion",
        "bueno muchas gracias y hasta mañana",
        "adios que vaya bien",
        "quiero escuchar una cancion de las de antes",
        "como se conecta esto al telefono",
        "no se preocupe ya lo intentare otro dia",
        "un momento que no encuentro las gafas",
        "esto es muy complicado para mi",
        "me puede explicar como va todo esto",
        "hola buenas tardes que tal estamos",
        "no queria decir eso queria decir otra cosa",
        "se ha quedado parado el aparato",
        "bueno vamos a ver si ahora funciona"
    ]
}


INTENCIONES = tuple(EJEMPLOS)


def ejemplos() -> pd.DataFrame:
    """Los ejemplos como DataFrame con columnas `texto` e `intent`."""
    return pd.DataFrame([(t, y) for y, ts in EJEMPLOS.items() for t in ts], columns=["texto", "intent"])
