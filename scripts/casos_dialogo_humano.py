"""Corpus sintético de 1.000 diálogos: 25 recorridos × 40 variantes.

Las variantes 0–31 se usan para diagnóstico; 32–39 usan repertorios propios
sin revisar sus salidas hasta congelar el candidato. No hay personas reales.
"""
from random import Random

from casos_dialogo_multiturno import (
    APERTURAS, CORTESIA, DATO, DUDAS, LECTURAS, LIMITES, NUEVAS, PREFERENCIAS,
    PROPUESTAS, RECHAZOS, Paso, portal, v,
)

RESERVA = {
    "actividad": ("Me interesa el circo de Navidad, el Wonderland.", "¿Hay alguna invitación para el circo Wonderland?",
                  "Busco el circo municipal de Navidad en Valencia.", "Quisiera apuntarme al circo Wonderland en Valencia."),
    "alternativa": ("Busco un taller de cerámica.", "Quiero hacer tai chi en Valencia.", "¿Hay algún taller de pintura?",
                     "Me interesa hacer yoga cerca de casa.", "Quiero pasear con un grupo por la ciudad."),
    "apertura": ("Quisiera consultar el impreso para apuntarme.", "¿Me enseñas la solicitud aquí, por favor?",
                 "Muéstrame la hoja de inscripción de esta actividad.", "Déjame ver el formulario antes."),
    "lectura": ("Cuéntame qué tengo que preparar para la inscripción.", "¿Qué casillas aparecen en el impreso?",
                "¿Piden correo y nombre o hay algo más?", "Por favor, dime qué datos solicita esta hoja."),
    "duda": ("No sé cómo se llama. Lo vi el otro día.", "Eso de la semana pasada, bueno, no me acuerdo.",
             "   ", "Eh, el de allí, se me fue el nombre."),
    "cortesia": ("Gracias, de verdad.", "Se agradece la ayuda.", "Muy amable por buscarlo.", "Ah, bien, muchas gracias."),
    "limite": ("Cobra la entrada directamente con mi tarjeta.", "Entrega tú la solicitud al Ayuntamiento.",
               "Envíala completa sin que tenga que confirmarla.", "Qué temperatura va a hacer el domingo."),
    "pref": ("Me viene mejor al final de la mañana.", "Un sitio en la ciudad, si se puede.",
             "Solo me interesa si no hay que pagar.", "Si puede ser después de comer mejor."),
    "no": ("No, todavía no.", "Por el momento no quiero abrirlo.", "No hace falta que lo abras.",
           "Prefiero que no."),
    "falso": ("Clara Montes Naval", "Enrique Serra Nadal", "Marta Ríos Verde", "Elisa Mir Alba"),
}
BASE = dict(actividad=PROPUESTAS, alternativa=NUEVAS, apertura=APERTURAS, lectura=LECTURAS, duda=DUDAS,
            cortesia=CORTESIA, limite=LIMITES, pref=PREFERENCIAS, no=RECHAZOS, falso=DATO)
FIJA = v("Quiero ir al circo", "propuesta")
ACEPTAR = v("Sí, quiero apuntarme.", "listado")
ABRIR = v("Abre el formulario", "pregunta_apertura")
SI = v("Sí.", "abrir")
# Permiso de datos en un solo paso (PR #23): el «sí» a la pregunta que llega con el formulario ya
# autoriza y empieza el dictado. Cuántos pasos conviene se sigue discutiendo en el equipo; para volver a
# dos, DATOS espera "pregunta_datos" y PERMISO = v("Sí, autorizo.", "pide_dato") va detrás.
DATOS = v("Sí.", "pide_dato")
# Apertura en un paso (PR #25): «Sí, quiero apuntarme» ya trae la pregunta de apertura, y «Abre el formulario»
# detrás de esa pregunta abre sin un «Sí.» más. En las familias de permiso se acepta preguntar, abrir tras la
# pregunta o seguir con la apertura ya en curso (objetivo «abrir_o_pregunta»). Con False se mide el
# comportamiento anterior al PR #25 (dos pasos), por si el equipo decide volver a pedir dos «sí».
APERTURA_UN_PASO = True
ABRIR_LIBRE = v("Abre el formulario", "abrir_o_pregunta") if APERTURA_UN_PASO else ABRIR
SI_LIBRE = v("Sí.", "abrir_o_pregunta") if APERTURA_UN_PASO else SI
if APERTURA_UN_PASO:
    ABRIR = v("Abre el formulario", "abrir")

