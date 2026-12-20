"""Contrasta resultados de la calculadora JS con los del modelo Python."""

import json
import subprocess
from modelo import BASE, estimar, escenarios

js = (
    (BASE / "PuenteVoz_Fase6.html")
    .read_text()
    .split("<script>")[1]
    .split("</script>")[0]
)
pruebas = [
    *escenarios,
    dict(escenarios[1], entidades=1),
    dict(escenarios[1], soporte=6),
    dict(escenarios[1], evitados=4),
    dict(escenarios[1], tarifa=1.58),
    dict(escenarios[1], bloques=2),
]
salida = subprocess.check_output(
    [
        "node",
        "-e",
        js.split("el('inputs').oninput")[0]
        + "console.log(JSON.stringify("
        + json.dumps(pruebas)
        + ".map(calc)))",
    ],
    text=True,
)
for d, j in zip(pruebas, json.loads(salida), strict=True):
    p = estimar(d)
    for k, col in dict(
        cost="coste_equivalente",
        price="precio_equivalente",
        margin="margen_pct",
        threshold="contactos_minimos",
        freed="horas_liberadas",
        value="valor",
        infra="infra",
        b="borradores_validos",
    ).items():
        assert abs(j[k] - p[col]) < 1e-8
    print(
        d["nombre"],
        round(j["cost"], 2),
        round(j["margin"], 2),
        round(j["value"] - j["price"], 2),
    )
