"""Ajusta una cabeza de consulta sobre las representaciones del BETO de PuenteVoz."""

import argparse
import csv
import itertools
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from orquestador.adaptadores import (PESOS_CONSULTA_FORMULARIO, comprobar_checkpoint_beto,
                                    rasgos_consulta_formulario)


BASE = Path(__file__).resolve().parent
CONTEXTOS = (
    "¿En qué puedo ayudarte?",
    "He encontrado el formulario del circo. Puedes revisar el borrador aquí.",
    "Los campos que he identificado son nombre, primer apellido y nacionalidad. ¿Quieres que te ayude a preparar tus datos?",
    "¿Cuál es tu nombre de pila?",
    "Has elegido la actividad. Si quieres continuar, di «abre el formulario».",
)


def leer(nombre):
    with (BASE / nombre).open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def representaciones(modelo, tokenizador, pares):
    grupos = []
    for lote in itertools.batched(pares, 24):
        contextos, textos = zip(*lote)
        entrada = tokenizador(list(contextos), list(textos), padding=True, truncation=True, max_length=128,
                              return_tensors="pt")
        with torch.inference_mode():
            salida = modelo.bert(**entrada, output_hidden_states=True)
            grupos.append(rasgos_consulta_formulario(salida, entrada).numpy())
    return np.concatenate(grupos)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", default=Path("models/BETO"), type=Path)
    parser.add_argument("--salida", default=PESOS_CONSULTA_FORMULARIO, type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)
    checkpoint = comprobar_checkpoint_beto(args.checkpoint)
    modelo = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True).eval()
    tokenizador = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    ejemplos = leer("consulta_formulario.csv")
    pares = [(r["contexto"], r["texto"]) for r in leer("intenciones_puentevoz_v2.csv")]
    grupos = ["entrenamiento"] * len(pares)
    etiquetas = [0] * len(pares)
    # Los dos tipos de ejemplos nuevos se prueban con los mismos contextos.
    for fila in ejemplos:
        for contexto in CONTEXTOS:
            pares.append((contexto, fila["texto"]))
            grupos.append(fila["particion"])
            etiquetas.append(int(fila["consulta"]))
    rasgos = representaciones(modelo, tokenizador, pares)
    grupos, etiquetas = np.array(grupos), np.array(etiquetas)
    entrenamiento = grupos == "entrenamiento"
    cabeza = LogisticRegression(C=1.0, class_weight="balanced", max_iter=500)
    cabeza.fit(rasgos[entrenamiento], etiquetas[entrenamiento])
    probs = cabeza.predict_proba(rasgos)[:, 1]
    validacion = grupos == "validacion"
    umbral = max(.80, float(probs[validacion & (etiquetas == 0)].max()) + .01)
    if umbral > 1:
        raise ValueError("La cabeza confunde una petición de validación con la consulta de campos.")
    for grupo in ("validacion", "prueba"):
        seleccion = grupos == grupo
        v = (probs >= umbral) == etiquetas
        print(f"{grupo}: {int(v[seleccion].sum())}/{int(seleccion.sum())}; umbral {umbral:.4f}")
        for (contexto, frase), p, esperado, fallo in zip(pares, probs, etiquetas, seleccion & ~v, strict=True):
            if fallo:
                print(f"  {p:.4f} esperado={esperado}: {frase} | {contexto}")
    salida = {"coeficientes": cabeza.coef_[0].tolist(), "sesgo": float(cabeza.intercept_[0]), "umbral": umbral}
    args.salida.write_text(json.dumps(salida, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
