"""Carga reproducible en la API local, sin red ni datos personales. Véase docs/limitaciones."""

# ruff: noqa: E402  # Medir la memoria antes de importar torch.
import argparse
import asyncio
import json
import math
import os
import platform
import resource
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
import httpx
import psutil

clock = time.perf_counter
proc = psutil.Process()


def rss():
    return round(proc.memory_info().rss / 2**20, 1)


def stats(values):
    seq = sorted(values)
    return (
        {f"p{p}": round(seq[math.ceil(len(seq) * p / 100) - 1], 2) for p in (50, 95)}
        if seq
        else {}
    )


cases = [
    ("Quiero ir al circo Wonderland en Valencia", "¿Dónde es?"),
    ("Quiero hacer yoga", "Me da igual"),
]
catalog = Path("datasets/actividades/catalogo_cmapm.json")
parser = argparse.ArgumentParser()
parser.add_argument("modo", choices=["perfil", "texto", "voz", "salida", "qwen"])
parser.add_argument("--niveles", default="1,2,4,8")
parser.add_argument("--repeticiones", type=int, default=3)
parser.add_argument("--whisper", default="base")
parser.add_argument("--hilos", type=int, default=1)
parser.add_argument("--con-qwen", action="store_true")
parser.add_argument("--instrumentar", action="store_true")
parser.add_argument("--cuda", action="store_true")
parser.add_argument("--pausa", type=float, default=0)
parser.add_argument("--rondas", type=int, default=1)
parser.add_argument(
    "--serie",
    action="store_true",
    help="Limitar a una transcripción simultánea, solo durante la prueba",
)
a = parser.parse_args()
device = "cuda" if a.cuda else "cpu"


