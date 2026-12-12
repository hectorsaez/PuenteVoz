"""Regresión de fuentes, preferencias y detalles del catálogo de mayores."""

from datetime import date
from pathlib import Path

import pytest

from extractor import Extractor
from recomendar import cargar_catalogo, compatible_ubicacion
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


def test_yoga_cerrado_responde_sin_pedir_zona_ni_presentarlo_como_abierto():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero hacer yoga en Valencia")
    assert r.motivo == "plazo_cerrado" and r.propuesta is None
    assert s.filtros == {"municipio": "València"}
    assert not s.preferencia_pendiente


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
    campanar = next(a for a in actividades if a.get("centro_id") == 9 and a["actividad_tipo_id"] == "yoga")
    return [*actividades, {**datos, "id": "yoga_por_la_manana", "horarios": ["Lunes a las 10:30"]},
            {**datos, "id": "yoga_por_la_tarde", "horarios": ["Lunes a las 17:00"]},
            {**campanar, "id": "yoga_campanar", "estado_inscripcion": "abierta",
             "fecha_apertura_inscripcion": datos["fecha_apertura_inscripcion"],
             "fecha_limite_inscripcion": datos["fecha_limite_inscripcion"],
             "horarios": ["Lunes a las 17:00"]}]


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
    assert r.motivo == "sin_oferta_categoria" and r.propuesta is None


def test_cultura_es_una_categoria_y_solo_recomienda_ofertas_abiertas_compatibles():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer una actividad").motivo == "pedir_tipo_actividad"
    assert g.procesar(s, "cultura").propuesta.tipo == "circo_navidad"
    assert s.filtros == {"categoria_actividad": "cultura"}

    sin_oferta = g.procesar(s, "En Ruzafa")
    assert s.filtros["zona"] == "Russafa"
    assert sin_oferta.motivo == "sin_oferta_categoria" and sin_oferta.propuesta is None
    assert "otro barrio" in sin_oferta.texto
    assert g.procesar(s, "Cualquier horario").motivo == "pedir_ubicacion"
    assert s.filtros["zona"] == "Russafa"

    oferta = g.procesar(s, "Cualquier zona")
    assert oferta.estado == Estado.ESPERA_ACEPTACION and oferta.propuesta.tipo == "circo_navidad"
    assert "Pío Baroja, 82" in oferta.texto
    assert s.filtros == {"categoria_actividad": "cultura"}
    assert g.procesar(s, "No").motivo == "sin_oferta_categoria"


@pytest.mark.parametrize("respuesta,zona", [
    ("Benimaclet", "Benimaclet"), ("En Beni Maclet", "Benimaclet"), ("En Benimaclé", "Benimaclet"),
    ("Ruzafa", "Russafa"), ("En Russafa", "Russafa"), ("En el barrio de Ruzafa", "Russafa"),
    ("La Malvarrosa", "La Malva-rosa"), ("Cerca del Cabañal", "El Cabanyal-el Canyamelar"),
    ("Nou Benicalap", "Benicalap"),
])
def test_variantes_de_barrios_en_respuestas_y_en_peticiones(respuesta, zona):
    e = Extractor()
    turno = e.extraer(respuesta, "proporcionar_preferencia", campo_esperado="ubicacion")
    lugar = respuesta if respuesta.casefold().startswith(("en ", "cerca ")) else f"en {respuesta}"
    directa = e.extraer(f"Quiero hacer yoga {lugar}", "solicitar_actividad")
    assert turno.filtros == directa.filtros == {"zona": zona}


def test_una_zona_no_reconocida_deja_pendiente_la_pregunta():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga").motivo == "pedir_ubicacion"
    aclaracion = g.procesar(s, "Benipark")
    assert aclaracion.motivo == "pedir_ubicacion" and aclaracion.propuesta is None
    assert "código postal" in aclaracion.texto and not s.filtros
    assert g.procesar(s, "Me viene mejor Benimaclet").motivo == "pedir_horario"
    assert s.filtros["zona"] == "Benimaclet"


def test_categoria_y_zona_en_un_turno_y_cambio_de_categoria_durante_la_busqueda():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer una actividad en Benimaclet").motivo == "pedir_tipo_actividad"
    assert g.procesar(s, "Cultura en Benimaclet").motivo == "sin_oferta_categoria"
    assert s.filtros == {"categoria_actividad": "cultura", "zona": "Benimaclet"}
    assert g.procesar(s, "Deporte en Campanar por la tarde").propuesta.id == "yoga_campanar"
    assert s.filtros == {"categoria_actividad": "deporte", "zona": "Campanar", "horario": "tarde"}


