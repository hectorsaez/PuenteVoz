"""La API oculta el registro en los turnos de datos personales y borra los datos al cerrar la sesión."""

from datetime import date
from unittest.mock import Mock

from extractor import Extractor
from fastapi.testclient import TestClient

from api import crear_app
from api.depuracion import sensible
from orquestador.dictado import ExtractorDictado
from orquestador.gestor import Orquestador, Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion

CABECERAS = {"Authorization": "Bearer t"}


class Beto:
    intencion = "solicitar_actividad"

    def clasificar(self, texto, contexto):
        return Prediccion(self.intencion, .99)


class Recomendador:
    def buscar(self, peticion, filtros, tipos):
        return ResultadoBusqueda(Propuesta("u", "u", "Pasaporte", None, None, "https://sede.policia.gob.es/p",
                                           None, .9, True), "propuesta")

    def vigente(self, propuesta, filtros):
        return True


class Portal:
    def localizar(self, propuesta):
        return ResultadoLocalizacion("https://sede.policia.gob.es/p", "formulario_verificado",
                                   ("Nombre completo", "DNI", "Teléfono", "Correo electrónico"))


def test_nuextract_recibe_solo_el_turno_de_dictado_y_exige_confirmar_el_valor():
    dicho = "Un momento, ahora sí: 612345678."
    dichos = iter(["quiero renovar el dni", "sí", "sí", "sí autorizo", "Ana García López", "sí",
                   "12345678Z", "sí", dicho, "sí"])
    inferir = Mock(return_value='{"telefono": "612345678"}')
    beto = Beto()
    gestor = Orquestador(beto, Recomendador(), extractor=ExtractorDictado(inferir), localizador=Portal(),
                         recoger_datos=True)
    cli = TestClient(crear_app(lambda _: next(dichos), gestor, token="t", servir_web=False))
    sid = cli.post("/api/sesiones", headers=CABECERAS).json()["sesion_id"]

    def turno(intencion="intencion_desconocida"):
        beto.intencion = intencion
        return cli.post(f"/api/sesiones/{sid}/audio", headers=CABECERAS, content=b"x").json()["respuesta"]

    turno("solicitar_actividad")
    turno("aceptar_actividad")
    for _ in range(6):
        turno()
    inferir.assert_not_called()
    pendiente = turno()
    inferir.assert_called_once_with(dicho, "telefono")
    assert pendiente["estado"] == "espera_confirmacion_dato"
    assert "Teléfono" not in pendiente["campos_confirmados"]
    assert "Teléfono" in turno()["campos_confirmados"]
    inferir.assert_called_once()


def test_formulario_clasifica_etiquetas_y_dicta_un_campo_fuera_del_banco_original():
    class PortalNuevo:
        def localizar(self, propuesta):
            return ResultadoLocalizacion(propuesta.url_fuente, "formulario_verificado", (
                ("Nacimiento (obligatorio)", "date"), ("Talla de camiseta*", "text"),
                ("Acepto las condiciones*", "checkbox"), ("Apellidos (opcional)", "text"),
            ))

    infiere = Mock(return_value='{"fecha_nacimiento":"1950-12-04"}')
    infiere.clasificar_campos.return_value = {"Nacimiento": "fecha_nacimiento"}
    infiere.extraer_campo.return_value = '{"valor":"mediana"}'
    g = Orquestador(Beto(), Recomendador(), extractor=ExtractorDictado(infiere), localizador=PortalNuevo(),
                    recoger_datos=True)
    s = g.crear_sesion()
    g.procesar(s, "Quiero renovar el DNI")
    formulario = g.procesar(s, "Sí")
    assert formulario.campos_formulario == ("Nacimiento*", "Talla de camiseta*", "Acepto las condiciones*", "Apellidos")
    assert "obligatorios" in formulario.texto and "Nacimiento" in formulario.texto
    assert infiere.clasificar_campos.call_args.args[0] == ["Nacimiento", "Talla de camiseta"]
    infiere.assert_not_called()
    g.procesar(s, "Sí")
    assert "fecha de nacimiento" in g.procesar(s, "Sí autorizo").texto
    dicho = "Un momento, nací el día cuatro de diciembre de mil novecientos cincuenta"
    nacimiento = g.procesar(s, dicho)
    assert nacimiento.estado.value == "espera_confirmacion_dato" and not s.datos
    infiere.assert_called_once_with(dicho, "fecha_nacimiento")
    assert "Talla de camiseta" in g.procesar(s, "Sí").texto
    talla = g.procesar(s, "Quiero que ponga mediana")
    assert "mediana" in talla.texto and "Talla de camiseta*" not in talla.campos_confirmados
    assert "Talla de camiseta*" in g.procesar(s, "Sí").campos_confirmados
    assert "Acepto las condiciones" in g.procesar(s, "Saltar").texto


