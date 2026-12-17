"""Pregunta de ubicación antes de buscar, cercanía por código postal y mensajes de plazo."""

from datetime import date
import unittest

from orquestador.adaptadores import Calibracion, RecomendadorE5
from orquestador.gestor import Estado, Orquestador, ResultadoBusqueda
from orquestador.ubicacion import interpretar, sin_preferencia
from test_orquestador import ClasificadorDoble, MotorDoble, RecomendadorDoble, actividad

HOY = date(2026, 12, 13)


class PruebasInterpretar(unittest.TestCase):
    def test_codigo_postal_barrio_y_municipio(self):
        self.assertEqual(interpretar("46015"), {"municipio": "València", "codigo_postal": "46015"})
        self.assertEqual(interpretar("vivo en el 46 015")["codigo_postal"], "46015")
        self.assertEqual(interpretar("46980"), {"municipio": "Paterna", "codigo_postal": "46980"})
        self.assertEqual(interpretar("Benimaclet")["municipio"], "València")
        self.assertEqual(interpretar("Soy de Paterna"), {"municipio": "Paterna"})
        self.assertIsNone(interpretar("hola, qué tal"))

    def test_en_una_peticion_exige_preposicion(self):
        self.assertIsNone(interpretar("Quiero apuntarme a un taller de pintura", en_peticion=True))
        self.assertEqual(interpretar("yoga en Malilla", en_peticion=True)["barrio"], "Malilla")
        self.assertEqual(interpretar("el maratón de Valencia", en_peticion=True), {"municipio": "València"})

    def test_sin_preferencia(self):
        for t in ("me da igual", "Da igual.", "no", "cualquiera"):
            self.assertTrue(sin_preferencia(t), t)
        self.assertFalse(sin_preferencia("46015"))


class PruebasPreguntaUbicacion(unittest.TestCase):
    def setUp(self):
        self.clasificador = ClasificadorDoble()
        self.recomendador = RecomendadorDoble()
        self.gestor = Orquestador(self.clasificador, self.recomendador, preguntar_ubicacion=True)
        self.s = self.gestor.crear_sesion()

    def test_pregunta_antes_de_buscar_y_usa_el_codigo_postal(self):
        r = self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        self.assertEqual(r.estado, Estado.ESPERA_UBICACION)
        self.assertEqual(r.motivo, "pedir_ubicacion")
        self.assertEqual(self.recomendador.llamadas, [])
        r = self.gestor.procesar(self.s, "46015")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        peticion, filtros, _ = self.recomendador.llamadas[-1]
        self.assertEqual(peticion, "Quiero hacer ejercicio")
        self.assertEqual(filtros, {"municipio": "València", "codigo_postal": "46015"})

    def test_no_vuelve_a_preguntar_en_la_misma_sesion(self):
        self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        self.gestor.procesar(self.s, "Paterna")
        self.gestor.procesar(self.s, "no")  # rechaza la propuesta
        r = self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        self.assertNotEqual(r.estado, Estado.ESPERA_UBICACION)
        self.assertEqual(self.recomendador.llamadas[-1][1]["municipio"], "Paterna")

    def test_da_igual_busca_sin_ubicacion(self):
        self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        self.gestor.procesar(self.s, "me da igual")
        self.assertEqual(self.recomendador.llamadas[-1][1], {})

    def test_lugar_en_la_peticion_evita_la_pregunta(self):
        r = self.gestor.procesar(self.s, "Quiero hacer yoga en Malilla")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        self.assertEqual(self.recomendador.llamadas[-1][1]["cerca_de"]["barrio"], "Malilla")

    def test_respuesta_incomprensible_repregunta_una_vez(self):
        self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        r = self.gestor.procesar(self.s, "pues no sé muy bien qué decirte")
        self.assertEqual(r.motivo, "ubicacion_no_entendida")
        r = self.gestor.procesar(self.s, "otra cosa rara")
        self.assertNotEqual(r.estado, Estado.ESPERA_UBICACION)

    def test_cancelar_mientras_pregunta(self):
        self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        self.assertEqual(self.gestor.procesar(self.s, "cancela").estado, Estado.CANCELADO)

    def test_fuera_de_cobertura_lo_explica(self):
        self.recomendador.abierta = False
        self.gestor.procesar(self.s, "Quiero hacer ejercicio")
        r = self.gestor.procesar(self.s, "Paterna")
        self.assertEqual(r.motivo, "fuera_de_cobertura")
        self.assertIn("Paterna", r.texto)
        self.assertIn("otro barrio o municipio", r.texto)

    def test_sin_la_opcion_no_pregunta(self):
        gestor = Orquestador(self.clasificador, self.recomendador)
        s = gestor.crear_sesion()
        self.assertEqual(gestor.procesar(s, "Quiero hacer ejercicio").estado, Estado.ESPERA_ACEPTACION)