def test_una_zona_sin_oferta_se_puede_omitir_o_corregir_sin_perder_yoga():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga en el código postal 46016 por la tarde").motivo == "sin_oferta_ubicacion"
    r = g.procesar(s, "No, mejor en Campanar")
    assert r.propuesta.id == "yoga_campanar"
    assert s.filtros == {"horario": "tarde", "zona": "Campanar"}
    assert g.procesar(s, "Cualquier zona").propuesta.id == "yoga_por_la_tarde"
    assert s.filtros == {"horario": "tarde"}
    assert s.peticion == "quiero hacer yoga"


def test_una_ciudad_distinta_no_se_sustituye_por_valencia():
    g = sistema(cargar_catalogo(CATALOGO))
    g.recomendador = g.recomendador.catalogo
    s = g.crear_sesion()
    resultado = g.procesar(s, "Quiero ir al circo en Alboraya")
    assert resultado.motivo == "sin_oferta_ubicacion" and resultado.propuesta is None
    assert s.filtros == {"municipio": "Alboraia"}
    assert g.procesar(s, "Mejor en Valencia").propuesta.tipo == "circo_navidad"


def test_pedir_un_barrio_admite_otras_sedes_y_pedir_un_centro_lo_acota():
    a = {"centro_id": 88, "centro_nombre": "Sede nueva", "zona": "Ruzafa"}
    e = Extractor()
    barrio = e.extraer("Quiero un taller en Russafa", "solicitar_actividad")
    centro = e.extraer("Quiero un taller en el centro de Russafa", "solicitar_actividad")
    assert barrio.filtros == {"zona": "Russafa"} and compatible_ubicacion(a, barrio.filtros)
    assert centro.filtros == {"centro_id": 43} and not compatible_ubicacion(a, centro.filtros)


def test_codigo_postal_dictado_en_la_misma_peticion():
    e = Extractor()
    r = e.extraer("Quiero un taller en el código postal cuatro seis cero cero seis por la mañana",
                  "solicitar_actividad")
    assert r.filtros == {"codigo_postal": "46006", "horario": "mañana"}
    assert r.consulta == "quiero un taller"


def test_una_visita_da_el_destino_y_distingue_el_centro_asociado():
    catalogo = cargar_catalogo(CATALOGO)
    visita = next(a for a in catalogo if a["id"] == "cmapm_visita_peniscola_06_2026-11-24")
    visita.update(estado_inscripcion="abierta", fecha_apertura_inscripcion="2026-12-01",
                  fecha_limite_inscripcion="2026-12-28", fecha_inicio="2026-12-28")
    g = sistema(catalogo)
    s = g.crear_sesion()
    propuesta = g.procesar(s, "Cultura en Benimaclet")
    assert "Se realiza en Peñíscola" in propuesta.texto
    assert "El centro asociado es Benimaclet" in propuesta.texto
    assert g.procesar(s, "¿Dónde es?").propuesta.destino == "Peñíscola"


def test_dos_eventos_fuera_de_los_centros_pueden_distinguirse_por_zona():
    catalogo = cargar_catalogo(CATALOGO)
    circo = next(a for a in catalogo if a["actividad_tipo_id"] == "circo_navidad")
    catalogo.extend([{**circo, "id": "acto_a", "zona": "Tormos", "distrito": "La Saïdia"},
                     {**circo, "id": "acto_b", "zona": "Russafa", "distrito": "L'Eixample"}])
    g = sistema(catalogo)
    s = g.crear_sesion()
    assert g.procesar(s, "Cultura").motivo == "pedir_ubicacion"
    assert g.procesar(s, "En la Zaidía").propuesta.id == "acto_a"


def test_distrito_distingue_barrio_y_ficha_de_centro_sin_perder_actividad():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    oferta = g.procesar(s, "Cultura por Nou Campanar")
    assert oferta.propuesta.tipo == "circo_navidad"
    assert s.filtros["distrito"] == "Campanar"
    sin_oferta = g.procesar(s, "Barrio de Campanar")
    assert sin_oferta.motivo == "sin_oferta_categoria" and "en Campanar" in sin_oferta.texto
    assert s.filtros == {"categoria_actividad": "cultura", "zona": "Campanar"}
    assert g.procesar(s, "Mejor en el distrito de Campanar").propuesta.tipo == "circo_navidad"
