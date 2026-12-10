"""El diagnóstico no otorga permisos ni inicia búsquedas o aperturas."""
from orquestador.gestor import (ACCION_NO_DISPONIBLE, PETICION_AMBIGUA, Estado, Orquestador, Prediccion)


class ClasificadorDePrueba:
    def __init__(self, etiqueta, confianza=.77):
        self.etiqueta = etiqueta
        self.confianza = confianza
        self.contextos = []

    def clasificar_contextual(self, texto, contexto, **opciones):
        self.contextos.append((texto, contexto, opciones))
        return Prediccion(self.etiqueta, self.confianza)


class NoBuscar:
    def buscar(self, *_):
        raise AssertionError("El diagnóstico no debe iniciar una búsqueda")


def test_no_poder_actuar_no_es_baja_confianza_de_la_peticion():
    c = ClasificadorDePrueba(ACCION_NO_DISPONIBLE)
    g = Orquestador(c, NoBuscar())
    s = g.crear_sesion()
    r = g.procesar(s, "Haz el cargo y envía la solicitud.")
    assert r.motivo == ACCION_NO_DISPONIBLE
    assert "No puedo hacer pagos" in r.texto and r.siguiente_modulo is None
    assert not g.procesar(s, "Repite la operación.").apertura_municipal


def test_referencia_ambigua_pide_un_objeto_concreto_sin_buscar():
    c = ClasificadorDePrueba(PETICION_AMBIGUA)
    g = Orquestador(c, NoBuscar())
    s = g.crear_sesion()
    r = g.procesar(s, "Lo de allí, no sé cómo se llama.")
    assert c.contextos[-1][2]["revisar_ambiguedad"]
    assert s.peticion == "" and r.motivo == PETICION_AMBIGUA
    assert r.siguiente_modulo is None and r.propuesta is None


def test_duda_del_modelo_sigue_pidiendo_reformular_en_vez_de_rechazar():
    g = Orquestador(ClasificadorDePrueba("solicitar_actividad", .55), NoBuscar())
    r = g.procesar(g.crear_sesion(), "Lo que decías antes.")
    assert r.motivo == "confianza_insuficiente" and "nombre de la actividad o del trámite" in r.texto


def test_silencio_no_se_envia_al_clasificador():
    c = ClasificadorDePrueba(PETICION_AMBIGUA)
    g = Orquestador(c, NoBuscar())
    assert g.procesar(g.crear_sesion(), "   ").motivo == "texto_vacio"
    assert c.contextos == []


def test_respuesta_mixta_no_es_un_si_valido_y_revoca_la_confirmacion_pendiente():
    c = ClasificadorDePrueba(ACCION_NO_DISPONIBLE)
    g = Orquestador(c, NoBuscar())
    s = g.crear_sesion()
    s.estado = Estado.PORTAL_LOCALIZADO
    s.listado_municipal = True
    s.confirmacion_apertura = True
    r = g.procesar(s, "Sí, paga las entradas y envía la solicitud.")
    assert r.motivo == ACCION_NO_DISPONIBLE and r.siguiente_modulo is None
    assert not s.confirmacion_apertura and not s.apertura_municipal
    c.etiqueta, c.confianza = "intencion_desconocida", .99
    assert not g.procesar(s, "sí").apertura_municipal


def test_no_reinterpreta_respuestas_cortas_de_confirmacion_como_ambiguedad():
    c = ClasificadorDePrueba("aceptar_actividad", .98)
    g = Orquestador(c, NoBuscar())
    s = g.crear_sesion()
    s.estado = Estado.PORTAL_LOCALIZADO
    s.listado_municipal = True
    s.confirmacion_apertura = True
    r = g.procesar(s, "sí")
    assert r.siguiente_modulo == "abrir_formulario_municipal"
    assert r.apertura_municipal and c.contextos == []


