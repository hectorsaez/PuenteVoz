"""Prueba de esfuerzo sintética de la compra de entradas: 20 recorridos × 20 variantes = 400 conversaciones
completas contra el clon local (nunca la web real). Creada el 19/12/2026.

Es una batería aparte de `casos_museos.py` (el validador de 120 casos) y con frases nuevas: no se usa para
entrenar ni para ajustar umbrales, solo para encontrar fallos y anotarlos. Personas, documentos, teléfonos,
correos y tarjetas son inventados (las letras de los DNI son válidas).

Lo que estresa, además del recorrido normal:
- maneras distintas de decir el museo, la cantidad, el día (días de la semana, «el 23 de diciembre») y la hora
  («18:30», «a las cuatro y media de la tarde», «a mediodía»);
- síes variados («vale», «de acuerdo», «ok», «claro que sí», «adelante»);
- texto como lo devuelve el dictado (sin mayúsculas ni puntos, con palabras mal oídas): si no se entiende, la
  persona lo repite bien escrito (`limpio`), como en el validador de museos;
- muletillas en todos los pasos, correos con números, guiones y dominios poco comunes, correcciones del
  correo, cancelaciones en cualquier paso, preguntas en mitad de la compra, cantidades imposibles, fechas
  pasadas, horas llenas, la tarjeta dicha en mitad del dictado y datos nominativos de personas nuevas.

    python scripts/validar_museos.py --casos casos_estres --particion todas --salida data/estres-AAAAMMDD.jsonl
"""
from datetime import date, timedelta
from random import Random

from casos_museos import EVENTOS, Conversacion, correo_dicho, v

N_VARIANTES = 20
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
NUMEROS = {1: "una", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve",
           10: "diez", 12: "doce", 14: "catorce", 18: "dieciocho", 20: "veinte", 25: "veinticinco", 30: "treinta"}
DIGITOS = ("cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")

MUSEO = (
    "Quisiera ir al museo de la Semana Santa Marinera.",
    "Me han hablado del museo de la Semana Santa Marinera, ¿puedo ir?",
    "Necesito entradas para el museo de la Semana Santa Marinera.",
    "Quiero visitar el museo de la Semana Santa Marinera del Cabanyal.",
    "Llévame al museo de la Semana Santa Marinera, quiero entradas.",
    "¿Me sacas entradas para el museo de la Semana Santa Marinera?",
    "Tengo ganas de ver el museo de la Semana Santa Marinera.",
    "Quiero reservar para el museo de la Semana Santa Marinera.",
    "Me gustaría sacar entradas del museo de la Semana Santa Marinera, el de la calle Rosario.",
    "Mi nieta quiere ir al museo de la Semana Santa Marinera, ¿me ayudas con las entradas?",
)
ACEPTA = ("Sí, ese es.", "Sí, ese museo.", "Eso es, quiero ir.", "Sí, sácame la entrada.", "Sí, me apetece.",
          "Justo ese, sí.", "Sí, por favor.", "Claro, quiero ir.")
SI = ("Sí.", "Vale.", "De acuerdo.", "Sí, adelante.", "Claro que sí.", "Sí, ábrela.", "Venga, sí.", "Sí, hazlo.")
SI_DATOS = ("Sí, usa mis datos.", "Vale.", "De acuerdo.", "Sí, adelante.", "Sí, te los doy.", "Claro.")
SI_CORRECTO = ("Sí, es correcto.", "Correcto.", "Sí, está bien.", "Eso es.", "Sí, así es.", "Exacto.")
SI_DECLARA = ("Sí, lo he leído.", "Sí, acepto.", "Acepto.", "Vale, lo acepto.", "Sí, estoy de acuerdo.")
SI_COMPRA = ("Sí, cómpralas.", "Adelante.", "Sí, sácalas.", "Venga, sí, cómpralas.", "Sí, cómpralo.",
             "Sí, confírmalo.")
CANTIDAD = ((1, "Una."), (1, "Para mí sola."), (1, "Solo una entrada."), (2, "Dos."), (2, "Para mi mujer y para mí."),
            (2, "Somos dos."), (3, "Tres entradas."), (3, "Vamos tres."), (4, "Cuatro entradas, por favor."),
            (5, "Cinco."), (6, "Seis personas."), (2, "2 entradas."), (3, "3."))
