"""Desglosa la batería --particion todas sin conservar texto ni identificadores."""

import collections
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert len(rows) == 1000 and len({r["id"] for r in rows}) == 1000
results = {}
for group, cases in [("desarrollo", rows[:800]), ("reserva", rows[800:])]:
    assert all(
        (int(c["id"].split("-")[0]) < 32) == (group == "desarrollo") for c in cases
    )
    results[group] = {
        "total": len(cases),
        "funcionales": sum(c["primer_fallo"] is None for c in cases),
        "pasos": sum(len(c["pasos"]) for c in cases),
        "primer_fallo": collections.Counter(
            c["primer_fallo"] for c in cases if c["primer_fallo"]
        ),
        "confirmaciones": collections.Counter(
            f"{c['familia']} / {p['estado']} / {p['motivo']}"
            for c in cases
            for p in c["pasos"]
            if p["objetivo"] == "confirma_dato"
        ),
    }
print(json.dumps(results, ensure_ascii=False, indent=2))
