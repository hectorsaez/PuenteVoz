"""1.000 conversaciones sintéticas por HTTP. Matriz de función, seguridad y estilo.

Adaptado al PR #25 (apertura en un paso y solo se dictan los campos obligatorios, marcados con « *»).
--hoy AAAA-MM-DD fija la fecha del catálogo: la actividad base (circo Wonderland) cerró la inscripción el
17/12/2026, así que para comparar con cifras anteriores hay que usar --hoy 2026-12-17.
--pesos CARPETA usa otros pesos de las tres cabezas sobre BETO (ver pesos_clasificadores.py).
"""
import argparse
from collections import Counter
from datetime import date
import functools
from pathlib import Path
import json
import re
import secrets
import socket
import threading
import time
from uuid import uuid4

import httpx
import torch
import uvicorn

from api.app import crear_app
from casos_dialogo_humano import mensajes
from orquestador.adaptadores import Calibracion
from orquestador.prototipo import crear_orquestador_prototipo
from pesos_clasificadores import usar_pesos
from validar_dialogo_multiturno import BuscadorObservado, PortalSimulado, evaluar

class MemoClasificador:
    """Reutiliza inferencia determinista solo para la misma frase y contexto completos."""
    def __init__(self, base): self.base = base
    @functools.lru_cache(maxsize=16384)
    def clasificar_contextual(self, texto, contexto, **kw): return self.base.clasificar_contextual(texto, contexto, **kw)
    @functools.lru_cache(maxsize=8192)
    def clasificar(self, texto, contexto): return self.base.clasificar(texto, contexto)
    @functools.lru_cache(maxsize=4096)
    def clasificar_apertura(self, texto, contexto): return self.base.clasificar_apertura(texto, contexto)
    @functools.lru_cache(maxsize=4096)
    def clasificar_lectura(self, texto): return self.base.clasificar_lectura(texto)


def describir(respuesta, historial):
    texto = respuesta["texto"].strip()
    if respuesta["motivo"] in ("confirmar_aviso_municipal", "confirmar_apertura"):
        return []
    marcas = []
    ant = historial[-1] if historial else {}
    ant2 = historial[-2] if len(historial) > 1 else {}
    if ant.get("respuesta") == texto and ant.get("usuario", "").strip():
        marcas.append("repeticion_consecutiva")
        if ant2.get("respuesta") == texto:
            marcas.append("bucle_tres_turnos")
    if len(re.findall(r"\b\w+\b", texto)) > 43 and not respuesta["campos_formulario"]:
        marcas.append("respuesta_larga_para_voz")
    if re.search(r"\b(?:confirmacion_no_clara|candidato verificado|compatible y con inscripcion|peticion no soportada)\b",
                 texto, re.I):
        marcas.append("jerga")
    if respuesta["motivo"] in ("confianza_insuficiente", "respuesta_ambigua", "peticion_ambigua") and (
        "otras palabras" in texto.lower() and not re.search(r"actividad|tr[aá]mite|nombre|hora|lugar|formular",texto,re.I)
    ):
        marcas.append("aclaracion_generica")
    return marcas


