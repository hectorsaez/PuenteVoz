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

        def di(texto, revision=None, *, escrito=False):
            if escrito:
                return cliente.post(ruta + "/texto", json={
                    "texto": texto, "revision": revision,
                }).raise_for_status().json()["respuesta"]
            cabeceras = {"x-puentevoz-revision": str(revision)} if revision is not None else None
            return cliente.post(ruta + "/audio", content=texto.encode(), headers=cabeceras).raise_for_status().json()["respuesta"]

        def muestra_formulario(apertura, campos=None, fallo=None):
            return cliente.post(ruta + "/formulario-municipal", json={
                "apertura": apertura,
                "campos": ["Nombre*", "Primer apellido*", "Nacionalidad"] if campos is None else campos,
                "fallo": fallo,
            }).raise_for_status().json()

        def editar_campo(etiqueta, valor, revision):
            return cliente.put(ruta + "/borrador/campo", json={
                "etiqueta": etiqueta, "valor": valor, "revision": revision,
            })

        di.editar_campo = editar_campo
        di.dictar_campo = lambda etiqueta, texto, revision: cliente.post(
            ruta + "/borrador/dictado", params={"etiqueta": etiqueta, "revision": revision}, content=texto.encode())
        yield di, muestra_formulario, catalogo.peticiones


def elige_circo(di):
    assert di("Quiero ir al circo.")["estado"] == "espera_aceptacion"
    assert di("Sí.")["motivo"] == "confirmar_apertura"


@pytest.mark.parametrize(("fallo", "frase"), [
    ("extension_no_disponible", "falta la ayuda de PuenteVoz"),
    ("portal_sin_respuesta", "¿Lo intento otra vez?"),
    ("campos_no_verificados", "¿Buscamos otra actividad?"),
])
def test_fallos_del_formulario_tienen_una_salida_sin_reabrir(dialogo, fallo, frase):
    di, muestra, _ = dialogo
    elige_circo(di)
    apertura = di("Abre el formulario")
    respuesta = muestra(apertura["apertura_municipal"], [], fallo)
    assert respuesta["motivo"] == fallo and frase in respuesta["texto"]
    assert respuesta["apertura_municipal"] is None
    if fallo == "extension_no_disponible":
        assert respuesta["siguiente_modulo"] is None and respuesta["url_portal"] is None
    else:
        assert respuesta["siguiente_modulo"] == "mostrar_portal"
        assert respuesta["url_portal"] == apertura["url_portal"]
    if fallo == "portal_sin_respuesta":
        tardio = di("Sí", revision=apertura["revision"])
        assert tardio["apertura_municipal"] is None
        reintento = di("Sí", revision=tardio["revision"])
        assert reintento["apertura_municipal"] != apertura["apertura_municipal"]
        agotado = muestra(reintento["apertura_municipal"], [], fallo)
        assert "¿Buscamos otra actividad?" in agotado["texto"]
        assert agotado["siguiente_modulo"] == "mostrar_portal" and agotado["url_portal"] == apertura["url_portal"]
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


def test_formulario_admite_frases_libres_y_puede_volver_a_la_busqueda(dialogo):
    di, _, peticiones = dialogo
    elige_circo(di)
    aclaracion = di("¿Y ahora qué opciones tengo?")
    assert "revisar la inscripción" in aclaracion["texto"]
    assert not aclaracion["apertura_municipal"]
    pregunta = di("Me gustaría ver la hoja de inscripción.")
    assert pregunta["motivo"] == "confirmar_apertura" and not pregunta["apertura_municipal"]
    otra = di("Quiero ir a algo de cultura.")
    assert otra["estado"] == "espera_aceptacion" and not otra["apertura_municipal"]
    assert peticiones[-1] == "Quiero ir a algo de cultura."


@pytest.mark.parametrize("frase", ["Sí, ayúdame.", "Vale, ayúdame.", "¿Puedes ayudarme a preparar los datos?", "¿Me ayudas?"])
def test_ayuda_con_datos_no_busca_ni_pide_un_dato_hasta_autorizacion(dialogo, frase):
    di, muestra, peticiones = dialogo
    elige_circo(di)
    formulario = muestra(di("Muéstrame el formulario.")["apertura_municipal"])
    assert formulario["campos_formulario"] == ["Nombre*", "Primer apellido*", "Nacionalidad"]
    assert di("Ahora no.")["motivo"] == "datos_rechazados"
    lectura = di("¿Qué datos pide?")
    assert lectura["motivo"] == "consultar_campos_formulario" and "Nacionalidad" not in lectura["texto"]
    permiso = di(frase)
    assert permiso["estado"] == "espera_autorizacion_datos" and "autorizas" in permiso["texto"]
    assert not permiso["campos_confirmados"]
    assert di("Sí.", revision=permiso["revision"] - 1)["estado"] == "espera_autorizacion_datos"
    assert di("Sí, te autorizo.")["estado"] == "espera_dato"
    assert di("Ana")["campos_confirmados"] == ["Nombre*"]
    listo = di("García")
    assert listo["estado"] == "datos_listos" and listo["campos_confirmados"] == ["Nombre*", "Primer apellido*"]
    assert peticiones == ["Quiero ir al circo."]


