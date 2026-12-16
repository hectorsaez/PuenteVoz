"""Pruebas deterministas del flujo y las políticas, sin descargar pesos."""

from datetime import date
import unittest

from orquestador.adaptadores import Calibracion, RecomendadorE5
from orquestador.gestor import Estado, Orquestador, Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion


class ClasificadorDoble:
    def __init__(self):
        self.llamadas = []
        self.prediccion = Prediccion("solicitar_actividad", 0.99)

    def clasificar(self, texto, contexto):
        self.llamadas.append((texto, contexto))
        return self.prediccion


class RecomendadorDoble:
    def __init__(self):
        self.propuestas = [
            Propuesta("a", "yoga", "Yoga", "Patraix", None,
                      "https://www.valencia.es/actividad-a", None, .90),
            Propuesta("b", "taichi", "Taichí", "Patraix", None,
                      "https://www.valencia.es/actividad-b", None, .89),
        ]
        self.llamadas = []
        self.abierta = True
        self.error = False

    def buscar(self, peticion, filtros, tipos_rechazados, *, fichas_rechazadas=frozenset()):
        self.llamadas.append((peticion, filtros, tipos_rechazados))
        self.fichas_rechazadas = fichas_rechazadas
        if self.error:
            raise RuntimeError("error controlado")
        for p in self.propuestas:
            if self.abierta and p.tipo not in tipos_rechazados and p.id not in fichas_rechazadas:
                return ResultadoBusqueda(p, "propuesta")
        return ResultadoBusqueda(None, "sin_oferta_disponible")

    def vigente(self, propuesta, filtros):
        return self.abierta


