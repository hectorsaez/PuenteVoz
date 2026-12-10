"""Vía principal por búsqueda web: resolver_pagina sustituido, sin red ni modelos."""

from datetime import date
import unittest

from orquestador.adaptadores import (LocalizadorCompuesto, LocalizadorWeb,
                                     RecomendadorCompuesto, RecomendadorWeb)
from orquestador.gestor import (Estado, Orquestador, Prediccion, Propuesta,
                                ResultadoBusqueda, ResultadoLocalizacion)

URL = "https://www.circowonderland.example/entradas"


class BETODoble:
    def __init__(self):
        self.intencion = "solicitar_actividad"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class ResolverDoble:
    def __init__(self, respuesta):
        self.respuesta, self.llamadas = respuesta, []

    def __call__(self, texto, ciudad_por_defecto=None, **kw):
        self.llamadas.append((texto, ciudad_por_defecto))
        return self.respuesta


def web(accion="enviar", url=URL, **extra):
    return {"accion": accion, "url": url, "titulo": "Circo Wonderland", "confianza": .9,
            "entidad": {"evento": "Circo Wonderland", "fecha": "2026-12-28"}, **extra}


class RespaldoDoble:
    def __init__(self, resultado=None):
        self.resultado = resultado or ResultadoBusqueda(None, "sin_oferta_disponible")
        self.llamadas = 0

    def buscar(self, peticion, filtros, tipos_rechazados):
        self.llamadas += 1
        return self.resultado

    def vigente(self, propuesta, filtros):
        return True


class PruebasRecomendadorWeb(unittest.TestCase):
    def test_propuesta_desde_la_web(self):
        r = RecomendadorWeb(ResolverDoble(web(url_inscripcion=URL + "/form"))).buscar("circo", {}, set())
        self.assertEqual(r.motivo, "propuesta")
        self.assertEqual((r.propuesta.nombre, r.propuesta.url_fuente, r.propuesta.url_tramite),
                         ("Circo Wonderland", URL, URL + "/form"))
        self.assertTrue(r.propuesta.tipo.startswith("web:"))

    def test_confirmar_tambien_propone(self):
        self.assertEqual(RecomendadorWeb(ResolverDoble(web("confirmar"))).buscar("x", {}, set()).motivo, "propuesta")

    def test_sin_resultado_o_plazo_cerrado(self):
        self.assertEqual(RecomendadorWeb(ResolverDoble({"accion": "no_encontrado"})).buscar("x", {}, set()).motivo, "no_encontrado")
        self.assertEqual(RecomendadorWeb(ResolverDoble(web("plazo_cerrado"))).buscar("x", {}, set()).motivo, "plazo_cerrado")

    def test_url_no_http_se_descarta(self):
        self.assertIsNone(RecomendadorWeb(ResolverDoble(web(url="javascript:alert(1)"))).buscar("x", {}, set()).propuesta)

    def test_url_rechazada_no_se_repite(self):
        r = RecomendadorWeb(ResolverDoble(web()))
        self.assertIsNone(r.buscar("x", {}, {"web:" + URL}).propuesta)

    def test_pasa_ciudad_del_extractor(self):
        res = ResolverDoble(web())
        RecomendadorWeb(res).buscar("circo", {"municipio": "València"}, set())
        self.assertEqual(res.llamadas, [("circo", "València")])

    def test_peticion_vacia_no_consulta(self):
        res = ResolverDoble(web())
        self.assertEqual(RecomendadorWeb(res).buscar("  ", {}, set()).motivo, "peticion_vacia")
        self.assertEqual(res.llamadas, [])

    def test_errores_se_propagan(self):
        def falla(*a, **k):
            raise RuntimeError("sin red")
        with self.assertRaises(RuntimeError):
            RecomendadorWeb(falla).buscar("x", {}, set())


class PruebasCompuesto(unittest.TestCase):
    def test_web_tiene_prioridad(self):
        respaldo = RespaldoDoble()
        r = RecomendadorCompuesto(RecomendadorWeb(ResolverDoble(web())), respaldo).buscar("x", {}, set())
        self.assertEqual(r.motivo, "propuesta")
        self.assertEqual(respaldo.llamadas, 0)

    def test_respaldo_si_la_web_no_encuentra(self):
        p = Propuesta("c1", "t", "Taller", None, None, "https://www.valencia.es/a", None, .9)
        respaldo = RespaldoDoble(ResultadoBusqueda(p, "propuesta"))
        r = RecomendadorCompuesto(RecomendadorWeb(ResolverDoble({"accion": "no_encontrado"})), respaldo).buscar("x", {}, set())
        self.assertIs(r.propuesta, p)

    def test_plazo_cerrado_web_no_cae_al_catalogo(self):
        respaldo = RespaldoDoble()
        r = RecomendadorCompuesto(RecomendadorWeb(ResolverDoble(web("plazo_cerrado"))), respaldo).buscar("x", {}, set())
        self.assertEqual((r.motivo, respaldo.llamadas), ("plazo_cerrado", 0))

    def test_localizador_segun_origen(self):
        class Cat:
            def localizar(self, p):
                return ResultadoLocalizacion("https://www.valencia.es/p", "portal_localizado")
        loc = LocalizadorCompuesto(LocalizadorWeb(), Cat())
        web_p = Propuesta("web:" + URL, "web:" + URL, "C", None, None, URL, None, .9)
        cat_p = Propuesta("c1", "t", "T", None, None, "https://www.valencia.es/a", None, .9)
        self.assertEqual(loc.localizar(web_p).url, URL)
        self.assertEqual(loc.localizar(cat_p).url, "https://www.valencia.es/p")


