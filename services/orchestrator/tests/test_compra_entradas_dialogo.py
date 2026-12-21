"""Compra de entradas por el diálogo, siempre contra el CLON local de museos (nunca la web real)."""
from __future__ import annotations

import importlib.util
import re
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from extractor import Extractor

from orquestador.compra_entradas import fecha_hablada
from orquestador.gestor import TEXTO_TARJETA, Orquestador, Prediccion, Propuesta, ResultadoBusqueda

RAIZ = Path(__file__).resolve().parents[3]
NAVEGADORES = RAIZ / "models/playwright"
URL_REAL = "https://museosvalencia.omesa.es/apps/tickets/tickets.php?c={c}"


class Beto:
    intencion = "intencion_desconocida"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class Recomendador:
    def __init__(self, c=12, nombre="Museo de la Semana Santa Marinera"):
        self.c, self.nombre = c, nombre

    def buscar(self, peticion, filtros, tipos, **_):
        return ResultadoBusqueda(Propuesta(f"museo_{self.c}", "visita_museo", self.nombre, None, None,
                                           "https://museosvalencia.omesa.es/apps/tickets/index.php",
                                           URL_REAL.format(c=self.c), .9, tipo_tramite="compra_entradas"),
                                 "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class LocalizadorProhibido:
    """Una compra nunca pasa por el localizador: miraría la web real."""

    def localizar(self, propuesta):
        raise AssertionError("no se localiza una compra de entradas")


def dialogo(portal, recomendador=None):
    beto = Beto()
    gestor = Orquestador(beto, recomendador or Recomendador(), extractor=Extractor(),
                         localizador=LocalizadorProhibido(), recoger_datos=True, portal=portal)
    s = gestor.crear_sesion()

    def turno(texto, intencion="intencion_desconocida"):
        beto.intencion = intencion
        return gestor.procesar(s, texto)

    turno.gestor = gestor
    return s, turno


def test_sin_clon_solo_se_muestra_la_pagina_de_compra():
    class SinClon:
        compra_entradas = False

    _, turno = dialogo(SinClon())
    turno("quiero entradas para el museo", "solicitar_actividad")
    r = turno("sí", "aceptar_actividad")
    assert r.motivo == "compra_en_pagina" and r.siguiente_modulo == "mostrar_portal"
    assert r.url_portal == URL_REAL.format(c=12) and "yo no compro nada" in r.texto


def test_una_tarjeta_nunca_se_dicta_ni_se_repite():
    s, turno = dialogo(None)
    r = turno("Paga tú con mi tarjeta, es la 4000 0000 0000 0002 y el CVV 123")
    assert r.texto == TEXTO_TARJETA and "4000" not in r.texto and not s.datos


def test_tras_hablar_de_tarjeta_un_si_no_abre_nada():
    class SinClon:
        compra_entradas = True

        def abrir_entradas(self, *a):
            raise AssertionError("no se abre sin la pregunta delante")

    _, turno = dialogo(SinClon())
    turno("quiero entradas para el museo", "solicitar_actividad")
    assert turno("sí", "aceptar_actividad").motivo == "confirmar_apertura"
    assert turno("Mi tarjeta es la 4000 0000 0000 0002").texto == TEXTO_TARJETA
    assert turno("sí").motivo != "pedir_cantidad_entradas"


@pytest.fixture()
def clon():
    from resolver_pagina.clon_museos import crear_servidor
    from resolver_pagina.inscripcion import NavegadorMunicipal
    if importlib.util.find_spec("playwright") is None or not NAVEGADORES.exists():
        pytest.skip("Playwright no instalado")
    import os
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
    servidor = crear_servidor(0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    navegador = NavegadorMunicipal(clon_museos=f"http://127.0.0.1:{servidor.server_address[1]}")
    yield servidor, navegador
    navegador.cerrar()
    servidor.shutdown()
    servidor.server_close()


def hasta_el_correo(turno, cantidad, hora):
    turno("quiero entradas para el museo", "solicitar_actividad")
    assert turno("sí", "aceptar_actividad").motivo == "confirmar_apertura"
    assert "¿Cuántas entradas" in turno("sí").texto
    assert turno(cantidad).motivo == "pedir_dia_entradas"
    assert turno("mañana").motivo == "pedir_hora_entradas"
    r = turno(hora)
    assert r.estado.value == "espera_autorizacion_datos", r.texto
    assert "correo" in turno("sí").texto
    assert turno("maria punto prueba arroba example punto com").estado.value == "espera_confirmacion_dato"
    r = turno("sí")
    assert r.motivo == "confirmar_declaracion" and "protección de datos" in r.texto
    return turno("sí, lo he leído")


def test_compra_gratis_completa_con_el_clon(clon):
    servidor, navegador = clon
    s, turno = dialogo(navegador)
    r = hasta_el_correo(turno, "dos entradas", "a las once")
    assert r.motivo == "confirmar_envio" and "2 entradas" in r.texto and "11:00" in r.texto
    assert not servidor.taquilla.compras  # nada comprado sin el «sí» al resumen
    r = turno("sí, cómpralas")
    (compra,) = servidor.taquilla.compras.values()
    assert compra.hora == "11:00" and compra.entradas == [("Individual", 2, 0.0)]
    assert compra.fecha == date.today() + timedelta(days=1)
    assert r.motivo == "entradas_compradas" and compra.localizador in r.texto
    assert r.url_portal.endswith(f"/descargar/{compra.localizador}.pdf") and not s.datos
    # La ficha para «Mis entradas» del dispositivo: sin datos personales y solo en esta respuesta.
    assert r.entrada == {"localizador": compra.localizador, "nombre": "Museo de la Semana Santa Marinera",
                         "sede": None, "fecha": compra.fecha.isoformat(), "hora": "11:00",
                         "entradas": "2 entradas", "importe": 0.0, "estado": "comprada"}
    assert turno("gracias").entrada is None


def test_cambiar_la_hora_ante_el_resumen(clon):
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    hasta_el_correo(turno, "una entrada", "a las once")
    r = turno("Cambia la hora, mejor a las seis de la tarde.")
    assert r.motivo == "confirmar_envio" and "18:00" in r.texto
    turno("sí")
    assert [c.hora for c in servidor.taquilla.compras.values()] == ["18:00"]


def test_evento_de_pago_se_para_en_la_pasarela(clon):
    servidor, navegador = clon
    s, turno = dialogo(navegador, Recomendador(90, "Visita guiada nocturna a las Torres de Serranos"))
    r = hasta_el_correo(turno, "dos entradas generales", "a las nueve de la noche")
    assert "Son 12 euros" in r.texto
    r = turno("sí")
    (compra,) = servidor.taquillas[90].compras.values()
    assert r.motivo == "pago_municipal" and r.siguiente_modulo == "mostrar_portal"
    # Se deja a la persona en la pasarela: la respuesta lleva su dirección.
    assert r.url_portal.endswith(f"/apps/tickets/pago/{compra.localizador}") and not s.datos
    assert r.entrada["estado"] == "pendiente_pago" and r.entrada["localizador"] == compra.localizador
    assert r.entrada["entradas"] == "2 entradas generales" and r.entrada["importe"] == 12.0
    assert turno("Mi tarjeta es 4000 0000 0000 0002").texto == TEXTO_TARJETA


def test_hora_sin_plazas_ofrece_otra(clon):
    servidor, navegador = clon
    manana = date.today() + timedelta(days=1)
    servidor.taquilla.vendidas[(manana, "16:00")] = 50
    _, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    turno("dos entradas")
    turno("mañana")
    r = turno("a las cuatro de la tarde")
    assert r.motivo == "hora_sin_plazas" and "ya no quedan plazas" in r.texto
    assert turno("cancela").estado.value == "cancelado" and not servidor.taquilla.compras


def test_el_correo_escrito_en_la_casilla_sigue_con_la_compra(clon):
    """En la tablet (17/12) se escribió el correo en la casilla del borrador: la compra se quedaba esperando
    «envíala», Whisper lo oyó «En Viala» y se perdió. Ahora sigue con la casilla de protección de datos."""
    servidor, navegador = clon
    s, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    turno("dos entradas")
    turno("mañana")
    assert turno("a las once").estado.value == "espera_autorizacion_datos"
    correo = next(e for e in s.campos_formulario if "mail" in e.lower() or "correo" in e.lower())
    r = turno.gestor.editar_campo(s, correo, "maria.prueba@example.com")
    assert r.motivo == "confirmar_declaracion" and "protección de datos" in r.texto
    r = turno("sí, lo he leído")
    assert r.motivo == "confirmar_envio" and not servidor.taquilla.compras
    assert turno("sí").motivo == "entradas_compradas" and len(servidor.taquilla.compras) == 1


def test_el_dia_mas_cercano_con_sitio(clon):
    servidor, navegador = clon
    _, turno = dialogo(navegador, Recomendador(91, "Concierto de Navidad en el Almudín"))  # solo días +3 y +10
    turno("quiero entradas para el concierto", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    turno("una entrada")
    r = turno("El día más cercano.")
    assert r.motivo == "formulario_verificado" and "La sesión es a las 19:00" in r.texto, r.texto
    dia = date.today() + timedelta(days=3)  # el concierto no tiene sesión hasta dentro de 3 días
    assert r.texto.startswith(f"El día más cercano con sitio es {fecha_hablada(dia)}.")


def test_un_si_mal_oido_ante_el_resumen_vuelve_a_preguntar(clon):
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    assert hasta_el_correo(turno, "dos entradas", "a las once").motivo == "confirmar_envio"
    r = turno("Si, Compla.")  # «Sí, cómpralas» mal oído por Whisper en la tablet
    assert r.motivo == "confirmar_envio" and "¿Compro las entradas?" in r.texto
    assert not servidor.taquilla.compras  # sin un «sí» claro no se compra
    assert turno("Sí.").motivo == "entradas_compradas"


def test_compra_completa_con_muletillas(clon):
    """18/12, validador de museos: los «sí» con muletillas no se entendían (0 de 14)."""
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    turno("Eh, quiero entradas para el museo, ¿eh?", "solicitar_actividad")
    assert turno("Mmm, sí, sí, ¿eh?", "aceptar_actividad").motivo == "confirmar_apertura"
    assert "¿Cuántas entradas" in turno("Pues, sí, ¿eh?").texto
    assert turno("A ver, dos entradas, o sea.").motivo == "pedir_dia_entradas"
    assert turno("Eh, mañana, mañana...").motivo == "pedir_hora_entradas"
    assert turno("Pues mira, a las once, ¿sabes?").estado.value == "espera_autorizacion_datos"
    assert "correo" in turno("Bueno, pues sí, sí, o sea.").texto
    assert turno("A ver, maria punto prueba arroba example punto com, ¿eh?").estado.value == "espera_confirmacion_dato"
    assert turno("Eh... sí, es correcto, ¿eh?").motivo == "confirmar_declaracion"
    assert turno("O sea, sí, lo he leído, ¿eh?").motivo == "confirmar_envio"
    assert not servidor.taquilla.compras
    assert turno("A ver, sí, ¿eh?").motivo == "entradas_compradas"
    (compra,) = servidor.taquilla.compras.values()
    assert compra.hora == "11:00" and compra.entradas == [("Individual", 2, 0.0)]


@pytest.mark.parametrize("no_entendida", ["Patata frita azul.", "Sí, creo.", "Eh, sí, quiero ir, creo.", ""])
def test_lo_no_entendido_ante_abrir_vuelve_a_preguntar(clon, no_entendida):
    """18/12: tras no entender la respuesta a «¿Abro la página de compra?», el «Sí.» siguiente ya no abría."""
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    assert turno("sí", "aceptar_actividad").motivo == "confirmar_apertura"
    r = turno(no_entendida)
    assert r.motivo == "confirmar_apertura" and "¿Quieres que abra la página de compra" in r.texto
    assert "Dime sí o no" in r.texto and "¿Cuántas entradas" not in r.texto  # «creo» no basta para abrir
    assert ("oído" if not no_entendida else "entendido") in r.texto
    assert "¿Cuántas entradas" in turno("Sí.").texto


@pytest.mark.parametrize("duda", ["Sí... bueno, no, mejor no la abras todavía.", "Pues, eh, no, ahora no, ¿eh?",
                                  "Sí, sí... bueno, no, todavía no."])
def test_una_duda_con_muletillas_no_abre(clon, duda):
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    assert "¿Cuántas entradas" not in turno(duda).texto
    assert not servidor.taquilla.compras


@pytest.mark.parametrize("si", ["Sí, quiero ir.", "Vale, quiero sacar la entrada.", "Eh, sí, quiero ir, ¿eh?"])
def test_un_si_compuesto_abre_la_compra(clon, si):
    _, navegador = clon
    _, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    assert "¿Cuántas entradas" in turno(si).texto


def test_compra_completa_con_ok_y_vale(clon):
    """«Ok», «Okey, vale», «Vale...» valen lo mismo que «Sí.» en cada pregunta, también al comprar."""
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    assert turno("Vale...", "aceptar_actividad").motivo == "confirmar_apertura"
    assert "¿Cuántas entradas" in turno("Okey, vale.").texto
    turno("dos entradas")
    turno("mañana")
    assert turno("a las once").estado.value == "espera_autorizacion_datos"
    assert "correo" in turno("Ok.").texto
    turno("maria punto prueba arroba example punto com")
    assert turno("Vale.").motivo == "confirmar_declaracion"
    assert turno("Sí, claro.").motivo == "confirmar_envio"
    assert not servidor.taquilla.compras
    assert turno("Venga, vale.").motivo == "entradas_compradas"


def test_ya_a_secas_no_compra(clon):
    servidor, navegador = clon
    _, turno = dialogo(navegador)
    assert hasta_el_correo(turno, "dos entradas", "a las once").motivo == "confirmar_envio"
    r = turno("Ya.")
    assert r.motivo == "confirmar_envio" and not servidor.taquilla.compras  # «ya» puede ser «ya veo»
    assert turno("Ya, vale.").motivo == "entradas_compradas"


@pytest.mark.parametrize(("c", "nombre", "pedidos"), [
    (93, "Ruta teatralizada por la muralla islámica (evento de prueba)",
     "tu correo, tu nombre, tus apellidos, tu DNI y tu teléfono"),
    (94, "Visita al taller de restauración del Museo de Bellas Artes (evento de prueba)",
     "tu correo, tu nombre, tu código postal, tu localidad y tu teléfono"),
    (12, "Museo de la Semana Santa Marinera", "tu correo"),
])
def test_el_permiso_nombra_todos_los_datos_que_se_piden(clon, c, nombre, pedidos):
    """18/12: el permiso decía «la página pide tu correo» aunque luego pedía nombre, DNI y móvil."""
    _, navegador = clon
    _, turno = dialogo(navegador, Recomendador(c, nombre))
    turno("quiero entradas", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    turno("una entrada")
    r = turno("mañana")
    if r.motivo == "pedir_hora_entradas":
        hora = re.search(r"\d{1,2}:\d{2}", r.texto)[0]
        r = turno(f"a las {hora}")
    assert r.estado.value == "espera_autorizacion_datos", r.texto
    assert f"la página pide {pedidos}." in r.texto


def test_un_dia_sin_visitas_se_dice_asi(clon):
    """En la web real un día sin visitas (domingo 20/12/2026) sale con la tabla de horas vacía."""
    from resolver_pagina.inscripcion import EstadoPortal

    _, navegador = clon
    s, turno = dialogo(navegador)
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    assert turno("una entrada").motivo == "pedir_dia_entradas"
    s.portal_servidor.elegir = lambda cantidades, dia: EstadoPortal("rechazada", errores=("Ese día no hay horarios.",))
    r = turno("mañana")
    assert r.motivo == "pedir_dia_entradas" and r.texto.startswith("Ese día no hay visitas.")


def test_gmail_es_se_avisa_antes_de_confirmar(clon):
    _, turno = dialogo(clon[1])
    turno("quiero entradas para el museo", "solicitar_actividad")
    turno("sí", "aceptar_actividad")
    turno("sí")
    turno("para mi mujer y para mí")
    turno("mañana")
    turno("a las once")
    turno("sí")
    r = turno("juan punto vila arroba gmail punto es")
    assert r.estado.value == "espera_confirmacion_dato"
    assert "gmail punto es" in r.texto and "punto com" in r.texto and "«juan.vila@gmail.com»" in r.texto
    assert "arroba" in r.texto_voz
    turno("sí")
    r = turno("sí, lo he leído")
    assert r.motivo == "confirmar_envio" and "2 entradas" in r.texto


def test_muchos_tipos_tocar_uno_y_decir_cuantas():
    """Con los once tipos de la Torre de Serranos: lista por precio, tocar un tipo y decir cuántas."""
    from test_compra_entradas import SERRANOS

    class Estado:
        fase = "entradas"

    class Pagina:
        estado = Estado()
        info = {"tipos": [dict(t) for t in SERRANOS], "franjas": [], "fechas": None}
        elegidas = None

        def cerrar(self):
            pass

    class Portal:
        compra_entradas = True
        pagina = Pagina()

        def abrir_entradas(self, url, nombre):
            return self.pagina

    _, turno = dialogo(Portal(), Recomendador(9, "Torres de Serranos"))
    turno("quiero entradas para las Torres de Serranos", "solicitar_actividad")
    assert turno("sí", "aceptar_actividad").motivo == "confirmar_apertura"
    r = turno("sí")
    assert r.motivo == "pedir_cantidad_entradas" and r.texto.startswith("Hay 11 tipos de entrada")
    assert [g["titulo"] for g in r.lista] == ["2 euros", "1 euro", "Gratis"]
    r = turno(r.lista[1]["elementos"][1]["decir"])  # toca «Mayores de 65 y pensionistas»
    assert r.texto == "Entrada «Mayores de 65 y pensionistas», 1 euro. ¿Cuántas quieres?"
    assert [e["decir"] for e in r.lista[0]["elementos"]] == ["1", "2", "3", "4"]
    r = turno("2")
    assert r.motivo == "pedir_dia_entradas"
