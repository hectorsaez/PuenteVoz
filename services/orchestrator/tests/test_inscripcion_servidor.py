"""Inscripción completa desde el navegador del servidor, siempre contra el portal SIMULADO.

Nunca se prueba contra el portal real: crearía inscripciones falsas en un sistema público.
"""
from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest
from extractor import Extractor

from orquestador.gestor import Orquestador, Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion

RAIZ = Path(__file__).resolve().parents[3]
PORTAL_SIMULADO = RAIZ / "datasets/portal_simulado"
NAVEGADORES = RAIZ / "models/playwright"


class Beto:
    intencion = "intencion_desconocida"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class Recomendador:
    def __init__(self, nombre="Pintura al óleo", centro="Benicalap"):
        self.nombre, self.centro = nombre, centro

    def buscar(self, peticion, filtros, tipos):
        return ResultadoBusqueda(Propuesta("pintura", "pintura", self.nombre, self.centro, None,
                                           "https://www.valencia.es/apuntate-online/", None, .9, False), "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Municipal:
    def localizar(self, propuesta):
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                     "listado_municipal")


def dialogo(portal, recomendador=None):
    beto = Beto()
    gestor = Orquestador(beto, recomendador or Recomendador(), extractor=Extractor(), localizador=Municipal(),
                         recoger_datos=True, portal=portal)
    s = gestor.crear_sesion()

    def turno(texto, intencion="intencion_desconocida"):
        beto.intencion = intencion
        return gestor.procesar(s, texto)

    return s, turno


def hasta_el_formulario(turno):
    turno("quiero apuntarme a pintura", "solicitar_actividad")
    # Con el navegador del servidor no hace falta pedir «muéstrame el formulario».
    assert turno("sí", "aceptar_actividad").motivo == "confirmar_apertura"


RESPUESTAS = (("primer apellido", "García"), ("segundo apellido", "López"), ("nombre", "María"),
              ("documento", "1 2 3 4 5 6 7 8 Z"), ("dni", "1 2 3 4 5 6 7 8 Z"), ("teléfono", "6 1 2 3 4 5 6 7 8"),
              ("correo", "maria arroba example punto com"), ("código postal", "4 6 0 2 5"))


def dictar_datos(turno, **cambios):
    """Dicta lo que se pregunte. `cambios` sustituye respuestas: dictar_datos(turno, teléfono="…")."""
    respuestas = tuple((clave, cambios.get(clave.replace(" ", "_"), v)) for clave, v in RESPUESTAS)
    r = turno("sí")  # al permiso para usar los datos
    while r.estado.value == "espera_dato":
        dicho = next(v for clave, v in respuestas if clave in r.texto.lower())
        r = turno(dicho)
        # Un nombre dicho tal cual se guarda sin preguntar (PR #23); el resto se confirma.
        if r.estado.value == "espera_confirmacion_dato":
            r = turno("sí")
        else:
            assert clave_nombre(dicho, respuestas), (dicho, r.texto)
    return r


def clave_nombre(dicho, respuestas):
    return any(v == dicho and clave in {"nombre", "primer apellido", "segundo apellido", "apellidos"}
               for clave, v in respuestas)


# --- Doble del navegador: comprueba la lógica del diálogo sin Playwright ------------------------

