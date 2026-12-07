"""Muestreo por edad y evaluación de reconocimiento de voz en español."""

if "Whisper" not in globals():
    from voz_comun import *

CV_REPOS = ["Thermostatic/CommonVoice-17.0-Spanish-Filtered",
            "bookbot/common_voice_23_0_es"]
HITZ_REPO = "HiTZ/composite_corpus_es_v1.0"
EDADES_MAYORES = {"sixties","seventies","eighties","nineties"}
EDADES_CONTROL = {"twenties","thirties","forties","fourties","fifties"}


def grupo_edad(edad):
    a=str(edad or "").strip().casefold()
    if a in EDADES_MAYORES: return "60+"
    if a in EDADES_CONTROL: return "20-59"
    return None


def acento_espana(acento):
    n=texto_normalizado(acento,quitar_tildes=True)
    return any(s in n for s in ("españa","spain","es es"))


def corpus_edades(repo,n,solo_espana,semilla,max_filas,cap):
    from datasets import load_dataset, Audio as HFAudio
    revision=None
    if repo in CV_REPOS:
        try:
            from huggingface_hub import HfApi
            revision=HfApi().dataset_info(repo).sha
        except Exception:
            pass
    dataset=load_dataset(repo,split="test",streaming=True,**({"revision":revision} if revision else {}))
    dataset=dataset.cast_column("audio",HFAudio(decode=False)).shuffle(seed=semilla,buffer_size=128)
    cuotas={"60+":0,"20-59":0}; locutores=Counter(); locutores_por_grupo={"60+":set(),"20-59":set()}
    referencias=set(); muestras=[]; errores=0; escaneados=0
    for row in dataset:
        escaneados+=1
        if escaneados>max_filas: break
        edad=row.get("age"); grupo=grupo_edad(edad)
        if grupo is None or cuotas[grupo]>=n: continue
        acento=row.get("accents") or row.get("accent") or ""
        if solo_espana and not acento_espana(acento): continue
        locutor=row.get("client_id")
        if locutor and locutores[locutor]>=cap: continue
        texto=str(row.get("sentence") or "").strip()
        norm=texto_normalizado(texto)
        if not norm or norm in referencias: continue
        try:
            x=leer_audio_hf(row["audio"])
        except Exception:
            errores+=1; continue
        if not 1<=len(x)/SR<=18: continue
        cuotas[grupo]+=1
        if locutor:
            locutores[locutor]+=1; locutores_por_grupo[grupo].add(locutor)
        referencias.add(norm)
        muestras.append({"id":f"cv-{grupo}-{cuotas[grupo]:03d}","texto":texto,"audio":x,
                         "fuente":"common_voice","grupo_edad":grupo,"franja":edad,
                         "acento_espana":bool(acento_espana(acento)),"grupo":"corpus_edad",
                         "criticos":[]})
        if all(v>=n for v in cuotas.values()): break
    info={"repositorio":repo,"revision":revision,"split":"test","solicitadas_por_grupo":n,"reales_por_grupo":cuotas,
          "solo_espana":solo_espana,"limite_clips_por_locutor":cap,
          "locutores_observados":{g:len(v) if v else None for g,v in locutores_por_grupo.items()},
          "locutor_id_disponible":bool(locutores),"filas_escaneadas":min(escaneados,max_filas),
          "errores_decodificacion":errores}
    return muestras,info


def corpus_general(n,semilla):
    from datasets import load_dataset, Audio as HFAudio
    muestras=[]; info={}
    for split in ("test_oslr","test_parl"):
        d=load_dataset(HITZ_REPO,split=split,streaming=True).cast_column("audio",HFAudio(decode=False))
        d=d.shuffle(seed=semilla,buffer_size=64)
        total=0
        for i,row in enumerate(d):
            if i>=max(100,n*15): break
            texto=str(row.get("sentence") or "").strip()
            if not texto_normalizado(texto): continue
            try: x=leer_audio_hf(row["audio"])
            except Exception: continue
            if not 1<=len(x)/SR<=18: continue
            total+=1
            muestras.append({"id":f"{split}-{total:03d}","texto":texto,"audio":x,
                "fuente":split,"grupo_edad":"no_disponible","franja":None,"acento_espana":None,
                "grupo":"corpus_general","criticos":[]})
            if total>=n: break
        info[split]=total
    return muestras,info


