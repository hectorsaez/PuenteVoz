"""Regresión de fuentes, preferencias y detalles del catálogo de mayores."""

from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

from extractor import Extractor
from recomendar import cargar_catalogo, compatible_ubicacion
from orquestador.adaptadores import Calibracion, RecomendadorCompuesto, RecomendadorE5
from orquestador.gestor import Estado, Orquestador, Prediccion, Propuesta, ResultadoBusqueda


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


def sistema(actividades, *, categorias=None):
    rec = RecomendadorE5(Motor(actividades), Calibracion(.8377, .0145), reloj=lambda: HOY, categorias=categorias)
    return Orquestador(ModeloConversacion(), RecomendadorCompuesto(rec, WebInesperada()),
                       extractor=Extractor(), reloj=lambda: HOY)


def test_yoga_cerrado_responde_sin_pedir_zona_ni_presentarlo_como_abierto():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero hacer yoga en Valencia")
    assert r.motivo == "plazo_cerrado" and r.propuesta is None
    assert s.filtros == {"municipio": "València"}
    assert not s.preferencia_pendiente


def test_circo_directo_presenta_el_tema_y_la_fecha_y_conserva_la_ficha():
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero ir al circo")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta is not None
    assert "circo Wonderland" in r.texto and "28 de diciembre" in r.texto
    assert all(t not in r.texto for t in ("Pío Baroja, 82", "16:30", "17 de diciembre"))
    assert "Pío Baroja, 82" in r.como_dict()["propuesta"]["direccion"]
    assert "16:30" in g.procesar(s, "¿A qué hora es?").texto
    assert "hasta el 17 de diciembre" in g.procesar(s, "¿Hasta cuándo me puedo apuntar?").texto


def test_proveedores_privados_entran_solo_para_peticiones_relacionadas():
    actividades = cargar_catalogo(CATALOGO) + cargar_catalogo(CATALOGO.with_name("catalogo_formularios_municipales.json"))
    privados = cargar_catalogo(CATALOGO.with_name("catalogo_formularios_privados.json"))
    calibracion = Calibracion(.8377, .0145)
    original = RecomendadorE5(Motor(actividades), calibracion, reloj=lambda: HOY)
    ampliado = RecomendadorE5(Motor(actividades + privados), calibracion, reloj=lambda: HOY)
    filtros = {"municipio": "Alboraia"}

    assert ampliado.buscar("quiero ir al circo", filtros, set()) == original.buscar("quiero ir al circo", filtros, set())
    reserva = ampliado.buscar("quiero reservar una clase de pádel", filtros, set())
    assert reserva.motivo == "reserva_externa" and reserva.propuesta is None
    assert reserva.url_informacion == "https://www.padelalborayaindoor.com/classbooking/"


def test_yoga_en_manises_nombra_al_centro_privado():
    actividades = cargar_catalogo(CATALOGO)
    actividades.extend(cargar_catalogo(CATALOGO.with_name("catalogo_formularios_privados.json")))
    g = sistema(actividades)

    r = g.procesar(g.crear_sesion(), "Quiero hacer yoga en Manises")

    assert r.propuesta.entidad == "Saluda al Sol"
    assert r.texto == r.texto_voz == "Te propongo Clase de prueba de yoga en Saluda al Sol. ¿Te interesa?"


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
    assert "14 de diciembre" in oferta.texto
    assert all(t not in oferta.texto for t in ("Emili Baró", "17:00", "gratis", "Sesión de yoga en grupo"))
    assert "17:00" in g.procesar(s, "¿A qué hora es?").texto
    assert "Es gratis" in g.procesar(s, "¿Cuánto cuesta?").texto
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