def log(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


log(
    params=vars(a),
    commit=os.getenv("PV_REVISION")
    or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    so=platform.platform(),
    python=platform.python_version(),
    rss_mib=rss(),
)
import torch

torch.set_num_threads(a.hilos)
from api.app import crear_app
from api.audio import transcriptor_de_stt
from api.__main__ import prompt_con_catalogo, PROMPT_STT
from modelos_voz import TTS, STT, leer_audio
from orquestador.prototipo import crear_orquestador_prototipo, Calibracion


def measure(name, fn, n=1):
    before = rss()
    start = proc.cpu_times()
    times = []
    if a.cuda:
        torch.cuda.reset_peak_memory_stats()
    for _ in range(n):
        t = clock()
        result = fn()
        if a.cuda:
            torch.cuda.synchronize()
        times.append(round(1000 * (clock() - t), 2))
    end = proc.cpu_times()
    log(
        componente=name,
        antes_mib=before,
        despues_mib=rss(),
        ms=times,
        **stats(times),
        cpu_s=round(end.user + end.system - start.user - start.system, 3),
        pico_cuda_mib=round(torch.cuda.max_memory_allocated() / 2**20, 2)
        if a.cuda
        else None,
    )
    return result


def bench(name, fn):
    measure(name + " inicial", fn)
    return measure(name, fn, a.repeticiones)


def run():
    from importlib.metadata import version

    log(
        versiones={
            p: version(p)
            for p in [
                "torch",
                "transformers",
                "sentence-transformers",
                "fastapi",
                "httpx",
                "psutil",
            ]
        }
    )
    if a.modo == "qwen":
        from orquestador.qwen import ModeloQwen

        model = measure(
            "Qwen + LoRA", lambda: ModeloQwen(dispositivo=device, dictado=True)
        )
        for adapter in (False, True):
            bench(
                "Qwen dictado" if adapter else "Qwen base",
                lambda: model.generar(
                    [
                        {
                            "role": "user",
                            "content": "Devuelve solo el código postal de Valencia 46010",
                        }
                    ],
                    12,
                    dictado=adapter,
                ),
            )
        return
    tts = stt = None
    samples = {}
    if a.modo != "texto":
        from unittest.mock import patch
        from modelos_voz import cargar_piper

        with patch(
            "modelos_voz.cargar_piper", lambda: cargar_piper(permitir_descarga=False)
        ):
            tts = measure("Cargar Piper", lambda: TTS()).sintetizar_wav
        for line in sum(cases, ()):
            samples[line] = tts(line)
        if a.modo == "perfil":
            bench("Piper", lambda: tts(cases[0][0]))
    if a.modo in ("voz", "perfil"):
        model = measure(
            "Cargar Whisper",
            lambda: STT(
                a.whisper,
                "auto" if a.whisper == "turbo-mlx" else device,
                prompt=prompt_con_catalogo(PROMPT_STT, catalog),
            ),
        )
        stt = transcriptor_de_stt(model, leer_audio)
        if a.modo == "perfil":
            log(transcripcion=bench("Whisper", lambda: stt(samples[cases[0][0]])))

    def build():
        return crear_orquestador_prototipo(
            Path("models/BETO"),
            catalog,
            Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
            device,
            modelo_e5_local=Path("models/E5-small"),
            web=False,
            preguntar_ubicacion=True,
            reloj=lambda: date(2026, 12, 10),
        )

    if a.modo == "perfil":
        from orquestador.adaptadores import ClasificadorBETO
        from sentence_transformers import SentenceTransformer
        from orquestador.dictado import ExtractorDictado

        b = measure("Cargar BETO", lambda: ClasificadorBETO("models/BETO", device))
        bench("BETO", lambda: b.clasificar(cases[0][0], "¿Qué actividad buscas?"))
        e = measure(
            "Cargar E5", lambda: SentenceTransformer("models/E5-small", device=device)
        )
        bench(
            "E5 consulta",
            lambda: e.encode(["query: " + cases[0][0]], show_progress_bar=False),
        )
        ex = ExtractorDictado()
        log(
            valor=bench(
                "Reglas",
                lambda: ex.extraer_campo_formulario("46010", "Código postal", "number"),
            )
        )
        return
    g = measure("Crear gestor BETO + E5 + reglas", build)
    if a.serie and stt:
        shared = stt
        lock = threading.Lock()

        def stt(wav):
            with lock:
                return shared(wav)

    from collections import Counter

    counts = Counter()

    def traced(name, fn):
        def wrapped(*args, **kwargs):
            counts[name] += 1
            return fn(*args, **kwargs)

        return wrapped

    if a.con_qwen:
        if not a.cuda:
            parser.error("--con-qwen requiere --cuda para NF4")
        from orquestador.qwen import ModeloQwen, RespaldoQwen
        from orquestador.interprete import InterpreteLocal

        q = measure(
            "Qwen NF4 + LoRA", lambda: ModeloQwen(dispositivo="cuda", dictado=True)
        )
        generate = q.generar

        def generate_count(*args, **kwargs):
            counts["Qwen LoRA" if kwargs.get("dictado") else "Qwen base"] += 1
            return generate(*args, **kwargs)

        q.generar = generate_count
        g.interprete = InterpreteLocal(modelo=q)
        g.extractor.respaldo = RespaldoQwen(q)
        log(
            control_dictado=g.extractor.respaldo(
                "cuatro seis cero uno cero", "codigo_postal"
            ),
            control_interprete=str(g.interprete.interpretar("Quiero hacer yoga")),
        )
    if a.instrumentar:
        if a.niveles != "1" or a.rondas != 1:
            parser.error("Para instrumentar usa --niveles 1 --rondas 1")
        from transformers.models.bert.modeling_bert import BertModel

        orig = BertModel.forward

        def forward(self, *args, **kwargs):
            counts[{768: "BETO", 384: "E5"}[self.config.hidden_size]] += 1
            return orig(self, *args, **kwargs)

        BertModel.forward = forward
        if stt:
            stt = traced("Whisper", stt)
        if tts:
            tts = traced("Piper", tts)
    app = crear_app(stt, g, sintetizador=tts, servir_web=False)

    async def execute():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as c:
            root = "/api/sesiones"

            async def session(k):
                path = None
                turns = []
                try:
                    sid = (await c.post(root)).raise_for_status().json()["sesion_id"]
                    path = root + "/" + sid
                    for j, line in enumerate(cases[k]):
                        if j and a.pausa:
                            await asyncio.sleep(a.pausa)
                        start = clock()
                        if stt:
                            r = await c.post(path + "/audio", content=samples[line])
                        else:
                            r = await c.post(path + "/texto", json={"texto": line})
                        result = r.raise_for_status().json()["respuesta"]
                        middle = clock()
                        if tts:
                            audio = (await c.get(path + "/voz")).raise_for_status()
                            assert audio.content.startswith(b"RIFF")
                        end = clock()
                        ok = (
                            ("wonderland" if not j else "baroja")
                            in result["texto"].lower()
                            if k == 0
                            else result["motivo"]
                            == ("pedir_ubicacion" if not j else "plazo_cerrado")
                        )
                        turns.append(
                            dict(
                                **({"stt": r.json()["transcripcion"]} if stt else {}),
                                ms=round(1000 * (end - start), 2),
                                voz_ms=round(1000 * (end - middle), 2),
                                ok=ok,
                                aislada=result["sesion_id"] == sid
                                and result["revision"] == j + 1,
                            )
                        )
                    return dict(caso=k, turnos=turns)
                except Exception as exc:
                    return dict(caso=k, turnos=turns, error=str(exc)[:150])
                finally:
                    if path:
                        await c.delete(path)

            log(calentar=[await session(i) for i in range(2)])
            if a.instrumentar:
                idle = []
                for _ in range(10):
                    await asyncio.sleep(0.5)
                    idle.append(rss())
                log(reposo_mib=idle)
            for n in map(int, a.niveles.split(",")):
                for rep in range(a.repeticiones):

                    async def worker(i):
                        return [
                            await session((i + rep + j) % 2) for j in range(a.rondas)
                        ]

                    counts.clear()
                    if a.cuda:
                        torch.cuda.synchronize()
                        torch.cuda.reset_peak_memory_stats()
                    cpu_start = time.process_time()
                    start = clock()
                    results = [
                        x
                        for group in await asyncio.gather(
                            *(worker(i) for i in range(n))
                        )
                        for x in group
                    ]
                    if a.cuda:
                        torch.cuda.synchronize()
                    elapsed = clock() - start
                    times = [t["ms"] for r in results for t in r["turnos"]]
                    log(
                        n=n,
                        rep=rep,
                        s=round(elapsed, 4),
                        rss_mib=rss(),
                        **stats(times),
                        detalle=results,
                        cuda_mib=torch.cuda.max_memory_allocated() / 2**20
                        if a.cuda
                        else None,
                        fin_unix=time.time(),
                        **(
                            dict(
                                llamadas=dict(counts),
                                cpu_s=round(time.process_time() - cpu_start, 4),
                            )
                            if a.instrumentar
                            else {}
                        ),
                    )

    asyncio.run(execute())


if __name__ == "__main__":
    run()
    log(
        pico_rss_mib=round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (2**20 if sys.platform == "darwin" else 1024),
            1,
        )
    )
