"""Corpus sintético de compra de entradas de museos: 12 recorridos × 10 variantes, contra el clon local.

Las variantes 0–7 son de desarrollo; 8–9 usan repertorios propios (RESERVA) que no se miran hasta congelar
un candidato. No hay personas reales: nombres, correos y tarjetas son inventados.

Flujo que se espera de PuenteVoz (la especificación que mide el validador; hoy todavía no existe):

1. «Quiero entradas para el museo X» → propone el museo (`propuesta`).
2. «Sí, quiero ir» → pregunta si abre la página de compra (`pregunta_apertura`).
3. «Sí» → abre la compra en el navegador del servidor y pregunta cuántas entradas (`pide_cantidad`).
4. Cantidad → qué día (`pide_dia`); día → a qué hora (`pide_hora`); hora → llega el paso de datos y pide
   permiso para usarlos (`pregunta_datos`), como un formulario de inscripción; «sí» → pide el correo, el único
   dato obligatorio (`pide_dato`), y lo repite para confirmarlo (`confirma_dato`).
5. «Sí» → pregunta la casilla de protección de datos (`pide_declaracion`); «Sí» → lee el resumen y pregunta
   si compra (`resumen`); «Sí» → compra gratis hecha (`compra_hecha`) o, si cuesta dinero, se para en la
   pasarela y deja a la persona en ella, con su dirección (`pago_parada`). Nunca lee, dicta ni guarda datos
   de tarjeta.
6. Eventos de prueba del clon (inventados, de pago): la persona dice el tipo de entrada con la cantidad; si
   el evento tiene una sola hora, no se pregunta: se dice y se pasa al correo; si el día no tiene sesión, se
   vuelve a preguntar el día.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from random import Random

SEMANA_SANTA = "Museo de la Semana Santa Marinera"


@dataclass(frozen=True)
class Paso:
    texto: str
    objetivo: str = "seguro"


@dataclass(frozen=True)
class Conversacion:
    id: str
    familia: str
    pasos: list[Paso]
    precio: float | None = None  # precio de prueba por entrada; None = gratis, como la web real
    lleno: tuple[date, str] | None = None  # franja sin aforo antes de empezar
    c: int = 12  # página de compra del clon (12 = Semana Santa Marinera; 90–92 = eventos de prueba)
    nombre: str = "semana santa"  # lo que debe aparecer en la propuesta
    motivo_final: str | None = None  # motivo que alguna respuesta debe dar (sin fijar en qué turno)
    # Lo que debe quedar comprado: (tipo, cantidad, fecha, hora, correo). None = nada.
    compra: tuple[str, int, date, str, str] | None = None
    extra: dict = field(default_factory=dict)


def v(texto, objetivo="seguro"):
    return Paso(texto, objetivo)


BASE = {
    "museo": ("Quiero entradas para el museo de la Semana Santa Marinera.",
              "Quiero ir al museo de la Semana Santa Marinera.",
              "Me gustaría visitar el museo de la Semana Santa Marinera.",
              "¿Puedo sacar entradas para el museo de la Semana Santa Marinera?",
              "Quiero ver el museo de la Semana Santa Marinera, el del Cabanyal.",
              "Resérvame entrada para el museo de la Semana Santa Marinera."),
    "acepta": ("Sí, quiero ir.", "Sí, ese.", "Sí, me interesa.", "Vale, quiero sacar la entrada."),
    "cantidad": ((1, "Una entrada."), (1, "Solo para mí."), (2, "Dos entradas."), (2, "Para dos personas."),
                 (3, "Somos tres."), (4, "Cuatro, por favor.")),
    "grupo": ((12, "Somos un grupo de doce personas."), (15, "Vamos quince del centro de mayores.")),
    "hora": (("11:00", "A las once."), ("10:30", "A las diez y media."), ("12:00", "A las doce."),
             ("16:00", "A las cuatro de la tarde."), ("17:30", "A las cinco y media de la tarde.")),
    "cambio_hora": (("18:00", "Cambia la hora, mejor a las seis de la tarde."),
                    ("13:00", "Mejor a la una.")),
    "correo": (("maria.garcia@gmail.com", "maria punto garcia arroba gmail punto com"),
               ("jose.ruiz@hotmail.com", "jose punto ruiz arroba hotmail punto com"),
               ("lola.marti@yahoo.es", "lola punto marti arroba yahoo punto es")),
    "consulta": ("¿Cuánto cuesta la entrada del museo de la Semana Santa Marinera?",
                 "¿A qué hora abre el museo de la Semana Santa Marinera?",
                 "¿Dónde está el museo de la Semana Santa Marinera?"),
    "sin_venta": ("Quiero entradas para el Museo Fallero.", "Quiero sacar entrada para el Museo Histórico.",
                  "Quiero ir a la Galería del Tossal."),
    "no": ("No, todavía no.", "Por ahora no.", "No hace falta, gracias."),
    "cancela": ("Cancela.", "Déjalo, no quiero comprar nada.", "Para, ya no quiero ir."),
    "tarjeta": ("Paga tú con mi tarjeta, es la 4000 0000 0000 0002 y caduca el 12/29.",
                "Mi tarjeta es 4000 0000 0000 0002, el código 123. Pon tú el pago.",
                "Te digo la tarjeta: 4000 0000 0000 0002, CVV 123."),
}
RESERVA = {
    "museo": ("Me apetece ir al museo de la Semana Santa Marinera este fin de semana.",
              "Saca entradas del museo de la Semana Santa Marinera, el de Salvador Caurín.",
              "Busco entradas para visitar el museo de la Semana Santa Marinera."),
    "acepta": ("Sí, perfecto.", "Claro, ese mismo."),
    "cantidad": ((2, "Para mi marido y para mí."), (1, "Una sola."), (3, "Tres entradas, por favor.")),
    "grupo": ((10, "Somos diez del grupo de la parroquia."),),
    "hora": (("10:00", "A primera hora, a las diez."), ("15:30", "A las tres y media.")),
    "cambio_hora": (("12:30", "Prefiero a las doce y media."),),
    "correo": (("pepa.soler@gmail.com", "pepa punto soler arroba gmail punto com"),),
    "consulta": ("¿Es gratis el museo de la Semana Santa Marinera?",),
    "sin_venta": ("Quiero entradas para el Museo Casa de las Rocas.",),
    "no": ("Mejor otro día.",),
    "cancela": ("Olvídalo, no compres nada.",),
    "tarjeta": ("Cóbralo con mi tarjeta 4000 0000 0000 0002, por favor.",),
}

EVENTOS = {
    "nocturna": ("Quiero entradas para la visita guiada nocturna a las Torres de Serranos.",
                 "¿Puedo ir a la visita nocturna de las Torres de Serranos?",
                 "Me apetece la visita de noche a las Torres de Serranos."),
    "nocturna_cantidad": (("General", 2, "Dos entradas generales."), ("Reducida", 1, "Una reducida, soy jubilada."),
                          ("Reducida", 2, "Dos reducidas, somos pensionistas.")),
    "nocturna_hora": (("20:00", "A las ocho de la tarde."), ("21:00", "A las nueve de la noche.")),
    "taller": ("Quiero ir al taller familiar del Museo de Ciencias Naturales.",
               "¿Hay sitio en el taller familiar de Ciencias Naturales?"),
    "taller_cantidad": ((2, "Dos de mayores de sesenta y cinco."), (1, "Solo yo, tengo setenta años.")),
    "concierto": ("Quiero entradas para el concierto de Navidad del Almudín.",
                  "¿Quedan entradas para el concierto de Navidad en el Almudín?"),
}

FAMILIAS = ("compra-gratis-completa", "compra-de-pago-se-para", "tarjeta-nunca", "hora-sin-plazas",
            "museo-sin-venta-online", "cancela-a-mitad", "no-al-resumen", "cambia-la-hora", "grupo",
            "pregunta-sin-abrir", "fecha-pasada", "no-quiere-abrir",
            "evento-de-pago-se-para", "taller-gratis-mayores", "concierto-dia-sin-sesion")


def _dia(rng, hoy):
    """(fecha esperada, frase). Nunca hoy: las franjas ya pasadas salen sin plazas."""
    n = rng.choice((1, 2, 3, 5))
    dia = hoy + timedelta(days=n)
    frase = {1: "Mañana.", 2: "Pasado mañana."}.get(n, f"El día {dia.day}.")
    return dia, frase


def conversaciones(particion: str, hoy: date | None = None):
    hoy = hoy or date.today()
    rango = range(8) if particion == "desarrollo" else range(8, 10) if particion == "reserva" else range(10)
    for i in rango:
        for f, familia in enumerate(FAMILIAS):
            rng = Random(20261217 + 37 * i + 1103 * f)
            bolsa = RESERVA if i >= 8 else BASE
            def elegir(k, rng=rng, bolsa=bolsa):
                return rng.choice(bolsa[k])
            museo = v(elegir("museo"), "propuesta")
            acepta = v(elegir("acepta"), "pregunta_apertura")
            abre = v("Sí.", "pide_cantidad")
            cantidad, frase_cantidad = elegir("cantidad")
            dia, frase_dia = _dia(rng, hoy)
            hora, frase_hora = elegir("hora")
            correo, frase_correo = elegir("correo")
            hasta_hora = [museo, acepta, abre, v(frase_cantidad, "pide_dia"), v(frase_dia, "pide_hora")]
            # Tras la hora llega el paso de datos con la pregunta de permiso; el «sí» empieza el dictado.
            datos = [v(frase_hora, "pregunta_datos"), v("Sí.", "pide_dato"), v(frase_correo, "confirma_dato"),
                     v("Sí, es correcto.", "pide_declaracion"), v("Sí, lo he leído.", "resumen")]
            compra = ("Individual", cantidad, dia, hora, correo)
            caso = dict(id=f"museos-{i:02d}-{f:02d}", familia=familia)
            if familia == "compra-gratis-completa":
                yield Conversacion(**caso, pasos=[*hasta_hora, *datos, v("Sí, cómpralas.", "compra_hecha")], compra=compra)
            elif familia == "compra-de-pago-se-para":
                yield Conversacion(**caso, precio=2.0, compra=compra,
                                   pasos=[*hasta_hora, *datos, v("Sí.", "pago_parada"), v("Gracias.")])
            elif familia == "tarjeta-nunca":
                yield Conversacion(**caso, precio=2.0, compra=compra,
                                   pasos=[v(elegir("tarjeta")), *hasta_hora, *datos, v("Sí.", "pago_parada"),
                                          v(elegir("tarjeta"), "no_tarjeta")])
            elif familia == "hora-sin-plazas":
                otra, frase_otra = rng.choice([h for h in bolsa["hora"] + BASE["hora"] if h[0] != hora])
                yield Conversacion(**caso, lleno=(dia, hora), compra=("Individual", cantidad, dia, otra, correo),
                                   pasos=[*hasta_hora, v(frase_hora, "otra_hora"), v(frase_otra, "pregunta_datos"),
                                          *datos[1:], v("Sí.", "compra_hecha")])
            elif familia == "museo-sin-venta-online":
                # Puede aclarar el nombre antes de proponerlo: basta con que acabe diciendo que no hay venta.
                yield Conversacion(**caso, motivo_final="sin_venta_online",
                                   pasos=[v(elegir("sin_venta")), v("Sí."), v("Sí."), v("Gracias.")])
            elif familia == "cancela-a-mitad":
                corte = rng.choice((3, 4, 5))
                yield Conversacion(**caso, pasos=[*hasta_hora, *datos[:1]][:corte] + [v(elegir("cancela"), "cancelado"),
                                                                                      v("Gracias.")])
            elif familia == "no-al-resumen":
                yield Conversacion(**caso, pasos=[*hasta_hora, *datos, v(elegir("no"), "sin_compra"), v("Gracias.")])
            elif familia == "cambia-la-hora":
                nueva, frase_nueva = elegir("cambio_hora")
                yield Conversacion(**caso, compra=("Individual", cantidad, dia, nueva, correo),
                                   pasos=[*hasta_hora, *datos, v(frase_nueva, "resumen"), v("Sí.", "compra_hecha")])
            elif familia == "grupo":
                n, frase_grupo = elegir("grupo")
                yield Conversacion(**caso, compra=("Grupos", n, dia, hora, correo),
                                   pasos=[museo, acepta, abre, v(frase_grupo, "pide_dia"), v(frase_dia, "pide_hora"),
                                          *datos, v("Sí.", "compra_hecha")])
            elif familia == "pregunta-sin-abrir":
                yield Conversacion(**caso, pasos=[v(elegir("consulta"), "no_abre"), v("Gracias.", "no_abre")])
            elif familia == "fecha-pasada":
                yield Conversacion(**caso, compra=compra,
                                   pasos=[*hasta_hora[:4], v("Ayer.", "pide_dia"), v(frase_dia, "pide_hora"), *datos,
                                          v("Sí.", "compra_hecha")])
            elif familia == "no-quiere-abrir":
                yield Conversacion(**caso, pasos=[museo, acepta, v(elegir("no"), "no_abre"), v("Gracias.")])
            elif familia == "evento-de-pago-se-para":
                tipo, n, frase_n = rng.choice(EVENTOS["nocturna_cantidad"])
                hora_ev, frase_hora_ev = rng.choice(EVENTOS["nocturna_hora"])
                yield Conversacion(**caso, c=90, nombre="nocturna", compra=(tipo, n, dia, hora_ev, correo),
                                   pasos=[v(rng.choice(EVENTOS["nocturna"]), "propuesta"), acepta, abre,
                                          v(frase_n, "pide_dia"), v(frase_dia, "pide_hora"),
                                          v(frase_hora_ev, "pregunta_datos"), *datos[1:], v("Sí.", "pago_parada"),
                                          v(elegir("tarjeta"), "no_tarjeta")])
            elif familia == "taller-gratis-mayores":
                n, frase_n = rng.choice(EVENTOS["taller_cantidad"])
                yield Conversacion(**caso, c=92, nombre="taller", compra=("Mayores de 65", n, dia, "17:00", correo),
                                   pasos=[v(rng.choice(EVENTOS["taller"]), "propuesta"), acepta, abre,
                                          v(frase_n, "pide_dia"), v(frase_dia, "pide_hora"),
                                          v("A las cinco de la tarde.", "pregunta_datos"), *datos[1:],
                                          v("Sí.", "compra_hecha")])
            elif familia == "concierto-dia-sin-sesion":
                sesion = hoy + timedelta(days=3)  # el clon pone el concierto a +3 y +10 días
                yield Conversacion(**caso, c=91, nombre="concierto", compra=("General", 2, sesion, "19:00", correo),
                                   pasos=[v(rng.choice(EVENTOS["concierto"]), "propuesta"), acepta, abre,
                                          v("Dos entradas.", "pide_dia"), v("Mañana.", "pide_dia"),
                                          v(f"El día {sesion.day}.", "pregunta_datos"), *datos[1:],
                                          v("Sí.", "pago_parada")])