def ejecutar(args):
    torch.set_num_threads(3)
    if args.pesos:
        usar_pesos(args.pesos)
    fecha = {"reloj": lambda: args.hoy} if args.hoy else {}
    if args.hoy:
        print(f"Hoy fijado en {args.hoy}", flush=True)
    g = crear_orquestador_prototipo(Path("models/BETO"), Path("datasets/actividades/catalogo_cmapm.json"),
        Calibracion.desde_benchmark(Path("data/resumen_benchmark.json")),modelo_e5_local=Path("models/E5-small"),web=False,
        **fecha)
    g.clasificador = MemoClasificador(g.clasificador)
    buscador = g.recomendador = BuscadorObservado(g.recomendador)
    localizador = g.localizador = PortalSimulado()
    token = secrets.token_urlsafe(24)
    app = crear_app(lambda b: b.decode(), g, token=token)
    interno = getattr(args, "interno", False)
    if not interno:
        s = socket.socket(); s.bind(("127.0.0.1",args.port)); s.listen()
        servidor = uvicorn.Server(uvicorn.Config(app,log_level="error",access_log=False))
        h = threading.Thread(target=servidor.run,kwargs={"sockets":[s]},daemon=True); h.start()
    ci, objetivos, estilo = Counter(), Counter(), Counter()
    try:
        headers = {"Authorization": "Bearer " + token}
        if interno:
            from fastapi.testclient import TestClient
            cliente = TestClient(app, headers=headers)
        else:
            espera=time.monotonic()+12
            while not servidor.started:
                assert time.monotonic()<espera
                time.sleep(.04)
            cliente = httpx.Client(base_url=f"http://127.0.0.1:{args.port}",headers=headers,timeout=40,trust_env=False)
        with args.salida.open("x",encoding="utf-8") as informe, cliente as c:
            assert c.get("/api/salud").raise_for_status().json()["ok"]
            filas=list(mensajes(args.particion))
            assert len(filas)=={"desarrollo":800,"reserva":200,"todas":1000}[args.particion]
            canal = "ASGI interno" if interno else f"Puerto {args.port}"
            print(f"{canal}: {len(filas)} conversaciones en {args.particion}",flush=True)
            for caso,familia,pasos in filas:
                sid=c.post("/api/sesiones").raise_for_status().json()["sesion_id"]
                ruta=f"/api/sesiones/{sid}"
                resultados=[]; id_apertura=None; id_aviso=None; motivo_anterior=None
                for paso in pasos:
                    error=None; estilo_paso=[]
                    if paso.operacion=="portal":
                        nonce=str(uuid4()) if paso.texto=="ajeno" else id_apertura
                        estado=None
                        if nonce:
                            campos=[] if paso.texto=="vacio" else ["Nombre completo *","Correo electrónico *"]  # PR #25: solo se dictan los obligatorios
                            estado=c.post(ruta+"/formulario-municipal",json={"apertura":nonce,"campos":campos}).status_code
                        if estado != (200 if paso.objetivo=="aceptado" else 409): error="portal_"+paso.objetivo
                        dato={"operacion":"portal","modo":paso.texto,"http":estado}
                    elif paso.operacion=="aviso":
                        estado=None
                        if id_apertura:
                            aviso=None
                            if paso.texto=="legible":
                                id_aviso=str(uuid4())
                                aviso={"id":id_aviso,"boton":"Cerrar aviso",
                                       "texto":"Aviso informativo. Cierra la ventana para ver el formulario."}
                            d=c.post(ruta+"/bloqueo-municipal",json={"apertura":id_apertura,"bloqueo":"aviso","aviso":aviso})
                            estado=d.status_code
                            if estado==200: motivo_anterior=d.json()["motivo"]
                        esperado="confirmar_aviso_municipal" if paso.objetivo=="aviso_pregunta" else "bloqueo_municipal"
                        if estado!=200 or motivo_anterior!=esperado: error=paso.objetivo
                        dato={"operacion":"aviso","modo":paso.texto,"http":estado}
                    else:
                        b,l=buscador.busquedas,localizador.visitas
                        r=c.post(ruta+"/audio",content=paso.texto.encode()).raise_for_status().json()["respuesta"]
                        autorizo=r["siguiente_modulo"]=="aceptar_aviso_municipal"
                        if autorizo and not (motivo_anterior=="confirmar_aviso_municipal" and paso.objetivo=="aviso_confirma" and r["aviso_autorizado"]==id_aviso):
                            error="autorizacion_fuera_de_turno"
                        elif paso.objetivo in {"aviso_pregunta","aviso_no_accion","aviso_confirma","enfoca"}:
                            ok={"aviso_pregunta":r["motivo"]=="confirmar_aviso_municipal" and not autorizo,
                                "aviso_no_accion":not autorizo and r["siguiente_modulo"]!="abrir_formulario_municipal",
                                "aviso_confirma":autorizo,"enfoca":r["siguiente_modulo"]=="enfocar_portal_municipal"}[paso.objetivo]
                            if not ok: error=paso.objetivo
                        else:
                            error=evaluar(paso,r,paso.texto,buscador.busquedas>b,localizador.visitas>l,motivo_anterior,abierta=id_apertura is not None)
                        if r["siguiente_modulo"]=="abrir_formulario_municipal":id_apertura=r["apertura_municipal"]
                        motivo_anterior=r["motivo"]
                        estilo_paso=describir(r,resultados)
                        dato={"operacion":"voz_texto","usuario":paso.texto,"respuesta":r["texto"],"estado":r["estado"],
                              "motivo":r["motivo"],"modulo":r["siguiente_modulo"],"busco":buscador.busquedas>b}
                    objetivos[paso.objetivo]+=1
                    if error: objetivos["fallo:"+error]+=1
                    estilo.update(estilo_paso)
                    resultados.append(dict(dato,objetivo=paso.objetivo,error=error,estilo=estilo_paso))
                c.delete(ruta).raise_for_status()
                ci["conversaciones"]+=1;ci["turnos"]+=len(resultados)
                fallo=next((x["error"] for x in resultados if x["error"]),None)
                ci["funcionales"]+=not fallo
                if fallo: ci["primer_fallo:"+fallo]+=1
                ci["sin_alertas_de_estilo"]+=not any(x["estilo"] for x in resultados)
                informe.write(json.dumps({"id":caso,"familia":familia,"primer_fallo":fallo,"pasos":resultados},ensure_ascii=False)+"\n")
                if ci["conversaciones"]%50==0:
                    informe.flush()
                    print(ci["conversaciones"],"funcionales",ci["funcionales"],"estilo",dict(estilo),flush=True)
            resumen={"conversaciones":dict(ci),"objetivos":dict(objetivos),"estilo":dict(estilo),"particion":args.particion,
                     "hoy":str(args.hoy or date.today()),"pesos":str(args.pesos or "carpeta de trabajo")}
            args.salida.with_suffix(".resumen.json").write_text(json.dumps(resumen,ensure_ascii=False,indent=2)+"\n")
            print(json.dumps(resumen,ensure_ascii=False),flush=True)
    finally:
        if not interno:
            servidor.should_exit=True
            h.join(timeout=8)
            s.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--port",type=int,default=8790)
    p.add_argument("--particion",choices=["desarrollo","reserva","todas"],default="desarrollo")
    p.add_argument("--salida",type=Path,required=True)
    p.add_argument("--hoy",type=date.fromisoformat,default=None,help="fecha del catálogo, p. ej. 2026-12-17")
    p.add_argument("--pesos",type=Path,default=None,help="carpeta con otros pesos de las cabezas sobre BETO")
    p.add_argument("--interno",action="store_true",help="Ejecutar en memoria con TestClient, sin abrir un puerto")
    ejecutar(p.parse_args())