def dominio_sintetico(guiones):
    voz,_=cargar_piper()
    muestras=[]
    for g in guiones:
        x,sr=piper_sintetizar(voz,g["texto"])
        muestras.append({**g,"id":"sint-"+g["id"],"id_guion":g["id"],"audio":audio_mono(x,sr),
                         "fuente":"dominio_sintetico","grupo_edad":"sintetico","franja":None,
                         "acento_espana":None})
    return muestras


def grabaciones_locales(ruta,guiones):
    """Solo grabaciones autorizadas de frases de prueba (no datos personales)."""
    import csv
    ruta=Path(ruta).resolve(); base=ruta.parent
    lookup={g["id"]:g for g in guiones}
    muestras=[]
    with ruta.open(encoding="utf-8-sig",newline="") as f:
        for i,row in enumerate(csv.DictReader(f),1):
            g=lookup[row["id_guion"]]; edad=row["grupo_edad"].strip()
            if edad not in {"60+","20-59"}: raise ValueError("grupo_edad debe ser 60+ o 20-59")
            archivo=(base/row["archivo"]).resolve()
            if not archivo.is_relative_to(base): raise ValueError("El audio debe estar junto al manifiesto")
            x,sr=leer_audio(archivo)
            # El guion debe coincidir con lo pronunciado; revisar antes de ejecutar.
            muestras.append({**g,"id":f"grab-{i:03d}","id_guion":g["id"],"audio":audio_mono(x,sr),
                "fuente":"dominio_grabado","grupo_edad":edad,"franja":None,"acento_espana":None})
    return muestras


def condiciones_audio(muestras,probar_ruido,snr,seed):
    salida=[]
    for i,c in enumerate(muestras):
        salida.append({**c,"condicion":"limpio","id_prueba":c["id"]+"-limpio"})
        if probar_ruido:
            salida.append({**c,"condicion":f"ruido_{snr:g}dB","id_prueba":c["id"]+"-ruido",
                           "audio":ruido_snr(c["audio"],snr,seed+i)})
    rng=np.random.default_rng(seed)
    for i,x in enumerate([np.zeros(SR*3,np.float32),rng.normal(0,.015,SR*3).astype(np.float32)],1):
        salida.append({"id":f"silencio-{i}","id_prueba":f"silencio-{i}","texto":"","audio":x,
            "condicion":"sin_voz","fuente":"sin_voz","grupo_edad":"no_aplica","franja":None,
            "acento_espana":None,"grupo":"sin_voz","criticos":[]})
    return salida


def ejecutar_stt(nombre,casos,device):
    gc.collect()
    if device=="cuda":
        import torch
        torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
    filas=[]
    with Monitor() as monitor:
        inicio=time.perf_counter()
        modelo=STT(nombre,device)
        sync(device); carga=time.perf_counter()-inicio
        # Calentamiento excluido del tiempo medido; señal sin contenido del banco.
        modelo.transcribir(np.zeros(SR*2,np.float32)); sync(device)
        for i,c in enumerate(casos,1):
            x=c["audio"]; error=None
            sync(device); t=time.perf_counter()
            try: pred=modelo.transcribir(x)
            except Exception as exc: pred=""; error=f"{type(exc).__name__}: {str(exc)[:180]}"
            sync(device); ms=(time.perf_counter()-t)*1000
            r=errores_texto(c["texto"],pred,c["criticos"])
            if error: r["exacta"]=False
            filas.append({"modelo":nombre,"id":c["id"],"id_prueba":c["id_prueba"],
                "id_guion":c.get("id_guion"),"fuente":c["fuente"],"grupo_edad":c["grupo_edad"],
                "franja":c.get("franja"),"acento_espana":c.get("acento_espana"),"grupo":c["grupo"],
                "condicion":c["condicion"],"referencia":c["texto"],"prediccion":pred,
                "intencion":c.get("intencion"),"contexto":c.get("contexto",""),
                "duracion_s":len(x)/SR,"huella_audio":hashlib.sha256(np.asarray(x,dtype="<f4").tobytes()).hexdigest(),
                "latencia_ms":ms,"error":error,**r})
            if i%20==0 or i==len(casos): print(f"{nombre} · {i}/{len(casos)}",flush=True)
        gpu=None
        if device=="cuda": gpu=torch.cuda.max_memory_allocated()/2**20
        parametros=modelo.parametros_mib
    coste={"modelo":nombre,"dispositivo":device,"carga_s":carga,
           "ram_incremento_pico_mib":max(0,monitor.pico-monitor.base),"vram_pico_mib":gpu,
           "parametros_mib":parametros,"memoria_modo":MEMORIA_MODO}
    del modelo; gc.collect()
    if device=="cuda": torch.cuda.empty_cache()
    return filas,coste


