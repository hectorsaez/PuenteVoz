"""El respaldo del dictado (Qwen + LoRA) solo pasa si cada cifra y cada letra salen de lo dicho.

Frases inventadas para estas pruebas: no vienen de los bancos de prueba, reserva ni Reserva 2.
"""
from unittest.mock import Mock

import pytest

from orquestador.dictado import ExtractorDictado
from orquestador.procedencia import cifras_dichas, sale_de_lo_dicho


@pytest.mark.parametrize(("dicho", "cifras"), [
    ("el mío es el cuarenta y seis mil uno", "46001"),
    ("seiscientos doce, treinta y cuatro, cincuenta y seis, setenta y ocho", "612345678"),
    ("Un momento, ahora sí: setenta y dos", "72"),
    ("doble cero treinta y cuatro", "0034"),
])
def test_cifras_dichas(dicho, cifras):
    assert cifras_dichas(dicho) == cifras


@pytest.mark.parametrize(("campo", "valor", "dicho"), [
    ("telefono", "612345678", "pues mira, el móvil mío es el seiscientos doce, treinta y cuatro, cincuenta y seis, setenta y ocho"),
    ("telefono", "612345678", "más treinta y cuatro seis uno dos tres cuatro cinco seis siete ocho"),
    ("codigo_postal", "46001", "el mío es el cuarenta y seis mil uno"),
    ("dni", "12345678Z", "doce treinta y cuatro cincuenta y seis setenta y ocho y zeta"),
    ("documento", "Y1234567L", "i griega uno dos tres cuatro cinco seis siete ele"),
    ("email", "maria.garcia@gmail.com", "maria punto garcia, Arrobajemail.com"),
    ("email", "mariagarcia@gmail.com", "a ver, apunta: maría garcía, todo junto, en gmail"),
    ("email", "maria85@hotmail.es", "maria ochenta y cinco arroba hotmail punto es"),
    ("email", "maria@gmail.com", "eme a erre i a arroba gmail punto con"),
    ("primer_apellido", "González", "Un momento, ahora sí: González"),
])
def test_valores_que_salen_de_lo_dicho(campo, valor, dicho):
    assert sale_de_lo_dicho(valor, dicho, campo)


@pytest.mark.parametrize(("campo", "valor", "dicho"), [
    # El caso real del 16/12: Qwen quitó una letra al nombre y se inventó el dominio.
    ("email", "maria.garci@arrobajmail.com", "maria punto garcia, Arrobajemail.com"),
    ("email", "maria85@hotmail.com", "maria ochenta y cinco arroba hotmail punto es"),
    ("email", "pepe@gmail.com", "maria arroba gmail punto com"),
    ("telefono", "612345678", "seis uno dos tres cuatro cinco seis siete ocho nueve"),  # sobra una cifra
    ("telefono", "612345679", "seis uno dos tres cuatro cinco seis siete ocho"),  # cambia una cifra
    ("codigo_postal", "46010", "cuarenta y seis cero"),  # completa cifras
    ("dni", "12345678Z", "doce, treinta y cuatro, cincuenta y seis, setenta y ocho"),  # letra no dicha
    ("documento", "X1234567L", "uno dos tres cuatro cinco seis siete ele"),  # falta la X
    ("primer_apellido", "Gonzálvez", "Un momento, ahora sí: González"),
])
def test_valores_que_no_salen_de_lo_dicho(campo, valor, dicho):
    assert not sale_de_lo_dicho(valor, dicho, campo)


def test_el_respaldo_no_puede_cambiar_el_correo_mal_oido():
    # Con dos arrobas las reglas no lo leen y pasa al modelo, que propone un correo que no se dijo.
    inferir = Mock(return_value='{"email": "maria.garci@arrobajmail.com"}')
    dicho = "maria punto garcia arroba arroba jemail punto com"
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado="email")
    inferir.assert_called_once()
    assert not resultado.datos


def test_el_respaldo_puede_resolver_el_correo_si_sale_de_lo_dicho():
    inferir = Mock(return_value='{"email": "maria.garcia@gmail.com"}')
    dicho = "maria punto garcia arroba arroba jemail punto com"
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado="email")
    assert resultado.datos == {"email": "maria.garcia@gmail.com"}


def test_el_respaldo_no_puede_anadir_cifras():
    inferir = Mock(return_value='{"telefono": "612345678"}')
    dicho = "Un momento, el seiscientos doce, treinta y cuatro, cincuenta y seis, setenta"
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado="telefono")
    inferir.assert_called_once()
    assert not resultado.datos


def test_el_respaldo_pasa_si_todo_sale_de_lo_dicho():
    inferir = Mock(return_value='{"telefono": "612345678"}')
    dicho = "pues mira, el móvil mío es el seiscientos doce, treinta y cuatro, cincuenta y seis, setenta y ocho"
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado="telefono")
    assert resultado.datos == {"telefono": "612345678"}


@pytest.mark.parametrize(("dicho", "salida", "valor"), [
    ("Unos setenta y dos", "72", "72"),
    ("Unos setenta y dos", "73", None),
])
def test_campos_numericos_del_formulario(dicho, salida, valor):
    inferir = Mock()
    inferir.extraer_campo = Mock(return_value='{"valor": "' + salida + '"}')
    assert ExtractorDictado(inferir).extraer_campo_formulario(dicho, "Edad", "number") == valor