class SesionFalsa:
    def __init__(self, fases):
        from resolver_pagina.inscripcion import Control, EstadoPortal
        self.EstadoPortal = EstadoPortal
        etiquetas = ["Nombre *", "Primer apellido *", "NIF/NIE *", "Teléfono *", "Correo electrónico *"]
        controles = [Control(i, e, "texto", True) for i, e in enumerate(etiquetas)]
        controles += [Control(5, "Declaro que estoy empadronado en València *", "casilla", True),
                      Control(6, "Quiero recibir publicidad", "casilla", False)]
        self._formulario = EstadoPortal("formulario", campos=tuple(etiquetas), controles=tuple(controles),
                                        se_puede_enviar=True)
        self.fases = fases
        self.formulario = None
        self.estado = self._siguiente()
        self.rellenado = None
        self.enviada = False
        self.cerrada = False

    def _siguiente(self):
        fase = self.fases.pop(0)
        if fase == "formulario":
            self.formulario = self._formulario
            return self.formulario
        if fase == "aviso":
            return self.EstadoPortal("aviso", bloqueo="aviso", aviso_texto="Hay que ser mayor de 60 años.",
                                     aviso_boton="Cerrar aviso")
        return self.EstadoPortal(fase, bloqueo="identificacion" if fase == "bloqueo" else None)

    def cerrar_aviso(self, texto, boton):
        assert (texto, boton) == ("Hay que ser mayor de 60 años.", "Cerrar aviso")
        self.estado = self._siguiente()
        return self.estado

    def rellenar(self, valores, casillas):
        self.rellenado = (dict(valores), set(casillas))
        return self.estado

    fase_envio = "enviada"

    def enviar(self):
        self.enviada = True
        return self.EstadoPortal(self.fase_envio, localizador="PV-0007")

    def cerrar(self):
        self.cerrada = True


class PortalFalso:
    def __init__(self, *fases):
        self.fases = list(fases)
        self.sesiones = []

    def abrir(self, nombre, centro):
        assert (nombre, centro) == ("Pintura al óleo", "Benicalap")
        sesion = SesionFalsa(self.fases)
        self.sesiones.append(sesion)
        return sesion


