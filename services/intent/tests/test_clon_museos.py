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
from datetime import date, datetime, timedelta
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
    # 25 museos y, aparte, los 5 eventos de prueba.
    assert len(re.findall(r'class="tarjeta"', pagina)) == 25 + len(cargar_datos()["eventos"]) == 30
    assert "Eventos de prueba" in pagina
    assert 'href="tickets.php?c=12"' in pagina and "Semana Santa Marinera" in pagina
    assert len(cargar_datos()["museos"]) == 25


def test_todos_los_museos_con_venta_tienen_compra(clon):
    url, servidor = clon
    _, _, compra = leer(url + "/apps/tickets//tickets.php?c=12")
    assert "Paso 1: Elija el número de entradas" in compra.decode() and "***TipoEntrada12***" in compra.decode()
    _, _, otro = leer(url + "/apps/tickets/tickets.php?c=10")  # Ciencias Naturales: falló en la tablet el 17/12
    assert "Museo de Ciencias Naturales" in otro.decode() and "***TipoEntrada10***" in otro.decode()
    _, _, cuerpo = leer(url + "/apps/tickets/api/comprar.php", pedido(c=10))
    assert "pdf" in json.loads(cuerpo) and servidor.taquillas[10].compras
    assert "Almudín / Museo de la Mar" in leer(url + "/apps/tickets/tickets.php?c=16")[2].decode()
    _, _, estatica = leer(url + "/apps/tickets/static.php?c=18")  # sin venta en línea
    assert "Museo Fallero" in estatica.decode() and "Paso 1" not in estatica.decode()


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
    # La tarjeta viene puesta con datos de prueba, de solo lectura y sin nombre: el formulario solo manda la
    # orden de pagar esa compra. Lo pulsa la persona; el clon no cobra nada.
    campos = re.findall(r"<input[^>]*>", pagina)
    assert len(campos) == 3 and all("readonly" in c and "name=" not in c for c in campos)
    assert 'value="0000 0000 0000 0000"' in pagina and "Volver al listado" not in pagina
    localizador = respuesta["localizador"]
    assert leer(f"{url}/apps/tickets/imprimir/{localizador}.pdf")[0] == 404  # sin pagar, no hay entrada
    assert leer(f"{url}/apps/tickets/{respuesta['pago']}", {"tarjeta": "4111"})[0] == 404
    estado, _, pagado = leer(f"{url}/apps/tickets/pago/{localizador}/pagar", {})
    assert estado == 200 and "Pago completado" in pagado.decode()
    assert f"/apps/tickets/descargar/{localizador}.pdf" in pagado.decode()
    estado, cabeceras, pdf = leer(f"{url}/apps/tickets/descargar/{localizador}.pdf")
    assert estado == 200 and pdf.startswith(b"%PDF") and "attachment" in cabeceras["Content-Disposition"]
    assert "Pago completado" in leer(f"{url}/apps/tickets/{respuesta['pago']}")[2].decode()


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


# --- Eventos de prueba con entradas de pago (inventados) ----------------------------------------

def test_los_eventos_de_prueba_estan_marcados_y_tienen_su_compra(clon):
    url, _ = clon
    for evento in cargar_datos()["eventos"]:
        assert "evento de prueba" in evento["nombre"]
        _, _, pagina = leer(f"{url}/apps/tickets/tickets.php?c={evento['c']}")
        assert "Paso 1: Elija el número de entradas" in pagina.decode() and evento["cabecera_tipos"] in pagina.decode()


def test_evento_de_pago_lleva_a_la_pasarela_con_su_importe(clon):
    url, servidor = clon
    _, _, cuerpo = leer(url + "/apps/tickets/api/comprar.php",
                        pedido(c=90, hora="20:00", entradas={"general": 2, "reducida": 1}))
    respuesta = json.loads(cuerpo)
    assert "pago" in respuesta and "pdf" not in respuesta
    _, _, pagina = leer(f"{url}/apps/tickets/{respuesta['pago']}")
    assert "Pasarela de pago" in pagina.decode() and "15.00 €" in pagina.decode()
    assert servidor.taquillas[90].compras[respuesta["localizador"]].c == 90
    assert not servidor.taquilla.compras  # la del museo no se toca


