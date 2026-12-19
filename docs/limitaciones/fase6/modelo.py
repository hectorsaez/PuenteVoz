"""Escenarios mensuales ilustrativos por entidad. No predicen capacidad."""

from pathlib import Path
import csv
import json
import math

BASE = Path(__file__).parent
comun = dict(
    tarifa=1.50,
    bloques=1,
    otros=30,
    variable=0.01,
    tecnico=35,
    integracion=20,
    meses=12,
    alta=900,
    cuota=249,
    uso=0.05,
    minutos=8,
    hora=24,
    conversaciones_por_intento=1.25,
)
escenarios = [
    dict(
        nombre="Piloto",
        volumen=1000,
        entidades=1,
        horas=80,
        soporte=2,
        exito=70,
        evitados=5,
        **comun,
    ),
    dict(
        nombre="Compartido",
        volumen=5000,
        entidades=5,
        horas=240,
        soporte=4,
        exito=85,
        evitados=10,
        **comun,
    ),
    dict(
        nombre="Red",
        volumen=15000,
        entidades=10,
        horas=720,
        soporte=8,
        exito=90,
        evitados=12,
        **comun,
    ),
]


def estimar(d):
    n = d["volumen"]
    intentos = n / d["conversaciones_por_intento"]
    buenos = intentos * d["exito"] / 100
    infra = d["horas"] * d["bloques"] * d["tarifa"] / d["entidades"]
    operacion = infra + d["otros"] + n * d["variable"] + d["soporte"] * d["tecnico"]
    coste = operacion + d["integracion"] * d["tecnico"] / d["meses"]
    factura = d["cuota"] + d["uso"] * intentos
    precio = factura + d["alta"] / d["meses"]
    horas = intentos * d["evitados"] / 100 * d["minutos"] / 60
    valor = horas * d["hora"]
    return dict(
        intentos=intentos,
        borradores_validos=buenos,
        infra=infra,
        operacion=operacion,
        coste_equivalente=coste,
        coste_conversacion=coste / n,
        coste_borrador=coste / buenos,
        factura_recurrente=factura,
        precio_equivalente=precio,
        contribucion=precio - coste,
        margen_pct=100 * (precio - coste) / precio,
        horas_liberadas=horas,
        valor=valor,
        saldo_entidad=valor - precio,
        contactos_minimos=math.ceil(precio * 60 / (d["hora"] * d["minutos"])),
        precio_minimo_margen30=coste / 0.70,
        media_sesiones_min_bloque=n * d["entidades"] / (d["horas"] * 60 * d["bloques"]),
    )


def exportar():
    rows = [
        dict(**d, **{k: round(v, 5) for k, v in estimar(d).items()}) for d in escenarios
    ]
    with (BASE / "escenarios.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    template = (BASE / "plantilla.html").read_text()
    (BASE / "PuenteVoz_Fase6.html").write_text(
        template.replace("/*ESCENARIOS*/[]", json.dumps(escenarios, ensure_ascii=False))
    )


if __name__ == "__main__":
    exportar()
