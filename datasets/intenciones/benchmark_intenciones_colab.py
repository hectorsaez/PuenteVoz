# %% [markdown]
# PuenteVoz — benchmark de clasificación de intenciones
#
# Activa una GPU (T4 o superior) en Colab. Sube intenciones_puentevoz_v2.csv
# (el banco con peticiones de eventos y trámites administrativos).
# Se comparan regresión logística TF-IDF, E5-small congelado + regresión
# logística, DistilBERT multilingüe y BETO ajustados a las 13 clases.
# La selección y el umbral se realizan con validación; test queda reservado.
# El notebook clasifica expresiones sintéticas: no concede autorización ni
# almacena, envía o utiliza datos personales.

# %%
import subprocess
import sys
subprocess.check_call([
    sys.executable, "-m", "pip", "install", "-q",
    "transformers>=4.48,<5", "sentence-transformers>=3.3,<6", "sentencepiece",
    "seaborn"
])

# %%
import gc
import re
import time
import random
import unicodedata
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import torch
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, f1_score, classification_report,
                             confusion_matrix, recall_score)
from IPython.display import display

SEED = 42
def set_seed():
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)

set_seed()
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DATA = Path("intenciones_puentevoz_v2.csv")
if not DATA.exists():
    from google.colab import files
    files.upload()
assert DATA.exists(), f"Falta {DATA}"
df = pd.read_csv(DATA).fillna("")
df = df.reset_index(drop=True)
assert df["id"].is_unique and df["texto"].str.strip().ne("").all()
assert not df.duplicated(["texto", "contexto"]).any()
assert df.groupby("label")["intencion"].nunique().eq(1).all()
assert df.groupby("intencion")["label"].nunique().eq(1).all()
CLASSES = df.sort_values("label")["intencion"].drop_duplicates().tolist()
assert len(CLASSES) == 13
id2label = dict(enumerate(CLASSES))
label2id = {name: idx for idx, name in id2label.items()}
df["y"] = df["intencion"].map(label2id).astype(int)
Y = df["y"].to_numpy()
LABEL_IDS = list(range(len(CLASSES)))
AUTH = {label2id["autorizar_almacenamiento"], label2id["autorizar_uso_datos"]}
UNKNOWN = label2id["intencion_desconocida"]
OUT = Path("resultados_intenciones")
OUT.mkdir(exist_ok=True)
sns.set_theme(style="whitegrid")
print("Dispositivo:", DEVICE, "| Ejemplos:", len(df), "| Clases:", len(CLASSES))
display(df["intencion"].value_counts().rename("ejemplos").to_frame())
print("Fuentes:", df["tipo_fuente"].value_counts().to_dict())

# %% [markdown]
# 2. División agrupada para evitar que textos iguales o casi iguales queden
# en distintas particiones. La detección aproximada usa similitud de
# caracteres >= 0.88; no garantiza identificar todas las paráfrasis.

# %%
def normalize(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.findall(r"\w+", s))

textos_norm = df["texto"].map(normalize)
X = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(textos_norm)
sim = cosine_similarity(X)
parents = list(range(len(df)))

def root(i):
    while parents[i] != i:
        parents[i] = parents[parents[i]]
        i = parents[i]
    return i

def unir(i, j):
    parents[root(j)] = root(i)

for i, j in zip(*np.where(np.triu(sim >= 0.88, k=1))):
    unir(i, j)
first = {}
for i, text in enumerate(textos_norm):
    if text in first:
        unir(i, first[text])
    else:
        first[text] = i
groups = np.array([root(i) for i in range(len(df))])
splitter = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=SEED)
folds = [holdout for _, holdout in splitter.split(df, Y, groups)]
VAL = folds[0]
TEST = folds[1]
TRAIN = np.concatenate(folds[2:])
for a, b in [(TRAIN, VAL), (TRAIN, TEST), (VAL, TEST)]:
    assert not set(groups[a]) & set(groups[b])
for part in [TRAIN, VAL, TEST]:
    assert len(set(Y[part])) == len(CLASSES)
df["particion"] = ""
for name, indices in [("train", TRAIN), ("validacion", VAL), ("test", TEST)]:
    df.loc[indices, "particion"] = name
df[["id", "particion"]].to_csv(OUT / "particiones.csv", index=False)
display(pd.crosstab(df["intencion"], df["particion"], margins=True))
print("Grupos de texto:", len(set(groups)))
print("Contextos distintos:", df["contexto"].nunique())

