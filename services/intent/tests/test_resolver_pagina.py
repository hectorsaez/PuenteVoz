"""Tests offline de resolver_pagina: sin red ni claves (todo lo externo se sustituye por dobles)."""
from datetime import date

import httpx
import pytest

from resolver_pagina import clientes, web
from resolver_pagina import resolver as rs
from resolver_pagina.esquemas import Eleccion, Entidad, Plazo

ENT = Entidad(evento="gimnasia para jubilados", fecha=None, ciudad="Valencia", tipo="actividad_municipal")
RES = [{"title": "Oficial", "url": "https://pycon.es/inscripcion", "content": "x"}]
PAG = "https://www.valencia.es/cas/actualidad/-/content/actividades-mayores"


def el(indice=0, confianza=0.9):
    return Eleccion(indice=indice, confianza=confianza, motivo="")


def plazo(estado):
    return Plazo(estado=estado, hasta=None, motivo="")


@pytest.fixture(autouse=True)
def cache_limpia():
    web._CACHE.clear()


def test_gemini_extrae_entidad_con_el_esquema_del_resolver(monkeypatch):
    monkeypatch.setattr(clientes, "load_dotenv", lambda: None)
    monkeypatch.setenv("PUENTEVOZ_LLM_WEB", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.delenv("PUENTEVOZ_MODELO_GEMINI", raising=False)

    def post(url, *, headers, json, timeout):
        assert url.endswith("/gemini-3.1-flash-lite:generateContent")
        assert headers["x-goog-api-key"] == "clave-de-prueba"
        assert json["contents"][0]["parts"][0]["text"] == "Busco gimnasia en Valencia"
        config = json["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert config["responseJsonSchema"]["required"] == ["evento", "fecha", "ciudad", "tipo"]
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"text": ENT.model_dump_json()}]},
            }],
        })

    monkeypatch.setattr(httpx, "post", post)
    assert rs.extraer_entidad("Busco gimnasia en Valencia") == ENT


