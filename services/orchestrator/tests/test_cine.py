"""Ir al cine (Cines ABC): cartelera → película → día y sesión → página de butacas. Sin red: cartelera falsa."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from orquestador import cine
from orquestador.gestor import Orquestador, Prediccion, ResultadoBusqueda
from resolver_pagina.cines_abc import Pelicula, SesionCine

HOY = date(2026, 12, 21)  # lunes
WEB = "https://www.reservaentradas.com"


class Beto:
    intencion = "intencion_desconocida"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class SinRecomendador:
    def buscar(self, peticion, filtros, tipos, **_):
        return ResultadoBusqueda(None, "sin_referencia")

    def vigente(self, propuesta, filtros):
        return True


def peli(titulo, sub="abcpark", cine_="ABC Park", evento=1):
    slug = cine.normalizar_respuesta(titulo).replace(" ", "-")
    return Pelicula(titulo, cine_, sub, "Valencia", f"{WEB}/sesiones/valencia/{sub}/{slug}/{evento}/")


def sesion(p, sid, d, hora, sala="C1", libres=50):
    slug = p.url.rstrip("/").split("/")[-2]
    return SesionCine(str(sid), d, hora, sala, "DIGITAL", libres, 100,
                      f"{WEB}/entrada/valencia/{p.subdominio}/{slug}/{sid}/?step=2")


SUEGROS_PARK = peli("Ahora los suegros son ellos")
SUEGROS_SALER = peli("Ahora los suegros son ellos", "abcelsaler", "ABC Saler", 7)
DUNE = peli("Dune: Parte tres", evento=2)
DUNE_DOS = peli("Dune: Parte dos", evento=3)
ZOOTROPOLIS = peli("Zootrópolis 2", "abcgranturia", "ABC Gran Turia", 4)
GANDIA = peli("Club kid", "abcgandia", "ABC Gandia", 5)

SESIONES = {
    SUEGROS_PARK.url: [sesion(SUEGROS_PARK, 101239, HOY, "18:00", libres=71),
                       sesion(SUEGROS_PARK, 101240, HOY, "20:30", libres=0),
                       sesion(SUEGROS_PARK, 101298, date(2026, 12, 22), "18:15", "D3", 93),
                       sesion(SUEGROS_PARK, 101355, date(2026, 12, 24), "18:05", "D2", 100)],
    SUEGROS_SALER.url: [sesion(SUEGROS_SALER, 201, HOY, "19:00", "5", 40),
                        sesion(SUEGROS_SALER, 202, date(2026, 12, 22), "18:15", "5", 40)],
    DUNE.url: [sesion(DUNE, 301, date(2026, 12, 23), "17:00")],
    DUNE_DOS.url: [sesion(DUNE_DOS, 302, HOY, "22:00")],
    ZOOTROPOLIS.url: [sesion(ZOOTROPOLIS, 401, HOY, "16:30")],
}


class Cartelera:
    def __init__(self, falla_cartelera=False, falla_sesiones=False):
        self.falla_cartelera, self.falla_sesiones = falla_cartelera, falla_sesiones
        self.pedidos = []

    def peliculas(self, subdominios=None):
        self.pedidos.append(set(subdominios))
        if self.falla_cartelera:
            raise ConnectionError("sin red")
        todas = [SUEGROS_PARK, SUEGROS_SALER, DUNE, DUNE_DOS, ZOOTROPOLIS, GANDIA]
        return [p for p in todas if subdominios is None or p.subdominio in subdominios]

    def sesiones(self, p):
        if self.falla_sesiones:
            raise ConnectionError("sin red")
        return list(SESIONES.get(p.url, []))


def dialogo(cartelera=None):
    gestor = Orquestador(Beto(), SinRecomendador(), reloj=lambda: HOY, cines=cartelera or Cartelera())
    s = gestor.crear_sesion()
    return s, lambda texto: gestor.procesar(s, texto)


def textos(r):
    return [e["texto"] for g in r.lista for e in g["elementos"]]


def test_flujo_completo_hasta_la_pagina_de_butacas():
    s, turno = dialogo()
    r = turno("Quiero ir al cine, ¿qué me recomiendas?")
    # Primero el cine: un botón por cine de Valencia (Gandia no, porque no se ha pedido).
    assert r.motivo == "cine_elegir_cine" and r.texto == ("¿A qué cine quieres ir? Tienes ABC Park, ABC Saler y "
                                                          "ABC Gran Turia.")
    assert textos(r) == ["ABC Park (Valencia) · 3 películas", "ABC Saler (Valencia) · 1 película",
                         "ABC Gran Turia (Valencia) · 1 película"]

    r = turno("al park")
    # Solo la cartelera de ese cine, sin mezclar películas de otros cines.
    assert r.motivo == "cine_cartelera" and r.texto.startswith("En ABC Park hay 3 películas en cartelera.")
    assert [g["titulo"] for g in r.lista] == ["ABC Park (Valencia)"]
    assert textos(r) == ["Ahora los suegros son ellos", "Dune: Parte dos", "Dune: Parte tres"]

    r = turno("pues me gusta ahora los suegros son ellos")
    assert r.motivo == "cine_elegir_sesion"
    assert r.texto.startswith("Ahora los suegros son ellos. ¿Qué día quieres ir? Para hoy hay sesión en ABC Park "
                              "a las 18:00.")
    assert "ABC Saler" not in r.texto and "ABC Saler" not in " ".join(textos(r))
    assert r.lista[0]["titulo"] == "Hoy" and "20:30 · ABC Park · sala C1 · completa" in textos(r)

    r = turno("me provoca la de las seis")
    assert r.motivo == "cine_butacas" and r.siguiente_modulo == "mostrar_portal"
    assert r.url_portal == f"{WEB}/entrada/valencia/abcpark/ahora-los-suegros-son-ellos/101239/?step=2"
    assert "hoy a las 18:00 en ABC Park" in r.texto and "toca en el plano las butacas" in r.texto and "El pago lo haces tú" in r.texto
    assert s.cine is None


def test_tocar_en_la_lista_equivale_a_decirlo():
    _, turno = dialogo()
    r = turno("qué películas hay en el cine")
    r = turno(next(e for g in r.lista for e in g["elementos"] if e["texto"].startswith("ABC Saler"))["decir"])
    assert textos(r) == ["Ahora los suegros son ellos"]
    r = turno(r.lista[0]["elementos"][0]["decir"])
    assert "en ABC Saler a las 19:00" in r.texto and "ABC Park" not in r.texto
    manana = next(e for g in r.lista for e in g["elementos"] if g["titulo"] == "Mañana")
    r = turno(manana["decir"])
    assert r.url_portal.endswith("/abcelsaler/ahora-los-suegros-son-ellos/202/?step=2")


def test_pelicula_dicha_en_varios_cines_pregunta_el_cine():
    _, turno = dialogo()
    r = turno("quiero ver ahora los suegros son ellos en el cine")
    assert r.motivo == "cine_elegir_cine"
    assert r.texto == "Ahora los suegros son ellos la ponen en ABC Park y ABC Saler. ¿A qué cine quieres ir?"
    assert textos(r) == ["ABC Park (Valencia)", "ABC Saler (Valencia)"]
    r = turno("ABC Saler")
    assert r.texto.startswith("Ahora los suegros son ellos. ¿Qué día quieres ir? Para hoy hay sesión en ABC Saler "
                              "a las 19:00.")


def test_otro_dia_y_luego_la_hora():
    _, turno = dialogo()
    turno("quiero ir al cine al park")
    turno("ahora los suegros")
    r = turno("mejor mañana")
    assert r.texto.startswith("¿Qué día quieres ir? Mañana hay sesión en ABC Park a las 18:15.")
    r = turno("a las seis y cuarto")
    assert r.url_portal.endswith("/101298/?step=2")


def test_cambiar_de_cine():
    _, turno = dialogo()
    turno("quiero ir al cine")
    turno("al park")
    r = turno("mejor otro cine")
    assert r.motivo == "cine_elegir_cine"
    r = turno("al saler")
    assert textos(r) == ["Ahora los suegros son ellos"]


def test_dia_sin_sesiones_y_hora_que_no_hay():
    _, turno = dialogo()
    turno("quiero ir al cine en el park")
    turno("los suegros")
    r = turno("el miércoles")
    assert r.texto.startswith("El miércoles 23 de diciembre no hay sesiones.")
    r = turno("hoy a las once de la mañana")
    assert r.texto.startswith("A esa hora no hay sesión.") and "a las 18:00" in r.texto


def test_sesion_completa_no_se_abre():
    _, turno = dialogo()
    turno("quiero ir al cine")
    turno("ahora los suegros son ellos en el park")
    r = turno("la de las ocho y media")
    assert r.url_portal is None and r.texto.startswith("Esa sesión está completa.")


def test_con_una_sola_sesion_basta_un_si():
    _, turno = dialogo()
    r = turno("quiero ir al cine a ver zootrópolis")  # solo la ponen en un cine: no se pregunta cuál
    assert "Para hoy hay sesión en ABC Gran Turia a las 16:30" in r.texto
    r = turno("vale, esa")
    assert r.url_portal.endswith("/abcgranturia/zootropolis-2/401/?step=2")


def test_titulos_empatados_se_preguntan():
    _, turno = dialogo()
    turno("quiero ir al cine")
    turno("al park")
    r = turno("la de dune")
    assert r.motivo == "cine_elegir_pelicula" and "Dune: Parte tres" in r.texto and "Dune: Parte dos" in r.texto
    r = turno("parte dos")
    assert "Para hoy hay sesión en ABC Park a las 22:00" in r.texto


def test_pelicula_dicha_desde_el_principio_y_sin_sesiones_hoy():
    _, turno = dialogo()
    r = turno("quiero ver Dune parte tres en el cine")
    assert r.texto.startswith("Dune: Parte tres. Hoy ya no quedan sesiones. ¿Qué día quieres ir? "
                              "El miércoles 23 de diciembre hay sesión en ABC Park a las 17:00.")


def test_ciudad_dicha_elige_los_cines():
    cartelera = Cartelera()
    _, turno = dialogo(cartelera)
    r = turno("qué echan en el cine de Gandia")  # un solo cine: directamente su cartelera
    assert cartelera.pedidos == [{"abcgandia"}] and r.motivo == "cine_cartelera" and textos(r) == ["Club kid"]


def test_cancelar_y_salir_del_cine():
    s, turno = dialogo()
    turno("quiero ir al cine")
    r = turno("cancelar")
    assert s.cine is None and "cancelado" in r.texto


def test_sin_red_se_ofrece_la_pagina():
    _, turno = dialogo(Cartelera(falla_cartelera=True))
    r = turno("quiero ir al cine")
    assert r.motivo == "cine_sin_cartelera" and r.url_portal == "https://www.cinesabc.com/"
    s, turno = dialogo(Cartelera(falla_sesiones=True))
    r = turno("quiero ir al cine a ver zootrópolis")
    assert r.motivo == "cine_sesiones_en_pagina" and r.url_portal == ZOOTRÓPOLIS_URL and s.cine is None


ZOOTRÓPOLIS_URL = ZOOTROPOLIS.url


def test_sin_cartelera_configurada_no_cambia_nada():
    gestor = Orquestador(Beto(), SinRecomendador(), reloj=lambda: HOY)
    s = gestor.crear_sesion()
    r = gestor.procesar(s, "quiero ir al cine")
    assert not r.motivo or not r.motivo.startswith("cine_")


@pytest.mark.parametrize("frase", ["quiero ir al cine", "qué películas hay", "¿qué echan en la cartelera?",
                                   "me apetece ver una peli"])
def test_pide_cine(frase):
    assert cine.pide_cine(cine.normalizar_respuesta(frase))


@pytest.mark.parametrize("frase", ["taller de cine", "curso de fotografía y cine", "cinefórum del centro"])
def test_no_es_ir_al_cine(frase):
    assert not cine.pide_cine(cine.normalizar_respuesta(frase))


@pytest.mark.parametrize("dicho", ["Ya he elegido las butacas", "ya hemos seleccionado los asientos", "listo",
                                   "ya está", "Ya tenemos los sitios"])
def test_ya_elegidas_vuelve_a_la_pagina_del_cine(dicho):
    s, turno = dialogo()
    turno("quiero ir al cine al park")
    turno("ahora los suegros son ellos")
    r = turno("la de las seis")
    assert r.motivo == "cine_butacas" and "pulsa «Cerrar» y dime «ya he elegido las butacas»" in r.texto
    r = turno(dicho)
    assert r.motivo == "cine_continuar" and r.siguiente_modulo == "mostrar_portal"
    assert r.url_portal == f"{WEB}/entrada/valencia/abcpark/ahora-los-suegros-son-ellos/101239/?step=2"
    assert "«Confirmar»" in r.texto and "ABC Park" in r.texto


def test_ya_elegidas_sin_pagina_abierta_no_hace_nada_del_cine():
    _, turno = dialogo()
    r = turno("ya he elegido las butacas")
    assert r.motivo != "cine_continuar"


@pytest.mark.parametrize("dicho", ["Muéstrame las recomendaciones", "enséñame la cartelera", "¿Qué me recomiendas?",
                                   "léemelas", "¿qué películas hay?", "la lista", "dime las películas"])
def test_pedir_otra_vez_la_cartelera_la_muestra_y_la_lee(dicho):
    # 21/12, en la tablet: «muéstrame las recomendaciones» se buscaba como título y salía «no encuentro esa película».
    _, turno = dialogo()
    turno("quiero ir al cine")
    turno("al park")
    r = turno(dicho)
    assert r.motivo == "cine_cartelera", dicho
    assert textos(r) == ["Ahora los suegros son ellos", "Dune: Parte dos", "Dune: Parte tres"]
    assert r.texto_voz == ("En ABC Park hay estas películas: Ahora los suegros son ellos, Dune: Parte dos y "
                           "Dune: Parte tres. ¿Cuál te gusta?")


def test_pedir_los_cines_otra_vez():
    _, turno = dialogo()
    turno("quiero ir al cine")
    assert turno("muéstrame los cines").motivo == "cine_elegir_cine"
    turno("al park")
    assert turno("enséñame los cines").motivo == "cine_elegir_cine"


@pytest.mark.parametrize("dicho,cine_", [("al parque", "ABC Park"), ("A, B, C, Parc", "ABC Park"),
                                         ("el primero", "ABC Park"), ("la segunda", "ABC Saler"),
                                         ("el Sale", "ABC Saler"), ("Granturia", "ABC Gran Turia"),
                                         ("el último", "ABC Gran Turia")])
def test_el_cine_como_lo_escribe_whisper_o_por_su_orden(dicho, cine_):
    _, turno = dialogo()
    turno("quiero ir al cine")
    r = turno(dicho)
    assert r.motivo == "cine_cartelera" and r.texto.startswith(f"En {cine_} hay"), dicho


def _hasta_confirmar():
    """Diálogo hasta «ya he elegido las butacas» (correo pedido)."""
    s, turno = dialogo()
    turno("quiero ir al cine")
    turno("al park")
    turno("ahora los suegros son ellos")
    assert turno("la de las seis").motivo == "cine_butacas"
    r = turno("ya he elegido las butacas")
    assert r.motivo == "cine_continuar" and "correo" in r.texto
    return s, turno


def test_confirmar_pide_correo_condiciones_y_rellena():
    s, turno = _hasta_confirmar()
    assert s.recogiendo_datos  # el registro no ve el correo
    r = turno("pepe lopez gmail punto com")
    assert r.motivo == "cine_confirmar_correo" and "pepelopez@gmail.com" in r.texto
    assert "arroba" in r.texto_voz
    r = turno("sí")
    assert r.motivo == "cine_condiciones" and "publicidad" in r.texto
    r = turno("sí, acéptalas")
    assert r.motivo == "cine_rellenar" and r.rellenar == {"correo": "pepelopez@gmail.com", "aceptar": True}
    assert s.cine_abierta is None and not s.recogiendo_datos  # el correo no se queda en la sesión
    assert "pepelopez" not in repr(r)


def test_sin_aceptar_condiciones_solo_pone_el_correo():
    _, turno = _hasta_confirmar()
    turno("maria arroba hotmail punto es")
    turno("correcto")
    r = turno("no")
    assert r.rellenar == {"correo": "maria@hotmail.es", "aceptar": False} and "marca tú" in r.texto


def test_correo_mal_entendido_se_corrige_y_tres_fallos_abren_la_pagina():
    _, turno = _hasta_confirmar()
    turno("pepe arroba gmail punto com")
    r = turno("no")
    assert r.motivo == "cine_pedir_correo"
    assert turno("bla bla").motivo == "cine_pedir_correo"
    assert turno("no sé").motivo == "cine_pedir_correo"
    r = turno("eh")
    assert r.motivo == "cine_rellenar" and r.rellenar == {"correo": "", "aceptar": False}


def test_cancelar_en_confirmar_suelta_las_butacas():
    s, turno = _hasta_confirmar()
    r = turno("cancelar")
    assert r.motivo == "cine_cancelado" and s.cine_abierta is None