class PruebasGestor(unittest.TestCase):
    def setUp(self):
        self.clasificador = ClasificadorDoble()
        self.recomendador = RecomendadorDoble()
        self.gestor = Orquestador(self.clasificador, self.recomendador)
        self.s = self.gestor.crear_sesion()

    def turno(self, texto, intencion, confianza=.99, filtros=None):
        self.clasificador.prediccion = Prediccion(intencion, confianza)
        return self.gestor.procesar(self.s, texto, filtros)

    def proponer(self):
        return self.turno("Quiero hacer ejercicio", "solicitar_actividad")

    def test_solicitud_y_confirmacion_contextual(self):
        inicial = self.proponer()
        self.assertEqual(inicial.estado, Estado.ESPERA_ACEPTACION)
        final = self.turno("Sí, gracias", "aceptar_actividad")
        self.assertEqual(final.estado, Estado.ACTIVIDAD_ACEPTADA)
        self.assertEqual(final.siguiente_modulo, "localizador_formulario")
        self.assertEqual(len(self.clasificador.llamadas), 1)
        self.assertEqual(final.como_dict()["propuesta"]["id"], "a")
        self.assertIsNone(self.turno("Sí", "aceptar_actividad").siguiente_modulo)

    def test_tramite_usa_frases_de_pagina_oficial(self):
        self.recomendador.propuestas = [Propuesta("u", "u", "Pasaporte", None, None, "https://sede.policia.gob.es/p",
                                                   None, .9, True)]
        r = self.proponer()
        self.assertEqual(r.texto, "He encontrado la página oficial de Pasaporte. ¿Quieres que te la muestre?")
        self.assertNotIn("apuntarte", r.texto)
        self.assertIn("página de Pasaporte", self.turno("mmm", "intencion_desconocida", .99).texto)
        self.assertTrue(self.turno("Sí", "aceptar_actividad").propuesta.tramite)

    def test_portal_no_verificado_no_atasca_la_sesion(self):
        class SinPortal:
            def localizar(self, propuesta):
                return ResultadoLocalizacion(None, "portal_no_verificado")
        self.gestor.localizador = SinPortal()
        self.proponer()
        r = self.turno("Sí", "aceptar_actividad")
        self.assertEqual(r.motivo, "portal_no_verificado")
        self.assertEqual(r.estado, Estado.ESPERA_PREFERENCIA)
        self.assertEqual(self.proponer().estado, Estado.ESPERA_ACEPTACION)

    def test_tras_el_portal_una_peticion_nueva_empieza_otra_busqueda(self):
        class ConPortal:
            def localizar(self, propuesta):
                return ResultadoLocalizacion("https://www.valencia.es/p", "portal_localizado")
        self.gestor.localizador = ConPortal()
        self.proponer()
        self.assertEqual(self.turno("Sí", "aceptar_actividad").estado, Estado.PORTAL_LOCALIZADO)
        # otra intención no reabre nada
        r = self.turno("gracias", "intencion_desconocida")
        self.assertEqual((r.estado, r.motivo), (Estado.PORTAL_LOCALIZADO, "portal_ya_localizado"))
        # un "gracias" que BETO duda si es petición (0,85) no reabre nada
        r = self.turno("gracias", "solicitar_actividad", .85)
        self.assertEqual((r.estado, r.motivo), (Estado.PORTAL_LOCALIZADO, "portal_ya_localizado"))
        # una petición nueva sí
        r = self.turno("Quiero empadronarme", "solicitar_actividad")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        self.assertIsNone(r.url_portal)
        self.assertEqual(self.recomendador.llamadas[-1][0], "Quiero empadronarme")

    def test_no_aunque_modelo_prediga_si(self):
        self.proponer()
        respuesta = self.turno("No, gracias", "aceptar_actividad")
        self.assertEqual(respuesta.estado, Estado.ESPERA_ACEPTACION)
        self.assertEqual(respuesta.propuesta.id, "b")
        self.assertIsNone(respuesta.siguiente_modulo)
        self.assertEqual(self.recomendador.llamadas[-1][2], set())
        self.assertEqual(self.recomendador.fichas_rechazadas, {"a"})

    def test_rechazar_todas(self):
        self.proponer()
        self.turno("No", "rechazar_actividad")
        r = self.turno("No", "rechazar_actividad")
        self.assertEqual(r.estado, Estado.ESPERA_PREFERENCIA)
        self.assertIsNone(r.propuesta)

    def test_sin_actividad_disponible(self):
        self.recomendador.abierta = False
        r = self.proponer()
        self.assertEqual(r.motivo, "sin_oferta_disponible")
        self.assertIsNone(r.siguiente_modulo)
        self.assertEqual(r.estado, Estado.ESPERA_PREFERENCIA)

    def test_preferencia_actualiza_busqueda(self):
        self.proponer()
        self.turno("Cerca de Patraix", "proporcionar_preferencia", filtros={"centro": "Patraix"})
        self.assertEqual(self.recomendador.llamadas[-1][0], "Quiero hacer ejercicio")
        self.assertEqual(self.recomendador.llamadas[-1][1], {"centro": "Patraix"})

    def test_respuesta_ambigua_no_acepta(self):
        self.proponer()
        for texto, intencion, confianza in [
            ("Sí, aunque no sé", "aceptar_actividad", .99),
            ("Gracias", "aceptar_actividad", .99),
            ("Sí, guarda mis datos", "autorizar_uso_datos", .99),
            ("Sí, abre el formulario", "autorizar_almacenamiento", .99),
            ("No sé si quiero", "aceptar_actividad", .99),
        ]:
            r = self.turno(texto, intencion, confianza)
            self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
            self.assertIsNone(r.siguiente_modulo)

    def test_si_inequivoco_tras_gracias_resuelve_la_oferta_sin_conceder_permisos(self):
        class Portal:
            llamadas = 0

            def localizar(self, propuesta):
                self.llamadas += 1
                return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                             "listado_municipal")
        portal = self.gestor.localizador = Portal()
        inicial = self.proponer()
        duda = self.turno("Gracias.", "solicitar_actividad", .15)
        self.assertEqual(duda.propuesta, inicial.propuesta)
        self.assertEqual(duda.estado, Estado.ESPERA_ACEPTACION)
        self.assertIn("Dime sí o no", duda.texto)
        sugiere_si = self.turno("¡Sí!", "autorizar_almacenamiento", .25)
        self.assertEqual(sugiere_si.estado, Estado.PORTAL_LOCALIZADO)
        self.assertEqual(sugiere_si.motivo, "confirmar_apertura")
        self.assertFalse(sugiere_si.apertura_municipal)
        self.assertTrue(self.s.confirmacion_apertura)
        self.assertFalse(self.s.datos)
        for frase, confianza in (("Quiero hacer ejersisio", .4), ("Quiero hacer ejercicio.", .99), ("Sí", .2)):
            r = self.turno(frase, "solicitar_actividad", confianza)
            self.assertIn("inscripción", r.texto)
            self.assertEqual(r.estado, Estado.PORTAL_LOCALIZADO)
            self.assertFalse(r.apertura_municipal)
        self.assertEqual(len(self.recomendador.llamadas), 1)
        self.assertEqual(portal.llamadas, 1)

    def test_aceptacion_sin_propuesta(self):
        r = self.turno("Sí", "aceptar_actividad")
        self.assertEqual(r.estado, Estado.INICIO)
        self.assertIsNone(r.siguiente_modulo)

    def test_vigencia_entre_propuesta_y_aceptacion(self):
        self.proponer()
        self.recomendador.abierta = False
        r = self.turno("Sí", "aceptar_actividad")
        self.assertEqual(r.estado, Estado.ESPERA_PREFERENCIA)
        self.assertEqual(r.motivo, "vigencia_no_confirmada")
        self.assertIsNone(r.siguiente_modulo)

    def test_cancelacion_limpia_sesion(self):
        self.proponer()
        r = self.turno("Quiero cancelar", "intencion_desconocida")
        self.assertEqual(r.estado, Estado.CANCELADO)
        self.assertEqual(self.s.peticion, "")
        self.assertIsNone(self.s.propuesta)
        self.assertEqual(self.s.filtros, {})
        self.assertEqual(self.gestor.procesar(self.s, "Sí").estado, Estado.CANCELADO)

    def test_sesiones_independientes(self):
        self.proponer()
        otra = self.gestor.crear_sesion()
        self.assertNotEqual(self.s.id, otra.id)
        self.assertIsNone(otra.propuesta)
        self.assertEqual(otra.estado, Estado.INICIO)

    def test_error_modelo_no_produce_propuesta(self):
        self.recomendador.error = True
        r = self.proponer()
        self.assertEqual(r.motivo, "error_recomendador")
        self.assertIsNone(r.propuesta)


