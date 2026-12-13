"""Genera parafrasis_v1.csv: frases extra para reentrenar BETO (opción A del plan A+B).

Objetivo: que BETO entienda frases naturales, coloquiales y con errores de transcripción de
Whisper, no solo las redactadas a mano del dataset v2. Se usan SOLO para entrenar
(`scripts/entrenar_beto_local.py --extra`); validación y test siguen siendo los de v2.

Reglas para no contaminar la evaluación:
- No se usan las actividades ni los planteamientos de las tareas del banco ciego
  (datasets/dialogo_real/tareas_banco_ciego.md). Las paráfrasis enseñan estructuras con
  otras actividades.
- No se tocan las intenciones de la fase de datos personales.
- No se enseña a BETO que una palabra mal oída («Fi», «C») sea «sí»: aceptar debe exigir
  un sí claro.

Determinista (semilla fija): uv run python datasets/intenciones/generar_parafrasis_v1.py
"""

from __future__ import annotations

import csv
import random
import re
import unicodedata
from pathlib import Path

SEMILLA = 2026
DESTINO = Path(__file__).with_name("parafrasis_v1.csv")
ETIQUETAS = {"solicitar_actividad": 1, "proporcionar_preferencia": 2, "aceptar_actividad": 3,
             "rechazar_actividad": 4, "cancelar_proceso": 12, "intencion_desconocida": 13}

# Actividades fuera del banco ciego (sustantivo, «aprender a…»).
ACTIVIDADES = [
    ("coro", "cantar en un coro"), ("canto", "cantar"), ("bailes de salón", "bailar en pareja"),
    ("baile en línea", "bailar"), ("taichí", "hacer taichí"), ("jardinería", "cuidar plantas"),
    ("fotografía", "hacer fotos"), ("gimnasia de mantenimiento", "hacer gimnasia"),
    ("bolillos", "hacer bolillos"), ("esmaltes", "esmaltar"), ("porcelana", "pintar porcelana"),
    ("cerámica", "hacer cerámica"), ("cocina", "cocinar"), ("guitarra", "tocar la guitarra"),
    ("pilates", "hacer pilates"), ("natación", "nadar"), ("petanca", "jugar a la petanca"),
    ("ganchillo", "hacer ganchillo"), ("costura", "coser"), ("historia del arte", "saber de arte"),
    ("muñecas de lana", "hacer muñecas de lana"), ("arte floral", "hacer ramos de flores"),
    ("pintura al óleo", "pintar al óleo"), ("sevillanas", "bailar sevillanas"),
]
BARRIOS = ["Russafa", "Patraix", "Benicalap", "El Cabanyal", "Orriols", "Torrefiel", "Nazaret",
           "Arrancapins", "Trinitat", "Marxalenes"]

# Preguntas que hace hoy PuenteVoz (contexto que ve BETO).
CTX_INICIO = ["¿En qué puedo ayudarte?", "¡Hola! ¿Qué actividad te gustaría hacer?", ""]
CTX_REPARAR = ["No te he entendido. ¿Qué actividad o trámite buscas?",
               "Dime solo el nombre de la actividad. Por ejemplo, yoga."]
CTX_OTRA = ["Vale. ¿Qué otra actividad quieres? Por ejemplo, ajedrez o yoga.",
            "No lo encuentro. ¿Buscamos otra actividad?",
            "La inscripción de {act} cerró el 25 de mayo. ¿Buscamos otra?"]
CTX_PROPUESTA = ["Tengo {act} en {barrio}. ¿Te interesa?", "¿Te interesa {act}? Dime sí o no.",
                 "En {barrio} no hay {act}. La más cercana está en {barrio2}. ¿Te interesa?"]