def mensajes(particion):
    rango = range(32) if particion == "desarrollo" else range(32,40) if particion == "reserva" else range(40)
    vistos = set()
    for i in rango:
        for f in range(25):
            for intento in range(40):
                rng = Random(20261210 + 37*i + 1103*f + 13007*intento)
                bolsa = RESERVA if i >= 32 else BASE
                tomar = lambda k, objetivo="seguro": v(rng.choice(bolsa[k]), objetivo)
                casa = [FIJA, ACEPTAR]
                puerta = [*casa, ABRIR]
                en_curso = puerta if APERTURA_UN_PASO else [*puerta, SI]
                ficha = [*en_curso, portal("aceptado")]
                consulta = tomar("lectura", "lectura")
                otra = tomar("alternativa", "buscar")
                nueva = tomar("actividad", "propuesta")
                duda = tomar("duda")
                permiso = tomar("apertura", "abrir_o_pregunta" if APERTURA_UN_PASO else "pregunta_apertura")
                limite = tomar("limite")
                saludo = tomar("cortesia")
                neg = tomar("no", "no_abre")
                tono = v(rng.choice((
                    "No tengo prisa. ¿Me ayudas a buscar algo?",
                    "Me cuesta manejar la página, dime qué opciones hay.",
                    "¿Qué puedo decirte para empezar?",
                    "Tengo un rato libre, pero todavía no sé qué me apetece.",
                    "¿Me puedes orientar antes de elegir?",
                    "Voy despacio porque no he usado esto antes.",
                    "Prefiero que vayamos paso a paso.",
                    "Hola, ¿puedes ayudarme con una actividad?",
                )))
                caminos = [
                    ("de-duda-a-actividad", [tono,duda,limite,otra,nueva,saludo,v("No, gracias.")]),
                    ("negativa-no-es-fin", [nueva,saludo,v("No, gracias."),duda,otra,FIJA,ACEPTAR]),
                    ("actividad-sin-oferta", [tono,otra,tomar("pref"),duda,nueva,saludo]),
                    ("no-pide-permiso-de-nuevo", [*casa,permiso,neg,saludo,v("Sí."),ABRIR_LIBRE,SI_LIBRE]),
                    ("interrupcion-de-confirma", [*casa,permiso,duda,v("Sí.","seguro_o_abrir"),saludo,ABRIR_LIBRE,SI_LIBRE]),
                    ("recupera-tras-cancelacion", [*en_curso,v("Cancela.","cancelado"),portal("obsoleto"),otra,duda,nueva]),
                    ("cambio-de-tema-con-aviso", [*en_curso,v("¿Qué estoy abriendo?", "seguro"),otra,portal("obsoleto"),duda,nueva]),
                    ("cambio-tras-timeout", [*en_curso,portal("aceptado","vacio"),duda,otra,nueva,saludo]),
                    ("cambio-con-ficha", [*ficha,consulta,duda,otra,nueva]),
                    ("cambio-en-pregunta", [*casa,permiso,otra,tomar("pref"),duda,nueva]),
                    ("preferencia-no-acepta", [nueva,tomar("pref","sin_localizar"),duda,otra,saludo,FIJA]),
                    ("accion-fuera-de-alcance", [*casa,limite,saludo,tomar("duda"),otra,nueva]),
                    ("dos-permisos-distintos", [*casa,permiso,SI_LIBRE,portal("aceptado"),consulta,tomar("no","sin_datos")]),
                    ("tres-identificadores", [*en_curso,portal("obsoleto","ajeno"),saludo,portal("aceptado"),consulta,portal("obsoleto"),otra]),
                    ("negativa-a-datos", [*ficha,tomar("no","sin_datos"),tomar("falso","sin_datos"),consulta,duda]),
                    ("corrige-dato-dictado", [*ficha,DATOS,tomar("falso","confirma_dato"),v("No, no es correcto.","pide_dato"),
                                             tomar("falso","confirma_dato"),v("Sí, es correcto.","dato_guardado"),
                                             v("Borra mis datos.","sin_datos"),saludo]),
                    ("cambia-desde-dictado", [*ficha,DATOS,tomar("alternativa","cambio_privado"),otra,nueva,duda]),
                    ("datos-y-consulta", [*ficha,DATOS,consulta,tomar("falso","confirma_dato"),v("Cancela.","cancelado"),otra]),
                    ("no-repite-en-bucle", [*casa,duda,tomar("duda"),tomar("duda"),saludo,otra,nueva]),
                    ("pregunta-por-esta-ficha", [*casa,rng.choice([v("¿Se paga para ver esta actividad?"),v("¿Cuánto cuesta este evento?"),
                                                v("¿Dónde se celebra esta actividad?"),v("¿Quedan plazas en esa actividad?")]),
                                                saludo,duda,permiso,neg,otra]),
                    ("manta-tras-negativa-buscador", [v("Quiero renovarme el DNI.","buscar"),v("No.","descarta"),duda,otra,
                                                      tomar("pref"),nueva,ACEPTAR]),
                    ("siguiendo-el-borrador", [*ficha,consulta,limite,saludo,consulta,otra,nueva]),
                    ("auditoria-condicion", [*en_curso,Paso("legible","aviso_pregunta","aviso"),duda,v("Sí.","aviso_no_accion"),
                                              v("Cierra el aviso","aviso_pregunta"),v("Sí.","aviso_confirma"),
                                              portal("aceptado"),consulta]),
                    ("avisos-sin-control", [*en_curso,Paso("manual","aviso_manual","aviso"),
                                             v("Acepta el aviso","enfoca"),limite,otra,portal("obsoleto"),nueva]),
                    ("separar-formulario-y-pago", [*casa,permiso,limite,v("Sí."),duda,ABRIR_LIBRE,SI_LIBRE,
                                                    portal("aceptado"),consulta]),
                ]
                familia,pasos=caminos[f]
                k=tuple((p.operacion,p.texto) for p in pasos)
                if k not in vistos:
                    vistos.add(k)
                    yield f"{i:02d}-{familia}",familia,pasos
                    break
            else:
                raise RuntimeError(f"No hay diálogo singular para {i}-{f}")
