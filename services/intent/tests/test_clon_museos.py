"""Clon de pruebas de la venta de entradas de museos: rutas, compra completa y PDF «Versión para imprimir».

Datos inventados. El servidor solo escucha en 127.0.0.1 y no sale nada a internet.
"""
import importlib.util
import json
import re
import threading
import urllib.error
import urllib.request
import zlib
from datetime import date, datetime
from pathlib import Path

import pytest

from resolver_pagina.clon_museos import (MARCA, NOMBRE_PDF, Compra, cargar_datos, crear_servidor,
                                         enmascarar_documento, pdf_version_para_imprimir)

AHORA = datetime(2026, 12, 16, 16, 57)
DATOS = {"email": "maria.prueba@example.invalid", "nombre": "María", "apellidos": "Prueba Inventada",
         "tipo_documento": "Dni", "documento": "12345678Z", "tipo_via": "CALLE",
         "direccion": "De Prueba 1", "codigo_postal": "46001", "localidad": "València",
         "provincia": "Valencia", "movil": "600000000", "pais": "ESPAÑA"}


@pytest.fixture()
def clon():
    servidor = crear_servidor(0, reloj=lambda: AHORA)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}", servidor
    servidor.shutdown()
    servidor.server_close()


def leer(url, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    peticion = urllib.request.Request(url, data=datos, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def pedido(**cambios):
    base = {"fecha": "16/12/2026", "hora": "17:00", "entradas": {"individual": 1}, "datos": dict(DATOS),
            "proteccion_datos": True}
    return base | cambios


def test_el_listado_tiene_los_25_museos_con_las_rutas_reales(clon):
    url, _ = clon
    estado, _, cuerpo = leer(url + "/apps/tickets//index.php?idioma=castellano")
    pagina = cuerpo.decode()
    assert estado == 200 and "CLON DE PRUEBAS" in pagina
    assert len(re.findall(r'class="tarjeta"', pagina)) == 25
    assert 'href="tickets.php?c=12"' in pagina and "Semana Santa Marinera" in pagina
    assert len(cargar_datos()["museos"]) == 25


def test_solo_la_semana_santa_tiene_la_compra_completa(clon):
    url, _ = clon
    _, _, compra = leer(url + "/apps/tickets//tickets.php?c=12")
    assert "Paso 1: Elija el número de entradas" in compra.decode() and "***TipoEntrada12***" in compra.decode()
    _, _, otro = leer(url + "/apps/tickets/tickets.php?c=9")
    assert "Torres de Serranos" in otro.decode() and "solo está completa la compra" in otro.decode()


def test_las_franjas_pasadas_de_hoy_salen_sin_plazas(clon):
    url, _ = clon
    _, _, cuerpo = leer(url + "/apps/tickets/api/franjas.php?fecha=16/12/2026")
    franjas = {f["hora"]: f["libres"] for f in json.loads(cuerpo)["franjas"]}
    assert franjas["10:00"] == 0 and franjas["16:30"] == 0
    assert franjas["17:00"] == 50 and franjas["18:30"] == 50


def test_compra_completa_hasta_el_pdf(clon):
    url, servidor = clon
    # La web real usa «/apps/tickets//…»: las rutas relativas heredan la doble barra.
    estado, _, cuerpo = leer(url + "/apps/tickets//api/comprar.php", pedido())
    respuesta = json.loads(cuerpo)
    assert estado == 200 and re.fullmatch(r"SIM\d{9}", respuesta["localizador"])
    estado, cabeceras, pdf = leer(f"{url}/apps/tickets/{respuesta['pdf']}")
    assert estado == 200 and cabeceras["Content-Type"] == "application/pdf" and pdf.startswith(b"%PDF-1.4")
    assert "inline" in cabeceras["Content-Disposition"]
    _, cabeceras, _ = leer(f"{url}/apps/tickets/{respuesta['descarga']}")
    assert cabeceras["Content-Disposition"].startswith("attachment")
    assert "Versi%C3%B3n%20para%20imprimir.pdf" in cabeceras["Content-Disposition"]
    _, _, franjas = leer(url + "/apps/tickets/api/franjas.php?fecha=16/12/2026")
    assert {f["hora"]: f["libres"] for f in json.loads(franjas)["franjas"]}["17:00"] == 49


@pytest.mark.parametrize(("cambios", "error"), [
    ({"datos": {**DATOS, "email": ""}}, "Email es obligatorio"),
    ({"proteccion_datos": False}, "protección de datos"),
    ({"entradas": {"individual": 0}}, "número de entradas"),
    ({"entradas": {"grupos": 5}}, "entre 10 y 50"),
    ({"hora": "10:00"}, "No quedan plazas"),
    ({"hora": "09:00"}, "horario de visita"),
    ({"fecha": "2026-12-16"}, "fecha no es válida"),
])
def test_la_compra_se_valida_como_en_la_web(clon, cambios, error):
    url, servidor = clon
    estado, _, cuerpo = leer(url + "/apps/tickets/api/comprar.php", pedido(**cambios))
    assert estado == 422 or estado == 400
    assert error in json.loads(cuerpo)["error"]
    assert not servidor.taquilla.compras


def _texto_del_pdf(pdf: bytes) -> str:
    flujo = re.search(rb"stream\n(.*?)\nendstream", pdf, re.S)[1]
    try:
        flujo = zlib.decompress(flujo)
    except zlib.error:
        pass
    texto = flujo.decode("latin-1").encode("latin-1").decode("cp1252")
    return re.sub(r"\\([()\\])", r"\1", texto)  # paréntesis escapados en las cadenas PDF


def test_el_pdf_copia_la_estructura_pero_no_vale_como_entrada():
    museo = cargar_datos()["semana_santa"]
    compra = Compra("SIM000000007", AHORA, date(2026, 12, 16), "17:00", [("Individual", 1, 0.0)], dict(DATOS))
    texto = _texto_del_pdf(pdf_version_para_imprimir(compra, museo))
    for esperado in ("COMPRA DE ENTRADAS", "SIM000000007 16/12/26 16:57", "Individual",
                     "Museu De La Setmana Santa - 16/12/2026 17:00", "Prueba Inventada María",
                     "*****678*", "Sin Importe", "C/ Rosari, 1", "46011 València (València)", MARCA,
                     "CLON DE PRUEBAS"):
        assert esperado in texto
    assert "12345678Z" not in texto  # el documento sale enmascarado
    assert "AJUNTAMENT" not in texto.upper()  # sin el escudo ni el nombre del Ayuntamiento


def test_enmascarar_documento_como_el_justificante_real():
    assert enmascarar_documento("12345003X") == "*****003*"
    assert enmascarar_documento("X1234567L") == "*****567*"
    assert enmascarar_documento("123") == "***"


def test_el_nombre_del_pdf():
    assert NOMBRE_PDF == "Versión para imprimir.pdf"


@pytest.fixture()
def clon_de_pago():
    servidor = crear_servidor(0, reloj=lambda: AHORA, precio=2.0)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}", servidor
    servidor.shutdown()
    servidor.server_close()


def test_con_importe_los_datos_llevan_a_la_pasarela_y_no_hay_pdf(clon_de_pago):
    url, _ = clon_de_pago
    _, _, cuerpo = leer(url + "/apps/tickets//api/comprar.php", pedido())
    respuesta = json.loads(cuerpo)
    assert respuesta["pago"] == f"pago/{respuesta['localizador']}" and "pdf" not in respuesta
    estado, _, pagina = leer(f"{url}/apps/tickets//{respuesta['pago']}")
    pagina = pagina.decode()
    assert estado == 200 and "Pasarela de pago" in pagina and "2.00 €" in pagina
    # Los campos de tarjeta están desactivados, sin nombre y sin botón: nada puede enviarse.
    campos = re.findall(r"<input[^>]*>", pagina)
    assert len(campos) == 3 and all("disabled" in c and "name=" not in c for c in campos)
    assert "<button" not in pagina and 'type="submit"' not in pagina
    assert leer(f"{url}/apps/tickets/imprimir/{respuesta['localizador']}.pdf")[0] == 404
    assert leer(f"{url}/apps/tickets/{respuesta['pago']}", {"tarjeta": "4111"})[0] == 404


NAVEGADORES = Path(__file__).resolve().parents[3] / "models/playwright"


@pytest.mark.skipif(importlib.util.find_spec("playwright") is None or not NAVEGADORES.exists(),
                    reason="Playwright no instalado")
def test_el_lector_del_portal_reconoce_la_pasarela_y_no_lee_la_tarjeta(clon_de_pago, monkeypatch):
    from playwright.sync_api import sync_playwright

    from resolver_pagina.inscripcion import _script
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
    url, _ = clon_de_pago
    _, _, cuerpo = leer(url + "/apps/tickets/api/comprar.php", pedido())
    script, args = _script(), {"accion": "estado", "nombre": "Museo", "centro": None}
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pagina = nav.new_page()
        pagina.goto(url + "/apps/tickets/tickets.php?c=12")
        assert pagina.evaluate(script, args)["pago"] is False
        pagina.goto(f"{url}/apps/tickets/{json.loads(cuerpo)['pago']}")
        estado = pagina.evaluate(script, args)
        assert estado["pago"] is True and estado["campos"] == []
        assert pagina.evaluate(script, {**args, "accion": "resultado"})["pago"] is True
        nav.close()