def test_gemini_sin_clave_informa_al_recomendador(monkeypatch):
    monkeypatch.setattr(clientes, "load_dotenv", lambda: None)
    monkeypatch.setenv("PUENTEVOZ_LLM_WEB", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(clientes.FaltaClave, match="GEMINI_API_KEY"):
        rs.extraer_entidad("Busco gimnasia en Valencia")


# --- filtrar / decidir ------------------------------------------------------------------------

def test_filtrar_quita_redes_reventa_y_duplicados():
    res = [{"title": "Oficial", "url": "https://pycon.es/inscripcion", "content": "x"},
           {"title": "FB", "url": "https://www.facebook.com/evento", "content": "x"},
           {"title": "Oficial dup", "url": "https://pycon.es/inscripcion", "content": "x"},
           {"title": "Reventa", "url": "https://sub.viagogo.com/p", "content": "x"}]
    assert [x["title"] for x in web.filtrar(res)] == ["Oficial"]


@pytest.mark.parametrize("eleccion, verificada, esperado", [
    (el(0, 0.9), True, "enviar"),
    (el(0, 0.9), False, "confirmar"),
    (el(0, 0.6), True, "confirmar"),
    (el(0, 0.3), True, "no_encontrado"),
    (el(None, 0.9), True, "no_encontrado"),
    (el(7, 0.9), True, "no_encontrado"),
])
def test_decidir(eleccion, verificada, esperado):
    assert rs.decidir(eleccion, RES, verificada)["accion"] == esperado


@pytest.mark.parametrize("estado, esperado", [
    ("cerrado", "plazo_cerrado"), ("abierto", "enviar"), ("desconocido", "enviar")])
def test_decidir_con_plazo(estado, esperado):
    assert rs.decidir(el(), RES, True, plazo(estado))["accion"] == esperado


def test_decidir_plazo_cerrado_no_tapa_no_encontrado():
    assert rs.decidir(el(0, 0.3), RES, True, plazo("cerrado"))["accion"] == "no_encontrado"


# --- fuentes oficiales ----------------------------------------------------------------------------

@pytest.mark.parametrize("url, ciudad, esperado", [
    ("https://www.valencia.es/cas/actualidad/x", "València", True),
    ("https://sede.mites.gob.es/tramite", None, True),
    ("https://www.lasprovincias.es/valencia-ciudad/x", "Valencia", False),
    ("https://www.oliva.es/x", "Valencia", False),
    ("https://www.valencia.es.evil.com/x", "Valencia", False),
    ("https://www.valencia.es/x", None, False),
])
def test_es_oficial(url, ciudad, esperado):
    assert web.es_oficial(url, ciudad) is esperado


def test_verificacion_municipal_exige_la_ciudad_indicada(monkeypatch):
    entidad = ENT.model_copy(update={"ciudad": "Alboraia"})
    monkeypatch.setattr(web, "contenido_pagina", lambda _: "Inscripción para el maratón en València.")
    assert not web.verificar(PAG, entidad, exigir_ciudad=True)
    monkeypatch.setattr(web, "contenido_pagina", lambda _: "Inscripción para el maratón en Alboraya.")
    assert web.verificar(PAG, entidad, exigir_ciudad=True)


def test_consulta_segun_tipo():
    assert "Ayuntamiento" in web.PALABRAS_BUSQUEDA["actividad_municipal"]
    assert "entradas" not in web.PALABRAS_BUSQUEDA["actividad_municipal"]


# --- enlace al formulario -------------------------------------------------------------------------

MD = ("![](https://www.valencia.es/documents/1/foto.jpg) [web municipal](https://www.valencia.es/cas/campañas/programa-actividades-mayores) "
      "[online](https://www.valencia.es/apuntate-online/actividades.xhtml) [Cartel](https://www.valencia.es/documents/1/cartel-inscripcion.pdf) "
      "[Inscríbete ya](https://tienda-falsa.com/inscripcion) [mail](mailto:a@valencia.es)")


def test_elegir_enlace_encuentra_el_formulario():
    assert web.elegir_enlace(MD, PAG, "Valencia") == "https://www.valencia.es/apuntate-online/actividades.xhtml"


def test_elegir_enlace_sin_pista_o_dominio_ajeno_o_misma_pagina():
    assert web.elegir_enlace("[web](https://www.valencia.es/otra)", PAG, "Valencia") is None
    assert web.elegir_enlace("[Inscripción](https://tienda-falsa.com/x)", PAG, "Valencia") is None
    assert web.elegir_enlace(f"[Inscripción]({PAG}#form)", PAG, "Valencia") is None


def test_elegir_enlace_acepta_plataformas_conocidas():
    assert web.elegir_enlace("[Inscripción](https://pretix.eu/pycon/2026/)", "https://pycon.es/") == "https://pretix.eu/pycon/2026/"


# --- frases de plazo ----------------------------------------------------------------------------------

HTML = ("<html><script>var plazo='hasta el 1 de enero 2030';</script><nav>Inicio Contacto</nav>"
        "<p>El plazo de inscripción finaliza el lunes 25 de mayo de 2026. El programa es gratuito.</p>"
        "<p>El plazo de inscripción finaliza el lunes 25 de mayo de 2026.</p><p>Teléfono 963 000 000.</p></html>")


def test_fragmentos_plazo():
    assert web.fragmentos_plazo(HTML) == "El plazo de inscripción finaliza el lunes 25 de mayo de 2026."
    assert web.fragmentos_plazo("Hola mundo. Sin fechas de nada.") == ""


# --- contenido_pagina / _extraer / verificar ------------------------------------------------------

class Resp:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


class FakeTavily:
    def __init__(self, raw="# Inscripción\ngimnasia", falla=False):
        self.raw, self.falla, self.llamadas = raw, falla, 0

    def extract(self, urls):
        self.llamadas += 1
        if self.falla:
            raise RuntimeError("sin cuota")
        return {"results": [{"raw_content": self.raw}] if self.raw else []}


def test_contenido_pagina_usa_httpx_si_responde(monkeypatch):
    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: Resp(200, "<html>ok</html>"))
    ft = FakeTavily(); monkeypatch.setattr(web, "tavily", lambda: ft)
    assert web.contenido_pagina(PAG) == "<html>ok</html>"
    assert ft.llamadas == 0


