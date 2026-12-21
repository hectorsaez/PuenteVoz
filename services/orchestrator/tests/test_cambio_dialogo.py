"""Transiciones de tema seguras incluso cuando BETO favorece el estado anterior."""
from datetime import date

from extractor import Extractor
from orquestador.gestor import (
    ABRIR_FORMULARIO, CONTEXTO_BUSQUEDA, Estado, Orquestador, Prediccion, Propuesta,
    ResultadoBusqueda, ResultadoLocalizacion,
)


class Clasificador:
    def clasificar_contextual(self, texto, contexto, **kw):
        if kw.get("municipal"):
            return Prediccion(ABRIR_FORMULARIO, .98)
        if contexto == CONTEXTO_BUSQUEDA:
            if "fiesta" in texto or "ejercicio" in texto:
                return Prediccion("solicitar_actividad", .86)
        return Prediccion("intencion_desconocida", .76)

    def clasificar(self, texto, contexto):
        return self.clasificar_contextual(texto, contexto)


class Recomendador:
    def __init__(self):
        self.peticiones = []

    def buscar(self, peticion, filtros, excluidos):
        self.peticiones.append((peticion, filtros, excluidos))
        return ResultadoBusqueda(
            Propuesta(peticion, peticion, peticion, None, None, "https://www.valencia.es/",
                      None, .95), "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Portal:
    def localizar(self, _):
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                     "listado_municipal")


def sistema():
    g = Orquestador(Clasificador(), Recomendador(), extractor=Extractor(), localizador=Portal(),
                    reloj=lambda: date(2026, 12, 10), recoger_datos=True)
    s = g.crear_sesion()
    g.procesar(s, "Quisiera ir a una fiesta.")
    g.procesar(s, "Sí")
    return g, s


def test_cambio_durante_pregunta_de_permiso_precede_a_la_intencion_del_formulario():
    g,s = sistema()
    assert s.motivo_previo == "confirmar_apertura" and s.apertura_municipal is None
    r = g.procesar(s, "Me apetece hacer ejercicio.")
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.nombre == "Me apetece hacer ejercicio."
    assert not r.apertura_municipal and not s.confirmacion_apertura and not s.url_portal


def test_cambio_con_apertura_en_curso_retira_el_identificador_y_rechaza_el_retorno():
    class Normal(Clasificador):
        def clasificar_contextual(self, texto, contexto, **kw):
            if kw.get("municipal") and not "ejercicio" in texto:
                return Prediccion(ABRIR_FORMULARIO, .96)
            return super().clasificar_contextual(texto, contexto)
    g,s = sistema()
    g.clasificador = Normal()
    g.procesar(s, "Muéstrame la hoja.")
    anterior = g.procesar(s, "Sí").apertura_municipal
    r = g.procesar(s, "Me apetece hacer ejercicio.")
    assert r.estado == Estado.ESPERA_ACEPTACION and anterior and not r.apertura_municipal
    assert g.recibir_formulario_municipal(s, anterior, ("Nombre",)) is None
    assert not s.campos_formulario and not s.listado_municipal


def test_cambio_desde_dictado_no_envia_el_turno_al_buscador():
    g,s = sistema()
    g.procesar(s, "Muéstrame la hoja.")
    apertura = g.procesar(s, "Sí").apertura_municipal
    g.recibir_formulario_municipal(s, apertura, ("Nombre completo*",))
    g.procesar(s, "Sí")
    g.procesar(s, "Sí, autorizo.")
    assert s.estado == Estado.ESPERA_DATO
    r = g.procesar(s, "Me apetece hacer ejercicio, me llamo Nombre Ficticio.")
    assert r.motivo == "cambio_desde_datos" and s.estado == Estado.INICIO
    assert len(g.recomendador.peticiones) == 1 and not s.datos and not s.dato_pendiente
    assert "Ficticio" not in r.texto and not s.campos_formulario
    assert g.procesar(s, "Me apetece hacer ejercicio.").estado == Estado.ESPERA_ACEPTACION


