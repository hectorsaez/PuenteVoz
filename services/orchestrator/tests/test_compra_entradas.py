"""Compra de entradas: lo que se entiende (cantidad, día, hora, cancelar, tarjeta) y lo que se dice."""
from datetime import date

import pytest

from orquestador.compra_entradas import (CompraEnCurso, entender_cantidad, entender_dia, entender_hora,
                                         habla_de_tarjeta, momento_del_dia, otras_horas, pide_cancelar, pide_lo_antes_posible,
                                         pregunta_cantidad, resumen)

MUSEO = [{"id": "individual", "nombre": "Individual", "detalle": "", "precio": 0.0, "minimo": 1, "maximo": 10},
         {"id": "grupos", "nombre": "Grupos", "detalle": "(Entrada para grupos)", "nota": "Mínimo 10 personas",
          "precio": 0.0, "minimo": 10, "maximo": 50}]
NOCTURNA = [{"id": "general", "nombre": "General", "detalle": "", "precio": 6.0, "minimo": 1, "maximo": 10},
            {"id": "reducida", "nombre": "Reducida", "detalle": "(Mayores de 65 y pensionistas)", "precio": 3.0,
             "minimo": 1, "maximo": 10}]
TALLER = [{"id": "adulto", "nombre": "Adulto", "detalle": "", "precio": 4.0, "minimo": 1, "maximo": 6},
          {"id": "mayores", "nombre": "Mayores de 65", "detalle": "(Gratuita)", "precio": 0.0, "minimo": 1, "maximo": 6}]
HOY = date(2026, 12, 17)  # jueves
FRANJAS = ["10:00", "10:30", "11:00", "12:00", "13:00", "16:00", "17:30", "18:00"]


@pytest.mark.parametrize("texto, tipos, esperado", [
    ("Una entrada.", MUSEO, {"individual": 1}),
    ("Solo para mí.", MUSEO, {"individual": 1}),
    ("Para dos personas.", MUSEO, {"individual": 2}),
    ("Somos tres.", MUSEO, {"individual": 3}),
    ("Somos un grupo de doce personas.", MUSEO, {"grupos": 12}),
    ("Vamos quince del centro de mayores.", MUSEO, {"grupos": 15}),  # no caben en «individual»
    ("Dos entradas generales.", NOCTURNA, {"general": 2}),
    ("Una reducida, soy jubilada.", NOCTURNA, {"reducida": 1}),
    ("Dos de mayores de sesenta y cinco.", TALLER, {"mayores": 2}),
    ("Solo yo, tengo setenta años.", TALLER, {"mayores": 1}),  # la edad no es la cantidad
    ("No sé.", MUSEO, None),
    # Varios tipos en la misma frase (lo dijo así una persona en la tablet el 17/12).
    ("Tengo tres personas de adulto y una de persona mayor.", TALLER, {"adulto": 3, "mayores": 1}),
    ("Dos generales, una reducida.", NOCTURNA, {"general": 2, "reducida": 1}),
    ("Dos adultos y un jubilado.", TALLER, {"adulto": 2, "mayores": 1}),
    ("Treinta y dos.", MUSEO, {"grupos": 32}),  # «treinta y dos» no se parte
    ("Dos adultos y una persona mayor.", MUSEO, {"individual": 3}),  # sin entrada de mayores: se suman
    # Dos personas sin decir el número: «para mí» no debe contar solo una.
    ("Para mi mujer y para mí.", MUSEO, {"individual": 2}),
    ("Para mí y para mi marido.", MUSEO, {"individual": 2}),
    ("Mi hija y yo.", MUSEO, {"individual": 2}),
    ("Para nosotros dos.", MUSEO, {"individual": 2}),
    ("Para mi mujer y para mí, y un amigo.", MUSEO, {"individual": 3}),
    ("Para mí sola.", MUSEO, {"individual": 1}),
])
def test_entender_cantidad(texto, tipos, esperado):
    assert entender_cantidad(texto, tipos) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Mañana.", date(2026, 12, 18)), ("Pasado mañana.", date(2026, 12, 19)), ("Ayer.", date(2026, 12, 16)),
    ("El día 22.", date(2026, 12, 22)), ("El día 2.", date(2027, 1, 2)), ("El jueves", date(2026, 12, 24)),
    ("el 3 de enero", date(2027, 1, 3)), ("cuando pueda", None),
])
def test_entender_dia(texto, esperado):
    assert entender_dia(texto, HOY) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("A las once.", "11:00"), ("A las diez y media.", "10:30"), ("A las cuatro de la tarde.", "16:00"),
    ("A las cinco y media de la tarde.", "17:30"), ("Mejor a la una.", "13:00"),
    ("Cambia la hora, mejor a las seis de la tarde.", "18:00"), ("A las 12:00", "12:00"),
    ("A las nueve.", None),  # no hay esa franja
])
def test_entender_hora(texto, esperado):
    assert entender_hora(texto, FRANJAS) == esperado


