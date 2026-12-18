"""Usar otros pesos de las tres cabezas sobre BETO (apertura, consulta y diagnóstico) sin tocar los del repositorio.

Los validadores aceptan `--pesos CARPETA`: la carpeta tiene los tres JSON con los mismos nombres que en
services/orchestrator/src/orquestador/. Sirve para comparar dos entrenamientos con las mismas conversaciones.
Hay que llamarlo antes de crear el orquestador (ClasificadorBETO lee los JSON al construirse).
"""
from pathlib import Path

NOMBRES = {"PESOS_APERTURA_FORMULARIO": "apertura_formulario.json",
           "PESOS_CONSULTA_FORMULARIO": "consulta_formulario.json",
           "PESOS_DIAGNOSTICO": "diagnostico_peticiones.json"}


def usar_pesos(carpeta: Path) -> None:
    import orquestador.adaptadores as adaptadores

    for constante, nombre in NOMBRES.items():
        ruta = Path(carpeta) / nombre
        if not ruta.is_file():
            raise SystemExit(f"Falta {ruta}")
        setattr(adaptadores, constante, ruta)
    print(f"Pesos de las cabezas: {carpeta}", flush=True)
