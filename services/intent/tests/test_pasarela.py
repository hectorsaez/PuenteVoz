"""Traspaso a la pasarela de pago del banco (web real de museos): enlace de un solo uso y lectura del formulario.

Sin internet: el formulario del banco es una página de ejemplo con campos inventados.
"""
import os
from pathlib import Path

import pytest

from resolver_pagina import pasarela
from resolver_pagina.entradas import _LEER_PASARELA
from resolver_pagina.pasarela import EnvioPasarela, obtener, pagina_envio, registrar

ENVIO = EnvioPasarela("https://banco.example/sis/realizarPago",
                      (("Ds_SignatureVersion", "HMAC_SHA256_V1"), ("Ds_MerchantParameters", "eyJhIjoiYiJ9"),
                       ("Ds_Signature", "abc+/=")))


def test_registrar_y_obtener_hasta_que_caduca():
    ruta = registrar(ENVIO, ahora=1000.0)
    assert ruta.startswith(pasarela.PREFIJO)
    codigo = ruta[len(pasarela.PREFIJO):]
    assert len(codigo) >= 20
    assert obtener(codigo, ahora=1000.0 + pasarela.CADUCIDAD - 1) == ENVIO
    assert obtener(codigo, ahora=1000.0 + pasarela.CADUCIDAD) is None
    assert obtener(codigo, ahora=1000.0) is None  # caducado se borra
    assert obtener("no-existe") is None


def test_solo_destinos_https():
    with pytest.raises(ValueError):
        registrar(EnvioPasarela("http://banco.example/pago", ()))
    with pytest.raises(ValueError):
        registrar(EnvioPasarela("javascript:alert(1)", ()))


def test_la_pagina_envia_el_formulario_tal_cual_y_escapado():
    html = pagina_envio(EnvioPasarela("https://banco.example/pago?a=1&b=2",
                                      (("Ds_Signature", 'x"><script>alert(1)</script>'),)))
    assert 'method="post"' in html
    assert 'action="https://banco.example/pago?a=1&amp;b=2"' in html
    assert "<script>alert(1)</script>" not in html
    assert 'value="x&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"' in html
    assert 'document.getElementById("pasarela").submit()' in html


NAVEGADORES = Path(__file__).resolve().parents[3] / "models" / "playwright"


@pytest.fixture(scope="module")
def pagina():
    playwright = pytest.importorskip("playwright.sync_api")
    if not NAVEGADORES.is_dir():
        pytest.skip("Sin navegadores de Playwright en models/playwright.")
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
    with playwright.sync_playwright() as pw:
        navegador = pw.chromium.launch()
        p = navegador.new_page()
        yield p
        navegador.close()


# Como queda #c4 de la web real tras q.php (estructura de funcionesajax.js, valores inventados).
C4 = """<div id="c4">
<form id="pasarelaform2" method="post" action="https://banco.example/sis/realizarPago">
  <input type="hidden" name="Ds_MerchantParameters" value="GUARDAR"></form>
<form id="forminsite" method="post" action="/apps/tickets/insite.php"><input type="hidden" id="tokenINSITE" value=""></form>
<form id="pasarela" method="post" action="https://banco.example/sis/realizarPago">
  <input type="hidden" name="Ds_SignatureVersion" value="HMAC_SHA256_V1">
  <input type="hidden" name="Ds_MerchantParameters" value="PEDIDO">
  <input type="hidden" name="Ds_Signature" value="FIRMA">
  <button type="button" onclick="continuarToken()">Continuar</button>
</form></div>"""


def test_lee_el_formulario_pasarela_y_no_los_de_guardar_tarjeta(pagina):
    pagina.set_content(C4)
    visto = pagina.evaluate(_LEER_PASARELA, "https://museo.example")
    f = visto["formulario"]
    assert f["accion"] == "https://banco.example/sis/realizarPago"
    assert f["metodo"] == "post"
    assert f["campos"] == [["Ds_SignatureVersion", "HMAC_SHA256_V1"], ["Ds_MerchantParameters", "PEDIDO"],
                           ["Ds_Signature", "FIRMA"]]
    assert visto["insite"] is True


def test_solo_insite_no_da_formulario(pagina):
    pagina.set_content('<div id="c4"><form id="forminsite" method="post" action="https://museo.example/x">'
                       '<input type="hidden" id="tokenINSITE" value=""></form></div>')
    visto = pagina.evaluate(_LEER_PASARELA, "https://museo.example")
    assert visto["formulario"] is None and visto["insite"] is True