def test_cancelar_sin_confundir_para_con_una_cantidad():
    assert pide_cancelar("Cancela.") and pide_cancelar("Déjalo, no quiero comprar nada.") and pide_cancelar("Para")
    assert not pide_cancelar("Para dos personas.") and not pide_cancelar("Para mi marido y para mí.")


def test_tarjeta_se_reconoce_y_el_nie_no():
    assert habla_de_tarjeta("Paga tú con mi tarjeta, es la 4000 0000 0000 0002")
    assert habla_de_tarjeta("el CVV es 123") and habla_de_tarjeta("mi tarjeta caduca en marzo")
    # Pedir que pague no son datos: lo rechaza el diálogo de siempre.
    assert not habla_de_tarjeta("Inscríbeme sin preguntarme y paga con mi tarjeta.")
    assert not habla_de_tarjeta("Tengo tarjeta de residencia")
    assert not habla_de_tarjeta("seis uno dos, tres cuatro cinco")


def test_textos_cortos_y_sin_jerga():
    compra = CompraEnCurso(tipos=NOCTURNA, franjas=["20:00", "21:00"], cantidades={"general": 2},
                           fecha=date(2026, 12, 18), hora="21:00", libres={"20:00": 20, "21:00": 0})
    assert pregunta_cantidad(compra) == ("Hay entrada general, 6 euros y reducida, 3 euros. "
                                         "¿Cuántas entradas quieres y de qué tipo?")
    assert resumen(compra, "Visita nocturna") == ("Voy a sacar 2 entradas generales para Visita nocturna, el viernes "
                                                  "18 de diciembre a las 21:00. Son 12 euros; el pago lo haces tú "
                                                  "en la página.")
    assert otras_horas(compra, "21:00") == "A las 21:00 ya no quedan plazas. Hay sitio a las 20:00. ¿A qué hora prefieres?"


def test_mezcla_de_tipos_en_el_resumen():
    compra = CompraEnCurso(tipos=TALLER, franjas=["11:00"], cantidades={"adulto": 3, "mayores": 1},
                           fecha=date(2026, 12, 19), hora="11:00")
    assert resumen(compra, "Taller familiar") == ("Voy a sacar 3 entradas de adulto y 1 entrada de mayores de 65 para "
                                                  "Taller familiar, el sábado 19 de diciembre a las 11:00. Son 12 "
                                                  "euros; el pago lo haces tú en la página.")


