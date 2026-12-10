"""Entrena el diagnóstico sobre BETO congelado; el CSV solo se usa offline."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from entrenar_consulta_formulario import representaciones
from orquestador.adaptadores import comprobar_checkpoint_beto


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("models/BETO"))
    parser.add_argument("--salida", type=Path, default=Path(
        "services/orchestrator/src/orquestador/diagnostico_peticiones.json"))
    args = parser.parse_args()
    torch.set_num_threads(3)
    checkpoint = comprobar_checkpoint_beto(args.checkpoint)
    modelo = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True).eval()
    tokenizador = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    ruta = Path(__file__).with_name("diagnostico_peticiones.csv")
    with ruta.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    assert len({r["texto"].casefold() for r in filas}) == len(filas)
    contextos = (
        "¿En qué puedo ayudarte?",
        "¿Qué actividad, centro u horario te interesaría?",
        "¿Confirmas que abra el formulario? Puede iniciar una reserva temporal. "
        "No se enviará ninguna solicitud. Responde sí o no.",
    )
    pares = [(c, r["texto"]) for r in filas for c in contextos]
    grupos = np.repeat([r["particion"] for r in filas], len(contextos))
    y = np.repeat([r["etiqueta"] for r in filas], len(contextos))
    x = representaciones(modelo, tokenizador, pares)
    train = grupos == "entrenamiento"
    head = LogisticRegression(C=.25, class_weight="balanced", max_iter=500, random_state=202)
    head.fit(x[train], y[train])
    proba = head.predict_proba(x)
    pred = np.full(y.shape, "normal", dtype=y.dtype)
    umbrales = {}
    for j, nombre in enumerate(head.classes_):
        if nombre == "normal":
            continue
        p = proba[:, j]
        incorrectas = p[(grupos == "validacion") & (y != nombre)]
        umbral = max(.65, float(np.max(incorrectas)) + .015)
        if umbral >= 1:
            raise ValueError(f"No se pudo calibrar: {nombre}")
        umbrales[nombre] = umbral
        pred[(p >= umbral) & (proba.argmax(axis=1) == j)] = nombre
    metricas = {}
    for grupo in ("validacion", "prueba"):
        idx = grupos == grupo
        metricas[grupo] = {}
        for nombre in head.classes_:
            esperado = idx & (y == nombre)
            metricas[grupo][nombre] = {"correctos": int((esperado & (pred == nombre)).sum()),
                                      "total": int(esperado.sum())}
        print(grupo, metricas[grupo], flush=True)
        for i in np.flatnonzero(idx & (pred != y)):
            print(f"  {dict(zip(head.classes_,proba[i].round(3),strict=True))} {y[i]}→{pred[i]} {pares[i][1]}")
    for nombre, c in metricas["prueba"].items():
        piso = .95 if nombre == "normal" else .70
        if c["correctos"] < piso * c["total"]:
            raise SystemExit(f"No se publican los pesos: cobertura insuficiente en {nombre}.")
    args.salida.write_text(json.dumps({
        "clases": head.classes_.tolist(), "coeficientes": head.coef_.tolist(),
        "sesgos": head.intercept_.tolist(), "umbrales": umbrales, "metricas": metricas,
        "sha256_dataset": hashlib.sha256(ruta.read_bytes()).hexdigest(),
    }, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