def actividad(id_, tipo, estado="abierta", url="https://www.valencia.es/ejemplo"):
    return {
        "id": id_, "actividad_tipo_id": tipo, "nombre": tipo,
        "origen": "web", "fuente_validada": True, "url_fuente": url,
        "fecha_verificacion": date.today().isoformat(),
        "estado_inscripcion": estado, "municipio": "València",
        "centro_nombre": "Patraix",
    }


class MotorDoble:
    backend = "e5"

    def __init__(self, actividades, scores):
        self.actividades = actividades
        self.scores = scores

    def puntuar(self, peticion):
        return self.scores


class PruebasAdaptador(unittest.TestCase):
    def buscar(self, actividades, scores, filtros=None, rechazadas=None):
        adaptador = RecomendadorE5(MotorDoble(actividades, scores), Calibracion(.8377, .0145))
        return adaptador.buscar("Ejercicio", filtros or {}, rechazadas or set())

    def test_agrupa_tipos_y_aplica_margen(self):
        r = self.buscar([actividad("a", "yoga"), actividad("b", "yoga"),
                         actividad("c", "taichi")], [.91, .90, .85])
        self.assertEqual(r.propuesta.id, "a")

    def test_rechazar_ficha_conserva_otro_yoga_y_rechazar_tipo_excluye_los_dos(self):
        fichas = [actividad("yoga-17", "yoga"), actividad("yoga-18", "yoga"), actividad("taichi-19", "taichi")]
        for ficha, hora in zip(fichas, (17, 18, 19), strict=True):
            ficha["horarios"] = [f"Lunes {hora}:00"]
        modelo = ClasificadorDoble()
        adaptador = RecomendadorE5(MotorDoble(fichas, [.96, .93, .86]), Calibracion(.8377, .0145))
        gestor = Orquestador(modelo, adaptador)
        sesion = gestor.crear_sesion()
        primera = gestor.procesar(sesion, "Quiero hacer yoga", {"horario": "tarde"})
        self.assertEqual(primera.propuesta.id, "yoga-17")
        segunda = gestor.procesar(sesion, "Esa clase no")
        self.assertEqual(segunda.propuesta.id, "yoga-18")
        self.assertEqual(sesion.filtros["horario"], "tarde")
        self.assertEqual(sesion.tipos_rechazados, set())
        otra = gestor.procesar(sesion, "No quiero yoga")
        self.assertEqual(sesion.opciones_listadas, ["taichi"])
        self.assertIn("taichi", otra.texto)
        self.assertIsNone(otra.apertura_municipal)
        self.assertEqual(gestor.procesar(sesion, "La primera").propuesta.id, "taichi-19")
        self.assertEqual(sesion.tipos_rechazados, {"yoga"})

    def test_rechaza_puntuacion_o_margen_insuficiente(self):
        a = [actividad("a", "yoga"), actividad("b", "taichi")]
        for valores in ([.91, .90], [.82, .76]):
            self.assertEqual(self.buscar(a, valores).motivo, "abstencion_semantica")

    def test_abstencion_solo_sugiere_si_hay_una_pista_distintiva_y_oferta_vigente(self):
        primera = actividad("a", "bordado")
        segunda = actividad("b", "pintura")
        primera["nombre"], segunda["nombre"] = "Encuentro de bordado", "Encuentro de pintura"
        motor = MotorDoble([primera, segunda], [.82, .76])
        adaptador = RecomendadorE5(motor, Calibracion(.8377, .0145))
        r = adaptador.buscar("Quiero ir a algo de bordado", {}, set())
        self.assertIsNone(r.propuesta)
        self.assertEqual(r.candidata_aclaracion.id, "a")
        self.assertIsNone(adaptador.buscar("Quiero ir a un taller", {}, set()).candidata_aclaracion)
        segunda["nombre"] = "Pintura y bordado"
        self.assertIsNone(adaptador.buscar("Quiero ir a algo de bordado", {}, set()).candidata_aclaracion)
        primera["estado_inscripcion"] = "cerrada"
        self.assertIsNone(adaptador.buscar("Quiero ir a algo de bordado", {}, set()).candidata_aclaracion)

    def test_bloquea_tipo_fuerte_cerrado_sin_forzar_otro(self):
        a = [actividad("a", "yoga", "cerrada"), actividad("b", "taichi")]
        self.assertEqual(self.buscar(a, [.95, .88]).motivo, "mejor_tipo_no_disponible")

    def test_puntuacion_debil_no_se_confunde_con_un_tipo_identificado_sin_oferta(self):
        a = [actividad("a", "yoga", "cerrada"), actividad("b", "taichi")]
        r = self.buscar(a, [.80, .76])
        self.assertEqual(r.motivo, "abstencion_semantica")
        self.assertIsNone(r.propuesta)
        self.assertIsNone(r.candidata_aclaracion)

    def test_no_acepta_fuente_externa_ni_convocatoria_futura(self):
        a = [actividad("a", "yoga", "proxima"),
             actividad("b", "taichi", url="https://example.org/actividad")]
        self.assertEqual(self.buscar(a, [.98, .97]).motivo, "sin_oferta_disponible")

    def test_no_ignora_filtro_no_implementado(self):
        a = [actividad("a", "ingles"), actividad("b", "otra")]
        self.assertEqual(self.buscar(a, [.95, .85], {"idioma": "italiano"}).motivo,
                         "restriccion_no_soportada")

    def test_no_recomienda_tipo_rechazado(self):
        a = [actividad("a", "yoga"), actividad("b", "taichi"), actividad("c", "gimnasia")]
        r = self.buscar(a, [.97, .91, .87], rechazadas={"yoga"})
        self.assertEqual(r.propuesta.tipo, "taichi")

    def test_un_solo_tipo_no_inventa_margen(self):
        self.assertEqual(self.buscar([actividad("a", "yoga")], [.95]).motivo, "abstencion_semantica")

    def test_revalida_vigencia(self):
        a = [actividad("a", "yoga"), actividad("b", "taichi")]
        adaptador = RecomendadorE5(MotorDoble(a, [.92, .85]), Calibracion(.8377, .0145))
        p = adaptador.buscar("Ejercicio", {}, set()).propuesta
        self.assertTrue(adaptador.vigente(p, {}))
        a[0]["estado_inscripcion"] = "cerrada"
        self.assertFalse(adaptador.vigente(p, {}))



