"""Nombres de actividad mal oídos por el reconocimiento de voz, sin LLM.

Compara cómo *suena* la frase (ortografía española simplificada: c/z/s, b/v, h muda, g/j…)
con cómo suena cada actividad del catálogo. Solo propone una actividad si el parecido es alto
y claramente mejor que el de la siguiente; si no, no adivina. El gestor siempre lo anuncia
(«Creo que dices…») y nunca acepta nada por esta vía.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

UMBRAL = 0.7
MARGEN = 0.08
RELLENO = frozenset("""quiero quisiera queria me gustaria hacer ser jugar al a la el los las en de
un una apuntarme apuntar inscribirme ir clases clase curso taller algo de por favor y o pues
bueno eh""".split())
REGLAS = [("qu", "k"), ("c(?=[ei])", "s"), ("z", "s"), ("c", "k"), ("v", "b"), ("w", "b"),
          ("h", ""), ("ll", "y"), ("g(?=[ei])", "j"), ("x", "s"), ("([a-z])\\1", "\\1")]


def sonido(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = " ".join(p for p in re.findall(r"[a-zñ]+", t) if p not in RELLENO)
    for patron, cambio in REGLAS:
        t = re.sub(patron, cambio, t)
    return t.replace(" ", "")


def actividad_parecida(texto: str, nombres: list[str]) -> str | None:
    dicho = sonido(texto)
    if len(dicho) < 4:
        return None
    puntos: dict[str, float] = {}
    for nombre in nombres:
        formas = {sonido(nombre), sonido(nombre.split()[0])}
        puntos[nombre] = max(difflib.SequenceMatcher(None, dicho, f).ratio() for f in formas if f)
    if not puntos:
        return None
    orden = sorted(puntos.items(), key=lambda t: -t[1])
    mejor, p = orden[0]
    # Otra actividad con la misma primera palabra («Pintura al óleo» / «Pintura sobre tela») es ambigua.
    rival = next((q for n, q in orden[1:] if sonido(n.split()[0]) != sonido(mejor.split()[0])), 0.0)
    empate = any(q == p for n, q in orden[1:])
    if p >= UMBRAL and p - rival >= MARGEN and not empate:
        return mejor
    return None
