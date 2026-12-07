"""Evalúa ranking y restricciones sin utilizar datos personales."""

import argparse
import json
from pathlib import Path

from recomendar import Recomendador, cargar_catalogo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["tfidf", "e5"], default="tfidf")
    args = parser.parse_args()
    base = Path(__file__).parent
    recomendador = Recomendador(cargar_catalogo(base / "catalogo_pruebas.json"), args.backend)
    casos = json.loads((base / "peticiones_prueba.json").read_text(encoding="utf-8"))

    posiciones = []
    resultados = []
    for caso in casos:
        candidatos = recomendador.recomendar(
            caso["peticion"], filtros=caso.get("filtros"), top_k=3, permitir_pruebas=True
        )
        ids = [c["actividad"]["id"] for c in candidatos]
        posicion = next((i + 1 for i, id_ in enumerate(ids) if id_ in caso["esperadas"]), None)
        posiciones.append(posicion)
        resultados.append({"peticion": caso["peticion"], "esperadas": caso["esperadas"], "top3": ids, "posicion": posicion})

    # Los datos sintéticos, la inscripción cerrada y las fuentes de estado
    # desconocido no deben pasar al flujo real, aunque la similitud sea alta.
    assert not recomendador.recomendar("informática")
    ids_candidatos = {
        c["actividad"]["id"] for c in recomendador.recomendar("curso ordenador yoga gratuito", top_k=20, permitir_pruebas=True)
    }
    assert "informatica_cerrada" not in ids_candidatos
    assert "yoga_no_verificado" not in ids_candidatos
    gratis = recomendador.recomendar("natación", {"precio_maximo": 0}, top_k=20, permitir_pruebas=True)
    assert all(c["actividad"]["precio_euros"] == 0 for c in gratis)
    alternativas = recomendador.recomendar("pintura", excluidas={"pintura"}, top_k=20, permitir_pruebas=True)
    assert all(c["actividad"]["id"] != "pintura" for c in alternativas)
    assert not recomendador.recomendar("pintura", top_k=1, umbral=2, permitir_pruebas=True)

    resumen = {
        "backend": args.backend,
        "tipo": "prueba_sintetica_preliminar",
        "peticiones": len(casos),
        "top1": sum(p == 1 for p in posiciones) / len(casos),
        "top3": sum(p is not None for p in posiciones) / len(casos),
        "mrr_top3": sum(0 if p is None else 1 / p for p in posiciones) / len(casos),
        "restricciones": "OK",
        "resultados": resultados,
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
