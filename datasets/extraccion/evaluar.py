"""Mide decisiones y campos en el banco sintético de desarrollo."""

import json
import time
from collections import Counter
from datetime import date
from pathlib import Path

from extractor import Extractor


def pares(d):
    return {(grupo, k, v) for grupo in ("datos", "filtros")
            for k, v in d.get(grupo, {}).items()}


def evaluar():
    banco = json.loads((Path(__file__).parent / "benchmark_extraccion_v1.json").read_text())
    fecha = date.fromisoformat(banco["fecha_referencia"])
    extractor = Extractor()
    exactos = estados_correctos = tp = fp = fn = indebidos = 0
    estados = Counter()
    tiempos = []
    errores = []
    assert len({c["id"] for c in banco["casos"]}) == len(banco["casos"])
    for c in banco["casos"]:
        inicio = time.perf_counter()
        r = extractor.extraer(c["texto"], c["intencion"], campo_esperado=c.get("campo_esperado"),
                              contexto=c.get("contexto", ""), confianza=c.get("confianza"),
                              fecha_referencia=fecha)
        tiempos.append((time.perf_counter() - inicio) * 1000)
        p = pares(r.como_dict())
        y = pares(c)
        tp += len(p & y)
        fp += len(p - y)
        fn += len(y - p)
        estados_correctos += r.estado == c["estado"]
        correcto = p == y and r.estado == c["estado"]
        exactos += correcto
        indebidos += bool(p) and c["estado"] in {"aclaracion", "bloqueado", "no_aplica"}
        estados[r.estado] += 1
        if not correcto:
            errores.append({"id": c["id"], "estado_esperado": c["estado"], "estado_obtenido": r.estado,
                            "campos_correctos": len(p & y), "campos_erroneos": len(p - y),
                            "campos_omitidos": len(y - p)})
    n = len(banco["casos"])
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    tiempos.sort()
    metricas = {"casos": n, "casos_exactos": exactos, "tasa_exactos": exactos / n,
                "estados_correctos": estados_correctos,
                "campos_correctos": tp, "campos_erroneos": fp, "campos_omitidos": fn,
                "precision": precision, "recall": recall,
                "extracciones_indebidas": indebidos,
                "latencia_mediana_ms": tiempos[n // 2],
                "estados": dict(estados), "errores": errores}
    print(json.dumps(metricas, ensure_ascii=False, indent=2))
    return metricas


if __name__ == "__main__":
    evaluar()
