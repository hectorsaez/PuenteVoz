"""Fase 1.5. Laboratorio local sin conexión a portales, un cliente y una GPU."""

import json
import sys
import hashlib
import time
import io
import wave
import unicodedata
import re
import random
import os
from pathlib import Path
from datetime import date

lines = {
    "circo": "Quiero ir al circo Wonderland en Valencia",
    "lugar": "¿Dónde es?",
    "yoga": "Quiero hacer yoga",
    "zona": "Me da igual",
    "acepto": "Sí, quiero apuntarme",
    "abrir": "Abre el formulario",
    "permiso": "Sí, autorizo",
    "nombre": "Marta",
    "cp": "Cuatro seis cero uno cero",
    "no": "No",
    "bien": "Cuatro seis cero uno uno",
    "si": "Sí",
    "dificil": "Si no me equivoco, el código que tengo apuntado es cuatro seis cero uno cero",
    "duda": "Quiero hacer algo de eso que hacen en el centro, pero no recuerdo el nombre",
    "barrio": "Busco un taller de pintura en Benimaclet",
    "barrio2": "Quiero hacer yoga en Russafa",
    "fecha": "El veintiocho de diciembre a las cuatro y media de la tarde",
    "lectura": "He encontrado una actividad en Valencia. ¿Quieres que te lea la dirección y el horario?",
}
opening = ["circo", "acepto", "abrir", "portal"]
cases = {
    "circo": ["circo", "lugar"],
    "yoga": ["yoga", "zona"],
    "borrador": opening + ["permiso", "nombre", "cp", "si"],
    "correccion": opening + ["permiso", "nombre", "cp", "no", "bien", "si"],
    "denegacion": opening + ["no"],
    "dictado_libre": opening + ["permiso", "nombre", "dificil", "si"],
    "ambigua": ["duda"],
}
clock = time.perf_counter


def norm(x):
    return " ".join(
        re.findall("[a-z0-9]+", unicodedata.normalize("NFD", str(x).lower()))
    )