class RecomendadorPlazo(RecomendadorDoble):
    def buscar(self, peticion, filtros, tipos_rechazados):
        self.llamadas.append((peticion, filtros, tipos_rechazados))
        return ResultadoBusqueda(None, "plazo_cerrado",
                                 detalle={"nombres": ["Pintura al óleo", "Pintura sobre tela"],
                                          "fecha": "2026-05-25"})


class PruebasMensajePlazo(unittest.TestCase):
    def test_dice_que_actividad_y_cuando_cerro(self):
        gestor = Orquestador(ClasificadorDoble(), RecomendadorPlazo(), reloj=lambda: HOY)
        s = gestor.crear_sesion()
        for _ in range(2):  # también al repetir la petición
            r = gestor.procesar(s, "Quiero apuntarme a un taller de pintura")
            self.assertEqual(r.motivo, "plazo_cerrado")
            self.assertEqual(r.texto, "La inscripción de Pintura al óleo y Pintura sobre tela cerró el "
                                      "25 de mayo. ¿Buscamos otra?")


def taller(id_, tipo, nombre, cp, limite="2026-05-25", estado="cerrada"):
    a = actividad(id_, tipo, estado)
    a.update(nombre=nombre, codigo_postal=cp, fecha_apertura_inscripcion="2026-05-11",
             fecha_limite_inscripcion=limite)
    return a


class PruebasAdaptadorPlazoYCercania(unittest.TestCase):
    def adaptador(self, actividades, scores):
        return RecomendadorE5(MotorDoble(actividades, scores), Calibracion(.8377, .0145), reloj=lambda: HOY)

    def test_plazo_cerrado_aunque_compitan_dos_tipos_de_pintura(self):
        a = [taller("o1", "pintura_oleo", "Pintura al óleo", "46025"),
             taller("t1", "pintura_tela", "Pintura sobre tela", "46019"),
             taller("y1", "yoga", "Yoga", "46015", limite="2026-12-20", estado="abierta")]
        r = self.adaptador(a, [.86, .855, .70]).buscar("Quiero apuntarme a un taller de pintura", {}, set())
        self.assertEqual(r.motivo, "plazo_cerrado")
        self.assertEqual(r.detalle, {"nombres": ["Pintura al óleo", "Pintura sobre tela"], "fecha": "2026-05-25"})

    def test_sin_palabra_comun_no_afirma_un_plazo(self):
        a = [taller("o1", "pintura_oleo", "Pintura al óleo", "46025"),
             taller("y1", "yoga", "Yoga", "46015", limite="2026-12-20", estado="abierta")]
        r = self.adaptador(a, [.80, .79]).buscar("Quiero hacer algo", {}, set())
        self.assertEqual(r.motivo, "abstencion_semantica")

    def test_propone_el_centro_mas_cercano_al_codigo_postal(self):
        a = [taller(f"y{cp}", "yoga", "Yoga", cp, limite="2026-12-20", estado="abierta")
             for cp in ("46025", "46020", "46007")]
        a.append(taller("t", "taichi", "Taichí", "46001", estado="abierta", limite="2026-12-20"))
        scores = [.95, .94, .93, .80]
        r = self.adaptador(a, scores).buscar("yoga", {"cerca_de": {"codigo_postal": "46021"}}, set())
        self.assertEqual(r.propuesta.id, "y46020")
        r = self.adaptador(a, scores).buscar("yoga", {"cerca_de": {"codigo_postal": "46007"}}, set())
        self.assertEqual(r.propuesta.id, "y46007")
        r = self.adaptador(a, scores).buscar("yoga", {}, set())
        self.assertEqual(r.propuesta.id, "y46025")  # sin ubicación decide la puntuación


