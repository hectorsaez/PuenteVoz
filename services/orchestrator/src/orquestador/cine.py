"""Ir al cine (Cines ABC): lo que se dice y se entiende en el diálogo.

Flujo: «quiero ir al cine» → cartelera por cine (lista en pantalla) → «me gusta X» → «¿qué día quieres ir? Hoy
hay…» → la persona elige la sesión → se le muestra la página de butacas del cine y sigue ella hasta el final
(butacas, confirmar y pagar). PuenteVoz no elige butacas, no compra y no ve la tarjeta.

Aquí solo hay reglas cerradas, sin modelos ni red: la cartelera y las sesiones llegan ya leídas
(resolver_pagina.cines_abc).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher
from typing import Any

from .compra_entradas import (DIAS_SEMANA, MESES, MOMENTOS, entender_dia, entender_hora, normalizar_respuesta,
                              pide_lo_antes_posible)

# «Quiero ir al cine», «¿qué película me recomiendas?», «¿qué echan en el cine?», «la cartelera»…
# No: «taller de cine», «cinefórum» (son actividades del catálogo, no ir al cine).
PIDE_CINE = re.compile(r"\b(?:cine|cines|cartelera|peliculas?|pelis?)\b")
NO_ES_IR_AL_CINE = re.compile(r"\b(?:taller(?:es)?|curso|cursos|clases?|cinefor\w*|escuela|fotografia)\b")

# Cines de la cadena: subdominio → (nombre, palabras con que se nombra).
CINES = {
    # Con lo que Whisper suele escribir al oírlos («Parque», «Parc», «Sale», «Granturia», «Chirivella»…).
    "abcpark": ("ABC Park", ("park", "parc", "parque", "parck", "abcpark", "roger de lauria")),
    "abcelsaler": ("ABC Saler", ("saler", "el saler", "sale", "salet", "saller", "abcelsaler")),
    "abcgranturia": ("ABC Gran Turia", ("gran turia", "granturia", "turia", "xirivella", "chirivella",
                                        "abcgranturia")),
    "abcgandia": ("ABC Gandia", ("gandia",)),
    "abcelx": ("ABC Elx", ("elx", "elche", "elch")),
}
# Sin decir cine ni ciudad: los de Valencia y su área.
CINES_VALENCIA = frozenset({"abcpark", "abcelsaler", "abcgranturia"})
# Ciudad dicha → cines de esa ciudad.
CIUDADES = {"valencia": CINES_VALENCIA}

# Palabras que no distinguen una película de otra.
VACIAS = frozenset(
    "a al ante bajo con contra de del desde el en entre hacia hasta la las lo los para por que se sin sobre su sus "
    "tras un una unas unos y o e ni me mi te tu yo le les nos pues vale bueno quiero quisiera querria ver ir "
    "gusta gustaria apetece provoca prefiero esa ese esta este esto pelicula peli cine sesion hoy peliculas pelis cines cartelera hay echan ponen dan "
    "recomiendas recomienda recomendar recomendarias dime algo alguna alguno buena bueno ahora mismo".split())

AFIRMA = re.compile(r"^(?:si|vale|venga|perfecto|bien|de acuerdo|ok|okay|claro)\b|\b(?:esta|esa|esa misma|esta misma|"
                    r"me vale|me provoca|me la quedo|me quedo con)\b")
# «Ya he elegido las butacas», «ya tenemos los asientos», «listo»: tras abrir la página de butacas.
YA_ELEGIDAS = re.compile(
    r"\b(?:he|hemos|ha|han) (?:elegido|seleccionado|escogido|cogido|marcado|pillado|reservado)\b"
    r"|\bya (?:he|hemos|tengo|tenemos|estan|esta|las tengo|los tengo|las tenemos|los tenemos)\b"
    r"|\b(?:butacas|asientos|sitios|plazas) (?:elegid|seleccionad|escogid|cogid|marcad)\w*"
    r"|^(?:listo|lista|ya|hecho|ya esta|ya estan|terminado|ya he terminado)$")


def ya_elegidas(literal: str) -> bool:
    return bool(YA_ELEGIDAS.search(literal))


# «Muéstrame las recomendaciones», «enséñame la cartelera», «¿qué me recomiendas?», «léemelas»: volver a dar la
# lista (y leerla), no buscar una película con ese nombre.
PIDE_LISTA = re.compile(
    r"\b(?:muestra|muestrame|muestranos|ensena|ensename|ensenanos|ver|veamos|dime|dimelas|dimelos|dinos|lee|"
    r"leeme|leemelas|leenos|repite|repiteme|repitemelas|vuelve a decir\w*|cuales son|que son)\b.*\b(?:peliculas|"
    r"pelis|cartelera|recomendacion\w*|lista|opciones|titulos|todas|cines)\b"
    r"|\bque (?:me |nos )?(?:recomiendas|recomienda|aconsejas|sugieres)\b|\brecomiendam\w*|\brecomiendan\w*"
    r"|\brecomendacion\w*|\bque (?:peliculas |pelis )?(?:hay|echan|ponen|tienes|tienen)\b|\bcuales hay\b"
    r"|^(?:la |las )?(?:cartelera|lista|peliculas|opciones)$"
    r"|^(?:leemelas|leemelos|leenoslas|dimelas|dimelos|dinoslas|repitemelas|repitelas|muestramelas|ensenamelas)$")


def pide_lista(literal: str) -> bool:
    return bool(PIDE_LISTA.search(literal))


OTRO_CINE = re.compile(r"\b(?:otro cine|otros cines|cambiar de cine|(?:que|cuales) (?:otros )?cines)\b")
OTRA_PELICULA = re.compile(r"\b(?:otra pelicula|otras peliculas|cambiar de pelicula|la cartelera|que (?:mas )?"
                           r"(?:peliculas )?(?:hay|echan|ponen))\b")


def pide_cine(literal: str) -> bool:
    """La frase (ya normalizada) es de ir al cine o de ver qué películas hay."""
    return bool(PIDE_CINE.search(literal)) and not NO_ES_IR_AL_CINE.search(literal)


def cines_dichos(literal: str) -> set[str] | None:
    """Los cines nombrados («en el Park», «en Gandia»…); None si no nombra ninguno."""
    literal = re.sub(r"\ba ?be ?ce\b|\babece\b|\ba b c\b", "abc", literal)  # «a be ce Park»
    dichos = {sub for sub, (_, alias) in CINES.items() if any(re.search(rf"\b{a}\b", literal) for a in alias)}
    for ciudad, cines in CIUDADES.items():
        if re.search(rf"\b{ciudad}\b", literal):
            dichos |= cines
    return dichos or None


ORDINALES = {"primero": 0, "primer": 0, "primera": 0, "1": 0, "segundo": 1, "segunda": 1, "2": 1,
             "tercero": 2, "tercer": 2, "tercera": 2, "3": 2, "cuarto": 3, "cuarta": 3, "4": 3,
             "quinto": 4, "quinta": 4, "5": 4, "ultimo": -1, "ultima": -1}


def ordinal_dicho(literal: str) -> int | None:
    """«El primero», «la segunda», «el último»: posición en la lista que se acaba de dar."""
    m = re.search(r"\b(?:el|la|al|del|en el|en la)? ?(primero|primer|primera|segundo|segunda|tercero|tercer|tercera|"
                  r"cuarto|cuarta|quinto|quinta|ultimo|ultima)\b", literal)
    return ORDINALES[m[1]] if m else None


def _palabras(texto: str) -> list[str]:
    return [p for p in normalizar_respuesta(texto).split() if p not in VACIAS and len(p) > 1]


def _parecida(a: str, b: str) -> bool:
    """Misma palabra o casi (lo que Whisper escribe mal: «suegro» por «suegros», «dun» por «dune»)."""
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    return a[:5] == b[:5] or SequenceMatcher(None, a, b).ratio() >= 0.84


# Títulos dichos en inglés (o como los escribe Whisper) → como los anuncia el cine en España.
EQUIVALENCIAS = {"avengers": "vengadores", "avenger": "vengadores", "vengador": "vengadores",
                 "zootopia": "zootropolis", "dumsday": "doomsday", "dumsdei": "doomsday", "doomsdei": "doomsday",
                 "dum": "doom"}


def elegir_pelicula(texto: str, titulos: list[str]) -> list[str]:
    """Los títulos que la frase nombra. Más de uno si empatan («Dune» con dos películas de Dune)."""
    frase = " ".join(EQUIVALENCIAS.get(p, p) for p in normalizar_respuesta(texto).split())
    texto = frase
    dichas = _palabras(texto)
    mejores, mejor = [], (0, 0.0)
    for titulo in dict.fromkeys(titulos):
        completo = normalizar_respuesta(titulo)
        if completo and re.search(rf"\b{re.escape(completo)}\b", frase):
            puntos = (100, 1.0)  # el título entero, aunque sea de palabras corrientes («Dos dos»)
        else:
            propias = _palabras(titulo)
            if not propias:
                continue
            aciertos = sum(1 for p in propias if any(_parecida(p, d) for d in dichas))
            puntos = (aciertos, aciertos / len(propias))
        if puntos[0] == 0:
            continue
        if puntos > mejor:
            mejores, mejor = [titulo], puntos
        elif puntos == mejor:
            mejores.append(titulo)
    if mejores or not dichas:
        return mejores
    # Ninguna palabra coincide: el título más parecido letra a letra a lo dicho («vengadores dums dei»), si
    # se parece mucho y claramente más que el siguiente.
    junto = "".join(dichas)
    parecidos = sorted(((SequenceMatcher(None, junto, "".join(_palabras(t))).ratio(), t)
                        for t in dict.fromkeys(titulos) if _palabras(t)), reverse=True)
    if parecidos and parecidos[0][0] >= 0.75 and (len(parecidos) == 1 or parecidos[0][0] - parecidos[1][0] >= 0.1):
        return [parecidos[0][1]]
    return []


# --- Estado de la conversación -------------------------------------------------------------------

@dataclass
class CineEnCurso:
    fase: str  # «cine»: eligiendo cine; «pelicula»: eligiendo película; «sesion»: eligiendo día y hora
    cines: set[str]  # los que se han consultado (los de Valencia, o los de la ciudad dicha)
    peliculas: list[Any]  # resolver_pagina.cines_abc.Pelicula
    candidatas: list[str] = field(default_factory=list)  # títulos empatados por los que se pregunta
    titulo: str | None = None
    sesiones: list[tuple[Any, Any]] = field(default_factory=list)  # (Pelicula, SesionCine), por fecha y hora
    pendientes: list[tuple[Any, Any]] = field(default_factory=list)  # las que se acaban de decir
    dia: date | None = None  # día del que se está hablando
    intentos: int = 0
    cine: str | None = None  # subdominio del cine elegido: solo su cartelera y sus sesiones

    def del_cine(self) -> list[Any]:
        return [p for p in self.peliculas if self.cine is None or p.subdominio == self.cine]

    def titulos(self) -> list[str]:
        return sorted({p.titulo for p in self.del_cine()}, key=str.casefold)


# --- Decir ---------------------------------------------------------------------------------------

def nombre_dia(d: date, hoy: date) -> str:
    """«hoy», «mañana» o «el jueves 24 de diciembre»."""
    if d == hoy:
        return "hoy"
    if d == hoy + timedelta(days=1):
        return "mañana"
    semana = DIAS_SEMANA[d.weekday()].replace("miercoles", "miércoles").replace("sabado", "sábado")
    return f"el {semana} {d.day} de {MESES[d.month - 1]}"


def _dia_corto(d: date, hoy: date) -> str:
    """Para lo que se toca en pantalla: «Hoy», «Mañana», «El jueves 24» (dentro de la semana no hay dudas)."""
    if d in (hoy, hoy + timedelta(days=1)):
        return nombre_dia(d, hoy).capitalize()
    semana = DIAS_SEMANA[d.weekday()].replace("miercoles", "miércoles").replace("sabado", "sábado")
    return f"El {semana} {d.day}"


def lista_en_texto(partes: list[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def nombre_cines(subdominios: set[str]) -> str:
    nombres = [CINES[s][0] for s in CINES if s in subdominios]
    return lista_en_texto(nombres) if nombres else "Cines ABC"


def lista_cines(peliculas: list[Any], titulo: str | None = None) -> list[dict]:
    """Un botón por cine. Sin película elegida, con cuántas tiene en cartelera. Tocar uno dice su nombre."""
    elementos = []
    for sub, (nombre, _) in CINES.items():
        del_cine = [p for p in peliculas if p.subdominio == sub]
        if not del_cine:
            continue
        cuantas = len({p.titulo for p in del_cine})
        detalle = "" if titulo else f" · {cuantas} película{'s' if cuantas != 1 else ''}"
        elementos.append({"texto": f"{nombre} ({del_cine[0].municipio}){detalle}", "decir": nombre})
    return [{"titulo": f"Cines con {titulo}" if titulo else "Cines ABC", "elementos": elementos}]


def lista_cartelera(peliculas: list[Any]) -> list[dict]:
    """Lista anidada para la pantalla: cada cine con sus películas. Tocar una dice «Título en Cine»."""
    grupos: dict[str, dict] = {}
    for p in sorted(peliculas, key=lambda p: (list(CINES).index(p.subdominio) if p.subdominio in CINES else 99,
                                              p.titulo.casefold())):
        g = grupos.setdefault(p.subdominio, {"titulo": f"{p.cine} ({p.municipio})", "elementos": []})
        g["elementos"].append({"texto": p.titulo, "decir": f"{p.titulo} en {p.cine}"})
    return list(grupos.values())


def horas_del_dia(sesiones: list[tuple[Any, Any]], maximo: int = 6) -> str:
    """«en ABC Park a las 18:00 y a las 20:30, y en ABC Saler a las 19:00»."""
    por_cine: dict[str, list[str]] = {}
    for pelicula, sesion in sesiones:
        horas = por_cine.setdefault(pelicula.cine, [])
        if sesion.hora not in horas:
            horas.append(sesion.hora)
    partes = []
    for cine, horas in por_cine.items():
        dichas = [f"a las {h}" for h in horas[:maximo]] + (["más tarde"] if len(horas) > maximo else [])
        partes.append(f"en {cine} {lista_en_texto(dichas)}")
    return lista_en_texto(partes) if len(partes) <= 2 else "; ".join(partes[:-1]) + " y " + partes[-1]


def describir_sesion(pelicula: Any, sesion: Any) -> str:
    detalles = [pelicula.cine]
    if sesion.sala:
        detalles.append(f"sala {sesion.sala}")
    if sesion.formato and sesion.formato.upper() not in ("DIGITAL", ""):
        detalles.append(sesion.formato)
    if sesion.libres is not None:
        detalles.append("completa" if sesion.libres <= 0 else f"{sesion.libres} butacas libres")
    return f"{sesion.hora} · " + " · ".join(detalles)


def lista_sesiones(sesiones: list[tuple[Any, Any]], hoy: date, dias: int = 7) -> list[dict]:
    """Lista anidada para la pantalla: cada día (de la semana que viene) con sus sesiones."""
    grupos: dict[date, dict] = {}
    for pelicula, sesion in sesiones:
        if sesion.fecha >= hoy + timedelta(days=dias):
            continue
        g = grupos.setdefault(sesion.fecha, {"titulo": nombre_dia(sesion.fecha, hoy).capitalize(), "elementos": []})
        g["elementos"].append({"texto": describir_sesion(pelicula, sesion),
                               "decir": f"{_dia_corto(sesion.fecha, hoy)} a las {sesion.hora} en {pelicula.cine}"})
    return list(grupos.values())


# --- Entender la sesión elegida ------------------------------------------------------------------

@dataclass(frozen=True)
class Eleccion:
    tipo: str  # «elegida», «varias», «dia», «sin_sesiones_dia», «no_hay», «nada»
    sesiones: tuple[tuple[Any, Any], ...] = ()
    dia: date | None = None


def elegir_sesion(texto: str, c: CineEnCurso, hoy: date) -> Eleccion:
    literal = normalizar_respuesta(texto)
    todas = c.sesiones
    if pide_lo_antes_posible(texto) or re.search(r"\b(?:la primera|la (?:mas )?proxima|la siguiente)\b", literal):
        libres = [x for x in (c.pendientes or todas) if x[1].libres != 0]
        return Eleccion("elegida", (libres[0],)) if libres else Eleccion("no_hay")
    # «A las once de la mañana» no es «mañana».
    dia = entender_dia(re.sub(r"\b(?:de|por|a) la manana\b", " ", literal), hoy)
    cines = cines_dichos(literal)
    franjas = sorted({s.hora for _, s in todas})
    hora = entender_hora(texto, franjas) if re.search(r"\d|\b(?:una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|"
                                                       r"diez|once|doce)\b", literal) else None
    momento = next(((nombre, desde, hasta) for patron, nombre, desde, hasta in MOMENTOS
                    if re.search(patron, literal)), None)
    if dia is not None:
        del_dia = [x for x in todas if x[1].fecha == dia]
    else:
        del_dia = [x for x in todas if x[1].fecha == c.dia] if c.dia else list(todas)
    if cines:
        del_dia = [x for x in del_dia if x[0].subdominio in cines]
    if hora is None and momento is None:
        if dia is not None:
            return Eleccion("dia", tuple(del_dia), dia) if del_dia else Eleccion("sin_sesiones_dia", (), dia)
        if cines:
            # «En el Park» tras oír las sesiones: basta si de esas solo hay una allí.
            dichas = [x for x in c.pendientes if x[0].subdominio in cines]
            if len(dichas) == 1:
                return Eleccion("elegida", tuple(dichas))
            return Eleccion("varias", tuple(del_dia), c.dia) if del_dia else Eleccion("no_hay", (), c.dia)
        if AFIRMA.search(literal) and len(c.pendientes) == 1:
            return Eleccion("elegida", tuple(c.pendientes))
        return Eleccion("nada")
    if hora is not None:
        pool = [x for x in del_dia if x[1].hora == hora]
        if not pool and dia is None and not c.dia:
            pool = [x for x in todas if x[1].hora == hora and (not cines or x[0].subdominio in cines)]
    else:
        _, desde, hasta = momento
        pool = [x for x in del_dia if desde <= int(x[1].hora[:2]) * 60 + int(x[1].hora[3:]) <= hasta]
    if len(pool) == 1:
        return Eleccion("elegida", tuple(pool))
    if pool:
        return Eleccion("varias", tuple(pool), dia or c.dia)
    return Eleccion("no_hay", tuple(del_dia), dia or c.dia)
