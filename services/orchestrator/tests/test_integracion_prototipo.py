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
    assert r.siguiente_modulo is None and r.motivo == "listado_municipal"
    assert "muéstrame el formulario" in r.texto
    assert llamadas == [circo["url_fuente"], circo["url_tramite"]]
    assert gestor.procesar(s, "Sí").estado == Estado.PORTAL_LOCALIZADO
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
    r = gestor.procesar(gestor.crear_sesion(), "Quiero aprender italiano")
    assert r.motivo == "restriccion_no_soportada" and r.propuesta is None
    assert llamadas == []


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