if __name__ == "__main__":
    unittest.main()


class PruebasCambioDeLugar(unittest.TestCase):
    def test_solo_lugar(self):
        from orquestador.ubicacion import solo_lugar
        self.assertEqual(solo_lugar("en Valencia"), {"municipio": "València"})
        self.assertEqual(solo_lugar("mejor en Benimaclet")["barrio"], "Benimaclet")
        self.assertEqual(solo_lugar("vivo en el 46020")["codigo_postal"], "46020")
        self.assertIsNone(solo_lugar("quiero yoga en Malilla"))
        self.assertIsNone(solo_lugar("hola"))

    def test_tras_buscar_un_lugar_repite_la_busqueda_alli(self):
        recomendador = RecomendadorDoble()
        recomendador.abierta = False
        gestor = Orquestador(ClasificadorDoble(), recomendador, preguntar_ubicacion=True)
        s = gestor.crear_sesion()
        gestor.procesar(s, "Quiero hacer ejercicio")
        gestor.procesar(s, "Paterna")
        recomendador.abierta = True
        r = gestor.procesar(s, "en Valencia")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        self.assertEqual(recomendador.llamadas[-1][0], "Quiero hacer ejercicio")
        self.assertEqual(recomendador.llamadas[-1][1], {"municipio": "València"})


class PruebasPruebaTablet(unittest.TestCase):
    """Casos de la prueba real en tablet (13/12/2026)."""

    def test_codigos_postales_como_los_escribe_whisper(self):
        for t in ("46-11", "46.011", "46 011", "Con 46.011", "46-0-11"):
            self.assertEqual(interpretar(t)["codigo_postal"], "46011", t)
        self.assertIsNone(interpretar("1.500 euros"))

    def test_otro_barrio_mientras_propone(self):
        recomendador = RecomendadorDoble()
        gestor = Orquestador(ClasificadorDoble(), recomendador, preguntar_ubicacion=True)
        s = gestor.crear_sesion()
        gestor.procesar(s, "Quiero hacer ejercicio")
        gestor.procesar(s, "me da igual")
        r = gestor.procesar(s, "Y en Campanar.")
        self.assertEqual(recomendador.llamadas[-1][1]["cerca_de"]["barrio"], "Campanar")
        # El doble propone en Patraix: debe decir que en Campanar no hay.
        self.assertEqual(r.texto, "En Campanar no hay Yoga. Te propongo Yoga. Es en Patraix. ¿Te interesa?")

    def test_si_tras_plazo_pide_otra_actividad(self):
        gestor = Orquestador(ClasificadorDoble(), RecomendadorPlazo())
        s = gestor.crear_sesion()
        gestor.procesar(s, "Taller de memoria")
        r = gestor.procesar(s, "Sí, por favor.")
        # Propone directamente las abiertas (el doble no tiene ninguna).
        self.assertEqual(r.motivo, "recomendacion_vacia")


