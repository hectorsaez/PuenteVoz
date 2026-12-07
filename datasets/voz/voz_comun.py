"""Métricas, audio y presentación compartidos por los notebooks de voz."""

import gc
import hashlib
import io
import json
import math
import os
import platform
import re
import statistics
import sys
import threading
import time
import unicodedata
import wave
from pathlib import Path
from collections import Counter

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display, HTML, Audio

# El generador incluye los adaptadores en una celda anterior.
if "STT" not in globals():
    from modelos_voz import *

INK = "#14243C"; MUTED = "#69798D"; VERDE = "#159A7B"; ROJO = "#DC594F"; GRIS = "#DCE5EE"
PALETA = ["#8694A8", "#2364D2", "#159A7B", "#8B5CF6", "#D97706", "#DC594F"]


def texto_normalizado(s, quitar_tildes=False):
    s = unicodedata.normalize("NFKC", str(s)).casefold()
    if quitar_tildes:
        # Mantener ñ como letra distinta, suprimir marcas acentuales.
        s = s.replace("ñ", "\u0001")
        s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
        s = s.replace("\u0001", "ñ")
    return " ".join(re.sub(r"[^\w]+", " ", s, flags=re.UNICODE).split())


def distancia(a, b):
    anterior = list(range(len(b)+1))
    for i,x in enumerate(a,1):
        actual = [i]
        for j,y in enumerate(b,1):
            actual.append(min(anterior[j]+1,actual[-1]+1,anterior[j-1]+int(x!=y)))
        anterior=actual
    return anterior[-1]


def entidad_normalizada(s):
    # Una dirección dictada puede aparecer escrita con símbolos.
    s=re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]+",
             lambda m:m.group().replace("@"," arroba ").replace("."," punto "),str(s))
    return texto_normalizado(s, quitar_tildes=True)


def acierto_criticos(texto, criticos):
    n=" "+entidad_normalizada(texto)+" "
    aciertos=[any(" "+entidad_normalizada(alt)+" " in n for alt in grupo) for grupo in criticos]
    return sum(aciertos),len(aciertos)


def errores_texto(ref, pred, criticos=()):
    a,b=texto_normalizado(ref),texto_normalizado(pred)
    w,wp=a.split(),b.split()
    c,cp=a.replace(" ",""),b.replace(" ","")
    ec,nc=acierto_criticos(pred,criticos)
    return {"errores_palabras":distancia(w,wp),"palabras_ref":len(w),
            "errores_caracteres":distancia(c,cp),"caracteres_ref":len(c),
            "exacta":a==b,"criticos_correctos":ec,"criticos_total":nc,
            "alucinacion_sin_voz":not bool(a) and bool(b)}


def ruido_snr(x,snr,seed):
    rng=np.random.default_rng(seed)
    ruido=rng.normal(size=len(x)).astype(np.float32)
    rms=float(np.sqrt(np.mean(np.square(x,dtype=np.float64))))
    rms_ruido=float(np.sqrt(np.mean(np.square(ruido,dtype=np.float64))))
    if rms==0: return x.copy()
    y=x+ruido*(rms/(rms_ruido*10**(snr/20)))
    pico=float(np.max(np.abs(y)))
    return (y/max(1.0,pico)).astype(np.float32)


def leer_audio_hf(audio):
    if isinstance(audio,dict):
        if audio.get("bytes") is not None:
            x,sr=leer_audio(audio["bytes"])
        elif audio.get("array") is not None:
            x,sr=audio["array"],audio["sampling_rate"]
        elif audio.get("path") and Path(audio["path"]).is_file():
            x,sr=leer_audio(audio["path"])
        else:
            raise ValueError("El dataset no entregó audio decodificable.")
        return audio_mono(x,sr)
    raise TypeError("Se esperaba audio sin decodificar de Hugging Face.")


def sync(device):
    if device=="cuda":
        import torch
        torch.cuda.synchronize()


try:
    import psutil
    MEMORIA_MODO="RSS muestreado"
    def rss():
        return psutil.Process(os.getpid()).memory_info().rss/2**20
except ImportError:
    import resource
    MEMORIA_MODO="RSS máximo acumulado (fallback)"
    def rss():
        v=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return v/(2**20 if sys.platform=="darwin" else 1024)


class Monitor:
    def __enter__(self):
        self.base=self.pico=rss(); self.fin=threading.Event()
        def observar():
            while not self.fin.wait(.05):
                self.pico=max(self.pico,rss())
        self.hilo=threading.Thread(target=observar,daemon=True); self.hilo.start()
        return self
    def __exit__(self,*args):
        self.fin.set(); self.hilo.join(); self.pico=max(self.pico,rss())