class PruebasFlujo(unittest.TestCase):
    def test_de_la_peticion_al_portal_web(self):
        res = ResolverDoble(web(url_inscripcion=URL + "/form"))
        beto = BETODoble()
        g = Orquestador(beto, RecomendadorCompuesto(RecomendadorWeb(res), RespaldoDoble()),
                        localizador=LocalizadorCompuesto(LocalizadorWeb(), None),
                        reloj=lambda: date(2026, 12, 9))
        s = g.crear_sesion()
        r = g.procesar(s, "quiero ir al circo Wonderland")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        beto.intencion = "aceptar_actividad"
        r = g.procesar(s, "sí")
        self.assertEqual((r.estado, r.url_portal), (Estado.PORTAL_LOCALIZADO, URL + "/form"))


if __name__ == "__main__":
    unittest.main()


def test_solo_ficha_no_inicia_recogida():
    from extractor import Extractor
    beto = BETODoble()
    gestor = Orquestador(beto, RecomendadorWeb(ResolverDoble(web())), extractor=Extractor(),
                         localizador=LocalizadorWeb(), recoger_datos=True)
    s = gestor.crear_sesion()
    gestor.procesar(s, "Quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    r = gestor.procesar(s, "sí")
    assert r.url_portal == URL and not r.campos_formulario and r.motivo == "solo_pagina"
    assert gestor.procesar(s, "sí").estado == Estado.PORTAL_LOCALIZADO


def test_abrir_formulario_municipal_por_voz():
    url = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4"
    beto = BETODoble()
    gestor = Orquestador(beto, RecomendadorWeb(ResolverDoble(web(url_inscripcion=url))),
                         localizador=LocalizadorWeb())
    s = gestor.crear_sesion()
    gestor.procesar(s, "quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    oferta = gestor.procesar(s, "sí")
    assert oferta.motivo == "listado_municipal" and not oferta.campos_formulario
    beto.intencion = "abrir_formulario"
    peticion = gestor.procesar(s, "¿Puedes enseñarme la hoja que habría que rellenar?")
    assert peticion.motivo == "confirmar_apertura" and not peticion.apertura_municipal
    negativa = gestor.procesar(s, "No, todavía no.")
    assert negativa.motivo == "apertura_rechazada" and not negativa.apertura_municipal
    # Afirmar una vez rechazada la apertura no la autoriza.
    beto.intencion = "intencion_desconocida"
    assert not gestor.procesar(s, "sí").apertura_municipal
    beto.intencion = "abrir_formulario"
    assert gestor.procesar(s, "Pon en pantalla el impreso.").motivo == "confirmar_apertura"
    apertura = gestor.procesar(s, "sí")
    assert apertura.siguiente_modulo == "abrir_formulario_municipal" and apertura.url_portal == url
    repetida = gestor.procesar(s, "Enséñame otra vez la solicitud.")
    assert repetida.motivo == "formulario_en_curso" and repetida.siguiente_modulo is None
    assert repetida.apertura_municipal == apertura.apertura_municipal


def test_noticia_municipal_en_web_conduce_al_formulario_de_la_misma_ficha():
    fuente = "https://www.valencia.es/cas/mayores/inicio/-/content/circo-actividades-personas-mayores"
    portal = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4"
    canonica = Propuesta("c1", "circo_navidad", "Celebración de Navidad: circo Wonderland",
                          None, "2026-12-28", fuente, portal, .9)
    beto = BETODoble()
    recomendado = RecomendadorCompuesto(RecomendadorWeb(ResolverDoble(web(url=fuente))),
                                         RespaldoDoble(ResultadoBusqueda(canonica, "propuesta")))
    g = Orquestador(beto, recomendado, localizador=LocalizadorWeb(), reloj=lambda: date(2026, 12, 10))
    s = g.crear_sesion()
    g.procesar(s, "quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    oferta = g.procesar(s, "sí")
    assert oferta.motivo == "listado_municipal" and oferta.url_portal == portal
    beto.intencion = "abrir_formulario"
    assert g.procesar(s, "Quisiera ver el impreso de alta aquí.").motivo == "confirmar_apertura"
    apertura = g.procesar(s, "sí, por favor")
    r = g.recibir_formulario_municipal(s, apertura.apertura_municipal, ("Nombre*", "Correo electrónico"))
    assert r.motivo == "formulario_verificado" and r.url_portal is None
    assert r.campos_formulario == ("Nombre*", "Correo electrónico")


def test_no_usa_el_portal_de_otra_actividad_aunque_la_web_sea_municipal():
    otra = Propuesta("c2", "curso", "Curso", None, None, "https://www.valencia.es/curso",
                      "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4", .9)
    fuente = "https://www.valencia.es/circo"
    r = RecomendadorCompuesto(RecomendadorWeb(ResolverDoble(web(url=fuente))),
                             RespaldoDoble(ResultadoBusqueda(otra, "propuesta"))).buscar("circo", {}, set())
    assert r.propuesta.url_fuente == fuente and r.propuesta.url_tramite is None
