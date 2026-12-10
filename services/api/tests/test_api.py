"""API de entrada con STT y orquestador sustituidos: sin modelos, sin red."""

from fastapi.testclient import TestClient

from api import crear_app
from orquestador.gestor import Orquestador, Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion

TOKEN = "secreto-de-prueba"
WAV = b"RIFF....WAVEfmt fake"


class Beto:
    def __init__(self):
        self.intencion = "solicitar_actividad"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class Recomendador:
    def buscar(self, peticion, filtros, tipos_rechazados):
        p = Propuesta("a1", "t", "Taller de pintura", "Centro Norte", None, "https://www.valencia.es/a", None, .9)
        return ResultadoBusqueda(p, "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Localizador:
    def localizar(self, propuesta):
        return ResultadoLocalizacion("https://www.valencia.es/portal", "portal_localizado")


def sistema(texto="quiero pintar", *, token=TOKEN, **kw):
    llamadas = []

    def transcriptor(audio):
        llamadas.append(audio)
        if isinstance(texto, Exception):
            raise texto
        return texto

    beto = Beto()
    gestor = Orquestador(beto, Recomendador(), localizador=Localizador())
    app = crear_app(transcriptor, gestor, token=token, servir_web=False, **kw)
    return TestClient(app), beto, llamadas


def auth(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def sesion(c):
    return c.post("/api/sesiones", headers=auth()).json()["sesion_id"]


def test_salud_no_requiere_token():
    c, *_ = sistema()
    assert c.get("/api/salud").json() == {"ok": True, "autenticacion": True, "voz": False}


def test_rutas_exigen_token():
    c, *_ = sistema()
    assert c.post("/api/sesiones").status_code == 401
    assert c.post("/api/sesiones", headers=auth("otro")).status_code == 401
    assert c.post("/api/sesiones", headers={"Authorization": TOKEN}).status_code == 401
    assert c.post("/api/sesiones", headers=auth()).status_code == 200


def test_sin_token_configurado_no_se_exige():
    c, *_ = sistema(token=None)
    assert c.post("/api/sesiones").status_code == 200


def test_del_audio_a_la_propuesta_y_al_portal():
    c, _, llamadas = sistema("quiero pintar")
    sid = sesion(c)
    r = c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers={**auth(), "Content-Type": "audio/wav"})
    assert r.status_code == 200
    d = r.json()
    assert d["respuesta"]["revision"] == 1
    assert llamadas == [WAV]
    assert d["transcripcion"] == "quiero pintar"
    assert d["respuesta"]["estado"] == "espera_aceptacion"
    assert "Taller de pintura" in d["respuesta"]["texto"]


def test_aceptacion_devuelve_url_del_portal():
    textos = iter(["quiero pintar", "sí"])
    gestor = Orquestador(Beto(), Recomendador(), localizador=Localizador())
    beto = gestor.clasificador
    c = TestClient(crear_app(lambda a: next(textos), gestor, token=TOKEN, servir_web=False))
    sid = sesion(c)
    c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth())
    beto.intencion = "aceptar_actividad"
    d = c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth()).json()
    assert d["respuesta"]["estado"] == "portal_localizado"
    assert d["respuesta"]["url_portal"] == "https://www.valencia.es/portal"


def test_sesion_desconocida_404():
    c, *_ = sistema()
    assert c.post("/api/sesiones/nope/audio", content=WAV, headers=auth()).status_code == 404


def test_audio_vacio_400_y_grande_413():
    c, *_ = sistema(max_bytes=100)
    sid = sesion(c)
    assert c.post(f"/api/sesiones/{sid}/audio", content=b"", headers=auth()).status_code == 400
    assert c.post(f"/api/sesiones/{sid}/audio", content=b"x" * 101, headers=auth()).status_code == 413


def test_audio_invalido_devuelve_422_sin_romper_la_sesion():
    c, *_ = sistema(ValueError("Audio prácticamente silencioso"))
    sid = sesion(c)
    r = c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth())
    assert r.status_code == 422 and "silencioso" in r.json()["detail"]
    assert c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth()).status_code == 422


def test_transcripcion_vacia_pide_aclaracion():
    c, *_ = sistema("")
    sid = sesion(c)
    d = c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth()).json()
    assert d["transcripcion"] == "" and d["respuesta"]["motivo"] == "texto_vacio"


def test_borrar_sesion():
    c, *_ = sistema()
    sid = sesion(c)
    assert c.delete(f"/api/sesiones/{sid}", headers=auth()).status_code == 204
    assert c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth()).status_code == 404


