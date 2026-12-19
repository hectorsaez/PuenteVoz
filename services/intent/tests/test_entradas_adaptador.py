"""Lo que el adaptador de compra de entradas lee de la página (igual en el clon y en la web real)."""
import pytest

from resolver_pagina.entradas import id_tipo, mes_del_calendario, tipos_de_la_tabla
from resolver_pagina.inscripcion import NavegadorMunicipal


def test_mes_del_calendario_en_castellano_y_en_valenciano():
    assert mes_del_calendario("Diciembre 2026") == (2026, 12)
    assert mes_del_calendario("Enero 2027") == (2027, 1)
    assert mes_del_calendario("Desembre 2026") == (2026, 12)
    assert mes_del_calendario("Març 2027") == (2027, 3)
    assert mes_del_calendario("Lo que sea") is None


def test_id_del_tipo():
    assert id_tipo("Individual") == "individual"
    assert id_tipo("Mayores de 65") == "mayores"
    assert id_tipo("Reducida") == "reducida"


def test_tipos_como_los_de_la_web_real():
    """Filas leídas de la web real el 18/12/2026 (Museo de la Semana Santa Marinera, en castellano)."""
    filas = [
        {"nombre": "Individual", "resto": ["(Se elegirá hora en el paso siguiente)"], "precio": 0.0, "entrada": "s1",
         "min": 0, "max": 50, "valores": list(range(1, 61))},
        {"nombre": "Grupos", "resto": ["(Se elegirá hora en el paso siguiente) (Entrada para grupos)",
                                       "Mínimo 10 personas"], "precio": 0.0, "entrada": "s2",
         "min": 10, "max": 300, "valores": list(range(10, 311))},
    ]
    individual, grupos = tipos_de_la_tabla(filas)
    assert (individual["id"], individual["minimo"], individual["maximo"]) == ("individual", 1, 50)  # max manda
    assert (grupos["id"], grupos["minimo"], grupos["maximo"], grupos["nota"]) == ("grupos", 10, 300,
                                                                                    "Mínimo 10 personas")
    assert grupos["detalle"] == "(Se elegirá hora en el paso siguiente) (Entrada para grupos)"
    assert individual["entrada"] == "s1"


def test_la_web_real_solo_si_se_pide_y_nunca_con_el_clon():
    assert not NavegadorMunicipal().compra_entradas
    assert NavegadorMunicipal(museos_real=True).compra_entradas
    with pytest.raises(ValueError):
        NavegadorMunicipal(clon_museos="http://127.0.0.1:8765", museos_real=True)


def test_con_la_web_real_solo_se_abren_compras_de_museos():
    nav = NavegadorMunicipal(museos_real=True)
    try:
        for url in ("https://www.valencia.es/apuntate-online/actividades.xhtml",
                    "https://museosvalencia.omesa.es.ejemplo.invalid/apps/tickets/tickets.php?c=12",
                    "http://museosvalencia.omesa.es/apps/tickets/tickets.php?c=12"):
            with pytest.raises(ValueError):
                nav.abrir_entradas(url, "prueba")
    finally:
        nav.cerrar()