class PruebasNombreLiteral(unittest.TestCase):
    def test_nombra_actividad(self):
        a = [taller("m", "movil", "Aprende a usar el móvil", "46007", estado="abierta", limite="2026-12-20"),
             taller("c", "coro", "Coro", "46007", estado="abierta", limite="2026-12-20")]
        r = RecomendadorE5(MotorDoble(a, [.9, .8]), Calibracion(.8377, .0145), reloj=lambda: HOY)
        self.assertEqual(r.nombra_actividad("Aprender a usar el móvil."), "Aprende a usar el móvil")
        self.assertEqual(r.nombra_actividad("coro"), "Coro")
        self.assertIsNone(r.nombra_actividad("Quiero usar el ordenador"))
        self.assertIsNone(r.nombra_actividad("Sí, por favor"))

    def test_un_museo_nombrado_no_necesita_barrio(self):
        def museo(id_, nombre, tramite="compra_entradas"):
            return {**taller(id_, "visita_museo", nombre, "46010", estado="abierta"),
                    "centro_nombre": nombre, "tipo_tramite": tramite}
        a = [museo("cn", "Museo de Ciencias Naturales"), museo("mf", "Museo Fallero", "informacion_sin_venta_online"),
             taller("y1", "yoga", "Yoga", "46015", estado="abierta"), taller("y2", "yoga", "Yoga", "46020", estado="abierta")]
        r = RecomendadorE5(MotorDoble(a, [.9, .8, .7, .6]), Calibracion(.8377, .0145), reloj=lambda: HOY)
        self.assertTrue(r.sede_unica("Quiero ir al Museo de Ciencias Naturales."))
        self.assertTrue(r.sede_unica("Me gustaría ver el Museo Fallero"))
        self.assertFalse(r.sede_unica("Quiero hacer yoga"))  # no es una entrada: el barrio sí importa
        self.assertFalse(r.sede_unica("Quiero ir a un museo"))


class PruebasTramites(unittest.TestCase):
    def test_tramite_no_pregunta_ubicacion(self):
        gestor = Orquestador(ClasificadorDoble(), RecomendadorDoble(), preguntar_ubicacion=True)
        s = gestor.crear_sesion()
        self.assertNotEqual(gestor.procesar(s, "Quiero renovar el DNI").estado, Estado.ESPERA_UBICACION)


class PruebasSegundaPruebaTablet(unittest.TestCase):
    """Casos de la segunda prueba en tablet (13/12/2026)."""

    def test_buscame_en_valencia(self):
        from orquestador.ubicacion import solo_lugar
        for t in ("Búscame en Valencia.", "Púscame en Valencia."):
            self.assertEqual(solo_lugar(t), {"municipio": "València"}, t)

    def test_barrio_mal_transcrito(self):
        from orquestador.ubicacion import solo_lugar
        self.assertEqual(solo_lugar("en Campana")["barrio"], "Campanar")
        self.assertEqual(solo_lugar("Malia")["barrio"], "Malilla")
        # Empate entre Benimaclet y Benifaraig: no adivina.
        self.assertIsNone(solo_lugar("Y en Benímarcab."))
        for t in ("Informática.", "Senderismo", "Sí.", "pues no sé qué decirte"):
            self.assertIsNone(solo_lugar(t), t)