@pytest.mark.parametrize("alternativa", ["Mejor en Patraix", "Patraix", "Cualquier zona"])
def test_sin_resultado_tras_indicar_municipio_mantiene_la_actividad(alternativa):
    extractor = Extractor()
    patraix = extractor.extraer("En Patraix", "proporcionar_preferencia", campo_esperado="ubicacion")
    assert patraix.filtros.keys() & {"zona", "centro_id"}
    oferta = Propuesta("planetario", "planetario", "Planetario", "Patraix", None,
                       "https://www.valencia.es/", None, .95)

    class RecomendadorPorZona:
        def __init__(self):
            self.consultas = []

        def buscar(self, peticion, filtros, tipos):
            self.consultas.append((peticion, filtros))
            if filtros == {"municipio": "València"}:
                return ResultadoBusqueda(None, "abstencion_semantica")
            return ResultadoBusqueda(oferta, "propuesta")

    recomendador = RecomendadorPorZona()
    gestor = Orquestador(ModeloConversacion(), recomendador, extractor=extractor, preguntar_ubicacion=True)
    sesion = gestor.crear_sesion()
    assert gestor.procesar(sesion, "Quiero ir al planetario").motivo == "pedir_ubicacion"
    assert gestor.procesar(sesion, "En València").motivo == "sin_oferta_ubicacion"
    peticion = sesion.peticion
    respuesta = gestor.procesar(sesion, alternativa)
    assert respuesta.estado == Estado.ESPERA_ACEPTACION and respuesta.propuesta == oferta
    esperados = {} if alternativa == "Cualquier zona" else patraix.filtros
    assert recomendador.consultas == [(peticion, {"municipio": "València"}), (peticion, esperados)]


@pytest.mark.parametrize("peticion,web_activa,destino,motivo", [
    ("Quiero entradas para las Nocturnas del Hemisfèric", True, "Hemisfèric", None),
    ("Quiero ir a la feria de grabado", True, "Pabellón de la Seda", None),
    ("Quiero ir a la feria de grabado", True, None, "pedir_ubicacion"),
    ("Quiero ir a la feria de grabado", False, "Pabellón de la Seda", "pedir_ubicacion"),
])
def test_la_web_evita_preguntar_el_barrio_solo_con_recinto_verificado(peticion, web_activa, destino, motivo):
    class RecomendadorConWeb:
        web = object() if web_activa else None

        def preferencias(self, consulta, filtros):
            return ("ubicacion",)

        def buscar(self, consulta, filtros, excluidos):
            return buscar(consulta, filtros, excluidos)

    portal = "https://example.org/programacion/actividad"
    oferta = Propuesta("web:" + portal, "web:" + portal, "Actividad", None, None,
                       portal, None, .8, destino=destino)
    buscar = Mock(return_value=ResultadoBusqueda(oferta, "propuesta"))
    gestor = Orquestador(ModeloConversacion(), RecomendadorConWeb(),
                         extractor=Extractor(), preguntar_ubicacion=True)
    sesion = gestor.crear_sesion()
    respuesta = gestor.procesar(sesion, peticion)
    assert respuesta.motivo == motivo
    if web_activa:
        buscar.assert_called_once_with(sesion.peticion, {}, set())
    else:
        buscar.assert_not_called()
    if motivo is None:
        assert respuesta.propuesta == oferta
        assert not sesion.ubicacion_preguntada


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
    assert "28 de diciembre" in oferta.texto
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
    assert resultado.motivo == "fuera_de_cobertura" and resultado.propuesta is None
    assert s.filtros == {"municipio": "Alboraia"}
    assert g.procesar(s, "Mejor en Valencia").propuesta.tipo == "circo_navidad"


def test_en_cualquier_zona_recupera_el_circo_tras_pedir_alboraya():
    g = sistema(cargar_catalogo(CATALOGO))
    g.recomendador = g.recomendador.catalogo
    s = g.crear_sesion()
    primera = g.procesar(s, "Quiero ir al circo.")
    assert primera.propuesta and primera.propuesta.tipo == "circo_navidad"

    sin_oferta = g.procesar(s, "Interesa ir al circo en Alboraya.")
    assert sin_oferta.motivo == "fuera_de_cobertura" and sin_oferta.propuesta is None
    assert s.filtros == {"municipio": "Alboraia"}

    recuperada = g.procesar(s, "En cualquier zona.")
    assert recuperada.estado == Estado.ESPERA_ACEPTACION and recuperada.propuesta == primera.propuesta
    assert s.peticion == "Quiero ir al circo." and not s.filtros


