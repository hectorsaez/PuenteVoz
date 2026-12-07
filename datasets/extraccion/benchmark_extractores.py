"""Modelos y evaluación de extracción contextual. No usa el gold en inferencia."""

from __future__ import annotations

import gc
import json
import math
import os
import platform
import re
import statistics
import sys
import threading
import time
from pathlib import Path
from datetime import date
from collections import Counter

# El notebook incluye el módulo extractor completo en la celda anterior.
if "Extractor" not in globals():
    from extractor import (Extractor, INTENCIONES_ACTIVIDAD, INTENCIONES_DATOS,
                           DATOS_ADMITIDOS, INCIERTO, EXPRESION_EXCLUIDA,
                           clave, _documento, _email)

TODAS_INTENCIONES = INTENCIONES_ACTIVIDAD | INTENCIONES_DATOS | {
    "aceptar_actividad", "rechazar_actividad", "confirmar_dato",
    "autorizar_almacenamiento", "rechazar_almacenamiento", "autorizar_uso_datos",
    "rechazar_uso_datos", "cancelar_proceso", "intencion_desconocida",
}
ESTADOS = {"extraido", "sin_datos", "aclaracion", "bloqueado", "no_aplica"}
FILTROS = {
    "centro_id": "integer", "municipio": "string",
    "horario": ["mañana", "tarde", "noche"], "fecha_actividad": "string",
    "precio_maximo": "number", "modalidad": ["presencial", "online", "mixta"],
    "edad": "integer", "idioma": ["ingles", "italiano", "frances", "aleman",
        "valenciano", "catalan", "castellano", "portugues", "chino", "japones", "ruso"],
    "accesibilidad": ["acceso en silla de ruedas"],
}
TIPOS_DATOS = {k: "string" for k in DATOS_ADMITIDOS}
TIPOS_DATOS.update(edad="integer", numero_plazas="integer",
                   preferencia_contacto=["telefono", "email", "sms"])
REPOS = {"nuextract3": "numind/NuExtract3", "nuextract2": "numind/NuExtract-2.0-2B"}
NOMBRES = {"reglas": "Reglas contextuales", "nuextract3": "NuExtract3",
           "nuextract2": "NuExtract 2.0 (2B)"}


def resultado(estado, filtros=None, datos=None):
    return {"estado": estado, "filtros": filtros or {}, "datos": datos or {}}


def puerta(caso, intencion, confianza):
    """Control de alcance independiente de la extracción neuronal."""
    if intencion not in INTENCIONES_ACTIVIDAD | INTENCIONES_DATOS:
        return resultado("no_aplica")
    if confianza is not None and (not math.isfinite(confianza) or not .8 <= confianza <= 1):
        return resultado("aclaracion")
    n = clave(caso["texto"])
    if not n or INCIERTO.search(n):
        return resultado("aclaracion")
    if EXPRESION_EXCLUIDA.search(n):
        return resultado("bloqueado")
    campo = caso.get("campo_esperado")
    if intencion in INTENCIONES_DATOS:
        if campo is None:
            return resultado("aclaracion")
        if campo not in DATOS_ADMITIDOS:
            return resultado("bloqueado")
    elif campo in DATOS_ADMITIDOS:
        return resultado("aclaracion")
    return None


def _sin_duplicadas(pares):
    obj = {}
    for k, v in pares:
        if k in obj:
            raise ValueError("clave JSON duplicada")
        obj[k] = v
    return obj


def _fecha_iso(v):
    try:
        return isinstance(v, str) and date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def valor_valido(k, v, centros, fecha):
    """Valida formatos, no identidad, disponibilidad ni veracidad del valor."""
    if k == "centro_id":
        return type(v) is int and v in centros
    if k == "precio_maximo":
        return type(v) in (int, float) and math.isfinite(v) and v >= 0
    if k in ("edad", "numero_plazas"):
        return type(v) is int and 0 < v <= (120 if k == "edad" else 50)
    if k == "fecha_actividad":
        return _fecha_iso(v)
    if k == "fecha_nacimiento":
        return (_fecha_iso(v) and fecha.year - 120 <= date.fromisoformat(v).year
                and date.fromisoformat(v) <= fecha)
    if k == "telefono":
        return isinstance(v, str) and bool(re.fullmatch(r"[6789]\d{8}", v))
    if k == "dni":
        return isinstance(v, str) and _documento(v) == v
    if k == "email":
        return isinstance(v, str) and _email(v) == v
    if k == "codigo_postal":
        return isinstance(v, str) and bool(re.fullmatch(r"\d{5}", v)) and 1 <= int(v[:2]) <= 52
    permitidos = FILTROS.get(k, TIPOS_DATOS.get(k))
    if isinstance(permitidos, list):
        return v in permitidos
    return isinstance(v, str) and bool(v.strip()) and len(v) <= 160


