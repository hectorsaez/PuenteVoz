"""Ajusta BETO base (Hugging Face) a las 13 intenciones de PuenteVoz en local.

Reproduce la parte de BETO de datasets/intenciones/benchmark_intenciones_colab.py:
mismas particiones agrupadas (semilla 42), épocas, batch, learning rate y parada
por F1 macro en validación. Guarda el mejor checkpoint en models/BETO y un
resumen en data/entrenamiento_beto_local.json. Es un entrenamiento nuevo: sus
métricas no son las del checkpoint original del 7/12/2026.

    uv run --with torch --with "transformers>=4.48,<5" python scripts/entrenar_beto_local.py
"""

import argparse
import json
import random
import re
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedGroupKFold
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

REPO_BETO = "dccuchile/bert-base-spanish-wwm-cased"
SEED = 42
EPOCHS, BATCH, LR, MAX_LEN, PATIENCE = 15, 16, 2e-5, 128, 3


def set_seed(semilla=SEED):
    random.seed(semilla)
    np.random.seed(semilla)
    torch.manual_seed(semilla)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(semilla)


def normalize(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.findall(r"\w+", s))


def particiones(df, y):
    textos = df["texto"].map(normalize)
    sim = cosine_similarity(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(textos))
    padres = list(range(len(df)))

    def raiz(i):
        while padres[i] != i:
            padres[i] = padres[padres[i]]
            i = padres[i]
        return i

    for i, j in zip(*np.where(np.triu(sim >= 0.88, k=1))):
        padres[raiz(j)] = raiz(i)
    primero = {}
    for i, t in enumerate(textos):
        if t in primero:
            padres[raiz(i)] = raiz(primero[t])
        else:
            primero[t] = i
    grupos = np.array([raiz(i) for i in range(len(df))])
    folds = [h for _, h in StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=SEED).split(df, y, grupos)]
    return np.concatenate(folds[2:]), folds[0], folds[1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--datos", type=Path, default=Path("datasets/intenciones/intenciones_puentevoz_v2.csv"))
    p.add_argument("--salida", type=Path, default=Path("models/BETO"))
    p.add_argument("--resumen", type=Path, default=Path("data/entrenamiento_beto_local.json"))
    p.add_argument("--semilla-modelo", type=int, default=SEED,
                   help="semilla de inicialización y orden de entrenamiento (las particiones usan siempre 42)")
    p.add_argument("--extra", type=Path, action="append", default=[],
                   help="CSV con ejemplos adicionales (p. ej. paráfrasis) que se usan SOLO para entrenar. "
                        "Validación y test siguen siendo los del CSV principal, así el resultado es "
                        "comparable con el modelo sin extras.")
    args = p.parse_args()

    set_seed()
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    df = pd.read_csv(args.datos).fillna("").reset_index(drop=True)
    clases = df.sort_values("label")["intencion"].drop_duplicates().tolist()
    assert len(clases) == 13, clases
    id2label = dict(enumerate(clases))
    label2id = {c: i for i, c in id2label.items()}
    df["y"] = df["intencion"].map(label2id).astype(int)
    y = df["y"].to_numpy()
    train, val, test = particiones(df, y)
    descartados = anadidos = 0
    for ruta in args.extra:
        extra = pd.read_csv(ruta).fillna("")
        desconocidas = set(extra["intencion"]) - set(label2id)
        assert not desconocidas, f"Intenciones desconocidas en {ruta}: {desconocidas}"
        # Fuera las paráfrasis casi iguales a una frase de validación o test (evita fugas).
        evaluacion = df.iloc[np.concatenate([val, test])]["texto"].map(normalize)
        textos_extra = extra["texto"].map(normalize)
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit(pd.concat([evaluacion, textos_extra]))
        sim = cosine_similarity(vec.transform(textos_extra), vec.transform(evaluacion)).max(axis=1)
        limpio = extra[sim < 0.88].copy()
        descartados += len(extra) - len(limpio)
        limpio["y"] = limpio["intencion"].map(label2id).astype(int)
        inicio_extra = len(df)
        df = pd.concat([df, limpio[df.columns.intersection(limpio.columns)]], ignore_index=True).fillna("")
        train = np.concatenate([train, np.arange(inicio_extra, len(df))])
        anadidos += len(df) - inicio_extra
    y = df["y"].to_numpy()
    if args.extra:
        print(f"Extras solo para entrenar: {anadidos} | "
              f"descartados por parecerse a validación/test: {descartados}")
    set_seed(args.semilla_modelo)  # las particiones ya están fijadas; esto solo cambia el entrenamiento
    print(f"Dispositivo: {dispositivo} | ejemplos: {len(df)} | train/val/test: {len(train)}/{len(val)}/{len(test)}")

    tok = AutoTokenizer.from_pretrained(REPO_BETO)
    modelo = AutoModelForSequenceClassification.from_pretrained(
        REPO_BETO, num_labels=13, id2label=id2label, label2id=label2id).to(dispositivo)

    def loader(frame, shuffle=False):
        filas = frame[["contexto", "texto", "y"]].to_dict("records")

        def collate(ej):
            enc = tok([x["contexto"] for x in ej], [x["texto"] for x in ej], padding=True,
                      truncation=True, max_length=MAX_LEN, return_tensors="pt")
            enc["labels"] = torch.tensor([x["y"] for x in ej], dtype=torch.long)
            return enc
        return DataLoader(filas, batch_size=BATCH, shuffle=shuffle, collate_fn=collate)

    @torch.inference_mode()
    def predecir(m, frame):
        m.eval()
        out = []
        for b in loader(frame):
            b.pop("labels")
            out.append(m(**{k: v.to(dispositivo) for k, v in b.items()}).logits.argmax(-1).cpu().numpy())
        return np.concatenate(out)

    def metricas(idx, m):
        pred = predecir(m, df.iloc[idx])
        return {"accuracy": float(accuracy_score(y[idx], pred)),
                "f1_macro": float(f1_score(y[idx], pred, labels=list(range(13)), average="macro", zero_division=0))}

    carga = loader(df.iloc[train], shuffle=True)
    opt = torch.optim.AdamW(modelo.parameters(), lr=LR, weight_decay=0.01)
    pasos = len(carga) * EPOCHS
    sched = get_linear_schedule_with_warmup(opt, int(pasos * 0.1), pasos)
    mejor, paciencia, historia, inicio = -1.0, 0, [], time.perf_counter()
    args.salida.mkdir(parents=True, exist_ok=True)
    for ep in range(1, EPOCHS + 1):
        modelo.train()
        perdidas = []
        for b in carga:
            b = {k: v.to(dispositivo) for k, v in b.items()}
            opt.zero_grad(set_to_none=True)
            loss = modelo(**b).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
            opt.step()
            sched.step()
            perdidas.append(loss.item())
        m = metricas(val, modelo)
        historia.append({"epoca": ep, "loss_train": float(np.mean(perdidas)), **{f"{k}_val": v for k, v in m.items()}})
        print(f"época {ep} | loss {np.mean(perdidas):.3f} | F1 val {m['f1_macro']:.3f}")
        if m["f1_macro"] > mejor:
            mejor, paciencia = m["f1_macro"], 0
            modelo.save_pretrained(args.salida, safe_serialization=True)
            tok.save_pretrained(args.salida)
        else:
            paciencia += 1
            if paciencia >= PATIENCE:
                break

    mejor_modelo = AutoModelForSequenceClassification.from_pretrained(args.salida).to(dispositivo)
    resumen = {"modelo_base": REPO_BETO, "datos": str(args.datos), "extra": [str(e) for e in args.extra],
               "extras_descartados": descartados, "semilla_modelo": args.semilla_modelo, "ejemplos_entrenamiento": int(len(train)),
               "dispositivo": dispositivo,
               "segundos": round(time.perf_counter() - inicio, 1), "historia": historia,
               "validacion": metricas(val, mejor_modelo), "test": metricas(test, mejor_modelo)}
    args.resumen.parent.mkdir(parents=True, exist_ok=True)
    args.resumen.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Validación:", resumen["validacion"], "| Test:", resumen["test"])


if __name__ == "__main__":
    main()