SOLICITAR = [
    "{a}", "{a}.", "{a}, por favor.", "Pues {a}.", "{A}, si hay.", "Lo de {a}.",
    "Quiero {a}.", "Quiero apuntarme a {a}.", "Me gustaría apuntarme a {a}.",
    "Quería apuntarme a {a}.", "Quisiera hacer {a}.", "Busco algo de {a}.",
    "¿Hay {a}?", "¿Tenéis {a}?", "¿Hay clases de {a}?", "¿Hay algún curso de {a}?",
    "Me gustaría {v}.", "Quiero aprender a {v}.", "Aprender a {v}.", "Me apetece {v}.",
    "A mí me gusta mucho {v}, ¿hay algo?", "Yo lo que quiero es {v}.",
    "Pues mira, a mí me gustaría {v}.", "Oye, ¿me apuntas a {a}?", "Apúntame a {a}.",
    "Ponme en {a}.", "Me han dicho que hay {a}, ¿me puedo apuntar?",
    "Mi hija dice que me apunte a {a}.", "Algo de {a} para mayores.", "Un taller de {a}.",
    "A ver si hay {a} por aquí.", "¿Dónde puedo hacer {a}?", "Me interesa {a}.",
    "Quiero ir a {a}.", "Me gustaría hacer algo de {a}.", "Y {a}, ¿hay?",
    "Pues entonces {a}.", "Mejor {a}.", "Y ahora busca {a}.", "Prueba con {a}.",
]
ACEPTAR = [
    "Sí, me apunto.", "Venga, vale.", "Pues sí.", "Esa me vale.", "Sí, sí.", "Claro que sí.",
    "Perfecto.", "Muy bien, apúntame.", "Sí, esa.", "Vale, esa misma.", "Me parece bien.",
    "Sí, me interesa.", "Venga, sí.", "Sí, adelante.", "Pues vale.", "Sí, quiero ir.",
    "Esa está bien.", "De acuerdo, esa.", "Sí, me gusta.", "Vale, me quedo con esa.",
    "Sí, apúntame ahí.", "Claro, esa.", "Me viene bien, sí.", "Sí, esa me encaja.",
]
RECHAZAR = [
    "No, esa no.", "Uy, no, eso no me gusta.", "Pues no.", "No me apetece.", "Otra cosa.",
    "Eso no.", "No, gracias, otra.", "Esa no me convence.", "No, prefiero otra.",
    "Mmm, no.", "No, eso tampoco.", "Busca otra, por favor.", "No me llama.",
    "Ni hablar.", "No, déjame ver otra.", "Esa no me pilla bien.", "Paso de esa.",
]
PREFERENCIA = [
    "Mejor por las mañanas.", "Por la tarde me va mejor.", "Que sea cerca de casa.",
    "Búscame en {b}.", "Mejor en {b}.", "Y en {b}, ¿hay?", "Prueba en {b}.",
    "¿Y por {b}?", "Que no sea muy lejos.", "Los lunes no puedo.", "Que sea gratis.",
    "Prefiero que sea en {b}.", "Mira en {b}, que vivo ahí.", "Algo más cerca de {b}.",
    "Entre semana mejor.", "Que no empiece muy temprano.",
]
CANCELAR = [
    "Déjalo.", "Olvídalo.", "Ya no quiero nada.", "Para, para.", "Lo dejamos aquí.",
    "Déjalo estar.", "No, ya no quiero seguir.", "Mejor lo dejamos.", "Cancela todo.",
    "Quita, quita, déjalo.",
]
DESCONOCIDA = [
    "Pon la radio.", "¿Qué hora es?", "Apaga la luz.", "Cuéntame un chiste.",
    "La farmacia.", "El autobús.", "¿Me llamas a un taxi?", "Pon las noticias.",
    "¿Cuánto cuesta el pan?", "Súbeme el volumen.", "¿Cómo se hace una tortilla?",
    "Quiero comprar zapatos.", "¿A qué hora abre el banco?", "Recuérdame tomar la pastilla.",
]


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def ruido_whisper(texto: str, r: random.Random) -> str:
    """Errores típicos de transcripción: minúsculas, sin signos, cambios s/c/z, b/v, ll/y, h muda."""
    t = texto
    if r.random() < .5:
        t = t.lower()
    if r.random() < .5:
        t = re.sub(r"[¿?¡!.,]", "", t).strip()
    if r.random() < .4:
        t = sin_acentos(t)
    cambios = [("ce", "se"), ("ci", "si"), ("z", "s"), ("v", "b"), ("b", "v"), ("ll", "y"),
               ("qu", "k"), (" h", " "), ("ción", "sión")]
    for _ in range(r.choice([1, 1, 2])):
        a, b = r.choice(cambios)
        posiciones = [m.start() for m in re.finditer(re.escape(a), t)]
        if posiciones:
            i = r.choice(posiciones)
            t = t[:i] + b + t[i + len(a):]
    return t


