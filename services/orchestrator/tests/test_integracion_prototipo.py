"""Flujo real de reglas, catálogo y localizador; inferencia y HTTP sustituidos."""

from datetime import date
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from extractor import Extractor
from orquestador.adaptadores import (Calibracion, INTENCIONES, LocalizadorCatalogo,
                                    RecomendadorE5, comprobar_checkpoint_beto)
from orquestador.gestor import Estado, Orquestador, Prediccion
from orquestador.interprete import InterpreteLocal
from recomendar import Recomendador, cargar_catalogo
from resolver_pagina import resolver_actividad_catalogo


CATALOGO = Path(__file__).resolve().parents[3] / "datasets/actividades/catalogo_cmapm.json"
CIRCO = "cmapm_navidad_circo_2026"


class BETODoble:
    intencion = "solicitar_actividad"
    confianza = .99

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, self.confianza)


class E5Doble:
    backend = "e5"

    def __init__(self):
        self.actividades = cargar_catalogo(CATALOGO)
        self.llamadas = []
        self.similitud_circo = .95

    def puntuar(self, peticion):
        self.llamadas.append(peticion)
        return [self.similitud_circo if a["id"] == CIRCO else .60 for a in self.actividades]


class QwenDoble:
    def __init__(self, lecturas):
        self.lecturas = lecturas
        self.turnos = []

    def generar(self, mensajes, max_tokens):
        turno = mensajes[-1]["content"]
        self.turnos.append(turno)
        frase = turno.split("\nFrase del usuario: ", 1)[1]
        return json.dumps(self.lecturas.get(frase, {"tipo": "otra"}), ensure_ascii=False)


def sistema(dia=10, *, portal_correcto=True):
    motor = E5Doble()
    circo = next(a for a in motor.actividades if a["id"] == CIRCO)
    llamadas = []

    def lector(url, dominios):
        llamadas.append(url)
        assert dominios == frozenset({"www.valencia.es"})
        if url == circo["url_fuente"]:
            return url, "<h1>Circo Wonderland de Navidad</h1><p>Inscripción del 7 al 17 de diciembre</p>"
        if url == circo["url_tramite"] and portal_correcto:
            return url, "<h1>Plataforma de inscripción</h1><p>Celebración Intergeneracional Navidad - Circo</p>"
        return None

    beto = BETODoble()
    reloj = lambda: date(2026, 12, dia)
    gestor = Orquestador(beto, RecomendadorE5(motor, Calibracion(.83, .02), reloj=reloj),
                        extractor=Extractor(), reloj=reloj,
                        localizador=LocalizadorCatalogo(lambda *args: resolver_actividad_catalogo(*args, lector=lector)))
    return gestor, beto, motor, llamadas, circo


@pytest.mark.parametrize("dia,motivo", [(6, "plazo_no_abierto"), (18, "plazo_cerrado")])
def test_plazo_circo_bloqueado_fuera_de_fecha(dia, motivo):
    gestor, _, _, llamadas, _ = sistema(dia)
    r = gestor.procesar(gestor.crear_sesion(), "Me gustaría ir al circo en Valencia")
    assert r.estado == Estado.ESPERA_PREFERENCIA
    assert r.motivo == motivo and not r.propuesta
    assert llamadas == []


def test_peticion_directa_del_circo_con_similitud_baja():
    gestor, _, motor, llamadas, _ = sistema()
    motor.similitud_circo = .82
    r = gestor.procesar(gestor.crear_sesion(), "Quiero ir al circo.")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.id == CIRCO
    assert llamadas == []

    r = gestor.procesar(gestor.crear_sesion(), "Quiero ir al cine")
    assert not r.propuesta and r.motivo == "abstencion_semantica"
    assert "nombre de la actividad" in r.texto and "repetirlo" in r.texto


@pytest.mark.parametrize("peticion", [
    "Quiero ir al circo, me d aigual donde sea",
    "Quiero ir al circo me da igual dónde sea",
    "El barrio no me importa, quiero ir al circo",
    "Quiero ir al circo en cualquier sitio",
])
def test_peticion_inicial_con_zona_libre_busca_sin_repreguntar(peticion):
    gestor, _, motor, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    sesion = gestor.crear_sesion()
    sesion.ubicacion = {"municipio": "Alboraia"}
    resultado = gestor.procesar(sesion, peticion)
    assert resultado.propuesta.id == CIRCO
    assert "ubicacion" in sesion.preferencias_omitidas and not sesion.ubicacion
    assert motor.llamadas == ["Quiero ir al circo" if peticion.startswith("Quiero") else "quiero ir al circo"]