def test_contenido_pagina_recurre_a_tavily_con_waf(monkeypatch):
    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: Resp(503, "Request Rejected"))
    monkeypatch.setattr(web, "tavily", lambda: FakeTavily("# markdown"))
    assert web.contenido_pagina(PAG) == "# markdown"


def test_contenido_pagina_recurre_a_tavily_si_falla_la_red(monkeypatch):
    def cae(*a, **k): raise httpx.ConnectError("sin red")
    monkeypatch.setattr(web.httpx, "get", cae)
    monkeypatch.setattr(web, "tavily", lambda: FakeTavily("# markdown"))
    assert web.contenido_pagina(PAG) == "# markdown"


def test_contenido_pagina_vacio_si_todo_falla(monkeypatch):
    monkeypatch.setattr(web.httpx, "get", lambda *a, **k: Resp(503))
    monkeypatch.setattr(web, "tavily", lambda: FakeTavily(falla=True))
    assert web.contenido_pagina(PAG) == ""


def test_extraer_cachea_solo_los_exitos(monkeypatch):
    ft = FakeTavily(); monkeypatch.setattr(web, "tavily", lambda: ft)
    web._extraer(PAG); web._extraer(PAG)
    assert ft.llamadas == 1
    vacio = FakeTavily(raw=""); monkeypatch.setattr(web, "tavily", lambda: vacio)
    web._extraer("https://otra.es"); web._extraer("https://otra.es")
    assert vacio.llamadas == 2


def test_verificar(monkeypatch):
    monkeypatch.setattr(web, "contenido_pagina", lambda url: "Abierta la inscripción de gimnasia")
    assert web.verificar(PAG, ENT)
    monkeypatch.setattr(web, "contenido_pagina", lambda url: "Noticias del tiempo")
    assert not web.verificar(PAG, ENT)
    monkeypatch.setattr(web, "contenido_pagina", lambda url: "")
    assert not web.verificar(PAG, ENT)


# --- comprobar_plazo -----------------------------------------------------------------------------------

def test_comprobar_plazo_none_si_no_hay_pagina(monkeypatch):
    monkeypatch.setattr(rs, "contenido_pagina", lambda url: "")
    assert rs.comprobar_plazo(PAG, ENT) is None


def test_comprobar_plazo_desconocido_sin_llamar_al_llm(monkeypatch):
    monkeypatch.setattr(rs, "contenido_pagina", lambda url: "Una página sin fechas")
    def no_debe_llamarse(*a, **k): raise AssertionError("no debería llamar al LLM")
    monkeypatch.setattr(rs, "llamar_json", no_debe_llamarse)
    assert rs.comprobar_plazo(PAG, ENT).estado == "desconocido"


def test_comprobar_plazo_pasa_hoy_y_frases_al_llm(monkeypatch):
    monkeypatch.setattr(rs, "contenido_pagina", lambda url: HTML)
    vistas = {}
    def falso(system, user, modelo):
        vistas.update(system=system, user=user, modelo=modelo)
        return Plazo(estado="cerrado", hasta="2026-05-25", motivo="ya pasó")
    monkeypatch.setattr(rs, "llamar_json", falso)
    p = rs.comprobar_plazo(PAG, ENT, hoy=date(2026, 12, 7))
    assert p.estado == "cerrado"
    assert "2026-12-07" in vistas["system"] and "25 de mayo de 2026" in vistas["user"] and vistas["modelo"] is Plazo


# --- resolver_pagina (orquestación con dobles) ----------------------------------------------------------