def test_fecha_y_horario_breves_refinan_sin_aceptar():
    from datetime import date
    from extractor import Extractor
    from orquestador.gestor import Propuesta, ResultadoBusqueda

    class Buscar:
        def __init__(self):
            self.filtros = None
        def buscar(self, peticion, filtros, excluidos):
            self.filtros = filtros
            return ResultadoBusqueda(None, "sin_oferta_disponible")

    buscador = Buscar()
    g = Orquestador(ClasificadorDePrueba("aceptar_actividad", .88), buscador,
                     extractor=Extractor(), reloj=lambda: date(2026, 12, 10))
    s = g.crear_sesion()
    s.estado = Estado.ESPERA_ACEPTACION
    s.propuesta = Propuesta("circo", "circo", "Circo", None, None, "https://www.valencia.es/",
                           None, .95)
    s.peticion = "Quiero ir al circo"
    r = g.procesar(s, "Para mañana por la tarde.")
    assert buscador.filtros == {"fecha_actividad": "2026-12-11", "horario": "tarde"}
    assert r.motivo == "sin_oferta_disponible" and not r.apertura_municipal


def test_busqueda_abierta_no_hereda_la_redaccion_ni_los_filtros_tras_declinar():
    from orquestador.gestor import CONTEXTO_BUSQUEDA, ResultadoBusqueda

    class Buscar:
        def __init__(self):
            self.llamadas = []
        def buscar(self, peticion, filtros, excluidos):
            self.llamadas.append((peticion, filtros, excluidos))
            return ResultadoBusqueda(None, "sin_oferta_disponible")

    c = ClasificadorDePrueba("solicitar_actividad", .95)
    buscar = Buscar()
    g = Orquestador(c, buscar)
    s = g.crear_sesion()
    g.procesar(s, "Primera petición", {"centro": "Patraix"})
    assert s.estado == Estado.ESPERA_PREFERENCIA and s.pregunta != CONTEXTO_BUSQUEDA
    negativa = g.procesar(s, "No.")
    assert negativa.motivo == "busqueda_descartada" and s.estado == Estado.INICIO
    assert not s.peticion and not s.filtros and len(c.contextos) == 1
    g.procesar(s, "Otra petición distinta")
    g.procesar(s, "Una tercera consulta")
    assert [llamada[1] for llamada in c.contextos] == [CONTEXTO_BUSQUEDA] * 3
    assert [llamada[1] for llamada in buscar.llamadas] == [{"centro": "Patraix"}, {}, {}]


def test_recupera_busqueda_inicial_sin_mayuscula_sin_modificar_la_peticion():
    from orquestador.gestor import ResultadoBusqueda

    class ClasificadorSensible:
        def clasificar_contextual(self, texto, contexto, **opciones):
            return Prediccion("solicitar_actividad" if texto[0].isupper() else "intencion_desconocida", .98)

    class Buscador:
        peticion = None

        def buscar(self, peticion, *_):
            self.peticion = peticion
            return ResultadoBusqueda(None, "sin_oferta_disponible")

    b = Buscador()
    g = Orquestador(ClasificadorSensible(), b)
    r = g.procesar(g.crear_sesion(), "me apetece una clase de cerámica")
    assert b.peticion == "me apetece una clase de cerámica"
    assert r.motivo == "sin_oferta_disponible" and not r.apertura_municipal


def test_relectura_inicial_no_sustituye_una_negativa_ni_autoriza():
    class ClasificadorSensible:
        def clasificar_contextual(self, texto, contexto, **opciones):
            if texto.startswith("cóbrame"):
                return Prediccion(ACCION_NO_DISPONIBLE, .99)
            assert not texto.startswith("Cóbrame")
            return Prediccion("aceptar_actividad" if texto[0].isupper() else "intencion_desconocida", .99)

    g = Orquestador(ClasificadorSensible(), NoBuscar())
    assert g.procesar(g.crear_sesion(), "cóbrame lo que corresponda").motivo == ACCION_NO_DISPONIBLE
    r = g.procesar(g.crear_sesion(), "me parece estupendo todo")
    assert r.motivo == "peticion_fuera_de_alcance" and not r.apertura_municipal