class PruebasRespuestasCortas(unittest.TestCase):
    def setUp(self):
        self.clasificador = ClasificadorDoble()
        self.recomendador = RecomendadorDoble()
        self.gestor = Orquestador(self.clasificador, self.recomendador, preguntar_ubicacion=True,
                                  reloj=lambda: HOY)
        self.s = self.gestor.crear_sesion()

    def test_saludo(self):
        r = self.gestor.procesar(self.s, "Hola, ¿cómo estás?")
        self.assertEqual(r.motivo, "saludo")
        self.assertEqual(r.texto, "¡Hola! Muy bien, gracias. ¿Qué actividad te gustaría hacer?")
        self.assertEqual(self.gestor.procesar(self.s, "Buenos días").texto, "¡Hola! ¿Qué actividad te gustaría hacer?")

    def test_reparacion_recuerda_el_tema(self):
        from orquestador.gestor import Prediccion
        self.recomendador.abierta = False
        self.gestor.procesar(self.s, "Quiero hacer yoga")
        self.gestor.procesar(self.s, "me da igual")
        self.s.tema = "Yoga"  # el doble no sabe nombrar actividades
        self.clasificador.prediccion = Prediccion("intencion_desconocida", .4)
        r = self.gestor.procesar(self.s, "sin de ritmo")
        self.assertIn("Seguimos con Yoga", r.texto)

    def test_si_tras_fuera_de_cobertura_pide_el_barrio_y_conserva_la_peticion(self):
        self.recomendador.abierta = False
        self.gestor.procesar(self.s, "Quiero hacer yoga")
        r = self.gestor.procesar(self.s, "Paterna")
        self.assertIn("en Paterna. ¿Quieres que busque la misma actividad en otro barrio o municipio?", r.texto)
        consultas = len(self.recomendador.llamadas)
        self.assertIn("¿En qué barrio", self.gestor.procesar(self.s, "Sí").texto)
        self.assertEqual(len(self.recomendador.llamadas), consultas)
        self.recomendador.abierta = True
        r = self.gestor.procesar(self.s, "En Benimaclet")
        self.assertEqual(self.recomendador.llamadas[-1][:2],
                         ("Quiero hacer yoga", {"municipio": "València", "zona": "Benimaclet"}))
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)

    def test_fecha_sin_anyo_si_es_el_actual(self):
        from orquestador.gestor import fecha_en_texto
        self.assertEqual(fecha_en_texto(date(2026, 5, 25), HOY), "25 de mayo")
        self.assertEqual(fecha_en_texto(date(2027, 1, 10), HOY), "10 de enero de 2027")


class InterpreteDoble:
    """Devuelve lecturas fijas por frase; cuenta las llamadas."""

    def __init__(self, lecturas):
        self.lecturas, self.llamadas = lecturas, []

    def interpretar(self, texto, **contexto):
        from orquestador.interprete import Interpretacion
        self.llamadas.append(texto)
        tipo, actividad, lugar = self.lecturas.get(texto, ("otra", "", ""))
        return Interpretacion(tipo, actividad, lugar)


class RecomendadorConCatalogo(RecomendadorDoble):
    def nombres_actividades(self):
        return ["Yoga", "Taichí"]


