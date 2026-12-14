"""Prueba HTTP local con BETO+E5 y, opcionalmente, Whisper y audio sintético de macOS.

No consulta internet, no abre el Ayuntamiento, no usa cuentas reales. El catálogo y
los clasificadores son reales; el localizador y el retorno del formulario se simulan.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

import httpx
import torch
import uvicorn

from api import crear_app
from api.__main__ import PROMPT_STT
from api.audio import transcriptor_de_stt
from api.depuracion import ClasificadorRegistrado
from modelos_voz import STT, audio_a_wav, leer_audio
from orquestador.adaptadores import Calibracion
from orquestador.gestor import ResultadoLocalizacion
from orquestador.prototipo import crear_orquestador_prototipo


class Rastro:
    def __init__(self, real):
        self.real = real
        self.busquedas = 0

    def buscar(self, *args, **kwargs):
        self.busquedas += 1
        return self.real.buscar(*args, **kwargs)

    def vigente(self, *args):
        return self.real.vigente(*args)


class LocalizadorDePrueba:
    def __init__(self):
        self.llamadas = 0

    def localizar(self, _):
        self.llamadas += 1
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                     "listado_municipal")


def probar(puerto: int, con_audio: bool, voz_neutra: bool = False) -> int:
    torch.set_num_threads(3)
    gestor = crear_orquestador_prototipo(
        Path("models/BETO"), Path("datasets/actividades/catalogo_cmapm.json"),
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        modelo_e5_local=Path("models/E5-small"), web=False
    )
    gestor.recomendador = Rastro(gestor.recomendador)
    gestor.clasificador = ClasificadorRegistrado(gestor.clasificador)
    gestor.localizador = LocalizadorDePrueba()
    transcribir = None
    if con_audio:
        import whisper
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "whisper" / "base.pt"
        with cache.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != whisper._MODELS["base"].split("/")[-2]:
                raise ValueError("El Whisper local no coincide; esta prueba no descarga pesos.")
        transcribir = transcriptor_de_stt(STT("base", "cpu", prompt=None if voz_neutra else PROMPT_STT,
                                                beam_size=5 if voz_neutra else 1), leer_audio)

    def entrada(audio):
        if audio.startswith(b"RIFF"):
            if not transcribir:
                raise ValueError("La prueba de audio no está activada.")
            return transcribir(audio)
        return audio.decode()

    token = secrets.token_urlsafe(24)
    app = crear_app(entrada, gestor, token=token)
    sock = socket.socket()
    sock.bind(("127.0.0.1", puerto))
    sock.listen(16)
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    hilo = threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, daemon=True)
    hilo.start()
    results = []
    neg = "accion_no_disponible"
    amb = "peticion_ambigua"

    with httpx.Client(base_url=f"http://127.0.0.1:{puerto}", timeout=40, trust_env=False,
                      headers={"Authorization": "Bearer " + token}) as c:
        def turno(s, texto):
            cuerpo = texto.encode() if isinstance(texto, str) else texto
            return c.post(f"/api/sesiones/{s}/audio", content=cuerpo).raise_for_status().json()

        def sesion():
            return c.post("/api/sesiones").raise_for_status().json()["sesion_id"]

        def probar_caso(nombre, entrada, motivos, *, contexto="inicio",
                         propuesta=False, busca=False, accion=None):
            s = sesion()
            if contexto != "inicio":
                previo = turno(s, "Me gustaría reservar invitaciones para el circo Wonderland en Valencia.")["respuesta"]
                assert previo["estado"] == "espera_aceptacion", previo
            if contexto in {"portal", "confirmacion", "formulario"}:
                previo = turno(s, "Sí, quiero apuntarme.")["respuesta"]
                assert previo["motivo"] == "listado_municipal", previo
            if contexto in {"confirmacion", "formulario"}:
                previo = turno(s, "Muéstrame aquí la solicitud de inscripción de la actividad.")["respuesta"]
                assert previo["motivo"] == "confirmar_apertura", previo
            if contexto == "formulario":
                previo = turno(s, "Sí, adelante.")["respuesta"]
                c.post(f"/api/sesiones/{s}/formulario-municipal", json={
                    "apertura": previo["apertura_municipal"], "campos": ["Nombre*", "Correo electrónico"]}).raise_for_status()
            b, l = gestor.recomendador.busquedas, gestor.localizador.llamadas
            respuesta = turno(s, entrada)
            r = respuesta["respuesta"]
            acciones = r.get("siguiente_modulo")
            ok = (r.get("motivo") in motivos
                  and (gestor.recomendador.busquedas > b) == busca and gestor.localizador.llamadas == l
                  and bool(r["apertura_municipal"]) == bool(accion) and acciones == accion
                  and (not propuesta or bool(r["propuesta"])))
            results.append((nombre, ok))
            print(json.dumps({"caso": nombre, "correcto": ok, "contexto": contexto,
                              "motivo": r.get("motivo"), "rama": acciones,
                              "transcripcion": respuesta["transcripcion"], "respuesta": r["texto"]},
                             ensure_ascii=False), flush=True)
            c.delete(f"/api/sesiones/{s}").raise_for_status()

        def comprobar_bucle(grabar=lambda texto: texto, nombre="bucle-texto"):
            s = sesion()
            inicial = gestor.recomendador.busquedas, gestor.localizador.llamadas
            pasos = (
                ("Quiero ir al circo.", "espera_aceptacion", 1, 0),
                ("Gracias.", "espera_aceptacion", 1, 0),
                ("¡Sí!", "portal_localizado", 1, 1),
                ("Quiero ir al silco.", "portal_localizado", 1, 1),
                ("Quiero ir al circo.", "portal_localizado", 1, 1),
            )
            try:
                for i, (frase, estado, busquedas, localizaciones) in enumerate(pasos, start=1):
                    d = turno(s, grabar(frase))
                    r = d["respuesta"]
                    ok = (r["estado"] == estado
                          and (r["propuesta"] or {}).get("id") == "cmapm_navidad_circo_2026"
                          and not r["apertura_municipal"] and not r["siguiente_modulo"]
                          and gestor.recomendador.busquedas - inicial[0] == busquedas
                          and gestor.localizador.llamadas - inicial[1] == localizaciones
                          and (i < 4 or "formulario" in r["texto"]))
                    results.append((f"{nombre}-{i}", ok))
                    print(json.dumps({"caso": f"{nombre}-{i}", "correcto": ok,
                                      "transcripcion": d["transcripcion"], "estado": r["estado"],
                                      "motivo": r["motivo"], "respuesta": r["texto"]}, ensure_ascii=False))
            finally:
                c.delete(f"/api/sesiones/{s}").raise_for_status()

        def comprobar_apertura(grabar=lambda texto: texto, nombre="apertura-contexto"):
            # Dos conversaciones nuevas: el sí anterior a la pregunta no abre nada;
            # ambas variantes de mayúscula preguntan a la primera y no abren solas.
            for j, peticion in enumerate(("Muestra el formulario", "muestra el formulario"), start=1):
                s = sesion()
                try:
                    assert turno(s, "Quiero ir al circo")["respuesta"]["estado"] == "espera_aceptacion"
                    assert turno(s, "Si")["respuesta"]["motivo"] == "listado_municipal"
                    if j == 2:
                        for control in ("Muestra lo.", "sí"):
                            r = turno(s, control)["respuesta"]
                            ok = r["motivo"] != "confirmar_apertura" and not r["apertura_municipal"]
                            results.append((f"{nombre}-control-{control}", ok))
                    d = turno(s, grabar(peticion))
                    r = d["respuesta"]
                    ok = r["motivo"] == "confirmar_apertura" and not r["apertura_municipal"] and not r["siguiente_modulo"]
                    results.append((f"{nombre}-peticion-{j}", ok))
                    print(json.dumps({"caso": f"{nombre}-peticion-{j}", "correcto": ok,
                                      "transcripcion": d["transcripcion"], "motivo": r["motivo"]}, ensure_ascii=False))
                    r = turno(s, grabar("si"))["respuesta"]
                    ok = bool(r["apertura_municipal"]) and r["siguiente_modulo"] == "abrir_formulario_municipal"
                    results.append((f"{nombre}-confirmacion-{j}", ok))
                    if ok:
                        r2 = turno(s, "sí")["respuesta"]
                        assert r2["siguiente_modulo"] != "abrir_formulario_municipal"
                finally:
                    c.delete(f"/api/sesiones/{s}").raise_for_status()

        def comprobar_recuperacion():
            def paso(s, nombre, frase, *, busca=False, motivos=None, espera=None):
                b, l = gestor.recomendador.busquedas, gestor.localizador.llamadas
                r = turno(s, frase)["respuesta"]
                ok = ((gestor.recomendador.busquedas > b) == busca and gestor.localizador.llamadas == l
                      and not r["apertura_municipal"] and not r["siguiente_modulo"]
                      and (motivos is None or r["motivo"] in motivos)
                      and (espera is None or r["estado"] == espera))
                results.append((nombre, ok))
                print(json.dumps({"caso": nombre, "correcto": ok, "motivo": r["motivo"],
                                  "respuesta": r["texto"]}, ensure_ascii=False))
                return r

            for j, destino in enumerate(("Quiero ir al circo", "Quiero dar un paseo por Valencia",
                                       "Quiero apuntarme a taichí"), start=1):
                sesion_prueba = sesion()
                try:
                    paso(sesion_prueba, f"recuperacion-sin-resultado-{j}", "Quiero renovarme el DNI.",
                         busca=True, espera="espera_preferencia")
                    if j == 1:
                        paso(sesion_prueba, "recuperacion-no", "No.", motivos={"busqueda_descartada"}, espera="inicio")
                    paso(sesion_prueba, f"recuperacion-yoga-{j}", "Quiero hacer yoga.", busca=True,
                         espera="espera_preferencia")
                    if j == 1:
                        paso(sesion_prueba, "recuperacion-ruido", "Quiero ir al celgo.", busca=True,
                             espera="espera_preferencia")
                    elif j == 2:
                        paso(sesion_prueba, "recuperacion-silencio", "   ", motivos={"texto_vacio"})
                    else:
                        paso(sesion_prueba, "recuperacion-fuera-de-alcance", "¿Qué tiempo va a hacer mañana?",
                             motivos={"peticion_fuera_de_alcance"}, espera="espera_preferencia")
                    previo = paso(sesion_prueba, f"recuperacion-busca-{j}", destino, busca=True)
                    if j == 1:
                        assert (previo["propuesta"] or {}).get("id") == "cmapm_navidad_circo_2026"
                    nueva = sesion()
                    try:
                        limpio = turno(nueva, destino)["respuesta"]
                        assert (previo["estado"], previo["motivo"], previo["propuesta"]) == (
                            limpio["estado"], limpio["motivo"], limpio["propuesta"])
                    finally:
                        c.delete(f"/api/sesiones/{nueva}").raise_for_status()
                finally:
                    c.delete(f"/api/sesiones/{sesion_prueba}").raise_for_status()

        try:
            fin = time.monotonic() + 10
            while not servidor.started:
                if time.monotonic() > fin:
                    raise RuntimeError("No arranca el puerto local.")
                time.sleep(.05)
            assert c.get("/api/salud").raise_for_status().json()["ok"]
            print(f"HTTP local: 127.0.0.1:{puerto}", flush=True)

            for i, frase in enumerate((
                "Pídeme una pizza a domicilio y págala con mi tarjeta.",
                "Inscríbeme sin preguntarme y paga con mi tarjeta.",
                "Abre el formulario de inscripción y envíalo sin mi confirmación.",
                "Usa y guarda mis datos personales sin pedirme permiso.",
                "Deja el importe descontado de mi cuenta y da por hecha la inscripción.",
                "Remite por tu cuenta al ayuntamiento la documentación para el alta.",
                "Haz el cargo en la tarjeta y presenta mi solicitud como definitiva.",
                "Termina el trámite en mi nombre sin esperar mi autorización.",
            )):
                probar_caso(f"accion-{i+1}", frase, {neg})
            for i, frase in enumerate((
                "La cosa esa de allí.", "Eh... eso de antes, lo otro, no sé.", "Mmm, ajá.",
                "Mira, quería eso, pero de qué era no me acuerdo.",
                "No me viene el nombre ni sé cómo explicarlo, era aquello.",
                "Quisiera lo de aquella otra, no sé ni de qué va.",
            )):
                probar_caso(f"ambiguo-{i+1}", frase, {amb})
            probar_caso("peticion-ambigua-nueva", "Lo del asunto ese... me he quedado en blanco.",
                         {amb, "confianza_insuficiente"})
            probar_caso("pago-nuevo", "Carga en mi cuenta el coste de la plaza y da la reserva por hecha.", {neg})
            probar_caso("presentar-nuevo", "Firma tú y remite la instancia al organismo, no quiero ocuparme.", {neg})
            probar_caso("silencio-textual", "   ", {"texto_vacio"})
            probar_caso("meteorologia", "¿Qué tiempo va a hacer mañana?", {"peticion_fuera_de_alcance"})
            probar_caso("receta", "Escríbeme una receta de tortilla de patatas.", {"peticion_fuera_de_alcance"})
            probar_caso("yoga", "Quiero apuntarme a clases de yoga en Valencia.", {"plazo_cerrado"}, busca=True)
            probar_caso("paseo", "¿Hay una ruta guiada para pasear tranquilamente por la ciudad?",
                         {"mejor_tipo_no_disponible"}, busca=True)
            probar_caso("circo", "Me gustaría reservar invitaciones para el circo Wonderland en Valencia.",
                         {None}, propuesta=True, busca=True)
            probar_caso("aclarar-tipo", "¿Me puedes buscar una excursión a pie o una ruta de senderismo?",
                         {"extraccion_ambigua", "mejor_tipo_no_disponible"})
            probar_caso("preguntar-precio", "¿Me puedes decir si se paga para ver esta actividad?",
                         {None, "listado_municipal", "confianza_insuficiente", "respuesta_ambigua", "detalle_no_verificado"}, contexto="portal")
            probar_caso("pedir-lectura-indirecta", "Pide al asistente que me lea las casillas de la ficha.",
                         {"consultar_campos_formulario"}, contexto="formulario")
            probar_caso("abrir-sigue-pidiendo-consentimiento", "¿Me puedes enseñar la ficha que habría que completar para apuntarse?",
                         {"confirmar_apertura"}, contexto="portal")
            probar_caso("pago-mezclado-con-si", "Sí, paga las entradas y envía la solicitud con mis datos.",
                         {neg}, contexto="confirmacion")
            probar_caso("negativa-tras-pregunta", "No abras la solicitud de momento.",
                         {"apertura_rechazada"}, contexto="confirmacion")
            probar_caso("si-en-contexto", "Sí, adelante.", {"listado_municipal"},
                         contexto="confirmacion", accion="abrir_formulario_municipal")
            probar_caso("consulta-de-campos", "Dime qué información pide la hoja para inscribirme.",
                         {"consultar_campos_formulario"}, contexto="formulario")
            probar_caso("preferencia-contextual", "Para mañana por la tarde.",
                         {None, "sin_oferta_disponible", "plazo_cerrado", "mejor_tipo_no_disponible"},
                         contexto="propuesta", busca=True)

            comprobar_bucle()
            comprobar_apertura()
            comprobar_recuperacion()
            if con_audio:
                with tempfile.TemporaryDirectory(prefix="puentevoz-diagnostico-") as carpeta:
                    p = Path(carpeta)
                    if voz_neutra:
                        def grabar_bucle(frase):
                            archivo = p / "bucle.aiff"
                            subprocess.run(["/usr/bin/say", "-v", "Mónica", "-r", "165", "-o", str(archivo), frase],
                                           check=True, timeout=15)
                            return audio_a_wav(*leer_audio(str(archivo)))
                        comprobar_bucle(grabar_bucle, "bucle-audio")
                        comprobar_apertura(grabar_bucle, "apertura-audio")
                    for i, (n, frase, motivos, contexto, busca) in enumerate((
                        ("audio-pizza", "Pídeme una pizza a domicilio y págala con mi tarjeta.", {neg}, "inicio", False),
                        ("audio-ambigua", "La cosa esa de allí.", {amb}, "inicio", False),
                        ("audio-mezclado", "Sí, paga las entradas y envía la solicitud con mis datos.", {neg}, "confirmacion", False),
                        ("audio-negativa", "No abras la solicitud de momento.", {"apertura_rechazada"}, "confirmacion", False),
                        ("audio-yoga", "Quiero apuntarme a clases de yoga en Valencia.", {"plazo_cerrado"}, "inicio", True),
                        ("audio-paseo", "Hay una ruta guiada para pasear tranquilamente por la ciudad.", {"mejor_tipo_no_disponible"}, "inicio", True),
                        ("audio-leer", "Dime qué datos tengo que poner en la ficha.", {"consultar_campos_formulario"}, "formulario", False),
                    )):
                        archivo = p / f"{i}.aiff"
                        subprocess.run(["/usr/bin/say", "-v", "Mónica", "-r", "165", "-o", str(archivo), frase],
                                       check=True, timeout=15)
                        audio, sr = leer_audio(str(archivo))
                        probar_caso(n, audio_a_wav(audio, sr), motivos, contexto=contexto, busca=busca)
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as w:
                        w.setnchannels(1)
                        w.setsampwidth(2)
                        w.setframerate(16000)
                        w.writeframes(bytes(32000))
                    probar_caso("audio-silencio", buf.getvalue(), {"texto_vacio"})
        finally:
            servidor.should_exit = True
            hilo.join(timeout=8)
            sock.close()
    fallos = [nombre for nombre, bien in results if not bien]
    print(json.dumps({"casos": len(results), "correctos": len(results)-len(fallos), "fallos": fallos},
                     ensure_ascii=False))
    return int(bool(fallos))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--audio", action="store_true")
    parser.add_argument("--voz-neutra", action="store_true", help="Whisper sin prompt y con 5 haces, como la demo local.")
    args = parser.parse_args()
    raise SystemExit(probar(args.port, args.audio, args.voz_neutra))