@pytest.fixture
def flujo(monkeypatch):
    llamadas = []
    monkeypatch.setattr(rs, "extraer_entidad", lambda t: ENT.model_copy())
    monkeypatch.setattr(rs, "buscar", lambda e: [{"title": "T", "url": PAG, "content": "c"}])
    monkeypatch.setattr(rs, "elegir", lambda e, r: el(0, 0.7))
    monkeypatch.setattr(rs, "verificar", lambda u, e: True)
    monkeypatch.setattr(rs, "comprobar_plazo", lambda u, e: plazo("abierto"))
    monkeypatch.setattr(rs, "buscar_formulario", lambda u, c: llamadas.append(u) or "https://www.valencia.es/apuntate-online/a.xhtml")
    return llamadas


def test_resolver_confirmar_con_formulario(flujo):
    r = rs.resolver_pagina("quiero apuntarme")
    assert r["accion"] == "confirmar"
    assert r["url_inscripcion"].endswith("a.xhtml") and r["plazo"]["estado"] == "abierto"


def test_resolver_plazo_cerrado_no_sigue_enlaces(flujo, monkeypatch):
    monkeypatch.setattr(rs, "comprobar_plazo", lambda u, e: plazo("cerrado"))
    r = rs.resolver_pagina("quiero apuntarme")
    assert r["accion"] == "plazo_cerrado" and "url_inscripcion" not in r and flujo == []


def test_resolver_sin_resultados(monkeypatch):
    monkeypatch.setattr(rs, "extraer_entidad", lambda t: ENT.model_copy())
    monkeypatch.setattr(rs, "buscar", lambda e: [])
    assert rs.resolver_pagina("x")["accion"] == "no_encontrado"


def test_resolver_baja_confianza_no_consulta_pagina(flujo, monkeypatch):
    monkeypatch.setattr(rs, "elegir", lambda e, r: el(0, 0.3))
    def no_debe(*a): raise AssertionError("no debería consultar la página")
    monkeypatch.setattr(rs, "verificar", no_debe); monkeypatch.setattr(rs, "comprobar_plazo", no_debe)
    assert rs.resolver_pagina("x")["accion"] == "no_encontrado" and flujo == []


def test_resolver_ciudad_por_defecto(flujo, monkeypatch):
    monkeypatch.setattr(rs, "extraer_entidad", lambda t: ENT.model_copy(update={"ciudad": None}))
    vista = {}
    monkeypatch.setattr(rs, "buscar", lambda e: vista.update(c=e.ciudad) or [{"title": "T", "url": PAG, "content": "c"}])
    rs.resolver_pagina("x", ciudad_por_defecto="Madrid")
    assert vista["c"] == "Madrid"


@pytest.mark.parametrize("hay_ficha", [True, False])
def test_consulta_primero_dominio_configurado_y_amplia_si_no_encuentra(flujo, monkeypatch, hay_ficha):
    consultas = []

    def buscar(ent, *, dominios=None):
        consultas.append(dominios)
        if dominios and not hay_ficha:
            return []
        return [{"title": "T", "url": PAG, "content": "c"}]

    monkeypatch.setattr(rs, "buscar", buscar)
    preferidos = frozenset({"www.valencia.es"})
    assert rs.resolver_pagina("circo", dominios_preferidos=preferidos)["accion"] == "confirmar"
    assert consultas == ([preferidos] if hay_ficha else [preferidos, None])


def test_busqueda_restringida_descarta_resultados_fuera_del_dominio(monkeypatch):
    consultas = []

    class Tavily:
        def search(self, **kw):
            consultas.append(kw)
            return {"results": [{"url": "https://www.valencia.es/apuntate"}, {"url": "https://ejemplo.invalid/circo"}]}

    monkeypatch.setattr(web, "tavily", Tavily)
    datos = web.buscar(ENT, dominios=frozenset({"www.valencia.es"}))
    assert consultas[0]["include_domains"] == ["www.valencia.es"]
    assert datos == [{"url": "https://www.valencia.es/apuntate"}]
