"""Vía de resolución acotada para una actividad del catálogo ya aceptada.

No utiliza la búsqueda genérica ni datos del usuario. Comparte las reglas de
enlaces del localizador existente y solo lee páginas públicas municipales.
Un portal verificado no acredita plazas ni una inscripción completada.
"""

from __future__ import annotations

from html.parser import HTMLParser
import re
import unicodedata
from urllib.parse import urljoin

from .web import PISTAS, _limpiar_html, elegir_enlace, leer_pagina_autorizada, url_autorizada


DOMINIOS = frozenset({"www.valencia.es"})


class _Enlaces(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.enlaces = []
        self.href = None
        self.texto = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.texto = []

    def handle_data(self, data):
        if self.href:
            self.texto.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.enlaces.append((" ".join(self.texto), self.href))
            self.href = None


def _palabras(texto: str) -> set[str]:
    n = unicodedata.normalize("NFKD", texto.casefold())
    return set(re.findall(r"\b[a-z0-9]{4,}\b", "".join(c for c in n if not unicodedata.combining(c))))


def _coincide(nombre: str, contenido: str) -> bool:
    claves = _palabras(nombre) - {"actividad", "actividades", "programa", "mayores", "municipal", "para",
                                "celebracion", "intergeneracional"}
    return bool(claves) and len(claves & _palabras(_limpiar_html(contenido))) >= min(2, len(claves))


def resolver_actividad_catalogo(nombre: str, url_fuente: str, url_tramite: str | None,
                               *, lector=leer_pagina_autorizada) -> dict:
    """Devuelve un destino municipal verificado o se abstiene; solo realiza GET."""
    fallo = {"accion": "no_encontrado"}
    if not url_autorizada(url_fuente, DOMINIOS):
        return {**fallo, "motivo": "fuente_no_autorizada"}
    if url_tramite and not url_autorizada(url_tramite, DOMINIOS):
        return {**fallo, "motivo": "tramite_no_autorizado"}
    fuente = lector(url_fuente, DOMINIOS)
    if not fuente or not url_autorizada(fuente[0], DOMINIOS):
        return {**fallo, "motivo": "fuente_no_verificada"}
    url_final, html_fuente = fuente
    if not _coincide(nombre, html_fuente) or not PISTAS.search(_limpiar_html(html_fuente)):
        return {**fallo, "motivo": "actividad_no_verificada_en_fuente"}
    if not url_tramite:
        enlaces = _Enlaces()
        enlaces.feed(html_fuente)
        candidatos = []
        for texto, href in enlaces.enlaces:
            destino = urljoin(url_final, href)
            if url_autorizada(destino, DOMINIOS):
                candidatos.append(f"[{texto}]({destino})")
        url_tramite = elegir_enlace("\n".join(candidatos), url_final, "Valencia")
    if not url_tramite or not url_autorizada(url_tramite, DOMINIOS):
        return {**fallo, "motivo": "sin_enlace_oficial"}
    tramite = lector(url_tramite, DOMINIOS)
    if not tramite or not url_autorizada(tramite[0], DOMINIOS):
        return {**fallo, "motivo": "portal_no_verificado"}
    if not _coincide(nombre, tramite[1]) or not PISTAS.search(_limpiar_html(tramite[1])):
        return {**fallo, "motivo": "actividad_no_verificada_en_portal"}
    return {"accion": "mostrar_portal", "url": tramite[0], "url_fuente": url_final,
            "motivo": "actividad_localizada_en_portal_municipal"}