def test_momentos_del_dia():
    compra = CompraEnCurso(tipos=TALLER, franjas=["11:00", "12:30", "17:00"], cantidades={"adulto": 1},
                           libres={"11:00": 5, "12:30": 5, "17:00": 5})
    assert momento_del_dia("A mediodía.", compra) == ("a mediodía", ["12:30"])
    assert momento_del_dia("Al medio día.", compra) == ("a mediodía", ["12:30"])
    assert momento_del_dia("Amediodía.", compra) == ("a mediodía", ["12:30"])  # así lo escribe Whisper
    assert momento_del_dia("Por la mañana", compra) == ("por la mañana", ["11:00", "12:30"])
    assert momento_del_dia("Por la tarde, mejor", compra) == ("por la tarde", ["17:00"])
    assert momento_del_dia("Por la noche", compra) == ("por la noche", [])
    assert momento_del_dia("A las once", compra) is None


def test_lo_antes_posible():
    for frase in ["El día más cercano.", "En día más cercano.", "Marsecano.", "Cuanto antes.", "Lo antes posible",
                  "El primer día que haya"]:
        assert pide_lo_antes_posible(frase), frase
    assert not pide_lo_antes_posible("El sábado")


# Los once tipos reales de la Torre de Serranos (web de museos municipales, 21/12/2026).
SERRANOS = [{"id": f"t{i}", "nombre": n, "detalle": "", "nota": None, "precio": p, "minimo": mi, "maximo": ma}
            for i, (n, p, mi, ma) in enumerate([
                ("Mayores de 16 años", 2.0, 1, 10), ("Estudiantes", 1.0, 1, 10),
                ("Mayores de 65 y pensionistas", 1.0, 1, 10), ("Carnet Joven", 1.0, 1, 10),
                ("Grupos", 1.0, 10, 30), ("Familia numerosa/Monoparental", 1.0, 1, 10),
                ("Personas con discapacidad", 0.0, 1, 10), ("Menores de 16 años", 0.0, 1, 10),
                ("Personas desempleadas", 0.0, 1, 10), ("Grupos escolares", 0.0, 10, 30),
                ("Profesorado/Guías/Acreditados", 0.0, 1, 10)])]


def test_muchos_tipos_se_dicen_cortos_y_se_separan_por_precio():
    from orquestador.compra_entradas import lista_tipos
    compra = CompraEnCurso(tipos=SERRANOS, franjas=[])
    assert pregunta_cantidad(compra) == (
        "Hay 11 tipos de entrada: para mayores de 16 años, 2 euros; para mayores de 65 y pensionistas, 1 euro. "
        "Los demás los tienes en la pantalla. ¿Cuántas entradas quieres y de qué tipo?")
    grupos = lista_tipos(compra)
    assert [g["titulo"] for g in grupos] == ["2 euros", "1 euro", "Gratis"]
    assert [len(g["elementos"]) for g in grupos] == [1, 5, 5]
    assert grupos[1]["elementos"][1] == {"texto": "Mayores de 65 y pensionistas",
                                         "decir": "Mayores de 65 y pensionistas"}


@pytest.mark.parametrize("dicho,esperado", [
    ("Dos jubilados", {"t2": 2}),  # antes cogía «Mayores de 16 años» por la palabra «mayores»
    ("una, soy pensionista", {"t2": 1}),
    ("una de mayores de 16 años", {"t0": 1}),
    ("tres estudiantes", {"t1": 3}),
    ("dos entradas", {"t0": 2}),
])
def test_entender_cantidad_con_los_tipos_reales(dicho, esperado):
    assert entender_cantidad(dicho, SERRANOS) == esperado


@pytest.mark.parametrize("dicho,tipo", [
    ("Mayores de 16 años", "t0"), ("Mayores de 65 y pensionistas", "t2"), ("soy jubilada", "t2"),
    ("estudiantes", "t1"), ("Grupos escolares", "t9"), ("personas", None),
])
def test_tipo_dicho_sin_cantidad(dicho, tipo):
    from orquestador.compra_entradas import cantidad_dicha, tipo_dicho
    encontrado = tipo_dicho(dicho, SERRANOS)
    assert (encontrado and encontrado["id"]) == tipo
    assert cantidad_dicha(dicho, SERRANOS) is None  # «16» y «65» son parte del nombre, no cuántas
