"""Arranca el clon de pruebas de la venta de entradas de museos (solo en este equipo).

    uv run --no-sync python scripts/clon_museos.py [--puerto 8765]

Abre http://127.0.0.1:8765/apps/tickets/index.php. Solo el Museo de la Semana Santa Marinera tiene la
compra completa, que termina en el PDF «Versión para imprimir». Con --precio 2 la entrada cuesta dinero y,
tras los datos personales, se llega a la pasarela de pago simulada, donde PuenteVoz se detiene. No sale nada a internet y las compras
se pierden al cerrar (Ctrl+C).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/intent/src"))

from resolver_pagina.clon_museos import crear_servidor  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--puerto", type=int, default=8765)
    p.add_argument("--precio", type=float, default=None,
                   help="precio de prueba por entrada (la real es gratis): tras los datos lleva a la pasarela de pago")
    args = p.parse_args()
    servidor = crear_servidor(args.puerto, precio=args.precio)
    print(f"Clon de museos (pruebas): http://127.0.0.1:{args.puerto}/apps/tickets/index.php", flush=True)
    print("Compra completa: Museo de la Semana Santa Marinera. Ctrl+C para parar.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
