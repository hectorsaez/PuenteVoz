"""Normaliza la extracción documental del programa municipal de mayores."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlparse


BASE = Path(__file__).resolve().parent
DOMINIO = "www.valencia.es"


def leer_json(nombre):
    return json.loads((BASE / nombre).read_text(encoding="utf-8"))


def comprobar_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != DOMINIO:
        raise ValueError(f"URL fuera de la fuente municipal autorizada: {url}")


def cargar_centros():
    zonas = {barrio["nombre"] for distrito in leer_json("zonas_valencia.json")["distritos"]
             for barrio in distrito["barrios"]}
    with (BASE / "cmapm_centros.csv").open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    if len(filas) != 51:
        raise ValueError("El directorio debe contener los 51 CMAPM oficiales.")
    centros = {}
    for fila in filas:
        centro_id = int(fila["centro_id"])
        if centro_id in centros:
            raise ValueError(f"Centro duplicado: {centro_id}")
        telefonos = fila["telefonos"].split(";")
        if not (fila["codigo_postal"].isdigit() and len(fila["codigo_postal"]) == 5):
            raise ValueError(f"Código postal inválido en {centro_id}")
        if any(len(t) != 9 or not t.isdigit() for t in telefonos):
            raise ValueError(f"Teléfono inválido en {centro_id}")
        if fila["zona"] not in zonas:
            raise ValueError(f"Barrio no identificado en el centro {centro_id}.")
        centros[centro_id] = {**fila, "centro_id": centro_id, "telefonos": telefonos}
    if set(centros) != set(range(1, 52)):
        raise ValueError("Faltan o sobran identificadores de centros.")
    return centros


def estado_calendario(fecha, apertura, cierre):
    fecha = date.fromisoformat(fecha)
    apertura, cierre = date.fromisoformat(apertura), date.fromisoformat(cierre)
    if apertura > cierre:
        raise ValueError("Intervalo de inscripción inválido.")
    if fecha < apertura:
        return "proxima"
    if fecha > cierre:
        return "cerrada"
    # El calendario por sí solo no acredita que el formulario acepte solicitudes.
    return "desconocida"


def sede(identificador, centros, programa):
    if isinstance(identificador, int):
        centro = centros[identificador]
        return {
            "centro_id": identificador,
            "centro_nombre": centro["nombre"],
            "direccion_sede": centro["direccion"],
            "codigo_postal": centro["codigo_postal"],
            "zona": centro["zona"],
            "sede_tipo": "cmapm",
            "url_directorio": programa["fuente_directorio"],
        }
    otra = programa["otras_sedes"][identificador]
    return {
        "centro_id": None,
        "centro_nombre": otra["nombre"],
        "direccion_sede": otra["direccion"],
        "codigo_postal": None,
        "sede_tipo": "otra_sede_municipal",
        "url_directorio": None,
    }


def base_actividad():
    return {
        "origen": "web",
        "entidad": "Ajuntament de València",
        "municipio": "València",
        "zona": None,
        "modalidad": "presencial",
        "horarios": [],
        "edad_minima": None,
        "edad_maxima": None,
        "precio_euros": None,
        "accesibilidad": [],
        "fuente_validada": True,
        "tipo_tramite": "solicitud_inscripcion_online",
    }


def construir():
    centros = cargar_centros()
    programa = leer_json("cmapm_programa_2026_2027.json")
    convocatorias = leer_json("cmapm_convocatorias.json")
    for campo in ("fuente_directorio", "fuente_programa", "fuente_condiciones", "url_tramite"):
        comprobar_url(programa[campo])
    fecha_verificacion = programa["fecha_verificacion"]
    periodo = {
        "fecha_apertura_inscripcion": programa["fecha_apertura_inscripcion"],
        "fecha_limite_inscripcion": programa["fecha_limite_inscripcion"],
    }
    estado = estado_calendario(fecha_verificacion, *periodo.values())
    anual = {
        **base_actividad(),
        **periodo,
        "url_fuente": programa["fuente_programa"],
        "url_tramite": programa["url_tramite"],
        "fecha_verificacion": fecha_verificacion,
        "estado_inscripcion": estado,
        "precio_euros": 0,
        "requisitos": programa["requisitos"],
        "observaciones": "Oferta del programa anual. No constan horarios concretos, accesibilidad ni plazas disponibles para esta sede en la fuente consultada.",
    }
    catalogo = []
    tipos = set()
    for actividad in programa["actividades"]:
        tipo = actividad["tipo_id"]
        if tipo in tipos:
            raise ValueError(f"Tipo de actividad duplicado: {tipo}")
        tipos.add(tipo)
        identificadores = actividad["centros"] + actividad.get("otras_sedes", [])
        if len(identificadores) != len(set(identificadores)):
            raise ValueError(f"Sede duplicada en {tipo}")
        for identificador in identificadores:
            sufijo = f"{identificador:02d}" if isinstance(identificador, int) else identificador
            catalogo.append({
                **anual,
                **sede(identificador, centros, programa),
                "id": f"cmapm_{tipo}_{sufijo}",
                "actividad_tipo_id": tipo,
                "nombre": actividad["nombre"],
                "categoria": actividad["categoria"],
                "tipo_oferta": actividad["grupo"],
                "descripcion": "",  # El programa no publica una descripción individual del taller.
            })

    centros_visitas = []
    for visita in programa["visitas"]:
        for fecha, identificador in visita["sesiones"]:
            date.fromisoformat(fecha)
            if isinstance(identificador, int):
                centros_visitas.append(identificador)
            sufijo = f"{identificador:02d}" if isinstance(identificador, int) else identificador
            catalogo.append({
                **anual,
                **sede(identificador, centros, programa),
                "id": f"cmapm_{visita['tipo_id']}_{sufijo}_{fecha}",
                "actividad_tipo_id": visita["tipo_id"],
                "nombre": f"Visita cultural a {visita['destino']}",
                "categoria": "Excursiones y cultura",
                "descripcion": visita["descripcion"],
                "tipo_oferta": "visita_cultural",
                "destino_actividad": visita["destino"],
                "fecha_inicio": fecha,
                "fecha_fin": fecha,
                "requisitos": programa["requisitos"] + ["En inscripciones en pareja, el acompañante debe ser mayor de 55 años y estar empadronado en València"],
                "observaciones": "Fecha y centro asociado publicados en el programa. No se presupone punto de salida, hora ni plazas disponibles. El plazo anual está separado de la fecha de visita.",
            })
    if Counter(centros_visitas) != Counter(centros.keys()):
        raise ValueError("Las visitas culturales no cubren exactamente una vez los 51 CMAPM.")

    for convocatoria in convocatorias:
        comprobar_url(convocatoria["url_fuente"])
        comprobar_url(convocatoria["url_tramite"])
        esperado = estado_calendario(
            convocatoria["fecha_verificacion"],
            convocatoria["fecha_apertura_inscripcion"],
            convocatoria["fecha_limite_inscripcion"],
        )
        if convocatoria["estado_inscripcion"] != esperado:
            # Solo se admite estado abierto cuando el calendario permite la solicitud
            # y existe evidencia adicional de apertura registrada por el equipo.
            if not (esperado == "desconocida" and convocatoria["estado_inscripcion"] == "abierta"
                    and convocatoria.get("apertura_confirmada") is True
                    and isinstance(convocatoria.get("evidencia_apertura"), str)
                    and convocatoria["evidencia_apertura"].strip()):
                raise ValueError(f"Estado de inscripción incoherente: {convocatoria['id']}")
        registro = {k: v for k, v in convocatoria.items() if k not in {"apertura_confirmada", "evidencia_apertura"}}
        catalogo.append({
            **base_actividad(),
            "centro_id": None,
            "centro_nombre": None,
            "codigo_postal": None,
            "sede_tipo": "evento_municipal",
            "tipo_oferta": "convocatoria_sociocultural",
            **registro,
        })

    schema = leer_json("schema_actividad.json")
    ids = set()
    requeridos, campos = set(schema["required"]), set(schema["properties"])
    for registro in catalogo:
        if registro["id"] in ids:
            raise ValueError(f"ID duplicado: {registro['id']}")
        ids.add(registro["id"])
        if not requeridos <= registro.keys() or not registro.keys() <= campos:
            raise ValueError(f"Registro incompatible con el esquema: {registro['id']}")
        comprobar_url(registro["url_fuente"])
        comprobar_url(registro["url_tramite"])
    return catalogo


def main():
    catalogo = construir()
    salida = BASE / "catalogo_cmapm.json"
    salida.write_text(json.dumps(catalogo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    resumen = {
        "registros": len(catalogo),
        "tipos": len({a["actividad_tipo_id"] for a in catalogo}),
        "por_clase": dict(Counter(a["tipo_oferta"] for a in catalogo)),
        "por_estado": dict(Counter(a["estado_inscripcion"] for a in catalogo)),
        "por_sede": dict(Counter(a["sede_tipo"] for a in catalogo)),
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
