"""Ráfagas de consultas, aclaraciones y controles LoRA. Una réplica independiente por dispositivo."""

import asyncio
import hashlib
import json
import multiprocessing as mp
import sys
import os
import time
from pathlib import Path
from datetime import date

clock = time.monotonic
cases = [
    ("Quiero ir al circo Wonderland en Valencia", "¿Dónde es?"),
    ("Quiero hacer yoga", "Me da igual"),
    ("Quiero hacer algo de eso que hacen en el centro, pero no recuerdo el nombre",),
]


def voice():
    from unittest.mock import patch
    from modelos_voz import TTS, cargar_piper

    with patch(
        "modelos_voz.cargar_piper", lambda: cargar_piper(permitir_descarga=False)
    ):
        return TTS().sintetizar_wav


def samples_for(cfg, prepare=False):
    items = {}
    hashes = {}
    if prepare:
        import numpy as np

        np.random.seed(19)
        generate = voice()
    for i, words in enumerate(cases):
        for j, text in enumerate(words):
            file = Path(f"pv2_{i}_{j}.wav")
            if prepare:
                file.write_bytes(generate(text))
            b = file.read_bytes()
            assert b.startswith(b"RIFF")
            items[text] = b
            hashes[file.name] = hashlib.sha256(b).hexdigest()
    manifest = Path(cfg["out"]) / "huellas.json"
    if prepare:
        manifest.write_text(json.dumps(hashes))
    else:
        assert hashes == json.loads(manifest.read_text())
    return items


def ampliar_vocabulario(original, catalogo):
    titulos = [x["nombre"] for x in json.loads(Path(catalogo).read_text())]
    nombres = sorted(
        {
            t.rsplit(":", 1)[1].strip()
            for t in titulos
            if ":" in t and len(t) > 30 and 2 <= len(t.rsplit(":", 1)[1].strip()) <= 30
        },
        key=str.casefold,
    )
    print("Subtítulos añadidos", nombres, flush=True)
    return original.rstrip(".") + ", " + ", ".join(nombres) + "." if nombres else original


def backend(cfg):
    model, qwen = cfg["modelo"], cfg["qwen"]
    import torch
    import httpx
    from api.app import crear_app
    from api.audio import transcriptor_de_stt
    from api.__main__ import prompt_con_catalogo, PROMPT_STT
    from modelos_voz import STT, leer_audio
    from orquestador.prototipo import crear_orquestador_prototipo, Calibracion

    torch.set_num_threads(1)
    assert torch.cuda.is_available()
    cat = Path("datasets/actividades/catalogo_cmapm.json")
    tts = voice()
    samples = samples_for(cfg)
    prompt = prompt_con_catalogo(PROMPT_STT, cat)
    if cfg.get("vocabulario_ampliado"):
        prompt = ampliar_vocabulario(prompt, cat)
    stt = transcriptor_de_stt(STT(model, "cuda", prompt=prompt), leer_audio)
    g = crear_orquestador_prototipo(
        Path("models/BETO"),
        cat,
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        "cuda",
        modelo_e5_local=Path("models/E5-small"),
        web=False,
        preguntar_ubicacion=True,
        reloj=lambda: date(2026, 12, 10),
    )
    calls = [0, 0]
    if qwen:
        from orquestador.qwen import ModeloQwen, RespaldoQwen
        from orquestador.interprete import InterpreteLocal

        q = ModeloQwen(dispositivo="cuda", dictado=True)
        original = q.generar

        def count(*args, **kwargs):
            calls[int(bool(kwargs.get("dictado")))] += 1
            return original(*args, **kwargs)

        q.generar = count
        g.interprete = InterpreteLocal(modelo=q)
        g.extractor.respaldo = RespaldoQwen(q)
    app = crear_app(stt, g, sintetizador=tts, servir_web=False)
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    )

    async def create():
        return (
            (await client.post("/api/sesiones")).raise_for_status().json()["sesion_id"]
        )

    async def close(sid):
        (await client.delete("/api/sesiones/" + sid)).raise_for_status()

    async def turn(sid, k, j, extra, speak):
        calls[:] = [0, 0]
        url = "/api/sesiones/" + sid
        r = (
            (
                await client.post(
                    url + "/audio",
                    content=samples[cases[k][j]],
                    headers={"x-puentevoz-revision": str(j)},
                )
            )
            .raise_for_status()
            .json()
        )
        result = r["respuesta"]
        control = None
        if extra:
            raw = await asyncio.to_thread(
                g.extractor.respaldo, "cuatro seis cero uno cero", "codigo_postal"
            )
            control = (
                json.loads(raw or "{}").get("codigo_postal") == "46010" and calls[1] > 0
            )
        t = clock()
        wav = (
            (await client.get(url + "/voz")).raise_for_status().content
            if speak
            else None
        )
        ok = (
            ("wonderland", "baroja")[j] in result["texto"].lower()
            if k == 0
            else result["motivo"] == ("pedir_ubicacion", "plazo_cerrado")[j]
        )
        if k == 2:
            ok = (
                result["motivo"] == "extraccion_ambigua"
                and result["estado"] == "espera_preferencia"
            )
        return dict(
            texto=result["texto"],
            motivo=result["motivo"],
            qwen_base=calls[0],
            qwen_lora=calls[1],
            control=control,
            ok=ok and control is not False and (not speak or wav.startswith(b"RIFF")),
            aislada=result["sesion_id"] == sid and result["revision"] == j + 1,
            tts_ms=(clock() - t) * 1000 if speak else None,
            stt=r["transcripcion"],
        )

    if cfg.get("separar_voz"):

        async def synthesize(sid):
            response = await client.get("/api/sesiones/" + sid + "/voz")
            return response.raise_for_status().content.startswith(b"RIFF")

        return create, turn, close, client.aclose, torch.cuda, synthesize
    return create, turn, close, client.aclose, torch.cuda


