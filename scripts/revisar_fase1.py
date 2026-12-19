"""Revisión de la tanda del 19 de diciembre. Uso: python scripts/revisar_fase1.py ZIP DESTINO."""

import csv
import json
import statistics as st
import sys
import zipfile
from bisect import bisect_left
from pathlib import Path
import matplotlib.pyplot as plt

out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
z = zipfile.ZipFile(sys.argv[1])
assert z.testzip() is None
(prefix,) = [
    p[: -len("estado.csv")]
    for p in z.namelist()
    if Path(p).name == "estado.csv" and "__MACOSX" not in p
]


def table(file):
    return list(csv.DictReader(z.read(prefix + file + ".csv").decode().splitlines()))


def read(file):
    return [json.loads(x) for x in z.read(prefix + file + ".jsonl").splitlines()]


def save(name, rows):
    with (out / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


assert len(table("estado")) == 10 and all(r["estado"] == "OK" for r in table("estado"))
for c in table("componentes"):
    (d,) = [x for x in read(c["prueba"]) if x["fase"] == c["fase"]]
    assert (
        len(d["ms"]) == 20
        and sorted(d["ms"])[9] == float(c["p50_ms"])
        and sorted(d["ms"])[18] == float(c["p95_ms"])
    )
rows = []
details = []
for item in table("integracion"):
    name = item["prueba"]
    gpu = read(name + "_gpu")
    times = [s["t"] for s in gpu]
    assert all(a["t"] < b["t"] and a["mj"] <= b["mj"] for a, b in zip(gpu, gpu[1:]))

    def joules(t):
        i = bisect_left(times, t)
        assert 0 < i < len(times)
        a, b = gpu[i - 1 : i + 1]
        return (a["mj"] + (b["mj"] - a["mj"]) * (t - a["t"]) / (b["t"] - a["t"])) / 1000

    data = read(name)
    sessions = [s for s in data if "rep" in s]
    assert len(sessions) == 6
    turns = []
    energies = []
    for s in sessions:
        stop = s["fin_unix"]
        start = stop - s["s"]
        (original,) = [
            x
            for x in table("sesiones")
            if x["prueba"] == name and int(x["rep"]) == s["rep"]
        ]
        e = joules(stop) - joules(start)
        energies.append(e)
        (scenario,) = s["detalle"]
        assert len(scenario["turnos"]) == 2 and all(
            t["ok"] and t["aislada"] for t in scenario["turnos"]
        )
        turns.extend(scenario["turnos"])
        details.append(
            dict(
                prueba=name,
                rep=s["rep"],
                caso=scenario["caso"],
                segundos=s["s"],
                cobertura_original_pct=round(
                    100 * float(original["ventana_s"]) / s["s"], 2
                ),
                J_original=original["energia_GPU_J"],
                J_interpolada=round(e, 3),
                texto=scenario["turnos"][0]["stt"],
            )
        )
    first = sessions[0]["fin_unix"] - sessions[0]["s"]
    last = sessions[-1]["fin_unix"]
    idle = [r for r in gpu if first - 4 <= r["t"] < first]
    active = [r for r in gpu if first <= r["t"] <= last]
    assert max(r["pid_mib"] for r in active) == float(item["VRAM_PID_MiB"])
    rows.append(
        dict(
            prueba=name,
            turnos=len(turns),
            mediana_ms=round(st.median(x["ms"] for x in turns), 2),
            max_ms=max(x["ms"] for x in turns),
            previa_media_ms=round(st.mean(x["ms"] - x["voz_ms"] for x in turns), 2),
            voz_media_ms=round(st.mean(x["voz_ms"] for x in turns), 2),
            cpu_nucleos=round(
                sum(x["cpu_s"] for x in sessions) / sum(x["s"] for x in sessions), 2
            ),
            gpu_pct_muestras=round(st.mean(x["gpu_pct"] for x in active), 1),
            vram_reposo_mib=st.median(r["pid_mib"] for r in idle),
            vram_activa_mib=max(r["pid_mib"] for r in active),
            J_mediana_original=round(float(item["GPU_J_mediana"]), 2),
            J_mediana_interpolada=round(st.median(energies), 2),
            W_reposo=round((joules(first) - joules(first - 4)) / 4, 2),
            qwen=sum(
                v
                for x in sessions
                for k, v in x["llamadas"].items()
                if k.startswith("Qwen")
            ),
        )
    )
save("revision.csv", rows)
save("energia_sesiones.csv", details)
fig, axes = plt.subplots(
    1, 2, figsize=(12, 4.7), gridspec_kw={"width_ratios": [1.45, 1]}
)
labels = ["Small", "Small + Qwen", "Turbo + Qwen"]
for ax in axes:
    ax.spines[:].set_visible(False)
    ax.set_yticks(range(3), labels if ax == axes[0] else [""] * 3)
    ax.tick_params(length=0, pad=8)
    ax.set_ylim(2.6, -0.6)
    ax.set_xticks([])
for i, r in enumerate(rows):
    a, b, v = r["previa_media_ms"], r["voz_media_ms"], r["vram_activa_mib"]
    axes[0].barh(
        i,
        a,
        color="#244990",
        height=0.57,
        label="Hasta recibir el texto" if not i else None,
    )
    axes[0].barh(
        i,
        b,
        left=a,
        color="#08776b",
        height=0.57,
        label="Solicitud del audio" if not i else None,
    )
    for x, k in [(a / 2, a), (a + b / 2, b)]:
        axes[0].text(
            x, i, f"{k:.0f}", color="white", ha="center", va="center", weight="bold"
        )
    axes[1].barh(i, v, color="#244990", height=0.57)
    axes[1].text(
        v - 100, i, str(int(v)), ha="right", va="center", color="white", weight="bold"
    )
axes[0].set_title("Tiempo medio por turno (ms)", loc="left", weight="bold")
axes[1].set_title("Pico de VRAM por proceso (MiB)", loc="left", weight="bold")
axes[0].legend(loc="upper left", bbox_to_anchor=(0, 0.03), ncol=2, frameon=False)
fig.subplots_adjust(left=0.15, right=0.98, top=0.75, bottom=0.23, wspace=0.12)
fig.text(
    0.03,
    0.89,
    "La solicitud de voz ocupa más de la mitad del tiempo de respuesta",
    fontsize=17,
    weight="bold",
    color="#152d50",
)
fig.text(
    0.03,
    0.04,
    "Kaggle  ·  1 Tesla T4  ·  12 turnos por configuración  ·  Dos guiones sintéticos  ·  Qwen cargado en dos variantes, sin llamadas durante los turnos.",
    fontsize=9,
)
fig.savefig(out / "tiempo_memoria.png", dpi=180)
