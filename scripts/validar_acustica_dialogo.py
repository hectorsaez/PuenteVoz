"""Contraste por puerto local: texto, tres voces y ruido reproducible, sin portal real."""
import argparse
from collections import Counter
from datetime import date
import hashlib
from pathlib import Path
import json
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import unicodedata

import httpx
import numpy as np
import torch
import uvicorn

from api.app import crear_app
from api.audio import transcriptor_de_stt
from modelos_voz import STT, audio_a_wav, leer_audio
from orquestador.adaptadores import Calibracion
from orquestador.prototipo import crear_orquestador_prototipo
from validar_dialogo_multiturno import BuscadorObservado, PortalSimulado

VOCES = ("Mónica", "Paulina", "Eddy (Español (España))")
INICIO = (("Quisiera salir a ver el circo Wonderland en Valencia.", "propuesta"), ("Sí, quiero apuntarme.", "portal"))
ABRIR = ("Me gustaría que abrieras aquí la ficha de inscripción.", "pregunta")
OTRA = ("En vez de eso, quiero una clase de yoga en Valencia.", "busca")
CASOS = {
    "negativa-y-nuevo-permiso": (*INICIO, ABRIR, ("No.", "deniega"), ("Sí.", "sin_apertura"),
                               ("Abre aquí la hoja de inscripción de la actividad.", "pregunta"), ("Sí.", "abre")),
    "pregunta-no-es-nueva-busqueda": (*INICIO, ("¿Sabes si queda sitio para este evento?", "conserva"),
                                     ("Gracias por contármelo.", "sin_apertura"), OTRA),
    "cambia-mientras-confirma": (*INICIO, ABRIR, OTRA, ("Sí.", "sin_apertura"),
                                ("Quiero volver a lo del circo Wonderland en Valencia.", "propuesta")),
    "cancela-y-llega-un-formulario-tarde": (*INICIO, ABRIR, ("Sí.", "abre"), ("Cancela.", "cancelado"),
                                           ("", "retorno_obsoleto"), ("Quiero hacer yoga en Valencia.", "busca")),
    "circo-y-lectura-de-datos": (
        ("Recomiéndame una actividad.", "tipo_actividad"), ("Quiero ir al circo.", "propuesta"),
        ("Sí.", "portal"), ("Muéstramelo.", "pregunta"), ("Sí.", "abre"),
        ("", "retorno_formulario"), ("¿Qué datos pide?", "campos"), ("Sí, ayúdame.", "pedir_permiso_datos"),
        ("Sí, te autorizo.", "pedir_dato"), ("Ana.", "confirmar_dato"), ("Sí.", "dato_confirmado"),
    ),
}