def test_inscripcion_completa_con_aviso_declaracion_y_confirmacion_final():
    portal = PortalFalso("aviso", "formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    aviso = turno("sí")
    assert aviso.motivo == "confirmar_aviso_municipal" and "mayor de 60" in aviso.texto
    formulario = turno("sí")
    assert formulario.motivo == "formulario_verificado" and formulario.estado.value == "espera_autorizacion_datos"
    r = dictar_datos(turno)
    assert r.motivo == "confirmar_declaracion" and "empadronado" in r.texto
    # La publicidad (optativa) nunca se pregunta ni se marca.
    r = turno("sí, es cierto")
    assert r.motivo == "confirmar_envio" and "¿Envío la solicitud?" in r.texto
    sesion = portal.sesiones[0]
    valores, casillas = sesion.rellenado
    # El primer formato es el principal; los demás solo se prueban si el formulario no lo acepta.
    assert {i: v[0] for i, v in valores.items()} == {0: "María", 1: "García", 2: "12345678Z", 3: "612345678",
                                                     4: "maria@example.com"}
    assert "12345678-Z" in valores[2] and "+34612345678" in valores[3]
    assert casillas == {5}
    assert not sesion.enviada
    r = turno("sí")
    assert sesion.enviada and sesion.cerrada
    assert r.motivo == "solicitud_enviada" and "PV-0007" in r.texto
    assert "P, V, 0, 0, 0, 7" in s.texto_voz
    assert s.datos == {} and s.portal_servidor is None


def test_sin_un_si_literal_no_se_envia():
    portal = PortalFalso("formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    turno("sí")
    dictar_datos(turno)
    turno("sí")
    sesion = portal.sesiones[0]
    # Una respuesta ambigua no envía: la pregunta caduca y nada se manda.
    turno("bueno, no sé, quizá", "aceptar_actividad")
    assert not sesion.enviada
    r = turno("no")
    assert not sesion.enviada
    # Se puede pedir otra vez; vuelve a preguntar antes de enviar.
    r = turno("envíala")
    assert r.motivo == "confirmar_envio" and not sesion.enviada
    r = turno("no quiero")
    assert r.motivo == "envio_rechazado" and not sesion.enviada


def test_rechazar_una_declaracion_cierra_sin_enviar():
    portal = PortalFalso("formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    turno("sí")
    dictar_datos(turno)
    r = turno("no")
    sesion = portal.sesiones[0]
    assert r.motivo == "declaracion_rechazada" and sesion.cerrada and not sesion.enviada
    assert s.declaraciones_aceptadas == set()


def test_login_o_captcha_se_explican_y_no_se_intentan():
    portal = PortalFalso("bloqueo")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    r = turno("sí")
    assert r.motivo == "bloqueo_municipal" and "iniciar sesión" in r.texto
    assert portal.sesiones[0].cerrada and s.portal_servidor is None


def test_si_la_pagina_pide_el_pago_se_para_y_no_lee_la_tarjeta():
    portal = PortalFalso("pago")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    r = turno("sí")
    assert r.motivo == "pago_municipal" and "lo haces tú" in r.texto and "no he pagado nada" in r.texto
    assert r.siguiente_modulo == "mostrar_portal"
    assert portal.sesiones[0].cerrada and s.portal_servidor is None


def test_tras_enviar_los_datos_el_pago_lo_hace_la_persona():
    portal = PortalFalso("formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    turno("sí")
    dictar_datos(turno)
    turno("sí, es cierto")
    sesion = portal.sesiones[0]
    sesion.fase_envio = "pago"
    r = turno("sí")
    assert sesion.enviada and r.motivo == "pago_municipal" and r.siguiente_modulo == "mostrar_portal"
    assert "yo no manejo datos de tarjeta" in r.texto
    assert s.datos == {} and s.portal_servidor is None


def test_sin_plazas():
    portal = PortalFalso("sin_plazas")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    r = turno("sí")
    assert r.motivo == "sin_plazas" and portal.sesiones[0].cerrada


@pytest.mark.parametrize("respuesta, hay_alternativa, motivo", [
    ("Sí, por favor", True, "recomendacion"),
    ("Sí", False, "recomendacion_vacia"),
    ("No", True, "busqueda_descartada"),
])
def test_sin_plazas_la_respuesta_conserva_los_filtros_y_excluye_la_ficha(respuesta, hay_alternativa, motivo):
    class Catalogo(Recomendador):
        consultas = []

        def abiertas(self, filtros, excluir, *, fichas_rechazadas):
            self.consultas.append((filtros, fichas_rechazadas))
            candidatas = {"pintura": "Pintura al óleo"}
            if hay_alternativa:
                candidatas["pintura_otro_centro"] = "Pintura en el centro de Campanar"
            return [{"nombre": nombre} for ficha, nombre in candidatas.items() if ficha not in fichas_rechazadas]

    catalogo = Catalogo()
    portal = PortalFalso("sin_plazas")
    _, turno = dialogo(portal, catalogo)
    turno("Quiero pintura en Valencia por la tarde", "solicitar_actividad")
    assert turno("Sí").motivo == "confirmar_apertura"
    assert turno("Sí").motivo == "sin_plazas"
    r = turno(respuesta)
    assert r.motivo == motivo and "Pintura al óleo" not in r.texto and len(portal.sesiones) == 1
    if respuesta == "No":
        assert not catalogo.consultas
    else:
        assert catalogo.consultas == [({"municipio": "València", "horario": "tarde"}, {"pintura"})]
        assert ("Campanar" in r.texto) == hay_alternativa


def test_borrar_los_datos_cierra_la_pagina_rellenada():
    portal = PortalFalso("formulario")
    s, turno = dialogo(portal)
    hasta_el_formulario(turno)
    turno("sí, apúntame")
    assert turno("sí").estado.value == "espera_dato"
    turno("María")
    turno("borra mis datos")
    assert portal.sesiones[0].cerrada and s.portal_servidor is None


# --- Navegador real (Playwright) contra el portal simulado ----------------------------------------

con_navegador = pytest.mark.skipif(
    importlib.util.find_spec("playwright") is None or not NAVEGADORES.exists(),
    reason="Playwright no instalado: uv sync --group inscripcion y playwright install chromium-headless-shell")


@pytest.fixture(scope="module")
def navegador():
    from resolver_pagina.inscripcion import NavegadorMunicipal
    nav = NavegadorMunicipal(portal_simulado=PORTAL_SIMULADO, espera=8)
    yield nav
    nav.cerrar()


@con_navegador
def test_dialogo_completo_con_el_navegador_y_el_portal_simulado(navegador):
    navegador.envios_simulados.clear()
    s, turno = dialogo(navegador)
    hasta_el_formulario(turno)
    assert turno("sí").motivo == "confirmar_aviso_municipal"
    formulario = turno("sí")
    assert formulario.motivo == "formulario_verificado"
    assert "segundo apellido" not in formulario.texto.lower() and "código postal" not in formulario.texto.lower()
    r = dictar_datos(turno)
    for _ in range(3):  # empadronado, pensionista, privacidad
        assert r.motivo == "confirmar_declaracion", r.texto
        r = turno("sí")
    assert r.motivo == "confirmar_envio"
    assert navegador.envios_simulados == []
    r = turno("sí, envíala")
    assert r.motivo == "solicitud_enviada", r.texto
    # El portal exige «12345678-Z» y un tipo de documento: se adapta sin preguntar nada más.
    assert navegador.envios_simulados == [{
        "curso": 11, "nombre": "María", "ape1": "García", "ape2": "", "tipodoc": "DNI / NIF",
        "nif": "12345678-Z", "tel": "612345678", "correo": "maria@example.com", "cp": "",
        "empadronado": "on", "pensionista": "on", "privacidad": "on"}]  # sin boletín
    assert s.datos == {} and s.portal_servidor is None


@con_navegador
@pytest.mark.parametrize("nombre,centro,motivo", [
    ("Informática básica", "Russafa", "bloqueo_municipal"),
    ("Yoga suave", "Benimaclet", "bloqueo_municipal"),
    ("Ajedrez", "Campanar", "sin_plazas"),
    ("Natación", "Benicalap", "formulario_no_verificado"),
])
def test_casos_que_paran_sin_enviar(navegador, nombre, centro, motivo):
    navegador.envios_simulados.clear()
    s, turno = dialogo(navegador, Recomendador(nombre, centro))
    hasta_el_formulario(turno)
    assert turno("sí").motivo == motivo
    assert navegador.envios_simulados == [] and s.portal_servidor is None


@con_navegador
def test_modo_tablet_acepta_cualquier_actividad_del_catalogo():
    from resolver_pagina.inscripcion import NavegadorMunicipal
    nav = NavegadorMunicipal(portal_simulado=PORTAL_SIMULADO, espera=8, cualquier_actividad=True)
    try:
        s, turno = dialogo(nav, Recomendador("Bolillos", "Campanar"))
        hasta_el_formulario(turno)
        assert turno("sí").motivo == "confirmar_aviso_municipal"
        assert turno("sí").motivo == "formulario_verificado"
        assert nav.reservas_simuladas == ["99"]
    finally:
        nav.cerrar()


def test_en_modo_simulado_toda_actividad_municipal_va_al_portal_de_pruebas():
    from orquestador.adaptadores import LocalizadorPortalSimulado

    class Original:
        def localizar(self, propuesta):
            return ResultadoLocalizacion("https://centro.example/clase-de-prueba", "formulario_verificado")

    loc = LocalizadorPortalSimulado(Original())
    municipal = Propuesta("a", "acuarela", "Acuarela", None, None, "https://www.valencia.es/folleto.pdf", None, .9)
    r = loc.localizar(municipal)
    assert r.url == LocalizadorPortalSimulado.URL and r.motivo == "listado_municipal"
    privada = replace(municipal, tipo_tramite="solicitud_clase_prueba")
    assert loc.localizar(privada).url == "https://centro.example/clase-de-prueba"