def ratio(a,b): return a/b if b else None
def porc(v): return "—" if v is None or pd.isna(v) else f"{100*v:.1f} %"
def num(v,dec=2,unidad=""):
    return "—" if v is None or pd.isna(v) else (f"{v:,.{dec}f} "+unidad).strip()


def tarjetas(items):
    bloques=[]
    import html
    for k,v in items:
        bloques.append(f'<div style="flex:1;min-width:135px;border:1px solid #DCE5EE;border-top:4px solid #2364D2;border-radius:8px;padding:13px 15px;background:#F7F9FC"><div style="color:#69798D;font-size:12px;font-weight:600">{html.escape(str(k))}</div><div style="color:#14243C;font-size:23px;font-weight:700;margin-top:3px">{html.escape(str(v))}</div></div>')
    display(HTML('<div style="display:flex;flex-wrap:wrap;gap:12px;margin:12px 0">'+''.join(bloques)+'</div>'))


def tabla(df):
    try:
        display(df.style.hide(axis="index").format(na_rep="—").set_table_styles([
            {"selector":"th","props":[("background-color","#14243C"),("color","white"),("padding","8px 11px"),("text-align","left")]},
            {"selector":"td","props":[("padding","8px 11px"),("border-bottom","1px solid #DCE5EE"),("color","#14243C"),("white-space","normal"),("vertical-align","top")]},
            {"selector":"tr:nth-child(even)","props":[("background-color","#F6F8FC")]}]))
    except Exception: display(df)


def estilo():
    plt.rcParams.update({"figure.dpi":125,"savefig.dpi":160,"figure.facecolor":"white","axes.facecolor":"white",
        "axes.axisbelow":True,"font.size":10,"axes.titleweight":"bold","text.color":INK,"axes.labelcolor":MUTED,
        "xtick.color":MUTED,"ytick.color":INK,"grid.color":"#E7EDF3","axes.spines.top":False,
        "axes.spines.right":False,"axes.spines.left":False,"legend.frameon":False})


def encabezado(fig,titulo,subtitulo):
    fig.suptitle(titulo,fontsize=17,fontweight="bold",x=.02,ha="left",y=.99,va="top")
    fig.text(.02,.99-.34/fig.get_figheight(),subtitulo,color=MUTED,fontsize=10,va="top")


def guardar(fig,salida,nombre):
    fig.savefig(salida/nombre,bbox_inches="tight",facecolor="white"); plt.show(); plt.close(fig)


def barras(ax,df,cols,etiquetas,titulo,modelos,nombres,colores,unidad="",pc=False):
    d=df.set_index("modelo"); y=np.arange(len(cols)); ancho=.68/max(1,len(modelos))
    valores={m:pd.to_numeric(d.loc[m,cols],errors="coerce").to_numpy(dtype=float,copy=True)*(100 if pc else 1) for m in modelos}
    finitos=[a for f in valores.values() for a in f if np.isfinite(a)]
    maximo=max(finitos,default=0)
    limite=max(119,maximo*1.35) if pc else maximo*1.4 if maximo>0 else 1
    for j,m in enumerate(modelos):
        for i,x in enumerate(valores[m]):
            yy=y[i]+(j-(len(modelos)-1)/2)*ancho
            if np.isfinite(x):
                ax.barh(yy,x,ancho*.85,color=colores[m])
                texto=f"{x:.1f}%" if pc else f"{x:,.3f}" if abs(x)<1 else f"{x:,.1f}"
                ax.text(x+limite*.015,yy,texto,va="center",fontsize=8)
            else: ax.text(limite*.015,yy,"—",va="center",color=MUTED)
    ax.set_yticks(y,etiquetas); ax.set_ylim(len(cols)-.5,-.5); ax.set_xlim(0,limite)
    ax.set_title(titulo,loc="left",fontsize=12,pad=10); ax.set_xlabel("%" if pc else unidad)
    ax.grid(axis="x"); ax.tick_params(length=0)


def registros(df):
    return json.loads(df.to_json(orient="records",force_ascii=False))


def exportar(salida,resumen):
    import shutil,zipfile
    (salida/"resumen.json").write_text(json.dumps(resumen,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    zip_path=shutil.make_archive(str(salida.resolve()),"zip",root_dir=salida)
    with zipfile.ZipFile(zip_path) as z: assert z.testzip() is None
    print("ZIP verificado:",zip_path)
    print("\nRESUMEN COPIABLE:\n"+json.dumps(resumen,ensure_ascii=False,indent=2,allow_nan=False))
