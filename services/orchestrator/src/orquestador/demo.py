"""Demostración por texto con los checkpoints reales, sin completar inscripciones."""

import argparse
import json
import logging
from pathlib import Path

from .adaptadores import Calibracion, comprobar_checkpoint_beto
from .gestor import Estado
from .prototipo import crear_orquestador_prototipo


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-beto", required=True, type=Path)
    calibracion_args = parser.add_mutually_exclusive_group(required=True)
    calibracion_args.add_argument("--resumen-benchmark", type=Path)
    calibracion_args.add_argument("--umbral-e5", type=float)
    parser.add_argument("--margen-e5", type=float)
    parser.add_argument("--catalogo", type=Path,
                        default=Path("datasets/actividades/catalogo_cmapm.json"))
    parser.add_argument("--dispositivo-beto", choices=["cpu", "cuda", "mps"], default="cpu")
    parser.add_argument("--modelo-e5-local", type=Path,
                        help="Directorio de E5 exportado; por defecto se usa models/E5-small si existe.")
    parser.add_argument("--sin-web", action="store_true",
                        help="Usa solo el catálogo municipal, sin búsqueda en internet (no necesita claves).")
    parser.add_argument("--comprobar-artefactos", action="store_true",
                        help="Comprueba archivos y etiquetas, sin cargar modelos ni consultar la web.")
    args = parser.parse_args()
    if args.resumen_benchmark is not None:
        if args.margen_e5 is not None:
            parser.error("No combines --margen-e5 con --resumen-benchmark.")
        calibracion = Calibracion.desde_benchmark(args.resumen_benchmark)
    else:
        if args.margen_e5 is None:
            parser.error("--umbral-e5 requiere también --margen-e5.")
        calibracion = Calibracion(args.umbral_e5, args.margen_e5)
    ruta_e5 = args.modelo_e5_local
    if ruta_e5 is None and Path("models/E5-small").is_dir():
        ruta_e5 = Path("models/E5-small")
    if ruta_e5 is not None:
        for fichero in ("modules.json", "config.json", "model.safetensors"):
            if not (ruta_e5 / fichero).is_file():
                parser.error(f"Falta un artefacto de E5: {ruta_e5 / fichero}")
    if args.comprobar_artefactos:
        comprobar_checkpoint_beto(args.checkpoint_beto)
        from recomendar import cargar_catalogo
        catalogo = cargar_catalogo(args.catalogo)
        print(f"Artefactos presentes: BETO (13 etiquetas), E5 umbral={calibracion.umbral} margen={calibracion.margen}, catálogo {len(catalogo)} registros. E5: {ruta_e5 or 'repositorio público'}.")
        return
    gestor = crear_orquestador_prototipo(args.checkpoint_beto, args.catalogo, calibracion,
                                        args.dispositivo_beto, modelo_e5_local=ruta_e5,
                                        web=not args.sin_web, preguntar_ubicacion=True)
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
        if respuesta.estado in (Estado.CANCELADO, Estado.ACTIVIDAD_ACEPTADA, Estado.DATOS_LISTOS,
                                 Estado.BORRADOR_INCOMPLETO):
            print(json.dumps(respuesta.como_dict(), ensure_ascii=False, indent=2))
            break


if __name__ == "__main__":
    main()