class PruebasInterprete(unittest.TestCase):
    def gestor(self, lecturas, prediccion=("intencion_desconocida", .3)):
        from orquestador.gestor import Prediccion
        self.clasificador = ClasificadorDoble()
        self.clasificador.prediccion = Prediccion(*prediccion)
        self.recomendador = RecomendadorConCatalogo()
        self.interprete = InterpreteDoble(lecturas)
        g = Orquestador(self.clasificador, self.recomendador, preguntar_ubicacion=True,
                        reloj=lambda: HOY, interprete=self.interprete)
        return g, g.crear_sesion()

    def test_no_interviene_si_se_entiende(self):
        g, s = self.gestor({}, ("solicitar_actividad", .99))
        g.procesar(s, "Quiero hacer yoga")
        self.assertEqual(self.interprete.llamadas, [])

    def test_cambiar_de_idea_y_rechazar_el_plan_anterior_no_arrastran_la_busqueda(self):
        g, s = self.gestor({"he cambiado de idea": ("ajustar_preferencia", "", ""),
                            "quiero hacer yoga": ("pedir_actividad", "Yoga", "")},
                           ("solicitar_actividad", .99))
        assert g.procesar(s, "quiero ir al circo").motivo == "pedir_ubicacion"
        r = g.procesar(s, "he cambiado de idea")
        assert r.motivo == "busqueda_descartada" and not s.peticion and s.tema is None
        assert g.procesar(s, "quiero hacer yoga").motivo == "pedir_ubicacion"
        r = g.procesar(s, "no quiero ir al circo")
        assert r.motivo == "pedir_ubicacion" and s.peticion == "quiero hacer yoga"
        assert self.recomendador.llamadas == []
        assert g.procesar(s, "Manises").propuesta.nombre == "Yoga"

    def test_cambiar_de_actividad_mientras_se_pregunta_por_el_lugar(self):
        g, s = self.gestor({"me apetecería estirar un poco": ("pedir_actividad", "Yoga", "")},
                           ("solicitar_actividad", .99))
        assert g.procesar(s, "Quiero ir al circo").motivo == "pedir_ubicacion"
        r = g.procesar(s, "me apetecería estirar un poco")
        assert r.motivo == "pedir_ubicacion" and s.peticion == "Yoga"
        assert self.recomendador.llamadas == []

    def test_busqueda_explicita_en_turno_de_ubicacion_usa_el_nuevo_municipio(self):
        from orquestador.gestor import Prediccion
        g, s = self.gestor({}, ("solicitar_actividad", .99))
        assert g.procesar(s, "Quiero ir al circo").motivo == "pedir_ubicacion"
        self.clasificador.clasificar_contextual = lambda *a, **k: Prediccion("solicitar_actividad", .99)
        r = g.procesar(s, "He cambiado de idea, quiero hacer yoga en Manises")
        assert r.propuesta.nombre == "Yoga" and "circo" not in s.peticion
        assert self.recomendador.llamadas[-1][1]["municipio"] == "Manises"

    def test_rechazar_la_actividad_que_se_esta_buscando_reinicia_la_busqueda(self):
        g, s = self.gestor({}, ("solicitar_actividad", .99))
        assert g.procesar(s, "Quiero ir al circo").motivo == "pedir_ubicacion"
        r = g.procesar(s, "No quiero ir al circo")
        assert r.motivo == "busqueda_descartada" and not s.peticion
        assert self.recomendador.llamadas == []

    def test_pide_actividad_valida(self):
        g, s = self.gestor({"kiero tai chi": ("pedir_actividad", "Taichí", "")})
        r = g.procesar(s, "kiero tai chi")
        self.assertEqual(r.motivo, "pedir_ubicacion")
        self.assertEqual(s.peticion, "Taichí")

    def test_actividad_inventada_se_ignora(self):
        g, s = self.gestor({"acolera": ("pedir_actividad", "Acolería", "")})
        r = g.procesar(s, "acolera")
        self.assertFalse(s.peticion)
        self.assertNotEqual(r.motivo, "pedir_ubicacion")

    def test_aceptar_por_interpretacion_pide_un_si_claro(self):
        g, s = self.gestor({"Fi.": ("aceptar", "", "")}, ("solicitar_actividad", .99))
        g.procesar(s, "Quiero hacer yoga")
        g.procesar(s, "me da igual")
        from orquestador.gestor import Prediccion
        self.clasificador.prediccion = Prediccion("intencion_desconocida", .3)
        r = g.procesar(s, "Fi.")
        self.assertEqual(r.estado, Estado.ESPERA_ACEPTACION)
        self.assertEqual(r.texto, "¿Quieres seguir con Yoga o prefieres otra actividad?")

    def test_lugar_mal_oido(self):
        g, s = self.gestor({"Y en Malía.": ("dar_lugar", "", "Malilla")}, ("solicitar_actividad", .99))
        g.procesar(s, "Quiero hacer yoga")
        g.procesar(s, "me da igual")
        from orquestador.gestor import Prediccion
        self.clasificador.prediccion = Prediccion("intencion_desconocida", .3)
        g.procesar(s, "Y en Malía.")
        self.assertEqual(self.recomendador.llamadas[-1][1].get("cerca_de", {}).get("barrio"), "Malilla")

    def test_corrige_actividad_sin_resultado(self):
        g, s = self.gestor({"Quiero hacer tayshi": ("pedir_actividad", "Taichí", "")}, ("solicitar_actividad", .99))
        base = self.recomendador.buscar

        def buscar(peticion, filtros, rechazados):  # solo encuentra lo que se nombra bien
            if peticion == "Taichí":
                return ResultadoBusqueda(self.recomendador.propuestas[1], "propuesta")
            base(peticion, filtros, rechazados)
            return ResultadoBusqueda(None, "mejor_tipo_no_disponible")
        self.recomendador.buscar = buscar
        g.procesar(s, "Quiero hacer tayshi")
        r = g.procesar(s, "me da igual")
        self.assertEqual(r.texto, "Creo que dices Taichí. Te propongo Taichí en Patraix. ¿Te interesa?")
        # Solo una corrección por petición: no entra en bucle.
        self.assertEqual(self.interprete.llamadas.count("Quiero hacer tayshi"), 1)

    def test_nunca_en_fase_de_datos(self):
        g, s = self.gestor({})
        for estado in (Estado.ESPERA_AUTORIZACION_DATOS, Estado.ESPERA_DATO, Estado.ESPERA_CONFIRMACION_DATO):
            s.estado = estado
            self.assertIsNone(g._interpretar(s, "algo raro"))
        self.assertEqual(self.interprete.llamadas, [])


