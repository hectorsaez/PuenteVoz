from pathlib import Path

import pytest

from extractor import Extractor
from geografia_valencia import DISTRITOS_POR_BARRIO, DISTRITOS_POR_CODIGO
from recomendar import cargar_catalogo, compatible_ubicacion


@pytest.fixture(scope="module")
def extractor():
    return Extractor()


@pytest.mark.parametrize("barrio", DISTRITOS_POR_BARRIO)
def test_extrae_cada_barrio_suelto_y_en_la_peticion(extractor, barrio):
    respuesta = extractor.extraer(barrio, "proporcionar_preferencia", campo_esperado="ubicacion")
    peticion = extractor.extraer(f"Quiero hacer yoga en el barrio de {barrio} por la tarde", "solicitar_actividad")
    assert respuesta.filtros == {"zona": barrio}
    assert peticion.filtros == {"zona": barrio, "horario": "tarde"}
    assert peticion.consulta == "quiero hacer yoga"


@pytest.mark.parametrize("codigo,distrito", DISTRITOS_POR_CODIGO.items())
def test_extrae_cada_distrito_por_nombre_y_numero(extractor, codigo, distrito):
    for frase in (f"En el distrito de {distrito}", f"Por el distrito número {codigo}"):
        respuesta = extractor.extraer(frase, "proporcionar_preferencia", campo_esperado="ubicacion")
        assert respuesta.filtros == {"distrito": distrito}


@pytest.mark.parametrize("frase,esperado", [
    ("Si puede ser, Torre Fiel", {"zona": "Torrefiel"}),
    ("En la Zaidía", {"distrito": "La Saïdia"}),
    ("Por el Ensanche", {"distrito": "L'Eixample"}),
    ("En el distrito número cuatro", {"distrito": "Campanar"}),
    ("En Nou Campanar", {"distrito": "Campanar"}),
    ("Mejor por la Vega Baja", {"zona": "La Bega Baixa"}),
    ("Quiero hacer yoga en Corts", {"zona": "En Corts"}),
    ("En las Casas de Bárcena", {"zona": "Les Cases de Bàrcena"}),
    ("Cerca de Faytanar", {"zona": "Faitanar"}),
    ("En el centro municipal para mayores", {"solo_cmapm": True}),
])
def test_aliases_y_preferencias_naturales(extractor, frase, esperado):
    respuesta = extractor.extraer(frase, "proporcionar_preferencia", campo_esperado="ubicacion")
    assert respuesta.filtros == esperado


def test_barrio_y_distrito_deben_ser_compatibles(extractor):
    r = extractor.extraer("En Orriols del distrito de Benicalap", "proporcionar_preferencia",
                          campo_esperado="ubicacion")
    assert r.estado == "aclaracion" and not r.filtros


def test_actividades_filtran_por_barrio_publicado_y_por_distrito():
    ruta = Path(__file__).resolve().parents[3] / "datasets" / "actividades" / "catalogo_cmapm.json"
    catalogo = cargar_catalogo(ruta)
    centros = {a["centro_id"]: a for a in catalogo if a.get("centro_id") is not None}
    assert len(centros) == 51 and all(a["zona"] in DISTRITOS_POR_BARRIO for a in centros.values())
    arniches = centros[1]
    assert compatible_ubicacion(arniches, {"zona": "Soternes", "distrito": "Olivereta"})
    assert not compatible_ubicacion(arniches, {"zona": "Nou Moles"})
    assert compatible_ubicacion(centros[48], {"distrito": "Campanar"})
    assert not compatible_ubicacion(centros[48], {"zona": "Campanar"})
    assert compatible_ubicacion(centros[48], {"zona": "San Pablo", "centro_id": 48})