def resumen_stt(filas):
    voz=[r for r in filas if r["palabras_ref"]>0]
    sin_voz=[r for r in filas if not r["palabras_ref"] and not r["error"]]
    suma=lambda k:sum(r[k] for r in voz)
    lat=np.array([r["latencia_ms"] for r in filas],dtype=float)
    return {"n":len(filas),"voz_n":len(voz),
        "wer":ratio(suma("errores_palabras"),suma("palabras_ref")),
        "cer":ratio(suma("errores_caracteres"),suma("caracteres_ref")),
        "exactas":ratio(suma("exacta"),len(voz)),
        "criticos":ratio(suma("criticos_correctos"),suma("criticos_total")),
        "criticos_n":suma("criticos_total"),
        "sin_voz_n":len(sin_voz),"alucinaciones":sum(r["alucinacion_sin_voz"] for r in sin_voz),
        "errores_inferencia":sum(bool(r["error"]) for r in filas),
        "p50_ms":float(np.percentile(lat,50)) if len(lat) else None,
        "p95_ms":float(np.percentile(lat,95)) if len(lat) else None,
        "rtf":ratio(float(lat.sum())/1000,sum(r["duracion_s"] for r in filas))}


def evaluar_impacto_beto(filas,checkpoint,device):
    import torch
    from transformers import AutoTokenizer,AutoModelForSequenceClassification
    ruta=Path(checkpoint)
    if not ruta.is_dir(): raise FileNotFoundError("Se necesita el directorio BETO ajustado.")
    tok=AutoTokenizer.from_pretrained(ruta,local_files_only=True,trust_remote_code=False)
    modelo=AutoModelForSequenceClassification.from_pretrained(ruta,local_files_only=True,
        trust_remote_code=False).to(device).eval()
    clases=set(modelo.config.id2label.values())
    gold={r["intencion"] for r in filas if r.get("intencion")}
    if len(clases)!=13 or not gold<=clases: raise ValueError("El checkpoint no tiene las etiquetas de PuenteVoz.")
    def clasificar(texto,ctx):
        x=tok(ctx,texto,truncation=True,max_length=128,return_tensors="pt").to(device)
        with torch.inference_mode(): i=int(modelo(**x).logits.argmax(dim=-1).item())
        return modelo.config.id2label[i]
    rows=[]; base={}
    for f in filas:
        if not f.get("intencion"): continue
        key=(f["referencia"],f["contexto"])
        if key not in base: base[key]=clasificar(*key)
        intencion_stt=clasificar(f["prediccion"],f["contexto"]) if not f["error"] and f["prediccion"].strip() else "sin_transcripcion"
        rows.append({"modelo":f["modelo"],"fuente":f["fuente"],"grupo_edad":f["grupo_edad"],
            "condicion":f["condicion"],"id_prueba":f["id_prueba"],"esperada":f["intencion"],
            "texto_ref":base[key],"texto_stt":intencion_stt,"ref_correcta":base[key]==f["intencion"],
            "stt_correcta":intencion_stt==f["intencion"],"coinciden":base[key]==intencion_stt,
            "perdida_stt":base[key]==f["intencion"] and intencion_stt!=f["intencion"]})
    del modelo,tok; gc.collect()
    if device=="cuda": torch.cuda.empty_cache()
    return rows