@pytest.mark.parametrize("preferencia", ["El sitio me da igual", "El lugar no me importa", "Donde sea"])
def test_una_preferencia_libre_y_un_horario_se_combinen(preferencia):
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    inicial = g.procesar(s, "Quiero hacer yoga en Benimaclet por la mañana")
    assert inicial.propuesta.id == "yoga_por_la_manana"

    r = g.procesar(s, f"{preferencia}, pero por la tarde.")
    assert r.propuesta.id == "yoga_por_la_tarde"
    assert s.filtros == {"horario": "tarde"} and s.preferencias_omitidas == {"ubicacion"}
    assert s.peticion == "quiero hacer yoga"


def test_un_si_condicionado_pide_otra_confirmacion_tras_aplicar_la_condicion():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    primera = g.procesar(s, "Quiero hacer yoga en Benimaclet por la mañana")
    assert primera.propuesta.id == "yoga_por_la_manana"

    r = g.procesar(s, "Sí, pero solo si es gratis.")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.id == primera.propuesta.id
    assert r.siguiente_modulo is None and s.url_portal is None
    assert s.filtros == {"zona": "Benimaclet", "horario": "mañana", "precio_maximo": 0}
    r = g.procesar(s, "Solo si puedo llevar a alguien.")
    assert r.motivo == "aclarar_preferencia" and r.siguiente_modulo is None
    assert g.procesar(s, "Sí").siguiente_modulo is None


@pytest.mark.parametrize("pregunta", ["¿Y dónde queda eso?", "¿Y eso dónde se celebra?",
                                     "No, lo que quiero saber es dónde es."])
def test_preguntar_por_el_lugar_conserva_la_propuesta(pregunta):
    g = sistema(cargar_catalogo(CATALOGO))
    s = g.crear_sesion()
    primera = g.procesar(s, "Quiero ir al circo.")
    detalle = g.procesar(s, pregunta)
    assert detalle.motivo == "detalle_actividad" and "Pío Baroja, 82" in detalle.texto
    assert detalle.propuesta == primera.propuesta and detalle.estado == Estado.ESPERA_ACEPTACION


@pytest.mark.parametrize("preferencia,filtros", [
    ("Algo de cultura.", {}),
    ("Algo cultural.", {}),
    ("Me apetece una actividad cultural por la tarde.", {"horario": "tarde"}),
])
def test_peticion_sin_nombre_conserva_el_contexto_de_la_salida(preferencia, filtros):
    categorias = Mock()
    categorias.interpretar.side_effect = [None, "cultura"]
    g = sistema(cargar_catalogo(CATALOGO), categorias=categorias)
    s = g.crear_sesion()
    inicial = g.procesar(s, "Quiero salir un rato con mi nieta pero no sé qué hacer.")
    assert inicial.motivo == "pedir_tipo_actividad" and inicial.propuesta is None
    categorias.interpretar.reset_mock()
    oferta = g.procesar(s, preferencia)
    assert oferta.propuesta.tipo == "circo_navidad"
    assert "mi nieta" in s.peticion and s.filtros == {"categoria_actividad": "cultura", **filtros}
    if filtros:
        categorias.interpretar.assert_called_once_with("me apetece una actividad cultural")
    elif preferencia == "Algo cultural.":
        categorias.interpretar.assert_called_once_with(preferencia)
    else:
        categorias.interpretar.assert_not_called()


