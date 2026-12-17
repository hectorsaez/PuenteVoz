"""API de entrada con STT y orquestador sustituidos: sin modelos, sin red."""

from dataclasses import replace
from datetime import date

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
    assert c.get("/api/salud").json() == {"ok": True, "autenticacion": True, "voz": False,
                                          "modo_privado": False}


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


def test_texto_escrito_sigue_el_mismo_camino_que_el_audio_sin_stt():
    c, _, llamadas = sistema("no debería usarse")
    sid = sesion(c)
    r = c.post(f"/api/sesiones/{sid}/texto", json={"texto": "  quiero\n pintar  "}, headers=auth())
    assert r.status_code == 200
    d = r.json()
    assert llamadas == []                      # no pasa por el transcriptor
    assert d["transcripcion"] == "quiero pintar"
    assert d["respuesta"]["revision"] == 1
    assert d["respuesta"]["estado"] == "espera_aceptacion"
    assert r.headers["cache-control"] == "no-store"


def test_texto_escrito_valida_y_exige_token():
    c, *_ = sistema()
    sid = sesion(c)
    assert c.post(f"/api/sesiones/{sid}/texto", json={"texto": "hola"}).status_code == 401
    assert c.post(f"/api/sesiones/{sid}/texto", json={"texto": "   "}, headers=auth()).status_code == 422
    assert c.post(f"/api/sesiones/{sid}/texto", json={"texto": "x" * 501}, headers=auth()).status_code == 422
    assert c.post(f"/api/sesiones/{sid}/texto", json={"texto": "hola", "revision": -1},
                  headers=auth()).status_code == 422
    assert c.post("/api/sesiones/nope/texto", json={"texto": "hola"}, headers=auth()).status_code == 404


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


def test_guardar_audio_deja_wav_y_transcripcion(tmp_path):
    import json
    from api.audio import guardar_audio_pruebas, transcriptor_de_stt

    class Modelo:
        ultimo_crudo = "Það er gott."

    class Stt:
        nombre, modelo = "turbo", Modelo()

        def transcribir(self, x, sr):
            return ""

    carpeta = tmp_path / "audio"
    transcribir = transcriptor_de_stt(Stt(), lambda b: ([0.0] * 3, 16000), guardar=carpeta)
    marca = guardar_audio_pruebas.set(False)
    try:
        assert transcribir(b"RIFF") == ""
        assert not list(carpeta.iterdir())
    finally:
        guardar_audio_pruebas.reset(marca)
    assert transcribir(b"RIFF") == ""
    turno = json.loads((carpeta / "turnos.jsonl").read_text(encoding="utf-8"))
    assert turno["texto"] == "" and turno["whisper_crudo"] == "Það er gott." and turno["stt"] == "turbo"
    assert (carpeta / turno["audio"]).read_bytes() == b"RIFF"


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
    assert texto == pedidos[-1] == "Te propongo Taller de pintura en Centro Norte. ¿Te interesa?"


def test_propuesta_breve_en_voz_y_pantalla_con_detalles_a_peticion():
    class Catalogo(Recomendador):
        def buscar(self, *args):
            encontrada = super().buscar(*args)
            p = replace(encontrada.propuesta, fecha_inicio="2026-12-17",
                        descripcion="Pintura con materiales de distintas técnicas.",
                        horarios=("Lunes a las 10:30", "Jueves a las 17:00"), precio_euros=0)
            return replace(encontrada, propuesta=p)

    gestor = Orquestador(Beto(), Catalogo(), localizador=Localizador(), reloj=lambda: date(2026, 12, 16))
    with TestClient(crear_app(bytes.decode, gestor, token=TOKEN, sintetizador=str.encode)) as c:
        ruta = f"/api/sesiones/{sesion(c)}"
        propuesta = c.post(ruta + "/audio", content=b"Quiero pintar.", headers=auth()).json()["respuesta"]["texto"]
        voz = c.get(ruta + "/voz", headers=auth()).content.decode()
        assert voz == propuesta == "Te propongo Taller de pintura en Centro Norte. Es el 17 de diciembre. ¿Te interesa?"
        c.post(ruta + "/audio", content="¿Puedes repetirlo?".encode(), headers=auth()).raise_for_status()
        assert c.get(ruta + "/voz", headers=auth()).content.decode() == voz
        detalle = c.post(ruta + "/audio", content="¿En qué consiste?".encode(), headers=auth()).json()["respuesta"]
        assert detalle["motivo"] == "detalle_actividad" and "Pintura con materiales" in detalle["texto"]
        hora = c.post(ruta + "/audio", content="¿A qué hora es?".encode(), headers=auth()).json()["respuesta"]
        assert hora["motivo"] == "detalle_actividad" and "Jueves a las 17:00" in hora["texto"]


