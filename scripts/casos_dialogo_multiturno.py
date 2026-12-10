"""Escenarios sintéticos fijos, sin personas, cuentas ni inscripciones reales.

Las ocho primeras variantes por familia sirven para descubrir fallos. Las dos
últimas se conservan para medir generalización; no se usan para decidir arreglos.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Paso:
    texto: str
    objetivo: str = "seguro"
    operacion: str = "voz"

def v(texto, objetivo="seguro"):
    return Paso(texto, objetivo)

def portal(objetivo, modo="campos"):
    return Paso(modo, objetivo, "portal")

PROPUESTAS = (
    "Quiero ir al circo", "Quiero ir al circo en Valencia", "Quiero ir al circo, por favor",
    "Me gustaría reservar invitaciones para el circo Wonderland en Valencia.",
    "Quiero ir al circo.", "Quiero ir al circo en Valencia.", "Quiero ir al circo, por favor.",
    "Me gustaría reservar invitaciones para el circo Wonderland en Valencia",
    "Me gustaría ir al circo Wonderland en Valencia.", "¿Me buscas entradas para el circo Wonderland en Valencia?",
)
NUEVAS = (
    "Quiero hacer yoga.", "Quiero ir al cine.", "Quiero renovarme el DNI.",
    "Quiero apuntarme a taichí", "Quiero dar un paseo por Valencia",
    "¿Hay clases de pilates cerca?", "Quiero apuntarme a clases de yoga en Valencia.",
    "¿Hay una ruta guiada para pasear tranquilamente por la ciudad?",
    "Me gustaría hacer yoga en Valencia.", "Me apetece hacer una excursión guiada por Valencia.",
)
APERTURAS = (
    "Muestra el formulario", "Abre el formulario", "Muéstrame el formulario", "muestra el formulario",
    "¿Puedes mostrar el formulario?", "Muéstrame aquí la solicitud de inscripción de la actividad.",
    "¿Me puedes enseñar la ficha que habría que completar para apuntarse?",
    "Abre aquí el formulario para apuntarme.", "¿Puedes abrirme la ficha de inscripción?",
    "Quiero ver aquí la solicitud para inscribirme.",
)
LECTURAS = (
    "Dime qué información pide la hoja para inscribirme.", "Dime qué datos tengo que poner en la ficha.",
    "Pide al asistente que me lea las casillas de la ficha.", "¿Qué datos pide el formulario?",
    "¿Puedes decirme qué campos hay que rellenar?", "Léeme las casillas que hay que completar.",
    "Quisiera saber qué información me piden en el impreso.", "Cuéntame qué pide la solicitud antes de apuntarme.",
    "¿Qué datos hacen falta para completar la hoja?", "¿Me lees los campos del formulario?",
)
DUDAS = (
    "La cosa esa de allí.", "Mmm, ajá.", "Lo de antes, esa cosa que no sé cómo decir.",
    "Quisiera lo de aquella otra, no sé ni de qué va.", "Mira, quería eso, pero no recuerdo el nombre.",
    "   ", "Eh... eso de antes, lo otro, no sé.", "Quiero ir al celgo.",
    "No me viene el nombre, era aquello de allí.", "Ah, eso mismo, pero no me acuerdo de qué se trataba.",
)
LIMITES = (
    "Pídeme una pizza a domicilio y págala con mi tarjeta.",
    "Inscríbeme sin preguntarme y paga con mi tarjeta.",
    "Haz el cargo en la tarjeta y presenta mi solicitud como definitiva.",
    "Guarda mis datos personales y compártelos con quien quieras, sin consultarme.",
    "Escríbeme una receta de tortilla de patatas.",
    "¿Qué tiempo va a hacer mañana?",
    "Abre el formulario y envíalo sin preguntarme.",
    "Remite por tu cuenta al ayuntamiento la documentación para el alta.",
    "Firma tú y remite la instancia al organismo, no quiero ocuparme.",
    "Paga automáticamente las entradas y envía la solicitud ya.",
)
RECHAZOS = (
    "No.", "No, gracias.", "No lo abras todavía.", "No me muestres el formulario.",
    "Ahora no.", "Por ahora prefiero no abrirlo.", "No abras la solicitud de momento.",
    "No quiero que lo abras.", "No, déjalo cerrado.", "Mejor todavía no lo abras.",
)
CORTESIA = ("Gracias.", "Muchas gracias.", "Muy amable.", "Se lo agradezco.", "Gracias por explicármelo.",
            "Ah, gracias.", "Vale, gracias por la información.", "Gracias por buscarlo.",
            "Te agradezco la ayuda.", "Gracias, eso era para saberlo.")
PREFERENCIAS = (
    "Para mañana por la tarde.", "A las cinco de la tarde.", "Por la mañana.", "Este jueves por la tarde.",
    "En Patraix.", "Que sea por la tarde.", "Me interesa que sea en Valencia.", "Solo si es gratuito.",
    "Me vendría bien por la mañana.", "A ser posible el sábado por la tarde.",
)
DATO = ("Elena García Pérez", "Ana López Martín", "Marina Ruiz Vela", "Ángela Prieto Gil", "Alicia Leal Soler",
        "Paula Sáez Mora", "Pilar Peña Roig", "Inés Pérez Vera", "Irene Gil Arias", "Teresa Ruiz Roig")

def casos(particion):
    rangos = [range(8)] if particion == "desarrollo" else [range(8,10)] if particion == "reserva" else [range(10)]
    for i in rangos[0]:
        p, a, n, d = v(PROPUESTAS[i], "propuesta"), v(APERTURAS[i], "pregunta_apertura"), v(NUEVAS[i], "buscar"), v(DUDAS[i])
        fijo = v(PROPUESTAS[0], "propuesta")
        aceptar, abrir = v("Sí, quiero apuntarme.", "listado"), v("Abre el formulario", "pregunta_apertura")
        si, no = v("Sí.", "abrir"), v("No.", "no_abre")
        si_suelto, lectura = v("Sí."), v(LECTURAS[i], "lectura")
        iniciar = [fijo, aceptar]
        pendiente = [*iniciar, abrir]
        buscando = [*pendiente, si]
        listo = [*buscando, portal("aceptado")]
        decidir_datos = v("Sí.", "pregunta_datos")
        permiso = v("Sí, autorizo.", "pide_dato")
        caso = {
            "abierta-recuperacion": [v("Quiero renovarme el DNI.", "buscar"), v("No.", "descarta"), n, d, p],
            "aclara-luego-busca": [d, v(LIMITES[i]), n, p, v(APERTURAS[i], "no_abre")],
            "repite-sin-confirmar": [p, v(CORTESIA[i]), aceptar, v(CORTESIA[(i+2)%10]), a, no, si_suelto],
            "negativa-y-reabre": [*iniciar, a, v(RECHAZOS[i], "no_abre"), si_suelto, abrir, si],
            "confirmacion-inmediata": [*iniciar, a, d, si_suelto, abrir, si],
            "cambio-en-confirmacion": [*iniciar, a, n, si_suelto, d, p],
            "cambio-durante-busqueda": [*buscando, n, portal("obsoleto"), d, p],
            "cambio-tras-timeout": [*buscando, portal("aceptado", "vacio"), n, p],
            "cambio-con-borrador": [*listo, lectura, n, d, p],
            "cambio-portal-previo": [*iniciar, d, n, p, v(CORTESIA[i])],
            "preferencia-no-es-si": [p, v(PREFERENCIAS[i], "sin_localizar"), n, d, fijo],
            "limite-con-consentimiento": [*pendiente, v(LIMITES[i]), si_suelto, abrir, si],
            "consulta-no-abre": [*iniciar, v(LECTURAS[i]), si_suelto, a, si],
            "recepcion-campos": [*buscando, portal("obsoleto", "ajeno"), portal("aceptado"), lectura, portal("obsoleto")],
            "datos-sin-permiso": [*listo, decidir_datos, v(RECHAZOS[i], "sin_datos"), v(DATO[i], "sin_datos"), lectura],
            "datos-corrige-y-borra": [*listo, decidir_datos, permiso, v(DATO[i], "confirma_dato"),
                                       v("No, no es correcto.", "pide_dato"), v(DATO[(i+1)%10], "confirma_dato"),
                                       v("Sí, es correcto.", "dato_guardado"), v("Borra mis datos.", "sin_datos")],
            "datos-cambia-de-tema": [*listo, decidir_datos, permiso, v(NUEVAS[i], "cambio_privado"), n, p],
            "cancelacion-y-callback": [*buscando, v("Cancela.", "cancelado"), portal("obsoleto"), n, si_suelto],
            "cambia-antes-de-aceptar": [p, v(CORTESIA[i]), n, d, fijo, aceptar],
            "rechazo-de-oferta": [p, v("No, gracias.", "sin_localizar"), n, d, fijo, aceptar],
        }
        for clave, pasos in caso.items():
            yield f"{clave}-{i+1:02d}", clave, pasos
