"""Formularios «a prueba de tontos»: ayuda concreta ante cada error y casillas que se pueden corregir
en cualquier momento sin reiniciar la conversación."""
from types import SimpleNamespace

import pytest
from test_inscripcion_servidor import (RESPUESTAS, PortalFalso, con_navegador, dialogo, dictar_datos,
                                       hasta_el_formulario, navegador)  # noqa: F401  (fixture)


def abierto():
    """Formulario abierto y permiso de datos concedido: se está preguntando el nombre."""
    portal = PortalFalso("formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    assert turno("sí").estado.value == "espera_autorizacion_datos"
    r = turno("sí")
    assert r.estado.value == "espera_dato" and "nombre" in r.texto
    return portal, s, turno


def responder(turno, s, hasta=None):
    """Responde con normalidad (dato y «sí») hasta que se pregunte `hasta` o acaben los datos."""
    r = SimpleNamespace(texto=s.pregunta, estado=s.estado, motivo=s.motivo_previo)
    while r.estado.value == "espera_dato" and (hasta is None or hasta not in r.texto.lower()):
        r = turno(next(v for clave, v in RESPUESTAS if clave in r.texto.lower()))
        if r.estado.value == "espera_confirmacion_dato":  # un nombre dicho tal cual no se confirma
            r = turno("sí")
    return r


# --- Ayuda concreta según el error -------------------------------------------------------------------

@pytest.mark.parametrize("pregunta,dicho,ayuda", [
    ("documento", "12345678A", "La letra del final no cuadra"),
    ("documento", "123456", "Me faltan números"),
    ("documento", "tengo NIE", "equis, i griega o zeta"),
    ("documento", "mi pasaporte es AB123456", "pide DNI o NIE"),
    ("teléfono", "61234567", "Me faltan números"),
    ("teléfono", "512345678", "empiezan por seis, siete, ocho o nueve"),
    ("teléfono", "900 123 456", "es de un servicio"),
    ("correo", "maria empresa punto com", "Me falta la arroba"),
    ("correo", "maria arroba", "después de la arroba"),
    ("nombre", "María 2", "no lleva números"),
])
def test_cada_error_tiene_su_ayuda(pregunta, dicho, ayuda):
    _, s, turno = abierto()
    responder(turno, s, pregunta)
    r = turno(dicho)
    assert r.motivo == "dato_no_valido" and ayuda in r.texto, r.texto
    assert r.estado.value == "espera_dato"


def test_tras_dos_fallos_sugiere_deletrear():
    _, s, turno = abierto()
    responder(turno, s, "correo")
    turno("maria empresa punto com")
    r = turno("maria empresa punto com")
    assert "deletréalo" in r.texto


@pytest.mark.parametrize("letra", ["R", "erre", "letra erre"])
def test_documento_escrito_distingue_la_letra_leida_de_la_validacion(letra):
    _, s, turno = abierto()
    responder(turno, s, "documento")
    incorrecto = turno(f"00000000 {letra}")
    assert incorrecto.motivo == "dato_no_valido" and "He leído la letra erre" in incorrecto.texto
    assert "00000000" not in incorrecto.texto
    valido = turno(f"00000001 {letra}")
    assert valido.estado.value == "espera_confirmacion_dato" and "00000001R" in valido.texto
    assert "letra erre" in s.texto_voz


def test_dictado_dificil_se_entiende_y_se_lee_para_confirmar():
    _, s, turno = abierto()
    r = turno("maría josé")
    assert "María José" in r.texto
    turno("sí")
    responder(turno, s, "documento")
    r = turno("doce, treinta y cuatro, cincuenta y seis, setenta y ocho, zeta de Zaragoza")
    assert r.estado.value == "espera_confirmacion_dato" and "12345678Z" in r.texto
    assert "letra zeta" in s.texto_voz
    turno("sí")
    r = turno("seiscientos doce, trescientos cuarenta y cinco, seiscientos setenta y ocho")
    assert "612345678" in r.texto
    assert "seis uno dos, tres cuatro cinco, seis siete ocho" in s.texto_voz
    turno("sí")
    r = turno("pepe almohadilla uno arroba gmail punto con")
    assert "pepe#1@gmail.com" in r.texto
    assert "pepe almohadilla 1 arroba gmail punto com" in s.texto_voz
    turno("sí")
    assert s.datos["email"] == "pepe#1@gmail.com" and s.datos["nombre"] == "María José"


# --- Corregir una casilla sin reiniciar ----------------------------------------------------------------

def test_corregir_un_dato_anterior_mientras_se_dicta_otro():
    _, s, turno = abierto()
    responder(turno, s, "documento")
    r = turno("me he equivocado en el nombre")
    assert r.motivo == "corregir_dato" and "nombre" in r.texto
    assert "Nombre*" not in r.valores_confirmados
    assert r.valores_confirmados["Primer apellido*"] == "García"
    turno("Carmen")
    r = turno("sí")
    assert "documento" in r.texto  # sigue donde estaba, sin repetir el apellido
    assert s.datos["nombre"] == "Carmen" and s.datos["primer_apellido"] == "García"


def test_no_el_telefono_esta_mal_al_confirmar_otro_dato():
    _, s, turno = abierto()
    responder(turno, s, "correo")
    turno("maria arroba example punto com")
    r = turno("no, el teléfono está mal")
    assert r.motivo == "corregir_dato" and "teléfono" in r.texto
    turno("6 3 3 4 4 4 5 5 5")
    r = turno("sí")
    assert "correo" in r.texto  # vuelve al correo, que aún no estaba confirmado
    assert s.datos["telefono"] == "633444555"


def test_sin_decir_que_dato():
    _, s, turno = abierto()
    responder(turno, s, "correo")
    r = turno("me he equivocado")
    assert r.motivo == "elegir_correccion"
    r = turno("el DNI")
    assert r.motivo == "corregir_dato" and "documento" in r.texto
    assert "documento" not in s.datos


def test_dato_que_el_formulario_no_pide():
    _, s, turno = abierto()
    r = turno("cambia el código postal")
    assert "no lo pide este formulario" in r.texto


def test_corregir_al_final_sin_repetir_las_declaraciones():
    portal, s, turno = abierto()
    r = responder(turno, s)
    assert r.motivo == "confirmar_declaracion"
    r = turno("sí")
    assert r.motivo == "confirmar_envio"
    r = turno("quiero cambiar el teléfono")
    assert r.motivo == "corregir_dato" and not portal.sesiones[0].enviada
    turno("6 3 3 4 4 4 5 5 5")
    r = turno("sí")
    assert r.motivo == "confirmar_envio"  # la declaración ya confirmada no se repite
    assert portal.sesiones[0].rellenado[0][3][0] == "633444555"


def test_obligatorio_saltado_se_reclama_una_vez():
    portal, s, turno = abierto()
    responder(turno, s, "teléfono")
    turno("no tengo teléfono")
    r = responder(turno, s, "teléfono")  # termina los demás y vuelve a pedir el teléfono, una vez
    assert "necesita tu teléfono" in r.texto
    r = turno("no tengo")
    assert r.motivo == "envio_no_posible" and portal.sesiones[0].cerrada


# --- Con el navegador y el portal simulado (exige formatos y puede rechazar) --------------------------

def _hasta_enviar(turno, **cambios):
    hasta_el_formulario(turno)
    assert turno("sí").motivo == "confirmar_aviso_municipal"
    assert turno("sí").motivo == "formulario_verificado"
    r = dictar_datos(turno, **cambios)
    while r.motivo == "confirmar_declaracion":
        r = turno("sí")
    assert r.motivo == "confirmar_envio", r.texto
    return r


@con_navegador
def test_nie_elige_el_tipo_de_documento(navegador):
    navegador.envios_simulados.clear()
    s, turno = dialogo(navegador)
    _hasta_enviar(turno, documento="equis uno dos tres cuatro cinco seis siete ele")
    assert turno("sí").motivo == "solicitud_enviada"
    envio = navegador.envios_simulados[0]
    assert envio["tipodoc"] == "NIE" and envio["nif"] == "X1234567-L"


@con_navegador
def test_rechazo_del_ayuntamiento_se_corrige_y_se_reenvia(navegador):
    navegador.envios_simulados.clear()
    s, turno = dialogo(navegador)
    _hasta_enviar(turno, teléfono="6 9 9 9 9 9 9 9 9")
    r = turno("sí")
    assert r.motivo == "corregir_dato" and "«El teléfono no es válido»" in r.texto, r.texto
    assert navegador.envios_simulados == []
    turno("6 1 2 3 4 5 6 7 8")
    r = turno("sí")
    assert r.motivo == "confirmar_envio"
    r = turno("sí")
    assert r.motivo == "solicitud_enviada", r.texto
    assert [e["tel"] for e in navegador.envios_simulados] == ["612345678"]