def test_preguntar_por_un_aspecto_del_mismo_evento_no_reinicia_la_busqueda():
    g, s = sistema()
    g.clasificador.clasificar_contextual = lambda *a, **k: Prediccion("solicitar_actividad", .95)
    r = g.procesar(s, "¿Me puedes explicar cómo llegar a este evento?")
    assert r.motivo == "detalle_no_verificado"
    assert r.estado == Estado.PORTAL_LOCALIZADO and s.propuesta
    assert len(g.recomendador.peticiones) == 1


class BuscaConCualquierFrase(Clasificador):
    """Peor caso: el modelo toma cualquier frase por una búsqueda nueva."""
    def clasificar_contextual(self, texto, contexto, **kw):
        if kw.get("municipal"):
            return Prediccion(ABRIR_FORMULARIO, .98)
        return Prediccion("solicitar_actividad", .95)


def dictando(campo_formulario):
    g, s = sistema()
    g.procesar(s, "Muéstrame la hoja.")
    apertura = g.procesar(s, "Sí").apertura_municipal
    g.recibir_formulario_municipal(s, apertura, (campo_formulario + "*",))
    g.procesar(s, "Sí")
    g.procesar(s, "Sí, autorizo.")
    assert s.estado == Estado.ESPERA_DATO
    g.clasificador = BuscaConCualquierFrase()
    return g, s


def test_correo_mal_oido_da_la_ayuda_y_no_borra_el_borrador():
    for oido in ("maria garcia empresa punto com", "mariagarcia.com", "María García, López, punto com"):
        g, s = dictando("Correo electrónico")
        r = g.procesar(s, oido)
        assert r.motivo == "dato_no_valido" and s.estado == Estado.ESPERA_DATO, oido
        assert "arroba" in r.texto and s.campos_formulario and len(g.recomendador.peticiones) == 1


def test_correo_con_la_arroba_pegada_se_entiende_y_se_confirma():
    g, s = dictando("Correo electrónico")
    r = g.procesar(s, "María García, López, Arrobajemail.com")
    assert s.estado == Estado.ESPERA_CONFIRMACION_DATO and "gmail" in r.texto and s.campos_formulario


def test_correo_sin_arroba_ante_un_dominio_corriente_la_pone_sola():
    # Whisper casi nunca escribe la arroba dicha (pruebas del 21/12): delante de gmail, hotmail… se pone sola.
    for oido, correo in (("María García gmail punto com", "mariagarcia@gmail.com"),
                         ("pepe jotmail punto es", "pepe@hotmail.es"), ("juanperezgmail.com", "juanperez@gmail.com")):
        g, s = dictando("Correo electrónico")
        r = g.procesar(s, oido)
        assert s.estado == Estado.ESPERA_CONFIRMACION_DATO and correo in r.texto, oido


def test_telefono_mal_oido_da_la_ayuda_y_no_borra_el_borrador():
    g, s = dictando("Teléfono")
    r = g.procesar(s, "Seis, tres, cinco, ocho, 0 3 7 9.")
    assert r.motivo == "dato_no_valido" and s.estado == Estado.ESPERA_DATO and s.campos_formulario


def test_peticion_nueva_mientras_se_dicta_el_correo_sigue_cambiando_de_tema():
    g, s = dictando("Correo electrónico")
    r = g.procesar(s, "Me apetece hacer ejercicio.")
    assert r.motivo == "cambio_desde_datos" and s.estado == Estado.INICIO and not s.campos_formulario


def test_pregunta_de_busqueda_al_pedir_el_nombre_cambia_de_tema_y_no_se_guarda():
    g, s = dictando("Nombre completo")
    r = g.procesar(s, "¿Hay clases de pilates cerca?")
    assert r.motivo == "cambio_desde_datos" and s.estado == Estado.INICIO and not s.datos


def test_pregunta_que_no_es_busqueda_se_confirma_antes_de_guardarla_como_nombre():
    g, s = dictando("Nombre completo")
    g.clasificador = Clasificador()  # el modelo no la reconoce como búsqueda
    r = g.procesar(s, "¿Paula Sáez Mora?")
    assert s.estado == Estado.ESPERA_CONFIRMACION_DATO and not s.datos and "Paula" in r.texto


def test_un_nombre_normal_se_sigue_guardando_sin_preguntar():
    g, s = dictando("Nombre completo")
    g.clasificador = Clasificador()
    g.procesar(s, "Paula Sáez Mora")
    assert s.datos == {"nombre_completo": "Paula Sáez Mora"}
