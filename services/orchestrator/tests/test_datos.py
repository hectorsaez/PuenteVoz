"""Recogida por voz de datos personales: flujo, privacidad y borrado. Extractor real, sin modelos."""

import logging
from datetime import date

import pytest
from extractor import Extractor

from orquestador.gestor import (Estado, Orquestador, Prediccion, Propuesta, ResultadoBusqueda,
                                ResultadoLocalizacion)

DNI, TEL, EMAIL, NOMBRE = "12345678Z", "612345678", "prueba arroba example punto es", "Ana García López"


class Beto:
    def __init__(self):
        self.p = Prediccion("solicitar_actividad", .99)
        self.llamadas = []

    def clasificar(self, texto, contexto):
        self.llamadas.append((texto, contexto))
        return self.p


class Recomendador:
    def buscar(self, peticion, filtros, tipos):
        return ResultadoBusqueda(Propuesta("u", "u", "Pasaporte", None, None, "https://sede.policia.gob.es/p",
                                           None, .9, True), "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Portal:
    def localizar(self, propuesta):
        return ResultadoLocalizacion("https://sede.policia.gob.es/p", "formulario_verificado",
                                   ("Nombre completo*", "DNI*", "Teléfono*", "Correo electrónico*"))


@pytest.fixture
def sistema():
    beto = Beto()
    g = Orquestador(beto, Recomendador(), extractor=Extractor(), localizador=Portal(),
                    reloj=lambda: date(2026, 12, 10), recoger_datos=True)
    return g, beto, g.crear_sesion()


def di(sistema, texto, intencion="intencion_desconocida", confianza=.99):
    g, beto, s = sistema
    beto.p = Prediccion(intencion, confianza)
    return g.procesar(s, texto)


def hasta_autorizacion(sistema):
    di(sistema, "Quiero renovar el DNI", "solicitar_actividad")
    r = di(sistema, "Sí", "aceptar_actividad")
    assert r.estado == Estado.PORTAL_LOCALIZADO and "autorizas" in r.texto
    r = di(sistema, "Ayúdame")
    assert r.estado == Estado.ESPERA_AUTORIZACION_DATOS
    return r


def recoger_todo(sistema):
    hasta_autorizacion(sistema)
    di(sistema, "Sí, autorizo")
    assert di(sistema, NOMBRE).estado == Estado.ESPERA_DATO
    for dicho in (DNI, TEL, EMAIL):
        assert di(sistema, dicho).estado == Estado.ESPERA_CONFIRMACION_DATO
        r = di(sistema, "Sí, es correcto")
    return r


def test_flujo_completo_recoge_confirma_y_no_repite_datos_en_el_resumen(sistema):
    r = recoger_todo(sistema)
    s = sistema[2]
    assert r.estado == Estado.DATOS_LISTOS
    assert s.datos == {"nombre_completo": NOMBRE, "dni": DNI, "telefono": TEL, "email": "prueba@example.es"}
    assert r.valores_confirmados == {"Nombre completo*": NOMBRE, "DNI*": DNI, "Teléfono*": TEL,
                                     "Correo electrónico*": "prueba@example.es"}
    for valor in (DNI, TEL, "example", "García"):
        assert valor not in r.texto  # el resumen final no lee los datos en alto
        assert valor not in repr(r)
    assert "no se ha enviado nada" in r.texto


def test_sin_oferta_si_no_se_recogen_datos():
    beto = Beto()
    g = Orquestador(beto, Recomendador(), localizador=Portal())
    s = g.crear_sesion()
    g.procesar(s, "Quiero renovar el DNI")
    beto.p = Prediccion("aceptar_actividad", .99)
    r = g.procesar(s, "Sí")
    assert r.estado == Estado.PORTAL_LOCALIZADO and "autorizas" not in r.texto
    with pytest.raises(ValueError):
        Orquestador(Beto(), Recomendador(), recoger_datos=True)


def test_negarse_no_recoge_nada(sistema):
    hasta_autorizacion(sistema)
    r = di(sistema, "No, no autorizo")
    assert r.estado == Estado.PORTAL_LOCALIZADO and r.motivo == "datos_rechazados"
    assert not sistema[2].datos and not sistema[2].campos_pendientes


def test_un_solo_si_autoriza_el_borrador_y_el_nombre_avanza(sistema):
    di(sistema, "Quiero renovar el DNI", "solicitar_actividad")
    oferta = di(sistema, "Sí")
    assert "autorizas" in oferta.texto and not sistema[2].datos
    assert di(sistema, "Sí", "autorizar_uso_datos").estado == Estado.ESPERA_DATO
    assert di(sistema, NOMBRE).estado == Estado.ESPERA_DATO
    assert sistema[2].datos == {"nombre_completo": NOMBRE}
    assert di(sistema, DNI).estado == Estado.ESPERA_CONFIRMACION_DATO


@pytest.mark.parametrize("frase", ["No", "No, no autorizo", "Sí, pero no guardes nada", "No sé, quizá no", "Ahora no"])
def test_cualquier_no_ante_la_autorizacion_es_un_rechazo(sistema, frase):
    hasta_autorizacion(sistema)
    r = di(sistema, frase)
    assert r.estado == Estado.PORTAL_LOCALIZADO and r.motivo == "datos_rechazados"
    assert not sistema[2].campos_pendientes


def test_rechazar_la_oferta_no_pide_datos(sistema):
    di(sistema, "Quiero renovar el DNI", "solicitar_actividad")
    di(sistema, "Sí", "aceptar_actividad")
    r = di(sistema, "No, gracias")
    assert r.estado == Estado.PORTAL_LOCALIZADO and r.motivo == "datos_rechazados"


@pytest.mark.parametrize("intencion", ["autorizar_uso_datos", "autorizar_almacenamiento", "aceptar_actividad"])
def test_la_autorizacion_no_depende_de_lo_que_diga_el_modelo(sistema, intencion):
    hasta_autorizacion(sistema)
    # Una frase ambigua no concede permiso aunque el modelo la etiquete como autorización.
    r = di(sistema, "Bueno, ya veremos", intencion)
    assert r.estado == Estado.ESPERA_AUTORIZACION_DATOS and r.motivo == "autorizacion_no_clara"
    assert not sistema[2].campos_pendientes
    assert sistema[1].llamadas[-1][0] != "Bueno, ya veremos"  # ni siquiera se consulta a BETO


def test_dni_con_letra_incorrecta_se_rechaza_y_se_puede_omitir(sistema):
    hasta_autorizacion(sistema)
    di(sistema, "Sí, autorizo")
    di(sistema, NOMBRE)
    r = di(sistema, "12345678A")  # letra incorrecta
    assert r.estado == Estado.ESPERA_DATO and r.motivo == "dato_no_valido"
    r = di(sistema, "Saltar")
    assert "dni" in sistema[2].omitidos[0] and "teléfono" in r.texto
    assert "dni" not in sistema[2].datos


def test_si_no_es_correcto_se_repite_y_se_puede_corregir_dictando(sistema):
    hasta_autorizacion(sistema)
    di(sistema, "Sí, autorizo")
    di(sistema, NOMBRE)
    di(sistema, DNI)
    r = di(sistema, "No")
    assert r.estado == Estado.ESPERA_DATO and "dni" not in sistema[2].datos
    di(sistema, DNI)
    r = di(sistema, "00000000T")  # en vez de sí/no, dicta el valor correcto
    assert r.estado == Estado.ESPERA_CONFIRMACION_DATO
    assert sistema[2].dato_pendiente == ("dni", "00000000T")


@pytest.mark.parametrize("frase", ["Cancela", "borra mis datos"])
def test_cancelar_o_borrar_elimina_todo_dato(sistema, frase):
    recoger_todo(sistema)
    s = sistema[2]
    assert s.datos
    r = di(sistema, frase)
    assert not s.datos and not s.dato_pendiente and not s.campos_pendientes
    assert "borrado" in r.texto
    assert s.estado in (Estado.CANCELADO, Estado.PORTAL_LOCALIZADO)


def test_cancelar_a_mitad_de_la_recogida_por_voz_libre(sistema):
    hasta_autorizacion(sistema)
    di(sistema, "Sí, autorizo")
    di(sistema, NOMBRE)
    r = di(sistema, "déjalo, no quiero seguir", "cancelar_proceso")
    assert r.estado == Estado.CANCELADO and not sistema[2].datos and not sistema[2].dato_pendiente


def test_una_peticion_nueva_no_hereda_los_datos(sistema):
    recoger_todo(sistema)
    s = sistema[2]
    assert s.datos
    r = di(sistema, "Quiero empadronarme", "solicitar_actividad")
    assert r.estado == Estado.ESPERA_ACEPTACION and not s.datos


def test_en_datos_listos_otras_frases_no_reabren_nada(sistema):
    recoger_todo(sistema)
    r = di(sistema, "gracias", "intencion_desconocida")
    assert r.estado == Estado.DATOS_LISTOS and sistema[2].datos


def test_sesion_no_expone_datos_en_su_repr(sistema):
    recoger_todo(sistema)
    texto = repr(sistema[2])
    for valor in (DNI, TEL, "García", "example"):
        assert valor not in texto


def test_recogiendo_datos_marca_solo_los_estados_de_dictado(sistema):
    s = sistema[2]
    assert not s.recogiendo_datos
    hasta_autorizacion(sistema)
    assert s.recogiendo_datos
    di(sistema, "No")
    assert not s.recogiendo_datos


def test_el_registro_depurar_oculta_el_texto_en_turnos_de_datos(caplog):
    from api.depuracion import ClasificadorRegistrado, sensible, transcriptor_registrado

    beto = ClasificadorRegistrado(Beto())
    stt = transcriptor_registrado(lambda audio: "mi dni es 12345678Z")
    with caplog.at_level(logging.INFO, logger="api.depuracion"):
        token = sensible.set(True)
        try:
            beto.clasificar("mi dni es 12345678Z", "¿Cuál es tu DNI?")
            stt(b"audio")
        finally:
            sensible.reset(token)
        assert "12345678Z" not in caplog.text and "DNI" not in caplog.text and "oculto" in caplog.text
        caplog.clear()
        beto.clasificar("quiero renovar el dni", "¿En qué puedo ayudarte?")
        stt(b"audio")
        assert "quiero renovar el dni" in caplog.text  # fuera de los turnos de datos sí se registra
