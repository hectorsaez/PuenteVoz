"""Reparación con contexto: frases, permisos y cambio de tema, sin red ni modelos."""
from datetime import date

from extractor import Extractor
from orquestador.gestor import (
    ABRIR_FORMULARIO, CONTEXTO_BUSQUEDA, Estado, Orquestador, Prediccion, Propuesta,
    ResultadoBusqueda, ResultadoLocalizacion, Sesion,
)

class Modelo:
    def __init__(self):
        self.pases = []

    def clasificar_contextual(self, texto, contexto, **kw):
        self.pases.append((texto, contexto, kw))
        if texto.casefold().startswith(("quiero", "me gustaría")) and contexto == CONTEXTO_BUSQUEDA:
            return Prediccion("solicitar_actividad", .97)
        if "formulario" in texto and kw.get("municipal"):
            return Prediccion(ABRIR_FORMULARIO, .98)
        if texto.lower().startswith(("gracias", "sí", "prefiero no")):
            return Prediccion("cancelar_proceso", .97)
        return Prediccion("intencion_desconocida", .5)

    def clasificar(self, texto, contexto):
        return self.clasificar_contextual(texto, contexto)

class Catalogo:
    def __init__(self): self.peticiones = []
    def buscar(self, peticion, filtros, excluidos):
        self.peticiones.append(peticion)
        return ResultadoBusqueda(Propuesta("x", "x", "Taller de lectura", None, None,
                           "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                           None,.95), "propuesta")
    def vigente(self,p,f): return True

class Portal:
    def localizar(self,p):
        return ResultadoLocalizacion(p.url_fuente,"listado_municipal")


def sistema():
    return Orquestador(Modelo(),Catalogo(),extractor=Extractor(),localizador=Portal(),
                       reloj=lambda: date(2026,12,10),recoger_datos=True)

def propuesta(g):
    s=Sesion()
    g.procesar(s,"Quiero ir a un taller")
    return s


def test_reanuda_la_ficha_tras_revisar_el_permiso_sin_autorizar_otra_apertura():
    g = sistema()
    s = propuesta(g)
    g.procesar(s, "Sí")
    g.procesar(s, "Abre el formulario")
    apertura = g.procesar(s, "Sí").apertura_municipal
    g.recibir_formulario_municipal(s, apertura, (), "extension_no_disponible")
    r = g.reanudar_formulario(s, extension_disponible=True)
    assert r.propuesta.id == "x" and r.apertura_municipal is None
    assert g.reanudar_formulario(s, extension_disponible=True) is None
    assert g.recibir_formulario_municipal(s, apertura, ("Nombre",)) is None
    assert g.procesar(s, "Abre el formulario").motivo == "confirmar_apertura"
    assert not s.apertura_municipal


def test_portal_verificado_en_el_servidor_solo_reintenta_tras_un_si():
    class PortalLento:
        visitas = 0

        def localizar(self, p):
            self.visitas += 1
            return ResultadoLocalizacion(p.url_fuente, "portal_sin_respuesta")

    g = sistema()
    g.localizador = PortalLento()
    s = propuesta(g)
    primera = g.procesar(s, "Sí")
    assert primera.motivo == "portal_sin_respuesta" and "¿Lo intento otra vez?" in primera.texto
    assert g.localizador.visitas == 1
    segunda = g.procesar(s, "Sí")
    assert g.localizador.visitas == 2 and "¿Buscamos otra actividad?" in segunda.texto
    assert not g.procesar(s, "Sí").apertura_municipal
    assert g.localizador.visitas == 2

def test_aclaraciones_avanzan_sin_cambiar_el_contexto_del_clasificador():
    g=sistema()
    s=propuesta(g)
    r=g.procesar(s,"mm")
    anterior=s.contexto_modelo
    r2=g.procesar(s,"emm")
    assert r.estado==r2.estado==Estado.ESPERA_ACEPTACION
    assert r.texto!=r2.texto
    assert next(ctx for frase,ctx,_ in g.clasificador.pases if frase=="emm")==anterior
    assert not r2.siguiente_modulo and r2.propuesta==r.propuesta

def test_negarse_al_formulario_y_dar_las_gracias_no_cancela_la_actividad():
    g=sistema()
    s=propuesta(g)
    assert g.procesar(s,"Sí").motivo=="confirmar_apertura"
    assert g.procesar(s,"Prefiero no abrirlo.").motivo=="apertura_rechazada"
    for frase in ("Gracias por la información", "Sí"):
        r=g.procesar(s,frase)
        assert r.estado==Estado.PORTAL_LOCALIZADO and not r.apertura_municipal
    assert g.procesar(s,"Abre el formulario").motivo=="confirmar_apertura"

def test_no_recordar_no_descarta_el_aviso_ni_deja_un_permiso_activo():
    g=sistema()
    s=propuesta(g)
    g.procesar(s,"Sí")
    g.procesar(s,"Abre el formulario")
    apertura=g.procesar(s,"Sí").apertura_municipal
    g.informar_bloqueo_municipal(s,apertura,"aviso",("aviso-1","Aviso informativo","Cerrar aviso"))
    r=g.procesar(s,"No me acuerdo de lo que decía.")
    assert r.apertura_municipal==apertura and not s.confirmacion_aviso
    assert g.procesar(s,"Sí").aviso_autorizado is None
    assert g.procesar(s,"Cierra el aviso").motivo=="confirmar_aviso_municipal"

def test_una_introduccion_de_cambio_no_se_envia_como_parte_de_la_peticion():
    g=sistema()
    s=propuesta(g)
    g.procesar(s,"Sí")
    r=g.procesar(s,"Pensándolo mejor, quiero una actividad distinta para mañana.")
    assert r.estado==Estado.ESPERA_ACEPTACION
    assert s.peticion=="quiero una actividad distinta para mañana."


def test_la_relectura_municipal_solo_pregunta_y_no_abre_sin_un_si():
    class SensibleAPuntuacion(Modelo):
        def clasificar_contextual(self, texto, contexto, **kw):
            if kw.get("municipal") and texto.startswith("Quiero echar un vistazo al documento"):
                return Prediccion(ABRIR_FORMULARIO if texto.endswith(".") else "intencion_desconocida", .98)
            return super().clasificar_contextual(texto, contexto, **kw)

    g = sistema()
    g.clasificador = SensibleAPuntuacion()
    s = propuesta(g)
    g.procesar(s, "sí")
    pregunta = g.procesar(s, "Quiero echar un vistazo al documento")
    assert pregunta.motivo == "confirmar_apertura"
    assert "guardarte la plaza un rato" in pregunta.texto and "no se enviará" in pregunta.texto
    assert pregunta.apertura_municipal is None and pregunta.siguiente_modulo is None
    assert not g.procesar(s, "no").apertura_municipal
    assert not g.procesar(s, "sí").apertura_municipal
    assert g.procesar(s, "Quiero echar un vistazo al documento").motivo == "confirmar_apertura"
    apertura = g.procesar(s, "sí").apertura_municipal
    assert apertura is not None
    campos = ("Documento*", "Nombre*", "Primer apellido*", "Segundo apellido*", "Teléfono*", "Teléfono 2",
              "Correo electrónico")
    r = g.recibir_formulario_municipal(s, apertura, campos)
    assert r.campos_formulario == campos and "no se ha enviado nada" in r.texto
    assert "Segundo apellido" not in r.texto and "Correo electrónico" not in r.texto
    leidos = g._consultar_campos(s).texto
    assert "Documento, Nombre, Primer apellido, Segundo apellido y Teléfono" in leidos
    assert "Teléfono 2" not in leidos and "Correo electrónico" not in leidos


def test_la_aclaracion_identifica_la_ficha_pero_no_acepta_ni_abre():
    class CatalogoDudoso(Catalogo):
        def buscar(self, *_):
            p = Propuesta("tejido", "bordado", "Encuentro de bordado", None, None,
                          "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4", None, .8)
            return ResultadoBusqueda(None, "abstencion_semantica", p)

    g = sistema()
    g.recomendador = CatalogoDudoso()
    s = g.crear_sesion()
    r = g.procesar(s, "Quiero ir a algo de bordado")
    assert r.texto == "¿Te refieres a Encuentro de bordado?"
    assert r.propuesta is None and r.url_portal is None and r.apertura_municipal is None
    s.revision_dialogo = 4
    assert g.procesar(s, "sí", revision_vista=3).propuesta is None
    r = g.procesar(s, "Sí", revision_vista=4)
    assert r.estado == Estado.ESPERA_ACEPTACION and r.propuesta.id == "tejido"
    assert r.url_portal is None and r.apertura_municipal is None
    assert g.procesar(s, "sí").motivo == "confirmar_apertura"
    assert g.procesar(s, "Sí, ábrela").siguiente_modulo == "abrir_formulario_municipal"
    assert g.procesar(s, "sí").apertura_municipal is not None


def test_la_negativa_a_la_aclaracion_no_cancela_ni_se_reutiliza():
    class CatalogoDudoso(Catalogo):
        def buscar(self, *_):
            p = Propuesta("canto", "coro", "Coro del barrio", None, None,
                          "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4", None, .8)
            return ResultadoBusqueda(None, "abstencion_semantica", p)

    g = sistema()
    g.recomendador = CatalogoDudoso()
    s = g.crear_sesion()
    g.procesar(s, "Quiero ir al coro")
    r = g.procesar(s, "no")
    assert r.motivo == "candidata_descartada" and r.estado == Estado.ESPERA_PREFERENCIA
    r = g.procesar(s, "sí")
    assert r.propuesta is None and r.apertura_municipal is None


def test_no_ofrece_la_ficha_si_se_cerro_entre_la_pregunta_y_la_respuesta():
    class CatalogoDudoso(Catalogo):
        def buscar(self, *_):
            p = Propuesta("teatro", "teatro", "Tarde de teatro", None, None,
                          "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4", None, .8)
            return ResultadoBusqueda(None, "abstencion_semantica", p)

        def vigente(self, *_):
            return False

    g = sistema()
    g.recomendador = CatalogoDudoso()
    s = g.crear_sesion()
    g.procesar(s, "Quiero ir al teatro")
    r = g.procesar(s, "sí")
    assert r.motivo == "vigencia_no_confirmada" and r.propuesta is None


def test_un_si_anterior_a_la_pregunta_de_apertura_no_da_permiso():
    g = sistema()
    s = propuesta(g)
    assert g.procesar(s, "Sí").motivo == "confirmar_apertura"
    s.revision_dialogo = 4
    anterior = g.procesar(s, "ábrela", revision_vista=3)
    assert anterior.motivo == "confirmar_apertura" and not anterior.apertura_municipal
    vigente = g.procesar(s, "sí", revision_vista=4)
    assert vigente.siguiente_modulo == "abrir_formulario_municipal"


def test_repetir_la_pregunta_de_permiso_no_abre_y_respeta_la_revision():
    g = sistema()
    s = propuesta(g)
    pregunta = g.procesar(s, "Sí")
    s.revision_dialogo = 4
    repetida = g.procesar(s, "¿Me lo repites?", revision_vista=4)
    assert repetida.texto == pregunta.texto and repetida.siguiente_modulo is None
    assert repetida.motivo == "repetir_respuesta" and repetida.apertura_municipal is None
    assert repetida.url_portal is None
    s.revision_dialogo = 5
    assert g.procesar(s, "Sí", revision_vista=4).apertura_municipal is None
    assert g.procesar(s, "Sí", revision_vista=5).siguiente_modulo == "abrir_formulario_municipal"


def test_una_duda_al_recordar_no_solicita_repetir_la_respuesta():
    g = sistema()
    g.interpretar_detalle = lambda _: "repetir"
    s = propuesta(g)
    anterior = s.propuesta
    r = g.procesar(s, "Lo de antes, esa cosa que no sé cómo decir.")
    assert r.motivo != "repetir_respuesta"
    assert r.propuesta == anterior and r.siguiente_modulo is None


def test_repara_formato_de_transcripcion_sin_cambiar_las_palabras():
    from orquestador.gestor import clausula_nueva, variantes_transcripcion

    assert variantes_transcripcion(" prefiero el taller de París ") == (
        "Prefiero el taller de París.", "Prefiero el taller de París", "prefiero el taller de París."
    )
    assert clausula_nueva("No era eso: busco una sesión de danza.") == "busco una sesión de danza."
    assert clausula_nueva("Mira, olvida lo del circo. Me apetece más yoga.") == "Me apetece más yoga."
    assert clausula_nueva("No abras la solicitud: espera.") is None


def test_interrogacion_recuperada_solo_se_usa_para_leer_campos():
    from orquestador.gestor import CONSULTAR_CAMPOS, pregunta_de_transcripcion

    class ModeloLectura(Modelo):
        def clasificar_lectura(self, texto):
            if texto.startswith("¿Qué ") and texto.endswith("?"):
                return Prediccion(CONSULTAR_CAMPOS, .98)

    g = sistema()
    g.clasificador = ModeloLectura()
    s = propuesta(g)
    g.procesar(s, "sí")
    assert g.procesar(s, "que pone en las casillas.").motivo != CONSULTAR_CAMPOS
    g.procesar(s, "Abre el formulario")
    apertura = g.procesar(s, "sí").apertura_municipal
    g.recibir_formulario_municipal(s, apertura, ("Nombre", "Correo electrónico*"))
    r = g.procesar(s, "que pone en las casillas.")
    assert r.motivo == CONSULTAR_CAMPOS and "Correo electrónico" in r.texto
    assert not r.apertura_municipal and r.siguiente_modulo is None
    assert pregunta_de_transcripcion("No quiero que lo abras todavía.") is None
    assert pregunta_de_transcripcion("¿Qué pone en las casillas?") is None


def test_reformular_una_vista_no_es_enviar_ni_otorgar_permiso():
    from orquestador.gestor import reformular_vista_documento

    class ModeloVista(Modelo):
        def clasificar_contextual(self, texto, contexto, **kw):
            if texto.casefold().startswith("quisiera ver el formulario") and kw.get("municipal"):
                return Prediccion(ABRIR_FORMULARIO, .98)
            return super().clasificar_contextual(texto, contexto, **kw)

    assert reformular_vista_documento("Quisiera examinar ese impreso de alta.") == "Quisiera ver el formulario."
    for frase in ("No quiero examinar la ficha.", "Quisiera ojear la ficha y enviarla.",
                  "Quisiera revisar el horario.", "Quiero revisar la información de la solicitud."):
        assert reformular_vista_documento(frase) is None
    g = sistema()
    g.clasificador = ModeloVista()
    s = propuesta(g)
    g.procesar(s, "sí")
    r = g.procesar(s, "Quisiera examinar ese impreso de alta.")
    assert r.motivo == "confirmar_apertura" and not r.apertura_municipal
    assert not g.procesar(s, "no").apertura_municipal
    assert not g.procesar(s, "sí").apertura_municipal


def test_una_pregunta_por_la_ficha_no_la_abandona_por_una_busqueda_nueva():
    # Tras rechazar los datos y un turno no entendido, la pregunta por la ficha leída sin contexto
    # parecía una búsqueda nueva y se perdía el formulario (validador, familia negativa-a-datos).
    from orquestador.gestor import CONSULTAR_CAMPOS

    class ModeloLectura(Modelo):
        def clasificar_contextual(self, texto, contexto, **kw):
            if texto.startswith("Cuéntame"):
                if contexto == CONTEXTO_BUSQUEDA:
                    return Prediccion("solicitar_actividad", .95)
                return Prediccion("rechazar_actividad", .57)
            return super().clasificar_contextual(texto, contexto, **kw)

        def clasificar_lectura(self, texto):
            if "qué pide la solicitud" in texto:
                return Prediccion(CONSULTAR_CAMPOS, .82)

    g = sistema()
    g.clasificador = ModeloLectura()
    s = propuesta(g)
    g.procesar(s, "Sí")
    g.procesar(s, "Abre el formulario")
    apertura = g.procesar(s, "Sí").apertura_municipal
    g.recibir_formulario_municipal(s, apertura, ("Nombre completo *", "Correo electrónico *"))
    assert g.procesar(s, "No, todavía no.").motivo == "datos_rechazados"
    g.procesar(s, "Alicia Leal Soler")
    r = g.procesar(s, "Cuéntame qué pide la solicitud antes de apuntarme.")
    assert r.motivo == CONSULTAR_CAMPOS and "Correo electrónico" in r.texto
    assert s.estado == Estado.PORTAL_LOCALIZADO and s.campos_formulario
    # Una búsqueda de verdad sí cambia de tema aunque haya una ficha delante.
    busquedas = len(g.recomendador.peticiones)
    g.procesar(s, "Quiero hacer yoga")
    assert len(g.recomendador.peticiones) == busquedas + 1
