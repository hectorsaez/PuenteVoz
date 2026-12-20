"""Perfil de un componente por proceso. Ejecutar desde la raíz con el PYTHONPATH del laboratorio."""

import argparse
import json
import os
import platform
import resource
import subprocess
import threading
import time
from pathlib import Path

import psutil

os.environ["HF_HUB_OFFLINE"] = "1"
p = argparse.ArgumentParser()
p.add_argument(
    "modelo", choices=["piper", "base", "small", "turbo", "beto", "e5", "qwen"]
)
p.add_argument("wav", type=Path)
p.add_argument("--cuda", action="store_true")
a = p.parse_args()
import torch  # noqa: E402

torch.set_num_threads(1)
dev = "cuda" if a.cuda else "cpu"
if a.cuda:
    if not torch.cuda.is_available():
        raise SystemExit("CUDA no disponible")
    torch.cuda.init()
    subprocess.check_output(["nvidia-smi", "-L"])
m = a.modelo
frase = "Quiero ir al circo Wonderland en Valencia"
if m == "piper":
    from unittest.mock import patch
    from modelos_voz import TTS, cargar_piper

    def load():
        with patch(
            "modelos_voz.cargar_piper", lambda: cargar_piper(permitir_descarga=False)
        ):
            return TTS().sintetizar_wav

    def run():
        return model(frase)
elif m in ("base", "small", "turbo"):
    from modelos_voz import STT, leer_audio
    from api.audio import transcriptor_de_stt
    from api.__main__ import prompt_con_catalogo, PROMPT_STT

    wav = a.wav.read_bytes()
    prompt = prompt_con_catalogo(
        PROMPT_STT, Path("datasets/actividades/catalogo_cmapm.json")
    )

    def load():
        return transcriptor_de_stt(STT(m, dev, prompt=prompt), leer_audio)

    def run():
        return model(wav)
elif m == "beto":
    from orquestador.adaptadores import ClasificadorBETO

    def load():
        return ClasificadorBETO("models/BETO", dev)

    def run():
        return model.clasificar(frase, "¿Qué actividad buscas?")
elif m == "e5":
    from sentence_transformers import SentenceTransformer

    def load():
        return SentenceTransformer("models/E5-small", device=dev)

    def run():
        return model.encode(["query: " + frase], show_progress_bar=False)
else:
    if not a.cuda:
        raise SystemExit("Usar --cuda para la prueba NF4")
    from orquestador.qwen import ModeloQwen

    def load():
        return ModeloQwen(dispositivo=dev, dictado=True)

    from orquestador.qwen import RespaldoQwen
    from orquestador.interprete import InterpreteLocal

    def run():
        if adapter:
            return RespaldoQwen(model)("cuatro seis cero uno cero", "codigo_postal")
        return str(InterpreteLocal(modelo=model).interpretar("Quiero hacer yoga"))


proc = psutil.Process()


def rss():
    return round(proc.memory_info().rss / 2**20, 1)


def sync():
    if a.cuda:
        torch.cuda.synchronize()


def phase(name, fn, n):
    if a.cuda:
        torch.cuda.reset_peak_memory_stats()
    initial = rss()
    samples = []
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            samples.append(rss())
            stop.wait(0.02)

    thread = threading.Thread(target=sample)
    thread.start()
    try:
        times = []
        cpu = time.process_time()
        for _ in range(n):
            start = time.perf_counter()
            result = fn()
            sync()
            times.append(round((time.perf_counter() - start) * 1000, 2))
        cpu = time.process_time() - cpu
    finally:
        stop.set()
        thread.join()
    end = rss()
    print(
        json.dumps(
            dict(
                modelo=m,
                device=dev,
                os=platform.system(),
                torch=torch.__version__,
                fase=name,
                antes_mib=initial,
                fin_mib=end,
                max_muestra_mib=max([initial, end, *samples]),
                max_proceso_mib=round(
                    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    / (2**20 if platform.system() == "Darwin" else 1024),
                    1,
                ),
                ms=times,
                cpu_s=round(cpu, 3),
                cuda_torch_mib=round(torch.cuda.max_memory_allocated() / 2**20, 1)
                if a.cuda
                else None,
                texto=result if isinstance(result, str) else None,
            )
        ),
        flush=True,
    )
    return result


model = phase("carga", load, 1)
for adapter in [False, True] if m == "qwen" else [False]:
    out = phase("calentamiento", run, 1)
    if m == "piper":
        a.wav.write_bytes(out)
    phase("dictado" if adapter else "inferencia", run, 20)
