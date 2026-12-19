"""Presupuesto de referencia. Sin llamadas de red ni recursos contratados."""

import csv
import math
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / "fase6"))
from modelo import escenarios, estimar  # noqa: E402

FX = 1.0704
TARIFAS = {
    "GCP_N1_8": (0.379998 + 2 * 0.35) / FX,
    "GCP_N1_16": (0.759996 + 2 * 0.35) / FX,
    "AWS_2xG4dn": (2 * 0.526) / FX,
}
PRECIO = TARIFAS["GCP_N1_8"]
with (BASE.parent / "fase35/kaggle/resumen.csv").open() as f:
    datos = {
        (int(r["activos"]), int(r["local_pct"])): {k: float(v) for k, v in r.items()}
        for r in csv.DictReader(f)
    }
assert len(datos) == 9 and sum(r["sesiones"] for r in datos.values()) == 20160


def exportar(nombre, filas):
    with (BASE / (nombre + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=filas[0], lineterminator="\n")
        w.writeheader()
        for fila in filas:
            w.writerow(
                {k: round(x, 8) if isinstance(x, float) else x for k, x in fila.items()}
            )


def nivel(p, limite=4):
    return max(
        [
            n
            for (n, m), r in datos.items()
            if m == p
            and r["sesiones"] == r["correctas"]
            and r["p95_ms"] <= limite * 1000
        ],
        default=0,
    )


def presupuesto(usuarios, intervalo, p, limite=4, reserva=0.20, eficiencia=1):
    ritmo = usuarios / intervalo
    capacidad = nivel(p, limite) * (1 - reserva) * eficiencia
    if not capacidad:
        return None
    return math.ceil(ritmo / capacidad)


def generar():
    cargas = []
    for (n, p), r in sorted(datos.items()):
        duracion = 1200 + r["drenaje_s"]
        euros = PRECIO * duracion / 3600
        assert abs(r["correctas"] * 60 / duracion - r["correctas_min"]) < 0.01
        for fraccion in (1, 0.5, 0.25, 0.1):
            cargas.append(
                dict(
                    activos=n,
                    voz_local_pct=p,
                    tiempo_en_carga_pct=100 * fraccion,
                    segundos_con_drenaje=duracion,
                    previstas=int(r["sesiones"]),
                    correctas=int(r["correctas"]),
                    omitidas=int(r["ocupadas"]),
                    p95_s=r["p95_ms"] / 1000,
                    turnos_en_2s_pct=r["en_2s_pct"],
                    EUR_bloque_con_ocio=euros / fraccion,
                    EUR_sesion_correcta=euros / fraccion / r["correctas"],
                    EUR_1000_correctas=1000 * euros / fraccion / r["correctas"],
                )
            )
    exportar("coste_por_sesion", cargas)
    escala = []
    for u in (100, 500, 1000, 5000, 10000):
        for tiempo in (1, 5, 10):
            for p in (0, 75, 100):
                b = presupuesto(u, tiempo, p)
                ref = presupuesto(u, tiempo, 0)
                escala.append(
                    dict(
                        usuarios=u,
                        min_entre_sesiones=tiempo,
                        voz_local_pct=p,
                        demanda_min=u / tiempo,
                        referencia_sesiones_min=nivel(p),
                        instancias_2T4=b,
                        T4=2 * b,
                        EUR_h=b * PRECIO,
                        EUR_240h=b * PRECIO * 240,
                        EUR_720h=b * PRECIO * 720,
                        ahorro_vs_0_pct=100 * (ref - b) / ref,
                        EUR_evitable_10h_punta=(ref - b) * PRECIO * 10,
                        EUR_240h_con_10h_punta=(230 + 10 * b) * PRECIO,
                    )
                )
    exportar("dimensionamiento", escala)
    sensibilidad = []
    for umbral in [2, 3, 4, 8]:
        for reserva in [0, 0.2, 0.3]:
            for eficiencia in [1, 0.8]:
                for p in (0, 75, 100):
                    b = presupuesto(1000, 1, p, umbral, reserva, eficiencia)
                    sensibilidad.append(
                        dict(
                            activos=1000,
                            voz_local_pct=p,
                            limite_p95_s=umbral,
                            reserva_pct=100 * reserva,
                            eficiencia_pct=100 * eficiencia,
                            instancias_2T4=b if b else "sin referencia",
                            EUR_h=b * PRECIO if b else None,
                        )
                    )
    exportar("sensibilidad_capacidad", sensibilidad)
    comercial = []
    for d in escenarios:
        for t, tarifa in {
            **TARIFAS,
            "Fase6_L4": 1.5,
            "T4_menos25": PRECIO * 0.75,
            "T4_mas25": PRECIO * 1.25,
        }.items():
            for b in [1, 2]:
                caso = dict(d, tarifa=tarifa, bloques=b)
                x = estimar(caso)
                fijo = x["coste_equivalente"] - x["infra"]
                disponible = x["precio_equivalente"] * 0.70 - fijo
                comercial.append(
                    dict(
                        tarifa_ref=t,
                        **caso,
                        **x,
                        entidades_min_margen30=math.ceil(
                            tarifa * b * d["horas"] / disponible
                        )
                        if disponible > 0
                        else None,
                    )
                )
    exportar("negocio", comercial)
    assert all(r["en_2s_pct"] < 95 for r in datos.values())
    assert [nivel(p) for p in [0, 75, 100]] == [48, 96, 96]
    assert [presupuesto(1000, 1, p) for p in [0, 75, 100]] == [27, 14, 14]
    assert all(nivel(p, 2) == 0 for p in [0, 75, 100])
    assert all(
        abs(r["valor"] - r["saldo_entidad"] - r["precio_equivalente"]) < 1e-6
        for r in comercial
    )


if __name__ == "__main__":
    generar()