async def run(rank, size, barrier, cfg):
    if cfg.get("sim"):

        async def stub(*args):
            await asyncio.sleep(0)
            return "sim"

        async def fake(sid, k, j, extra, speak):
            await asyncio.sleep(0)
            return dict(
                ok=True,
                aislada=True,
                control=True if extra else None,
                qwen_base=int(k == 2),
                qwen_lora=int(extra),
            )

        create, turn, close, finish, cuda = stub, fake, stub, stub, None
    else:
        create, turn, close, finish, cuda = backend(cfg)
    lock = asyncio.Lock()

    async def session(i, k, origin, extra=False, speak=True):
        data = dict(i=i, caso=k, turnos=[])
        sid = None
        try:
            sid = await create()
            for j in range(len(cases[k])):
                start = origin if not j else clock()
                queued = clock()
                async with lock:
                    begin = clock()
                    result = await turn(sid, k, j, extra and j == 1, speak)
                    end = clock()
                data["turnos"].append(
                    dict(
                        ms=(end - start) * 1000,
                        cola_ms=(begin - queued) * 1000,
                        servicio_ms=(end - begin) * 1000,
                        **result,
                    )
                )
        except Exception as exc:
            data["error"] = repr(exc)[:300]
        finally:
            if sid is not None:
                await close(sid)
        return data

    for k in range(len(cases)):
        warm = await session(k, k, clock())
        if "error" in warm:
            raise RuntimeError(warm)
    with (Path(cfg["out"]) / f"g{size}_r{rank}.jsonl").open("w") as f:
        for scenario, n, reps in cfg["plan"]:
            if n < size:
                continue
            for rep in range(reps):

                def assignment(i):
                    k = 2 if scenario == "ambigua" else (i // 2 + i % 2 + rep) % 2
                    return session(
                        i,
                        k,
                        t,
                        scenario == "lora"
                        and (i // 2 + rep) % 2 == 0
                        and (i + rep // 2) % 2 == 0,
                        scenario != "sin_piper",
                    )

                if rank == 0:
                    print(size, scenario, n, rep + 1, "/", reps, flush=True)
                if cuda:
                    cuda.synchronize()
                    cuda.reset_peak_memory_stats()
                barrier.wait(timeout=600)
                t = clock()
                batch = await asyncio.gather(
                    *(assignment(i) for i in range(rank, n, size))
                )
                if cuda:
                    cuda.synchronize()
                print(
                    json.dumps(
                        dict(
                            escenario=scenario,
                            gpus=size,
                            replica=rank,
                            n=n,
                            rep=rep,
                            inicio=t,
                            fin=clock(),
                            vram_mib=cuda.max_memory_allocated() / 2**20
                            if cuda
                            else None,
                            sesiones=batch,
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
    for size in range(1, len(cfg["devices"]) + 1):
        print("Réplicas:", size, flush=True)
        barrier = ctx.Barrier(size)
        children = [
            ctx.Process(target=worker, args=(i, size, barrier, cfg))
            for i in range(size)
        ]
        for child in children:
            child.start()
        while any(c.is_alive() for c in children):
            if any(c.exitcode not in (0, None) for c in children):
                for child in children:
                    if child.is_alive():
                        child.terminate()
                break
            time.sleep(0.2)
        for child in children:
            child.join()
        if any(c.exitcode for c in children):
            raise SystemExit("Falló una réplica")
