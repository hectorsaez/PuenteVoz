"""Consolida series completas sin promediar percentiles. Ejecutar desde la raíz."""

import csv
import json
import math
import sys
from pathlib import Path

base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("docs/limitaciones")


def aggregate(file):
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    conf = rows[0]["params"]
    if "pico_rss_mib" not in rows[-1]:
        raise ValueError(f"Serie incompleta: {file}")
    for level in map(int, conf["niveles"].split(",")):
        blocks = [r for r in rows if r.get("n") == level]
        assert len(blocks) == conf["repeticiones"]
        sessions = [s for r in blocks for s in r["detalle"]]
        assert len(sessions) == level * conf["rondas"] * len(blocks)
        errors = sum("error" in s for s in sessions)
        passed = sum(
            "error" not in s
            and len(s["turnos"]) == 2
            and all(t["ok"] and t["aislada"] for t in s["turnos"])
            for s in sessions
        )
        turns = [t for s in sessions for t in s["turnos"]]
        ms = sorted(t["ms"] for t in turns)
        duration = sum(r["s"] for r in blocks)
        yield dict(
            prueba=file.stem,
            clientes=level,
            sesiones=len(sessions),
            excepciones=errors,
            correctas=passed,
            turnos=len(ms),
            fallos_id_revision=sum(not t["aislada"] for t in turns),
            p50_ms=ms[math.ceil(0.50 * len(ms)) - 1] if ms else None,
            p95_ms=ms[math.ceil(0.95 * len(ms)) - 1] if ms else None,
            s_lotes=round(duration, 3),
            correctas_min=round(60 * passed / duration, 2),
            rss_fin_max_mib=max(r["rss_mib"] for r in blocks),
            pico_proceso_mib=rows[-1]["pico_rss_mib"],
        )


data = [
    row
    for name in ["texto", "sostenido", "salida", "voz", "serie", "small", "mixto"]
    if (file := base / (name + ".jsonl")).exists()
    for row in aggregate(file)
]
with (base / "resumen.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=data[0].keys())
    w.writeheader()
    w.writerows(data)
