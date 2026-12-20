"""Comprobar el calendario contra los registros y conservar los fallos en el denominador."""

import csv
import json
import math
import sys
from pathlib import Path
from fase35 import agenda, local, plan


def p95(values):
    return (
        round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 2) if values else None
    )


def measure(rows):
    expected = sum(r["previstos"] for r in rows)
    turns = [t for r in rows for t in r["turnos"]]
    valid = [
        t
        for r in rows
        if not r.get("error")
        for t in r["turnos"]
        if t["ok"] and t["aislada"]
    ]
    complete = sum(
        not r.get("error")
        and len(r["turnos"]) == r["previstos"]
        and all(t["ok"] and t["aislada"] for t in r["turnos"])
        for r in rows
    )
    return dict(
        sesiones=len(rows),
        correctas=complete,
        ocupadas=sum(r.get("error") == "usuario_ocupado" for r in rows),
        rechazadas=sum(r.get("error") == "limite_admision" for r in rows),
        excepciones=sum(
            r.get("error") not in (None, "usuario_ocupado", "limite_admision")
            for r in rows
        ),
        previstos=expected,
        perdidos=expected - len(turns),
        fallos_id=sum(not t["aislada"] for t in turns),
        llamadas_qwen=sum(t["qwen"] for t in turns),
        p95_ms=p95([t["ms"] for t in turns]),
        cola_ia_p95_ms=p95([t["cola_ia_ms"] for t in turns]),
        en_2s_pct=round(100 * sum(t["ms"] <= 2000 for t in valid) / expected, 3)
        if expected
        else None,
    )


def summarize(cfg):
    out = Path(cfg["out"])
    size = len(cfg["devices"])
    records = {}
    ends = {}
    for rank in range(size):
        with (out / f"g{size}_r{rank}.jsonl").open() as f:
            for line in f:
                r = json.loads(line)
                assert r["replica"] == rank
                k = (r["n"], r["modo"])
                if r["tipo"] == "fin":
                    assert (*k, rank) not in ends
                    ends[(*k, rank)] = r
                else:
                    idx = (*k, r["minuto"], r["i"])
                    assert idx not in records and r["i"] % size == rank
                    records[idx] = r
    tables = {"resumen": [], "desglose": [], "minutos": []}
    for _, pct, n, rep in plan(cfg, size):
        rows = []
        for minute, i, k, _, _ in agenda(cfg, n, rep, True):
            r = records.pop((n, pct, minute, i))
            assert r["caso"] == k and r["previstos"] == (1 if k == 2 else 2)
            assert (r["ruta"] == "texto") == local(i, n, rep, pct, size)
            rows.append(r)
        assert sum(r["ruta"] == "texto" for r in rows) == len(rows) * pct // 100
        limits = [ends.pop((n, pct, j)) for j in range(size)]
        duration = max(r["fin"] - r["inicio"] for r in limits)
        tag = dict(activos=n, local_pct=pct)
        stats = measure(rows)
        tables["resumen"].append(
            dict(
                **tag,
                **stats,
                correctas_min=round(60 * stats["correctas"] / duration, 2),
                drenaje_s=round(
                    max(0, duration - cfg["minutos"] * cfg.get("periodo", 60)), 2
                ),
                max_rss_mib_por_proceso=round(max(r["rss_mib"] for r in rows), 1),
                max_vram_torch_mib_por_gpu=round(
                    max(r["vram_mib"] or 0 for r in limits), 1
                ),
            )
        )
        for route in ["texto", "etapas"]:
            for amb in [False, True]:
                group = [
                    r for r in rows if r["ruta"] == route and (r["caso"] == 2) == amb
                ]
                if group:
                    tables["desglose"].append(
                        dict(
                            **tag,
                            hasta="texto" if route == "texto" else "WAV",
                            ambigua=amb,
                            **measure(group),
                        )
                    )
        for minute in range(cfg["minutos"]):
            group = [r for r in rows if r["minuto"] == minute]
            tables["minutos"].append(dict(**tag, minuto=minute + 1, **measure(group)))
    assert not records and not ends
    for name, rows in tables.items():
        with (out / (name + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    summarize(json.loads(Path(sys.argv[1]).read_text()))