def abierta(id_, tipo, nombre, centro, cp):
    a = taller(id_, tipo, nombre, cp, limite="2026-12-30", estado="abierta")
    a["centro_nombre"] = centro
    return a


class PruebasProximidad(unittest.TestCase):
    def test_mapa_completo_y_conectado(self):
        from orquestador.proximidad import grafo, saltos
        from orquestador.ubicacion import _barrios
        self.assertEqual({b for b, _, _ in _barrios()}, set(grafo()))
        self.assertEqual(saltos("Malilla", "Russafa"), 1)
        self.assertEqual(saltos("Benimaclet", "Campanar"), 3)
        self.assertLess(saltos("Benimaclet", "Campanar"), saltos("Benimaclet", "Patraix"))

    def test_propone_el_centro_mas_cercano_por_barrios(self):
        a = [abierta("p", "ajedrez", "Ajedrez", "Patraix", "46018"),
             abierta("c", "ajedrez", "Ajedrez", "Campanar", "46015"),
             abierta("x", "coro", "Coro", "Malilla", "46006")]
        r = RecomendadorE5(MotorDoble(a, [.95, .94, .70]), Calibracion(.8377, .0145), reloj=lambda: HOY)
        # Por código postal ganaría Patraix (46018 está más cerca de 46020); por barrios, Campanar.
        self.assertEqual(r.buscar("ajedrez", {"cerca_de": {"barrio": "Benimaclet", "codigo_postal": "46020"}}, set()).propuesta.id, "c")