def test_limite_de_sesiones_y_caducidad():
    c, *_ = sistema(max_sesiones=1)
    sid = sesion(c)
    assert c.post("/api/sesiones", headers=auth()).status_code == 503
    c2, *_ = sistema(ttl=-1)  # caduca al instante
    sid2 = sesion(c2)
    assert c2.post(f"/api/sesiones/{sid2}/audio", content=WAV, headers=auth()).status_code == 404


def test_se_sirve_la_web_y_la_app_es_instalable():
    app = crear_app(lambda a: "", Orquestador(Beto(), Recomendador()), token=TOKEN)
    c = TestClient(app)
    assert "PuenteVoz" in c.get("/").text
    for f in ("app.js", "manifest.webmanifest", "sw.js", "icono-192.png", "icono-512.png"):
        assert c.get("/" + f).status_code == 200
    assert c.get("/api/salud").status_code == 200


def test_adaptador_convierte_audio_ilegible_en_valueerror():
    import pytest
    from api.audio import transcriptor_de_stt

    class Stt:
        def transcribir(self, x, sr):
            return f"{len(x)}@{sr}"

    def lector_roto(b):
        raise RuntimeError("Format not recognised")

    with pytest.raises(ValueError, match="formato de audio"):
        transcriptor_de_stt(Stt(), lector_roto)(b"basura")
    assert transcriptor_de_stt(Stt(), lambda b: ([0.0] * 3, 16000))(b"ok") == "3@16000"


# --- Voz de las respuestas ---

def sistema_con_voz(texto="quiero pintar", sintetizador=None):
    pedidos = []

    def sint(t):
        pedidos.append(t)
        return b"RIFFfakeWAVE"

    gestor = Orquestador(Beto(), Recomendador(), localizador=Localizador())
    app = crear_app(lambda a: texto, gestor, token=TOKEN, servir_web=False,
                    sintetizador=sintetizador or sint)
    return TestClient(app), pedidos


def test_salud_indica_si_hay_voz():
    c, _ = sistema_con_voz()
    assert c.get("/api/salud").json()["voz"] is True
    assert sistema()[0].get("/api/salud").json()["voz"] is False


def test_voz_sintetiza_la_ultima_respuesta_de_la_sesion():
    c, pedidos = sistema_con_voz()
    sid = sesion(c)
    r = c.get(f"/api/sesiones/{sid}/voz", headers=auth())
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert r.headers["cache-control"] == "no-store" and r.content == b"RIFFfakeWAVE"
    assert pedidos == ["¿En qué puedo ayudarte?"]
    texto = c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth()).json()["respuesta"]["texto"]
    c.get(f"/api/sesiones/{sid}/voz", headers=auth())
    assert pedidos[-1] == texto


def test_voz_exige_token_y_sesion_valida():
    c, pedidos = sistema_con_voz()
    sid = sesion(c)
    assert c.get(f"/api/sesiones/{sid}/voz").status_code == 401
    assert c.get("/api/sesiones/nope/voz", headers=auth()).status_code == 404
    assert pedidos == []


def test_voz_no_disponible_devuelve_501():
    c, *_ = sistema()
    sid = sesion(c)
    assert c.get(f"/api/sesiones/{sid}/voz", headers=auth()).status_code == 501


def test_error_de_sintesis_devuelve_422():
    def falla(t):
        raise ValueError("Audio prácticamente silencioso")

    c, _ = sistema_con_voz(sintetizador=falla)
    sid = sesion(c)
    assert c.get(f"/api/sesiones/{sid}/voz", headers=auth()).status_code == 422


def test_depuracion_registra_transcripcion_y_prediccion(caplog):
    import logging
    from api.depuracion import ClasificadorRegistrado, transcriptor_registrado

    beto = ClasificadorRegistrado(Beto())
    gestor = Orquestador(beto, Recomendador())
    app = crear_app(transcriptor_registrado(lambda a: "quiero pintar"), gestor, token=TOKEN, servir_web=False)
    c = TestClient(app)
    sid = sesion(c)
    with caplog.at_level(logging.INFO, logger="api.depuracion"):
        c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth())
    registro = "\n".join(caplog.messages)
    assert "STT 'quiero pintar'" in registro and "BETO solicitar_actividad 0.99" in registro
    assert "¿En qué puedo ayudarte?" in registro


def test_sin_depuracion_no_se_registra_lo_que_dice_el_usuario(caplog):
    import logging

    c, *_ = sistema("quiero pintar")
    sid = sesion(c)
    with caplog.at_level(logging.DEBUG):
        c.post(f"/api/sesiones/{sid}/audio", content=WAV, headers=auth())
    assert "quiero pintar" not in "\n".join(caplog.messages)
