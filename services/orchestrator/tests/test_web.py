"""Catálogo prioritario y búsqueda web de respaldo, sin red ni modelos."""

from datetime import date
import unittest

from orquestador.adaptadores import (LocalizadorCompuesto, LocalizadorWeb,
                                     RecomendadorCompuesto, RecomendadorWeb)
from orquestador.gestor import (Estado, Orquestador, Prediccion, Propuesta,
                                ResultadoBusqueda, ResultadoLocalizacion)
from orquestador.prototipo import dominios_seleccionados

URL = "https://www.circowonderland.example/entradas"


def test_solo_las_fuentes_seleccionadas_son_dominios_preferidos():
    assert dominios_seleccionados() == frozenset({"www.valencia.es", "inscripciones.torrent.es"})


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
        self.assertIsNone(r.propuesta.fecha_inicio)  # la fecha extraída de la petición no es un dato de la ficha

    def test_fecha_indicada_no_se_ignora_en_el_respaldo(self):
        r = RecomendadorWeb(ResolverDoble(web())).buscar("circo", {"fecha_actividad": "2026-12-29"}, set())
        self.assertEqual(r.motivo, "no_encontrado")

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
    def test_catalogo_tiene_prioridad(self):
        p = Propuesta("c1", "t", "Taller", None, None, "https://www.valencia.es/a", None, .9)
        resolver = ResolverDoble(web())
        catalogo = RespaldoDoble(ResultadoBusqueda(p, "propuesta"))
        r = RecomendadorCompuesto(catalogo, RecomendadorWeb(resolver)).buscar("x", {}, set())
        self.assertIs(r.propuesta, p)
        self.assertEqual(resolver.llamadas, [])

    def test_web_de_respaldo_si_catalogo_sin_cobertura(self):
        resolver = ResolverDoble(web())
        catalogo = RespaldoDoble()
        r = RecomendadorCompuesto(catalogo, RecomendadorWeb(resolver)).buscar("x", {}, set())
        self.assertEqual(r.propuesta.url_fuente, URL)
        self.assertEqual(catalogo.llamadas, 1)

    def test_plazo_cerrado_catalogo_no_busca_en_web(self):
        resolver = ResolverDoble(web())
        catalogo = RespaldoDoble(ResultadoBusqueda(None, "plazo_cerrado"))
        r = RecomendadorCompuesto(catalogo, RecomendadorWeb(resolver)).buscar("x", {}, set())
        self.assertEqual((r.motivo, resolver.llamadas), ("plazo_cerrado", []))

    def test_sin_claves_conserva_resultado_del_catalogo(self):
        from resolver_pagina import FaltaClave

        def resolver(*args, **kwargs):
            raise FaltaClave("prueba")

        local = RespaldoDoble()
        assert RecomendadorCompuesto(local, RecomendadorWeb(resolver)).buscar("x", {}, set()) is local.resultado

    def test_filtro_de_centro_no_se_descarta_en_la_web(self):
        resolver = ResolverDoble(web())
        local = RespaldoDoble()
        r = RecomendadorCompuesto(local, RecomendadorWeb(resolver)).buscar("yoga", {"centro_id": 6}, set())
        self.assertIs(r, local.resultado)
        self.assertEqual(resolver.llamadas, [])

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
        g = Orquestador(beto, RecomendadorCompuesto(RespaldoDoble(), RecomendadorWeb(res)),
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
    assert oferta.motivo == "confirmar_apertura" and not oferta.campos_formulario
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


def test_ficha_del_catalogo_conduce_al_formulario_sin_consultar_la_web_general():
    fuente = "https://www.valencia.es/cas/mayores/inicio/-/content/circo-actividades-personas-mayores"
    portal = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4"
    canonica = Propuesta("c1", "circo_navidad", "Celebración de Navidad: circo Wonderland",
                          None, "2026-12-28", fuente, portal, .9)
    beto = BETODoble()
    resolver = ResolverDoble(web(url=fuente))
    recomendado = RecomendadorCompuesto(RespaldoDoble(ResultadoBusqueda(canonica, "propuesta")),
                                         RecomendadorWeb(resolver))
    g = Orquestador(beto, recomendado, localizador=LocalizadorWeb(), reloj=lambda: date(2026, 12, 10))
    s = g.crear_sesion()
    g.procesar(s, "quiero ir al circo")
    beto.intencion = "aceptar_actividad"
    oferta = g.procesar(s, "sí")
    assert oferta.motivo == "confirmar_apertura" and oferta.url_portal == portal
    beto.intencion = "abrir_formulario"
    assert g.procesar(s, "Quisiera ver el impreso de alta aquí.").motivo == "confirmar_apertura"
    apertura = g.procesar(s, "sí, por favor")
    r = g.recibir_formulario_municipal(s, apertura.apertura_municipal, ("Nombre*", "Correo electrónico"))
    assert r.motivo == "formulario_verificado" and r.url_portal is None
    assert r.campos_formulario == ("Nombre*", "Correo electrónico")
    assert resolver.llamadas == []


def test_la_web_no_sustituye_una_aclaracion_del_catalogo():
    candidata = Propuesta("c2", "curso", "Curso", None, None, "https://www.valencia.es/curso",
                          None, .8)
    catalogo = RespaldoDoble(ResultadoBusqueda(None, "abstencion_semantica", candidata))
    web_resolver = ResolverDoble(web())
    r = RecomendadorCompuesto(catalogo, RecomendadorWeb(web_resolver)).buscar("curso", {}, set())
    assert r.candidata_aclaracion is candidata and web_resolver.llamadas == []
