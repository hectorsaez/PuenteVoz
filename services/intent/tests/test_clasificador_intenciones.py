"""Tests del clasificador de intenciones. Offline: entrena con los ejemplos incluidos (< 1 s)."""
import pytest
from sklearn.exceptions import NotFittedError

from clasificador_intenciones import (EJEMPLOS, INTENCIONES, ClasificadorIntenciones, Prediccion, ejemplos,
                                      evaluar, normalizar)


@pytest.fixture(scope="module")
def clf():
    return ClasificadorIntenciones().entrenar()


# --- normalizar ------------------------------------------------------------------------------------

@pytest.mark.parametrize("entrada, tokens", [
    ("¿Quiero APUNTARME, mañana?", ["quiero", "apuntarme", "manana"]),
    ("  Hola,   hola  ", ["hola", "hola"]),
    ("Él dijo: «sí»", ["el", "dijo", "si"]),
    ("", []),
])
def test_normalizar(entrada, tokens):
    # no colapsa los espacios repetidos (el tokenizador de TF-IDF los ignora), así que se comparan los tokens
    assert normalizar(entrada).split() == tokens
    assert normalizar(entrada) == normalizar(entrada).strip()


# --- datos ---------------------------------------------------------------------------------------------

def test_datos_tienen_las_tres_intenciones():
    assert set(INTENCIONES) == {"signup", "recommend", "otro"}
    assert {k: len(v) for k, v in EJEMPLOS.items()} == {"signup": 25, "recommend": 30, "otro": 40}


def test_datos_sin_frases_repetidas_entre_intenciones():
    df = ejemplos()
    assert list(df.columns) == ["texto", "intent"] and len(df) == 95
    por_texto = df.groupby("texto").intent.nunique()
    assert (por_texto == 1).all(), por_texto[por_texto > 1]


# --- clasificar ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("frase, esperada", [
    ("quiero apuntarme a la charla de manana", "signup"),
    ("apuntarme al taler", "signup"),           # con error de transcripción
    ("reservame una plaza para el sabado", "signup"),
    ("hola hola me escucha usted", "otro"),
    ("muchas gracias hasta luego", "otro"),
])
def test_clasificar_frases_claras(clf, frase, esperada):
    assert clf.clasificar(frase).intencion == esperada


def test_prediccion_es_tupla_con_confianza_valida(clf):
    p = clf.clasificar("quiero apuntarme al concierto")
    intencion, confianza = p
    assert isinstance(p, Prediccion) and intencion == p.intencion and confianza == p.confianza
    assert 0.0 < confianza <= 1.0


def test_umbral_alto_devuelve_otro_conservando_la_confianza(clf):
    base = clf.clasificar("quiero apuntarme al concierto", umbral=0.0)
    estricto = clf.clasificar("quiero apuntarme al concierto", umbral=1.0)
    assert base.intencion == "signup"
    assert estricto.intencion == "otro" and estricto.confianza == base.confianza


def test_umbral_por_defecto_es_el_de_la_instancia():
    c = ClasificadorIntenciones(umbral=1.0).entrenar()
    assert c.clasificar("quiero apuntarme al concierto").intencion == "otro"


def test_sin_entrenar_falla():
    with pytest.raises(NotFittedError):
        ClasificadorIntenciones().clasificar("hola")


# --- evaluar ------------------------------------------------------------------------------------------------

def test_evaluar_es_reproducible_y_razonable():
    a, b = evaluar(), evaluar()
    assert a.accuracy == b.accuracy and a.cv_accuracy == b.cv_accuracy
    assert a.accuracy >= 0.85 and a.cv_accuracy >= 0.8
    assert len(a.X_te) == len(a.y_te) == 29                      # 30 % de 95, estratificado
    assert all(i in a.reporte for i in INTENCIONES)


def test_entrenar_con_dataframe_propio():
    df = ejemplos()
    c = ClasificadorIntenciones().entrenar(df[df.intent != "recommend"])
    assert set(c.modelo.classes_) == {"signup", "otro"}


# --- guardar / cargar ------------------------------------------------------------------------------------

def test_guardar_y_cargar_dan_las_mismas_predicciones(clf, tmp_path):
    ruta = tmp_path / "clf.joblib"
    ClasificadorIntenciones(umbral=0.6).entrenar().guardar(ruta)
    cargado = ClasificadorIntenciones.cargar(ruta)
    assert cargado.umbral == 0.6
    for f in ["quiero apuntarme a la charla", "hola me escucha", "que puedo hacer el sabado"]:
        assert cargado.clasificar(f, umbral=0.0) == clf.clasificar(f, umbral=0.0)
