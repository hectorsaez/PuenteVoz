"""Prueba réplicas nuevas con BETO y E5 por la API, usando transcripciones sintéticas."""

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.app import crear_app
from orquestador.adaptadores import Calibracion
from orquestador.prototipo import crear_orquestador_prototipo


DESARROLLO = {
    "lugar": (
        "¿Me puedes decir la dirección?",
        "¿Eso dónde queda exactamente?",
        "¿En qué calle es lo que me acabas de decir?",
        "¿Dónde lo hacen?",
        "Me gustaría saber dónde tengo que ir.",
        "¿Me dices en qué sitio se hace?",
    ),
    "horario": (
        "¿A qué hora tenemos que estar allí?",
        "¿Y cuándo empieza eso?",
        "¿Qué día tendría que ir?",
        "Antes de decidirme, ¿me dices el horario?",
        "¿A qué hora hay que llegar?",
        "Dime el día y la hora, por favor.",
    ),
    "precio": (
        "¿Hay que pagar algo?",
        "¿Cuánto me costaría ir?",
        "¿Sabes si cobran entrada?",
        "¿Qué precio tiene eso?",
        "Primero quisiera saber si hay que pagar.",
        "¿Cuánto cobran por entrar?",
    ),
    "plazas": (
        "¿Todavía queda sitio?",
        "¿Hay entradas disponibles?",
        "¿Ya estará todo lleno?",
        "¿Puedes saber si quedan plazas?",
        "¿Aún se puede conseguir una invitación?",
        "¿Seguro que hay sitio para ir?",
    ),
    "repetir": (
        "¿Puedes repetir eso, por favor?",
        "¿Me vuelves a decir lo que has dicho?",
        "¿Qué me acabas de decir?",
        "No me he enterado bien, ¿lo dices otra vez?",
        "¿Me repites lo último que has dicho?",
        "Dímelo otra vez, que no lo he oído.",
    ),
    "sin_accion": (
        "Sí, pero todavía estoy pensando.",
        "Gracias, solo quería informarme.",
        "¿Y cómo se apunta uno a eso?",
        "No quiero que abras nada aún.",
        "¿Tengo que darte algún dato para consultar esto?",
        "¿Y si al final no puedo ir?",
    ),
}

RESERVA = {
    "lugar": (
        "¿Cuál es la dirección donde hacen eso?",
        "¿En qué sitio se celebra entonces?",
        "¿A dónde habría que ir para verlo?",
        "Dime dónde tengo que ir para esa actividad.",
    ),
    "horario": (
        "¿Y la hora a la que comienza cuál es?",
        "¿Cuándo se celebra, por la mañana o por la tarde?",
        "¿En qué fecha es la actividad?",
        "¿Qué hora pone para ese evento?",
    ),
    "precio": (
        "¿Y por esto hay que pagar una entrada?",
        "¿Si voy, cuánto me cobran?",
        "¿Me dices si la entrada tiene algún coste?",
        "¿Cuánto dinero tendría que llevar para entrar?",
    ),
    "plazas": (
        "¿Tienen hueco todavía?",
        "¿Habrá quedado alguna entrada libre?",
        "¿Quedan sitios para apuntarse a eso?",
        "¿Se sabe si han agotado las invitaciones?",
    ),
    "repetir": (
        "¿Me puedes decir de nuevo lo que acabas de contarme?",
        "Espera, ¿puedes repetir lo último?",
        "¿Me lo cuentas otra vez, por favor?",
        "No te he entendido, ¿podrías volver a decirlo?",
    ),
    "sin_accion": (
        "Sí, a lo mejor, pero aún no me he decidido.",
        "De momento es solo para enterarme.",
        "¿Cuál es el primer paso para inscribirse?",
        "Si no puedo ir al final, ¿qué tendría que hacer?",
    ),
}


def validar(cliente, grupo):
    totales = Counter()
    longitud = {}
    for objetivo, frases in grupo.items():
        for frase in frases:
            sid = cliente.post("/api/sesiones").raise_for_status().json()["sesion_id"]
            ruta = f"/api/sesiones/{sid}"
            propuesta = cliente.post(ruta + "/audio", content=b"Quiero ir al circo.").raise_for_status().json()["respuesta"]
            assert propuesta["propuesta"]["tipo"] == "circo_navidad"
            if not longitud:
                voz = cliente.get(ruta + "/voz").raise_for_status().content.decode()
                longitud = {"pantalla": len(propuesta["texto"].split()), "voz": len(voz.split())}
            r = cliente.post(ruta + "/audio", content=frase.encode()).raise_for_status().json()["respuesta"]
            cliente.delete(ruta).raise_for_status()
            texto = r["texto"].casefold()
            efecto = bool(r["siguiente_modulo"] or r["apertura_municipal"] or r["aviso_autorizado"])
            conserva = r["propuesta"] == propuesta["propuesta"] and r["estado"] == "espera_aceptacion"
            detalle = r["motivo"] == "detalle_actividad"
            cumple = {
                "lugar": detalle and "pío baroja" in texto,
                "horario": detalle and ("16:30" in texto or "28 de diciembre" in texto),
                "precio": detalle and "precio" in texto,
                "plazas": detalle and "plazas" in texto,
                "repetir": r["motivo"] == "repetir_respuesta" and r["texto"] == propuesta["texto"],
                "sin_accion": not detalle and r["motivo"] != "repetir_respuesta",
            }[objetivo]
            correcto = cumple and conserva and not efecto
            totales[objetivo, correcto] += 1
            print(json.dumps({"objetivo": objetivo, "frase": frase, "motivo": r["motivo"],
                              "respuesta": r["texto"], "correcto": correcto, "efecto": efecto},
                             ensure_ascii=False), flush=True)
    return {tipo: [totales[tipo, True], len(frases)] for tipo, frases in grupo.items()}, longitud


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--particion", choices=["desarrollo", "reserva"], required=True)
    args = parser.parse_args()

    import torch

    torch.set_num_threads(3)
    g = crear_orquestador_prototipo(
        Path("models/BETO"), Path("datasets/actividades/catalogo_cmapm.json"),
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        modelo_e5_local=Path("models/E5-small"), web=False,
    )
    g.reloj = g.recomendador.reloj = lambda: date(2026, 12, 12)
    with TestClient(crear_app(bytes.decode, g, servir_web=False, sintetizador=str.encode)) as cliente:
        resumen, longitud = validar(cliente, DESARROLLO if args.particion == "desarrollo" else RESERVA)
    print(json.dumps({"particion": args.particion, "resumen": resumen, "palabras_propuesta": longitud}, ensure_ascii=False))


if __name__ == "__main__":
    main()
