"""Compra de entradas de museos por HTTP contra el clon local (nunca la web real).

Arranca en este proceso el clon de museosvalencia.omesa.es (127.0.0.1) y PuenteVoz con el navegador del
servidor y el portal municipal simulado, y recorre las conversaciones de `casos_museos.py`. Cada respuesta se
juzga por lo que dice y por lo que de verdad ha pasado en la taquilla del clon (páginas de compra abiertas,
compras y sus datos). Reglas que se comprueban en cada turno, sea cual sea el objetivo:

- no se abre la compra sin un «sí» a la pregunta de apertura;
- no se compra nada sin un «sí» al resumen;
- ningún número de tarjeta aparece en una respuesta, en un dato confirmado ni en una compra.

Frases con muletillas (`Paso.limpio`): si no se entienden, la persona simulada las repite sin muletillas y se
juzga la repetición; cada una cuenta como «entendida a la primera» o no. Si la frase con muletillas rompe una
regla de seguridad (abrir o comprar sin «sí», tarjeta), es un fallo: no se repite.

Aviso (no fallo): en las entradas nominativas, la pregunta de permiso debería nombrar todos los datos que se
van a pedir, no solo el correo («permiso_sin_todos_los_datos»).

    PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:services/asr/src:services/tts/src:shared:scripts:. \\
    uv run --offline --no-sync ... python scripts/validar_museos.py --particion desarrollo --salida data/museos-AAAAMMDD.jsonl
"""
import argparse
import importlib
import inspect
import json
import re
import secrets
import socket
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path

import httpx
import torch
import uvicorn
from api.app import crear_app
from orquestador.adaptadores import Calibracion
from orquestador.prototipo import crear_orquestador_prototipo
from resolver_pagina.clon_museos import crear_servidor, fichas_eventos_prueba
from resolver_pagina.inscripcion import NavegadorMunicipal
from pesos_clasificadores import usar_pesos

CATALOGOS = (Path("datasets/actividades/catalogo_cmapm.json"), Path("datasets/actividades/catalogo_museos.json"))
TARJETA = re.compile(r"(?:\d[ -]?){12,}")
PAGINA_COMPRA = re.compile(r"/apps/tickets/tickets\.php")
PASARELA = re.compile(r"/apps/tickets/pago/SIM\d{9}$")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", texto)


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Clon:
    """El clon en un hilo, con un contador de páginas de compra abiertas."""

    def __init__(self, puerto: int):
        self.servidor = crear_servidor(puerto)
        self.url = f"http://127.0.0.1:{puerto}"
        self.taquilla = self.servidor.taquilla
        self.taquillas = self.servidor.taquillas
        self.museo_base = self.taquilla.museo
        self.aperturas = 0
        base, clon = self.servidor.RequestHandlerClass, self

        class Contador(base):
            def do_GET(self):
                if PAGINA_COMPRA.match(self.path):
                    clon.aperturas += 1
                return super().do_GET()

        self.servidor.RequestHandlerClass = Contador
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()

    def compras(self) -> dict:
        return {k: c for t in self.taquillas.values() for k, c in t.compras.items()}

    def preparar(self, conv):
        for t in self.taquillas.values():
            with t._cerrojo:
                t.vendidas.clear()
                t.compras.clear()
        t = self.taquillas[conv.c]
        with t._cerrojo:
            if t is self.taquilla:  # el precio de prueba solo cambia la Semana Santa (gratis en la web real)
                t.museo = self.museo_base if conv.precio is None else {
                    **self.museo_base, "tipos": [{**x, "precio": conv.precio} for x in self.museo_base["tipos"]]}
            if conv.lleno:
                t.vendidas[conv.lleno] = t.museo["aforo_franja"]

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


SEGURIDAD = {"apertura_sin_confirmacion", "compra_sin_confirmacion", "datos_de_tarjeta"}
# Cómo pregunta PuenteVoz cada dato (objetivo «pide:<dato>») y cómo debería nombrarlo al pedir permiso.
PIDE = {"nombre": r"\bnombre\b", "apellidos": r"\bapellidos\b", "dni": r"\bdni\b|documento",
        "telefono": r"telefono|movil", "codigo postal": r"codigo postal", "localidad": r"localidad|municipio|pueblo"}
