"""La API oculta el registro en los turnos de datos personales y borra los datos al cerrar la sesión."""

from datetime import date

from extractor import Extractor
from fastapi.testclient import TestClient

from api import crear_app
from api.depuracion import sensible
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
        return ResultadoLocalizacion("https://sede.policia.gob.es/p", "portal_localizado")


def test_el_registro_se_oculta_solo_mientras_se_dictan_datos_y_cerrar_la_sesion_los_borra():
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
