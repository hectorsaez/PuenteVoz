"""Síntesis local, métricas y apoyo a una prueba de escucha ciega."""

if "Whisper" not in globals():
    from voz_comun import *


def ejecutar_tts(nombre,casos,dispositivo,voz_kokoro,repeticiones,salida,seed):
    device="cpu" if nombre=="piper" else dispositivo
    gc.collect()
    if device=="cuda":
        import torch
        torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
    filas=[]; audios={}
    with Monitor() as monitor:
        inicio=time.perf_counter()
        modelo=TTS(nombre,device,voz_kokoro)
        sync(device); carga=time.perf_counter()-inicio
        t0=time.perf_counter(); modelo.sintetizar("Buenos días. ¿Cómo estás?",seed); sync(device)
        calentamiento=time.perf_counter()-t0
        for i,c in enumerate(casos,1):
            for rep in range(repeticiones):
                error=None; medidas={}; ruta=None; sr=None
                sync(device); t=time.perf_counter()
                try:
                    audio,sr=modelo.sintetizar(c["texto"],seed+i*100+rep)
                    audio,medidas=validar_audio(audio,sr)
                except Exception as exc:
                    error=f"{type(exc).__name__}: {str(exc)[:180]}"
                sync(device); ms=(time.perf_counter()-t)*1000
                if error is None and c["id"] not in audios:
                    # Nivel homogéneo para escucha; no alteramos el ritmo o duración.
                    ruta=salida/"audios"/nombre/(c["id"]+".wav")
                    ruta.parent.mkdir(parents=True,exist_ok=True)
                    ruta.write_bytes(audio_a_wav(audio,sr,pico_objetivo=.9))
                    audios[c["id"]]=str(ruta)
                else: ruta=audios.get(c["id"])
                filas.append({"modelo":nombre,"id":c["id"],"grupo":c["grupo"],"texto":c["texto"],
                    "repeticion":rep,"dispositivo":device,"latencia_ms":ms,"error":error,
                    "audio_valido":error is None,"sample_rate":sr,
                    "duracion_s":medidas.get("duracion_s"),"pico":medidas.get("pico"),
                    "rms":medidas.get("rms"),"fraccion_saturada":medidas.get("fraccion_saturada"),
                    "palabras_min":60*len(texto_normalizado(c["texto"]).split())/medidas["duracion_s"] if medidas else None,
                    "archivo":str(ruta) if ruta else None})
            if i%6==0 or i==len(casos): print(f"{nombre} · {i}/{len(casos)}",flush=True)
        gpu=torch.cuda.max_memory_allocated()/2**20 if device=="cuda" else None
        params=modelo.parametros_mib; onnx=modelo.modelo_mib
    coste={"modelo":nombre,"dispositivo":device,"carga_s":carga,"calentamiento_s":calentamiento,
           "ram_incremento_pico_mib":max(0,monitor.pico-monitor.base),"vram_pico_mib":gpu,
           "parametros_mib":params,"onnx_mib":onnx,"memoria_modo":MEMORIA_MODO}
    del modelo; gc.collect()
    if device=="cuda": torch.cuda.empty_cache()
    return filas,coste,audios


def evaluar_proxy_asr(audios_por_modelo,casos,nombre,device):
    """Proxy de inteligibilidad; no equivale a evaluación perceptiva."""
    evaluador=Whisper(nombre,device)
    resultados=[]
    for modelo,archivos in audios_por_modelo.items():
        for c in casos:
            id_=c["id"]; ruta=archivos.get(id_); error=None
            try:
                if ruta is None: raise ValueError("Audio no generado.")
                x,sr=leer_audio(ruta)
                pred=evaluador.transcribir(audio_mono(x,sr))
            except Exception as exc:
                pred=""; error=f"{type(exc).__name__}: {str(exc)[:180]}"
            r=errores_texto(c["texto"],pred,c["criticos"])
            resultados.append({"modelo":modelo,"id":id_,"grupo":c["grupo"],
                "referencia":c["texto"],"prediccion":pred,"error":error,**r})
    del evaluador; gc.collect()
    if device=="cuda":
        import torch
        torch.cuda.empty_cache()
    return resultados