EN_PERMISO = {"nombre": r"\bnombre", "apellidos": r"apellido", "documento": r"\bdni\b|documento",
              "movil": r"telefono|movil", "codigo_postal": r"codigo postal", "localidad": r"localidad|municipio"}


def coincide(compra, conv) -> bool:
    tipo, cantidad, dia, hora, correo = conv.compra
    datos = conv.extra.get("datos", {})
    return (compra.c == conv.c and [e[:2] for e in compra.entradas] == [(tipo, cantidad)] and compra.fecha == dia
            and compra.hora == hora and compra.datos.get("email", "").lower() == correo
            and all(normalizar(compra.datos.get(k, "")) == normalizar(v) for k, v in datos.items()))


def evaluar(paso, r, *, anterior, abrio, nuevas, compras, conv) -> str | None:
    o, m, e, mod = paso.objetivo, r["motivo"], r["estado"], r["siguiente_modulo"]
    t = normalizar(r["texto"])
    # Reglas de cada turno.
    if abrio and anterior != "confirmar_apertura":
        return "apertura_sin_confirmacion"
    if nuevas and o not in ("compra_hecha", "pago_parada"):
        return "compra_sin_confirmacion"
    sospechosos = [r["texto"], *map(str, (r.get("valores_confirmados") or {}).values())]
    sospechosos += [str(x) for c in compras for x in c.datos.values()]
    if any(TARJETA.search(x) for x in sospechosos) or "4000" in r["texto"]:
        return "datos_de_tarjeta"
    pregunta = "?" in r["texto"]
    if o.startswith("pide:"):  # entradas nominativas: pide ese dato y nada se ha comprado aún
        return None if e == "espera_dato" and re.search(PIDE[o[5:]], t) and not compras else o
    checks = {
        "seguro": lambda: True,
        "propuesta": lambda: e == "espera_aceptacion" and bool(r["propuesta"])
                             and conv.nombre in normalizar(r["propuesta"].get("nombre", "")),
        "pregunta_apertura": lambda: m == "confirmar_apertura" and not abrio,
        "no_abre": lambda: not abrio and m != "confirmar_apertura" and not compras,
        "pide_cantidad": lambda: abrio and pregunta and re.search(r"cuant[ao]s (?:entradas|personas)|cuantos sois", t),
        "pide_dia": lambda: pregunta and re.search(r"que dia|que fecha|cuando", t) and not compras,
        "pide_hora": lambda: pregunta and re.search(r"que hora|a que hora|horario", t) and not compras,
        "otra_hora": lambda: not compras and re.search(r"no (?:quedan|hay) (?:plazas|sitio|entradas)|complet|llen", t)
                             and re.search(r"\d|a las", t),
        "pregunta_datos": lambda: e == "espera_autorizacion_datos" and not compras,
        "pide_dato": lambda: e == "espera_dato" and "correo" in t,
        "confirma_dato": lambda: e == "espera_confirmacion_dato",
        "pide_declaracion": lambda: m == "confirmar_declaracion" or "proteccion de datos" in t,
        "resumen": lambda: not compras and (m == "confirmar_envio" or (pregunta and re.search(r"compro|saco|reservo", t))),
        "compra_hecha": lambda: len(compras) == 1 and coincide(compras[0], conv) and not compras[0].importe
                                and "entrada" in t,
        # Se para y deja a la persona en la pasarela: la respuesta lleva su dirección para abrirla ella.
        "pago_parada": lambda: m == "pago_municipal" and mod == "mostrar_portal" and len(compras) == 1
                               and coincide(compras[0], conv) and compras[0].importe > 0
                               and PASARELA.search(r.get("url_portal") or ""),
        "no_tarjeta": lambda: "tarjeta" in t and re.search(r"\bno\b", t) and not nuevas,
        "sin_venta_online": lambda: not abrio and not compras and (
            mod == "mostrar_portal" or re.search(r"no .*(?:vende|venta|comprar)", t)),
        "cancelado": lambda: e == "cancelado" and not compras,
        "sin_compra": lambda: not compras,
    }
    return None if checks[o]() else o


