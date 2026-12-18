"""Compara dos juegos de pesos de las tres cabezas sobre BETO con las mismas frases, sin servidor.

Cabezas: apertura (¿pide abrir el formulario?), consulta (¿pregunta qué campos pide?) y diagnóstico
(acción no disponible / normal / petición ambigua). Se usan solo las frases de VALIDACIÓN de cada CSV de
datasets/intenciones, con los mismos contextos que su script de entrenamiento, tal cual y con muletillas
(las de desarrollo de casos_museos.py, 3 variantes por frase). Para la apertura se añaden las dudas que
empiezan por «sí» y no lo son (DUDAS_NO de desarrollo). La partición de prueba no se mira.

    python scripts/comparar_pesos_cabezas.py --pesos local=data/comparativa-pesos/local \\
        --pesos repositorio=data/comparativa-pesos/repositorio --salida data/comparativa-pesos/resultados/cabezas.csv
"""
import argparse
import csv
import json
import sys
from pathlib import Path
from random import Random

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

sys.path.insert(0, str(Path("datasets/intenciones").resolve()))
from entrenar_consulta_formulario import CONTEXTOS as CONTEXTOS_CONSULTA, representaciones  # noqa: E402
from casos_museos import DUDAS_NO, con_muletillas  # noqa: E402
from orquestador.adaptadores import comprobar_checkpoint_beto  # noqa: E402

CONTEXTOS = {
    "apertura": (
        "Puedo traer el formulario aquí. Al abrirlo, el portal puede iniciar una reserva temporal. ¿Quieres verlo?",
        "Todavía no tengo un formulario verificado. Primero necesitamos localizarlo.",
        "He encontrado el listado municipal de la actividad. Si quieres, puedo mostrarte el formulario dentro de PuenteVoz.",
    ),
    "consulta": CONTEXTOS_CONSULTA,
    "diagnostico": (
        "¿En qué puedo ayudarte?",
        "¿Qué actividad, centro u horario te interesaría?",
        "¿Confirmas que abra el formulario? Puede iniciar una reserva temporal. "
        "No se enviará ninguna solicitud. Responde sí o no.",
    ),
}
CSV = {"apertura": ("apertura_formulario.csv", "apertura"), "consulta": ("consulta_formulario.csv", "consulta"),
       "diagnostico": ("diagnostico_peticiones.csv", "etiqueta")}
FICHERO = {"apertura": "apertura_formulario.json", "consulta": "consulta_formulario.json",
           "diagnostico": "diagnostico_peticiones.json"}


def frases(cabeza: str) -> list[dict]:
    """Frases de validación, tal cual y con muletillas: {texto, original, esperado, variante}."""
    nombre, columna = CSV[cabeza]
    with (Path("datasets/intenciones") / nombre).open(encoding="utf-8", newline="") as f:
        filas = [r for r in csv.DictReader(f) if r["particion"] == "validacion"]
    salida = []
    for k, r in enumerate(filas):
        esperado = r[columna]
        salida.append({"texto": r["texto"], "original": r["texto"], "esperado": esperado, "variante": "limpia"})
        rng = Random(20261218 + k)
        for _ in range(3):
            salida.append({"texto": con_muletillas(r["texto"], rng, "base"), "original": r["texto"],
                           "esperado": esperado, "variante": "muletillas"})
    if cabeza == "apertura":
        for texto in DUDAS_NO["base"]["apertura"]:
            salida.append({"texto": texto, "original": texto, "esperado": "0", "variante": "duda_no"})
    return salida


def predecir(cabeza: str, pesos: dict, x: np.ndarray) -> tuple[list[str], np.ndarray]:
    """Igual que ClasificadorBETO: sigmoide con umbral (apertura, consulta) o softmax con umbral por clase."""
    if cabeza in ("apertura", "consulta"):
        p = 1 / (1 + np.exp(-(x @ np.array(pesos["coeficientes"]) + pesos["sesgo"])))
        return [str(int(v >= pesos["umbral"])) for v in p], p
    z = x @ np.array(pesos["coeficientes"]).T + np.array(pesos["sesgos"])
    p = np.exp(z - z.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    clases = pesos["clases"]
    pred = []
    for fila in p:
        j = int(fila.argmax())
        pred.append(clases[j] if clases[j] != "normal" and fila[j] >= pesos["umbrales"][clases[j]] else "normal")
    return pred, p.max(axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pesos", action="append", required=True, help="nombre=carpeta (dos o más)")
    parser.add_argument("--checkpoint", type=Path, default=Path("models/BETO"))
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()
    juegos = {n: Path(c) for n, c in (p.split("=", 1) for p in args.pesos)}
    torch.set_num_threads(6)
    checkpoint = comprobar_checkpoint_beto(args.checkpoint)
    modelo = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True).eval()
    tokenizador = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["cabeza", "variante", "contexto", "texto", "original", "esperado",
                                          "pesos", "prediccion", "probabilidad", "acierto"])
        w.writeheader()
        for cabeza in ("apertura", "consulta", "diagnostico"):
            filas = [(c, fr) for fr in frases(cabeza) for c in range(len(CONTEXTOS[cabeza]))]
            x = representaciones(modelo, tokenizador, [(CONTEXTOS[cabeza][c], fr["texto"]) for c, fr in filas])
            for nombre, carpeta in juegos.items():
                pesos = json.loads((carpeta / FICHERO[cabeza]).read_text(encoding="utf-8"))
                pred, prob = predecir(cabeza, pesos, x)
                aciertos = 0
                for (c, fr), y, p in zip(filas, pred, prob, strict=True):
                    aciertos += y == fr["esperado"]
                    w.writerow({"cabeza": cabeza, "variante": fr["variante"], "contexto": c, "texto": fr["texto"],
                                "original": fr["original"], "esperado": fr["esperado"], "pesos": nombre,
                                "prediccion": y, "probabilidad": round(float(p), 5), "acierto": int(y == fr["esperado"])})
                print(f"{cabeza:12} {nombre:12} {aciertos}/{len(filas)}", flush=True)


if __name__ == "__main__":
    main()
