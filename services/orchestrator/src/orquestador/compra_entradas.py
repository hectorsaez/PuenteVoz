"""Compra de entradas (museos y eventos) desde el navegador del servidor: lo que se dice y se entiende.

La página de compra pide, en este orden, cuántas entradas y de qué tipo, el día y la hora; después vienen los
datos personales y las casillas, que el diálogo trata igual que un formulario de inscripción. Aquí solo se
entiende lo que dice la persona (sin modelos: reglas cerradas) y se redactan las preguntas, cortas y de una
en una. Nada de esto guarda datos personales.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any


def normalizar_respuesta(texto: str) -> str:
    """La misma normalización que gestor.normalizar_respuesta (aquí para no importar el gestor)."""
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())

UNIDADES = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
            "ocho": 8, "nueve": 9}
ESPECIALES = {"diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
              "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21,
              "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
              "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
           "noventa": 90}
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
DIAS_SEMANA = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
NUMERO = re.compile(r"\b(?:\d+|(?:%s)(?: y (?:%s))?|%s|%s)\b" % (
    "|".join(DECENAS), "|".join(UNIDADES), "|".join(ESPECIALES), "|".join(UNIDADES)))
# Una sola persona sin decir el número.
UNA_PERSONA = re.compile(r"\b(?:solo (?:para )?(?:mi|yo)|para mi(?: sol[oa])?|yo sol[oa]|una sola|uno solo)\b")
# «Para mi mujer y para mí», «para mí y mi marido», «mi hija y yo», «nosotros dos»: dos personas sin decir el
# número. Se mira antes que UNA_PERSONA, que también encuentra «para mí».
_ACOMPANANTE = (r"(?:mi|el|la) (?:marido|mujer|esposo|esposa|pareja|novio|novia|hermano|hermana|amigo|amiga|"
                r"hijo|hija|nieto|nieta|madre|padre|vecino|vecina|cunado|cunada|companero|companera)")
DOS_PERSONAS = re.compile(rf"\b(?:para )?{_ACOMPANANTE} y (?:para )?(?:mi|yo)\b|\b(?:para )?(?:mi|yo) y (?:para )?"
                          rf"{_ACOMPANANTE}\b|\b(?:para )?(?:los|las|nosotros|nosotras) dos\b")
JUBILADO = re.compile(r"\b(?:jubilad[oa]s?|pensionistas?|mayor(?:es)? de (?:65|sesenta y cinco)|tercera edad"
                      r"|personas? mayor(?:es)?|una? mayor|mayores)\b")
# «tres adultos y una mayor», «dos generales, una reducida»: un trozo por tipo. «treinta y dos» o
# «sesenta y cinco» no se parten (las decenas acaban en «nta»).
TROZOS = re.compile(r"(?<!nta)\s+y\s+(?=(?:una?|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\b)")
EDAD = re.compile(r"\btengo (\S+(?: y \S+)?) anos\b")
# «para» solo cuenta suelto («¡Para!»): «para dos personas» es una cantidad.
CANCELAR_COMPRA = re.compile(r"^(?:para|parar)$|\b(?:cancela(?:r|lo)?|dejalo|olvidalo|no (?:quiero|compres|compro)"
                             r"(?: (?:comprar|ir|nada|entradas?))?|ya no quiero)\b")
CAMBIO_HORA = re.compile(r"\b(?:cambia(?:r|me)?|mejor|prefiero|otra hora)\b")
# DATOS de una tarjeta (no la simple petición «paga con mi tarjeta», que el diálogo ya rechaza): el código de
# seguridad, la caducidad o cifras junto a «tarjeta». Nunca «tarjeta de residencia» o «sanitaria».
TARJETA = re.compile(r"\b(?:cvv|cvc|codigo de seguridad de la tarjeta)\b|\btarjeta\b(?! (?:de residencia|sanitaria|"
                     r"dorada|de transporte|de la seguridad social))(?=.*(?:\bcaduc|\d))")


def numero(texto: str) -> int | None:
    """Primer número de un texto normalizado («doce», «treinta y uno», «12»)."""
    m = NUMERO.search(texto)
    if not m:
        return None
    palabra = m[0]
    if palabra.isdigit():
        return int(palabra)
    if palabra in ESPECIALES:
        return ESPECIALES[palabra]
    if palabra in UNIDADES:
        return UNIDADES[palabra]
    decena, _, unidad = palabra.partition(" y ")
    return DECENAS[decena] + UNIDADES.get(unidad, 0)


@dataclass
class CompraEnCurso:
    """Lo elegido en la página de compra. `fase`: cantidad → dia → hora → datos (formulario)."""
    tipos: list[dict[str, Any]]
    franjas: list[str]
    fechas: list[date] | None = None  # días con sesión; None = cualquiera desde hoy
    fase: str = "cantidad"
    cantidades: dict[str, int] = field(default_factory=dict)
    fecha: date | None = None
    hora: str | None = None
    libres: dict[str, int] = field(default_factory=dict)
    prefijo: str = ""  # se antepone a la próxima pregunta (p. ej. «La sesión es a las 19:00.»)
    tipo_pendiente: str | None = None  # tipo tocado o dicho sin número: falta cuántas
    apertura: str | None = None  # la apertura del diálogo, guardada mientras se elige

    @classmethod
    def desde_pagina(cls, info: dict[str, Any]) -> CompraEnCurso:
        fechas = None
        if info.get("fechas"):
            fechas = [date(int(a), int(m), int(d)) for d, m, a in (f.split("/") for f in info["fechas"])]
        return cls(tipos=list(info["tipos"]), franjas=list(info["franjas"]), fechas=fechas)

    @property
    def total(self) -> int:
        return sum(self.cantidades.values())

    @property
    def importe(self) -> float:
        precios = {t["id"]: t["precio"] for t in self.tipos}
        return sum(precios[k] * n for k, n in self.cantidades.items())


# --- Entender ------------------------------------------------------------------------------------

def _palabras_tipo(tipo: dict[str, Any]) -> str:
    return normalizar_respuesta(f"{tipo['nombre']} {tipo.get('detalle', '')} {tipo.get('nota', '')}")


def entender_cantidad(texto: str, tipos: list[dict[str, Any]]) -> dict[str, int] | None:
    """{id_tipo: cantidad} o None si no se entiende. Elige el tipo por lo dicho (general, reducida,
    jubilado, edad ≥ 65, grupo); si no se dice, el tipo por defecto (el primero) o el de grupo si la
    cantidad no cabe en él. Varios tipos a la vez: «tres de adulto y una de persona mayor»."""
    trozos = [t for parte in re.split(r"[,;]", texto)  # la normalización quita las comas: se parte antes
              for t in TROZOS.split(normalizar_respuesta(parte))
              if numero(t) is not None or UNA_PERSONA.search(t) or DOS_PERSONAS.search(t)]
    if len(trozos) > 1:
        juntas: dict[str, int] = {}
        for trozo in trozos:
            una = _cantidad_de_un_tipo(trozo, tipos)
            if una is None:
                break  # un trozo sin entender: se lee la frase entera
            for k, n in una.items():  # sin entrada de mayores, «dos adultos y una mayor» son 3 del mismo tipo
                juntas[k] = juntas.get(k, 0) + n
        else:
            if all(t["minimo"] <= juntas[t["id"]] <= t["maximo"] for t in tipos if t["id"] in juntas):
                return juntas
    return _cantidad_de_un_tipo(texto, tipos)


# La entrada de mayores, de la más clara a la menos: «Mayores de 65 y pensionistas» antes que «Reducida», y
# «Mayores» suelto solo si no es «Mayores de 16 años» (en la web de museos esa es la general).
_TIPO_MAYORES = (r"\b(?:65|sesenta y cinco|pensionistas?|jubilad\w*|tercera edad)\b", r"\breducida\b",
                 r"\bmayores\b(?! de (?:1\d|dieciseis|dieciocho)\b)")
# Edades que forman parte del nombre de un tipo («Mayores de 16 años»): no son cuántas entradas.
_EDAD_DEL_TIPO = re.compile(r"\b(?:mayores|menores) de (?:\d+|dieciseis|dieciocho|sesenta y cinco)(?: anos)?\b")


def tipo_de_mayores(tipos: list[dict[str, Any]], cabe=lambda t: True) -> dict[str, Any] | None:
    for patron in _TIPO_MAYORES:
        for t in tipos:
            if re.search(patron, _palabras_tipo(t)) and cabe(t):
                return t
    return None


def _por_nombre(n_texto: str, tipos: list[dict[str, Any]], cabe=lambda t: True) -> dict[str, Any] | None:
    """El tipo dicho con su nombre entero («Mayores de 65 y pensionistas»), el más largo primero."""
    for t in sorted(tipos, key=lambda t: -len(t["nombre"])):
        nombre = normalizar_respuesta(t["nombre"])
        if nombre and re.search(rf"\b{re.escape(nombre)}\b", n_texto) and cabe(t):
            return t
    return None


def cantidad_dicha(texto: str, tipos: list[dict[str, Any]]) -> int | None:
    """Cuántas entradas se dicen, sin contar las edades de los nombres de tipo ni la edad de quien habla."""
    n_texto = re.sub(r"\bun grupo\b", "grupo", normalizar_respuesta(texto))  # «un» es artículo
    if EDAD.search(n_texto):
        n_texto = EDAD.sub(" ", n_texto)
    if DOS_PERSONAS.search(n_texto):
        return 2
    if UNA_PERSONA.search(n_texto):
        return 1
    for t in tipos:
        nombre = normalizar_respuesta(t["nombre"])
        if nombre and re.search(r"\d", nombre):
            n_texto = re.sub(rf"\b{re.escape(nombre)}\b", " ", n_texto)
    n_texto = _EDAD_DEL_TIPO.sub(" ", re.sub(r"\b(?:65|sesenta y cinco)\b", " ", n_texto))
    return numero(n_texto)


def tipo_dicho(texto: str, tipos: list[dict[str, Any]]) -> dict[str, Any] | None:
    """El tipo que se nombra (sin hacer falta cuántas): por su nombre, «jubilado», o la raíz de su nombre si
    solo hay uno con ella («estudiantes»). None si no nombra ninguno o es ambiguo."""
    n_texto = normalizar_respuesta(texto)
    if t := _por_nombre(n_texto, tipos):
        return t
    if JUBILADO.search(n_texto) and not _EDAD_DEL_TIPO.search(n_texto.replace("65", "")):
        if t := tipo_de_mayores(tipos):
            return t
    raices = [t for t in tipos if (r := normalizar_respuesta(t["nombre"]).split()[:1])
              and re.search(rf"\b{re.escape(r[0][:6])}", n_texto)]
    return raices[0] if len(raices) == 1 else None


def _cantidad_de_un_tipo(texto: str, tipos: list[dict[str, Any]]) -> dict[str, int] | None:
    n_texto = re.sub(r"\bun grupo\b", "grupo", normalizar_respuesta(texto))  # «un» es artículo
    edad = None
    if m := EDAD.search(n_texto):
        edad = numero(m[1])
        n_texto = EDAD.sub(" ", n_texto)
    n = cantidad_dicha(texto, tipos)
    if n is None or n <= 0:
        return None
    def cabe(t):
        return t["minimo"] <= n <= t["maximo"]
    if t := _por_nombre(n_texto, tipos, cabe):
        return {t["id"]: n}
    mayor = (JUBILADO.search(n_texto) and not re.search(r"\bmayores de (?:1\d|dieciseis|dieciocho)\b", n_texto)
             ) or (edad is not None and edad >= 65)
    if mayor and (t := tipo_de_mayores(tipos, cabe)):
        return {t["id"]: n}
    for t in tipos:  # el tipo dicho por su nombre: «dos generales», «una reducida»
        raiz = normalizar_respuesta(t["nombre"]).split()[0][:6]
        if raiz and re.search(rf"\b{re.escape(raiz)}", n_texto) and cabe(t):
            return {t["id"]: n}
    grupo = re.search(r"\bgrupo\b", n_texto)
    for t in tipos:
        if grupo and "grupo" in _palabras_tipo(t) and cabe(t):
            return {t["id"]: n}
    if cabe(tipos[0]):
        return {tipos[0]["id"]: n}
    for t in tipos[1:]:
        if cabe(t):
            return {t["id"]: n}
    return None


def entender_dia(texto: str, hoy: date) -> date | None:
    n = normalizar_respuesta(texto)
    for palabra, dias in (("pasado manana", 2), ("anteayer", -2), ("manana", 1), ("hoy", 0), ("ayer", -1)):
        if re.search(rf"\b{palabra}\b", n):
            return hoy + timedelta(days=dias)
    for i, nombre in enumerate(DIAS_SEMANA):
        if re.search(rf"\b{nombre}\b", n):
            return hoy + timedelta(days=(i - hoy.weekday()) % 7 or 7)
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b", n)
    if m:
        try:
            return date(int(m[3] or hoy.year), int(m[2]), int(m[1]))
        except ValueError:
            return None
    m = re.search(r"\bdia (\S+(?: y \S+)?)", n) or re.search(r"\b(\S+(?: y \S+)?) de (?:%s)\b" % "|".join(MESES), n)
    dia = numero(m[1]) if m else None
    if dia is None or not 1 <= dia <= 31:
        return None
    mes = next((i + 1 for i, nombre in enumerate(MESES) if re.search(rf"\bde {nombre}\b", n)), None)
    anio, mes = hoy.year, mes or hoy.month
    if not mes or (mes == hoy.month and dia < hoy.day) and not re.search(r"\bde (?:%s)\b" % "|".join(MESES), n):
        mes = hoy.month % 12 + 1  # «el día 2» dicho el 17: el del mes que viene
        anio += hoy.month == 12
    elif mes < hoy.month:
        anio += 1
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def entender_hora(texto: str, franjas: list[str]) -> str | None:
    """La franja dicha («a las once», «a las cinco y media de la tarde», «17:30»). None si no es una franja."""
    n = normalizar_respuesta(texto)
    m = re.search(r"\b(\d{1,2})[:.h ](\d{2})\b", n)
    if m:
        h, minutos = int(m[1]), int(m[2])
    else:
        m = next((x for x in re.finditer(r"\ba las? (\S+(?: y \S+)?)(?: (?:y|menos) (media|cuarto))?", n)
                  if numero(x[1].split(" y ")[0]) is not None), None)
        if not m:
            m = re.search(r"\b(una|\d{1,2}|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)\b"
                          r"(?: (?:y|menos) (media|cuarto))?", n)
        if not m:
            return None
        partes = m[1].split(" y ")
        h = numero(partes[0])
        if h is None:
            return None
        minutos = {"media": 30, "cuarto": 15}.get(m[2] or (partes[1] if len(partes) > 1 else ""), 0)
        if len(partes) > 1 and partes[1] not in ("media", "cuarto"):
            minutos = numero(partes[1]) or 0
    tarde = re.search(r"\bde la (?:tarde|noche)\b", n)
    candidatas = [h + 12] if tarde and h < 12 else [h, h + 12] if h < 12 else [h]
    for hh in candidatas:
        franja = f"{hh:02d}:{minutos:02d}"
        if franja in franjas:
            return franja
    return None


# Momentos del día dichos sin hora: (nombre para la respuesta, desde, hasta) en minutos.
MOMENTOS = ((r"\b(?:a |al |sobre el |hacia el )?a?medio ?dia\b", "a mediodía", 12 * 60, 14 * 60 + 59),
            (r"\b(?:por|de|a) la manana\b|\bmatinal\b|\btemprano\b", "por la mañana", 0, 13 * 60 + 59),
            (r"\b(?:por|de|a) la tarde\b|\bdespues de comer\b", "por la tarde", 15 * 60, 19 * 60 + 59),
            (r"\b(?:por|de|a) la noche\b", "por la noche", 20 * 60, 23 * 60 + 59))


def momento_del_dia(texto: str, compra: CompraEnCurso) -> tuple[str, list[str]] | None:
    """«A mediodía», «por la tarde»: el momento dicho y las franjas libres que caen en él."""
    n = normalizar_respuesta(texto)
    for patron, nombre, desde, hasta in MOMENTOS:
        if re.search(patron, n):
            libres = [h for h in compra.franjas if compra.libres.get(h, 0) >= compra.total
                      and desde <= int(h[:2]) * 60 + int(h[3:]) <= hasta]
            return nombre, libres
    return None


def dice_hora(texto: str, compra: CompraEnCurso) -> bool:
    """«Pasado mañana a las once», «mañana por la tarde»: la frase del día trae también la hora.
    Solo con «a la(s)» o un momento del día: «el día 12» no es la hora 12:00."""
    n = normalizar_respuesta(texto)
    return bool(re.search(r"\ba las? (?:\d{1,2}|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)\b", n)
                or momento_del_dia(texto, compra))


LO_ANTES_POSIBLE = re.compile(r"\b(?:(?:el )?(?:dia )?mas cercano|lo (?:mas )?antes posible|cuanto antes|"
                              r"el (?:primer|proximo) dia(?: libre| que (?:haya|se pueda))?|el primero que (?:haya|se pueda)"
                              r"|(?:mas|lo mas) pronto posible|marsecano)\b")


def pide_lo_antes_posible(texto: str) -> bool:
    """«El día más cercano», «cuanto antes»… («Marsecano» es como lo escribió Whisper el 17/12)."""
    return bool(LO_ANTES_POSIBLE.search(normalizar_respuesta(texto)))


def pide_cancelar(texto: str) -> bool:
    return bool(CANCELAR_COMPRA.search(normalizar_respuesta(texto)))


def habla_de_tarjeta(texto: str) -> bool:
    n = normalizar_respuesta(texto)
    return bool(TARJETA.search(n)) or bool(re.search(r"(?:\d[ -]?){12,}", texto))


# --- Decir ---------------------------------------------------------------------------------------

def euros(valor: float) -> str:
    if not valor:
        return "gratis"
    if valor == 1:
        return "1 euro"
    return f"{valor:.0f} euros" if valor == int(valor) else f"{valor:.2f} euros".replace(".", ",")


def fecha_hablada(d: date) -> str:
    return f"el {DIAS_SEMANA[d.weekday()].replace('miercoles', 'miércoles').replace('sabado', 'sábado')} {d.day} de {MESES[d.month - 1]}"


def pregunta_cantidad(compra: CompraEnCurso) -> str:
    tipos = [t for t in compra.tipos if "grupo" not in t["id"]]
    if len(tipos) == 1:
        precio = euros(tipos[0]["precio"])
        return f"La entrada es {precio}. ¿Cuántas entradas quieres?"
    if len(tipos) <= 3:
        lista = " y ".join(f"{t['nombre'].lower()}, {euros(t['precio'])}" for t in tipos)
        return f"Hay entrada {lista}. ¿Cuántas entradas quieres y de qué tipo?"
    # Muchos tipos (en los museos municipales, once): de viva voz solo la general y la de mayores; el resto, en
    # la pantalla, separados por precio.
    general, mayores = compra.tipos[0], tipo_de_mayores(compra.tipos)
    dichos = [general] + ([mayores] if mayores and mayores is not general else [])
    partes = "; ".join(f"para {t['nombre'][:1].lower() + t['nombre'][1:]}, {euros(t['precio'])}" for t in dichos)
    return (f"Hay {len(compra.tipos)} tipos de entrada: {partes}. Los demás los tienes en la pantalla. "
            "¿Cuántas entradas quieres y de qué tipo?")


def nota_corta(texto: str | None) -> str | None:
    """Lo que ayuda a elegir el tipo («Mínimo 10 personas», «Acompañados de padres o tutores»), sin lo que
    vale para todos («Se elegirá hora en el paso siguiente») ni los párrafos largos."""
    trozos = [x.strip(" ()") for x in re.split(r"\)\s*\(|\(|\)", texto or "")]
    utiles = [x for x in trozos if x and len(x) <= 45
              and not re.search(r"paso siguiente|entrada para grupos", normalizar_respuesta(x))]
    return " · ".join(utiles) or None


def lista_tipos(compra: CompraEnCurso) -> list[dict[str, Any]]:
    """Lista anidada para la pantalla: los tipos separados por precio, del más caro a gratis. Tocar uno es
    decir su nombre (después se pregunta cuántas)."""
    if len(compra.tipos) < 2:
        return []
    grupos: dict[float, dict[str, Any]] = {}
    for t in sorted(compra.tipos, key=lambda t: -t["precio"]):
        g = grupos.setdefault(t["precio"], {"titulo": euros(t["precio"]).capitalize(), "elementos": []})
        extra = " · ".join(x for x in (nota_corta(t.get("detalle")), nota_corta(t.get("nota"))) if x)
        g["elementos"].append({"texto": f"{t['nombre']} · {extra}" if extra else t["nombre"], "decir": t["nombre"]})
    return list(grupos.values())


def pregunta_cuantas(tipo: dict[str, Any]) -> str:
    rango = (f" Es para entre {tipo['minimo']} y {tipo['maximo']} personas." if tipo["minimo"] > 1 else "")
    return f"Entrada «{tipo['nombre']}», {euros(tipo['precio'])}.{rango} ¿Cuántas quieres?"


def lista_cuantas(tipo: dict[str, Any]) -> list[dict[str, Any]]:
    desde = tipo["minimo"]
    hasta = min(tipo["maximo"], desde + 3)
    return [{"titulo": "¿Cuántas?", "elementos": [
        {"texto": f"{n} entrada{'s' if n != 1 else ''}", "decir": str(n)} for n in range(desde, hasta + 1)]}]


def pregunta_dia(compra: CompraEnCurso, prefijo: str = "") -> str:
    if compra.fechas:
        dias = " y ".join(fecha_hablada(d) for d in compra.fechas)
        return f"{prefijo}Hay sesión {dias}. ¿Qué día quieres ir?"
    return f"{prefijo}¿Qué día quieres ir?"


def pregunta_hora(compra: CompraEnCurso, prefijo: str = "") -> str:
    libres = [h for h in compra.franjas if compra.libres.get(h, 0) >= compra.total]
    if len(libres) <= 4:
        opciones = " y ".join(f"a las {h}" for h in libres)
    else:
        opciones = f"de {libres[0]} a {libres[-1]}"
    return f"{prefijo}Hay sitio {opciones}. ¿A qué hora quieres ir?"


def otras_horas(compra: CompraEnCurso, hora: str) -> str:
    libres = [h for h in compra.franjas if compra.libres.get(h, 0) >= compra.total]
    cercanas = sorted(libres, key=lambda h: abs(int(h[:2]) * 60 + int(h[3:]) - int(hora[:2]) * 60 - int(hora[3:])))[:2]
    return (f"A las {hora} ya no quedan plazas. Hay sitio " + " y ".join(f"a las {h}" for h in sorted(cercanas))
            + ". ¿A qué hora prefieres?")


ADJETIVOS_TIPO = {"general", "reducida", "individual", "normal", "gratuita", "completa"}


def resumen(compra: CompraEnCurso, nombre: str) -> str:
    cuando = f"{fecha_hablada(compra.fecha)} a las {compra.hora}" if compra.fecha and compra.hora else ""
    precio = f" Son {euros(compra.importe)}; el pago lo haces tú en la página." if compra.importe else " Son gratis."
    return f"Voy a sacar {entradas_en_texto(compra)} para {nombre}, {cuando}.{precio}"


def entradas_en_texto(compra: CompraEnCurso) -> str:
    """«2 entradas generales y 1 entrada reducida»."""
    sin_grupo = [t for t in compra.tipos if "grupo" not in t["id"]]
    def tipo(t, n):
        if "grupo" in t["id"]:
            return " de grupo"
        if len(sin_grupo) < 2:
            return ""
        nombre = t["nombre"].lower()
        if nombre not in ADJETIVOS_TIPO:  # «Adulto», «Mayores de 65»: «3 entradas de adulto»
            return f" de {nombre}"
        if n > 1:
            nombre += "es" if nombre[-1] not in "aeiou" else "s"
        return f" {nombre}"
    tipos = {t["id"]: t for t in compra.tipos}
    partes = [f"{n} {'entrada' if n == 1 else 'entradas'}{tipo(tipos[k], n)}"
              for k, n in compra.cantidades.items() if n]
    return " y ".join(partes)


def ficha_entrada(compra: CompraEnCurso, nombre: str, sede: str | None, localizador: str | None,
                  pagada: bool) -> dict[str, Any]:
    """Lo que la tablet o el navegador guardan en «Mis entradas». Sin datos personales: el servidor la manda
    una vez, en la respuesta de la compra, y no la guarda."""
    return {"localizador": localizador, "nombre": nombre, "sede": sede,
            "fecha": compra.fecha.isoformat() if compra.fecha else None, "hora": compra.hora,
            "entradas": entradas_en_texto(compra), "importe": compra.importe,
            "estado": "comprada" if pagada else "pendiente_pago"}
