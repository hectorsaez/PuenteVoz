"""Demostración por texto con los checkpoints reales, sin completar inscripciones."""

import argparse
import json
from pathlib import Path

from .adaptadores import Calibracion, ClasificadorBETO, RecomendadorE5
from .gestor import Estado, Orquestador


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-beto", required=True, type=Path)
    calibracion_args = parser.add_mutually_exclusive_group(required=True)
    calibracion_args.add_argument("--resumen-benchmark", type=Path)
    calibracion_args.add_argument("--umbral-e5", type=float)
    parser.add_argument("--margen-e5", type=float)
    parser.add_argument("--catalogo", type=Path,
                        default=Path("datasets/actividades/catalogo_cmapm.json"))
    parser.add_argument("--dispositivo-beto", choices=["cpu", "cuda", "mps"], default="cpu")
    args = parser.parse_args()
    if args.resumen_benchmark is not None:
        if args.margen_e5 is not None:
            parser.error("No combines --margen-e5 con --resumen-benchmark.")
        calibracion = Calibracion.desde_benchmark(args.resumen_benchmark)
    else:
        if args.margen_e5 is None:
            parser.error("--umbral-e5 requiere también --margen-e5.")
        calibracion = Calibracion(args.umbral_e5, args.margen_e5)
    gestor = Orquestador(ClasificadorBETO(args.checkpoint_beto, args.dispositivo_beto),
                         RecomendadorE5.desde_catalogo(args.catalogo, calibracion))
    sesion = gestor.crear_sesion()
    sesion.pregunta = "¿En qué puedo ayudarte?"
    print(sesion.pregunta)
    while True:
        try:
            texto = input("Tú: ")
        except (EOFError, KeyboardInterrupt):
            print("\nFin de la demostración.")
            break
        respuesta = gestor.procesar(sesion, texto)
        print("PuenteVoz:", respuesta.texto)
        if respuesta.estado in (Estado.CANCELADO, Estado.ACTIVIDAD_ACEPTADA):
            if respuesta.siguiente_modulo:
                # Solo el contrato de traspaso; no navega ni rellena.
                print(json.dumps(respuesta.como_dict(), ensure_ascii=False, indent=2))
            break


if __name__ == "__main__":
    main()