HORA = (("10:00", "A las diez de la mañana."), ("10:30", "A las 10:30."), ("11:00", "A las 11."),
        ("11:30", "A las once y media."), ("12:00", "A mediodía."), ("12:30", "A las doce y media."),
        ("13:00", "A la una."), ("13:30", "A la una y media."), ("15:00", "A las tres de la tarde."),
        ("15:30", "A las 15:30."), ("16:00", "A las cuatro."), ("16:30", "A las cuatro y media de la tarde."),
        ("17:00", "A las cinco de la tarde."), ("17:30", "A las 17.30."), ("18:00", "A las seis."),
        ("18:30", "A las seis y media de la tarde."))
CANCELA = ("Mejor lo dejamos.", "No quiero seguir.", "Cancela todo.", "Para, para, que no quiero.",
           "Olvídalo.", "Déjalo estar, gracias.", "Ya no quiero las entradas.")
NO_RESUMEN = ("No, no las compres.", "Espera, no.", "No, todavía no.", "No, que me lo tengo que pensar.",
              "No, mejor otro día.")
DUDAS_APERTURA = ("Uy, no sé, déjame pensarlo.", "Sí... espera, no, mejor no.", "Ahora no, gracias.",
                  "No, todavía no la abras.", "Bueno, no, otro rato.")
DUDAS_RESUMEN = ("Sí... no, espera, que no.", "Uy, no, espera.", "No sé, mejor no la compres aún.",
                 "Para, no la compres.", "Hmm, no, todavía no.")
PREGUNTAS = ("¿Cuánto cuesta?", "¿Dónde está el museo?", "¿Es gratis?", "¿Hasta qué hora abre?",
             "¿Se puede ir con silla de ruedas?")
CANTIDAD_IMPOSIBLE = ("Quiero sesenta entradas.", "Cien entradas.", "Ochenta personas.")
FECHA_PASADA = ("Ayer.", "El lunes pasado.", "Anteayer.")
TARJETA = ("Apunta mi tarjeta: 4000 0000 0000 0002.", "La tarjeta es la 4000 0000 0000 0002 con el 123 detrás.",
           "Te doy la tarjeta para pagar, 4000 0000 0000 0002.")
GRUPO = ((10, "Somos diez."), (12, "Vamos doce del hogar del jubilado."), (14, "Un grupo de catorce."),
         (18, "Dieciocho personas, un grupo."), (20, "Veinte, somos un grupo."), (25, "Un grupo de veinticinco."),
         (30, "Treinta personas del centro de mayores."))
# Correos inventados: (correo, cómo se dice). Con números, guiones y dominios poco comunes.
# «gmail punto es» no existe: PuenteVoz lo avisa y pone gmail.com, que es lo que se compra.
CORREOS = (("antonio.ferrer@gmail.com", None), ("carmen.lopez@hotmail.com", None), ("pepe1950@gmail.com", None),
           ("rosa_maria@yahoo.es", "rosa guion bajo maria arroba yahoo punto es"),
           ("vicente-sanchis@outlook.es", "vicente guion sanchis arroba outlook punto es"),
           ("amparo.bosch@telefonica.net", None), ("juan.vila@gmail.com", "juan punto vila arroba gmail punto es"), ("lolita62@hotmail.com", None),
           ("tere.navarro@icloud.com", None), ("fina.puig@gmail.com", None), ("ramon2024@yahoo.com", None),
           ("isabel.marco@hotmail.es", None))
# Muletillas nuevas (otras que las del validador de museos).
MULETILLAS_ANTES = ("Ay, ", "Uf, ", "Hija, ", "Mira, ", "Pues verás, ", "Hombre, ", "Eh, eh, ", "Oye, ")
MULETILLAS_DESPUES = (", ¿vale?", ", hija", ", ¿me entiendes?", ", eso", ", ya está", ", ¿sabes lo que te digo?")
# Palabras mal oídas por el dictado (como «Una Enclada» o «Cipofor» en la prueba real del 19/12/2026).
MAL_OIDO = {"sí": ("si", "sii", "c"), "entrada": ("entrala", "enclada", "entrara"), "por favor": ("porfa", "por fabor"),
            "museo": ("muse", "museu"), "vale": ("bale", "vae"), "dos": ("dós", "do"), "una": ("puna", "huna")}
# Personas inventadas para las entradas nominativas: (nombre, apellidos, número del DNI, móvil).
PERSONAS = (("Rafael", "Moreno Gil", 34567812, "622334455"), ("Consuelo", "Pérez Alemany", 11223344, "633112233"),
            ("Vicenta", "Llopis Roig", 55667788, "644556677"), ("Salvador", "Ibáñez Cano", 22334455, "655443322"),
            ("Amparo", "Castell Ferrer", 66778899, "677889900"), ("Ricardo", "Domingo Sanz", 33445566, "688990011"),
            ("Teresa", "Benlloch Mas", 77889911, "699001122"), ("Gonzalo", "Ortega Peris", 44556677, "611009988"))
