"""Filtro de red: con el puerto abierto, solo se aceptan conexiones de las redes permitidas."""

from fastapi.testclient import TestClient

from api import crear_app
from test_api import Beto, Localizador, Recomendador, auth
from orquestador.gestor import Orquestador

REDES = ["192.168.18.0/24", "127.0.0.0/8"]


def cliente(ip):
    gestor = Orquestador(Beto(), Recomendador(), localizador=Localizador())
    app = crear_app(lambda audio: "hola", gestor, token="t", servir_web=False, redes_permitidas=REDES)
    return TestClient(app, client=(ip, 50000))


def test_misma_red_puede_conectarse():
    assert cliente("192.168.18.42").get("/api/salud").status_code == 200
    assert cliente("127.0.0.1").get("/api/salud").status_code == 200


def test_otra_red_es_rechazada_incluso_con_token():
    for ip in ("192.168.1.10", "10.0.0.5", "8.8.8.8", "100.116.27.123"):
        c = cliente(ip)
        assert c.get("/api/salud").status_code == 403
        assert c.post("/api/sesiones", headers=auth("t")).status_code == 403


def test_ipv4_dentro_de_ipv6():
    assert cliente("::ffff:192.168.18.42").get("/api/salud").status_code == 200


def test_sin_filtro_no_se_restringe():
    gestor = Orquestador(Beto(), Recomendador(), localizador=Localizador())
    app = crear_app(lambda audio: "hola", gestor, token="t", servir_web=False)
    assert TestClient(app, client=("8.8.8.8", 1)).get("/api/salud").status_code == 200