def test_un_si_breve_solo_responde_a_una_oferta_vigente(dialogo):
    di, muestra, _ = dialogo
    elige_circo(di)
    formulario = muestra(di("Muéstrame el formulario.")["apertura_municipal"])
    ha_de_verla = di("Sí.", revision=formulario["revision"] - 1)
    assert ha_de_verla["estado"] == "portal_localizado" and "autorizas" in ha_de_verla["texto"]
    assert di("Ahora no.")["motivo"] == "datos_rechazados"
    assert di("Sí.")["estado"] == "portal_localizado"
    assert di("Sí.")["estado"] == "espera_dato"


def prepara_borrador(di, muestra, campos):
    elige_circo(di)
    muestra(di("Muéstramelo.")["apertura_municipal"], campos)
    assert di("Ayúdame.")["estado"] == "espera_autorizacion_datos"
    return di("Sí, te autorizo.")


def test_documento_nombre_telefono_y_cp_tienen_lectura_y_confirmacion_contextual(dialogo):
    di, muestra, _ = dialogo
    campos = ["Núm. Documento*", "Nombre*", "Teléfono*", "C.P.*"]
    assert "número de documento" in prepara_borrador(di, muestra, campos)["texto"]
    assert di("12345678")["motivo"] == "dato_no_valido"
    pendiente = di("12345678Z")
    assert "12345678Z" in pendiente["texto"] and "uno dos" not in pendiente["texto"]
    assert "uno dos tres cuatro, cinco seis siete ocho, letra zeta" in pendiente["texto_voz"]
    assert pendiente["valores_confirmados"] == {}
    assert di("Sí.")["campos_confirmados"] == ["Núm. Documento*"]
    r = di("Ana García")
    assert r["motivo"] == "aclarar_nombre" and "todo tu nombre de pila" in r["texto"]
    assert "Ana María" in di("No, Ana María")["texto"]
    assert di("Sí, es un nombre compuesto.")["campos_confirmados"] == campos[:2]
    assert "612345678" in di("6-12-34-56-78")["texto"]
    assert "código postal" in di("Sí.")["texto"]
    assert "08001" in di("08001")["texto"]
    r = di("Sí.")
    assert r["estado"] == "datos_listos" and r["campos_confirmados"] == campos
    assert r["valores_confirmados"] == dict(zip(campos, ["12345678Z", "Ana María", "612345678", "08001"]))
    assert "Ana" not in r["texto"] and "12345678" not in r["texto"]


@pytest.mark.parametrize(("dicho", "via", "escrito"), [
    ("calle de la Pau", "calle de la Pau", False),
    ("Mi domicilio es la avenida del Cid", "avenida del Cid", True),
    ("Carrer de la Reina, número doce", "Carrer de la Reina", False),
    ("Avenida del Port 12B", "Avenida del Port", True),
])
def test_domicilio_y_numero_del_formulario_del_circo(dialogo, dicho, via, escrito):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Domicilio*", "Número*", "Piso"])
    lectura = di(dicho, escrito=escrito)
    assert lectura["estado"] == "espera_confirmacion_dato"
    assert f"«{via}»" in lectura["texto"] and lectura["valores_confirmados"] == {}
    confirmado = di("Sí.")
    assert "número del portal" in confirmado["texto"]
    assert confirmado["valores_confirmados"] == {"Domicilio*": via}
    numero = di("El número es doce be")
    assert "«12B»" in numero["texto"]
    final = di("Sí.")
    assert final["estado"] == "datos_listos"
    assert final["valores_confirmados"] == {"Domicilio*": via, "Número*": "12B"}


def test_direccion_en_una_sola_casilla_conserva_el_numero(dialogo):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Dirección postal*"])
    captura = di("Vivo en la calle de la Reina, número veintidós")
    assert "«calle de la Reina, 22»" in captura["texto"]
    assert di("Sí.")["valores_confirmados"] == {"Dirección postal*": "calle de la Reina, 22"}


def test_edita_casillas_vacias_y_confirmadas_del_borrador(dialogo):
    di, muestra, _ = dialogo
    elige_circo(di)
    apertura = di("Abre el formulario")
    formulario = muestra(apertura["apertura_municipal"], [
        "Domicilio*", "Número*", "Piso", {"etiqueta": "Acepto las condiciones*", "tipo": "checkbox"},
    ])
    assert formulario["campos_editables"] == ["Domicilio*", "Número*"]
    revision = formulario["revision"]
    assert di.editar_campo("Acepto las condiciones*", "sí", revision).status_code == 409
    assert di.editar_campo("Piso", "3", revision).status_code == 409

    guardado = di.editar_campo("Domicilio*", "Calle de la Pau", revision)
    assert guardado.headers["Cache-Control"] == "no-store"
    r = guardado.raise_for_status().json()
    assert r["valores_confirmados"] == {"Domicilio*": "Calle de la Pau"}
    assert di.editar_campo("Domicilio*", "Avenida del Port", revision).status_code == 409
    assert di.editar_campo("Domicilio*", "No", r["revision"]).status_code == 422
    r = di.editar_campo("Número*", "14B", r["revision"]).raise_for_status().json()
    assert r["valores_confirmados"] == {"Domicilio*": "Calle de la Pau", "Número*": "14B"}
    r = di.editar_campo("Domicilio*", "Avenida del Port", r["revision"]).raise_for_status().json()
    assert r["valores_confirmados"] == {"Domicilio*": "Avenida del Port", "Número*": "14B"}
    r = di.editar_campo("Número*", "", r["revision"]).raise_for_status().json()
    assert r["valores_confirmados"] == {"Domicilio*": "Avenida del Port"}
    borrado = di("borra mis datos")
    assert borrado["valores_confirmados"] == {}
    assert di.editar_campo("Número*", "14", r["revision"]).status_code == 409


