"""Construye los dos notebooks autocontenidos de evaluación de voz."""
import base64
import gzip
import json
from pathlib import Path
from textwrap import dedent

BASE=Path(__file__).resolve().parent
RAIZ=BASE.parents[1]


class Notebook:
    def __init__(self): self.cells=[]
    def md(self,s):
        self.cells.append({"cell_type":"markdown","metadata":{},"source":dedent(s).strip().splitlines(keepends=True)})
    def code(self,titulo,s):
        source=f'#@title {titulo} {{ display-mode: "form" }}\n'+dedent(s).strip()
        self.cells.append({"cell_type":"code","execution_count":None,"metadata":{"cellView":"form",
            "jupyter":{"source_hidden":True}},"outputs":[],"source":source.splitlines(keepends=True)})
    def common(self):
        self.code("Adaptadores de inferencia STT y TTS",(RAIZ/"shared"/"modelos_voz.py").read_text())
        self.code("Métricas, audio y utilidades",(BASE/"voz_comun.py").read_text())
        raw=base64.b64encode(gzip.compress((BASE/"banco_voz.json").read_bytes(),mtime=0)).decode()
        self.code("Cargar banco de frases incluido",f'''
        import base64,gzip
        raw_banco=gzip.decompress(base64.b64decode("{raw}"))
        banco=json.loads(raw_banco)
        hash_banco=hashlib.sha256(raw_banco).hexdigest()
        assert len({{g["id"] for g in banco["stt"]+banco["tts"]}})==len(banco["stt"])+len(banco["tts"])
        ''')
    def save(self,nombre):
        for i,c in enumerate(self.cells,1): c["id"]=f"voz-{i:02d}"
        nb={"cells":self.cells,"metadata":{"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},
            "language_info":{"name":"python","version":"3.10"},"colab":{"provenance":[]}},
            "nbformat":4,"nbformat_minor":5}
        (RAIZ/"notebooks"/nombre).write_text(json.dumps(nb,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
        print(nombre,len(self.cells),"celdas")


SETUP=dedent('''
def limpiar_ruta(s):
    s=s.strip()
    return s[1:-1].strip() if len(s)>=2 and s[0]==s[-1] and s[0] in ('"', "'") else s
def instalar(paquetes):
    faltantes=[p for modulo,p in paquetes if importlib.util.find_spec(modulo) is None]
    if faltantes and INSTALAR_DEPENDENCIAS:
        try: subprocess.check_call([sys.executable,"-m","pip","install","-q",*faltantes])
        except subprocess.CalledProcessError:
            print("No se pudieron instalar todas las dependencias; se indicarán candidatos bloqueados.")
    elif faltantes:
        print("Dependencias faltantes:",faltantes)
base_paquetes=[("numpy","numpy"),("pandas","pandas"),("matplotlib","matplotlib"),("soundfile","soundfile"),
               ("scipy","scipy"),("psutil","psutil")]
''')


def stt():
    n=Notebook()
    n.md('''
    # PUENTEVOZ
    ### Evaluación de Speech-to-Text

    **Samsung Innovation Campus** · Castellano · Benchmark V1

    | Objetivo | Modelos | Grupo objetivo |
    |---|---|---|
    | Transcripción y conservación de información crítica | Whisper Tiny, Base, Small, Turbo; Wav2Vec2 opcional | **60+ frente a 20–59** |

    Comparamos grabaciones públicas reales con edad autodeclarada, frases específicas de PuenteVoz, ruido y silencio. No se simula la edad. Los audios sintéticos se presentan aparte. Activar GPU en Colab. No se requiere subir archivos para la prueba por defecto.
    ''')
    n.code("Configuración",dedent('''
    import os,sys,subprocess,importlib.util
    from pathlib import Path
    EVALUAR_TINY = True #@param {type:"boolean"}
    EVALUAR_BASE = True #@param {type:"boolean"}
    EVALUAR_SMALL = True #@param {type:"boolean"}
    EVALUAR_TURBO = True #@param {type:"boolean"}
    EVALUAR_WAV2VEC2 = False #@param {type:"boolean"}
    DISPOSITIVO = "auto" #@param ["auto","cpu","cuda"]
    INSTALAR_DEPENDENCIAS = True #@param {type:"boolean"}
    FUENTE_EDAD = "Thermostatic/CommonVoice-17.0-Spanish-Filtered" #@param ["Thermostatic/CommonVoice-17.0-Spanish-Filtered","bookbot/common_voice_23_0_es"]
    USAR_ALTERNATIVA_SI_FALLA = True #@param {type:"boolean"}
    N_POR_GRUPO_EDAD = 30 #@param {type:"integer"}
    SOLO_ACENTO_ESPANA = True #@param {type:"boolean"}
    MAX_CLIPS_POR_LOCUTOR = 2 #@param {type:"integer"}
    MAX_FILAS_EDAD = 16000 #@param {type:"integer"}
    N_CORPUS_GENERAL = 0 #@param {type:"integer"}
    PROBAR_DOMINIO_SINTETICO = True #@param {type:"boolean"}
    PROBAR_RUIDO = True #@param {type:"boolean"}
    SNR_DB = 10.0 #@param {type:"number"}
    SEMILLA = 42 #@param {type:"integer"}
    RUTA_CSV_GRABACIONES = "" #@param {type:"string"}
    RUTA_BETO_AJUSTADO = "" #@param {type:"string"}
    TARIFA_EUR_HORA = -1.0 #@param {type:"number"}
    PETICIONES_ENTRE_RECARGAS = 10000 #@param {type:"integer"}
    SALIDA=Path(os.environ.get("PUENTEVOZ_SALIDA","resultados_stt"))
    MODELOS=[m for m,a in [("tiny",EVALUAR_TINY),("base",EVALUAR_BASE),("small",EVALUAR_SMALL),("turbo",EVALUAR_TURBO),("wav2vec2",EVALUAR_WAV2VEC2)] if a]
    assert MODELOS and N_POR_GRUPO_EDAD>=0 and N_CORPUS_GENERAL>=0 and MAX_FILAS_EDAD>0 and MAX_CLIPS_POR_LOCUTOR>=1 and PETICIONES_ENTRE_RECARGAS>=1
    ''')+SETUP+dedent('''
    RUTA_CSV_GRABACIONES=limpiar_ruta(RUTA_CSV_GRABACIONES)
    RUTA_BETO_AJUSTADO=limpiar_ruta(RUTA_BETO_AJUSTADO)
    paquetes=base_paquetes+[("whisper","openai-whisper")]
    if N_POR_GRUPO_EDAD or N_CORPUS_GENERAL: paquetes+=[("datasets","datasets>=3")]
    if PROBAR_DOMINIO_SINTETICO: paquetes+=[("piper","piper-tts>=1.3"),("huggingface_hub","huggingface_hub")]
    if EVALUAR_WAV2VEC2 or RUTA_BETO_AJUSTADO: paquetes+=[("transformers","transformers>=4.45"),("accelerate","accelerate")]
    instalar(paquetes)
    print("Candidatos:",MODELOS)
    '''))
    n.common()
    n.code("Cargador de corpus y evaluador STT",(BASE/"stt_benchmark.py").read_text())
    n.md('''
    ## 01 · Corpus real: evaluación específica en mayores

    **Fuente principal:** Common Voice 17.0 español, derivado público con edades autodeclaradas y un identificador de locutor que solo se usa internamente para limitar clips por persona. Alternativa: Common Voice 23.0 de Bookbot, sin identificador de locutor. Se intenta usar la partición test; si la fuente no es accesible o falta uno de los grupos de edad, se puede probar automáticamente la alternativa sin mezclar ambos corpus.

    El grupo 60+ incluye las décadas de 60, 70, 80 y 90 años; el control incluye 20–59. Se aplica el mismo límite de duración y filtro de acento. Si no hay suficientes clips de España, se muestran los conteos encontrados. Nunca se rellena con voz sintética. Se puede desactivar el filtro para estudiar otras variedades del español. Son audios leídos y la edad es autodeclarada; no garantizan representatividad ni permiten atribuir causalidad a la edad.

    [Common Voice 17.0](https://huggingface.co/datasets/Thermostatic/CommonVoice-17.0-Spanish-Filtered) · [Alternativa 23.0](https://huggingface.co/datasets/bookbot/common_voice_23_0_es) · [Corpus general HiTZ](https://huggingface.co/datasets/HiTZ/composite_corpus_es_v1.0)
    ''')
    n.code("Preparar audios por edad y condiciones",'''
    muestras=[]; fuentes_info={}; errores_fuentes={}
    if N_POR_GRUPO_EDAD:
        fuentes=[FUENTE_EDAD]+([r for r in CV_REPOS if r!=FUENTE_EDAD] if USAR_ALTERNATIVA_SI_FALLA else [])
        mejor=None
        for repo in fuentes:
            try:
                print("Muestreo por edad:",repo)
                datos,info=corpus_edades(repo,N_POR_GRUPO_EDAD,SOLO_ACENTO_ESPANA,SEMILLA,MAX_FILAS_EDAD,MAX_CLIPS_POR_LOCUTOR)
                minimo=min(info["reales_por_grupo"].values())
                if mejor is None or minimo>mejor[0] or (minimo==mejor[0] and len(datos)>len(mejor[1])):
                    mejor=(minimo,datos,info)
                if minimo>0: break
            except Exception as exc:
                errores_fuentes[repo]=f"{type(exc).__name__}: {exc}"; print("Corpus no disponible:",errores_fuentes[repo])
        if mejor is not None:
            _,datos,info=mejor; muestras.extend(datos); fuentes_info["common_voice"]=info
            print("Muestra real por edad:",info["reales_por_grupo"],"locutores:",info["locutores_observados"])
            if min(info["reales_por_grupo"].values())<N_POR_GRUPO_EDAD: print("Muestra incompleta; revisa filtro y fuente.")
    if N_CORPUS_GENERAL:
        try:
            datos,info=corpus_general(N_CORPUS_GENERAL,SEMILLA); muestras.extend(datos); fuentes_info["hitz"]=info
        except Exception as exc: errores_fuentes["hitz"]=f"{type(exc).__name__}: {exc}"
    if PROBAR_DOMINIO_SINTETICO:
        try:
            datos=dominio_sintetico(banco["stt"]); muestras.extend(datos)
            fuentes_info["dominio_sintetico"]={"n":len(datos),"voz":PIPER_VOZ}
        except Exception as exc:
            errores_fuentes["dominio_sintetico"]=f"{type(exc).__name__}: {exc}"; print("Síntesis no disponible:",errores_fuentes["dominio_sintetico"])
    if RUTA_CSV_GRABACIONES:
        try:
            datos=grabaciones_locales(RUTA_CSV_GRABACIONES,banco["stt"]); muestras.extend(datos); fuentes_info["dominio_grabado"]={"n":len(datos)}
        except Exception as exc: errores_fuentes["dominio_grabado"]=f"{type(exc).__name__}: {exc}"
    if not muestras: raise RuntimeError("No hay audios evaluables. Revisa las fuentes.")
    casos=condiciones_audio(muestras,PROBAR_RUIDO,SNR_DB,SEMILLA)
    assert len({c["id_prueba"] for c in casos})==len(casos)
    df_fuentes=pd.DataFrame([{"Fuente":c["fuente"],"Edad":c["grupo_edad"],"Duracion_s":len(c["audio"])/SR} for c in muestras])
    tarjetas([("Audios originales",len(muestras)),("Mayores reales 60+",sum(c["grupo_edad"]=="60+" for c in muestras)),
        ("Pruebas totales",len(casos)),("Minutos de voz",num(sum(len(c["audio"])/SR for c in muestras)/60,1))])
    tabla(df_fuentes.groupby(["Fuente","Edad"],as_index=False).agg(Clips=("Duracion_s","count"),Segundos=("Duracion_s","sum")).round(1))
    if errores_fuentes: print("Fuentes no evaluadas:",errores_fuentes)
    ''')
    n.md('''
    ### Dominio PuenteVoz y grabación voluntaria

    24 guiones propios con nombres de centros, fechas, cifras, negaciones y las 13 intenciones. Piper genera audio sintético que no representa la voz de mayores. Para una prueba real de dominio, se puede usar un CSV con columnas id_guion, archivo, grupo_edad (60+ o 20-59), junto a sus WAV. Los voluntarios deben consentir y leer exactamente el guion. La prueba con grabaciones privadas se debe hacer preferentemente en el equipo local; en Colab solo utilizar audios públicos o grabaciones con autorización expresa para ese entorno. No pronunciar datos personales reales.
    ''')
    n.code("Guiones y plantilla de grabaciones",'''
    SALIDA.mkdir(parents=True,exist_ok=True)
    tabla(pd.DataFrame([{"ID":g["id"],"Grupo":g["grupo"],"Frase":g["texto"],"Intención":g["intencion"]} for g in banco["stt"]]))
    pd.DataFrame([{"id_guion":g["id"],"archivo":g["id"]+".wav","grupo_edad":"60+"} for g in banco["stt"]]).to_csv(SALIDA/"plantilla_grabaciones.csv",index=False)
    ''')
    n.md('''
    ## 02 · Modelos

    Whisper Tiny (39 M), Base (74 M), Small (244 M) y Turbo (809 M), multilingües, idioma español y transcripción sin pistas de referencia. Wav2Vec2 XLSR-53 ES es opcional; se ajustó en Common Voice, por lo que puede haber solapamiento con datos previamente vistos.

    [Whisper](https://github.com/openai/whisper) · [Wav2Vec2 ES](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-spanish)
    ''')
    n.code("Ejecutar modelos STT",'''
    device=dispositivo_solicitado(DISPOSITIVO)
    import torch
    hardware={"cpu":platform.processor() or platform.machine(),"gpu":torch.cuda.get_device_name(0) if device=="cuda" else None,
              "dispositivo":device,"memoria":MEMORIA_MODO}
    tarjetas([("Dispositivo",device.upper()),("GPU",hardware["gpu"] or "No utilizada"),("Configuraciones",len(MODELOS))])
    filas=[]; costes=[]; errores_modelos={}
    for m in MODELOS:
        print("Evaluando",m,flush=True)
        try:
            ff,cc=ejecutar_stt(m,casos,device); filas.extend(ff); costes.append(cc)
        except Exception as exc:
            errores_modelos[m]=f"{type(exc).__name__}: {exc}"; print("No evaluado:",m,errores_modelos[m])
            gc.collect()
            if device=="cuda": torch.cuda.empty_cache()
    if not filas: raise RuntimeError("Ningún candidato pudo ejecutarse.")
    df_pred=pd.DataFrame(filas); evaluados=[c["modelo"] for c in costes]
    NOMBRES={m:("Wav2Vec2 ES" if m=="wav2vec2" else "Whisper "+m.capitalize()) for m in evaluados}
    COLORES={m:PALETA[i] for i,m in enumerate(evaluados)}
    ''')
    n.md('''
    ## 03 · Exactitud y robustez

    WER/CER: errores de edición divididos por unidades de referencia. Se eliminan puntuación y mayúsculas; se mantienen tildes y cifras. WER puede superar el 100 %. Se evalúan aparte los términos críticos (formas equivalentes anotadas) y las transcripciones espurias en silencio.
    ''')
    n.code("Métricas desglosadas por edad, fuente y ruido",'''
    agregados=[]
    for m in evaluados:
        rs=[r for r in filas if r["modelo"]==m]
        for fuente,edad,cond in sorted({(r["fuente"],r["grupo_edad"],r["condicion"]) for r in rs}):
            ff=[r for r in rs if (r["fuente"],r["grupo_edad"],r["condicion"])==(fuente,edad,cond)]
            agregados.append({"modelo":m,"fuente":fuente,"grupo_edad":edad,"condicion":cond,**resumen_stt(ff)})
    df_metricas=pd.DataFrame(agregados)
    tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Fuente":r.fuente,"Edad":r.grupo_edad,"Condición":r.condicion,"Clips":r.n,
        "WER":porc(r.wer),"CER":porc(r.cer),"Exactas":porc(r.exactas),"Datos críticos":porc(r.criticos),"Errores inferencia":r.errores_inferencia}
        for r in df_metricas.itertuples()]))
    silencio=df_metricas[df_metricas["fuente"]=="sin_voz"]
    if len(silencio):
        print("Silencio y ruido sin habla · transcripciones espurias")
        tabla(silencio[["modelo","sin_voz_n","alucinaciones","errores_inferencia"]])
    ''')
    n.code("Gráficos: mayores y datos críticos",'''
    from matplotlib.patches import Patch
    estilo(); leyenda=[Patch(color=COLORES[m],label=NOMBRES[m]) for m in evaluados]
    edades=df_metricas[(df_metricas["fuente"]=="common_voice") & (df_metricas["condicion"]=="limpio")]
    if not edades.empty:
        cols=[]; df_plot=pd.DataFrame({"modelo":evaluados}).set_index("modelo")
        for edad in ("60+","20-59"):
            part=edades[edades["grupo_edad"]==edad].set_index("modelo")
            if not part.empty: df_plot[edad]=part["wer"]; cols.append(edad)
        fig,axs=plt.subplots(1,2,figsize=(13,4.6))
        encabezado(fig,"Reconocimiento en voces reales","Common Voice · WER y CER: cuanto menor, mejor")
        barras(axs[0],df_plot.reset_index(),cols,cols,"WER por edad",evaluados,NOMBRES,COLORES,pc=True)
        df_plot2=pd.DataFrame({"modelo":evaluados}).set_index("modelo")
        for edad in cols: df_plot2[edad]=edades[edades["grupo_edad"]==edad].set_index("modelo")["cer"]
        barras(axs[1],df_plot2.reset_index(),cols,cols,"CER por edad",evaluados,NOMBRES,COLORES,pc=True)
        fig.legend(handles=leyenda,loc="lower center",ncol=min(4,len(evaluados)))
        fig.subplots_adjust(left=.09,right=.96,bottom=.22,top=.72,wspace=.31)
        guardar(fig,SALIDA,"stt_edad.png")
        if set(cols)=={"60+","20-59"}: tabla(pd.DataFrame([{"Modelo":NOMBRES[m],"Diferencia WER 60+ − control (pp)":num(100*(df_plot.loc[m,"60+"]-df_plot.loc[m,"20-59"]),1)} for m in evaluados]))
    else: print("No hay corpus con edad; no se calcula comparación de mayores.")
    dominio=df_metricas[df_metricas["fuente"]=="dominio_sintetico"]
    if len(dominio):
        condiciones=dominio["condicion"].drop_duplicates().tolist()
        p=dominio.pivot(index="modelo",columns="condicion",values="criticos").reindex(evaluados)
        fig,ax=plt.subplots(figsize=(11,4.6))
        encabezado(fig,"Información crítica de PuenteVoz","Audio sintético · conservación de valores, entidades y negaciones")
        barras(ax,p.reset_index(),condiciones,condiciones,"Acierto de términos críticos",evaluados,NOMBRES,COLORES,pc=True)
        fig.legend(handles=leyenda,loc="lower center",ncol=min(4,len(evaluados)))
        fig.subplots_adjust(left=.18,right=.97,bottom=.22,top=.70)
        guardar(fig,SALIDA,"stt_criticos.png")
    ''')
    n.md('''
    ### Impacto en BETO (opcional)

    Compara el clasificador usando la referencia textual y la transcripción del STT con la misma pregunta anterior. Requiere el checkpoint ajustado, no el BETO base.
    ''')
    n.code("Medir propagación a intenciones",'''
    filas_beto=[]; error_beto=None
    if RUTA_BETO_AJUSTADO and any(r.get("intencion") for r in filas):
        try:
            filas_beto=evaluar_impacto_beto(filas,RUTA_BETO_AJUSTADO,device)
            d=pd.DataFrame(filas_beto)
            tabla(d.groupby(["modelo","fuente","grupo_edad","condicion"],as_index=False).agg(
                casos=("id_prueba","count"),exactitud_referencia=("ref_correcta","mean"),exactitud_stt=("stt_correcta","mean"),perdidas=("perdida_stt","sum")).round(3))
        except Exception as exc:
            error_beto=f"{type(exc).__name__}: {exc}"; print("BETO no evaluado:",error_beto)
    else: print("Evaluación BETO omitida.")
    ''')
    n.md('''
    ## 04 · Coste y errores

    Latencia medida incluyendo la transcripción, no la carga ni el audio de red. RTF es segundos de procesamiento por segundo de audio. No demuestra latencia interactiva completa. Se registran RAM/VRAM, latencia y tamaño.
    ''')
    n.code("Panel de rendimiento",'''
    coste_filas=[]
    for c in costes:
        ff=[r for r in filas if r["modelo"]==c["modelo"]]; s=resumen_stt(ff)
        tiempo1000=sum(r["latencia_ms"] for r in ff)/len(ff)+c["carga_s"]*1000/PETICIONES_ENTRE_RECARGAS
        coste_filas.append({**c,"p50_ms":s["p50_ms"],"p95_ms":s["p95_ms"],"rtf":s["rtf"],"tiempo_1000_s":tiempo1000,
            "coste_1000_eur":tiempo1000*TARIFA_EUR_HORA/3600 if TARIFA_EUR_HORA>=0 else None})
    df_coste=pd.DataFrame(coste_filas)
    tabla(df_coste.round(3))
    fig,axs=plt.subplots(2,2,figsize=(13,7.8))
    encabezado(fig,"Coste del reconocimiento","Mismos audios por modelo · menor es preferible")
    barras(axs[0,0],df_coste,["p50_ms","p95_ms"],["Mediana","P95"],"Latencia",evaluados,NOMBRES,COLORES,"ms")
    barras(axs[0,1],df_coste,["rtf"],["RTF"],"Procesamiento",evaluados,NOMBRES,COLORES,"x tiempo real")
    barras(axs[1,0],df_coste,["ram_incremento_pico_mib","vram_pico_mib"],["RAM","VRAM"],"Memoria",evaluados,NOMBRES,COLORES,"MiB")
    barras(axs[1,1],df_coste,["parametros_mib"],["Parámetros"],"Tamaño en memoria",evaluados,NOMBRES,COLORES,"MiB")
    fig.legend(handles=leyenda,loc="lower center",ncol=min(4,len(evaluados)))
    fig.subplots_adjust(left=.13,right=.97,bottom=.14,top=.82,hspace=.65,wspace=.38)
    guardar(fig,SALIDA,"stt_coste.png")
    ''')
    n.code("Inspeccionar errores representativos",'''
    fallos=df_pred[(~df_pred["exacta"]) & (df_pred["palabras_ref"]>0)].copy()
    fallos["wer_caso"]=fallos["errores_palabras"]/fallos["palabras_ref"]
    muestra=pd.concat([fallos[fallos["modelo"]==m].sort_values("wer_caso",ascending=False).head(6) for m in evaluados])
    if len(muestra): tabla(muestra[["modelo","fuente","grupo_edad","condicion","referencia","prediccion","wer_caso"]].round(3))
    criticos=df_pred[df_pred["criticos_total"]>df_pred["criticos_correctos"]]
    if len(criticos): tabla(criticos[["modelo","condicion","referencia","prediccion","criticos_total","criticos_correctos"]].head(20))
    ''')
    n.md('''
    ## 05 · Exportación y decisión

    Se exportan predicciones, métricas y gráficos, no audios públicos ni identificadores de locutor. Priorizar WER y pérdida de términos críticos en 60+, errores ante silencio y rendimiento. El mejor promedio general no garantiza la mejor experiencia de mayores.
    ''')
    n.code("Guardar informe STT",'''
    df_metricas.to_csv(SALIDA/"metricas_por_fuente_edad.csv",index=False)
    df_pred.to_csv(SALIDA/"predicciones.csv",index=False)
    df_coste.to_csv(SALIDA/"costes.csv",index=False)
    if filas_beto: pd.DataFrame(filas_beto).to_csv(SALIDA/"impacto_beto.csv",index=False)
    resumen={"banco":banco["version"],"sha256_banco":hash_banco,"configuracion":{
        "modelos":MODELOS,"semilla":SEMILLA,"snr_db":SNR_DB if PROBAR_RUIDO else None,"n_por_edad":N_POR_GRUPO_EDAD,
        "fuente_edad":FUENTE_EDAD,"solo_espana":SOLO_ACENTO_ESPANA,"cap_locutor":MAX_CLIPS_POR_LOCUTOR,
        "tarifa_eur_hora":TARIFA_EUR_HORA if TARIFA_EUR_HORA>=0 else None},
        "hardware":hardware,"fuentes":fuentes_info,"errores_fuentes":errores_fuentes,"errores_modelos":errores_modelos,
        "metricas":registros(df_metricas),"costes":registros(df_coste),"error_beto":error_beto}
    exportar(SALIDA,resumen)
    ''')
    n.save("PuenteVoz_benchmark_STT.ipynb")


def tts():
    n=Notebook()
    n.md('''
    # PUENTEVOZ
    ### Evaluación de Text-to-Speech

    **Samsung Innovation Campus** · Síntesis local en español · Benchmark V1

    | Objetivo | Candidatos | Grupo objetivo |
    |---|---|---|
    | Voz comprensible, natural y rápida | Piper es_ES, Kokoro, MMS-TTS | **Personas mayores (60+)** |

    Se generan 18 respuestas idénticas con las voces preentrenadas. No se clonan voces ni se utilizan datos personales. La calidad perceptiva se evalúa mediante escucha humana voluntaria; no se inventan puntuaciones a partir de métricas automáticas.
    ''')
    n.code("Configuración",dedent('''
    import os,sys,subprocess,importlib.util,shutil
    from pathlib import Path
    EVALUAR_PIPER = True #@param {type:"boolean"}
    EVALUAR_KOKORO = True #@param {type:"boolean"}
    EVALUAR_MMS = True #@param {type:"boolean"}
    VOZ_KOKORO = "em_alex" #@param ["em_alex","ef_dora","em_santa"]
    DISPOSITIVO = "auto" #@param ["auto","cpu","cuda"]
    INSTALAR_DEPENDENCIAS = True #@param {type:"boolean"}
    REPETICIONES = 2 #@param {type:"integer"}
    EVALUAR_PROXY_ASR = True #@param {type:"boolean"}
    MODELO_WHISPER_PROXY = "small" #@param ["base","small","turbo"]
    SEMILLA = 42 #@param {type:"integer"}
    MOSTRAR_MUESTRAS_CIEGAS = True #@param {type:"boolean"}
    SEMILLA_ORDEN_ESCUCHA = 1 #@param {type:"integer"}
    RUTA_CSV_VALORACIONES = "" #@param {type:"string"}
    TARIFA_EUR_HORA = -1.0 #@param {type:"number"}
    PETICIONES_ENTRE_RECARGAS = 10000 #@param {type:"integer"}
    SALIDA=Path(os.environ.get("PUENTEVOZ_SALIDA","resultados_tts"))
    MODELOS=[m for m,a in [("piper",EVALUAR_PIPER),("kokoro",EVALUAR_KOKORO),("mms",EVALUAR_MMS)] if a]
    assert MODELOS and REPETICIONES>=1 and PETICIONES_ENTRE_RECARGAS>=1
    ''')+SETUP+dedent('''
    RUTA_CSV_VALORACIONES=limpiar_ruta(RUTA_CSV_VALORACIONES)
    paquetes=base_paquetes
    if EVALUAR_PIPER: paquetes+=[("piper","piper-tts>=1.3"),("huggingface_hub","huggingface_hub")]
    if EVALUAR_KOKORO: paquetes+=[("kokoro","kokoro>=0.9.4")]
    if EVALUAR_MMS: paquetes+=[("transformers","transformers>=4.45,<5")]
    if EVALUAR_PROXY_ASR: paquetes+=[("whisper","openai-whisper")]
    instalar(paquetes)
    if EVALUAR_KOKORO and not shutil.which("espeak-ng") and INSTALAR_DEPENDENCIAS and sys.platform.startswith("linux"):
        try: subprocess.check_call(["apt-get","-qq","-y","install","espeak-ng"])
        except subprocess.CalledProcessError: print("No se pudo instalar espeak-ng; Kokoro puede quedar bloqueado.")
    print("Candidatos:",MODELOS)
    '''))
    n.common()
    n.code("Adaptadores TTS y evaluación",(BASE/"tts_benchmark.py").read_text())
    n.md('''
    ## 01 · Candidatos y licencias

    | Modelo/voz | Motivación | Dispositivo |
    |---|---|---|
    | Piper davefx | Español de España, inferencia ONNX, referencia ligera | CPU |
    | Kokoro 82M, em_alex | Alternativa compacta con voces en español | CPU/GPU |
    | MMS-TTS Spanish | Modelo VITS independiente, referencia de investigación | CPU/GPU |

    Piper actual usa GPLv3; la ficha davefx indica dataset CC0. Kokoro declara pesos Apache 2.0. MMS utiliza CC-BY-NC-4.0, por lo que queda como comparación de investigación. Revisar las licencias concretas y las condiciones antes de distribuir el producto.

    [Piper API](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md) · [Voz davefx](https://huggingface.co/rhasspy/piper-voices/blob/main/es/es_ES/davefx/medium/MODEL_CARD) · [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) · [MMS-TTS Spanish](https://huggingface.co/facebook/mms-tts-spa)
    ''')
    n.code("Banco de respuestas de PuenteVoz",'''
    casos=banco["tts"]
    tarjetas([("Respuestas",len(casos)),("Candidatos",len(MODELOS)),("Repeticiones",REPETICIONES),
              ("Hechos críticos",sum(len(c["criticos"]) for c in casos))])
    tabla(pd.DataFrame([{"ID":g["id"],"Grupo":g["grupo"],"Texto":g["texto"]} for g in casos]))
    ''')
    n.md('''
    ## 02 · Síntesis

    Se carga y calienta cada modelo una sola vez. Cada frase se sintetiza las veces configuradas, se mide la señal y se guarda un audio válido representativo. Se normaliza su pico para escucha, sin cambiar duración o ritmo.
    ''')
    n.code("Generar audios y medir recursos",'''
    SALIDA.mkdir(parents=True,exist_ok=True)
    device=dispositivo_solicitado(DISPOSITIVO)
    import torch
    hardware={"cpu":platform.processor() or platform.machine(),"gpu":torch.cuda.get_device_name(0) if device=="cuda" else None,
        "dispositivo_neuronal":device,"memoria":MEMORIA_MODO}
    filas=[]; costes=[]; audios={}; errores_modelos={}
    for m in MODELOS:
        print("Sintetizando con",m,flush=True)
        try:
            ff,cc,aa=ejecutar_tts(m,casos,device,VOZ_KOKORO,REPETICIONES,SALIDA,SEMILLA)
            filas.extend(ff); costes.append(cc); audios[m]=aa
        except Exception as exc:
            errores_modelos[m]=f"{type(exc).__name__}: {exc}"; print("No evaluado:",m,errores_modelos[m])
            gc.collect()
            if device=="cuda": torch.cuda.empty_cache()
    if not filas: raise RuntimeError("No se pudo ejecutar ningún candidato.")
    df_sintesis=pd.DataFrame(filas); evaluados=[c["modelo"] for c in costes]
    NOMBRES={"piper":"Piper davefx","kokoro":"Kokoro "+VOZ_KOKORO,"mms":"MMS-TTS ES"}
    COLORES={m:PALETA[i] for i,m in enumerate(evaluados)}
    tarjetas([("Modelos evaluados",f"{len(evaluados)}/{len(MODELOS)}"),
              ("Audios guardados",sum(len(a) for a in audios.values())),
              ("Síntesis válidas",int(df_sintesis["audio_valido"].sum()))])
    ''')
    n.md('''
    ## 03 · Inteligibilidad automática (proxy)

    Un Whisper fijo transcribe los audios generados por todos los TTS; se compara con el texto de entrada mediante WER, CER y conservación de términos críticos. Una síntesis ausente cuenta como transcripción vacía (no se omite de la comparación). Penaliza también diferencias de escritura como números pronunciados/dígitos. **No equivale a MOS, naturalidad, comprensión humana ni a una evaluación de personas mayores.**
    ''')
    n.code("Evaluar con STT de referencia",'''
    proxy=[]; error_proxy=None
    if EVALUAR_PROXY_ASR:
        try: proxy=evaluar_proxy_asr(audios,casos,MODELO_WHISPER_PROXY,device)
        except Exception as exc:
            error_proxy=f"{type(exc).__name__}: {exc}"; print("Evaluador ASR no disponible:",error_proxy)
    else: print("Proxy ASR desactivado.")
    df_metricas=pd.DataFrame([{"modelo":m,**resumen_tts([f for f in filas if f["modelo"]==m],[f for f in proxy if f["modelo"]==m])} for m in evaluados])
    tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Síntesis válidas":porc(r.audio_valido),"Audios proxy":r.proxy_n,
        "WER proxy":porc(r.proxy_wer),"CER proxy":porc(r.proxy_cer),"Términos críticos":porc(r.proxy_criticos),
        "Ritmo estimado (palabras/min)":num(r.palabras_min_mediana,1)} for r in df_metricas.itertuples()]))
    ''')
    n.code("Visualizar calidad técnica",'''
    from matplotlib.patches import Patch
    estilo(); leyenda=[Patch(color=COLORES[m],label=NOMBRES[m]) for m in evaluados]
    fig,axs=plt.subplots(1,2,figsize=(13,4.7))
    encabezado(fig,"Calidad técnica de la síntesis","Los resultados ASR son una aproximación, no una valoración humana")
    barras(axs[0],df_metricas,["proxy_wer","proxy_cer"],["WER proxy","CER proxy"],"Errores de transcripción",evaluados,NOMBRES,COLORES,pc=True)
    barras(axs[1],df_metricas,["audio_valido","proxy_criticos"],["Audio válido","Términos críticos"],"Validez e información",evaluados,NOMBRES,COLORES,pc=True)
    fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados))
    fig.subplots_adjust(left=.13,right=.97,bottom=.22,top=.72,wspace=.48)
    guardar(fig,SALIDA,"tts_calidad.png")
    ''')
    n.md('''
    ## 04 · Escucha ciega con personas mayores

    Participantes voluntarios de **60+**, y si es posible un grupo de control de 20–59. Orientativamente 3–5 personas por grupo para una primera prueba de usabilidad, sin afirmar representatividad estadística. No registrar nombres, edad exacta, voz ni datos personales; usar identificador pseudónimo y grupo etario.

    Cada participante escucha las mismas seis frases generadas por todos los candidatos en orden aleatorio. No mostrar el texto ni el modelo. Pedir que explique o repita lo que entendió. El facilitador contrasta con la clave y registra:

    | Métrica | Escala |
    |---|---|
    | Claridad | 1 muy difícil – 5 muy clara |
    | Naturalidad | 1 muy artificial – 5 muy natural |
    | Ritmo | 1 inadecuado – 5 adecuado |
    | Comprensión | 0 información clave incorrecta/incompleta, 1 correcta |

    Permitir descansos y detener la prueba. Mantener el volumen cómodo y el entorno comparables. Variar el orden entre participantes para reducir familiaridad. No generar puntuaciones si todavía no se han realizado sesiones reales.
    ''')
    n.code("Preparar y reproducir muestras ciegas",'''
    clave_escucha=panel_ciego({m:a for m,a in audios.items() if a},casos,SEMILLA,SALIDA)
    if clave_escucha:
        pd.DataFrame(clave_escucha).to_csv(SALIDA/"clave_facilitador.csv",index=False)
        pd.DataFrame([{"evaluador_id":"","grupo_edad":"","codigo":r["codigo"],"claridad":"","naturalidad":"","ritmo":"","comprension":""}
                      for r in clave_escucha]).to_csv(SALIDA/"plantilla_valoraciones.csv",index=False)
        print("Clips ciegos:",len(clave_escucha),"· La clave es solo para el facilitador.")
        if MOSTRAR_MUESTRAS_CIEGAS:
            import random
            orden=list(clave_escucha); random.Random(SEMILLA_ORDEN_ESCUCHA).shuffle(orden)
            for r in orden:
                print(r["codigo"]); display(Audio(filename=r["archivo"]))
    else: print("No hay frases comunes de escucha. Revisa los errores de síntesis.")
    ''')
    n.code("Importar valoraciones reales de escucha (opcional)",'''
    df_humana=None; df_ratings=None; error_ratings=None
    if RUTA_CSV_VALORACIONES:
        try:
            if not clave_escucha: raise ValueError("No hay clave para asociar las valoraciones.")
            df_ratings,df_humana=evaluar_valoraciones(RUTA_CSV_VALORACIONES,clave_escucha)
            if len(df_humana):
                tabla(df_humana.round(3))
                print("Se incluyen solo evaluaciones completas por frase y participante.")
                grupos_escucha=list(df_humana["grupo_edad"].unique())
                fig,axs=plt.subplots(1,len(grupos_escucha),figsize=(6.6*len(grupos_escucha),4.7),squeeze=False)
                encabezado(fig,"Comprensión y calidad percibida","Valoraciones reales · puntuación media por participante (escala 1–5)")
                for ax,g in zip(axs.ravel(),grupos_escucha):
                    d=df_humana[df_humana["grupo_edad"]==g].set_index("modelo").reindex(evaluados).reset_index()
                    barras(ax,d,["claridad","naturalidad","ritmo"],["Claridad","Naturalidad","Ritmo"],g,
                           evaluados,NOMBRES,COLORES,"puntuación / 5")
                    ax.set_xlim(0,6)
                fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados))
                fig.subplots_adjust(left=.18,right=.97,bottom=.22,top=.72,wspace=.50)
                guardar(fig,SALIDA,"tts_escucha_humana.png")
            else: print("Sin bloques completos comparables.")
        except Exception as exc:
            error_ratings=f"{type(exc).__name__}: {exc}"; print("Valoraciones no importadas:",error_ratings)
    else: print("Pendiente: no se han recogido puntuaciones humanas. Rellena la plantilla y proporciona el CSV.")
    ''')
    n.md('''
    ## 05 · Coste computacional

    RTF se calcula sobre segundos de audio generados. Para el producto interesan latencia p95, memoria y que las respuestas empiecen pronto; la prueba mide síntesis completa, no tiempo hasta primer fragmento (streaming). Piper se ejecuta en CPU; los demás pueden usar GPU.
    ''')
    n.code("Panel de latencia, velocidad y memoria",'''
    df_coste=pd.DataFrame(costes).merge(df_metricas[["modelo","p50_ms","p95_ms","rtf"]],on="modelo",validate="one_to_one")
    df_coste["tiempo_1000_s"]=[float(df_sintesis[df_sintesis["modelo"]==r.modelo]["latencia_ms"].mean())+(r.carga_s+r.calentamiento_s)*1000/PETICIONES_ENTRE_RECARGAS for r in df_coste.itertuples()]
    df_coste["coste_1000_eur"]=df_coste["tiempo_1000_s"]*TARIFA_EUR_HORA/3600 if TARIFA_EUR_HORA>=0 else None
    tabla(df_coste.round(3))
    fig,axs=plt.subplots(2,2,figsize=(13,7.8))
    encabezado(fig,"Coste de síntesis","Mismos textos · CPU/GPU según candidato")
    barras(axs[0,0],df_coste,["p50_ms","p95_ms"],["Mediana","P95"],"Latencia",evaluados,NOMBRES,COLORES,"ms")
    barras(axs[0,1],df_coste,["rtf"],["RTF"],"Velocidad",evaluados,NOMBRES,COLORES,"x tiempo real")
    barras(axs[1,0],df_coste,["ram_incremento_pico_mib","vram_pico_mib"],["RAM","VRAM"],"Memoria",evaluados,NOMBRES,COLORES,"MiB")
    barras(axs[1,1],df_coste,["parametros_mib","onnx_mib"],["Tensores","Archivo ONNX"],"Tamaño de modelo",evaluados,NOMBRES,COLORES,"MiB")
    fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados))
    fig.subplots_adjust(left=.14,right=.97,bottom=.14,top=.82,hspace=.65,wspace=.43)
    guardar(fig,SALIDA,"tts_coste.png")
    ''')
    n.md('''
    ## 06 · Diagnóstico y exportación

    Se incluyen WAV, métricas, gráficos, plantilla de valoraciones y clave de escucha (solo para facilitadores). No se generan puntuaciones humanas si no existen datos. El resumen de texto se puede copiar si falla la descarga del ZIP.
    ''')
    n.code("Revisar errores del reconocimiento proxy",'''
    if proxy:
        df_proxy=pd.DataFrame(proxy)
        d=df_proxy[~df_proxy["exacta"]].copy(); d["wer_caso"]=d["errores_palabras"]/d["palabras_ref"]
        if len(d): tabla(pd.concat([d[d["modelo"]==m].sort_values("wer_caso",ascending=False).head(5) for m in evaluados])[["modelo","id","referencia","prediccion","wer_caso"]].round(3))
        crit=df_proxy[df_proxy["criticos_total"]>df_proxy["criticos_correctos"]]
        if len(crit): tabla(crit[["modelo","id","referencia","prediccion","criticos_total","criticos_correctos"]].head(18))
    ''')
    n.code("Guardar informe TTS",'''
    df_sintesis.to_csv(SALIDA/"sintesis.csv",index=False)
    df_metricas.to_csv(SALIDA/"metricas.csv",index=False)
    df_coste.to_csv(SALIDA/"costes.csv",index=False)
    if proxy: pd.DataFrame(proxy).to_csv(SALIDA/"proxy_asr.csv",index=False)
    if df_humana is not None: df_humana.to_csv(SALIDA/"valoraciones_agregadas.csv",index=False)
    resumen={"banco":banco["version"],"sha256_banco":hash_banco,"hardware":hardware,
      "configuracion":{"modelos":MODELOS,"voz_kokoro":VOZ_KOKORO,"voz_piper":PIPER_VOZ,
        "semilla":SEMILLA,"repeticiones":REPETICIONES,"proxy_asr":MODELO_WHISPER_PROXY if EVALUAR_PROXY_ASR else None,
        "tarifa_eur_hora":TARIFA_EUR_HORA if TARIFA_EUR_HORA>=0 else None},
      "metricas":registros(df_metricas),"costes":registros(df_coste),
      "valoraciones_humanas":registros(df_humana) if df_humana is not None else None,
      "errores_modelos":errores_modelos,"error_proxy":error_proxy,"error_valoraciones":error_ratings,
      "n_muestras_ciegas":len(clave_escucha)}
    exportar(SALIDA,resumen)
    ''')
    n.md('''
    ### Decisión

    No seleccionar únicamente por velocidad o WER proxy. Interesa que mayores comprendan negaciones, fechas, precios y confirmaciones con tranquilidad. Elegir voz apropiada y consistente y repetir la prueba con usuarios reales antes de integrar.
    ''')
    n.save("PuenteVoz_benchmark_TTS.ipynb")


if __name__=="__main__":
    stt(); tts()