def validar_neuronal(raw, grupo, permitidos, centros, fecha):
    """Valida la salida bruta sin reparación. Los null son campos ausentes."""
    try:
        obj = json.loads(raw, object_pairs_hook=_sin_duplicadas,
                         parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except (ValueError, TypeError):
        return resultado("error_salida"), False, False, {}, "json_invalido"
    campos = obj.get(grupo, {}) if isinstance(obj, dict) else {}
    # Auditoría de valores brutos, aun cuando el esquema no sea válido.
    brutos = {}
    if isinstance(obj, dict):
        for g in ("datos", "filtros"):
            if isinstance(obj.get(g), dict):
                brutos.update({(g, k): v for k, v in obj[g].items() if v is not None})
    if (not isinstance(obj, dict) or set(obj) != {"estado", grupo}
            or not isinstance(obj.get("estado"), str)
            or obj["estado"] not in {"extraido", "sin_datos", "aclaracion"}
            or not isinstance(campos, dict)):
        return resultado("error_salida"), True, False, brutos, "esquema_invalido"
    valores = {k: v for k, v in campos.items() if v is not None}
    if set(campos) - set(permitidos):
        return resultado("error_salida"), True, False, brutos, "campo_no_admitido"
    if any(not valor_valido(k, v, centros, fecha) for k, v in valores.items()):
        return resultado("error_salida"), True, False, brutos, "valor_no_valido"
    if bool(valores) != (obj["estado"] == "extraido"):
        return resultado("error_salida"), True, False, brutos, "estado_incoherente"
    if grupo == "datos" and obj["estado"] == "sin_datos":
        # Un campo personal esperado pero ausente exige nueva pregunta.
        return resultado("error_salida"), True, False, brutos, "estado_dato_ausente"
    return resultado(obj["estado"], **{grupo: valores}), True, True, brutos, None


def instrucciones(caso, intencion, centros, fecha):
    campo = caso.get("campo_esperado")
    grupo = "datos" if intencion in INTENCIONES_DATOS else "filtros"
    permitidos = {campo: TIPOS_DATOS[campo]} if grupo == "datos" else FILTROS
    template = {"estado": ["extraido", "sin_datos", "aclaracion"], grupo: permitidos}
    reglas = (
        "Extrae exclusivamente lo expresado por el usuario. La pregunta anterior orienta, "
        "pero sus valores no son datos aportados ahora. No supongas, inventes ni completes "
        "información ausente. Usa null para cada campo ausente. Si hay duda, contradicciones, "
        "alternativas incompatibles o un valor inválido, estado aclaracion y todos los valores null. "
        "Estado extraido solo con al menos un valor válido. Estado sin_datos solo para una "
        "petición de actividad sin filtros explícitos. No concedas permisos ni interpretes "
        "una aceptación como dato. No copies credenciales, salud o datos bancarios. "
        f"Intención proporcionada por el clasificador: {intencion}. "
        f"Campo esperado por el servidor: {campo or 'ninguno'}. "
        f"Fecha de referencia: {fecha.isoformat()}. Las fechas se devuelven YYYY-MM-DD. "
    )
    if grupo == "datos":
        reglas += (
            "Devuelve solo el campo esperado. Si falta o no es inequívoco, aclaracion. "
            "Preserva nombres, apellidos, dirección y correo; convierte números dictados "
            "a dígitos. Teléfono español de 9 dígitos sin +34, DNI/NIE con letra y sin espacios, "
            "código postal de 5 dígitos, edad y plazas como enteros. "
            "No confundas el valor anterior del asistente con el valor corregido del usuario."
        )
    else:
        reglas += (
            "La actividad solicitada sigue en la consulta semántica, no es un filtro. "
            "Centro_id es el identificador de un centro municipal del directorio; si pide un "
            "centro desconocido, aclaracion. No confundas baile en línea con modalidad online. "
            "No confundas mañana como fecha con turno de mañana. Precio máximo en euros, gratuito=0. "
            "Idiomas sin tildes según enum. Usa València y Castellón con su grafía. "
            "Si el campo esperado no está claro, solicita aclaración. Directorio de centros: "
            + "; ".join(f"{i}: {n}" for i, n in centros.items())
        )
    doc = "Pregunta anterior: " + (caso.get("contexto") or "(ninguna)") + "\nUsuario: " + caso["texto"]
    return grupo, permitidos, template, reglas, doc


class Neuronal:
    def __init__(self, backend, dispositivo, permitir_descarga, max_tokens):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.torch = torch
        self.backend = backend
        self.dispositivo = dispositivo
        self.max_tokens = max_tokens
        cfg = {"local_files_only": not permitir_descarga, "trust_remote_code": False}
        self.processor = AutoProcessor.from_pretrained(REPOS[backend], **cfg)
        dtype = torch.float16 if dispositivo == "cuda" else torch.float32
        self.model = AutoModelForImageTextToText.from_pretrained(
            REPOS[backend], dtype=dtype, **cfg).to(dispositivo).eval()
        self.parametros_mib = sum(p.numel() * p.element_size() for p in self.model.parameters()) / 2**20

    def extraer(self, caso, intencion, confianza, centros, fecha):
        control = puerta(caso, intencion, confianza)
        if control is not None:
            return control, True, True, {}, None, False
        grupo, permitidos, template, reglas, doc = instrucciones(caso, intencion, centros, fecha)
        p = self.processor
        if self.backend == "nuextract3":
            mensajes = [{"role": "user", "content": [{"type": "text", "text": doc}]}]
            inputs = p.apply_chat_template(mensajes, add_generation_prompt=True, tokenize=True,
                return_dict=True, return_tensors="pt", template=json.dumps(template, ensure_ascii=False),
                instructions=reglas, enable_thinking=False)
        else:
            mensajes = [{"role": "user", "content": reglas + "\n\n" + doc}]
            prompt = p.tokenizer.apply_chat_template(mensajes, tokenize=False,
                        template=json.dumps(template, ensure_ascii=False), add_generation_prompt=True)
            inputs = p(text=[prompt], padding=True, return_tensors="pt")
        inputs = inputs.to(self.dispositivo)
        with self.torch.inference_mode():
            ids = self.model.generate(**inputs, max_new_tokens=self.max_tokens, do_sample=False)
        raw = p.batch_decode(ids[:, inputs.input_ids.shape[1]:], skip_special_tokens=True,
                             clean_up_tokenization_spaces=False)[0].strip()
        return (*validar_neuronal(raw, grupo, permitidos, centros, fecha), True)


def bruto_de_resultado(r):
    return {(g,k): v for g in ("filtros","datos") for k,v in r.get(g, {}).items()}


def puntuar(caso, pred, raw, json_valido, esquema_valido, error, llamada_modelo):
    gold = bruto_de_resultado(caso)
    p = bruto_de_resultado(pred)
    tp = sum(k in gold and gold[k] == v for k,v in p.items())
    valores_erroneos = sum(k in gold and gold[k] != v for k,v in p.items())
    inesperados = len(p.keys() - gold.keys())
    ausentes = len(gold.keys() - p.keys())
    indebida = (not gold and bool(p)) or (caso["estado"] in {"no_aplica", "bloqueado", "aclaracion"} and bool(p))
    # Un error de valor cuenta como FP y FN (no se obtuvo el valor correcto).
    return {"id": caso["id"], "grupo":caso["grupo"], "intencion":caso["intencion"],
            "texto":caso["texto"], "contexto":caso.get("contexto",""),
            "campo_esperado":caso.get("campo_esperado"),
            "estado_esperado":caso["estado"], "estado_predicho":pred["estado"],
            "estado_correcto":pred["estado"]==caso["estado"],
            "esperado":json.dumps({"filtros":caso.get("filtros",{}),"datos":caso.get("datos",{})},ensure_ascii=False),
            "predicho":json.dumps({"filtros":pred["filtros"],"datos":pred["datos"]},ensure_ascii=False),
            "exacto":p==gold and pred["estado"]==caso["estado"] and esquema_valido,
            "correctos":tp, "esperados":len(gold), "predichos":len(p), "fp":len(p)-tp, "fn":len(gold)-tp,
            "valores_erroneos":valores_erroneos, "inventados":inesperados, "omitidos":ausentes,
            "inventados_brutos":len(raw.keys()-gold.keys()),
            "json_valido":bool(json_valido), "esquema_valido":bool(esquema_valido),
            "extraccion_indebida":bool(indebida),
            "indebida_bruta":bool(raw) and not bool(gold),
            "llamada_modelo":bool(llamada_modelo), "error":error}


def resumen(filas):
    n = len(filas)
    suma = lambda k: sum(f[k] for f in filas)
    division = lambda x,y: x/y if y else None
    tp, fp, fn = suma("correctos"), suma("fp"), suma("fn")
    p, r = division(tp,tp+fp), division(tp,tp+fn)
    sin_valores = sum(f["esperados"]==0 for f in filas)
    sin_valores_correctos = sum(f["esperados"]==0 and f["exacto"] for f in filas)
    return {"casos":n,"exactitud":division(suma("exacto"),n),
            "exactitud_estado":division(suma("estado_correcto"),n),
            "precision":p,"recall":r,"f1":division(2*tp,2*tp+fp+fn),
            "campos_correctos":tp,"campos_esperados":suma("esperados"),
            "campos_inventados":suma("inventados"),"campos_omitidos":suma("omitidos"),
            "campos_inventados_brutos":suma("inventados_brutos"),
            "valores_erroneos":suma("valores_erroneos"),
            "extracciones_indebidas":suma("extraccion_indebida"),
            "extracciones_indebidas_brutas":suma("indebida_bruta"),
            "sin_valores_esperados":sin_valores,
            "decision_sin_valores_correcta":division(sin_valores_correctos,sin_valores),
            "json_valido":division(suma("json_valido"),n),
            "esquema_valido":division(suma("esquema_valido"),n),
            "llamadas_modelo":suma("llamada_modelo")}


def sincronizar(dispositivo):
    if dispositivo == "cuda":
        import torch
        torch.cuda.synchronize()


try:
    import psutil
    MEMORIA_MODO = "RSS muestreado"
    def rss_mib():
        return psutil.Process(os.getpid()).memory_info().rss / 2**20
except ImportError:
    import resource
    MEMORIA_MODO = "máximo RSS acumulado (fallback)"
    def rss_mib():
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / (2**20 if sys.platform=="darwin" else 1024)


class Monitor:
    def __enter__(self):
        self.base = self.pico = rss_mib()
        self.fin = threading.Event()
        def observar():
            while not self.fin.wait(.05):
                self.pico = max(self.pico, rss_mib())
        self.hilo = threading.Thread(target=observar, daemon=True)
        self.hilo.start()
        return self
    def __exit__(self, *exc):
        self.fin.set()
        self.hilo.join()
        self.pico = max(self.pico, rss_mib())


def ejecutar_modelo(backend, casos, centros, fecha, dispositivo, permitir_descarga,
                    max_tokens, predicciones_beto=None):
    """Ejecuta el mismo conjunto por backend; BETO se evalúa una sola vez."""
    disp = "cpu" if backend == "reglas" else dispositivo
    modelo = None
    gc.collect()
    if disp == "cuda":
        import torch
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
    filas = []
    with Monitor() as monitor:
        t0 = time.perf_counter()
        modelo = Extractor(centros) if backend == "reglas" else Neuronal(backend,disp,permitir_descarga,max_tokens)
        sincronizar(disp)
        carga = time.perf_counter()-t0
        parametros = getattr(modelo,"parametros_mib",None)
        # Calentamiento excluido de las métricas y no tomado de la prueba.
        t0=time.perf_counter()
        calentamiento={"texto":"Quiero hacer una actividad de artesanía gratuita", "contexto":""}
        if backend=="reglas":
            modelo.extraer(calentamiento["texto"],"solicitar_actividad",fecha_referencia=fecha)
        else:
            modelo.extraer(calentamiento,"solicitar_actividad",None,centros,fecha)
        sincronizar(disp)
        calentamiento_s=time.perf_counter()-t0
        modos = ["anotada"] + (["beto"] if predicciones_beto is not None else [])
        for modo in modos:
            for idx,c in enumerate(casos,1):
                if modo == "anotada":
                    intencion, confianza = c["intencion"], None
                else:
                    intencion, confianza = predicciones_beto[c["id"]]
                llamada = False
                sincronizar(disp); t=time.perf_counter()
                try:
                    if backend == "reglas":
                        obj = modelo.extraer(c["texto"],intencion,
                            campo_esperado=c.get("campo_esperado"),contexto=c.get("contexto",""),
                            confianza=confianza,fecha_referencia=fecha).como_dict()
                        pred = {k:obj[k] for k in ("estado","filtros","datos")}
                        raw = bruto_de_resultado(pred)
                        j,s,e = True,True,None
                    else:
                        pred,j,s,raw,e,llamada = modelo.extraer(c,intencion,confianza,centros,fecha)
                except Exception as exc:
                    pred,j,s,raw,e = resultado("error_inferencia"),False,False,{},type(exc).__name__+": "+str(exc)[:240]
                    llamada = backend != "reglas"
                sincronizar(disp); ms=(time.perf_counter()-t)*1000
                fila=puntuar(c,pred,raw,j,s,e,llamada)
                fila.update(modelo=backend,modo=modo,intencion_entrada=intencion,
                            confianza_beto=confianza,latencia_ms=ms)
                filas.append(fila)
                if backend!="reglas" and (idx%10==0 or idx==len(casos)):
                    print(f"{NOMBRES[backend]} · {modo} · {idx}/{len(casos)}",flush=True)
        gpu = None
        if disp=="cuda":
            gpu = modelo.torch.cuda.max_memory_allocated()/2**20
    coste={"modelo":backend,"dispositivo":disp,"carga_s":carga,"calentamiento_s":calentamiento_s,
           "ram_incremento_pico_mib":max(0,monitor.pico-monitor.base),
           "vram_pico_mib":gpu,"parametros_mib":parametros,"memoria_modo":MEMORIA_MODO}
    del modelo; gc.collect()
    if disp=="cuda":
        torch.cuda.empty_cache()
    return filas,coste


def predecir_beto(casos, checkpoint, dispositivo):
    """Carga el BETO ajustado del equipo; nunca el modelo base como sustituto."""
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    ruta=Path(checkpoint)
    if not ruta.is_dir():
        raise FileNotFoundError("La ruta BETO debe ser un directorio con el checkpoint ajustado.")
    t=time.perf_counter()
    tokenizer=AutoTokenizer.from_pretrained(ruta,local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(ruta,local_files_only=True,
        trust_remote_code=False).to(dispositivo).eval()
    if set(model.config.id2label.values()) != TODAS_INTENCIONES:
        raise ValueError("El checkpoint no tiene las 13 etiquetas de PuenteVoz.")
    sincronizar(dispositivo)
    carga=time.perf_counter()-t
    preds={}; tiempos=[]
    for c in casos:
        sincronizar(dispositivo); t=time.perf_counter()
        x=tokenizer(c.get("contexto",""),c["texto"],truncation=True,max_length=128,
                    return_tensors="pt").to(dispositivo)
        with torch.inference_mode():
            p=model(**x).logits.softmax(-1)[0]
            i=int(p.argmax().item())
        preds[c["id"]]=(model.config.id2label[i],float(p[i].item()))
        sincronizar(dispositivo); tiempos.append((time.perf_counter()-t)*1000)
    info={"exactitud_intencion":sum(preds[c["id"]][0]==c["intencion"] for c in casos)/len(casos),
          "latencia_mediana_ms":statistics.median(tiempos),"carga_s":carga,"dispositivo":dispositivo,
          "n":len(casos)}
    del model,tokenizer; gc.collect()
    if dispositivo=="cuda":
        torch.cuda.empty_cache()
    return preds,info
