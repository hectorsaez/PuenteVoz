"""Enlaces de un solo uso a la pasarela y al PDF del clon de museos, para abrirlos desde la tablet.

Contra el clon real en 127.0.0.1; datos inventados y nada sale a internet.
"""
import json
import threading
import urllib.request
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import crear_app
from api.puente_clon import PuenteClon
from resolver_pagina.clon_museos import crear_servidor

AHORA = datetime(2026, 12, 16, 16, 57)
DATOS = {"email": "maria.prueba@example.invalid", "nombre": "María", "apellidos": "Prueba Inventada",
         "tipo_documento": "Dni", "documento": "12345678Z", "tipo_via": "CALLE",
         "direccion": "De Prueba 1", "codigo_postal": "46001", "localidad": "València",
         "provincia": "Valencia", "movil": "600000000", "pais": "ESPAÑA"}
TOKEN = "secreto-de-prueba"


@pytest.fixture()
def clon():
    servidor = crear_servidor(0, reloj=lambda: AHORA)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()
    servidor.server_close()


def comprar(url, **cambios):
    pedido = {"fecha": "16/12/2026", "hora": "17:00", "entradas": {"individual": 1}, "datos": dict(DATOS),
              "proteccion_datos": True} | cambios
    peticion = urllib.request.Request(url + "/apps/tickets/api/comprar.php", data=json.dumps(pedido).encode(),
                                      headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(peticion) as r:
        return json.loads(r.read())


class Gestor:
    """Responde siempre con la dirección que se le dé (la pasarela o el PDF del clon)."""

    def __init__(self, url, entrada=None):
        self.url, self.entrada = url, entrada

    def crear_sesion(self):
        return SimpleNamespace(id="s1", recogiendo_datos=False)

    def procesar(self, sesion, texto, **_):
        url = self.url
        entrada = dict(self.entrada) if self.entrada else None
        return SimpleNamespace(como_dict=lambda: {"texto": "Listo.", "motivo": "pago_municipal", "url_portal": url,
                                                  "entrada": entrada})


def test_solo_acepta_un_clon_en_este_equipo():
    with pytest.raises(ValueError):
        PuenteClon("https://museosvalencia.omesa.es")


def test_las_direcciones_que_no_son_del_clon_no_cambian(clon):
    puente = PuenteClon(clon)
    assert puente.reescribir("https://www.valencia.es/apuntate-online/") == "https://www.valencia.es/apuntate-online/"
    assert puente.reescribir(None) is None


def test_la_pasarela_se_abre_por_el_servidor_con_un_codigo(clon):
    pago = comprar(clon, c=90, hora="20:00", entradas={"general": 2})["pago"]
    puente = PuenteClon(clon)
    enlace = puente.reescribir(f"{clon}/apps/tickets/{pago}")
    assert enlace.startswith("/clon-museos/") and "127.0.0.1" not in enlace
    codigo = enlace.removeprefix("/clon-museos/")
    estado, cuerpo, cabeceras = puente.pedir(codigo)
    html = cuerpo.decode()
    assert estado == 200 and "Pasarela de pago" in html and "12.00 €" in html
    assert cabeceras["Cache-Control"] == "no-store"
    assert f'href="/clon-museos/{codigo}/apps/tickets/estilo.css"' in html
    assert 'href="/apps/tickets/' not in html  # el listado y el inicio quedan en texto, sin enlace
    assert puente.pedir(codigo, "apps/tickets/estilo.css")[0] == 200
    assert puente.pedir(codigo, "apps/tickets/index.php")[0] == 404  # el código no da otras páginas
    assert puente.pedir("inventado")[0] == 404
    # «Pagar» (pago simulado) y, después, la entrada en PDF de esa misma compra, por el mismo código.
    localizador = pago.removeprefix("pago/")
    accion = f"/clon-museos/{codigo}/apps/tickets/pago/{localizador}/pagar"
    assert f'action="{accion}"' in html
    assert puente.pedir(codigo, f"apps/tickets/descargar/{localizador}.pdf")[0] == 404  # sin pagar, nada
    estado, cuerpo, _ = puente.pedir(codigo, accion.split(codigo + "/")[1], "POST")
    assert estado == 200 and f"/clon-museos/{codigo}/apps/tickets/descargar/{localizador}.pdf" in cuerpo.decode()
    estado, pdf, cabeceras = puente.pedir(codigo, f"apps/tickets/descargar/{localizador}.pdf")
    assert estado == 200 and pdf.startswith(b"%PDF") and cabeceras["Content-Type"] == "application/pdf"
    assert puente.pedir(codigo, "apps/tickets/api/comprar.php", "POST")[0] == 404  # nada más por POST
    assert puente.pedir(codigo, "apps/tickets/descargar/SIM000000999.pdf")[0] == 404  # ni otra compra


def test_el_enlace_caduca(clon):
    puente = PuenteClon(clon, caducidad=-1)
    enlace = puente.reescribir(clon + "/apps/tickets/index.php")
    assert puente.pedir(enlace.removeprefix("/clon-museos/"))[0] == 404


def test_la_api_cambia_el_enlace_y_sirve_el_pdf_sin_token(clon):
    pdf = comprar(clon, c=92, hora="17:00", entradas={"mayores": 1})["pdf"]
    app = crear_app(lambda b: b.decode(), Gestor(f"{clon}/apps/tickets/{pdf}"), token=TOKEN, servir_web=False,
                    clon_museos=clon)
    cliente = TestClient(app)
    cabecera = {"Authorization": f"Bearer {TOKEN}"}
    sesion = cliente.post("/api/sesiones", headers=cabecera).json()["sesion_id"]
    respuesta = cliente.post(f"/api/sesiones/{sesion}/texto", json={"texto": "sí"}, headers=cabecera).json()
    enlace = respuesta["respuesta"]["url_portal"]
    assert enlace.startswith("/clon-museos/")
    descarga = cliente.get(enlace)  # el navegador de la tablet no manda el token
    assert descarga.status_code == 200
    assert descarga.headers["content-type"].startswith("application/pdf")
    assert descarga.content.startswith(b"%PDF")


def test_sin_clon_no_hay_ruta_ni_cambio(clon):
    app = crear_app(lambda b: b.decode(), Gestor(f"{clon}/apps/tickets/index.php"), token=TOKEN, servir_web=False)
    cliente = TestClient(app)
    cabecera = {"Authorization": f"Bearer {TOKEN}"}
    sesion = cliente.post("/api/sesiones", headers=cabecera).json()["sesion_id"]
    respuesta = cliente.post(f"/api/sesiones/{sesion}/texto", json={"texto": "sí"}, headers=cabecera).json()
    assert respuesta["respuesta"]["url_portal"].startswith(clon)
    assert cliente.get("/clon-museos/loquesea").status_code == 404


def test_la_ficha_de_una_entrada_de_pago_baja_el_pdf_por_el_mismo_codigo(clon):
    localizador = comprar(clon, c=90, hora="20:00", entradas={"general": 1})["localizador"]
    ficha = {"localizador": localizador, "estado": "pendiente_pago"}
    app = crear_app(lambda b: b.decode(), Gestor(f"{clon}/apps/tickets/pago/{localizador}", ficha), token=TOKEN,
                    servir_web=False, clon_museos=clon)
    cliente = TestClient(app)
    cabecera = {"Authorization": f"Bearer {TOKEN}"}
    sesion = cliente.post("/api/sesiones", headers=cabecera).json()["sesion_id"]
    r = cliente.post(f"/api/sesiones/{sesion}/texto", json={"texto": "sí"}, headers=cabecera).json()["respuesta"]
    assert r["entrada"]["pdf"] == f"{r['url_portal']}/apps/tickets/descargar/{localizador}.pdf"
    assert cliente.get(r["entrada"]["pdf"]).status_code == 404  # sin pagar no hay entrada
    assert cliente.post(f"{r['url_portal']}/apps/tickets/pago/{localizador}/pagar").status_code == 200
    descarga = cliente.get(r["entrada"]["pdf"])  # lo que hace «Mis entradas» al volver de la pasarela
    assert descarga.status_code == 200 and descarga.content.startswith(b"%PDF")


def test_pasarela_real_de_museos_por_enlace_de_un_solo_uso():
    """El pedido que la web real iba a mandar al banco se abre desde el móvil; sin token, con el código."""
    from resolver_pagina.pasarela import EnvioPasarela, registrar
    app = crear_app(lambda b: b.decode(), Gestor("https://museosvalencia.omesa.es/apps/tickets/index.php"),
                    token=TOKEN, servir_web=False)
    cliente = TestClient(app)
    ruta = registrar(EnvioPasarela("https://banco.example/sis/realizarPago", (("Ds_Signature", "FIRMA"),)))
    pagina = cliente.get(ruta)
    assert pagina.status_code == 200
    assert 'action="https://banco.example/sis/realizarPago"' in pagina.text
    assert 'name="Ds_Signature" value="FIRMA"' in pagina.text
    assert pagina.headers["cache-control"] == "no-store"
    assert cliente.get("/pasarela-museos/codigo-que-no-existe-0000").status_code == 404
    assert cliente.get("/pasarela-museos/x").status_code == 404