def main() -> None:
    r = random.Random(SEMILLA)
    filas: list[tuple[str, str, str]] = []

    def ctx(plantillas: list[str]) -> str:
        a1, a2 = r.sample(ACTIVIDADES, 2)
        b1, b2 = r.sample(BARRIOS, 2)
        return r.choice(plantillas).format(act=a1[0].capitalize(), barrio=b1, barrio2=b2)

    for plantilla in SOLICITAR:
        for _ in range(4):
            a, v = r.choice(ACTIVIDADES)
            texto = plantilla.format(a=a, A=a.capitalize(), v=v)
            texto = texto[0].upper() + texto[1:]
            contexto = ctx(r.choice([CTX_INICIO, CTX_INICIO, CTX_REPARAR, CTX_OTRA]))
            filas.append((texto, contexto, "solicitar_actividad"))
    for _ in range(25):  # pedir otra actividad mientras se ofrece una
        a, v = r.choice(ACTIVIDADES)
        filas.append((r.choice(["Prefiero {a}.", "Mejor {a}.", "No, quiero {a}.", "¿Y {a}? Eso me gusta más."])
                      .format(a=a), ctx(CTX_PROPUESTA), "solicitar_actividad"))
    for lista, intencion, contextos, veces in (
            (ACEPTAR, "aceptar_actividad", CTX_PROPUESTA, 3),
            (RECHAZAR, "rechazar_actividad", CTX_PROPUESTA, 3),
            (PREFERENCIA, "proporcionar_preferencia", CTX_PROPUESTA + CTX_OTRA, 3),
            (CANCELAR, "cancelar_proceso", CTX_INICIO + CTX_PROPUESTA + CTX_OTRA, 3),
            (DESCONOCIDA, "intencion_desconocida", CTX_INICIO + CTX_REPARAR, 2)):
        for plantilla in lista:
            for _ in range(veces):
                texto = plantilla.format(b=r.choice(BARRIOS))
                filas.append((texto, ctx(contextos), intencion))

    # Una parte con errores de transcripción (no las aceptaciones: un sí debe ser claro).
    con_ruido = [(ruido_whisper(t, r), c, i) for t, c, i in filas
                 if i != "aceptar_actividad" and r.random() < .3]
    vistos, salida = set(), []
    for t, c, i in filas + con_ruido:
        clave = (t.casefold(), c, i)
        if t.strip() and clave not in vistos:
            vistos.add(clave)
            salida.append((t, c, i))
    r.shuffle(salida)

    with DESTINO.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "texto", "contexto", "intencion", "label", "fuente", "id_fuente", "tipo_fuente",
                    "texto_original"])
        for n, (t, c, i) in enumerate(salida, 1):
            w.writerow([f"PA{n:04d}", t, c, i, ETIQUETAS[i], "PuenteVoz_parafrasis_v1", "", "sintetico", ""])
    from collections import Counter
    print(f"{len(salida)} frases en {DESTINO.name}:", dict(Counter(i for _, _, i in salida)))


if __name__ == "__main__":
    main()
