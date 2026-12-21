"""Datos dictados por voz: formatos con los que Whisper suele devolver DNI, teléfono y correo."""

from unittest.mock import Mock

import pytest
from extractor import Extractor
from orquestador.dictado import ExtractorDictado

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


@pytest.mark.parametrize("dicho", ["prueba empresa punto com", "hector arroba arroba gmail", "hola"])
def test_email_no_inventa_lo_que_no_se_dijo(dicho):
    assert valor("email", dicho) is None


@pytest.mark.parametrize(("dicho", "esperado"), [
    # Antes: «puesespepe_lopez@hotmail.es», «eldemaria.garciaquees@yluegogmail.comeso»…
    ("pues es pepe, guion bajo, lopez, arroba, hotmail, punto es", "pepe_lopez@hotmail.es"),
    ("el de maria punto garcia, que es arroba y luego jemail punto com, eso", "maria.garcia@gmail.com"),
    ("maria punto garcia, eh, arroba, eh, jota mail punto com", "maria.garcia@hotmail.com"),
    ("bueno, mmm, jose sesenta y dos arroba yahoo punto es, creo", "jose62@yahoo.es"),
    ("hache e ce te o erre arroba gmail punto com", "hector@gmail.com"),
    # Validador de museos (18/12): «…punto com, o sea» se quedaba como «…hotmail.comosea».
    ("bueno, pues elisa punto mir arroba hotmail punto com, o sea", "elisa.mir@hotmail.com"),
    ("o sea, elisa punto mir arroba hotmail punto com, ¿sabes?", "elisa.mir@hotmail.com"),
    ("maria punto garcia, o sea, arroba gmail punto com", "maria.garcia@gmail.com"),
])
def test_email_sin_las_muletillas_de_quien_dicta(dicho, esperado):
    assert valor("email", dicho) == esperado


def test_email_con_una_frase_tras_la_arroba_no_adivina_el_dominio():
    r = E.extraer("maria punto garcia arroba lo de google punto com", "proporcionar_dato", campo_esperado="email")
    assert not r.datos and "email_en_frase" in r.motivos


@pytest.mark.parametrize("dicho", [
    "612345678", "6 1 2, 3 4 5, 6 7 8", "612 34 56 78", "seis uno dos tres cuatro cinco seis siete ocho",
])
def test_telefono_en_los_formatos_habituales(dicho):
    assert valor("telefono", dicho) == "612345678"


@pytest.mark.parametrize("inicio", [
    "Era el anterior. Me rectifico: apunta ",
    "Antes te dije 623456789; me equivoqué. El bueno es ",
])
def test_dictado_contextual_resuelve_bloques_y_rectificaciones_sin_modelo(inicio):
    inferir = Mock()
    hibrido = ExtractorDictado(inferir)
    resultado = hibrido.extraer(
        inicio + "seiscientos doce, trescientos cuarenta y cinco, seiscientos setenta y ocho, gracias.",
        "proporcionar_dato", campo_esperado="telefono",
    )
    assert resultado.datos == {"telefono": "612345678"}
    assert resultado.requiere_confirmacion
    inferir.assert_not_called()


@pytest.mark.parametrize(("campo", "dicho"), [
    ("telefono", "No uses el 612345678, prefiero saltarlo"),
    ("telefono", "Mi código postal es 46010"),
    ("telefono", "No estoy seguro, creo que es 612345678"),
    ("telefono", "612345678 o 623456789"),
    ("telefono", "Mi vecino me ha dictado el suyo: 612345678"),
    ("telefono", "Quiero apuntarme a yoga"),
    ("telefono", "61234567"),
    ("dni", "12345678A"),
    ("documento", "Mi número de documento es 12345678"),
])
def test_abstenciones_y_datos_invalidos_quedan_fuera_del_respaldo(campo, dicho):
    inferir = Mock()
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado=campo)
    assert not resultado.datos
    inferir.assert_not_called()


