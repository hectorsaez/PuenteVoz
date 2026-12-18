"""Prueba el adaptador de compra de entradas contra la web REAL de museos sin apartar ni comprar nada.

    uv run --no-sync --group inscripcion python scripts/probar_museos_real.py [--c 12] [--dia dd/mm/aaaa] [--entradas 1]

Hace lo mismo que una persona hasta ver las horas (paso 2): cierra el aviso de cookies con «Denegar», pasa a
castellano, elige el día en el calendario y el número de entradas, y pulsa «Siguiente». Ahí se para: NO toca
ninguna hora, porque en la web real tocar una hora ya aparta plazas (prerreserva). No escribe datos personales.
Imprime los tipos de entrada, los días y las horas con sus plazas libres que ha leído.
"""
import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/intent/src"))

from resolver_pagina.inscripcion import ORIGEN_MUSEOS, NavegadorMunicipal  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--c", type=int, default=12, help="página de compra (tickets.php?c=N); 12 = Semana Santa Marinera")
    p.add_argument("--dia", default=None, help="dd/mm/aaaa (por defecto, mañana)")
    p.add_argument("--entradas", type=int, default=1)
    args = p.parse_args()
    dia = datetime.strptime(args.dia, "%d/%m/%Y").date() if args.dia else date.today() + timedelta(days=1)
    navegador = NavegadorMunicipal(museos_real=True, espera=20)
    try:
        sesion = navegador.abrir_entradas(f"{ORIGEN_MUSEOS}/apps/tickets/tickets.php?c={args.c}", "prueba")
        print("Abrir:", sesion.estado.fase)
        if sesion.info is None:
            return 1
        for t in sesion.info["tipos"]:
            print(f"  tipo {t['id']}: {t['nombre']} {t['detalle']} {t['nota'] or ''} — {t['precio']:.2f} €, "
                  f"de {t['minimo']} a {t['maximo']}")
        print("  días:", sesion.info["fechas"] or "cualquiera desde hoy")
        tipo = sesion.info["tipos"][0]["id"]
        estado = sesion.elegir({tipo: args.entradas}, dia)
        print(f"Paso 1 → 2 ({args.entradas} {tipo}, {dia:%d/%m/%Y}):", estado.fase, *estado.errores)
        for hora, libres in estado.libres:
            print(f"  {hora}: {libres} plazas")
        print("Parado antes de tocar ninguna hora: no se ha apartado ni comprado nada.")
        sesion.cerrar()
        return 0 if estado.fase == "franjas" else 1
    finally:
        navegador.cerrar()


if __name__ == "__main__":
    sys.exit(main())
