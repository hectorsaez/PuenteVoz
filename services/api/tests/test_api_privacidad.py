"""Modo privado: sin caché de respuestas, sin trazas en los logs, activable por entorno."""

import logging

from api.privacidad import SinDetalles, activado_por_entorno
from test_api import auth, sesion, sistema


def test_salud_informa_del_modo_privado():
    c, *_ = sistema(modo_privado=True)
    assert c.get("/api/salud").json()["modo_privado"] is True


def test_respuestas_api_no_se_guardan_en_cache():
    c, *_ = sistema(modo_privado=True)
    s = sesion(c)
    r = c.post(f"/api/sesiones/{s}/audio", content=b"RIFF....WAVEfmt fake", headers=auth())
    assert r.headers["cache-control"] == "no-store"
    assert c.post("/api/sesiones", headers=auth()).headers["cache-control"] == "no-store"


def test_sin_modo_privado_no_cambia_la_cabecera_de_salud():
    c, *_ = sistema()
    assert "cache-control" not in c.get("/api/salud").headers


def test_los_logs_no_incluyen_trazas_con_texto_del_usuario():
    try:
        raise ValueError("mi DNI es 12345678Z")
    except ValueError:
        import sys
        registro = logging.LogRecord("x", logging.ERROR, __file__, 1, "Error en el recomendador (sesión %s)",
                                     ("abc",), sys.exc_info())
    assert SinDetalles().filter(registro)
    texto = logging.Formatter().format(registro)
    assert "12345678Z" not in texto
    assert texto == "Error en el recomendador (sesión abc) [ValueError]"


def test_activacion_por_entorno(monkeypatch):
    monkeypatch.setenv("PUENTEVOZ_MODO_PRIVADO", "1")
    assert activado_por_entorno()
    monkeypatch.setenv("PUENTEVOZ_MODO_PRIVADO", "0")
    assert not activado_por_entorno()
    monkeypatch.delenv("PUENTEVOZ_MODO_PRIVADO")
    assert not activado_por_entorno()


def test_cada_respuesta_dice_la_version_de_la_web():
    # La web abierta en la tablet la compara y se recarga al empezar otra conversación si es más vieja.
    import re
    from api.app import WEB
    c, *_ = sistema()
    version = re.search(r"app\.js\?v=(\w+)", (WEB / "index.html").read_text(encoding="utf-8"))[1]
    assert c.get("/api/salud").headers["x-puentevoz-web"] == version
    assert c.post("/api/sesiones", headers=auth()).headers["x-puentevoz-web"] == version
