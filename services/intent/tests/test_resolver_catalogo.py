"""Pruebas offline de localización municipal: no se envían formularios."""

import httpx
import pytest

from resolver_pagina.catalogo import DOMINIOS, resolver_actividad_catalogo
from resolver_pagina.formulario import inspeccionar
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


def test_ficha_publica_torrent_no_se_puede_sustituir_por_otra():
    url = "https://inscripciones.torrent.es/events/dona-comunicacion-y-gestion-de-conflictos/"
    nombre = "Comunicación y gestión de conflictos"
    html = f"<h1>{nombre}</h1><a>Reservar ahora</a>"
    llamadas = []

    def leer(destino, dominios):
        llamadas.append(destino)
        assert dominios == frozenset({"inscripciones.torrent.es"})
        return destino, html

    assert resolver_actividad_catalogo(nombre, url, url, lector=leer)["url"] == url
    assert llamadas == [url]
    otro = url.replace("dona-comunicacion-y-gestion-de-conflictos", "otra-ficha")
    assert resolver_actividad_catalogo(nombre, url, url, lector=lambda *_: (otro, html))["motivo"] == "portal_no_verificado"


def test_solo_prepara_lectura_para_ruta_privada_verificada(monkeypatch):
    url = "https://saludaalsol.com/clases/"
    nombre = "Clase de prueba de yoga"
    html = "<h1>Clases de yoga en Manises</h1><h2>¿Quieres probar una clase?</h2><p>Reserva tu clase</p>"
    def responder(request):
        if not request.headers.get("User-Agent", "").startswith("Mozilla/"):
            return httpx.Response(403)
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)

    cliente = httpx.Client(transport=httpx.MockTransport(responder), follow_redirects=False)
    monkeypatch.setattr(web.httpx, "Client", lambda **kwargs: cliente)
    assert resolver_actividad_catalogo(nombre, url, url)["url"] == url
    assert inspeccionar(nombre, url) == (url, "listado_municipal", ())
    alta = "https://vestpadelclub.com/Signup.aspx"
    assert resolver_actividad_catalogo(nombre, url, alta)["motivo"] == "tramite_no_autorizado"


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


def test_lector_conserva_la_peticion_original_si_el_ayuntamiento_responde(monkeypatch):
    nombre = "Circo Wonderland de Navidad"

    def responder(request):
        if request.headers["User-Agent"].startswith("Mozilla"):
            return httpx.Response(503)
        return httpx.Response(200, headers={"Content-Type": "text/html"},
                              text=f"<h1>{nombre}</h1><p>Inscripción</p>")

    crear_cliente = httpx.Client
    monkeypatch.setattr(web.httpx, "Client",
                        lambda **kwargs: crear_cliente(transport=httpx.MockTransport(responder), **kwargs))
    assert resolver_actividad_catalogo(nombre, FUENTE, PORTAL)["url"] == PORTAL