class PruebasRecomendar(unittest.TestCase):
    def setUp(self):
        from orquestador.gestor import Prediccion
        self.actividades = [abierta("y", "yoga", "Yoga", "Russafa", "46006"),
                            abierta("t", "taichi", "Taichí", "Benimaclet", "46020"),
                            abierta("c", "coro", "Coro", "Malilla", "46006"),
                            taller("p", "pilates", "Pilates", "46015")]  # cerrada
        self.rec = RecomendadorE5(MotorDoble(self.actividades, [.9, .5, .5, .5]), Calibracion(.8377, .0145),
                                  reloj=lambda: HOY)
        self.clasificador = ClasificadorDoble()
        self.clasificador.prediccion = Prediccion("intencion_desconocida", .3)
        self.g = Orquestador(self.clasificador, self.rec, preguntar_ubicacion=True, reloj=lambda: HOY)
        self.s = self.g.crear_sesion()

    def test_recomiendame_pregunta_lugar_y_lista_cerca(self):
        r = self.g.procesar(self.s, "¿Qué me recomiendas?")
        self.assertEqual(r.motivo, "pedir_ubicacion")
        r = self.g.procesar(self.s, "Malilla")
        self.assertEqual(r.motivo, "recomendacion")
        self.assertEqual(r.texto, "Cerca de ti tengo: Coro en Malilla, Yoga en Russafa y Taichí en Benimaclet. "
                                  "¿Cuál te interesa?")

    def test_elegir_por_orden(self):
        self.g.procesar(self.s, "Dime varias opciones")
        self.g.procesar(self.s, "me da igual")
        from orquestador.gestor import Prediccion
        r = self.g.procesar(self.s, "La segunda")
        self.assertEqual(self.s.peticion, self.s.opciones_listadas[1] if self.s.opciones_listadas else self.s.peticion)
        self.assertIsNotNone(r.propuesta)

    def test_varias_actividades_en_una_frase(self):
        from orquestador.gestor import Prediccion
        self.clasificador.prediccion = Prediccion("solicitar_actividad", .99)
        self.g.procesar(self.s, "Quiero yoga o pilates")
        r = self.g.procesar(self.s, "me da igual")
        self.assertEqual(r.propuesta.nombre, "Yoga")  # pilates está cerrada: solo queda una
        s = self.g.crear_sesion()
        self.g.procesar(s, "Quiero yoga o coro")
        r = self.g.procesar(s, "me da igual")
        self.assertEqual(r.motivo, "varias_abiertas")
        self.assertIn("Coro y Yoga", r.texto)

    def test_todas_cerradas_ofrece_las_abiertas(self):
        from orquestador.gestor import Prediccion
        self.actividades.append(taller("n", "natacion", "Natación", "46015"))
        self.clasificador.prediccion = Prediccion("solicitar_actividad", .99)
        self.g.procesar(self.s, "Quiero pilates o natación")
        r = self.g.procesar(self.s, "me da igual")
        self.assertEqual(r.motivo, "varias_cerradas")
        r = self.g.procesar(self.s, "Sí")
        self.assertEqual(r.motivo, "recomendacion")


class PruebasParecido(unittest.TestCase):
    NOMBRES = ["Ajedrez", "Senderismo", "Yoga", "Coro", "Pintura al óleo", "Pintura sobre tela", "Informática"]

    def test_corrige_lo_que_suena_igual(self):
        from orquestador.parecido import actividad_parecida
        self.assertEqual(actividad_parecida("Cenderismo.", self.NOMBRES), "Senderismo")
        self.assertEqual(actividad_parecida("Quiero hacer ajegles.", self.NOMBRES), "Ajedrez")

    def test_no_adivina(self):
        from orquestador.parecido import actividad_parecida
        for frase in ("me da igual", "pon la radio", "Benimaclet", "no", "quiero hacer deporte", "pintura"):
            self.assertIsNone(actividad_parecida(frase, self.NOMBRES), frase)


class PruebasAfirmacion(unittest.TestCase):
    def test_afirmaciones_compuestas(self):
        from orquestador.gestor import es_afirmacion, normalizar_respuesta as n
        for f in ("Vale, me interesa.", "Sí, claro, de acuerdo.", "Venga, vale.", "Pues sí, me interesa mucho."):
            self.assertTrue(es_afirmacion(n(f)), f)
        for f in ("No me interesa.", "Vale, pero otra.", "Vale, yoga.", "Bueno.", "Me gustaría.", "Sí, en Benimaclet."):
            self.assertFalse(es_afirmacion(n(f)), f)


class PruebasPreguntasDetalle(unittest.TestCase):
    def test_plazo_y_plazas(self):
        from orquestador.lenguaje_dialogo import PREGUNTA_PLAZAS, PREGUNTA_PLAZO
        from orquestador.gestor import normalizar_respuesta as n
        for f in ("¿Hasta cuándo me puedo apuntar?", "¿Cuándo termina el plazo?", "¿Qué plazo hay?",
                  "Dime hasta cuándo puedo inscribirme"):
            self.assertTrue(PREGUNTA_PLAZO.fullmatch(n(f)), f)
        for f in ("¿Quedan plazas?", "¿Todavía hay plazas libres?", "¿Está lleno?"):
            self.assertTrue(PREGUNTA_PLAZAS.fullmatch(n(f)), f)
        self.assertFalse(PREGUNTA_PLAZO.fullmatch(n("Quiero apuntarme")))
