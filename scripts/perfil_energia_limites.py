"""Prueba acotada de una réplica. Un proceso independiente por límite."""

import asyncio
import json
import sys
import time
import threading
import statistics
import traceback
from pathlib import Path
from concurrencia_gpu import backend, cases


async def run(cfg, cap, report):
    import torch
    import psutil
    import pynvml as nv

    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByUUID(cfg["devices"][0])
    total = torch.cuda.get_device_properties(0).total_memory
    report.update(gpu=torch.cuda.get_device_name(0), total_MiB=total / 2**20)
    if cap:
        torch.cuda.set_per_process_memory_fraction(min(1, cap * 2**20 / total), 0)
    stop = threading.Event()
    samples = []
    proc = psutil.Process()

    def read():
        try:
            watts = nv.nvmlDeviceGetPowerUsage(gpu) / 1000
        except nv.NVMLError:
            watts = None
        samples.append(
            (
                time.monotonic(),
                watts,
                proc.memory_info().rss / 2**20,
                nv.nvmlDeviceGetMemoryInfo(gpu).used / 2**20,
            )
        )

    def sample():
        while not stop.wait(0.1):
            read()

    def joules():
        try:
            return nv.nvmlDeviceGetTotalEnergyConsumption(gpu) / 1000
        except (AttributeError, nv.NVMLError):
            return None

    read()
    worker = threading.Thread(target=sample, daemon=True)
    worker.start()
    try:
        create, turn, close, finish, cuda, synth = backend(cfg)

        async def batch(ids):
            times = []
            for i in ids:
                sid = await create()
                try:
                    for j in range(len(cases[i])):
                        t = time.monotonic()
                        a = await turn(sid, i, j, False, False)
                        assert a["ok"] and a["aislada"] and await synth(sid), (i, j, a)
                        if i == 2:
                            assert a["qwen_base"] >= 1
                        times.append((time.monotonic() - t) * 1000)
                finally:
                    await close(sid)
            cuda.synchronize()
            return times

        await batch([0, 1, 2])
        for name, ids in [
            ("reposo", []),
            ("habituales", [0, 1] * 6),
            ("ambiguas", [2] * 5),
        ]:
            j0 = joules()
            start = time.monotonic()
            index = len(samples)
            read()
            if ids:
                times = await batch(ids)
            else:
                await asyncio.sleep(10)
                times = []
            read()
            elapsed = time.monotonic() - start
            j1 = joules()
            data = samples[index:]
            method = "contador"
            if j0 is not None and j1 is not None and j1 > j0:
                energy = j1 - j0
            elif all(x[1] is not None for x in data):
                method = "integracion"
                energy = sum(
                    (b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(data, data[1:])
                )
            else:
                method = "sin dato"
                energy = None
            report[name] = dict(
                sesiones=len(ids),
                segundos=elapsed,
                metodo=method,
                gpu_J=energy,
                gpu_W=energy / elapsed if energy else None,
                gpu_J_sesion=energy / len(ids) if energy and ids else None,
                turnos_ms=times,
                mediana_ms=statistics.median(times) if times else None,
                muestras=len(data),
            )
        await finish()
        report["estado"] = "completo"
    finally:
        stop.set()
        worker.join()
        report.update(
            pico_RSS_MiB=max(x[2] for x in samples),
            pico_GPU_total_MiB=max(x[3] for x in samples),
            pico_torch_reservado_MiB=torch.cuda.max_memory_reserved() / 2**20,
            pico_torch_asignado_MiB=torch.cuda.max_memory_allocated() / 2**20,
        )
        nv.nvmlShutdown()


if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text())
    cap = int(sys.argv[2])
    report = dict(limite_torch_MiB=cap)
    try:
        asyncio.run(run(cfg, cap, report))
    except Exception as exc:
        report.update(
            estado="memoria_insuficiente"
            if "out of memory" in str(exc).lower()
            else "error",
            error=str(exc)[:500],
        )
        traceback.print_exc()
    finally:
        (Path(cfg["out"]) / f"perfil_{cap}.json").write_text(
            json.dumps(report, indent=2)
        )
    if report["estado"] == "error":
        sys.exit(1)