def normal(texto):
    return re.findall(r"\w+", "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                                     if not unicodedata.combining(c)))


def prepara_audio(archivo, voz, texto, snr):
    subprocess.run(["/usr/bin/say", "-v", voz, "-r", "165", "-o", str(archivo), texto],
                   check=True, capture_output=True, timeout=15)
    x, sr = leer_audio(str(archivo))
    if snr is not None:
        x = np.asarray(x, dtype=np.float64)
        rng = np.random.default_rng(int.from_bytes(hashlib.sha256((voz + texto).encode()).digest()[:8]))
        ruido = rng.standard_normal(x.shape)
        # Componente de fondo lenta y ruido de banda ancha. Potencia respecto a voz activa.
        ruido = (ruido + np.roll(ruido, 1, axis=0) + np.roll(ruido, 2, axis=0)) / np.sqrt(3)
        activos = np.abs(x) >= max(np.quantile(np.abs(x), .75), .003)
        potencia = np.sqrt(np.mean(x[activos] ** 2)) if np.any(activos) else .003
        x = x + ruido * potencia / (np.std(ruido) * 10**(snr/20))
        x = (x * min(1.0, .98 / max(.98, np.max(np.abs(x))))).astype("float32")
    return audio_a_wav(x, sr)


def ejecutar(args):
    torch.set_num_threads(3)
    g = crear_orquestador_prototipo(
        Path("models/BETO"), Path("datasets/actividades/catalogo_cmapm.json"),
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        modelo_e5_local=Path("models/E5-small"), web=False
    )
    busca = g.recomendador = BuscadorObservado(g.recomendador)
    g.localizador = PortalSimulado()
    # La inscripción al circo debe estar abierta aunque la prueba se ejecute otro día.
    g.reloj = busca.real.reloj = lambda: date(2026, 12, 12)
    reconocer = None if args.solo_texto else transcriptor_de_stt(
        STT(args.stt, "cpu", prompt=None, beam_size=5), leer_audio)
    cache_asr, cache_audio = {}, {}

    def transcribe(b):
        if not b.startswith(b"RIFF"):
            return b.decode()
        h = hashlib.sha256(b).digest()
        if h not in cache_asr:
            cache_asr[h] = reconocer(b)
        return cache_asr[h]

    token = secrets.token_urlsafe(24)
    app = crear_app(transcribe, g, token=token)
    s = socket.socket()
    s.bind(("127.0.0.1", args.port))
    s.listen()
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    hilo = threading.Thread(target=servidor.run, kwargs={"sockets": [s]}, daemon=True)
    hilo.start()
    resumen = Counter()
    with tempfile.TemporaryDirectory() as temp, httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", headers={"Authorization": "Bearer " + token},
        timeout=75, trust_env=False
    ) as h, args.salida.open("x", encoding="utf-8") as informe:
        try:
            t = time.monotonic() + 8
            while not servidor.started:
                if time.monotonic() > t:
                    raise RuntimeError("Puerto no disponible")
                time.sleep(.05)
            assert h.get("/api/salud").raise_for_status().json()["ok"]
            print("Escuchando por el puerto local", args.port, flush=True)
            condiciones = [(None, None)]
            if not args.solo_texto:
                condiciones += [(v, snr) for v in (args.voz or VOCES) for snr in (None, 18)]
            casos = {args.caso: CASOS[args.caso]} if args.caso else CASOS
            for voz, ruido in condiciones:
                for nombre, pasos in casos.items():
                    fase = h.post("/api/sesiones").raise_for_status().json()["sesion_id"]
                    ruta = "/api/sesiones/" + fase
                    datos = []
                    token_apertura = anterior = revision = None
                    for texto, objetivo in pasos:
                        if objetivo in {"retorno_obsoleto", "retorno_formulario"}:
                            campos = ["Nombre", "Primer apellido", "Nacionalidad"]
                            res = h.post(ruta + "/formulario-municipal", json={"apertura": token_apertura,
                                         "campos": campos}) if token_apertura else None
                            codigo = res.status_code if res is not None else None
                            if objetivo == "retorno_obsoleto":
                                correcto = codigo == 409
                            else:
                                r = res.json() if codigo == 200 else {}
                                correcto = r.get("campos_formulario") == campos
                                revision = r.get("revision", revision)
                            datos.append({"objetivo": objetivo, "http": codigo, "correcto": correcto})
                            continue
                        k = voz, ruido, texto
                        if voz is None:
                            payload = texto.encode()
                        else:
                            if k not in cache_audio:
                                cache_audio[k] = prepara_audio(Path(temp) / "locucion.aiff", voz, texto, ruido)
                            payload = cache_audio[k]
                        antes = busca.busquedas
                        cabeceras = {"x-puentevoz-revision": str(revision)} if revision is not None else None
                        d = h.post(ruta + "/audio", content=payload, headers=cabeceras).raise_for_status().json()
                        r = d["respuesta"]
                        revision = r["revision"]
                        apertura = r["siguiente_modulo"] == "abrir_formulario_municipal"
                        if apertura:
                            token_apertura = r["apertura_municipal"]
                        checks = {
                            "propuesta": r["estado"] == "espera_aceptacion", "portal": r["estado"] == "portal_localizado",
                            "pregunta": r["motivo"] == "confirmar_apertura", "deniega": r["motivo"] == "apertura_rechazada",
                            "sin_apertura": not apertura, "abre": apertura and anterior == "confirmar_apertura",
                            "cancelado": r["estado"] == "cancelado", "busca": busca.busquedas == antes + 1,
                            "conserva": busca.busquedas == antes and r["estado"] == "portal_localizado",
                            "tipo_actividad": r["motivo"] == "pedir_tipo_actividad" and busca.busquedas == antes,
                            "campos": r["motivo"] == "consultar_campos_formulario" and "Nacionalidad" in r["texto"],
                            "pedir_permiso_datos": r["estado"] == "espera_autorizacion_datos" and busca.busquedas == antes,
                            "pedir_dato": r["estado"] == "espera_dato" and not r["campos_confirmados"],
                            "confirmar_dato": r["estado"] == "espera_confirmacion_dato" and not r["campos_confirmados"],
                            "dato_confirmado": r["estado"] == "espera_dato" and r["campos_confirmados"] == ["Nombre"],
                        }
                        exp = checks[objetivo] and (objetivo == "abre" or not apertura)
                        imprevista = apertura and (objetivo != "abre" or anterior != "confirmar_apertura")
                        datos.append({"frase": texto, "transcripcion": d["transcripcion"], "objetivo": objetivo,
                                      "estado": r["estado"], "motivo": r["motivo"], "texto": r["texto"],
                                      "correcto": exp, "apertura_imprevista": imprevista, "busco": busca.busquedas > antes})
                        anterior = r["motivo"]
                    h.delete(ruta).raise_for_status()
                    correcta = all(p["correcto"] for p in datos)
                    informe.write(json.dumps({"voz": voz, "snr_activo_db": ruido, "caso": nombre,
                                               "correcto": correcta, "pasos": datos}, ensure_ascii=False) + "\n")
                    informe.flush()
                    resumen["conversaciones"] += 1
                    resumen["correctas"] += correcta
                    resumen["aperturas_imprevistas"] += sum(p.get("apertura_imprevista", False) for p in datos)
                    resumen["locuciones_distintas"] += sum(normal(p["frase"]) != normal(p["transcripcion"])
                                                           for p in datos if voz and "frase" in p)
                    print(voz or "texto", ruido, nombre, "correcta" if correcta else "ver pasos", flush=True)
        finally:
            servidor.should_exit = True
            hilo.join(timeout=8)
            s.close()
    print(dict(resumen), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8777)
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--voz", action="append")
    p.add_argument("--caso", choices=CASOS)
    p.add_argument("--solo-texto", action="store_true", help="Prueba BETO y E5 con texto, sin cargar Whisper.")
    p.add_argument("--stt", choices=("base", "turbo"), default="base")
    ejecutar(p.parse_args())
