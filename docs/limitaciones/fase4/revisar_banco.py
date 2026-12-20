"""Recuento descriptivo de anotaciones. No ejecuta modelos ni consulta webs."""

import json
from collections import Counter
from pathlib import Path

archivo = (
    Path(__file__).resolve().parents[3]
    / "datasets/formularios/formularios_evaluacion_ampliada.jsonl"
)
datos = [json.loads(linea) for linea in archivo.read_text().splitlines()]
total = Counter()
for f in datos:
    estructura = {c["id_campo"]: c for c in f["estructura_esperada"]}
    clases = {c["id_campo"]: c["tipo_dato"] for c in f["esperado"]["campos"]}
    assert (
        len(estructura)
        == len(f["estructura_esperada"])
        == len(clases)
        == len(f["esperado"]["campos"])
    )
    assert estructura.keys() == clases.keys()
    total["formularios"] += 1
    total[f["origen"]] += 1
    total["campos"] += len(clases)
    for nombre, grupo in {
        "desconocido": {"desconocido"},
        "excluido": {"dato_no_permitido"},
        "desconocido_o_excluido": {"desconocido", "dato_no_permitido"},
        "decisiones": {
            "consentimiento_privacidad",
            "aceptar_condiciones",
            "consentimiento_comercial",
        },
    }.items():
        ids = [i for i, c in clases.items() if c in grupo]
        oblig = [i for i in ids if estructura[i]["obligatorio"]]
        if nombre == "desconocido_o_excluido" and oblig:
            total[f["origen"] + "_con_bloqueo"] += 1
        total[nombre + "_formularios"] += bool(ids)
        total[nombre + "_campos"] += len(ids)
        total[nombre + "_obligatorios"] += len(oblig)
        total[nombre + "_formularios_con_obligatorios"] += bool(oblig)
print(json.dumps(total, indent=2))