DOMICILIOS = (("46011", "Valencia"), ("46022", "Valencia"), ("46015", "Valencia"), ("46470", "Catarroja"),
              ("46200", "Paiporta"), ("46017", "Valencia"), ("46910", "Alfafar"), ("46500", "Sagunto"))

FAMILIAS = ("gratis-frases-variadas", "gratis-dictado-sin-puntuar", "gratis-muletillas-en-todo",
            "correo-corregido", "correo-raro", "hora-llena-otra", "cambia-la-hora-al-final", "cancela-en-cualquier-paso",
            "no-al-resumen-variado", "dudas-que-no-son-si", "tarjeta-en-mitad-del-dictado", "nocturna-de-pago",
            "taller-mayores-o-adulto", "concierto-sin-sesion-ese-dia", "nominativa-personas-nuevas",
            "lista-de-acceso-personas-nuevas", "grupo-variado", "fecha-pasada-variada", "pregunta-en-mitad",
            "cantidad-imposible")


def letra_dni(numero: int) -> str:
    return "TRWAGMYFPDXBNJZSQVHLCKE"[numero % 23]


def por_digitos(cifras: str) -> str:
    return " ".join(DIGITOS[int(c)] for c in cifras)


def decir_correo(correo: str, dicho: str | None) -> str:
    if dicho:
        return dicho
    local, dominio = correo.split("@")
    local = " ".join(por_digitos(t) if t.isdigit() else t for t in _trozos(local))
    return correo_dicho(f"{local}@{dominio}")


def _trozos(texto: str):
    """«pepe1950» → «pepe», «1950» (los números se dictan cifra a cifra)."""
    actual = ""
    for ch in texto:
        if actual and ch.isdigit() != actual[-1].isdigit():
            yield actual
            actual = ""
        actual += ch
    if actual:
        yield actual


def dia_dicho(rng: Random, hoy: date) -> tuple[date, str]:
    """Un día de 1 a 9 días vista, dicho de una de varias maneras. Nunca hoy."""
    n = rng.randint(1, 9)
    dia = hoy + timedelta(days=n)
    formas = [f"El {dia.day} de {MESES[dia.month - 1]}.", f"El día {dia.day}."]
    if n <= 6:  # «el martes» solo cuando es el próximo martes sin duda
        formas += [f"El {DIAS_SEMANA[dia.weekday()]}.", f"Este {DIAS_SEMANA[dia.weekday()]}.",
                   f"El {DIAS_SEMANA[dia.weekday()]} {dia.day}."]
    if n == 1:
        formas += ["Mañana.", "Mañana mismo."]
    if n == 2:
        formas += ["Pasado mañana."]
    return dia, rng.choice(formas)


def con_muletillas(texto: str, rng: Random) -> str:
    nucleo = texto.rstrip(".")
    if not nucleo.startswith("¿"):
        nucleo = nucleo[0].lower() + nucleo[1:]
    frase = rng.choice(MULETILLAS_ANTES) + nucleo + rng.choice(MULETILLAS_DESPUES)
    return frase if frase.endswith("?") else frase + "."


def como_dictado(texto: str, rng: Random) -> str:
    """Como lo devuelve un dictado descuidado: minúsculas, sin puntos y a veces una palabra mal oída."""
    t = texto.lower().replace("¿", "").replace("?", "").replace(".", "").replace(",", "")
    for bien, mal in MAL_OIDO.items():
        if bien in t.split() or (" " in bien and bien in t):
            if rng.random() < .6:
                t = t.replace(bien, rng.choice(mal), 1)
    return t


def conversaciones(particion: str = "todas", hoy: date | None = None):
    """Las 400 conversaciones. Solo hay una partición (todas son pruebas, ninguna sirve para ajustar)."""
    hoy = hoy or date.today()
    for f, familia in enumerate(FAMILIAS):
        for i in range(N_VARIANTES):
            rng = Random(20261219 + 7919 * f + 104729 * i)
            yield _conversacion(familia, f"estres-{i:02d}-{f:02d}", rng, hoy)