def test_zona_libre_conserva_el_municipio_y_el_horario_explicitos():
    gestor, _, _, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    sesion = gestor.crear_sesion()
    resultado = gestor.procesar(sesion, "Quiero ir al circo en Valencia, me da igual el barrio, pero por la tarde")
    assert resultado.propuesta.id == CIRCO
    assert sesion.filtros == {"municipio": "València", "horario": "tarde"}


def test_no_omite_la_zona_si_se_habla_del_horario():
    gestor, _, _, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    sesion = gestor.crear_sesion()
    assert gestor.procesar(sesion, "Quiero ir al circo, me da igual el horario").motivo == "pedir_ubicacion"
    assert gestor.procesar(sesion, "Me da igual dónde sea").propuesta.id == CIRCO


def test_no_relaja_la_zona_si_el_usuario_niega_que_le_de_igual():
    gestor, _, motor, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    sesion = gestor.crear_sesion()
    resultado = gestor.procesar(sesion, "Quiero ir al circo, no me da igual dónde sea")
    assert not resultado.propuesta and not motor.llamadas
    assert "ubicacion" not in sesion.preferencias_omitidas


@pytest.mark.parametrize("peticion", ["Quiero ver al circo.", "Quiero ir al circo"])
def test_ofrece_el_circo_y_reconoce_interes_en_la_propuesta(peticion):
    gestor, _, motor, llamadas, circo = sistema(dia=15)
    gestor.preguntar_ubicacion = True
    motor.similitud_circo = .82
    interes = "Si que estoy interesado"
    qwen = QwenDoble({peticion: {"tipo": "pedir_actividad", "actividad": circo["nombre"]},
                      interes: {"tipo": "aceptar", "aceptacion_clara": True}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()

    assert gestor.procesar(sesion, peticion).motivo == "pedir_ubicacion"
    propuesta = gestor.procesar(sesion, "Me da igual.")
    assert propuesta.estado == Estado.ESPERA_ACEPTACION and propuesta.propuesta.id == CIRCO
    assert propuesta.texto.startswith("Te propongo ")
    assert llamadas == []

    aceptada = gestor.procesar(sesion, interes)
    assert aceptada.estado == Estado.PORTAL_LOCALIZADO and aceptada.url_portal == circo["url_tramite"]
    assert aceptada.apertura_municipal is None
    assert llamadas == [circo["url_fuente"], circo["url_tramite"]]
    assert len(motor.llamadas) == 1
    assert qwen.turnos[-1].endswith(f"Frase del usuario: {interes}")
    assert f"Actividad de la que se habla: {circo['nombre']}" in qwen.turnos[-1]
    if peticion.startswith("Quiero ver"):
        assert qwen.turnos[0].endswith(f"Frase del usuario: {peticion}")
        assert len(qwen.turnos) == 2
    else:
        assert len(qwen.turnos) == 1


def test_qwen_puede_entender_un_detalle_sin_reemplazar_la_propuesta():
    gestor, _, motor, llamadas, _ = sistema()
    pregunta = "¿Hay que pagar algo para entrar?"
    qwen = QwenDoble({pregunta: {"tipo": "detalle_actividad", "detalle": "precio"}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()
    propuesta = gestor.procesar(sesion, "Quiero ir al circo").propuesta

    respuesta = gestor.procesar(sesion, pregunta)
    assert respuesta.motivo == "detalle_actividad" and respuesta.propuesta == propuesta
    assert len(motor.llamadas) == len(qwen.turnos) == 1
    assert llamadas == []


@pytest.mark.parametrize("con_cultura,con_otras", [(True, True), (False, True), (False, False)])
def test_una_oferta_local_de_otro_tipo_no_sustituye_la_peticion(con_cultura, con_otras):
    gestor, _, motor, _, circo = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    peticion = "Quiero ir al circo"
    ver_opciones = "Cuénteme qué hay por aquí."
    descartar = "Ese tipo de plan no es para mí."
    cambiar_municipio = "También me puedo desplazar a la capital."
    qwen = QwenDoble({peticion: {"tipo": "pedir_actividad", "actividad": "Visita cultural a Busot"},
                      ver_opciones: {"tipo": "aceptar", "aceptacion_clara": True},
                      descartar: {"tipo": "rechazar"},
                      cambiar_municipio: {"tipo": "dar_lugar", "lugar": "València"}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    local = {**circo, "municipio": "Alboraia", "peticiones_directas": []}
    cultura = {**local, "id": "visita_local", "actividad_tipo_id": "visita_local", "nombre": "Visita al museo",
               "fecha_limite_inscripcion": "2026-12-17" if con_cultura else "2026-12-15"}
    deporte = {**local, "id": "deporte_local", "actividad_tipo_id": "deporte_local", "nombre": "Paseo en bicicleta",
               "categoria": "Deportes", "estado_inscripcion": "abierta" if con_otras else "cerrada"}
    motor.actividades.extend((cultura, deporte))
    sesion = gestor.crear_sesion()

    assert gestor.procesar(sesion, peticion).motivo == "pedir_ubicacion"
    respuesta = gestor.procesar(sesion, "En Alboraya")
    assert respuesta.propuesta is None and "circo" in respuesta.texto and "Alboraia" in respuesta.texto
    assert sesion.peticion == peticion and not qwen.turnos
    assert respuesta.motivo == "fuera_de_cobertura" and "la misma actividad en otro barrio" in respuesta.texto
    if con_cultura or con_otras:
        respuesta = gestor.procesar(sesion, "No")
    if con_cultura:
        assert respuesta.motivo == "alternativas_misma_categoria"
        assert "actividades culturales" in respuesta.texto
        lista = gestor.procesar(sesion, ver_opciones)
        assert "Visita al museo" in lista.texto and "Paseo en bicicleta" not in lista.texto
        assert "Decisión pendiente: ver actividades parecidas con inscripción abierta" in qwen.turnos[-1]
        respuesta = gestor.procesar(sesion, peticion)
        assert respuesta.motivo == "fuera_de_cobertura"
        respuesta = gestor.procesar(sesion, "No")
        assert respuesta.motivo == "alternativas_misma_categoria"
        respuesta = gestor.procesar(sesion, descartar)
    if con_otras:
        assert respuesta.motivo == "alternativas_otra_categoria"
        lista = gestor.procesar(sesion, "Sí")
        assert "Paseo en bicicleta" in lista.texto and "Visita al museo" not in lista.texto
    assert gestor.procesar(sesion, cambiar_municipio).propuesta.id == CIRCO
    assert sesion.peticion == peticion


@pytest.mark.parametrize(("frase", "tipo"), [
    ("Póngamelo en pantalla, que quiero echarle un ojo.", "ver_formulario"),
    ("Por mí podemos seguir con eso.", "aceptar"),
    ("¿Podría ponérmelo delante para que lo vea?", "ver_formulario"),
])
def test_qwen_entiende_permiso_de_apertura_con_la_pregunta_pendiente(frase, tipo):
    gestor, _, _, _, _ = sistema()
    qwen = QwenDoble({frase: {"tipo": tipo, "aceptacion_clara": True}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()
    gestor.procesar(sesion, "Quiero ir al circo")
    assert gestor.procesar(sesion, "Sí").motivo == "confirmar_apertura"
    sesion.revision_dialogo = 4
    desfasado = gestor.procesar(sesion, frase, revision_vista=3)
    assert desfasado.motivo == "confirmar_apertura" and not desfasado.apertura_municipal
    apertura = gestor.procesar(sesion, frase, revision_vista=4)
    assert apertura.siguiente_modulo == "abrir_formulario_municipal" and apertura.apertura_municipal
    assert "Decisión pendiente: decidir si abrir el formulario" in qwen.turnos[-1]
    assert not sesion.datos


@pytest.mark.parametrize(("frase", "lectura"), [
    ("Lo miraré con calma mañana.", {"tipo": "rechazar"}),
    ("¿Qué papeleo me pedirán al entrar?", {"tipo": "leer_campos"}),
    ("Igual luego me interesa pedir que me lo enseñe.", {"tipo": "ver_formulario", "aceptacion_clara": False}),
    ("No lo quiero en pantalla todavía.", {"tipo": "ver_formulario", "aceptacion_clara": True}),
    ("Prefiero que me mande la inscripción.", {"tipo": "aceptar", "aceptacion_clara": True}),
])
def test_qwen_no_convierte_una_duda_o_una_accion_distinta_en_permiso(frase, lectura):
    gestor, _, _, _, _ = sistema()
    qwen = QwenDoble({frase: lectura})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()
    gestor.procesar(sesion, "Quiero ir al circo")
    assert gestor.procesar(sesion, "Sí").motivo == "confirmar_apertura"
    respuesta = gestor.procesar(sesion, frase)
    assert respuesta.apertura_municipal is None and respuesta.siguiente_modulo is None


def test_qwen_distingue_donde_vive_la_persona_de_donde_quiere_buscar():
    gestor, _, _, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    frase = "Soy de Alboraia, pero me viene mejor ir a la ciudad."
    qwen = QwenDoble({frase: {"tipo": "dar_lugar", "lugar": "València"}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()
    peticion = "Quiero ir al circo"
    assert gestor.procesar(sesion, peticion).motivo == "pedir_ubicacion"
    respuesta = gestor.procesar(sesion, frase)
    assert qwen.turnos[-1].endswith(frase)
    assert respuesta.propuesta.id == CIRCO and sesion.peticion == peticion
    assert sesion.ubicacion == {"municipio": "València"}


def test_busca_primero_en_el_barrio_solicitado_y_pide_permiso_para_ampliar():
    gestor, _, _, _, _ = sistema(dia=16)
    gestor.preguntar_ubicacion = True
    sesion = gestor.crear_sesion()
    peticion = "Quiero ir al circo"
    assert "quieres buscar" in gestor.procesar(sesion, peticion).texto
    respuesta = gestor.procesar(sesion, "En Benimaclet")
    assert respuesta.propuesta is None and "para el circo en Benimaclet" in respuesta.texto
    assert "Celebración intergeneracional" not in respuesta.texto
    assert "la misma actividad en otro barrio" in respuesta.texto
    assert gestor.procesar(sesion, "Sí").motivo == "cambiar_zona"
    assert gestor.procesar(sesion, "En València").propuesta.id == CIRCO
    assert sesion.peticion == peticion


def test_qwen_conserva_los_filtros_al_entender_un_cambio_de_actividad():
    gestor, _, _, llamadas, _ = sistema()
    pregunta = "Prefiero yoga por la tarde"
    qwen = QwenDoble({pregunta: {"tipo": "pedir_actividad", "actividad": "Yoga"}})
    gestor.interprete = InterpreteLocal(modelo=qwen)
    sesion = gestor.crear_sesion()
    gestor.procesar(sesion, "Quiero ir al circo")

    gestor.procesar(sesion, pregunta)
    assert sesion.peticion == "Yoga" and sesion.filtros == {"horario": "tarde"}
    assert llamadas == []


@pytest.mark.parametrize("dia,motivo", [(6, "plazo_no_abierto"), (18, "plazo_cerrado")])
def test_peticion_directa_respeta_el_plazo(dia, motivo):
    gestor, _, motor, llamadas, _ = sistema(dia)
    motor.similitud_circo = .82
    r = gestor.procesar(gestor.crear_sesion(), "Quiero ir al circo")
    assert r.motivo == motivo and not r.propuesta
    assert llamadas == []


def test_peticion_directa_respeta_filtros_y_rechazos():
    gestor, _, motor, _, _ = sistema()
    motor.similitud_circo = .82
    buscador = gestor.recomendador
    assert not buscador.buscar("Quiero ir al circo", {"edad": 59}, set()).propuesta
    assert not buscador.buscar("Quiero ir al circo", {}, {"circo_navidad"}).propuesta


def test_flujo_completo_con_extractor_y_portal():
    gestor, beto, motor, llamadas, circo = sistema()
    s = gestor.crear_sesion()
    propuesta = gestor.procesar(s, "Quiero ir al circo en Valencia por la tarde")
    assert s.filtros == {"municipio": "València", "horario": "tarde"}
    assert propuesta.estado == Estado.ESPERA_ACEPTACION and propuesta.propuesta.id == CIRCO
    assert llamadas == []
    beto.intencion = "aceptar_actividad"
    r = gestor.procesar(s, "Sí, gracias")
    assert r.estado == Estado.PORTAL_LOCALIZADO and r.url_portal == circo["url_tramite"]
    assert r.siguiente_modulo is None and r.motivo == "confirmar_apertura"
    assert "¿Quieres que abra el formulario de esta actividad?" in r.texto
    assert llamadas == [circo["url_fuente"], circo["url_tramite"]]
    assert gestor.procesar(s, "muestra el formulario").siguiente_modulo == "abrir_formulario_municipal"
    assert len(llamadas) == 2  # La aceptación no repite la búsqueda.
    assert gestor.procesar(s, "Cancelar").url_portal is None


def test_preferencia_ambigua_invalida_propuesta_sin_buscar():
    gestor, beto, motor, llamadas, _ = sistema()
    s = gestor.crear_sesion()
    assert gestor.procesar(s, "Quiero ir al circo").propuesta
    beto.intencion = "proporcionar_preferencia"
    r = gestor.procesar(s, "Por la mañana o por la tarde")
    assert r.motivo == "extraccion_ambigua" and r.propuesta is None
    assert len(motor.llamadas) == 1
    beto.intencion = "aceptar_actividad"
    assert gestor.procesar(s, "Sí").estado == Estado.ESPERA_PREFERENCIA
    assert llamadas == []


def test_no_localiza_si_no_hay_vigencia_o_confirmacion():
    gestor, beto, motor, llamadas, circo = sistema()
    s = gestor.crear_sesion()
    gestor.procesar(s, "Quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    r = gestor.procesar(s, "Tal vez, no sé")
    assert r.estado == Estado.ESPERA_ACEPTACION and llamadas == []
    circo["estado_inscripcion"] = "cerrada"
    r = gestor.procesar(s, "Sí")
    assert r.motivo == "vigencia_no_confirmada" and llamadas == []


def test_ficha_publica_inaccesible_ofrece_el_enlace_sin_abrir_el_formulario():
    gestor, _, _, _, circo = sistema()
    gestor.localizador = LocalizadorCatalogo(
        lambda *args: resolver_actividad_catalogo(*args, lector=lambda *_: None)
    )
    sesion = gestor.crear_sesion()
    assert gestor.procesar(sesion, "Quiero ir al circo en Valencia").propuesta.id == CIRCO
    r = gestor.procesar(sesion, "Sí")
    assert r.motivo == "fuente_no_verificada" and r.siguiente_modulo == "mostrar_portal"
    assert r.url_portal == circo["url_fuente"] and not r.apertura_municipal


def test_portal_no_verificado_no_entrega_url():
    gestor, beto, _, llamadas, _ = sistema(portal_correcto=False)
    s = gestor.crear_sesion()
    gestor.procesar(s, "Quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    r = gestor.procesar(s, "Sí, gracias")
    assert r.estado == Estado.ESPERA_PREFERENCIA and r.url_portal is None  # sin portal no se atasca
    assert r.motivo == "portal_no_verificado"


def test_filtro_desconocido_no_se_ignora():
    gestor, _, _, llamadas, _ = sistema()
    r = gestor.procesar(gestor.crear_sesion(), "Quiero yoga impartido en inglés en Valencia")
    assert r.motivo == "restriccion_no_soportada" and r.propuesta is None
    assert llamadas == []


@pytest.mark.parametrize("peticion", [
    "Quiero clases de inglés en Valencia",
    "Quiero aprender inglés en Valencia",
    "Quiero inglés en Valencia",
])
def test_el_idioma_que_se_quiere_aprender_llega_al_catalogo(peticion):
    gestor, _, motor, _, _ = sistema(dia=16)
    sesion = gestor.crear_sesion()
    resultado = gestor.procesar(sesion, peticion)
    assert sesion.filtros == {"municipio": "València"}
    assert resultado.motivo == "plazo_cerrado" and "ingl" in resultado.texto.lower()
    assert motor.llamadas


def test_no_propone_circo_si_no_cumple_edad():
    gestor, _, _, llamadas, _ = sistema()
    r = gestor.procesar(gestor.crear_sesion(), "Tengo 59 años y quiero ir al circo")
    assert r.propuesta is None and llamadas == []


def test_validacion_checkpoint_no_confunde_zip_metricas_con_modelo(tmp_path):
    ruta = tmp_path / "BETO"
    ruta.mkdir()
    (ruta / "config.json").write_text(json.dumps({"id2label": dict(enumerate(sorted(INTENCIONES)))}))
    with pytest.raises(FileNotFoundError):
        comprobar_checkpoint_beto(ruta)
    for fichero in ("model.safetensors", "tokenizer_config.json", "vocab.txt"):
        (ruta / fichero).write_text("fixture")
    assert comprobar_checkpoint_beto(ruta) == ruta
    (ruta / "config.json").write_text('{"id2label": {"0": "signup"}}')
    with pytest.raises(ValueError):
        comprobar_checkpoint_beto(ruta)


def test_e5_exportado_se_carga_sin_red(tmp_path, monkeypatch):
    import numpy as np

    llamadas = []

    class ModeloDoble:
        def __init__(self, origen, **kwargs):
            llamadas.append((origen, kwargs))

        def encode(self, textos, normalize_embeddings):
            assert normalize_embeddings
            return np.ones((len(textos), 2))

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=ModeloDoble))
    actividades = cargar_catalogo(CATALOGO)[:1]
    motor = Recomendador(actividades, modelo_e5_local=tmp_path)
    assert llamadas == [(str(tmp_path), {"local_files_only": True, "trust_remote_code": False})]
    assert len(motor.puntuar("yoga")) == 1
