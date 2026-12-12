"""Datos dictados por voz: formatos con los que Whisper suele devolver DNI, teléfono y correo."""

import pytest
from extractor import Extractor

E = Extractor()


def valor(campo, texto):
    r = E.extraer(texto, "proporcionar_dato", campo_esperado=campo)
    return r.datos.get(campo)


@pytest.mark.parametrize("dicho", [
    "12345678Z", "12345678-Z", "12.345.678 Z", "1, 2, 3, 4, 5, 6, 7, 8, Z.", "mi DNI es 1 2 3 4 5 6 7 8 Z",
    "uno dos tres cuatro cinco seis siete ocho zeta", "12345678 zeta",
])
def test_dni_en_los_formatos_habituales(dicho):
    assert valor("dni", dicho) == "12345678Z"


def test_dni_sin_letra_la_calcula_y_con_letra_equivocada_se_rechaza():
    assert valor("dni", "12345678") == "12345678Z"   # el usuario lo confirma al oírlo
    assert valor("dni", "12345678A") is None          # la letra no cuadra: error de oído
    assert valor("dni", "1234567") is None
    assert valor("dni", "hola") is None


def test_nie_dictado():
    assert valor("dni", "equis uno dos tres cuatro cinco seis siete ele") == "X1234567L"


def test_documento_generico_requiere_letra_dictada_y_acepta_dni_y_nie():
    assert valor("documento", "Mi número de documento es 12345678 Z") == "12345678Z"
    assert valor("documento", "Mi NIE es equis uno dos tres cuatro cinco seis siete ele") == "X1234567L"
    assert valor("documento", "12345678") is None
    assert valor("documento", "12345678 A") is None
    assert valor("documento", "ABC123456") is None


def test_codigo_postal_dictado_con_sigla_y_cero_inicial():
    assert valor("codigo_postal", "Mi C.P. es cero ocho cero cero uno") == "08001"


@pytest.mark.parametrize("dicho,esperado", [
    ("prueba arroba gmail punto com", "prueba@gmail.com"),
    ("Mi correo es hector arroba g mail punto com", "hector@gmail.com"),
    ("hector a roba gmail punto com", "hector@gmail.com"),
    ("hector arroba gmail", "hector@gmail.com"),
    ("m o n i c a arroba hotmail punto es", "monica@hotmail.es"),   # la «o» suelta no es ambigüedad
    ("ana punto garcía arroba gmail punto com", "ana.garcia@gmail.com"),
    ("pedro guion bajo ruiz uno dos arroba outlook punto com", "pedro_ruiz12@outlook.com"),
    ("prueba@gmail.com.", "prueba@gmail.com"),
    ("Prueba+uno@example.invalid", "Prueba+uno@example.invalid"),    # lo ya escrito conserva mayúsculas
])
def test_email_en_los_formatos_habituales(dicho, esperado):
    assert valor("email", dicho) == esperado


@pytest.mark.parametrize("dicho", ["prueba gmail punto com", "hector arroba arroba gmail", "hola"])
def test_email_no_inventa_lo_que_no_se_dijo(dicho):
    assert valor("email", dicho) is None


@pytest.mark.parametrize("dicho", [
    "612345678", "6 1 2, 3 4 5, 6 7 8", "612 34 56 78", "seis uno dos tres cuatro cinco seis siete ocho",
])
def test_telefono_en_los_formatos_habituales(dicho):
    assert valor("telefono", dicho) == "612345678"