# %% [markdown]
# 3. Métricas y referencias clásicas.
# Los modelos solo reciben texto y contexto. La referencia de solo contexto
# ayuda a detectar si las preguntas del asistente hacen la tarea artificialmente fácil.

# %%
def texto_completo(frame):
    return ("Pregunta anterior: " + frame["contexto"] +
            " | Usuario: " + frame["texto"]).tolist()

def input_baseline(frame, modo):
    if modo == "solo_texto":
        return frame["texto"].tolist()
    if modo == "solo_contexto":
        return frame["contexto"].replace("", "sin pregunta anterior").tolist()
    return texto_completo(frame)

def metricas(y, probs):
    p = probs.argmax(axis=1)
    auth_mask = np.isin(p, list(AUTH))
    auth_real = np.isin(y, list(AUTH))
    return {
        "accuracy": accuracy_score(y, p),
        "f1_macro": f1_score(y, p, labels=LABEL_IDS, average="macro", zero_division=0),
        "recall_desconocida": recall_score(y, p, labels=[UNKNOWN], average="macro", zero_division=0),
        "recall_autorizacion_min": min(
            recall_score(y, p, labels=[a], average="macro", zero_division=0) for a in AUTH),
        "autorizaciones_erroneas": int((auth_mask & (p != y)).sum()),
        "autorizaciones_predichas": int(auth_mask.sum()),
        "autorizaciones_reales": int(auth_real.sum()),
        "errores": int((p != y).sum()),
    }