def test_repetir_mas_despacio_se_aplica_al_audio_de_esa_respuesta():
    pedidos = []
    gestor = Orquestador(Beto(), Recomendador(), localizador=Localizador())
    app = crear_app(bytes.decode, gestor, token=TOKEN, servir_web=False,
                    sintetizador=lambda t: b"normal", sintetizador_lento=lambda t: pedidos.append(t) or b"lento")
    with TestClient(app) as c:
        sid = sesion(c)
        ruta = f"/api/sesiones/{sid}"
        primera = c.post(ruta + "/audio", content=b"Quiero pintar.", headers=auth()).json()["respuesta"]
        for frase in ("¿Me lo puedes repetir más despacio?", "Habla más despacio, por favor."):
            repetir = c.post(ruta + "/audio", content=frase.encode(), headers=auth()).json()["respuesta"]
            assert repetir["texto"] == primera["texto"] and repetir["motivo"] == "repetir_respuesta"
            assert c.get(ruta + "/voz", headers=auth()).content == b"lento"
        corta = "Te propongo Taller de pintura en Centro Norte. ¿Te interesa?"
        assert pedidos == [corta, corta]
        c.post(ruta + "/audio", content="¿Y dónde es?".encode(), headers=auth()).raise_for_status()
        assert c.get(ruta + "/voz", headers=auth()).content == b"normal"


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


def test_condicion_municipal_usa_misma_apertura_y_no_transforma_un_si_en_aceptacion():
    from uuid import uuid4

    class PortalMunicipal:
        def localizar(self, _):
            return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                         "listado_municipal")

    gestor = Orquestador(Beto(), Recomendador(), localizador=PortalMunicipal())
    cli = TestClient(crear_app(lambda b: b.decode(), gestor, token=TOKEN))
    sid = sesion(cli)
    ruta = f"/api/sesiones/{sid}"

    def turno(texto):
        return cli.post(ruta + "/audio", content=texto.encode(), headers=auth()).json()["respuesta"]

    turno("Quiero pintar")
    turno("Sí")
    gestor.clasificador.intencion = "abrir_formulario"
    apertura = turno("Muéstrame el formulario")["apertura_municipal"]
    assert cli.post(ruta + "/bloqueo-municipal", json={
        "apertura": str(uuid4()), "bloqueo": "condicion"}, headers=auth()).status_code == 409
    r = cli.post(ruta + "/bloqueo-municipal",
                 json={"apertura": apertura, "bloqueo": "condicion"}, headers=auth()).json()
    assert r["motivo"] == "bloqueo_municipal" and r["apertura_municipal"] == apertura
    assert "No he aceptado" in r["texto"] and r["siguiente_modulo"] is None
    r = turno("Sí")
    assert r["motivo"] == "bloqueo_municipal" and r["siguiente_modulo"] is None
    gestor.clasificador.intencion = "accion_no_disponible"
    r = turno("acepta el aviso")
    assert r["siguiente_modulo"] == "enfocar_portal_municipal" and r["bloqueo_municipal"] == "condicion"
    assert "pagos" not in r["texto"] and r["aviso_autorizado"] is None
    r = turno("acepta el aviso y paga")
    assert r["motivo"] == "accion_no_disponible" and not r["aviso_autorizado"]
    r = cli.post(ruta + "/formulario-municipal",
                 json={"apertura": apertura, "campos": ["Nombre"]}, headers=auth()).json()
    assert r["motivo"] == "formulario_verificado" and r["bloqueo_municipal"] is None
    assert cli.post(ruta + "/bloqueo-municipal", json={
        "apertura": apertura, "bloqueo": "condicion"}, headers=auth()).status_code == 409