@pytest.mark.parametrize("bruto", [
    None, '{"telefono": null}', '{"telefono": 612345678}', '{"codigo_postal": "46010"}',
    '{"telefono": "612345678", "telefono": "623456789"}', '{"telefono": "61234567"}',
    'Respuesta: {"telefono": "612345678"}',
])
def test_el_respaldo_descarta_salidas_invalidas_o_de_otro_campo(bruto):
    inferir = Mock(return_value=bruto)
    dicho = "Un momento, ahora sí: 612345678."
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado="telefono")
    inferir.assert_called_once_with(dicho, "telefono")
    assert not resultado.datos


def test_dictado_conserva_dni_sin_letra_y_no_usa_el_modelo_para_preferencias():
    inferir = Mock()
    hibrido = ExtractorDictado(inferir)
    assert hibrido.extraer("12345678", "proporcionar_dato", campo_esperado="dni").datos == {"dni": "12345678Z"}
    assert "codigo_postal" in hibrido.extraer("código postal 46010", "proporcionar_preferencia").filtros
    inferir.assert_not_called()


@pytest.mark.parametrize(("campo", "dicho", "valor"), [
    ("direccion_via", "Calle 9 de Octubre", "Calle 9 de Octubre"),
    ("direccion_via", "Av. del Cid, número 12, 3.º B", "Av. del Cid"),
    ("direccion", "Av. del Cid, número 12, 3.º B", "Av. del Cid, 12, 3.º B"),
    ("direccion_via", "Avenida", None),
    ("numero_via", "El número del portal es treinta y dos letra be", "32B"),
    ("numero_via", "sin número", "S/N"),
    ("numero_via", "12 o 14", None),
    ("numero_via", "12-14", None),
])
def test_dictado_de_domicilio_usa_la_casilla_esperada(campo, dicho, valor):
    inferir = Mock()
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado=campo)
    assert resultado.datos.get(campo) == valor
    inferir.assert_not_called()


@pytest.mark.parametrize(("campo", "dicho", "salida", "valor"), [
    ("edad", "Un momento, ahora sí: setenta y dos", "72", 72),
    ("localidad", "Un momento, ahora sí: Benetússer", "Benetússer", "Benetússer"),
    ("direccion", "Un momento, ahora sí: calle Mayor número cinco", "Calle Mayor 5", "Calle Mayor 5"),
    ("primer_apellido", "Un momento, ahora sí: González", "González", "González"),
    ("preferencia_contacto", "Un momento, ahora sí: por correo", "email", "email"),
    ("edad", "Un momento, ahora sí: ciento treinta", "130", None),
])
def test_nuextract_resuelve_y_valida_campos_fuera_del_banco(campo, dicho, salida, valor):
    inferir = Mock(return_value='{"' + campo + '": "' + salida + '"}')
    resultado = ExtractorDictado(inferir).extraer(dicho, "proporcionar_dato", campo_esperado=campo)
    inferir.assert_called_once_with(dicho, campo)
    assert resultado.datos.get(campo) == valor


@pytest.mark.parametrize(("dicho", "cp"), [
    ("cuarenta y seis mil diez", "46010"),  # validador de museos, 18/12
    ("cuarenta y seis mil ciento veinte", "46120"),
    ("mi código postal es tres mil uno", "03001"),
    ("cuarenta y seis cero diez", "46010"),  # por grupos, como antes
])
def test_codigo_postal_dicho_como_numero(dicho, cp):
    assert valor("codigo_postal", dicho) == cp


@pytest.mark.parametrize("dicho", ["cuarenta y seis mil mil", "noventa mil", "cuarenta y seis mil dos mil"])
def test_codigo_postal_con_mil_imposible(dicho):
    assert valor("codigo_postal", dicho) is None


@pytest.mark.parametrize("dicho", [
    "uno dos tres cuatro cinco seis ocho nueve uve doble",  # como se dice en España (validador, 18/12)
    "doce, treinta y cuatro, cincuenta y seis, ochenta y nueve, uve doble",
    "uno dos tres cuatro cinco seis ocho nueve doble uve",
    "uno dos tres cuatro cinco seis ocho nueve ve doble",
])
def test_dni_con_uve_doble(dicho):
    assert valor("dni", dicho) == "12345689W"


def test_una_uve_sola_no_es_uve_doble():
    assert valor("dni", "uno dos tres cuatro cinco seis ocho nueve uve") is None