def test_busqueda_abierta_con_una_categoria_clara_no_vuelve_a_preguntar():
    categorias = Mock()
    categorias.interpretar.side_effect = ["deporte", "cultura"]
    g = sistema(cargar_catalogo(CATALOGO), categorias=categorias)
    s = g.crear_sesion()

    r = g.procesar(s, "Quiero algo para mover el cuerpo.")

    assert r.motivo == "sin_oferta_categoria" and r.propuesta is None
    assert "actividades deportivas" in r.texto and "con tus preferencias" not in r.texto
    assert s.filtros == {"categoria_actividad": "deporte"} and not s.categoria_pendiente
    categorias.interpretar.assert_called_once_with("Quiero algo para mover el cuerpo.")

    otra = g.procesar(s, "Una salida para disfrutar del arte por la tarde.")
    assert otra.propuesta.tipo == "circo_navidad"
    assert s.filtros == {"categoria_actividad": "cultura", "horario": "tarde"}


@pytest.mark.parametrize("peticion", [
    "Quiero algo para disfrutar del arte por la tarde.",
    "Quiero algo artístico para pasar el rato por la tarde.",
])
def test_categoria_en_la_primera_peticion_conserva_el_horario(peticion):
    categorias = Mock()
    categorias.interpretar.return_value = "cultura"
    g = sistema(cargar_catalogo(CATALOGO), categorias=categorias)
    s = g.crear_sesion()

    r = g.procesar(s, peticion)

    assert r.propuesta.tipo == "circo_navidad"
    assert s.filtros == {"categoria_actividad": "cultura", "horario": "tarde"}
    assert "por la tarde" not in s.peticion


def test_una_categoria_ambigua_conserva_la_pregunta_y_puede_elegirse_una_actividad_concreta():
    categorias = Mock()
    categorias.interpretar.return_value = None
    g = sistema(cargar_catalogo(CATALOGO), categorias=categorias)
    s = g.crear_sesion()
    g.procesar(s, "Quiero salir un rato con mi nieta pero no sé qué hacer.")
    categorias.interpretar.reset_mock()
    assert g.procesar(s, "Lo tengo que pensar.").motivo == "pedir_tipo_actividad"
    assert s.categoria_pendiente and "mi nieta" in s.peticion
    categorias.interpretar.assert_called_once()

    r = g.procesar(s, "Quiero ir al circo.")
    assert r.propuesta.tipo == "circo_navidad" and not s.categoria_pendiente
    categorias.interpretar.assert_called_once()
    assert "categoria_actividad" not in s.filtros


def test_retroceder_al_lugar_y_cambiarlo_conserva_la_busqueda():
    g = sistema(yoga_abierto())
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga").motivo == "pedir_ubicacion"
    assert g.procesar(s, "Benimaclet").motivo == "pedir_horario"
    assert g.procesar(s, "¿Podemos volver un paso atrás?").motivo == "pedir_ubicacion"
    assert g.procesar(s, "Campanar").propuesta.id == "yoga_campanar"
    assert s.peticion == "Quiero hacer yoga"


def test_dia_ambiguo_se_aclara_y_dia_explicito_conserva_la_hora_y_la_actividad():
    g = sistema(yoga_abierto())
    g.recomendador = g.recomendador.catalogo
    s = g.crear_sesion()
    assert g.procesar(s, "Quiero hacer yoga en Benimaclet por la tarde").propuesta
    assert g.procesar(s, "Mejor el sábado").motivo == "aclarar_fecha"
    assert "fecha_actividad" not in s.filtros
    r = g.procesar(s, "El sábado que viene")
    assert r.propuesta is None
    assert s.filtros == {"zona": "Benimaclet", "horario": "tarde", "fecha_actividad": "2026-12-19"}
    assert s.peticion == "quiero hacer yoga"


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
    assert "Visita cultural a Peñíscola" in propuesta.texto
    assert "28 de diciembre" in propuesta.texto and "Benimaclet" not in propuesta.texto
    assert "Benimaclet" not in s.texto_voz  # por voz no se confunde el centro con el lugar de la visita
    detalle = g.procesar(s, "¿Dónde es?")
    assert "Es en Peñíscola" in detalle.texto and "Lo organiza el centro Benimaclet" in detalle.texto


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