class PruebaLogErrorRecomendador(unittest.TestCase):
    def test_registra_la_excepcion_del_recomendador(self):
        class Roto:
            def buscar(self, *a):
                raise RuntimeError("sin red")

            def vigente(self, *a):
                return False

        class Beto:
            def clasificar(self, texto, contexto):
                return Prediccion("solicitar_actividad", .99)

        g = Orquestador(Beto(), Roto())
        s = g.crear_sesion()
        with self.assertLogs("orquestador.gestor", level="ERROR") as cap:
            r = g.procesar(s, "quiero ir al circo")
        self.assertEqual(r.motivo, "error_recomendador")
        self.assertIn("sin red", "\n".join(cap.output))


if __name__ == "__main__":
    unittest.main()


def test_respuestas_distintas_sin_buscar():
    clasificador = ClasificadorDoble()
    recomendador = RecomendadorDoble()
    gestor = Orquestador(clasificador, recomendador)
    s = gestor.crear_sesion()
    silencio = gestor.procesar(s, "")
    clasificador.prediccion = Prediccion("solicitar_actividad", .4)
    dudosa = gestor.procesar(s, "circo bonda")
    clasificador.prediccion = Prediccion("intencion_desconocida", .99)
    fuera = gestor.procesar(s, "enciende la luz")
    assert [r.motivo for r in (silencio, dudosa, fuera)] == [
        "texto_vacio", "confianza_insuficiente", "peticion_fuera_de_alcance"]
    assert len({silencio.texto, dudosa.texto, fuera.texto}) == 3
    assert not recomendador.llamadas
