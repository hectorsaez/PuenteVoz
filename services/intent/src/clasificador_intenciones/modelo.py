"""Clasificador de intenciones (salida de STT): TF-IDF + regresión logística."""
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Self

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from .datos import ejemplos

UMBRAL = 0.5


class Prediccion(NamedTuple):
    intencion: str
    confianza: float


@dataclass
class Evaluacion:
    reporte: str          # classification_report sobre el 30 % de test
    accuracy: float       # accuracy sobre ese test
    cv_accuracy: float    # media de validación cruzada (5 pliegues) con todos los datos
    modelo: Pipeline      # modelo entrenado solo con el 70 % de train
    X_te: pd.Series
    y_te: pd.Series       # modelo, X_te e y_te sirven p. ej. para ConfusionMatrixDisplay


def normalizar(t: str) -> str:
    """Quita acentos, puntuación y mayúsculas, para que el train y la salida del STT se vean igual."""
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", t).strip()


def construir_modelo() -> Pipeline:
    """TF-IDF con n-gramas de palabras y de caracteres (estos aguantan mejor los errores de transcripción)."""
    features = FeatureUnion([
        ("palabras", TfidfVectorizer(preprocessor=normalizar, ngram_range=(1, 2))),
        ("chars", TfidfVectorizer(preprocessor=normalizar, analyzer="char_wb", ngram_range=(2, 5))),
    ])
    return Pipeline([
        ("tfidf", features),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])


class ClasificadorIntenciones:
    def __init__(self, umbral: float = UMBRAL):
        self.umbral = umbral
        self.modelo = construir_modelo()

    def entrenar(self, df: pd.DataFrame | None = None) -> Self:
        """Entrena con todos los datos (columnas `texto` e `intent`); por defecto, los ejemplos incluidos."""
        df = ejemplos() if df is None else df
        self.modelo.fit(df.texto, df.intent)
        return self

    def clasificar(self, texto: str, umbral: float | None = None) -> Prediccion:
        """Si la confianza queda por debajo del umbral se devuelve `otro` en lugar de adivinar."""
        umbral = self.umbral if umbral is None else umbral
        p = self.modelo.predict_proba([texto])[0]
        i = p.argmax()
        return Prediccion(str(self.modelo.classes_[i]) if p[i] >= umbral else "otro", float(p[i]))

    def guardar(self, ruta: str | Path) -> None:
        joblib.dump({"modelo": self.modelo, "umbral": self.umbral}, ruta)

    @classmethod
    def cargar(cls, ruta: str | Path) -> Self:
        """joblib usa pickle: carga solo ficheros generados por ti, nunca de origen desconocido."""
        d = joblib.load(ruta)
        self = cls(d["umbral"])
        self.modelo = d["modelo"]
        return self


def evaluar(df: pd.DataFrame | None = None, test_size: float = 0.3, seed: int = 42) -> Evaluacion:
    df = ejemplos() if df is None else df
    X_tr, X_te, y_tr, y_te = train_test_split(df.texto, df.intent, test_size=test_size, stratify=df.intent, random_state=seed)
    modelo = construir_modelo().fit(X_tr, y_tr)
    pred = modelo.predict(X_te)
    return Evaluacion(
        reporte=classification_report(y_te, pred),
        accuracy=float((pred == y_te).mean()),
        cv_accuracy=float(cross_val_score(construir_modelo(), df.texto, df.intent, cv=5).mean()),
        modelo=modelo, X_te=X_te, y_te=y_te,
    )