def distance(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p = d
        d = [i]
        for j, y in enumerate(b, 1):
            d.append(min(d[-1] + 1, p[j] + 1, p[j - 1] + (x != y)))
    return d[-1]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def seconds(wav):
    with wave.open(io.BytesIO(wav)) as f:
        return f.getnframes() / f.getframerate()


def cached_voice():
    from unittest.mock import patch
    from modelos_voz import TTS, cargar_piper

    with patch(
        "modelos_voz.cargar_piper", lambda: cargar_piper(permitir_descarga=False)
    ):
        return TTS()


def prepare(root):
    import numpy as np

    np.random.seed(19)
    voice = cached_voice()
    sums = {}
    for key, text in lines.items():
        b = voice.sintetizar_wav(text)
        assert seconds(b) > 0
        (root / (key + ".wav")).write_bytes(b)
        sums[key] = sha(b)
    (root / "huellas.json").write_text(json.dumps(sums))


def main():
    import torch
    from api.app import crear_app
    from api.audio import transcriptor_de_stt
    from api.__main__ import prompt_con_catalogo, PROMPT_STT
    from modelos_voz import STT, leer_audio
    from orquestador.prototipo import crear_orquestador_prototipo, Calibracion
    from orquestador.gestor import ResultadoLocalizacion
    from fastapi.testclient import TestClient

    variant = sys.argv[1]
    root = Path(sys.argv[2])
    local = variant == "control_cpu"
    if variant == "preparar":
        return prepare(root)
    reps = int(sys.argv[3])
    torch.set_num_threads(1)
    torch.manual_seed(19)
    cat = Path("datasets/actividades/catalogo_cmapm.json")

    class Portal:
        def localizar(self, _):
            return ResultadoLocalizacion(
                "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                "listado_municipal",
            )

    def emit(tipo, **kw):
        print(
            json.dumps(dict(tipo=tipo, modelo=variant, **kw), ensure_ascii=False),
            flush=True,
        )

    class Meter:
        def __init__(self):
            self.dev = None
            if not local:
                import pynvml as nv

                nv.nvmlInit()
                self.nv = nv
                self.dev = nv.nvmlDeviceGetHandleByUUID(
                    os.environ["CUDA_VISIBLE_DEVICES"]
                )

        def read(self):
            if local:
                return None
            torch.cuda.synchronize()
            try:
                return self.nv.nvmlDeviceGetTotalEnergyConsumption(self.dev)
            except self.nv.NVMLError:
                return None

    meter = Meter()

    def block(label, fn):
        if not local:
            torch.cuda.reset_peak_memory_stats()
        a = meter.read()
        start = clock()
        fn()
        b = meter.read()
        emit(
            "bloque",
            nombre=label,
            s=clock() - start,
            J_gpu=(b - a) / 1000 if a is not None and b is not None and b > a else None,
            torch_mib=None if local else torch.cuda.max_memory_allocated() / 2**20,
        )

    if not local:
        assert torch.cuda.device_count() == 1
        hashes = json.loads((root / "huellas.json").read_text())
        audio = {k: (root / (k + ".wav")).read_bytes() for k in lines}
        assert {k: sha(b) for k, b in audio.items()} == hashes
        emit("entradas", huellas=hashes, gpu=torch.cuda.get_device_name())
        voice = cached_voice()
        recognize = transcriptor_de_stt(
            STT(variant, "cuda", prompt=prompt_con_catalogo(PROMPT_STT, cat)),
            leer_audio,
        )
        recognize(audio["circo"])
        voice.sintetizar_wav(lines["lectura"])

        def isolated():
            for i in range(3):
                for k, b in audio.items():
                    start = clock()
                    text = recognize(b)
                    torch.cuda.synchronize()
                    emit(
                        "stt",
                        id=k,
                        rep=i,
                        ms=(clock() - start) * 1000,
                        errores=distance(norm(lines[k]).split(), norm(text).split()),
                        palabras=len(norm(lines[k]).split()),
                        texto=text,
                    )

        block("stt", isolated)

        def human():
            for speaker, folder in enumerate(sorted((root / "humanas").glob("*"))):
                for k in lines:
                    path = folder / (k + ".wav")
                    if not path.is_file():
                        continue
                    text = recognize(path.read_bytes())
                    emit(
                        "humana",
                        voz=speaker,
                        id=k,
                        errores=distance(norm(lines[k]).split(), norm(text).split()),
                        palabras=len(norm(lines[k]).split()),
                        exacta=norm(lines[k]) == norm(text),
                    )

        human()

        def fixed():
            for i in range(20):
                start = clock()
                wav = voice.sintetizar_wav(lines["lectura"])
                emit(
                    "piper", rep=i, ms=(clock() - start) * 1000, duracion_s=seconds(wav)
                )

        block("piper", fixed)
    g = crear_orquestador_prototipo(
        Path("models/BETO"),
        cat,
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        "cpu" if local else "cuda",
        modelo_e5_local=Path("models/E5-small"),
        web=False,
        preguntar_ubicacion=True,
        reloj=lambda: date(2026, 12, 10),
    )
    g.localizador = Portal()
    metrics = {}
    if not local:
        from orquestador.qwen import ModeloQwen, RespaldoQwen
        from orquestador.interprete import InterpreteLocal

        q = ModeloQwen(dispositivo="cuda", dictado=True)
        g.interprete = InterpreteLocal(modelo=q)
        g.extractor.respaldo = RespaldoQwen(q)
        generate = q.generar

        def counted(*args, **kwargs):
            key = "lora" if kwargs.get("dictado") else "base"
            metrics[key] = metrics.get(key, 0) + 1
            start = clock()
            try:
                return generate(*args, **kwargs)
            except Exception:
                metrics["error_qwen"] = True
                raise
            finally:
                metrics["qwen_ms"] = (
                    metrics.get("qwen_ms", 0) + (clock() - start) * 1000
                )

        q.generar = counted

        def controls():
            for i in range(4):
                for key in ["base", "lora"]:
                    metrics.clear()
                    result = (
                        g.interprete.interpretar(lines["yoga"])
                        if key == "base"
                        else g.extractor.respaldo(lines["cp"], "codigo_postal")
                    )
                    correct = (
                        norm(getattr(result, "actividad", None)) == "yoga"
                        if key == "base"
                        else bool(
                            re.search(r'"codigo_postal"\s*:\s*"46010"', str(result))
                        )
                    )
                    emit("control_qwen", ruta=key, rep=i, ok=correct, **metrics)

        block("control_qwen", controls)

    def transcribe(b):
        start = clock()
        text = b[4:].decode() if b.startswith(b"REF:") else recognize(b)
        metrics["stt_ms"] = (clock() - start) * 1000
        return text

    def speak(txt):
        start = clock()
        wav = voice.sintetizar_wav(txt)
        metrics.update(
            piper_ms=(clock() - start) * 1000,
            caracteres=len(txt),
            segundos_audio=seconds(wav),
        )
        return wav

    snapshot = {}
    original = g.procesar

    def observe(s, *args, **kwargs):
        r = original(s, *args, **kwargs)
        snapshot.clear()
        snapshot.update(s.datos)
        return r

    g.procesar = observe
    with TestClient(
        crear_app(
            transcribe, g, sintetizador=None if local else speak, servir_web=False
        )
    ) as c:

        def session(name, rep, reference=False):
            snapshot.clear()
            start = clock()
            sid = c.post("/api/sesiones").raise_for_status().json()["sesion_id"]
            url = "/api/sesiones/" + sid
            history = []
            reason = None
            r = {}
            try:
                for j, k in enumerate(cases[name]):
                    metrics.clear()
                    t = clock()
                    if k == "portal":
                        if (
                            not r.get("apertura_municipal")
                            or r.get("siguiente_modulo") != "abrir_formulario_municipal"
                        ):
                            reason = "sin_apertura"
                            break
                        r = (
                            c.post(
                                url + "/formulario-municipal",
                                json={
                                    "apertura": r["apertura_municipal"],
                                    "campos": ["Nombre *", "Código postal *"],
                                },
                            )
                            .raise_for_status()
                            .json()
                        )
                        text = ""
                    else:
                        response = (
                            c.post(
                                url + "/audio",
                                content=b"REF:" + lines[k].encode()
                                if local or reference
                                else audio[k],
                                headers={"x-puentevoz-revision": str(j)},
                            )
                            .raise_for_status()
                            .json()
                        )
                        r = response["respuesta"]
                        text = response["transcripcion"]
                    middle = clock()
                    if not local:
                        assert (
                            c.get(url + "/voz")
                            .raise_for_status()
                            .content.startswith(b"RIFF")
                        )
                    end = clock()
                    ok = r.get("sesion_id") == sid and r.get("revision") == j + 1
                    if k == "circo":
                        ok &= (
                            "wonderland" in norm(r["texto"])
                            and r["estado"] == "espera_aceptacion"
                        )
                    if k == "lugar":
                        ok &= "baroja" in norm(r["texto"])
                    if k == "yoga":
                        ok &= r["motivo"] == "pedir_ubicacion"
                    if k == "zona":
                        ok &= r["motivo"] == "plazo_cerrado"
                    if k == "acepto":
                        ok &= r["motivo"] == "confirmar_apertura"
                    if k == "abrir":
                        ok &= r["siguiente_modulo"] == "abrir_formulario_municipal"
                    if k == "portal":
                        ok &= r["motivo"] == "formulario_verificado"
                    if k == "permiso":
                        ok &= r["estado"] == "espera_dato"
                    if k == "nombre":
                        ok &= norm(snapshot.get("nombre")) == "marta"
                    if k in ["cp", "dificil", "bien"]:
                        ok &= (
                            r["estado"] == "espera_confirmacion_dato"
                            and ("46011" if k == "bien" else "46010") in r["texto"]
                        )
                    if k == "no":
                        ok &= (
                            (r["motivo"] == "datos_rechazados" and not snapshot)
                            if name == "denegacion"
                            else (
                                r["estado"] == "espera_dato"
                                and "codigo_postal" not in snapshot
                            )
                        )
                    if k == "si":
                        ok &= (
                            r["motivo"] == "datos_listos"
                            and str(snapshot.get("codigo_postal"))
                            == ("46011" if name == "correccion" else "46010")
                            and norm(snapshot.get("nombre")) == "marta"
                        )
                    history.append(
                        dict(
                            id=k,
                            ok=ok,
                            stt=text,
                            estado=r["estado"],
                            motivo=r["motivo"],
                            ms=(end - t) * 1000,
                            voz_ms=(end - middle) * 1000,
                            **metrics,
                        )
                    )
                    if not ok:
                        reason = k
                        break
            except Exception as exc:
                reason = repr(exc)[:240]
            finally:
                c.delete(url).raise_for_status()
            emit(
                "sesion",
                canal="referencia" if reference or local else "audio",
                caso=name,
                rep=rep,
                ok=None
                if name == "ambigua"
                else reason is None and len(history) == len(cases[name]),
                fallo=reason,
                s=clock() - start,
                turnos=history,
            )

        session("circo", -1)
        if not local:
            block("reposo", lambda: time.sleep(10))
        if not local:
            for name in cases:
                session(name, 0, True)
        for rep in range(reps):
            order = list(cases)
            random.Random(19 + rep).shuffle(order)

            def batch():
                for name in order:
                    session(name, rep)

            block("sesiones_" + str(rep), batch)


if __name__ == "__main__":
    main()
