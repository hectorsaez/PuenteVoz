"""Entrena la intención de abrir usando BETO congelado; el CSV no se usa en producción."""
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
        "services/orchestrator/src/orquestador/apertura_formulario.json"))
    args = parser.parse_args()
    torch.set_num_threads(3)
    checkpoint = comprobar_checkpoint_beto(args.checkpoint)
    modelo = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True).eval()
    tokenizador = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    ruta = Path(__file__).with_name("apertura_formulario.csv")
    with ruta.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    assert len({r["texto"].casefold() for r in filas}) == len(filas)
    contextos = (
        "Puedo traer el formulario aquí. Al abrirlo, el portal puede iniciar una reserva temporal. ¿Quieres verlo?",
        "Todavía no tengo un formulario verificado. Primero necesitamos localizarlo.",
        "He encontrado el listado municipal de la actividad. Si quieres, puedo mostrarte el formulario dentro de PuenteVoz.",
    )
    pares = [(c, r["texto"]) for r in filas for c in contextos]
    grupos = np.repeat([r["particion"] for r in filas], len(contextos))
    y = np.repeat([int(r["apertura"]) for r in filas], len(contextos))
    x = representaciones(modelo, tokenizador, pares)
    train = grupos == "entrenamiento"
    head = LogisticRegression(C=.25, class_weight="balanced", max_iter=500, random_state=202)
    head.fit(x[train], y[train])
    proba = head.predict_proba(x)[:, 1]
    # Elegir umbral solo con validación. La confirmación del usuario es un control separado.
    umbral = max(.80, float(proba[(grupos == "validacion") & (y == 0)].max()) + .015)
    if umbral >= 1:
        raise ValueError("No se pudo separar las negaciones en validación")
    metricas = {}
    for grupo in ("validacion", "prueba"):
        idx = grupos == grupo
        positivas = idx & (y == 1)
        negativas = idx & (y == 0)
        metricas[grupo] = {"positivos_reconocidos": int((positivas & (proba >= umbral)).sum()),
                           "positivos_total": int(positivas.sum()),
                           "falsas_aperturas": int((negativas & (proba >= umbral)).sum()),
                           "negativos_total": int(negativas.sum())}
        print(grupo, metricas[grupo], flush=True)
        for i in np.flatnonzero(idx & ((proba >= umbral) != y)):
            print(f"  {proba[i]:.3f} esperado={y[i]} {pares[i][1]}")
    if metricas["prueba"]["falsas_aperturas"] or (
            metricas["prueba"]["positivos_reconocidos"] < .70 * metricas["prueba"]["positivos_total"]):
        raise SystemExit("La prueba reservada no permite activar los pesos.")
    args.salida.write_text(json.dumps({
        "coeficientes": head.coef_[0].tolist(), "sesgo": float(head.intercept_[0]),
        "umbral": umbral, "metricas": metricas,
        "sha256_dataset": hashlib.sha256(ruta.read_bytes()).hexdigest(),
    }, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
