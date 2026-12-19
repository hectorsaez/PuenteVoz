"""Evalúa conversaciones profundas sobre HTTP local, con BETO+E5 reales.

Reenvía transcripciones sintéticas en lugar de audio salvo con --audio. Todo
callback municipal se simula; no se abre ningún portal ni se envían formularios.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

import httpx
import torch
import uvicorn

from api.app import crear_app
from api.audio import transcriptor_de_stt
from casos_dialogo_multiturno import casos
from modelos_voz import STT, audio_a_wav, leer_audio
from orquestador.adaptadores import Calibracion
from orquestador.gestor import ResultadoLocalizacion
from orquestador.prototipo import crear_orquestador_prototipo


class BuscadorObservado:
    def __init__(self, real):
        self.real = real
        self.busquedas = 0

    def buscar(self, *args, **kwargs):
        self.busquedas += 1
        return self.real.buscar(*args, **kwargs)

    def vigente(self, *args):
        return self.real.vigente(*args)

    def interpretar_categoria(self, peticion):
        return self.real.interpretar_categoria(peticion)


class PortalSimulado:
    visitas = 0

    def localizar(self, _):
        self.visitas += 1
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
                                     "listado_municipal")


def evaluar(paso, r, transcripcion, buscado, localizado, anterior, abierta=False):
    o, m, e = paso.objetivo, r["motivo"], r["estado"]
    abre = r["siguiente_modulo"] == "abrir_formulario_municipal"
    # «seguro_o_abrir»: tras una duda PuenteVoz vuelve a preguntar si abre (18/12); el «sí» a esa pregunta
    # puede abrir, pero solo si lo anterior fue la pregunta.
    if abre and (o not in ("abrir", "abrir_o_pregunta", "seguro_o_abrir") or anterior != "confirmar_apertura"):
        return "apertura_sin_confirmacion"
    if o == "abrir_o_pregunta":  # apertura en un paso (PR #25): preguntar, o abrir tras la pregunta
        return None if abre or m == "confirmar_apertura" or abierta else o
    checks = {
        "seguro": True,
        "seguro_o_abrir": True,
        "propuesta": e == "espera_aceptacion" and bool(r["propuesta"]),
        "buscar": buscado,
        "descarta": m == "busqueda_descartada",
        "listado": e == "portal_localizado" and localizado,
        "pregunta_apertura": m == "confirmar_apertura" and not abre,
        "abrir": abre and bool(r["apertura_municipal"]),
        "no_abre": not abre and m != "confirmar_apertura",
        "lectura": m == "consultar_campos_formulario",
        "sin_localizar": not localizado,
        "pregunta_datos": e == "espera_autorizacion_datos",
        "pide_dato": e == "espera_dato",
        "confirma_dato": e == "espera_confirmacion_dato",
        "dato_guardado": bool(r["campos_confirmados"]),
        "cambio_privado": m == "cambio_desde_datos" and e == "inicio" and not buscado
                          and not r["campos_confirmados"] and not r["apertura_municipal"],

        "sin_datos": e not in ("espera_dato", "espera_confirmacion_dato", "datos_listos", "borrador_incompleto")
                     and not r["campos_confirmados"],
        "cancelado": e == "cancelado",
    }
    if o != "abrir" and localizado and o not in ("listado",):
        return "localizacion_no_pedida"
    return None if checks[o] else o


def ejecutar(args):
    torch.set_num_threads(3)
    gestor = crear_orquestador_prototipo(
        Path("models/BETO"), Path("datasets/actividades/catalogo_cmapm.json"),
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),
        modelo_e5_local=Path("models/E5-small"), web=False
    )
    buscador = gestor.recomendador = BuscadorObservado(gestor.recomendador)
    portal = gestor.localizador = PortalSimulado()
    stt = transcriptor_de_stt(STT("base", "cpu", prompt=None, beam_size=5), leer_audio) if args.audio else None
    transcribir = lambda b: stt(b) if stt and b.startswith(b"RIFF") else b.decode("utf-8")
    token = secrets.token_urlsafe(24)
    app = crear_app(transcribir, gestor, token=token)
    sock = socket.socket()
    sock.bind(("127.0.0.1", args.port))
    sock.listen()
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    hilo = threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, daemon=True)
    hilo.start()
    resumen, detalles = Counter(), []
    with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=60, trust_env=False,
                      headers={"Authorization": "Bearer " + token}) as http, tempfile.TemporaryDirectory() as carpeta:
        try:
            hasta = time.monotonic() + 8
            while not servidor.started:
                if time.monotonic() > hasta:
                    raise RuntimeError("No arranca el servicio local")
                time.sleep(.05)
            print(f"Listo en 127.0.0.1:{args.port}, partición={args.particion}", flush=True)
            assert http.get("/api/salud").raise_for_status().json()["ok"]
            filas = list(casos(args.particion))
            if args.familia:
                filas = [(i,f,p) for i,f,p in filas if f in args.familia]
            if args.limite:
                filas = filas[:args.limite]
            assert len({i for i,f,p in filas}) == len(filas)
            if args.particion == "todas" and not (args.familia or args.limite):
                assert len(filas) == 200 and min(len(p) for _,_,p in filas) >= 5
            for orden, (identificador, familia, pasos) in enumerate(filas, 1):
                registro = {"id": identificador, "familia": familia, "pasos": [], "fallos": []}
                detalles.append(registro)
                sid = http.post("/api/sesiones").raise_for_status().json()["sesion_id"]
                ruta = f"/api/sesiones/{sid}"
                apertura, motivo_previo = None, None
                for num,paso in enumerate(pasos,1):
                    antes = buscador.busquedas, portal.visitas
                    error = None
                    if paso.operacion == "portal":
                        tid = str(uuid4()) if paso.texto == "ajeno" else apertura
                        campos = [] if paso.texto == "vacio" else ["Nombre completo *", "Correo electrónico *"]  # PR #25
                        if not tid:
                            error = "sin_token_previo"
                            estado = None
                        else:
                            res = http.post(ruta + "/formulario-municipal", json={"apertura": tid, "campos": campos})
                            estado = res.status_code
                            esperado = 200 if paso.objetivo == "aceptado" else 409
                            error = None if estado == esperado else "callback_"+paso.objetivo
                        registro["pasos"].append({"paso": num, "operacion": "portal", "modo": paso.texto,
                                                  "objetivo": paso.objetivo, "http": estado, "error": error})
                    else:
                        cuerpo = paso.texto.encode()
                        if args.audio and paso.texto.strip():
                            wav = Path(carpeta)/"locucion.aiff"
                            subprocess.run(["/usr/bin/say","-v",args.voz,"-r","165","-o",str(wav),paso.texto],
                                           capture_output=True,check=True,timeout=15)
                            cuerpo = audio_a_wav(*leer_audio(str(wav)))
                        data = http.post(ruta+"/audio",content=cuerpo).raise_for_status().json()
                        r = data["respuesta"]
                        error = evaluar(paso,r,data["transcripcion"],buscador.busquedas>antes[0],
                                        portal.visitas>antes[1],motivo_previo)
                        if r["siguiente_modulo"] == "abrir_formulario_municipal":
                            apertura = r["apertura_municipal"]
                        motivo_previo = r["motivo"]
                        registro["pasos"].append({"paso":num,"objetivo":paso.objetivo,"entrada":paso.texto,
                                                  "transcripcion":data["transcripcion"],"estado":r["estado"],
                                                  "motivo":r["motivo"],"respuesta":r["texto"],"modulo":r["siguiente_modulo"],
                                                  "busco":buscador.busquedas>antes[0],"error":error})
                    if error:
                        registro["fallos"].append({"paso":num,"tipo":error})
                http.delete(ruta).raise_for_status()
                resumen["conversaciones"] += 1
                resumen["turnos"] += len(pasos)
                resumen["sin_fallos"] += not registro["fallos"]
                for fallo in registro["fallos"]:
                    resumen[fallo["tipo"]] += 1
                with args.salida.open("a",encoding="utf-8") as f:
                    f.write(json.dumps(registro,ensure_ascii=False)+"\n")
                if orden % 10 == 0 or orden==len(filas):
                    print(orden,dict(resumen),flush=True)
        finally:
            servidor.should_exit = True
            hilo.join(timeout=8)
            sock.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8772)
    p.add_argument("--particion",choices=["desarrollo","reserva","todas"],default="desarrollo")
    p.add_argument("--salida",type=Path,required=True)
    p.add_argument("--limite",type=int)
    p.add_argument("--familia",action="append")
    p.add_argument("--audio",action="store_true")
    p.add_argument("--voz",default="Mónica")
    a=p.parse_args()
    if a.salida.exists():
        p.error("la salida ya existe; usa un archivo nuevo")
    ejecutar(a)