def test_el_registro_se_oculta_solo_mientras_se_dictan_datos_personales_y_cerrar_la_sesion_los_borra():
    beto, vistos, dichos = Beto(), [], iter(["quiero renovar el dni", "sí", "sí", "sí autorizo", "Ana García López"])

    def transcriptor(audio):
        vistos.append(sensible.get())  # lo que vería el registro en este turno
        return next(dichos)

    gestor = Orquestador(beto, Recomendador(), extractor=Extractor(), localizador=Portal(),
                         reloj=lambda: date(2026, 12, 10), recoger_datos=True)
    app = crear_app(transcriptor, gestor, token="t", servir_web=False)
    c = TestClient(app)
    sid = c.post("/api/sesiones", headers=CABECERAS).json()["sesion_id"]

    def turno(intencion):
        beto.intencion = intencion
        return c.post(f"/api/sesiones/{sid}/audio", headers=CABECERAS, content=b"x").json()["respuesta"]

    assert turno("solicitar_actividad")["estado"] == "espera_aceptacion"
    assert turno("aceptar_actividad")["estado"] == "portal_localizado"
    assert turno("intencion_desconocida")["estado"] == "espera_autorizacion_datos"   # "sí" a la oferta
    assert turno("intencion_desconocida")["estado"] == "espera_dato"                 # "sí autorizo"
    r = turno("intencion_desconocida")                                              # dicta el nombre
    assert r["estado"] == "espera_confirmacion_dato"
    # Turnos 1-3 (petición, aceptar, oferta) se registran; 4 (autorización) y 5 (nombre) se ocultan.
    assert vistos == [False, False, False, True, True]
    assert c.delete(f"/api/sesiones/{sid}", headers=CABECERAS).status_code == 204
    assert c.post(f"/api/sesiones/{sid}/audio", headers=CABECERAS, content=b"x").status_code == 404


def test_formulario_municipal_devuelve_campos_y_prepara_borrador_en_la_app():
    class Municipal:
        def localizar(self, propuesta):
            return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                         "listado_municipal")

    beto = Beto()
    dichos = iter(["quiero ir al circo", "sí", "Muéstrame la solicitud aquí", "sí", "Abre el formulario",
                   "Quisiera saber qué información hace falta poner en la ficha", "Le el formulario",
                   "No veo la pantalla, ¿qué casillas salen?", "sí",
                   "sí autorizo", "Ana", "correcto", "García", "correcto", "borra mis datos"])
    gestor = Orquestador(beto, Recomendador(), extractor=Extractor(), localizador=Municipal(), recoger_datos=True)
    c = TestClient(crear_app(lambda _: next(dichos), gestor, token="t", servir_web=False))
    sid = c.post("/api/sesiones", headers=CABECERAS).json()["sesion_id"]
    base = f"/api/sesiones/{sid}"

    def turno(intencion="intencion_desconocida"):
        beto.intencion = intencion
        return c.post(base + "/audio", headers=CABECERAS, content=b"x").json()["respuesta"]

    turno("solicitar_actividad")
    assert turno("aceptar_actividad")["motivo"] == "listado_municipal"
    confirmacion = turno("abrir_formulario")
    assert confirmacion["motivo"] == "confirmar_apertura" and not confirmacion["apertura_municipal"]
    apertura = turno()["apertura_municipal"]
    assert apertura
    assert turno("abrir_formulario")["motivo"] == "formulario_en_curso"
    campos = ["Nombre*", "Primer apellido*", "Nacionalidad*"]
    cuerpo = {"apertura": apertura, "campos": campos}
    ruta = base + "/formulario-municipal"
    assert c.post(ruta, json=cuerpo).status_code == 401
    resultado = c.post(ruta, headers=CABECERAS, json=cuerpo).json()
    assert resultado["campos_formulario"] == campos and resultado["url_portal"] is None
    assert "no se ha enviado nada" in resultado["texto"]
    assert "Nombre, Primer apellido y Nacionalidad" in resultado["texto"]
    assert c.post(ruta, headers=CABECERAS, json=cuerpo).status_code == 409
    consulta = turno("consultar_campos_formulario")
    assert consulta["motivo"] == "consultar_campos_formulario" and "Nacionalidad" in consulta["texto"]
    assert turno()["motivo"] == "formulario_disponible"
    assert turno("consultar_campos_formulario")["motivo"] == "consultar_campos_formulario"
    assert turno()["estado"] == "espera_autorizacion_datos"
    assert turno()["estado"] == "espera_dato"
    assert turno()["campos_confirmados"] == []
    assert turno()["campos_confirmados"] == ["Nombre*"]
    turno()
    borrador = turno()
    assert borrador["estado"] == "borrador_incompleto" and "obligatorio «Nacionalidad»" in borrador["texto"]
    assert borrador["campos_confirmados"] == ["Nombre*", "Primer apellido*"]
    assert "Ana" not in str(borrador) and "García" not in str(borrador)
    assert turno()["campos_confirmados"] == []
