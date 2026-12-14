"""El recinto propuesto por el modelo se comprueba sobre la página elegida."""

import pytest

from resolver_pagina import resolver
from resolver_pagina.esquemas import Eleccion, Entidad


@pytest.mark.parametrize(("recinto", "fragmento", "pagina", "esperado"), [
    ("Auditorio Miramar", "Evento en Auditorio Miramar", "<b>AUDITORIO MIRAMAR</b>", "Auditorio Miramar"),
    ("Sala Ámbar", "Se celebra en la sala ámbar", "Sede: Sala Ambar", "Sala Ámbar"),
    ("Sala Ámbar", "Se celebra en la sala ámbar", "Traslado a Sala Ámbarina", None),
    ("Sala Ámbar", "Sede sin publicar", "Patrocinio de Sala Ámbar", None),
    (None, "Se celebra en la sala ámbar", "Sede: Sala Ámbar", None),
])
def test_solo_se_propaga_un_recinto_presente_en_el_resultado_y_en_su_pagina(
        monkeypatch, recinto, fragmento, pagina, esperado):
    entidad = Entidad(evento="Encuentro de grabado", fecha=None, ciudad="València", tipo="con_entradas")
    resultado = {"url": "https://example.org/encuentro", "title": "Encuentro", "content": fragmento}
    monkeypatch.setattr(resolver, "elegir", lambda *args: Eleccion(indice=0, confianza=.9, motivo="", recinto=recinto))
    monkeypatch.setattr(resolver, "verificar", lambda *args, **kwargs: True)
    monkeypatch.setattr(resolver, "contenido_pagina", lambda url: pagina)
    respuesta = resolver._resolver_resultados(entidad, [resultado], True, False, False)
    assert respuesta["accion"] == "enviar"
    assert respuesta.get("recinto_verificado") == esperado, (recinto, fragmento, pagina, respuesta)
