"""Pruebas offline de localización municipal: no se envían formularios."""

import httpx
import pytest

from resolver_pagina.catalogo import DOMINIOS, resolver_actividad_catalogo
from resolver_pagina import web


FUENTE = "https://www.valencia.es/ficha-circo"
PORTAL = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4"
NOMBRE = "Celebración intergeneracional Navidad Circo Wonderland"


def test_sigue_enlace_oficial_desde_ficha():
    llamadas = []

    def leer(url, dominios):
        llamadas.append(url)
        if url == FUENTE:
            return url, '<h1>Circo Wonderland de Navidad</h1><a href="/apuntate-online/actividades.xhtml?programa=4">Inscripción online</a>'
        return url, "<p>Inscripción Navidad Circo</p>"

    r = resolver_actividad_catalogo(NOMBRE, FUENTE, None, lector=leer)
    assert r["accion"] == "mostrar_portal" and r["url"] == PORTAL
    assert llamadas == [FUENTE, PORTAL]


def test_no_confunde_otras_actividades_del_portal():
    def leer(url, dominios):
        return url, "<p>Inscripción Circo Wonderland Navidad</p>" if url == FUENTE else "<p>Inscripción celebración Navidad: taller</p>"

    assert resolver_actividad_catalogo(NOMBRE, FUENTE, PORTAL, lector=leer)["accion"] == "no_encontrado"


@pytest.mark.parametrize("url", ["https://example.org/inscripcion", "http://www.valencia.es/inscripcion",
                                "https://www.valencia.es.example.org/inscripcion"])
def test_no_consulta_destino_no_autorizado(url):
    def nunca(*args):
        pytest.fail("No se debe consultar una URL no autorizada")

    assert resolver_actividad_catalogo(NOMBRE, FUENTE, url, lector=nunca)["motivo"] == "tramite_no_autorizado"


def test_lector_no_sigue_redireccion_fuera_del_dominio(monkeypatch):
    llamadas = []

    def responder(request):
        llamadas.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://example.org/otra"})

    cliente = httpx.Client(transport=httpx.MockTransport(responder), follow_redirects=False)
    monkeypatch.setattr(web.httpx, "Client", lambda **kwargs: cliente)
    assert web.leer_pagina_autorizada(FUENTE, DOMINIOS) is None
    assert llamadas == [FUENTE]
