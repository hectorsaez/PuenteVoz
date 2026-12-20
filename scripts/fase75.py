"""Ráfagas de un turno sobre ASGI en memoria. Una réplica por T4."""

import asyncio
import csv
import json
import math
import multiprocessing as mp
import os
import random
import sys
import time
import zipfile
from pathlib import Path
from time import monotonic as now

from concurrencia_gpu import backend


def plan(cfg):
    for g in (1, 2):
        for n in cfg["niveles"]:
            yield g, n, -1, -1
            for a in (0, 10, 100):
                for v in (0, 75, 100):
                    yield g, n, a, v


def key(b):
    return "_".join(map(str, b))


def jobs(n, a, v):
    # Parejas equilibradas entre GPU. Misma mezcla y orden en ambas topologías.
    order = list(range(n // 2))
    random.Random(7500 + n).shuffle(order)
    ambiguous = [2 * i + j for i in order for j in (0, 1)][: round(n * a / 100)]
    local = set()
    for rank in [0, 1]:
        ids = list(range(rank, n, 2))
        random.Random(7501 + n + rank).shuffle(ids)
        ids.sort(key=lambda i: i not in ambiguous)
        count = sum(i in ambiguous for i in ids)
        split = round(count * v / 100)
        local.update(ids[:split] + ids[count : count + len(ids) * v // 100 - split])
    return [
        (i, 2 if i in ambiguous else (i // 2 + i % 2) % 2, i in local) for i in range(n)
    ]


def percentile(values, p=95):
    return (
        round(sorted(values)[math.ceil(len(values) * p / 100) - 1], 3)
        if values
        else None
    )


def summary(b, parts):
    g, n, a, v = b
    assert len(parts) == g and all(x["bloque"] == list(b) for x in parts)
    rows = [r for x in parts for r in x["rows"]]
    assert sorted(r["i"] for r in rows) == list(range(n))
    good = [r for r in rows if r["ok"]]
    times = [r["ms"] for r in good]
    return dict(
        gpu=g,
        clientes=n,
        ambiguas_pct_objetivo=a,
        local_pct=v,
        ambiguas=sum(r["k"] == 2 for r in rows),
        locales=sum(r["local"] for r in rows),
        qwen=sum(r.get("qwen", 0) for r in rows),
        correctas=len(good),
        correctas_pct=100 * len(good) / n,
        errores=n - len(good),
        rechazos_503=sum(r.get("status") == 503 for r in rows),
        fallos_id=sum(r.get("aislada") is False for r in rows),
        en_2s_pct=100 * sum(t <= 2000 for t in times) / n,
        primera_ms=round(min(times), 3) if times else None,
        p50_ms=percentile(times, 50),
        p95_ms=percentile(times),
        ultima_ms=percentile(times, 100),
        cola_entrada_p95_ms=percentile([r["entrada"] for r in rows]),
        cola_ia_p95_ms=percentile([r["cola"] for r in rows if "cola" in r]),
        ia_p95_ms=percentile([r["ia"] for r in rows if "ia" in r]),
        voz_p95_ms=percentile([r["voz"] for r in rows if "voz" in r]),
        ultima_entrada_ia_ms=max(
            (r["inicio_ia"] for r in rows if "inicio_ia" in r), default=None
        ),
        drenaje_s=max(x["fin"] for x in parts),
        sonda_pre_ms=max(x["pre"]["ms"] for x in parts),
        sonda_post_ms=max(x["post"]["ms"] for x in parts),
        recuperacion_ok=all(x["post"]["ok"] for x in parts),
        ram_proceso_max_MiB=max(x["rss"] for x in parts),
        vram_torch_max_MiB=max(x["vram"] for x in parts),
        vram_reservada_max_MiB=max(x["reservada"] for x in parts),
        desfase_inicio_ms=max(x["desfase"] for x in parts),
    )


def save(cfg):
    out = Path(cfg["out"])
    blocks = out / "bloques"
    tables = {"admision": [], "resumen": []}
    for b in plan(cfg):
        files = [blocks / f"{key(b)}_{i}.json" for i in range(b[0])]
        if all(f.exists() for f in files):
            parts = [json.loads(f.read_text()) for f in files]
            result = summary(b, parts)
            if b[2] < 0:
                tables["admision"].append(
                    dict(
                        gpu=b[0],
                        clientes=b[1],
                        admitidas=result["correctas"],
                        rechazos_503=result["rechazos_503"],
                        otros_errores=result["errores"] - result["rechazos_503"],
                    )
                )
            else:
                tables["resumen"].append(result)
    for name, rows in tables.items():
        if rows:
            with (out / (name + ".csv")).open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=rows[0])
                w.writeheader()
                w.writerows(rows)
    dest = Path(cfg["zip"])
    tmp = dest.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in out.rglob("*"):
            if f.is_file() and f.suffix != ".tmp":
                z.write(f, f.relative_to(out))
    tmp.replace(dest)
    print(
        "PV75",
        len(tables["resumen"]),
        "ráfagas y",
        len(tables["admision"]),
        "controles guardados",
        flush=True,
    )


def mock():
    sessions = set()

    async def create():
        if len(sessions) >= 100:
            exc = RuntimeError("503")
            exc.status = 503
            raise exc
        sid = object()
        sessions.add(sid)
        return sid

    async def close(sid):
        sessions.remove(sid)

    async def turn(sid, k, *args):
        await asyncio.sleep(0)
        return dict(
            ok=True, aislada=sid in sessions, qwen_base=int(k == 2), qwen_lora=0
        )

    async def yes(*args):
        return True

    return create, turn, close, yes, None, yes


async def run(rank, size, barrier, target, cfg):
    if cfg.get("sim"):
        create, turn, close, finish, cuda, synth = mock()
    else:
        import psutil

        process = psutil.Process()
        create, turn, close, finish, cuda, synth = backend(cfg)
    front = asyncio.Lock()
    voice = asyncio.Lock()
    gate = asyncio.Semaphore(64)
    folder = Path(cfg["out"]) / "bloques"

    async def one(job, start, admit=False):
        i, k, local = job
        r = dict(i=i, k=k, local=local, ok=False)
        sid = None
        if not admit:
            await gate.acquire()
        r["entrada"] = (now() - start) * 1000
        try:
            sid = await create()
            if admit:
                held.append(sid)
                r["ok"] = True
            else:
                waiting = now()
                async with front:
                    entered = now()
                    r.update(
                        cola=(entered - waiting) * 1000,
                        inicio_ia=(entered - start) * 1000,
                    )
                    ans = await turn(sid, k, 0, False, False)
                    mid = now()
                    r.update(
                        ia=(mid - entered) * 1000,
                        qwen=ans["qwen_base"] + ans["qwen_lora"],
                        aislada=ans["aislada"],
                    )
                audio = True
                if not local:
                    async with voice:
                        speak = now()
                        audio = await synth(sid)
                        r.update(
                            voz=(now() - speak) * 1000, cola_voz=(speak - mid) * 1000
                        )
                r["ok"] = bool(
                    ans["ok"]
                    and ans["aislada"]
                    and audio
                    and (k != 2 or ans["qwen_base"] > 0)
                )
                if not r["ok"]:
                    r["motivo"] = ans.get("motivo")
        except Exception as exc:
            r.update(
                error=repr(exc)[:240],
                status=getattr(
                    getattr(exc, "response", None),
                    "status_code",
                    getattr(exc, "status", None),
                ),
            )
        finally:
            r["ms"] = (now() - start) * 1000
            if not admit:
                try:
                    if sid is not None:
                        await close(sid)
                finally:
                    gate.release()
        return r

    async def sample():
        while True:
            peak[0] = max(peak[0], process.memory_info().rss / 2**20)
            await asyncio.sleep(0.05)

    try:
        for k in range(3):
            control = await one((-1, k, False), now())
            if not control["ok"]:
                raise RuntimeError(f"Fallo de calentamiento {control}")
        for b in cfg["pendientes"]:
            g, n, a, v = b
            if g != size:
                continue
            held = []
            admit = a < 0
            items = jobs(n, max(a, 0), max(v, 0))[rank::size]
            pre = await one((-1, 1, False), now())
            if not pre["ok"]:
                raise RuntimeError(f"Fallo de control previo {pre}")
            peak = [0]
            if cuda:
                cuda.synchronize()
                cuda.reset_peak_memory_stats()
            barrier.wait(timeout=1800)
            if rank == 0:
                target.value = now() + (0.002 if cfg.get("sim") else 0.20)
                print("PV75 inicio", key(b), flush=True)
            barrier.wait(timeout=1800)
            start = target.value
            await asyncio.sleep(max(0, start - now()))
            skew = (now() - start) * 1000
            monitor = asyncio.create_task(sample()) if cuda else None
            try:
                rows = await asyncio.gather(*(one(job, start, admit) for job in items))
                for sid in held:
                    await close(sid)
                if cuda:
                    cuda.synchronize()
                end = now() - start
                mem = cuda.max_memory_allocated() / 2**20 if cuda else 0
                reserved = cuda.max_memory_reserved() / 2**20 if cuda else 0
            finally:
                if monitor:
                    monitor.cancel()
                    await asyncio.gather(monitor, return_exceptions=True)
            post = await one((-1, 1, False), now())
            part = dict(
                bloque=list(b),
                replica=rank,
                rows=rows,
                pre=pre,
                post=post,
                desfase=skew,
                fin=end,
                rss=peak[0],
                vram=mem,
                reservada=reserved,
            )
            path = folder / f"{key(b)}_{rank}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(part))
            tmp.replace(path)
            barrier.wait(timeout=1800)
            if rank == 0:
                save(cfg)
            barrier.wait(timeout=1800)
    finally:
        await finish()


def worker(rank, size, barrier, target, cfg):
    os.environ["CUDA_VISIBLE_DEVICES"] = cfg["devices"][rank]
    try:
        asyncio.run(run(rank, size, barrier, target, cfg))
    except BaseException:
        barrier.abort()
        raise


def main(cfg):
    out = Path(cfg["out"])
    folder = out / "bloques"
    folder.mkdir(exist_ok=True)
    cfg["pendientes"] = [
        b
        for b in plan(cfg)
        if not all((folder / f"{key(b)}_{i}.json").exists() for i in range(b[0]))
    ]
    ctx = mp.get_context("spawn")
    for size in (1, 2):
        if not any(b[0] == size for b in cfg["pendientes"]):
            continue
        barrier = ctx.Barrier(size)
        target = ctx.Value("d", 0)
        workers = [
            ctx.Process(target=worker, args=(r, size, barrier, target, cfg))
            for r in range(size)
        ]
        for p in workers:
            p.start()
        try:
            while any(p.is_alive() for p in workers):
                if any(p.exitcode not in (0, None) for p in workers):
                    break
                time.sleep(0.2)
        finally:
            for p in workers:
                if p.is_alive():
                    p.terminate()
                p.join()
        if any(p.exitcode for p in workers):
            raise RuntimeError(
                "Revisar el registro. Los bloques completos se conservan."
            )
    save(cfg)


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text()))
