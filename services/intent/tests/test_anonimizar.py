"""La frase que sale hacia Gemini (o Claude) va sin datos personales, sin estropear la búsqueda."""
import pytest

from resolver_pagina import resolver
from resolver_pagina.anonimizar import sin_datos_personales


@pytest.mark.parametrize("frase,limpia", [
    ("Hola, me llamo Rosa García López y quiero ir al concierto de Rosalía el sábado",
     "Hola, me llamo [dato] y quiero ir al concierto de Rosalía el sábado"),
    ("quiero apuntarme a yoga en Benimaclet, mi DNI es 12345678Z y mi teléfono 612 345 678",
     "quiero apuntarme a yoga en Benimaclet, mi DNI es [dato] y mi teléfono [dato]"),
    ("apúntame a pilates, mi correo es pepe arroba gmail punto com", "apúntame a pilates, mi correo es [dato]"),
    ("mi correo es pepe.lopez@gmail.com busco el museo Benlliure", "mi correo es [dato] busco el museo Benlliure"),
    ("mi NIE es X1234567L y quiero el padrón", "mi NIE es [dato] y quiero el padrón"),
    ("mi correo es pepe lopez gmail punto com y quiero yoga", "mi correo es [dato] y quiero yoga"),
    ("llámame al seis tres cinco ocho cero tres siete nueve dos para el teatro", "llámame al [dato] para el teatro"),
    ("mi tarjeta es 4000 0000 0000 0002 para el Palau", "mi tarjeta es [dato] para el Palau"),
    ("cuenta ES91 2100 0418 4502 0005 1332", "cuenta [dato]"),
    ("concierto de Navidad 2026 en el Palau de la Música, +34 612345678",
     "concierto de Navidad 2026 en el Palau de la Música, [dato]"),
])
def test_quita_los_datos_personales(frase, limpia):
    assert sin_datos_personales(frase) == limpia


@pytest.mark.parametrize("frase", [
    "renovar el DNI en Valencia el 24 de diciembre a las 18:00, código postal 46020",
    "quiero ir al concierto de Rosalía en el Roig Arena el sábado 9 de enero",
    "clases de yoga para mayores de 65 en Benimaclet por 20 euros",
    "la carrera de San Silvestre 2026 de 10 km",
])
def test_lo_que_sirve_para_buscar_no_se_toca(frase):
    assert sin_datos_personales(frase) == frase


def test_a_gemini_solo_llega_la_frase_limpia(monkeypatch):
    enviado = {}

    def falso(system, user, modelo):
        enviado["user"] = user
        return modelo(evento="yoga", fecha=None, ciudad=None, tipo="actividad_municipal")
    monkeypatch.setattr(resolver, "llamar_json", falso)
    resolver.extraer_entidad("me llamo Rosa García, DNI 12345678Z, teléfono 612345678, quiero yoga")
    assert "Rosa" not in enviado["user"] and "12345678" not in enviado["user"] and "612" not in enviado["user"]
    assert "yoga" in enviado["user"]