def test_aviso_municipal_aprobado_solo_despues_de_mostrarlo_y_una_vez():
    from uuid import uuid4

    class PortalMunicipal:
        def localizar(self, _):
            return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                         "listado_municipal")

    gestor = Orquestador(Beto(), Recomendador(), localizador=PortalMunicipal())
    cli = TestClient(crear_app(lambda b: b.decode(), gestor, token=TOKEN))
    sid = sesion(cli)
    ruta = f"/api/sesiones/{sid}"

    def turno(texto, revision=None):
        headers = auth() if revision is None else dict(auth(), **{"X-PuenteVoz-Revision": str(revision)})
        return cli.post(ruta + "/audio", content=texto.encode(), headers=headers).json()["respuesta"]

    turno("Quiero pintar")
    turno("Sí")
    gestor.clasificador.intencion = "abrir_formulario"
    turno("Muestra el formulario")
    inicial = turno("Sí")
    apertura = inicial["apertura_municipal"]
    assert apertura and turno("Sí")["aviso_autorizado"] is None
    aviso = {"id": str(uuid4()), "texto": "Condiciones de acceso: continúa para ver el formulario.",
             "boton": "Aceptar"}
    mensaje = cli.post(ruta + "/bloqueo-municipal", json={
        "apertura": apertura, "bloqueo": "condicion", "aviso": aviso}, headers=auth()).json()
    assert mensaje["motivo"] == "confirmar_aviso_municipal"
    assert aviso["texto"] in mensaje["texto"] and "¿Me autorizas" in mensaje["texto"]
    assert mensaje["aviso_autorizado"] is None
    antes_del_aviso = turno("Sí", inicial["revision"])
    assert antes_del_aviso["motivo"] == "confirmar_aviso_municipal"
    assert antes_del_aviso["aviso_autorizado"] is None
    # El silencio consume el turno de permiso y un sí tardío no se reutiliza.
    turno(" ")
    assert turno("Sí")["aviso_autorizado"] is None
    gestor.clasificador.intencion = "accion_no_disponible"
    d = turno("¿Puedes cerrar el aviso?")
    assert d["motivo"] == "confirmar_aviso_municipal" and d["aviso_autorizado"] is None
    accion = turno("Sí", d["revision"])
    assert accion["siguiente_modulo"] == "aceptar_aviso_municipal"
    assert accion["aviso_autorizado"] == aviso["id"] and accion["apertura_municipal"] == apertura
    assert turno("Sí")["aviso_autorizado"] is None
    r = cli.post(ruta + "/formulario-municipal", json={
        "apertura": apertura, "campos": ["Nombre"]}, headers=auth()).json()
    assert r["campos_formulario"] == ["Nombre"] and r["bloqueo_municipal"] is None


def test_arranque_sigue_con_reglas_si_falta_qwen(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from api.__main__ import cargar_qwen
    from orquestador.dictado import ExtractorDictado

    monkeypatch.setenv("PUENTEVOZ_MODELO_QWEN", str(tmp_path / "pesos_ausentes"))
    gestor = SimpleNamespace(interprete=None, extractor=ExtractorDictado())
    assert cargar_qwen(gestor, "ninguno", "auto", dictado=False) == ("desactivado.", "solo reglas.")
    dialogo, dictado = cargar_qwen(gestor, "local", "cpu", dictado=True)
    assert "FileNotFoundError" in dialogo and "FileNotFoundError" in dictado
    assert gestor.interprete is None and gestor.extractor.respaldo is None


def test_arranque_comparte_qwen_entre_dictado_e_interprete(monkeypatch):
    from types import SimpleNamespace

    from api.__main__ import cargar_qwen
    from orquestador import qwen
    from orquestador.dictado import ExtractorDictado

    class QwenDePrueba:
        def __init__(self, *, dispositivo, dictado):
            assert dictado
            self.dispositivo = dispositivo

        def generar(self, mensajes, max_tokens, *, dictado=False):
            if dictado:
                assert "Campo esperado: telefono" in mensajes[-1]["content"]
                return '{"telefono": "612345678"}'
            return '{"tipo": "otra", "actividad": "", "lugar": ""}'

    monkeypatch.setattr(qwen, "ModeloQwen", QwenDePrueba)
    for dispositivo in ("cpu", "mps", "cuda"):
        gestor = SimpleNamespace(interprete=None, extractor=ExtractorDictado())
        dialogo, dictado = cargar_qwen(gestor, "local", dispositivo, dictado=True)
        assert dispositivo in dialogo and dispositivo in dictado
        assert gestor.interprete.modelo is gestor.extractor.respaldo.modelo
        assert gestor.interprete.interpretar("¿Qué hora es?").tipo == "otra"
        assert gestor.extractor.respaldo("Mi teléfono es 612345678", "telefono") == '{"telefono": "612345678"}'
