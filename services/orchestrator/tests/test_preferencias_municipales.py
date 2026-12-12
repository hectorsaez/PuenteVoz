"""Regresión de fuentes, preferencias y detalles del catálogo de mayores."""

from datetime import date
from pathlib import Path

from extractor import Extractor
from recomendar import cargar_catalogo
from orquestador.adaptadores import Calibracion, RecomendadorCompuesto, RecomendadorE5
from orquestador.gestor import Estado, Orquestador, Prediccion


CATALOGO = Path(__file__).resolve().parents[3] / "datasets/actividades/catalogo_cmapm.json"
HOY = date(2026, 12, 12)


class ModeloConversacion:
    def clasificar(self, texto, contexto):
        # Un nombre corto de centro o un código postal pueden quedar sin intención en BETO.
        if texto.casefold().startswith("quiero"):
            return Prediccion("solicitar_actividad", .99)
        return Prediccion("intencion_desconocida", .5)


class Motor:
    backend = "e5"

    def __init__(self, actividades):
        self.actividades = actividades

    def puntuar(self, peticion):
        # Yoga gana por coincidencia explícita incluso si el índice está por debajo del umbral.
        return [.80 if a["actividad_tipo_id"] == "yoga" else .78 for a in self.actividades]


class WebInesperada:
    def buscar(self, *args):
        raise AssertionError("Una ficha oficial o un plazo conocido deben resolver la consulta antes de la web")


def sistema(actividades):
    rec = RecomendadorE5(Motor(actividades), Calibracion(.8377, .0145), reloj=lambda: HOY)
    return Orquestador(ModeloConversacion(), RecomendadorCompuesto(rec, WebInesperada()),
                       extractor=Extractor(), reloj=lambda: HOY)


def test_yoga_pregunta_por_zona_y_no_presenta_el_programa_cerrado_como_abierto():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero hacer yoga en Valencia")
    assert r.motivo == "pedir_ubicacion" and "código postal" in r.texto
    r = g.procesar(s, "En Benimaclet")
    assert s.filtros["centro_id"] == 6 and s.peticion == "Quiero hacer yoga en Valencia"
    assert r.motivo == "plazo_cerrado" and r.propuesta is None


def test_circo_directo_da_direccion_y_hora_del_catalogo_sin_preguntar_por_centro():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero ir al circo")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta is not None
    assert "Pío Baroja, 82" in r.texto and "16:30" in r.texto
    assert "17/12/2026" in r.texto
    assert r.como_dict()["propuesta"]["direccion"] == r.propuesta.direccion


def yoga_abierto():
    actividades = cargar_catalogo(CATALOGO)
    yoga = next(a for a in actividades if a.get("centro_id") == 6 and a["actividad_tipo_id"] == "yoga")
    datos = {**yoga, "estado_inscripcion": "abierta", "fecha_apertura_inscripcion": "2026-12-01",
             "fecha_limite_inscripcion": "2026-12-28", "descripcion": "Sesión de yoga en grupo.",
             "fecha_inicio": "2026-12-14"}
    return [*actividades, {**datos, "id": "yoga_por_la_manana", "horarios": ["Lunes a las 10:30"]},
            {**datos, "id": "yoga_por_la_tarde", "horarios": ["Lunes a las 17:00"]}]


def test_codigo_postal_y_turno_eligen_la_oferta_y_muestran_sus_datos():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga").motivo == "pedir_ubicacion"
    assert g.procesar(s, "cuatro seis cero dos cero").motivo == "pedir_horario"
    oferta = g.procesar(s, "Quiero ir por la tarde")
    assert s.filtros == {"codigo_postal": "46020", "horario": "tarde"}
    assert oferta.propuesta.id == "yoga_por_la_tarde"
    assert all(t in oferta.texto for t in ("Benimaclet", "Emili Baró", "17:00", "gratuita", "Sesión de yoga en grupo"))
    assert g.procesar(s, "¿A qué hora es?").motivo == "detalle_actividad"
    lugar = g.procesar(s, "¿Dónde es?")
    assert "Emili Baró" in lugar.texto and lugar.estado == Estado.ESPERA_ACEPTACION


def test_preferencias_ya_dichas_se_aplican_y_las_opcionales_se_pueden_omitir():
    g = sistema(yoga_abierto())
    directa = g.procesar(g.crear_sesion(), "Quiero hacer yoga en Benimaclet por la mañana")
    assert directa.propuesta.id == "yoga_por_la_manana"

    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga").motivo == "pedir_ubicacion"
    assert g.procesar(s, "Cualquier zona").motivo == "pedir_horario"
    r = g.procesar(s, "Cualquier horario")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.tipo == "yoga"


def test_cambio_a_otra_actividad_mientras_se_pregunta_el_lugar():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga").motivo == "pedir_ubicacion"
    r = g.procesar(s, "Quiero ir al circo")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.tipo == "circo_navidad"
    assert not s.preferencia_pendiente and not s.filtros


def test_peticion_general_de_centros_conserva_el_ambito_al_elegir_categoria():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer una actividad en un centro para mayores").motivo == "pedir_tipo_actividad"
    r = g.procesar(s, "Algo de cultura")
    assert s.filtros["solo_cmapm"] is True
    assert r.motivo == "pedir_ubicacion" and r.propuesta is None