def test_si_todas_las_entradas_son_gratis_no_hay_pasarela(clon):
    url, _ = clon
    _, _, gratis = leer(url + "/apps/tickets/api/comprar.php", pedido(c=92, hora="17:00", entradas={"mayores": 2}))
    gratis = json.loads(gratis)
    assert "pago" not in gratis and leer(f"{url}/apps/tickets/{gratis['pdf']}")[0] == 200
    _, _, mixta = leer(url + "/apps/tickets/api/comprar.php",
                       pedido(c=92, hora="17:00", entradas={"mayores": 1, "adulto": 1}))
    assert "pago" in json.loads(mixta)


def test_evento_con_dias_fijos(clon):
    url, servidor = clon
    con_sesion = f"{date(2026, 12, 19):%d/%m/%Y}"  # AHORA + 3 días
    _, _, cuerpo = leer(f"{url}/apps/tickets/api/franjas.php?c=91&fecha=17/12/2026")
    assert all(f["libres"] == 0 for f in json.loads(cuerpo)["franjas"])
    estado, _, cuerpo = leer(url + "/apps/tickets/api/comprar.php",
                             pedido(c=91, fecha="17/12/2026", hora="19:00", entradas={"general": 1}))
    assert estado == 422 and json.loads(cuerpo)["error"] == "Ese día no hay sesión."
    _, _, cuerpo = leer(f"{url}/apps/tickets/api/franjas.php?c=91&fecha={con_sesion}")
    assert json.loads(cuerpo)["franjas"] == [{"hora": "19:00", "libres": 30}]
    assert con_sesion in servidor.taquillas[91].museo["fechas"]


def test_evento_nominativo_exige_sus_datos_obligatorios(clon):
    url, servidor = clon
    compra = lambda datos: leer(url + "/apps/tickets/api/comprar.php",
                                pedido(c=93, hora="18:00", entradas={"general": 1}, datos=datos))
    estado, _, cuerpo = compra(dict(DATOS, documento=""))
    assert estado == 422 and json.loads(cuerpo)["error"] == "El campo DNI es obligatorio."
    datos = dict(DATOS, nombre="Clara", apellidos="Montes Naval", documento="12345678Z", movil="612345678")
    _, _, cuerpo = compra(datos)
    respuesta = json.loads(cuerpo)
    assert "pago" in respuesta
    assert servidor.taquillas[93].compras[respuesta["localizador"]].datos["movil"] == "612345678"
    # El de la Semana Santa sigue pidiendo solo el email, como la web real.
    assert "obligatorios" not in servidor.taquilla.museo


def test_la_pagina_marca_los_obligatorios_del_evento(clon):
    url, _ = clon
    _, _, pagina = leer(f"{url}/apps/tickets/tickets.php?c=94")
    datos = re.search(r"<script>window\.MUSEO = (.*?);</script>", pagina.decode(), re.S).group(1)
    assert json.loads(datos.replace("<\\/", "</"))["obligatorios"] == ["nombre", "movil", "codigo_postal", "localidad"]


def test_los_localizadores_no_se_repiten_entre_paginas(clon):
    url, _ = clon
    a = json.loads(leer(url + "/apps/tickets/api/comprar.php", pedido())[2])["localizador"]
    b = json.loads(leer(url + "/apps/tickets/api/comprar.php", pedido(c=90, hora="20:00",
                                                                      entradas={"general": 1}))[2])["localizador"]
    assert a != b


@pytest.mark.skipif(importlib.util.find_spec("playwright") is None or not NAVEGADORES.exists(),
                    reason="Playwright no instalado")
