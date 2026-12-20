"""Comparación emparejada de colas en PuenteVoz. Solo tráfico sintético interno."""

import asyncio
import json
import multiprocessing as mp
import os
import random
import sys
import time
from pathlib import Path

from concurrencia_gpu import backend, samples_for, cases

clock = time.monotonic
modes = (0,25,50,75,100)


def plan(cfg, size):
    for n in cfg["niveles"]:
        for rep in range(cfg["repeticiones"]):
            r = rep % 5
            for pct in modes[r:] + modes[:r]:
                yield "rafaga", pct, n, rep


def local(i, n, rep, pct, size):
    # Reparto por réplica, rotando usuarios y equilibrando el caso de 12 sesiones.
    pos = ((i // size + rep) % (n // size)) * size + (i + rep) % size
    return pos < n * pct // 100


def agenda(cfg, n, rep, steady):
    """Una sesión por usuario y minuto, con desfase fijo y pausas reproducibles."""
    period = cfg.get("periodo", 60)
    for minute in range(cfg["minutos"] if steady else 1):
        for i in range(n):
            rng = random.Random(2319 + 10000 * minute + i)
            k = (i // 2 + i % 2 + rep + minute) % 2
            if steady and (i + minute) % 10 == 0:
                k = 2
            offset = (minute + (i + rng.random()) / n) * period if steady else 0
            pause = rng.uniform(6, 12) * period / 60 if steady else 0
            yield minute, i, k, offset, pause


async def run(rank, size, barrier, cfg):
    if cfg.get("sim"):

        async def noop(*args):
            return "demo"

        async def turn(sid, k, j, *args):
            await asyncio.sleep(0.0005)
            return dict(ok=True, aislada=True, qwen_base=int(k == 2), qwen_lora=0)

        async def synth(sid):
            await asyncio.sleep(0.0008)
            return True

        create = close = finish = noop
        cuda = None
    else:
        create, turn, close, finish, cuda, synth = backend(cfg)
    front = asyncio.Lock()
    voice = asyncio.Lock()
    occupied = set()

    async def session(mode, minute, i, k, target, pause):
        await asyncio.sleep(max(0, target - clock()))
        d = dict(
            minuto=minute,
            i=i,
            caso=k,
            previstos=len(cases[k]),
            turnos=[],
            pausa_s=pause,
        )
        if i in occupied:
            d["error"] = "usuario_ocupado"
            return d
        occupied.add(i)
        sid = None
        try:
            sid = await create()
            for j in range(len(cases[k])):
                if j:
                    await asyncio.sleep(pause)
                start = clock() if j else target
                waiting = clock()
                async with front:
                    entered = clock()
                    r = await turn(sid, k, j, False, False)
                    middle = clock()
                    if mode == "serie":
                        r["ok"] = await synth(sid) and r["ok"]
                if mode == "etapas":
                    async with voice:
                        speak = clock()
                        r["ok"] = await synth(sid) and r["ok"]
                        end = clock()
                else:
                    speak = middle
                    end = clock()
                d["turnos"].append(
                    dict(
                        ms=(end - start) * 1000,
                        admision_ms=(waiting - start) * 1000,
                        cola_ia_ms=(entered - waiting) * 1000,
                        ia_ms=(middle - entered) * 1000,
                        cola_voz_ms=(speak - middle) * 1000,
                        voz_ms=(end - speak) * 1000,
                        stt=r.get("stt"),
                        texto=r.get("texto"),
                        motivo=r.get("motivo"),
                        ok=r["ok"],
                        aislada=r["aislada"],
                        qwen=r["qwen_base"] + r["qwen_lora"],
                        fin=end,
                    )
                )
        except Exception as exc:
            d["error"] = repr(exc)[:240]
        finally:
            if sid is not None:
                try:
                    await close(sid)
                except Exception as exc:
                    d["error"] = repr(exc)[:240]
            occupied.discard(i)
        return d

    controls = []
    for k in range(len(cases)):
        warm = await session("serie", 0, 0, k, clock(), 0)
        controls.append(warm)
    diag = Path(cfg["out"]) / f"control_{size}_{rank}.json"
    diag.write_text(json.dumps(controls, ensure_ascii=False, indent=2))
    failures = [
        c["caso"]
        for c in controls
        if c.get("error")
        or len(c["turnos"]) != c["previstos"]
        or not all(t["ok"] and t["aislada"] for t in c["turnos"])
    ]
    if failures:
        await finish()
        raise RuntimeError(
            f"Control funcional fallido en casos {failures}. Consulta {diag.name}. Se cancela la carga."
        )
    file = Path(cfg["out"]) / f"g{size}_r{rank}.jsonl"
    with file.open("w") as f:
        for kind, mode, n, rep in plan(cfg, size):
            steady = kind == "sostenida"
            if cuda:
                cuda.synchronize()
                cuda.reset_peak_memory_stats()
            barrier.wait(timeout=600)
            start = clock()
            if rank == 0:
                print("PV3", size, kind, mode, n, rep, flush=True)

            async def job(minute, i, k, offset, pause):
                route = "texto" if local(i, n, rep, mode, size) else "etapas"
                d = await session(route, minute, i, k, start + offset, pause)
                d["ruta"] = route
                for t in d["turnos"]:
                    t["fin"] -= start
                row = dict(
                    tipo=kind, modo=mode, gpu=size, replica=rank, n=n, rep=rep, **d
                )
                print(json.dumps(row), file=f, flush=True)
                if steady and rank == 0 and i == 0:
                    print("Minuto", minute + 1, mode, flush=True)

            await asyncio.gather(
                *(job(*a) for a in agenda(cfg, n, rep, steady) if a[1] % size == rank)
            )
            if steady:
                await asyncio.sleep(
                    max(0, start + cfg["minutos"] * cfg.get("periodo", 60) - clock())
                )
            if cuda:
                cuda.synchronize()
            print(
                json.dumps(
                    dict(
                        tipo="fin",
                        lote=kind,
                        modo=mode,
                        gpu=size,
                        replica=rank,
                        n=n,
                        rep=rep,
                        inicio=start,
                        fin=clock(),
                        vram_mib=cuda.max_memory_allocated() / 2**20 if cuda else None,
                    )
                ),
                file=f,
                flush=True,
            )
    await finish()


def worker(rank, size, barrier, cfg):
    os.environ["CUDA_VISIBLE_DEVICES"] = cfg["devices"][rank]
    try:
        asyncio.run(run(rank, size, barrier, cfg))
    except BaseException:
        barrier.abort()
        raise


if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text())
    if len(sys.argv) > 2 and sys.argv[2] == "prepare":
        samples_for(cfg, True)
        sys.exit(0)
    ctx = mp.get_context("spawn")
    for size in [len(cfg["devices"])]:
        barrier = ctx.Barrier(size)
        children = [
            ctx.Process(target=worker, args=(i, size, barrier, cfg))
            for i in range(size)
        ]
        for p in children:
            p.start()
        try:
            while any(p.is_alive() for p in children):
                if any(p.exitcode not in (0, None) for p in children):
                    break
                time.sleep(0.2)
        finally:
            for p in children:
                if p.is_alive():
                    p.terminate()
            for p in children:
                p.join()
        if any(p.exitcode for p in children):
            raise SystemExit("Revisar ejecucion.log")