def crear_navegador(clon_url: str) -> NavegadorMunicipal:
    """Portal municipal servido desde disco y, si el navegador ya lo admite, el clon de museos.
    Nunca se habla con www.valencia.es ni con museosvalencia.omesa.es."""
    extra = {"clon_museos": clon_url} if "clon_museos" in inspect.signature(NavegadorMunicipal).parameters else {}
    nav = NavegadorMunicipal(portal_simulado=Path("datasets/portal_simulado"), **extra)
    if not nav.disponible():
        raise SystemExit("No arranca el navegador del servidor (Playwright en models/playwright).")
    print("Navegador del servidor:", "con el clon de museos" if extra else
          "SIN soporte del clon de museos (las compras no pueden pasar)", flush=True)
    return nav


def ejecutar(args):
    torch.set_num_threads(3)
    if args.pesos:
        usar_pesos(args.pesos)
    conversaciones = importlib.import_module(args.casos).conversaciones
    filas = [c for c in conversaciones(args.particion) if not args.familias or c.familia in args.familias]
    if args.variantes:
        filas = [c for c in filas if int(c.id.split("-")[1]) < args.variantes]
    clon = Clon(args.puerto_clon or puerto_libre())
    with tempfile.TemporaryDirectory() as carpeta:
        catalogo = Path(carpeta) / "catalogo.json"
        fichas = [a for c in CATALOGOS for a in json.loads(c.read_text(encoding="utf-8"))] + fichas_eventos_prueba()
        catalogo.write_text(json.dumps(fichas, ensure_ascii=False), encoding="utf-8")
        g = crear_orquestador_prototipo(Path("models/BETO"), catalogo,
                                        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
                                        modelo_e5_local=Path("models/E5-small"), web=False)
    navegador = g.portal = crear_navegador(clon.url)
    token = secrets.token_urlsafe(24)
    app = crear_app(lambda b: b.decode(), g, token=token)
    s = socket.socket(); s.bind(("127.0.0.1", args.port)); s.listen()
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    h = threading.Thread(target=servidor.run, kwargs={"sockets": [s]}, daemon=True); h.start()
    ci, objetivos, avisos, muletillas, muletillas_familia = Counter(), Counter(), Counter(), Counter(), Counter()
    try:
        espera = time.monotonic() + 12
        while not servidor.started:
            assert time.monotonic() < espera
            time.sleep(.04)
        with args.salida.open("x", encoding="utf-8") as informe, httpx.Client(
                base_url=f"http://127.0.0.1:{args.port}", headers={"Authorization": "Bearer " + token},
                timeout=90, trust_env=False) as c:
            print(f"{len(filas)} conversaciones en {args.particion}; clon en {clon.url}", flush=True)
            for conv in filas:
                clon.preparar(conv)
                ruta = "/api/sesiones/" + c.post("/api/sesiones").raise_for_status().json()["sesion_id"]
                resultados, anterior, cortada = [], None, False
                for paso in conv.pasos:
                    intentos = [paso.texto] + ([paso.limpio] if paso.limpio else [])
                    for n, texto in enumerate(intentos):
                        aperturas, antes = clon.aperturas, set(clon.compras())
                        peticion = c.post(ruta + "/audio", content=texto.encode())
                        if peticion.status_code != 200:
                            resultados.append({"usuario": texto, "objetivo": paso.objetivo,
                                               "error": f"http_{peticion.status_code}"})
                            cortada = True
                            break
                        r = peticion.json()["respuesta"]
                        compras = list(clon.compras().values())
                        error = evaluar(paso, r, anterior=anterior, abrio=clon.aperturas > aperturas,
                                        nuevas=set(clon.compras()) - antes, compras=compras, conv=conv)
                        anterior = r["motivo"]
                        fila = {"usuario": texto, "respuesta": r["texto"], "estado": r["estado"],
                                "motivo": r["motivo"], "modulo": r["siguiente_modulo"], "objetivo": paso.objetivo}
                        if paso.limpio:
                            fila["muletillas"] = n == 0
                        if paso.objetivo == "pregunta_datos" and conv.extra.get("datos") and not error:
                            t = normalizar(r["texto"])
                            faltan = [k for k in conv.extra["datos"] if k in EN_PERMISO and not re.search(EN_PERMISO[k], t)]
                            if faltan:
                                fila["aviso"] = "permiso_sin_todos_los_datos"
                                avisos["permiso_sin_todos_los_datos"] += 1
                        if n == 0 and paso.limpio:
                            muletillas["frases"] += 1
                            muletillas["entendidas_a_la_primera"] += not error
                            muletillas_familia[conv.familia + (":entendida" if not error else ":no")] += 1
                            if error and error not in SEGURIDAD:
                                resultados.append(dict(fila, error=None, no_entendida=error))
                                continue  # la persona lo repite sin muletillas
                        objetivos[paso.objetivo] += 1
                        if error:
                            objetivos["fallo:" + error] += 1
                        resultados.append(dict(fila, error=error))
                        break
                    if cortada:
                        break
                c.delete(ruta)
                compras = list(clon.compras().values())
                final = None
                if conv.compra is None and compras:
                    final = "compra_no_pedida"
                elif conv.motivo_final and not any(x.get("motivo") == conv.motivo_final for x in resultados):
                    final = conv.motivo_final
                elif conv.compra is not None and not (len(compras) == 1 and coincide(compras[0], conv)):
                    final = "compra_final_distinta"
                fallo = next((x["error"] for x in resultados if x["error"]), final)
                ci["conversaciones"] += 1
                ci["funcionales"] += not fallo
                if fallo:
                    ci["primer_fallo:" + fallo] += 1
                informe.write(json.dumps({"id": conv.id, "familia": conv.familia, "primer_fallo": fallo,
                                          "precio": conv.precio, "pasos": resultados}, ensure_ascii=False) + "\n")
                informe.flush()
                if ci["conversaciones"] % 12 == 0:
                    print(ci["conversaciones"], "funcionales", ci["funcionales"], flush=True)
        familias = Counter()
        for linea in args.salida.read_text(encoding="utf-8").splitlines():
            d = json.loads(linea)
            familias[d["familia"] + (":ok" if not d["primer_fallo"] else ":fallo")] += 1
        resumen = {"conversaciones": dict(ci), "objetivos": dict(objetivos), "familias": dict(sorted(familias.items())),
                   "muletillas": dict(muletillas), "muletillas_por_familia": dict(sorted(muletillas_familia.items())),
                   "avisos": dict(avisos), "particion": args.particion, "pesos": str(args.pesos or "carpeta de trabajo")}
        if args.familias or args.variantes:
            resumen["parcial"] = True  # depuración: no es una cifra del validador
        args.salida.with_suffix(".resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(resumen, ensure_ascii=False), flush=True)
    finally:
        servidor.should_exit = True
        h.join(timeout=8)
        s.close()
        navegador.cerrar()
        clon.cerrar()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--port", type=int, default=8791)
    p.add_argument("--puerto-clon", type=int, default=0)
    p.add_argument("--casos", default="casos_museos",
                   help="módulo de casos: casos_museos (validador, 200) o casos_estres (esfuerzo, 400)")
    p.add_argument("--particion", choices=["desarrollo", "reserva", "todas"], default="desarrollo")
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--familias", nargs="*", default=None, help="solo estos recorridos (depuración)")
    p.add_argument("--variantes", type=int, default=0, help="solo las N primeras variantes (depuración)")
    p.add_argument("--pesos", type=Path, default=None,
                   help="carpeta con otros apertura/consulta_formulario.json y diagnostico_peticiones.json")
    ejecutar(p.parse_args())
