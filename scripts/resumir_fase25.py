"""Verifica las tandas, agrega percentiles y calcula escenarios de demanda."""

import json
import math
from pathlib import Path
from statistics import mean
import sys
import pandas as pd
from fase25 import plan, agenda


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1] if values else None


def measure(rows):
    turns = [t for r in rows for t in r["turnos"]]
    expected = sum(r["previstos"] for r in rows)

    def good(t):
        return t["ok"] and t["aislada"]

    correct = sum(
        len(r["turnos"]) == r["previstos"]
        and all(good(t) for t in r["turnos"])
        and "error" not in r
        for r in rows
    )
    return dict(
        sesiones=len(rows),
        correctas=correct,
        errores=sum("error" in r for r in rows),
        turnos_previstos=expected,
        perdidos=expected - len(turns),
        fallos_id=sum(not t["aislada"] for t in turns),
        llamadas_qwen=sum(t["qwen"] for t in turns),
        p95_ms=p95([t["ms"] for t in turns]),
        cola_ia_p95_ms=p95([t["cola_ia_ms"] for t in turns]),
        cola_voz_p95_ms=p95([t["cola_voz_ms"] for t in turns]),
        plazo_pct=100 * sum(good(t) and t["ms"] <= 2000 for t in turns) / expected,
        **{
            f"plazo_{label}_pct": 100
            * sum(
                good(t) and t["ms"] <= 2000
                for r in rows
                if (r["caso"] == 2) == v
                for t in r["turnos"]
            )
            / den
            if (den := sum(r["previstos"] for r in rows if (r["caso"] == 2) == v))
            else None
            for label, v in [("simple", False), ("ambiguo", True)]
        },
    )


def summarize(out):
    cfg = json.loads((out / "config.json").read_text())
    summary, minutes, projections, missing = [], [], [], []
    for size in range(1, len(cfg["devices"]) + 1):
        groups = {}
        ends = {}
        for rank in range(size):
            f = out / f"g{size}_r{rank}.jsonl"
            if not f.exists():
                continue
            for line in f.read_text().splitlines():
                try:
                    x = json.loads(line)
                except json.JSONDecodeError:
                    continue
                key = (x.get("lote", x["tipo"]), x["modo"], x["n"], x["rep"])
                assert x["gpu"] == size and x["replica"] == rank
                if x["tipo"] == "fin":
                    ends.setdefault(key, []).append(x)
                else:
                    groups.setdefault(key, []).append(x)
        for kind, mode, n in dict.fromkeys(k[:3] for k in plan(cfg, size)):
            steady = kind == "sostenida"
            batches = [k for k in plan(cfg, size) if k[:3] == (kind, mode, n)]
            rows = []
            duration = 0
            mem = []
            for key in batches:
                data = groups.get(key, [])
                complete = ends.get(key, [])
                expected = sorted(
                    (m, i, k) for m, i, k, _, _ in agenda(cfg, n, key[3], steady)
                )
                actual = sorted((r["minuto"], r["i"], r["caso"]) for r in data)
                if actual != expected or sorted(r["replica"] for r in complete) != list(
                    range(size)
                ):
                    missing.append([size, *key])
                    continue
                rows.extend(data)
                duration += max(r["fin"] for r in complete) - min(
                    r["inicio"] for r in complete
                )
                mem.extend(r["vram_mib"] for r in complete if r["vram_mib"] is not None)
            if not rows:
                continue
            a = measure(rows)
            full = len(rows) == n * len(batches) * (cfg["minutos"] if steady else 1)
            summary.append(
                dict(
                    tipo=kind,
                    modo=mode,
                    gpu=size,
                    usuarios=n,
                    completo=full,
                    **a,
                    segundos=duration,
                    correctas_min=a["correctas"] * 60 / duration,
                    pico_torch_mib=max(mem, default=None),
                )
            )
            if steady:
                for minute in range(cfg["minutos"]):
                    minutes.append(
                        dict(
                            modo=mode,
                            minuto=minute + 1,
                            **measure([r for r in rows if r["minuto"] == minute]),
                        )
                    )
                if (
                    not cfg.get("sim")
                    and not (a["errores"] or a["perdidos"] or a["fallos_id"])
                    and full
                    and a["correctas"] == len(rows)
                ):
                    for fraction in (0, 0.10, 0.25):
                        parts = []
                        for case in (0, 1, 2):
                            sub = [r for r in rows if r["caso"] == case]
                            parts.append(
                                [
                                    mean(
                                        sum(t[field] for t in r["turnos"]) for r in sub
                                    )
                                    / 1000
                                    for field in ("ia_ms", "voz_ms")
                                ]
                            )
                        front, tts = [
                            (1 - fraction) * (u + v) / 2 + fraction * w
                            for u, v, w in zip(*parts)
                        ]
                        work = front + tts if mode == "serie" else max(front, tts)
                        for interval in [1, 5, 10]:
                            projections.append(
                                dict(
                                    modo=mode,
                                    usuarios=1000,
                                    minutos_entre_sesiones=interval,
                                    fraccion_ambigua=fraction,
                                    segundos_ia=front,
                                    segundos_voz=tts,
                                    replicas_estimadas=math.ceil(
                                        1000 * work / (60 * interval * 0.70)
                                    ),
                                )
                            )
    (out / "incompletos.json").write_text(json.dumps(missing))
    for file, items in [
        ("resumen", summary),
        ("minutos", minutes),
        ("escenarios_1000", projections),
    ]:
        if items:
            pd.DataFrame(items).to_csv(out / (file + ".csv"), index=False)
    return summary, missing


if __name__ == "__main__":
    data, errors = summarize(Path(sys.argv[1]))
    print(len(data), "grupos,", len(errors), "lotes incompletos")
