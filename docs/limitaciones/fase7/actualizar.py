"""Actualiza las cifras incrustadas sin depender de un servidor web."""

import csv
import json
from pathlib import Path

base = Path(__file__).resolve().parent


def leer(nombre):
    with (base.parent / nombre).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


pruebas = sorted(
    [
        int(r["activos"]),
        1,
        int(r["local_pct"]),
        int(r["correctas"]),
        int(r["sesiones"]),
        [float(r["p95_ms"]) / 1000, float(r["en_2s_pct"])],
    ]
    for r in leer("fase35/kaggle/resumen.csv")
)
flota = sorted(
    [
        int(r["usuarios"]),
        int(r["min_entre_sesiones"]),
        int(r["voz_local_pct"]),
        int(r["instancias_2T4"]),
        float(r["EUR_h"]),
        None,
    ]
    for r in leer("fase65/dimensionamiento.csv")
)
assert len(pruebas) == 9 and len(flota) == 45
for tabla in (pruebas, flota):
    assert len({tuple(x[:3]) for x in tabla}) == len(tabla)
    for i in range(0, len(tabla), 3):
        assert [x[2] for x in tabla[i : i + 3]] == [0, 75, 100]
        assert tabla[i][:2] == tabla[i + 2][:2]

origen = base.parent / "fase1/energia/kaggle"
perfiles = []
for limite in (0, 6144, 4096, 3072):
    r = json.loads((origen / f"perfil_{limite}.json").read_text())
    assert r["limite_torch_MiB"] == limite and r["gpu"] == "Tesla T4"
    perfil = dict(
        limite=limite // 1024,
        ram=r["pico_RSS_MiB"],
        vram=r["pico_GPU_total_MiB"],
        reservado=r["pico_torch_reservado_MiB"],
        bloques=[],
    )
    if limite == 3072:
        assert (
            r["estado"] == "error"
            and "torch.OutOfMemoryError" in (origen / "error_3072.txt").read_text()
        )
    else:
        assert r["estado"] == "completo"
        perfil["reposo"] = r["reposo"]["gpu_W"]
        for nombre, cantidad in [("habituales", 12), ("ambiguas", 5)]:
            b = r[nombre]
            assert b["sesiones"] == cantidad and b["metodo"] == "contador"
            assert abs(b["gpu_J"] / cantidad - b["gpu_J_sesion"]) < 1e-6
            perfil["bloques"].append(
                dict(j=b["gpu_J_sesion"], w=b["gpu_W"], ms=b["mediana_ms"])
            )
    perfiles.append(perfil)

ruta = base / "simulador.html"
inicio, resto = ruta.read_text().split("const data=")
_, fin = resto.split(";\n", 1)
ruta.write_text(
    inicio + "const data=" + json.dumps([pruebas, flota, perfiles]) + ";\n" + fin
)
