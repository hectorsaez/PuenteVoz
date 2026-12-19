"""Síes con más palabras según la pregunta (afirmaciones.es_si_en), y dudas que nunca lo son."""
import pytest
from orquestador.afirmaciones import es_si_en
SI = {"aceptacion": ["Sí, sácame la entrada.", "Eso es, quiero ir.", "Justo ese, sí.", "Sí, ese museo.", "Sí, me apetece.",
                     "Sí, ese es.", "Hombre, sí, ese es, ¿vale?", "sii ese museo", "Claro, quiero ir."],
      "apertura": ["Sí, hazlo.", "Sí, ábrela.", "Claro que sí.", "Venga, sí.", "Sí, adelante."],
      "permiso": ["Sí, te los doy.", "Sí, usa mis datos.", "Hombre, sí, te los doy, ¿sabes lo que te digo?"],
      "dato": ["Sí, así es.", "Exacto.", "Sí, está bien.", "Hija, correcto, hija."],
      "declaracion": ["Vale, lo acepto.", "Sí, estoy de acuerdo.", "Sí, lo he leído.", "Acepto."],
      "compra": ["Sí, confírmalo.", "Venga, sí, cómpralas.", "Sí, sácalas.", "Adelante."]}
NO = {"aceptacion": ["Sí, pero otro museo.", "No, ese no.", "Sí, quiero ir al Museo Fallero.", "Sí... no, espera.",
                     "Quiero ir mañana.", "Sí, para el martes.", "No sé."],
      "apertura": ["Uy, no sé, déjame pensarlo.", "Sí... espera, no, mejor no.", "Ahora no, gracias.", "Bueno, no, otro rato."],
      "permiso": ["Sí, creo.", "No, no uses mis datos.", "Sí, pero solo el correo."],
      "dato": ["No, está mal.", "Sí, pero falta una letra.", "Casi."],
      "declaracion": ["No lo he leído.", "Sí, pero no lo entiendo."],
      "compra": ["Sí... no, espera, que no.", "Uy, no, espera.", "No sé, mejor no la compres aún.", "Para, no la compres.",
                 "Hmm, no, todavía no.", "Sí, cómpralas para el martes.", "Cambia la hora, mejor a las seis."]}


@pytest.mark.parametrize("pregunta,texto", [(k, t) for k, l in SI.items() for t in l])
def test_es_si(pregunta, texto):
    assert es_si_en(pregunta, texto)


@pytest.mark.parametrize("pregunta,texto", [(k, t) for k, l in NO.items() for t in l])
def test_no_es_si(pregunta, texto):
    assert not es_si_en(pregunta, texto)


def test_sin_pregunta_pendiente_nunca_es_si():
    assert not es_si_en(None, "Sí, cómpralas.")


def test_un_si_de_una_pregunta_no_vale_en_otra():
    assert not es_si_en("compra", "Sí, te los doy.")
    assert not es_si_en("permiso", "Sí, cómpralas.")
