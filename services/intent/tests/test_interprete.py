"""Tests del intérprete: el clasificador real (rápido) y un resolver falso, sin red ni claves."""
import pytest

from clasificador_intenciones import Prediccion
from interprete import interpretar
from interprete import interprete as it

PAGINA = {"accion": "confirmar", "url": "https://x.es/inscripcion", "confianza": 0.7}


class ClasificadorFalso:
    def __init__(self, intencion, confianza=0.9):
        self.p = Prediccion(intencion, confianza)

    def clasificar(self, texto):
        return self.p


@pytest.fixture
def resolver():
    llamadas = []
    def falso(texto, ciudad_por_defecto=None):
        llamadas.append((texto, ciudad_por_defecto))
        return PAGINA
    falso.llamadas = llamadas
    return falso


def test_signup_llama_al_resolver_con_el_texto_original_y_la_ciudad(resolver):
    r = interpretar("Quiero apuntarme al maratón", "Valencia", clasificador=ClasificadorFalso("signup", 0.8), resolver=resolver)
    assert r == {"intencion": "signup", "confianza": 0.8, "pagina": PAGINA}
    assert resolver.llamadas == [("Quiero apuntarme al maratón", "Valencia")]


@pytest.mark.parametrize("intencion", ["recommend", "otro"])
def test_otras_intenciones_no_llaman_al_resolver(resolver, intencion):
    r = interpretar("lo que sea", clasificador=ClasificadorFalso(intencion, 0.6), resolver=resolver)
    assert r == {"intencion": intencion, "confianza": 0.6}
    assert resolver.llamadas == []


def test_la_confianza_del_clasificador_no_se_mezcla_con_la_del_resolver(resolver):
    r = interpretar("x", clasificador=ClasificadorFalso("signup", 0.8), resolver=resolver)
    assert r["confianza"] == 0.8 and r["pagina"]["confianza"] == 0.7


def test_los_errores_del_resolver_se_propagan():
    def roto(texto, ciudad_por_defecto=None):
        raise RuntimeError("API caída")
    with pytest.raises(RuntimeError, match="API caída"):
        interpretar("x", clasificador=ClasificadorFalso("signup"), resolver=roto)


def test_con_el_clasificador_real(resolver):
    # frases claras de los ejemplos: la primera es signup, la segunda no debe llegar al resolver
    r = interpretar("quiero apuntarme a la charla de manana", resolver=resolver)
    assert r["intencion"] == "signup" and r["pagina"] == PAGINA and len(resolver.llamadas) == 1
    r = interpretar("hola hola me escucha usted", resolver=resolver)
    assert r["intencion"] == "otro" and "pagina" not in r and len(resolver.llamadas) == 1


def test_clasificador_por_defecto_se_entrena_una_sola_vez():
    it.clasificador_por_defecto.cache_clear()
    assert it.clasificador_por_defecto() is it.clasificador_por_defecto()