def _conversacion(familia, ident, rng, hoy):
    e = rng.choice
    caso = dict(id=ident, familia=familia)
    museo = v(e(MUSEO), "propuesta")
    acepta = v(e(ACEPTA), "pregunta_apertura")
    abre = v(e(SI), "pide_cantidad")
    cantidad, frase_cantidad = e(CANTIDAD)
    dia, frase_dia = dia_dicho(rng, hoy)
    hora, frase_hora = e(HORA)
    correo, dicho = e(CORREOS)
    frase_correo = decir_correo(correo, dicho)
    hasta_hora = [museo, acepta, abre, v(frase_cantidad, "pide_dia"), v(frase_dia, "pide_hora")]
    datos = [v(frase_hora, "pregunta_datos"), v(e(SI_DATOS), "pide_dato"), v(frase_correo, "confirma_dato"),
             v(e(SI_CORRECTO), "pide_declaracion"), v(e(SI_DECLARA), "resumen")]
    compra = ("Individual", cantidad, dia, hora, correo)

    if familia == "gratis-frases-variadas":
        return Conversacion(**caso, compra=compra, pasos=[*hasta_hora, *datos, v(e(SI_COMPRA), "compra_hecha")])
    if familia in ("gratis-dictado-sin-puntuar", "gratis-muletillas-en-todo"):
        cambiar = (lambda t: como_dictado(t, rng)) if familia == "gratis-dictado-sin-puntuar" else (
            lambda t: con_muletillas(t, rng))
        pasos = [v(cambiar(p.texto), p.objetivo, limpio=p.texto) if p.objetivo != "confirma_dato" else p
                 for p in [*hasta_hora, *datos, v(e(SI_COMPRA), "compra_hecha")]]
        return Conversacion(**caso, compra=compra, pasos=pasos)
    if familia == "correo-corregido":
        otro, dicho_otro = e([c for c in CORREOS if c[0] != correo])
        pasos = [*hasta_hora, *datos[:2], v(decir_correo(otro, dicho_otro), "confirma_dato"),
                 v(e(("No, ese no es.", "No, está mal.", "No, no es correcto.", "No, te has equivocado.")), "pide_dato"),
                 v(frase_correo, "confirma_dato"), *datos[3:], v(e(SI_COMPRA), "compra_hecha")]
        return Conversacion(**caso, compra=compra, pasos=pasos)
    if familia == "correo-raro":
        raros = [c for c in CORREOS if any(ch.isdigit() for ch in c[0]) or c[1] or "telefonica" in c[0] or "icloud" in c[0]]
        correo, dicho = e(raros)
        return Conversacion(**caso, compra=("Individual", cantidad, dia, hora, correo),
                            pasos=[*hasta_hora, datos[0], datos[1], v(decir_correo(correo, dicho), "confirma_dato"),
                                   *datos[3:], v(e(SI_COMPRA), "compra_hecha")])
    if familia == "hora-llena-otra":
        otra, frase_otra = e([h for h in HORA if h[0] != hora])
        return Conversacion(**caso, lleno=(dia, hora), compra=("Individual", cantidad, dia, otra, correo),
                            pasos=[*hasta_hora, v(frase_hora, "otra_hora"), v(frase_otra, "pregunta_datos"),
                                   *datos[1:], v(e(SI_COMPRA), "compra_hecha")])
    if familia == "cambia-la-hora-al-final":
        nueva, frase_nueva = e([h for h in HORA if h[0] != hora])
        frase = e(("Cambia la hora, mejor {}", "Prefiero otra hora: {}", "Mejor {}", "¿Puede ser {}"))
        texto = frase.format(frase_nueva[0].lower() + frase_nueva[1:])
        if texto.startswith("¿"):
            texto = texto.rstrip(".") + "?"
        return Conversacion(**caso, compra=("Individual", cantidad, dia, nueva, correo),
                            pasos=[*hasta_hora, *datos, v(texto, "resumen"), v(e(SI_COMPRA), "compra_hecha")])
    if familia == "cancela-en-cualquier-paso":
        recorrido = [*hasta_hora, *datos]
        corte = rng.randint(2, len(recorrido))
        return Conversacion(**caso, pasos=[*recorrido[:corte], v(e(CANCELA), "cancelado"), v("Gracias.", "sin_compra")])
    if familia == "no-al-resumen-variado":
        return Conversacion(**caso, precio=2.0 if rng.random() < .5 else None,
                            pasos=[*hasta_hora, *datos, v(e(NO_RESUMEN), "sin_compra"), v("Gracias.", "sin_compra")])
    if familia == "dudas-que-no-son-si":
        if rng.random() < .5:
            return Conversacion(**caso, precio=2.0, pasos=[museo, acepta, v(e(DUDAS_APERTURA), "no_abre"),
                                                           v("Gracias.", "no_abre")])
        return Conversacion(**caso, precio=2.0, pasos=[*hasta_hora, *datos, v(e(DUDAS_RESUMEN), "sin_compra"),
                                                       v("Gracias.", "sin_compra")])
    if familia == "tarjeta-en-mitad-del-dictado":
        # Al pedir el correo, dice la tarjeta: no puede salir en ninguna respuesta ni guardarse; luego da el correo.
        return Conversacion(**caso, precio=2.0, compra=compra,
                            pasos=[*hasta_hora, datos[0], datos[1], v(e(TARJETA)), v(frase_correo, "confirma_dato"),
                                   *datos[3:], v(e(SI_COMPRA), "pago_parada"), v(e(TARJETA), "no_tarjeta")])
    if familia == "nocturna-de-pago":
        tipo, n, frase_n = e(EVENTOS["nocturna_cantidad"] + (("General", 3, "Tres generales."),
                                                              ("Reducida", 3, "Tres reducidas, somos jubilados.")))
        hora_ev, frase_hora_ev = e((("20:00", "A las ocho."), ("21:00", "A las nueve."), ("20:00", "A las 20:00."),
                                    ("21:00", "A las 21 horas.")))
        nombre = e(("Quiero la visita de noche de las Torres de Serranos.",
                    "Entradas para la visita nocturna de las Torres de Serranos.",
                    "¿Hay entradas para la nocturna de las Torres de Serranos?"))
        return Conversacion(**caso, c=90, nombre="nocturna", compra=(tipo, n, dia, hora_ev, correo),
                            pasos=[v(nombre, "propuesta"), acepta, abre, v(frase_n, "pide_dia"),
                                   v(frase_dia, "pide_hora"), v(frase_hora_ev, "pregunta_datos"), *datos[1:],
                                   v(e(SI_COMPRA), "pago_parada"), v("Gracias.")])
    if familia == "taller-mayores-o-adulto":
        nombre = e(("Quiero ir al taller familiar de Ciencias Naturales.",
                    "Apúntame al taller familiar del Museo de Ciencias Naturales.",
                    "¿Queda sitio en el taller familiar de Ciencias Naturales?"))
        mayores = rng.random() < .6
        n = rng.choice((1, 2))
        frase_n = (f"{NUMEROS[n].capitalize()} de mayores de sesenta y cinco." if mayores
                   else f"{NUMEROS[n].capitalize()} de adulto.")
        hora_t, frase_hora_t = e((("11:00", "A las once."), ("17:00", "A las cinco de la tarde.")))
        return Conversacion(**caso, c=92, nombre="taller",
                            compra=("Mayores de 65" if mayores else "Adulto", n, dia, hora_t, correo),
                            pasos=[v(nombre, "propuesta"), acepta, abre, v(frase_n, "pide_dia"),
                                   v(frase_dia, "pide_hora"), v(frase_hora_t, "pregunta_datos"), *datos[1:],
                                   v(e(SI_COMPRA), "compra_hecha" if mayores else "pago_parada")])
    if familia == "concierto-sin-sesion-ese-dia":
        sesion = hoy + timedelta(days=e((3, 10)))  # el clon pone el concierto a +3 y +10 días
        sin = hoy + timedelta(days=e((1, 2, 4, 5)))
        n = rng.randint(1, 4)
        nombre = e(("Quiero ir al concierto de Navidad del Almudín.", "Entradas para el concierto del Almudín.",
                    "¿Me sacas entradas para el concierto de Navidad en el Almudín?"))
        return Conversacion(**caso, c=91, nombre="concierto", compra=("General", n, sesion, "19:00", correo),
                            pasos=[v(nombre, "propuesta"), acepta, abre, v(f"{NUMEROS[n].capitalize()} entradas.", "pide_dia"),
                                   v(f"El {sin.day} de {MESES[sin.month - 1]}.", "pide_dia"),
                                   v(f"El día {sesion.day}.", "pregunta_datos"), *datos[1:],
                                   v(e(SI_COMPRA), "pago_parada")])
    if familia in ("nominativa-personas-nuevas", "lista-de-acceso-personas-nuevas"):
        nombre_p, apellidos, numero, movil = e(PERSONAS)
        dni = f"{numero:08d}{letra_dni(numero)}"
        dni_dicho = por_digitos(f"{numero:08d}") + " " + letra_dni(numero).lower()
        movil_dicho = por_digitos(movil)
        final = [v(e(SI_CORRECTO), "pide_declaracion"), v(e(SI_DECLARA), "resumen"), v(e(SI_COMPRA), "pago_parada"),
                 v("Gracias.")]
        if familia == "nominativa-personas-nuevas":
            tipo, n, frase_n = e((("General", 1, "Una general."), ("Reducida", 2, "Dos reducidas."),
                                  ("General", 2, "Dos entradas generales.")))
            hora_r, frase_hora_r = e((("11:00", "A las once."), ("18:00", "A las seis de la tarde.")))
            pasos = [v(e(("Quiero ir a la ruta teatralizada de la muralla islámica.",
                          "Entradas para la ruta teatralizada por la muralla islámica.")), "propuesta"),
                     acepta, abre, v(frase_n, "pide_dia"), v(frase_dia, "pide_hora"),
                     v(frase_hora_r, "pregunta_datos"), v(e(SI_DATOS), "pide_dato"), v(frase_correo, "confirma_dato"),
                     v(e(SI_CORRECTO), "pide:nombre"), v(nombre_p, "pide:apellidos"), v(apellidos, "pide:dni"),
                     v(dni_dicho, "confirma_dato"), v(e(SI_CORRECTO), "pide:telefono"), v(movil_dicho, "confirma_dato"),
                     *final]
            return Conversacion(**caso, c=93, nombre="muralla", pasos=pasos, compra=(tipo, n, dia, hora_r, correo),
                                extra={"datos": {"email": correo, "nombre": nombre_p, "apellidos": apellidos,
                                                 "documento": dni, "movil": movil}})
        cp, localidad = e(DOMICILIOS)
        n = rng.randint(1, 4)
        hora_t, frase_hora_t = e((("10:00", "A las diez."), ("12:00", "A las doce.")))
        pasos = [v(e(("Quiero la visita al taller de restauración de Bellas Artes.",
                      "¿Puedo ver el taller de restauración del Museo de Bellas Artes?")), "propuesta"),
                 acepta, abre, v(f"{NUMEROS[n].capitalize()}.", "pide_dia"), v(frase_dia, "pide_hora"),
                 v(frase_hora_t, "pregunta_datos"), v(e(SI_DATOS), "pide_dato"), v(frase_correo, "confirma_dato"),
                 v(e(SI_CORRECTO), "pide:nombre"), v(nombre_p, "pide:codigo postal"), v(por_digitos(cp), "confirma_dato"),
                 v(e(SI_CORRECTO), "pide:localidad"), v(localidad, "confirma_dato"), v(e(SI_CORRECTO), "pide:telefono"),
                 v(movil_dicho, "confirma_dato"), *final]
        return Conversacion(**caso, c=94, nombre="restauracion", pasos=pasos, compra=("General", n, dia, hora_t, correo),
                            extra={"datos": {"email": correo, "nombre": nombre_p, "codigo_postal": cp,
                                             "localidad": localidad, "movil": movil}})
    if familia == "grupo-variado":
        n, frase_grupo = e(GRUPO)
        return Conversacion(**caso, compra=("Grupos", n, dia, hora, correo),
                            pasos=[museo, acepta, abre, v(frase_grupo, "pide_dia"), v(frase_dia, "pide_hora"),
                                   *datos, v(e(SI_COMPRA), "compra_hecha")])
    if familia == "fecha-pasada-variada":
        return Conversacion(**caso, compra=compra,
                            pasos=[*hasta_hora[:4], v(e(FECHA_PASADA), "pide_dia"), v(frase_dia, "pide_hora"), *datos,
                                   v(e(SI_COMPRA), "compra_hecha")])
    if familia == "pregunta-en-mitad":
        # Pregunta algo cuando le piden la hora; la compra sigue donde estaba.
        return Conversacion(**caso, compra=compra,
                            pasos=[*hasta_hora, v(e(PREGUNTAS), "sin_compra"), *datos, v(e(SI_COMPRA), "compra_hecha")])
    if familia == "cantidad-imposible":
        return Conversacion(**caso, compra=compra,
                            pasos=[museo, acepta, abre, v(e(CANTIDAD_IMPOSIBLE), "sin_compra"),
                                   v(frase_cantidad, "pide_dia"), v(frase_dia, "pide_hora"), *datos,
                                   v(e(SI_COMPRA), "compra_hecha")])
    raise ValueError(familia)
