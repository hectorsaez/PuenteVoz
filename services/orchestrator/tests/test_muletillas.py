"""Muletillas en los bordes de lo dicho (orquestador/muletillas.py)."""
import pytest

from orquestador.muletillas import es_si_hablado, quitar_muletillas


@pytest.mark.parametrize(("dicho", "limpio"), [
    ("Pues, sí, ¿eh?", "Sí."),
    ("Bueno, pues sí, sí, o sea.", "Sí."),
    ("Eh... sí, lo he leído, ¿sabes?", "Sí, lo he leído."),
    ("A ver, vale, quiero sacar la entrada...", "Vale, quiero sacar la entrada."),
    ("Mmm, ¿puedo ir a la visita nocturna?", "¿Puedo ir a la visita nocturna?"),
    ("Eh, mañana, mañana...", "Mañana."),
    ("A ver, el día 21, creo.", "El día 21."),
    ("Pues mira, Clara, o sea.", "Clara."),
])
def test_quita_las_muletillas_de_los_bordes(dicho, limpio):
    assert quitar_muletillas(dicho) == limpio


@pytest.mark.parametrize("duda", [
    "Sí... bueno, no, mejor no la abras todavía.",
    "Sí, sí... bueno, no, todavía no.",
    "Sí, bueno, no sé, eh, espera.",
])
def test_lo_de_en_medio_no_se_toca(duda):
    assert quitar_muletillas(duda) == duda


def test_creo_ante_un_permiso_es_una_duda():
    assert quitar_muletillas("O sea, sí, sí, creo.", permiso_pendiente=True) == "Sí, creo."
    assert quitar_muletillas("O sea, sí, sí, creo.") == "Sí."


@pytest.mark.parametrize("dicho", ["Mira Alba", "Bueno.", "Sí.", "Eh.", "Quiero ir al circo."])
def test_lo_que_no_lleva_muletillas_queda_igual(dicho):
    assert quitar_muletillas(dicho) == dicho


def test_dictando_no_se_juntan_cifras_repetidas():
    dicho = "O sea, seiscientos doce, treinta y cuatro, treinta y cuatro..."
    assert quitar_muletillas(dicho, dictando=True) == "Seiscientos doce, treinta y cuatro, treinta y cuatro."
    assert "treinta y cuatro, treinta y cuatro" in quitar_muletillas(dicho)


@pytest.mark.parametrize("si", ["Vale.", "Ok", "OK.", "Okey, vale.", "Sí, claro.", "Venga, adelante.", "Ya, vale.",
                                "Sí, ya.", "Claro que sí.", "De acuerdo.", "Vale, sí, perfecto.", "Muy bien."])
def test_formas_de_decir_si(si):
    assert es_si_hablado(si) and es_si_hablado(si, permiso_pendiente=True)


@pytest.mark.parametrize("no_es_si", ["Vale, pero otro día.", "Ok, no.", "Ya no.", "Ya está.", "Bueno.", "Eso.",
                                      "Sí... bueno, no.", "Vale, yoga."])
def test_lo_que_no_es_un_si(no_es_si):
    assert not es_si_hablado(no_es_si) and not es_si_hablado(no_es_si, permiso_pendiente=True)


def test_ya_a_secas_no_autoriza_nada():
    assert es_si_hablado("Ya.") and not es_si_hablado("Ya.", permiso_pendiente=True)