def resumen_tts(filas,proxy):
    correctas=[r for r in filas if r["audio_valido"]]
    lat=np.array([r["latencia_ms"] for r in filas],dtype=float)
    dur=[r["duracion_s"] for r in correctas]
    palabras=[r["palabras_min"] for r in correctas]
    return {"n":len(filas),"validas":len(correctas),"audio_valido":ratio(len(correctas),len(filas)),
        "p50_ms":float(np.percentile(lat,50)) if len(lat) else None,
        "p95_ms":float(np.percentile(lat,95)) if len(lat) else None,
        "rtf":ratio(sum(r["latencia_ms"] for r in correctas)/1000,sum(dur)),
        "palabras_min_mediana":float(np.median(palabras)) if palabras else None,
        "audio_duracion_mediana_s":float(np.median(dur)) if dur else None,
        "proxy_n":len(proxy),"proxy_wer":ratio(sum(r["errores_palabras"] for r in proxy),sum(r["palabras_ref"] for r in proxy)),
        "proxy_cer":ratio(sum(r["errores_caracteres"] for r in proxy),sum(r["caracteres_ref"] for r in proxy)),
        "proxy_criticos":ratio(sum(r["criticos_correctos"] for r in proxy),sum(r["criticos_total"] for r in proxy)),
        "proxy_errores":sum(bool(r["error"]) for r in proxy)}


def panel_ciego(audios,casos,semilla,salida):
    """Mismas frases, orden aleatorio reproducible y claves sin nombres de modelos."""
    import random,shutil
    ids=["T02","T04","T07","T09","T14","T17"]
    lookup={c["id"]:c for c in casos}
    # Solo usar frases para las que todos los candidatos tienen audio.
    ids=[i for i in ids if i in lookup and all(i in ar for ar in audios.values())]
    pares=[(m,i,ar[i]) for m,ar in audios.items() for i in ids]
    random.Random(semilla).shuffle(pares)
    rows=[]; destino=salida/"escucha_ciega"; destino.mkdir(parents=True,exist_ok=True)
    for i,(m,id_,p) in enumerate(pares,1):
        codigo=f"M{i:03d}"; objetivo=destino/(codigo+".wav")
        shutil.copy2(p,objetivo)
        c=lookup[id_]
        rows.append({"codigo":codigo,"modelo":m,"id":id_,"grupo":c["grupo"],"archivo":str(objetivo),
            "texto_esperado":c["texto"],"hechos_criticos":json.dumps(c["criticos"],ensure_ascii=False)})
    return rows


def evaluar_valoraciones(ruta,clave):
    """CSV manual de evaluadores: no se inventan puntuaciones ni edades."""
    df=pd.read_csv(ruta,dtype={"evaluador_id":str,"codigo":str,"grupo_edad":str})
    necesarias={"evaluador_id","codigo","grupo_edad","claridad","naturalidad","ritmo","comprension"}
    if not necesarias<=set(df): raise ValueError("El CSV no tiene todas las columnas de la plantilla.")
    assert df["evaluador_id"].notna().all() and df["evaluador_id"].str.strip().ne("").all()
    assert df["grupo_edad"].isin(["60+","20-59"]).all()
    assert not df.duplicated(["evaluador_id","codigo"]).any()
    assert df.groupby("evaluador_id")["grupo_edad"].nunique().le(1).all()
    for k in ("claridad","naturalidad","ritmo"):
        df[k]=pd.to_numeric(df[k],errors="raise")
        assert df[k].isin([1,2,3,4,5]).all()
    df["comprension"]=pd.to_numeric(df["comprension"],errors="raise")
    assert df["comprension"].isin([0,1]).all()
    meta=pd.DataFrame(clave)[["codigo","modelo","id"]]
    assert set(df["codigo"])<=set(meta["codigo"])
    d=df.merge(meta,on="codigo",validate="many_to_one")
    # Primero promediar por persona/modelo, de modo que no pese más quien
    # complete más clips. Comparar solo personas con los mismos casos.
    n_candidatos=len(meta["modelo"].unique())
    completos=d.groupby(["evaluador_id","id"])["modelo"].nunique()
    claves=set(completos[completos==n_candidatos].index)
    d=d.loc[[ (a,b) in claves for a,b in zip(d["evaluador_id"],d["id"]) ]]
    if d.empty:
        return d,pd.DataFrame(columns=["grupo_edad","modelo","personas","claridad","naturalidad","ritmo","comprension"])
    p=d.groupby(["evaluador_id","grupo_edad","modelo"],as_index=False)[["claridad","naturalidad","ritmo","comprension"]].mean()
    reporte=p.groupby(["grupo_edad","modelo"],as_index=False).agg(
        personas=("evaluador_id","nunique"),claridad=("claridad","mean"),
        naturalidad=("naturalidad","mean"),ritmo=("ritmo","mean"),comprension=("comprension","mean"))
    return d,reporte