def test_dictar_una_casilla_previsualiza_sin_guardar_ni_avanzar_el_dialogo(dialogo):
    di, muestra, _ = dialogo
    elige_circo(di)
    apertura = di("Abre el formulario")
    ficha = muestra(apertura["apertura_municipal"], ["Núm. Documento*", "Domicilio*", "Número*", "Piso"])
    revision = ficha["revision"]
    assert di.dictar_campo("Piso", "tres", revision).status_code == 409
    assert di.dictar_campo("Número*", "doce be", revision - 1).status_code == 409
    assert di.dictar_campo("Número*", "Quiero ir al cine", revision).status_code == 422
    assert di.dictar_campo("Núm. Documento*", "00000001", revision).status_code == 422
    documento = di.dictar_campo("Núm. Documento*", "cero cero cero cero cero cero cero uno erre", revision)
    assert documento.raise_for_status().json() == {"valor": "00000001R"}
    assert documento.headers["Cache-Control"] == "no-store"
    numero = di.dictar_campo("Número*", "doce be", revision).raise_for_status().json()["valor"]
    assert numero == "12B"
    r = di.editar_campo("Número*", numero, revision).raise_for_status().json()
    assert r["valores_confirmados"] == {"Número*": "12B"}
    assert di.dictar_campo("Número*", "quince", r["revision"]).raise_for_status().json() == {"valor": "15"}
    assert di("dime qué datos pide el formulario")["valores_confirmados"] == {"Número*": "12B"}


@pytest.mark.parametrize("entrada", [
    "00000001R", "0 0 0 0 0 0 0 1 erre", "D.N.I. n.º 00.000.001-R",
    "Mi DNI es el siguiente: 00000001 R", "Te paso el número de documento: 00000001 erre",
    "El D.N.I. es este: 00000001R",
])
def test_documento_tecleado_conserva_cifras_y_letra(dialogo, entrada):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Núm. Documento*"])
    mal = di("Mi DNI es el siguiente: 0 0 0 0 0 0 0 0 erre", escrito=True)
    assert mal["motivo"] == "dato_no_valido" and "He leído la letra R" in mal["texto"]
    assert mal["estado"] == "espera_dato" and not mal["campos_confirmados"]
    palabra_desconocida = di("cero cero cero cero cero cero nuevo uno erre", escrito=True)
    assert palabra_desconocida["motivo"] == "dato_no_valido" and "Escribe el documento" in palabra_desconocida["texto"]
    varios = di("Mi DNI es el siguiente: 00000001R o 00000000T", escrito=True)
    assert varios["motivo"] == "dato_no_valido" and varios["estado"] == "espera_dato"
    bien = di(entrada, escrito=True)
    assert bien["estado"] == "espera_confirmacion_dato"
    assert "00000001R" in bien["texto"]
    assert di("Sí", escrito=True)["estado"] == "datos_listos"


def test_obligatorio_omitido_no_deja_el_borrador_listo_y_se_puede_retomar(dialogo):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Núm. Documento*", "Nombre*", "Correo electrónico"])
    di("Saltar.")
    di("Ana.")
    parcial = di("Saltar.")
    assert parcial["estado"] == "borrador_incompleto" and parcial["campos_confirmados"] == ["Nombre*"]
    assert "obligatorio «Núm. Documento»" in parcial["texto"] and "Correo" not in parcial["texto"]
    assert di("Ayúdame.")["estado"] == "espera_autorizacion_datos"
    di("Sí.")
    assert "X1234567L" in di("X1234567L")["texto"]
    assert di("Sí.")["campos_confirmados"] == ["Núm. Documento*", "Nombre*"]
    assert di("Saltar.")["estado"] == "datos_listos"


def test_campo_obligatorio_sin_soporte_se_informa_en_el_cierre(dialogo):
    di, muestra, _ = dialogo
    prepara_borrador(di, muestra, ["Nombre*", "Nacionalidad*"])
    r = di("Ana.")
    assert r["estado"] == "borrador_incompleto" and "obligatorio «Nacionalidad»" in r["texto"]
    assert r["campos_confirmados"] == ["Nombre*"]
    borrado = di("borra mis datos")
    assert borrado["campos_confirmados"] == [] and borrado["valores_confirmados"] == {}
