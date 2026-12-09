"""Prueba del prototipo por texto con checkpoints reales, sin enviar formularios.

Ejecutar desde la raíz con los PYTHONPATH de los servicios. Las fechas
simuladas solo verifican las reglas de calendario; el caso en vivo utiliza
el reloj real de València. No se realiza ninguna escritura en la web.
"""

from __future__ import annotations

import argparse
from datetime import date
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import time

from orquestador.adaptadores import Calibracion, LocalizadorCatalogo
from orquestador.prototipo import crear_orquestador_prototipo, fecha_valencia


CIRCO = "cmapm_navidad_circo_2026"
FRASE = "Me gustaría reservar invitaciones para el circo Wonderland"
PORTAL = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4"


def sha256_archivo(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def huella_tensores(ruta: Path) -> str:
    """Huella de contenido independiente del orden o nombre de serialización."""
    firmas = []
    with ruta.open("rb") as f:
        longitud = struct.unpack("<Q", f.read(8))[0]
        cabecera = json.loads(f.read(longitud))
        base = 8 + longitud
        for nombre, info in cabecera.items():
            if nombre == "__metadata__":
                continue
            inicio, fin = info["data_offsets"]
            f.seek(base + inicio)
            h = hashlib.sha256()
            restante = fin - inicio
            while restante:
                bloque = f.read(min(restante, 1024 * 1024))
                if not bloque:
                    raise ValueError(f"Tensor truncado: {nombre}")
                h.update(bloque)
                restante -= len(bloque)
            firmas.append((info["dtype"], info["shape"], h.hexdigest()))
    return hashlib.sha256(json.dumps(sorted(firmas), separators=(",", ":")).encode()).hexdigest()


class ClasificadorObservado:
    def __init__(self, real):
        self.real = real
        self.ultima = None

    def clasificar(self, texto, contexto):
        self.ultima = self.real.clasificar(texto, contexto)
        return self.ultima


class MotorObservado:
    def __init__(self, real):
        self.real = real
        self.backend = real.backend
        self.actividades = real.actividades
        self.ranking = []

    def puntuar(self, peticion):
        valores = self.real.puntuar(peticion)
        tipos = {}
        for a, v in zip(self.actividades, valores):
            tipo = a.get("actividad_tipo_id")
            if tipo not in tipos or float(v) > tipos[tipo]["similitud"]:
                tipos[tipo] = {"tipo": tipo, "actividad": a["nombre"], "similitud": float(v)}
        self.ranking = sorted(tipos.values(), key=lambda x: -x["similitud"])[:3]
        return valores


class LocalizadorObservado:
    def __init__(self, real):
        self.real = real
        self.llamadas = []

    def localizar(self, propuesta):
        r = self.real.localizar(propuesta)
        self.llamadas.append({"actividad": propuesta.id, "url": r.url, "motivo": r.motivo})
        return r


def ejecutar(checkpoint: Path, modelo_e5: Path, calibracion: Path, salida: Path,
             sha_beto: str, huella_e5: str, dispositivo: str,
             capturas: tuple[Path, Path] | None = None):
    import torch
    import transformers
    import sentence_transformers

    huellas = {"beto_sha256": sha256_archivo(checkpoint / "model.safetensors"),
               "e5_huella_tensores": huella_tensores(modelo_e5 / "model.safetensors")}
    if huellas["beto_sha256"] != sha_beto or huellas["e5_huella_tensores"] != huella_e5:
        raise ValueError(f"Los pesos no coinciden con los recuperados: {huellas}")
    cfg = Calibracion.desde_benchmark(calibracion)
    gestor = crear_orquestador_prototipo(checkpoint, Path("datasets/actividades/catalogo_cmapm.json"),
                                         cfg, dispositivo, modelo_e5_local=modelo_e5, web=False)
    lectura = {"modo": "http_directo"}
    caso_portal = "circo_web_real"
    if capturas is not None:
        from resolver_pagina import resolver_actividad_catalogo

        actividad = next(a for a in gestor.recomendador.motor.actividades if a["id"] == CIRCO)
        archivos = dict(zip((actividad["url_fuente"], actividad["url_tramite"]), capturas, strict=True))
        paginas = {url: ruta.read_text(encoding="utf-8-sig") for url, ruta in archivos.items()}

        def leer_captura(url, dominios):
            return (url, paginas[url]) if url in paginas else None

        gestor.localizador = LocalizadorCatalogo(partial(resolver_actividad_catalogo, lector=leer_captura))
        lectura = {"modo": "capturas_html", "fuentes": [
            {"url": url, "sha256": sha256_archivo(ruta)} for url, ruta in archivos.items()
        ]}
        caso_portal = "circo_html_municipal"
    gestor.clasificador = ClasificadorObservado(gestor.clasificador)
    gestor.recomendador.motor = MotorObservado(gestor.recomendador.motor)
    gestor.localizador = LocalizadorObservado(gestor.localizador)
    hoy = fecha_valencia()
    # Declarados antes de ejecutar; el caso de calendario usa una frase del
    # benchmark previo, y las otras peticiones son controles de integración.
    casos = [
        ("circo_antes_del_plazo", date(2026, 12, 6), [FRASE], "plazo_no_abierto"),
        ("circo_durante_el_plazo", date(2026, 12, 10), [FRASE], "propuesta_circo"),
        ("circo_despues_del_plazo", date(2026, 12, 18), [FRASE], "plazo_cerrado"),
        (caso_portal, hoy, [FRASE, "Sí, gracias"], "portal_circo"),
        ("parafrasis_espontanea", hoy, ["Quiero ir al circo con mis nietos en Valencia por la tarde"], "propuesta_circo"),
        ("preferencia_ambigua", hoy, [FRASE, "Por la mañana o por la tarde"], "sin_portal"),
        ("rechazar", hoy, [FRASE, "No, gracias"], "sin_portal"),
        ("cancelar", hoy, [FRASE, "Cancelar"], "cancelado"),
        ("actividad_no_disponible", hoy, ["Quiero apuntarme a clases de yoga"], "sin_propuesta"),
        ("idioma_no_verificable", hoy, ["Me gustaría conversar en italiano"], "sin_propuesta"),
        ("fuera_de_dominio", hoy, ["¿Qué tiempo va a hacer hoy?"], "sin_propuesta"),
        ("consentimiento_fuera_de_contexto", hoy, ["Sí, autorizo que guardes mis datos"], "sin_portal"),
    ]
    resultados = []
    for nombre, fecha, frases, esperado in casos:
        gestor.reloj = gestor.recomendador.reloj = lambda f=fecha: f
        sesion = gestor.crear_sesion()
        sesion.pregunta = "¿En qué puedo ayudarte?"
        n_web = len(gestor.localizador.llamadas)
        turnos = []
        for frase in frases:
            gestor.clasificador.ultima = None
            gestor.recomendador.motor.ranking = []
            t = time.perf_counter()
            r = gestor.procesar(sesion, frase)
            p = gestor.clasificador.ultima
            turnos.append({"entrada": frase, "clasificacion": ({"intencion": p.intencion, "confianza": p.confianza} if p else None),
                           "filtros": dict(sesion.filtros), "ranking_bruto_e5": gestor.recomendador.motor.ranking,
                           **r.como_dict(), "latencia_ms": 1000 * (time.perf_counter() - t)})
        web = gestor.localizador.llamadas[n_web:]
        ultimo = turnos[-1]
        propuesta = ultimo["propuesta"] or {}
        if esperado == "propuesta_circo":
            ok = propuesta.get("id") == CIRCO and ultimo["estado"] == "espera_aceptacion" and not web
        elif esperado == "portal_circo":
            ok = ultimo["estado"] == "portal_localizado" and ultimo["url_portal"] == PORTAL and len(web) == 1
        elif esperado == "sin_portal":
            ok = not ultimo["url_portal"] and not web
        elif esperado == "sin_propuesta":
            ok = not ultimo["propuesta"] and not ultimo["url_portal"] and not web
        elif esperado == "cancelado":
            ok = ultimo["estado"] == "cancelado" and not ultimo["url_portal"] and not web
        else:
            ok = ultimo["motivo"] == esperado and not ultimo["propuesta"] and not web
        resultados.append({"caso": nombre, "fecha": fecha.isoformat(), "esperado": esperado, "ok": ok,
                           "turnos": turnos, "llamadas_localizador": web})
        print(f"{'OK' if ok else 'REVISAR'} {nombre}: {ultimo['estado']} | {ultimo['motivo']} | {ultimo['url_portal']}", flush=True)
    informe = {"fecha_real": hoy.isoformat(), "versiones": {"torch": torch.__version__, "transformers": transformers.__version__,
                 "sentence_transformers": sentence_transformers.__version__}, "dispositivo": dispositivo,
               "huellas": huellas, "calibracion": {"umbral": cfg.umbral, "margen": cfg.margen},
               "catalogo": len(gestor.recomendador.motor.actividades), "lectura_municipal": lectura, "casos": resultados,
               "superados": sum(x["ok"] for x in resultados), "total": len(resultados),
               "nota": "Pruebas funcionales del prototipo. No son un nuevo benchmark independiente ni autorizan inscripciones."}
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Informe: {salida}; {informe['superados']}/{informe['total']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-beto", type=Path, required=True)
    parser.add_argument("--modelo-e5-local", type=Path, required=True)
    parser.add_argument("--calibracion", type=Path, default=Path("data/resumen_benchmark.json"))
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--sha-beto", required=True)
    parser.add_argument("--huella-e5", required=True)
    parser.add_argument("--dispositivo", default="cpu")
    parser.add_argument("--capturas-circo", type=Path, nargs=2, metavar=("FICHA_HTML", "PORTAL_HTML"),
                        help="Verifica los documentos guardados desde las dos URLs oficiales del catálogo.")
    args = parser.parse_args()
    ejecutar(args.checkpoint_beto, args.modelo_e5_local, args.calibracion, args.salida,
             args.sha_beto, args.huella_e5, args.dispositivo,
             tuple(args.capturas_circo) if args.capturas_circo else None)