def test_en_el_navegador_la_compra_del_evento_acaba_en_la_pasarela(monkeypatch):
    """La página real del clon, pulsada como lo haría una persona (el reloj del navegador es el de hoy)."""
    from playwright.sync_api import sync_playwright

    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
    servidor = crear_servidor(0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{servidor.server_address[1]}"
    manana = f"{date.today() + timedelta(days=1):%d/%m/%Y}"
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            pagina = nav.new_page()
            pagina.goto(url + "/apps/tickets/tickets.php?c=90")
            pagina.click("#gdpr-cookie-reject")  # el aviso de cookies tapa la página, como en la real
            pagina.click("#desfecha")  # calendario: el día y «Ok»
            pagina.locator(f'.daterangepicker td.available[data-fecha="{manana}"]').first.click()
            pagina.click(".daterangepicker .applyBtn")
            pagina.wait_for_selector("#s1")
            pagina.click("#s1")  # la cantidad, en su lista
            pagina.locator("#s1 + .dropdown-ticket div", has_text="2").first.click()
            pagina.click("#tablaprecios thead")
            pagina.click("#isig button")
            pagina.click("#tcontenido tr:has(th:text-is('21:00')) td.verde")  # aparta las plazas
            pagina.wait_for_selector("#tcontenido td.amarillo")
            assert sum(n for *_, n, _ in servidor.taquillas[90].apartadas.values()) == 2
            pagina.click("#isig button")
            pagina.fill("#email", "maria.prueba@example.invalid")
            pagina.click("#isig button")  # sin la casilla: aviso, como la web
            assert pagina.locator("#textogenerico").is_visible()
            pagina.click("#cuadro-condiciones ins")  # la casilla está tapada por su cuadro (iCheck)
            assert pagina.is_checked("#condiciones")
            pagina.click("#isig button")
            pagina.wait_for_url("**/apps/tickets/pago/SIM*")
            assert "12.00 €" in pagina.content()
            nav.close()
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_tocar_una_hora_aparta_las_plazas_y_caducan_solas(clon):
    url, servidor = clon
    t = servidor.taquilla
    dia = date(2026, 12, 17)
    assert t.prerreservar("pagina-a", dia, "10:00", 48)
    libres = lambda token=None: next(f["libres"] for f in t.franjas(dia, token) if f["hora"] == "10:00")
    assert libres() == 2 and libres("pagina-a") == 50  # la propia página ve las suyas como libres
    assert not t.prerreservar("pagina-b", dia, "10:00", 3)  # «Tope Alcanzado»
    assert t.prerreservar("pagina-a", dia, "10:30", 48) and libres() == 50  # cambiar de hora suelta la anterior
    _, _, cuerpo = leer(url + "/apps/tickets/api/prerreserva.php",
                        {"c": 12, "fecha": "17/12/2026", "hora": "10:30", "total": 3, "token": "pagina-b"})
    assert json.loads(cuerpo) == {"ok": 0}
    compra, error = t.comprar(pedido(fecha="17/12/2026", hora="10:30", entradas={"individual": 2}, token="pagina-a"))
    assert error is None and "pagina-a" not in t.apartadas  # al comprar, lo apartado pasa a vendido
    t.reloj = lambda: AHORA + timedelta(minutes=16)
    assert t.prerreservar("pagina-c", dia, "11:00", 50)
    t.reloj = lambda: AHORA + timedelta(minutes=32)
    assert next(f["libres"] for f in t.franjas(dia) if f["hora"] == "11:00") == 50  # sin comprar, caduca


def test_la_pagina_de_compra_tiene_la_estructura_de_la_real(clon):
    url, _ = clon
    pagina = leer(url + "/apps/tickets/tickets.php?c=12")[2].decode()
    for marca in ('id="desfecha"', 'id="formuprecio"', 'id="isig"', 'id="iant"', 'id="icen"', 'id="gdpr-cookie-message"',
                  'id="email"', 'id="tipdoc"', 'id="dni"', 'id="codvia"', 'id="cp"', 'id="textolocalidad"',
                  'id="textoprovincia"', 'id="movil"', 'id="codpais"', 'id="condiciones"', 'class="iCheck-helper"',
                  'id="textoalerta"', 'id="textogenerico"'):
        assert marca in pagina, marca
    assert "<select" not in pagina.split('id="c2"')[0].split('id="c1"')[1]  # sin desplegables en el paso 1
