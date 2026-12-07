"""Evalúa la pertinencia semántica con el catálogo municipal real de referencia.

La evaluación offline ignora únicamente la vigencia para estudiar el ranking;
no autoriza recomendaciones de actividades cerradas en la aplicación.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from recomendar import Recomendador, cargar_catalogo, compatible_ubicacion


BASE = Path(__file__).resolve().parent


def ranking_referencia(recomendador, peticion, filtros, top_k=3):
    puntuaciones = recomendador.puntuar(peticion)
    orden = np.argsort(-puntuaciones, kind="stable")
    tipos_vistos = set()
    resultado = []
    for i in orden:
        actividad = recomendador.actividades[int(i)]
        if not compatible_ubicacion(actividad, filtros):
            continue
        tipo = actividad["actividad_tipo_id"]
        if tipo in tipos_vistos:
            continue
        tipos_vistos.add(tipo)
        resultado.append({"tipo": tipo, "similitud": float(puntuaciones[i]), "centro": actividad.get("centro_nombre")})
        if len(resultado) == top_k:
            break
    return resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["tfidf", "e5"], default="tfidf")
    args = parser.parse_args()
    catalogo = cargar_catalogo(BASE.parent / "actividades" / "catalogo_cmapm.json")
    casos = json.loads((BASE / "peticiones_cmapm.json").read_text(encoding="utf-8"))
    recomendador = Recomendador(catalogo, backend=args.backend)
    positivos, negativos, ubicacion = [], [], []
    for caso in casos:
        filtros = caso.get("filtros", {})
        ranking = ranking_referencia(recomendador, caso["peticion"], filtros)
        if caso["esperadas"]:
            posicion = next((i + 1 for i, a in enumerate(ranking) if a["tipo"] in caso["esperadas"]), None)
            resultado = {"peticion": caso["peticion"], "esperadas": caso["esperadas"], "ranking": ranking, "posicion": posicion}
            positivos.append(resultado)
            if filtros:
                ubicacion.append(resultado)
        else:
            negativos.append({"peticion": caso["peticion"], "ranking_forzado": ranking})

    # Este control verifica el flujo real, no el ranking de referencia.
    falsas_recomendaciones = sum(bool(recomendador.recomendar(c["peticion"], c.get("filtros"))) for c in casos)
    abiertas = [a for a in catalogo if a["estado_inscripcion"] == "abierta"]
    if not abiertas:
        assert falsas_recomendaciones == 0, "Una actividad no vigente ha pasado al flujo real."

    def metricas(resultados):
        return {
            "n": len(resultados),
            "top1": sum(r["posicion"] == 1 for r in resultados) / len(resultados),
            "top3": sum(r["posicion"] is not None for r in resultados) / len(resultados),
            "mrr_top3": sum(0 if r["posicion"] is None else 1 / r["posicion"] for r in resultados) / len(resultados),
        }

    print(json.dumps({
        "backend": args.backend,
        "evaluacion": "ranking offline de referencia (no disponibilidad real)",
        "catalogo": len(catalogo),
        "metricas": metricas(positivos),
        "metricas_ubicacion": metricas(ubicacion),
        "negativos": negativos,
        "control_flujo_real": {"actividades_abiertas": len(abiertas), "casos_con_resultado": falsas_recomendaciones},
        "errores_top1": [r for r in positivos if r["posicion"] != 1],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
