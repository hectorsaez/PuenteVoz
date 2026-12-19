"""Síes con más palabras, según lo que se esté preguntando (19/12/2026).

Ante «¿Te interesa el museo…?», «Sí, ese museo» o «Eso es, quiero ir» son un sí; ante «¿Abro la página?», «Sí,
ábrela» o «Sí, hazlo»; ante el permiso de datos, «Sí, te los doy»; ante «¿Es correcto?», «Sí, así es»; ante la
casilla, «Vale, lo acepto»; ante «¿Compro las entradas?», «Sí, confírmalo». La prueba de esfuerzo del 19/12
(docs/pruebas-esfuerzo-2026-12-19.md) mostró que esas frases se perdían.

Regla (la misma para todas las preguntas, cambia solo el vocabulario propio de cada una):
- hay al menos una forma clara de sí («sí», «vale», «claro», «de acuerdo», «eso es», «adelante», «acepto»…, o
  el verbo de lo que se pide: «ábrela», «cómpralas», «te los doy»);
- TODAS las palabras son de sí, de relleno corriente o propias de esa pregunta: «Sí, cómpralas para el martes»
  no es un sí (cambia algo), y se deja al resto del diálogo;
- ninguna negación ni duda: «no», «pero», «espera», «creo», «otro», «todavía», «mejor»… Ante la duda, no es sí
  y PuenteVoz vuelve a preguntar (nunca se abre, se usa un dato ni se compra por una frase dudosa).
"""
from __future__ import annotations

import re
import unicodedata

# «Sí» mal oído por el dictado sin que pueda ser otra palabra: «sii», «siii».
_SI_ALARGADO = re.compile(r"\bs+i{2,}\b")
# Frases que valen un sí.
_FRASES_SI = re.compile(r"\b(?:estoy de acuerdo|de acuerdo|claro que si|por supuesto|desde luego|eso es|asi es|"
                        r"me parece bien|muy bien|esta bien|esta correcto|es correcto|lo que tu digas)\b")
# Coletillas de pregunta al final de lo dicho: no cambian la respuesta.
_COLETILLAS = re.compile(r"\b(?:sabes lo que te digo|me entiendes|me explico|sabes|ya esta|y ya)\s*$")
SI = frozenset({"si", "vale", "ok", "okey", "okay", "claro", "venga", "perfecto", "adelante", "exacto", "correcto",
                "acepto", "conforme", "dale"})
# Interjecciones y apelativos que acompañan sin decir nada: «Ay, sí», «Hombre, claro», «Sí, hija».
RELLENO = frozenset({"ay", "uf", "oye", "mira", "hombre", "mujer", "hija", "hijo", "pues", "veras", "eh", "ah",
                     "oh", "anda", "por", "favor", "gracias", "muchas", "me", "te", "lo", "la", "le", "las", "los",
                     "ya", "eso", "si", "que", "bien", "muy", "genial", "estupendo"})
# Negación o duda: con cualquiera de estas, no es un sí.
DUDA = frozenset({"no", "ni", "nunca", "tampoco", "nada", "pero", "espera", "espere", "esperate", "creo", "supongo",
                  "quiza", "quizas", "igual", "tal", "vez", "todavia", "aun", "luego", "despues", "mejor", "otro",
                  "otra", "otros", "otras", "cambia", "cambiar", "pensar", "pensarlo", "pienso", "duda", "dudo",
                  "se", "sabia", "momento", "segundo", "cancela", "cancelar", "para", "deja", "dejalo", "olvida"})

# Lo propio de cada pregunta: (formas que por sí solas son un sí en ella, palabras que pueden acompañarlas).
PREGUNTAS = {
    # «¿Te interesa el Museo…?»
    "aceptacion": (frozenset({"interesa", "apetece", "gusta", "gustaria", "encanta", "quiero", "justo"}),
                   frozenset({"ese", "esa", "este", "esta", "es", "mismo", "misma", "museo", "actividad", "evento",
                              "visita", "concierto", "taller", "ruta", "ir", "ver", "verlo", "sacar", "sacame",
                              "saca", "comprar", "compra", "entrada", "entradas", "el", "al", "a", "mi", "para",
                              "apuntarme", "apuntame", "vamos", "ahi", "justo", "quiero", "interesa", "apetece",
                              "gusta", "gustaria", "encanta", "mucho"})),
    # «¿Abro la página de compra / del Ayuntamiento?»
    "apertura": (frozenset({"abrela", "abre", "abrela", "hazlo", "sigue", "sigamos", "continua"}),
                 frozenset({"abrela", "abre", "abrir", "abrirla", "hazlo", "haz", "pagina", "web", "puedes",
                            "sigue", "sigamos", "continua", "quiero", "verla", "vamos", "es", "esta"})),
    # «¿Me das permiso para usar tus datos…?» (dice_no y «…, creo» se siguen mirando antes)
    "permiso": (frozenset({"autorizo", "doy", "usalos", "usa", "puedes"}),
                frozenset({"autorizo", "doy", "dar", "usa", "usar", "usalos", "usarlos", "puedes", "mis", "datos",
                           "permiso", "mi", "tienes", "tiene", "los", "ahi", "van"})),
    # «He entendido «…». ¿Es correcto?»
    "dato": (frozenset({"exacto", "correcto"}),
             frozenset({"es", "esta", "asi", "ese", "esa", "has", "entendido", "lo", "eso", "perfecto"})),
    # «La página pide que confirmes esto: «…». ¿Es así?»
    "declaracion": (frozenset({"acepto", "confirmo", "leido", "cierto", "verdad"}),
                    frozenset({"acepto", "aceptar", "confirmo", "he", "leido", "lo", "estoy", "es", "cierto",
                               "verdad", "asi", "esta"})),
    # «¿Compro las entradas?» / «¿Envío la solicitud?»
    "compra": (frozenset({"compralas", "compralo", "comprala", "compra", "sacalas", "sacala", "sacalo",
                          "confirmalo", "confirmala", "confirma", "confirmo", "hazlo", "enviala", "mandala",
                          "apuntame", "inscribeme"}),
               frozenset({"compralas", "compralo", "comprala", "compra", "comprar", "sacalas", "sacala", "sacalo",
                          "confirmalo", "confirmala", "confirma", "confirmo", "hazlo", "haz", "enviala", "envia",
                          "mandala", "apuntame", "inscribeme", "las", "entradas", "entrada", "solicitud", "ya",
                          "puedes", "adelante"})),
}


def plano(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


def es_si_en(pregunta: str | None, texto: str) -> bool:
    """¿Es `texto` un sí a `pregunta` (una clave de PREGUNTAS)? Sin pregunta pendiente, nunca."""
    if pregunta not in PREGUNTAS:
        return False
    t = _SI_ALARGADO.sub("si", plano(texto))
    t = _COLETILLAS.sub("", t).strip()
    t = _FRASES_SI.sub(" si ", t)
    palabras = t.split()
    if not palabras or len(palabras) > 12 or DUDA & set(palabras):
        return False
    propias, acompanan = PREGUNTAS[pregunta]
    if not set(palabras) & (SI | propias):
        return False
    return set(palabras) <= SI | RELLENO | propias | acompanan
