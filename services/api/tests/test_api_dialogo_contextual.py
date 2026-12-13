"""Regresión del diálogo del circo por la misma ruta que recibe el audio."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from api import crear_app
from extractor import Extractor
from orquestador.gestor import (
    ABRIR_FORMULARIO, Orquestador, Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion,
)


def clasificar(texto, _contexto, **_):
    # Reproduce los fallos observados: una referencia breve no se detecta
    # como apertura y una respuesta a la oferta se interpreta como búsqueda.
    literal = texto.casefold().rstrip(".")
    if literal in {"muéstrame el formulario", "abre el formulario"}:
        return Prediccion(ABRIR_FORMULARIO, .99)
    if literal.startswith("quiero ir") or any(palabra in literal for palabra in ("recomiéndame", "ayúdame")):
        return Prediccion("solicitar_actividad", .99)
    return Prediccion("intencion_desconocida", .5)


class Modelo:
    clasificar = staticmethod(clasificar)
    clasificar_contextual = staticmethod(clasificar)


class Catalogo:
    def __init__(self):
        self.peticiones = []

    def buscar(self, peticion, filtros, excluidos):
        self.peticiones.append(peticion)
        if "circo" not in peticion and "cultura" not in peticion:
            return ResultadoBusqueda(None, "abstencion_semantica")
        return ResultadoBusqueda(Propuesta(
            "wonderland", "circo", "Celebración intergeneracional de Navidad: circo Wonderland", None, None,
            "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4", None, .95,
        ), "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Portal:
    def localizar(self, propuesta):
        return ResultadoLocalizacion(propuesta.url_fuente, "listado_municipal")


@pytest.fixture
def dialogo():
    catalogo = Catalogo()
    gestor = Orquestador(Modelo(), catalogo, extractor=Extractor(), localizador=Portal(),
                         reloj=lambda: date(2026, 12, 12), recoger_datos=True)
    with TestClient(crear_app(bytes.decode, gestor, token="prueba", servir_web=False),
                    headers={"Authorization": "Bearer prueba"}) as cliente:
        sesion = cliente.post("/api/sesiones").raise_for_status().json()["sesion_id"]
        ruta = f"/api/sesiones/{sesion}"

        def di(texto, revision=None):
            cabeceras = {"x-puentevoz-revision": str(revision)} if revision is not None else None
            return cliente.post(ruta + "/audio", content=texto.encode(), headers=cabeceras).raise_for_status().json()["respuesta"]

        def muestra_formulario(apertura, campos=None, fallo=None):
            return cliente.post(ruta + "/formulario-municipal", json={
                "apertura": apertura,
                "campos": ["Nombre*", "Primer apellido*", "Nacionalidad"] if campos is None else campos,
                "fallo": fallo,
            }).raise_for_status().json()

        yield di, muestra_formulario, catalogo.peticiones


def elige_circo(di):
    assert di("Quiero ir al circo.")["estado"] == "espera_aceptacion"
    assert di("Sí.")["motivo"] == "listado_municipal"


@pytest.mark.parametrize(("fallo", "frase"), [
    ("extension_no_disponible", "Revisa su permiso"),
    ("portal_sin_respuesta", "una vez más"),
    ("campos_no_verificados", "¿Buscamos otra actividad?"),
])
def test_fallos_del_formulario_tienen_una_salida_sin_reabrir(dialogo, fallo, frase):
    di, muestra, _ = dialogo
    elige_circo(di)
    di("Abre el formulario")
    apertura = di("Sí")
    respuesta = muestra(apertura["apertura_municipal"], [], fallo)
    assert respuesta["motivo"] == fallo and frase in respuesta["texto"]
    assert respuesta["apertura_municipal"] is None and respuesta["siguiente_modulo"] is None
    assert respuesta["url_portal"] is None
    if fallo == "portal_sin_respuesta":
        tardio = di("Sí", revision=apertura["revision"])
        assert tardio["apertura_municipal"] is None
        reintento = di("Sí", revision=tardio["revision"])
        assert reintento["apertura_municipal"] != apertura["apertura_municipal"]
        agotado = muestra(reintento["apertura_municipal"], [], fallo)
        assert "¿Buscamos otra actividad?" in agotado["texto"]
        assert di("Abre el formulario")["apertura_municipal"] is None
    elif fallo == "extension_no_disponible":
        assert di("Sí")["apertura_municipal"] is None
    salida = di("Busquemos otra actividad")
    assert salida["estado"] == "espera_preferencia"
    assert salida["apertura_municipal"] is None


def test_pide_repetir_el_nombre_de_la_actividad_y_recupera_la_busqueda(dialogo):
    di, _, peticiones = dialogo
    r = di("Quiero ir al fyrgo.")
    assert r["motivo"] == "abstencion_semantica" and r["propuesta"] is None
    assert "nombre de la actividad" in r["texto"] and "repetirlo" in r["texto"]
    elige_circo(di)
    assert peticiones == ["Quiero ir al fyrgo.", "Quiero ir al circo."]


def test_peticion_abierta_pide_un_tipo_y_usa_la_respuesta(dialogo):
    di, _, peticiones = dialogo
    abierta = di("Recomiéndame una actividad.")
    assert abierta["motivo"] == "pedir_tipo_actividad"
    assert "cultura" in abierta["texto"] and not peticiones
    assert di("Algo de cultura, por favor.")["estado"] == "espera_aceptacion"
    assert peticiones == ["cultura"]


@pytest.mark.parametrize("frase", ["Muéstramelo.", "Enséñamela, por favor.", "¿Me lo puedes mostrar?"])
def test_referencia_al_formulario_pide_confirmacion(dialogo, frase):
    di, _, peticiones = dialogo
    elige_circo(di)
    assert di("¿Puedes mostrar otra actividad?")["motivo"] != "confirmar_apertura"
    pregunta = di(frase)
    assert pregunta["motivo"] == "confirmar_apertura" and not pregunta["apertura_municipal"]
    assert di("Ahora no.")["motivo"] == "apertura_rechazada"
    assert not di("Sí.")["apertura_municipal"]
    assert peticiones == ["Quiero ir al circo."]


@pytest.mark.parametrize("frase", ["Sí, ayúdame.", "Vale, ayúdame.", "¿Puedes ayudarme a preparar los datos?", "¿Me ayudas?"])
def test_ayuda_con_datos_no_busca_ni_pide_un_dato_hasta_autorizacion(dialogo, frase):
    di, muestra, peticiones = dialogo
    elige_circo(di)
    assert di("Muéstrame el formulario.")["motivo"] == "confirmar_apertura"
    formulario = muestra(di("Sí.")["apertura_municipal"])
    assert formulario["campos_formulario"] == ["Nombre*", "Primer apellido*", "Nacionalidad"]
    assert di("Ahora no.")["motivo"] == "datos_rechazados"
    lectura = di("¿Qué datos pide?")
    assert lectura["motivo"] == "consultar_campos_formulario" and "Nacionalidad" in lectura["texto"]
    permiso = di(frase)
    assert permiso["estado"] == "espera_autorizacion_datos" and "autorizas" in permiso["texto"]
    assert not permiso["campos_confirmados"]
    assert di("Sí.", revision=permiso["revision"] - 1)["estado"] == "espera_autorizacion_datos"
    assert di("Sí, te autorizo.")["estado"] == "espera_dato"
    assert di("Ana")["estado"] == "espera_confirmacion_dato"
    assert di("Sí.")["campos_confirmados"] == ["Nombre*"]
    assert di("García")["estado"] == "espera_confirmacion_dato"
    listo = di("Es correcto.")
    assert listo["estado"] == "datos_listos" and listo["campos_confirmados"] == ["Nombre*", "Primer apellido*"]
    assert peticiones == ["Quiero ir al circo."]


def test_un_si_breve_solo_responde_a_una_oferta_vigente(dialogo):
    di, muestra, _ = dialogo
    elige_circo(di)
    di("Muéstrame el formulario.")
    formulario = muestra(di("Sí.")["apertura_municipal"])
    ha_de_verla = di("Sí.", revision=formulario["revision"] - 1)
    assert ha_de_verla["estado"] == "portal_localizado" and "ayude" in ha_de_verla["texto"]
    assert di("Ahora no.")["motivo"] == "datos_rechazados"
    assert di("Sí.")["estado"] == "portal_localizado"
    assert di("Sí.")["estado"] == "espera_autorizacion_datos"
    assert di("Ahora no.")["estado"] == "portal_localizado"


def prepara_borrador(di, muestra, campos):
    elige_circo(di)
    assert di("Muéstramelo.")["motivo"] == "confirmar_apertura"
    muestra(di("Sí.")["apertura_municipal"], campos)
    assert di("Ayúdame.")["estado"] == "espera_autorizacion_datos"
    return di("Sí, te autorizo.")


def test_documento_nombre_telefono_y_cp_tienen_lectura_y_confirmacion_contextual(dialogo):
    di, muestra, _ = dialogo
    campos = ["Núm. Documento*", "Nombre*", "Teléfono*", "C.P.*"]
    assert "número de documento" in prepara_borrador(di, muestra, campos)["texto"]
    assert di("12345678")["motivo"] == "dato_no_valido"
    assert "uno dos tres cuatro, cinco seis siete ocho, letra zeta" in di("12345678Z")["texto"]
    assert di("Sí.")["campos_confirmados"] == ["Núm. Documento*"]
    r = di("Ana García")
    assert r["motivo"] == "aclarar_nombre" and "todo tu nombre de pila" in r["texto"]
    assert "Ana María" in di("No, Ana María")["texto"]
    assert di("Sí, es un nombre compuesto.")["campos_confirmados"] == campos[:2]
    assert "seis uno dos, tres cuatro cinco, seis siete ocho" in di("6-12-34-56-78")["texto"]
    assert "código postal" in di("Sí.")["texto"]
    assert "cero ocho, cero cero uno" in di("08001")["texto"]
    r = di("Sí.")
    assert r["estado"] == "datos_listos" and r["campos_confirmados"] == campos
    assert "Ana" not in r["texto"] and "12345678" not in r["texto"]


def test_obligatorio_omitido_no_deja_el_borrador_listo_y_se_puede_retomar(dialogo):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Núm. Documento*", "Nombre*", "Correo electrónico"])
    di("Saltar.")
    di("Ana.")
    di("Sí.")
    parcial = di("Saltar.")
    assert parcial["estado"] == "borrador_incompleto" and parcial["campos_confirmados"] == ["Nombre*"]
    assert "obligatorio «Núm. Documento»" in parcial["texto"] and "Correo" not in parcial["texto"]
    assert di("Ayúdame.")["estado"] == "espera_autorizacion_datos"
    di("Sí.")
    assert "letra equis, uno dos tres cuatro, cinco seis siete, letra ele" in di("X1234567L")["texto"]
    assert di("Sí.")["campos_confirmados"] == ["Núm. Documento*", "Nombre*"]
    assert di("Saltar.")["estado"] == "datos_listos"


def test_campo_obligatorio_sin_soporte_se_informa_en_el_cierre(dialogo):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Nombre*", "Nacionalidad*"])
    di("Ana.")
    r = di("Sí.")
    assert r["estado"] == "borrador_incompleto" and "obligatorio «Nacionalidad»" in r["texto"]
    assert r["campos_confirmados"] == ["Nombre*"]
    assert di("borra mis datos")["campos_confirmados"] == []