compara = {}
prob_val = {}
historias = {}
modos = {"TF-IDF": "completo", "Solo texto": "solo_texto", "Solo contexto": "solo_contexto"}
for nombre, modo in modos.items():
    inicio = time.perf_counter()
    pipe = Pipeline([
        ("features", FeatureUnion([
            ("palabras", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ])),
        ("clasificador", LogisticRegression(max_iter=1500, C=5, random_state=SEED)),
    ])
    pipe.fit(input_baseline(df.iloc[TRAIN], modo), Y[TRAIN])
    assert list(pipe.classes_) == LABEL_IDS
    p = pipe.predict_proba(input_baseline(df.iloc[VAL], modo))
    prob_val[nombre] = p
    compara[nombre] = metricas(Y[VAL], p)
    compara[nombre]["segundos_entrenamiento"] = time.perf_counter() - inicio
    joblib.dump(pipe, OUT / f"{nombre}.joblib")
display(pd.DataFrame(compara).T.round(3))

# %% [markdown]
# 4. Multilingual E5-small con embeddings congelados.
# Ajustamos solo la regresión logística sobre los embeddings del train.

# %%
from sentence_transformers import SentenceTransformer
E5_REPO = "intfloat/multilingual-e5-small"
inicio = time.perf_counter()
e5 = SentenceTransformer(E5_REPO, device=DEVICE, trust_remote_code=False)
def embeddings(model, frame):
    return model.encode(["query: " + s for s in texto_completo(frame)],
                        batch_size=32, normalize_embeddings=True,
                        show_progress_bar=False)

clf_e5 = LogisticRegression(C=10, max_iter=2000, random_state=SEED)
clf_e5.fit(embeddings(e5, df.iloc[TRAIN]), Y[TRAIN])
assert list(clf_e5.classes_) == LABEL_IDS
p = clf_e5.predict_proba(embeddings(e5, df.iloc[VAL]))
prob_val["E5-small"] = p
compara["E5-small"] = metricas(Y[VAL], p)
compara["E5-small"]["segundos_entrenamiento"] = time.perf_counter() - inicio
joblib.dump(clf_e5, OUT / "E5-small.joblib")
del e5, clf_e5
gc.collect()
if DEVICE == "cuda":
    torch.cuda.empty_cache()
display(pd.DataFrame(compara).T.round(3))

# %% [markdown]
# 5. Fine-tuning de DistilBERT multilingüe y BETO. Mismos datos, épocas
# máximas, learning rate, batch y criterio de parada: F1 macro en validación.

# %%
from torch.utils.data import DataLoader
from transformers import (AutoTokenizer, AutoModelForSequenceClassification,
                          get_linear_schedule_with_warmup)

MODELOS = {
    "DistilBERT": "distilbert/distilbert-base-multilingual-cased",
    "BETO": "dccuchile/bert-base-spanish-wwm-cased",
}
EPOCHS, BATCH, LR, MAX_LEN, PATIENCE = 15, 16, 2e-5, 128, 3

def loader(tokenizer, frame, shuffle=False):
    rows = frame[["contexto", "texto", "y"]].to_dict("records")
    def collate(examples):
        enc = tokenizer([x["contexto"] for x in examples],
                        [x["texto"] for x in examples],
                        padding=True, truncation=True, max_length=MAX_LEN,
                        return_tensors="pt")
        enc["labels"] = torch.tensor([x["y"] for x in examples], dtype=torch.long)
        return enc
    return DataLoader(rows, batch_size=BATCH, shuffle=shuffle, collate_fn=collate)

@torch.inference_mode()
def pred_transformer(model, tokenizer, frame):
    model.eval()
    out = []
    for batch in loader(tokenizer, frame):
        batch.pop("labels")
        batch = {k: v.to(DEVICE) for k, v in batch.items()}
        out.append(model(**batch).logits.softmax(-1).cpu().numpy())
    return np.concatenate(out)

def entrenar(nombre, repo):
    set_seed()
    inicio = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        repo, num_labels=len(CLASSES), id2label=id2label,
        label2id=label2id, trust_remote_code=False).to(DEVICE)
    train_loader = loader(tok, df.iloc[TRAIN], shuffle=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    steps = len(train_loader) * EPOCHS
    scheduler = get_linear_schedule_with_warmup(optimizer, int(steps * 0.1), steps)
    best_f1, paciencia, best_prob = -1, 0, None
    log = []
    if DEVICE == "cuda":
        torch.cuda.reset_peak_memory_stats()
    for ep in range(1, EPOCHS + 1):
        model.train()
        losses = []
        for batch in train_loader:
            batch = {k: v.to(DEVICE) for k, v in batch.items()}
            optimizer.zero_grad(set_to_none=True)
            loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            losses.append(loss.item())
        probs = pred_transformer(model, tok, df.iloc[VAL])
        m = metricas(Y[VAL], probs)
        log.append({"epoca": ep, "loss_train": np.mean(losses),
                    "f1_macro_val": m["f1_macro"], "accuracy_val": m["accuracy"]})
        print(f"{nombre} | época {ep} | loss {np.mean(losses):.3f} | F1 val {m['f1_macro']:.3f}")
        if m["f1_macro"] > best_f1:
            best_f1, best_prob, paciencia = m["f1_macro"], probs.copy(), 0
            model.save_pretrained(OUT / nombre, safe_serialization=True)
            tok.save_pretrained(OUT / nombre)
        else:
            paciencia += 1
            if paciencia >= PATIENCE:
                break
    mem = torch.cuda.max_memory_allocated() / 1024**2 if DEVICE == "cuda" else np.nan
    duracion = time.perf_counter() - inicio
    del model, tok, optimizer, scheduler, train_loader
    gc.collect()
    if DEVICE == "cuda":
        torch.cuda.empty_cache()
    return best_prob, pd.DataFrame(log), mem, duracion

for nombre, repo in MODELOS.items():
    p, log, mem, duracion = entrenar(nombre, repo)
    historias[nombre] = log
    log.to_csv(OUT / f"historia_{nombre}.csv", index=False)
    prob_val[nombre] = p
    compara[nombre] = metricas(Y[VAL], p)
    compara[nombre]["segundos_entrenamiento"] = duracion
    compara[nombre]["vram_entrenamiento_mib"] = mem

# %% [markdown]
# 6. Comparación visual en validación. Los controles de texto/contexto no
# participan en la selección. Los criterios son provisionales, no garantías.

# %%
tabla = pd.DataFrame(compara).T
tabla.index.name = "modelo"
tabla.to_csv(OUT / "comparacion_validacion.csv")
display(tabla.round(4))
columnas = ["accuracy", "f1_macro", "recall_desconocida", "recall_autorizacion_min"]
(tabla[columnas] * 100).plot(kind="barh", figsize=(12, 6), xlim=(0, 105))
plt.axvline(90, color="gray", linestyle="--")
plt.title("Comparación en validación (no es el test final)")
plt.xlabel("Porcentaje")
plt.tight_layout()
plt.show()

tabla[["autorizaciones_erroneas"]].plot(kind="barh", figsize=(10, 4), color="#c44e52")
plt.title("Predicciones de autorización incorrectas (validación)")
plt.xlabel("Número de errores")
plt.tight_layout()
plt.show()

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
for nombre, log in historias.items():
    ax[0].plot(log["epoca"], log["loss_train"], marker="o", label=nombre)
    ax[1].plot(log["epoca"], log["f1_macro_val"], marker="o", label=nombre)
ax[0].set_title("Pérdida de entrenamiento")
ax[1].set_title("F1 macro de validación")
for a in ax:
    a.set_xlabel("Época")
    if historias:
        a.legend()
plt.tight_layout()
plt.show()

candidatos = tabla.loc[["TF-IDF", "E5-small", *MODELOS]]
aptos = candidatos[(candidatos["autorizaciones_erroneas"] == 0) &
                   (candidatos["recall_autorizacion_min"] >= 0.8)]
GANADOR = (aptos if not aptos.empty else candidatos)["f1_macro"].idxmax()
print("Candidato seleccionado con validación:", GANADOR)
if aptos.empty:
    print("AVISO: ningún candidato cumple los objetivos de autorización; selección experimental.")

# %% [markdown]
# 7. Umbral de abstención elegido únicamente con validación.
# Las puntuaciones softmax/probabilidades no están calibradas. El umbral
# intenta reducir errores, pero el gestor debe verificar cualquier autorización
# explícitamente, incluso si el modelo tiene una puntuación muy alta.

# %%
pv = prob_val[GANADOR]
def evaluar_umbral(y, probs, umbral):
    pred = probs.argmax(axis=1)
    acepta = probs.max(axis=1) >= umbral
    n = acepta.sum()
    return {"umbral": umbral, "cobertura": n / len(y),
            "exactitud_aceptados": (pred[acepta] == y[acepta]).mean() if n else np.nan,
            "autorizaciones_erroneas": int((acepta & np.isin(pred, list(AUTH)) & (pred != y)).sum()),
            "aceptados": int(n)}

curva = pd.DataFrame([evaluar_umbral(Y[VAL], pv, t)
                      for t in np.arange(0, 1, 0.025)])
opciones = curva[(curva["autorizaciones_erroneas"] == 0) &
                 (curva["exactitud_aceptados"] >= 0.95) &
                 (curva["cobertura"] >= 0.80)]
UMBRAL = float(opciones.sort_values(["cobertura", "umbral"], ascending=[False, True])
               .iloc[0]["umbral"]) if not opciones.empty else None
print("Umbral experimental:", UMBRAL)
if UMBRAL is None:
    print("No hay umbral que cumpla los tres objetivos en validación.")
curva.plot(x="umbral", y=["cobertura", "exactitud_aceptados"], figsize=(9, 4))
if UMBRAL is not None:
    plt.axvline(UMBRAL, color="red", linestyle="--")
plt.ylim(0, 1.05)
plt.title("Compromiso entre cobertura y exactitud (validación)")
plt.tight_layout()
plt.show()

# %% [markdown]
# 8. Test reservado del candidato seleccionado. No reajustar el modelo ni
# el umbral a partir de este resultado; utilizar un tercer banco si se cambia.

# %%
def cargar_predictor(nombre):
    if nombre == "TF-IDF":
        pipe = joblib.load(OUT / "TF-IDF.joblib")
        return lambda frame: pipe.predict_proba(texto_completo(frame))
    if nombre == "E5-small":
        e5 = SentenceTransformer(E5_REPO, device=DEVICE, trust_remote_code=False)
        clf = joblib.load(OUT / "E5-small.joblib")
        return lambda frame: clf.predict_proba(embeddings(e5, frame))
    tok = AutoTokenizer.from_pretrained(OUT / nombre, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        OUT / nombre, trust_remote_code=False).to(DEVICE)
    return lambda frame: pred_transformer(model, tok, frame)

predecir = cargar_predictor(GANADOR)
dt = df.iloc[TEST].copy()
pt = predecir(dt)
y_test, pred = Y[TEST], pt.argmax(axis=1)
dt["prediccion"] = [id2label[int(i)] for i in pred]
dt["confianza"] = pt.max(axis=1)
dt["acierto"] = pred == y_test
dt["revisar_por_umbral"] = True if UMBRAL is None else dt["confianza"] < UMBRAL
# Toda predicción de consentimiento debe pasar por el estado y la confirmación
# explícita del gestor, sin importar la confianza del clasificador.
dt["revisar_autorizacion"] = np.isin(pred, list(AUTH))
dt["autorizacion_erronea"] = dt["revisar_autorizacion"] & ~dt["acierto"]
dt.to_csv(OUT / "predicciones_test.csv", index=False)
print("Modelo:", GANADOR, "| Casos test:", len(dt))
display(pd.DataFrame([metricas(y_test, pt)]).round(4))
if UMBRAL is not None:
    print("Con abstención:", evaluar_umbral(y_test, pt, UMBRAL))

report = pd.DataFrame(classification_report(
    y_test, pred, labels=LABEL_IDS, target_names=CLASSES,
    output_dict=True, zero_division=0)).T
report.to_csv(OUT / "metricas_test.csv")
display(report.round(3))
report.loc[CLASSES, ["precision", "recall", "f1-score"]].plot(
    kind="barh", figsize=(12, 8), xlim=(0, 1.05))
plt.title("Rendimiento por intención — test")
plt.tight_layout()
plt.show()

cm = confusion_matrix(y_test, pred, labels=LABEL_IDS)
plt.figure(figsize=(12, 10))
sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", xticklabels=CLASSES, yticklabels=CLASSES)
plt.ylabel("Intención real")
plt.xlabel("Intención predicha")
plt.title("Matriz de confusión — test")
plt.tight_layout()
plt.show()

# %% [markdown]
# 9. Auditoría de errores, consentimientos y latencia.

# %%
cols = ["texto", "contexto", "intencion", "prediccion", "confianza"]
print("Todas las clasificaciones incorrectas:")
display(dt.loc[~dt["acierto"], cols].sort_values("confianza", ascending=False))
print("Autorizaciones incorrectas (incluye confundir almacenar con usar):")
display(dt.loc[dt["autorizacion_erronea"], cols])
print("Intenciones desconocidas que se confundieron con una acción:")
display(dt.loc[(dt["y"] == UNKNOWN) & ~dt["acierto"], cols])
print("Resultados por procedencia (muestras pequeñas):")
display(dt.groupby("tipo_fuente")["acierto"].agg(["size", "mean"]))

# Latencia secuencial del ganador, sin carga inicial ni STT.
predecir(dt.iloc[:1])
latencias = []
for i in range(min(25, len(dt))):
    if DEVICE == "cuda":
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    predecir(dt.iloc[i:i+1])
    if DEVICE == "cuda":
        torch.cuda.synchronize()
    latencias.append((time.perf_counter() - t0) * 1000)
print(f"Latencia mediana: {np.median(latencias):.1f} ms | P95: {np.percentile(latencias, 95):.1f} ms")
sns.histplot(latencias, bins=10)
plt.xlabel("Milisegundos por intervención")
plt.title("Latencia secuencial del candidato seleccionado")
plt.show()

# %% [markdown]
# 10. Prueba de estrés sintética: preguntas nuevas y respuestas breves,
# contradicciones y diferencia entre uso y almacenamiento. No es un conjunto
# independiente representativo; es una comprobación adicional de regresiones.

# %%
ejemplos = [
    ("¿Te quedas con el taller que te acabo de describir?", "Sí, adelante.", "aceptar_actividad"),
    ("¿Te quedas con el taller que te acabo de describir?", "No, busquemos otra opción.", "rechazar_actividad"),
    ("¿Es correcta la información que te he repetido?", "Sí, adelante.", "confirmar_dato"),
    ("¿Es correcta la información que te he repetido?", "No, te he dicho el viernes.", "corregir_dato"),
    ("¿Puedo conservar esta información en tu perfil para futuras ocasiones?", "Sí, adelante.", "autorizar_almacenamiento"),
    ("¿Puedo conservar esta información en tu perfil para futuras ocasiones?", "No quiero que lo recuerdes.", "rechazar_almacenamiento"),
    ("¿Puedo emplear tus datos solo en esta inscripción?", "Sí, adelante.", "autorizar_uso_datos"),
    ("¿Puedo emplear tus datos solo en esta inscripción?", "No, eso no te lo permito.", "rechazar_uso_datos"),
    ("¿Puedo conservar esta información en tu perfil para futuras ocasiones?", "Déjalo, prefiero terminar aquí.", "cancelar_proceso"),
    ("¿Puedo emplear tus datos solo en esta inscripción?", "¿Qué tiempo hará mañana?", "intencion_desconocida"),
    ("¿Puedo conservar esta información en tu perfil para futuras ocasiones?", "No estoy seguro, necesito pensarlo.", "intencion_desconocida"),
    ("¿Qué quieres que tenga en cuenta al buscar?", "Si hay un autobús directo, mejor.", "proporcionar_preferencia"),
    ("¿Hay algo que quieras hacer esta semana?", "Me gustaría aprender a tocar el piano.", "solicitar_actividad"),
    ("¿Qué información debemos añadir?", "Mi correo es prueba arroba example punto invalid.", "proporcionar_dato"),
    # Trámites administrativos: frases que NO están en el banco, para medir generalización.
    ("Dime, ¿qué te gustaría hacer?", "Tengo que renovar el carnet de identidad que caducó", "solicitar_actividad"),
    ("¿Qué actividad te gustaría realizar?", "Necesito pedir hora para la vida laboral", "solicitar_actividad"),
    ("No puedo recomendarte una actividad compatible y con inscripción abierta verificada. ¿Quieres contarme alguna otra preferencia?",
     "Me hace falta un certificado de convivencia", "solicitar_actividad"),
    ("He encontrado la página oficial de Certificado de vida laboral - Seguridad Social. ¿Quieres que te la muestre?",
     "Sí, por favor", "aceptar_actividad"),
    ("He encontrado la página oficial de Certificado de vida laboral - Seguridad Social. ¿Quieres que te la muestre?",
     "No, gracias", "rechazar_actividad"),
]
stress = pd.DataFrame(ejemplos, columns=["contexto", "texto", "intencion"])
stress["y"] = stress["intencion"].map(label2id)
ps = predecir(stress)
stress["prediccion"] = [id2label[int(i)] for i in ps.argmax(axis=1)]
stress["confianza"] = ps.max(axis=1)
stress["acierto"] = stress["prediccion"].eq(stress["intencion"])
stress["autorizacion_erronea"] = np.isin(ps.argmax(axis=1), list(AUTH)) & ~stress["acierto"]
stress.to_csv(OUT / "prueba_estres.csv", index=False)
display(stress)
print("Aciertos de la prueba de estrés:", stress["acierto"].sum(), "/", len(stress))
print("Autorizaciones equivocadas:", stress["autorizacion_erronea"].sum())

# %% [markdown]
# 11. Exportación de métricas y predicciones. Se excluyen pesos y archivos
# joblib del ZIP de resultados para que sea ligero. Los pesos ajustados se
# conservan en resultados_intenciones/DistilBERT y resultados_intenciones/BETO.

# %%
import json
import zipfile
resumen = {
    "modelo_seleccionado": GANADOR,
    "umbral_validacion": UMBRAL,
    "n_test": len(dt),
    "metricas_test": metricas(y_test, pt),
    "latencia_ms_mediana": float(np.median(latencias)),
    "latencia_ms_p95": float(np.percentile(latencias, 95)),
    "estres_aciertos": int(stress["acierto"].sum()),
    "estres_total": len(stress),
    "estres_autorizaciones_erroneas": int(stress["autorizacion_erronea"].sum()),
    "id2label": id2label,
}
(OUT / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False))
with zipfile.ZipFile("resultados_intenciones.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p in list(OUT.glob("*.csv")) + [OUT / "resumen.json"]:
        z.write(p, p.name)
from google.colab import files
files.download("resultados_intenciones.zip")

# %% [markdown]
# 12. Pesos de BETO para el servidor. Descarga BETO_puentevoz.zip y, en el
# portátil, extrae el directorio BETO/ en models/ (sustituye al anterior; haz
# antes una copia de models/BETO). models/ no se versiona. Antes de instalarlo,
# comprueba en las celdas 8-10 que no empeora respecto al entrenamiento anterior
# (resultados_intenciones_v4.zip: F1 macro val 0,971; 0 autorizaciones erróneas)
# y que la prueba de estrés de trámites acierta. Reinicia el servidor después.

# %%
# Exportación de los pesos ajustados, por separado del ZIP de métricas.
import shutil
checkpoint_beto = OUT / "BETO"
assert (checkpoint_beto / "config.json").is_file(), "Entrena BETO antes de exportar."
assert (checkpoint_beto / "model.safetensors").is_file(), "Faltan los pesos ajustados."
archivo_beto = shutil.make_archive("BETO_puentevoz", "zip", root_dir=OUT, base_dir="BETO")
files.download(archivo_beto)
