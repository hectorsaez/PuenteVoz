"""Verifica los agregados publicados y vincula los 52 errores visibles a sus anotaciones."""

import json
import csv
import io
from collections import Counter
from pathlib import Path
import pandas as pd

base = Path(__file__).resolve().parent
repo = base.parents[2]
cells = json.loads(
    (repo / "notebooks/PuenteVoz_benchmark_formularios.ipynb").read_text()
)["cells"]
s = "".join(cells[8]["outputs"][0]["text"])
m = json.loads(s[s.index('{\n  "modelo"') :])["metricas"]
forms = list(
    map(
        json.loads,
        (repo / "datasets/formularios/formularios_evaluacion_ampliada.jsonl")
        .read_text()
        .splitlines(),
    )
)
fields = []
for f in forms:
    html = {c["id_campo"]: c for c in f["estructura_esperada"]}
    for c in f["esperado"]["campos"]:
        h = html[c["id_campo"]]
        fields.append(
            dict(
                formulario=f["id"],
                id_campo=c["id_campo"],
                campo=h["etiqueta_web"],
                real=c["tipo_dato"],
                obligatorio=h["obligatorio"],
            )
        )
tot = Counter(x["real"] for x in fields)
assert len(forms) == m["formularios"] == 100 and len(fields) == 861
assert tot == {k: v["total"] for k, v in m["por_etiqueta"].items()}
rows = sorted(
    [
        dict(
            categoria=k,
            campos=v["total"],
            aciertos=v["correctos"],
            errores=v["total"] - v["correctos"],
        )
        for k, v in m["por_etiqueta"].items()
    ],
    key=lambda x: -x["errores"],
)
assert sum(x["aciertos"] for x in rows) == 791 and m["formularios_exactos"] == 0.54
tabla = pd.read_html(
    io.StringIO("".join(cells[14]["outputs"][-1]["data"]["text/html"]))
)[0]
assert len(tabla) == 52 and tabla.iloc[:, 0].is_unique
review = []
for i, form, grupo, label, real, pred in tabla.itertuples(index=False, name=None):
    f = fields[i]
    assert (form, real) == (f["formulario"], f["real"]) and real != pred
    assert f["campo"].startswith(label.split("...")[0].rstrip())
    review.append(dict(**f, predicho=pred))
for name, data in [("categorias", rows), ("revision", review)]:
    with (base / (name + ".csv")).open("w", newline="") as out:
        w = csv.DictWriter(out, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
print(
    Counter(x["real"] for x in review),
    sum(x["obligatorio"] for x in review),
    len({x["formulario"] for x in review}),
)
print(Counter(c["obligatorio"] for c in fields))
print(Counter(c["formulario"] for c in review if c["obligatorio"]))
# Acotar errores sin adivinar posiciones no conservadas por Colab.
groups = {f["id"]: f["grupo"] for f in forms}
by_group = json.loads(s[s.index('{\n  "modelo"') :])["metricas_por_grupo"]
limits = []
for group, metrics in by_group.items():
    for cat, v in metrics["por_etiqueta"].items():
        errs = v["total"] - v["correctos"]
        if not errs:
            continue

        def matches(x):
            return groups[x["formulario"]] == group and x["real"] == cat

        pool = [x for x in fields if matches(x)]
        known = [x for x in review if matches(x)]
        assert len(pool) == v["total"] and len(known) <= errs
        req = sum(x["obligatorio"] for x in pool)
        k = sum(x["obligatorio"] for x in known)
        lo = max(k, errs - (len(pool) - req))
        hi = min(req, k + errs - len(known))
        assert lo <= hi
        limits.append(
            dict(
                grupo=group,
                categoria=cat,
                total=len(pool),
                obligatorios=req,
                errores=errs,
                localizados=len(known),
                min_obligatorios=lo,
                max_obligatorios=hi,
            )
        )
with (base / "limites.csv").open("w", newline="") as out:
    w = csv.DictWriter(out, fieldnames=limits[0], lineterminator="\n")
    w.writeheader()
    w.writerows(limits)
print(
    {
        k: sum(r[k] for r in limits)
        for k in ("errores", "localizados", "min_obligatorios", "max_obligatorios")
    }
)
