"""Construye el benchmark autocontenido del extractor de PuenteVoz."""

import base64
import gzip
import hashlib
import json
from pathlib import Path
from textwrap import dedent

BASE = Path(__file__).resolve().parent
RAIZ = BASE.parents[1]
EXTRACTOR = RAIZ / "services" / "intent" / "src" / "extractor.py"
CELDAS = []


def md(contenido):
    CELDAS.append({"cell_type":"markdown","metadata":{},"source":dedent(contenido).strip().splitlines(keepends=True)})


def code(titulo, contenido):
    source = f'#@title {titulo} {{ display-mode: "form" }}\n' + dedent(contenido).strip()
    CELDAS.append({"cell_type":"code","execution_count":None,"metadata":{"cellView":"form",
                   "jupyter":{"source_hidden":True}},"outputs":[],"source":source.splitlines(keepends=True)})


def snapshot(ruta):
    return base64.b64encode(gzip.compress(ruta.read_bytes(),mtime=0)).decode("ascii")


md('''
# PUENTEVOZ
### Evaluación del extractor de información contextual

**Samsung Innovation Campus** · Benchmark V2 · Castellano

| Entrada | Candidatos | Salida | Evaluación |
|---|---|---|---|
| Transcripción + intención BETO + contexto | Reglas · NuExtract3 · NuExtract 2.0 (2B) | Filtros o dato esperado, con abstención | Calidad · coste · errores de integración |

El clasificador BETO decide qué pretende el usuario. El extractor identifica **qué información aporta**. No concede permisos, no guarda datos ni envía formularios.

El notebook contiene todos los casos, el directorio de centros y la referencia determinista. Los modelos neuronales requieren sus pesos; para la prueba opcional con BETO se requiere su checkpoint ajustado.

> **Protocolo:** 77 casos de prueba nuevos, separados de los 62 casos de desarrollo de las reglas. Las peticiones y valores son sintéticos. No modificar reglas ni prompts usando los errores de este test y después presentar el mismo banco como independiente.

**Recorrido:** Configuración → Banco → Candidatos → Evaluación → Calidad → Coste → Diagnóstico → Exportación.
''')

code("Configuración del benchmark", '''
import os, sys, importlib.util, importlib.metadata, subprocess
from pathlib import Path

EVALUAR_REGLAS = True #@param {type:"boolean"}
EVALUAR_NUEXTRACT3 = True #@param {type:"boolean"}
EVALUAR_NUEXTRACT_2B = True #@param {type:"boolean"}
DISPOSITIVO = "auto" #@param ["auto", "cuda", "cpu"]
INSTALAR_DEPENDENCIAS = True #@param {type:"boolean"}
PERMITIR_DESCARGAR_MODELOS = True #@param {type:"boolean"}
MAX_TOKENS = 256 #@param {type:"integer"}
# Déjalo en 0 para evaluar el banco completo; otro valor es solo prueba rápida.
LIMITE_CASOS = 0 #@param {type:"integer"}
# Campo opcional: deja el cuadro completamente vacío si aún no tienes el BETO ajustado.
RUTA_BETO_AJUSTADO = "" #@param {type:"string"}
# -1 desactiva el cálculo económico.
TARIFA_SERVIDOR_EUR_HORA = -1.0 #@param {type:"number"}
PETICIONES_ENTRE_RECARGAS = 10000 #@param {type:"integer"}
SALIDA = Path(os.environ.get("PUENTEVOZ_SALIDA","resultados_extraccion"))

MODELOS = [m for m,activo in [("reglas",EVALUAR_REGLAS),("nuextract3",EVALUAR_NUEXTRACT3),("nuextract2",EVALUAR_NUEXTRACT_2B)] if activo]
RUTA_BETO_AJUSTADO = RUTA_BETO_AJUSTADO.strip()
if len(RUTA_BETO_AJUSTADO)>=2 and RUTA_BETO_AJUSTADO[0]==RUTA_BETO_AJUSTADO[-1] and RUTA_BETO_AJUSTADO[0] in ('"', "'"):
    RUTA_BETO_AJUSTADO = RUTA_BETO_AJUSTADO[1:-1].strip()
# Verificación local sin descargar pesos.
if os.environ.get("PUENTEVOZ_TEST_REGLAS_ONLY")=="1":
    MODELOS=["reglas"]; RUTA_BETO_AJUSTADO=""; INSTALAR_DEPENDENCIAS=False
    PERMITIR_DESCARGAR_MODELOS=False

assert MODELOS and MAX_TOKENS>=64 and LIMITE_CASOS>=0 and PETICIONES_ENTRE_RECARGAS>=1
dependencias={"numpy":"numpy","pandas":"pandas","matplotlib":"matplotlib","psutil":"psutil"}
faltantes=[p for m,p in dependencias.items() if importlib.util.find_spec(m) is None]
if any(m!="reglas" for m in MODELOS) or RUTA_BETO_AJUSTADO:
    try:
        version_transformers=importlib.metadata.version("transformers")
    except importlib.metadata.PackageNotFoundError:
        version_transformers=""
    if not version_transformers.startswith("5."):
        faltantes += ["transformers>=5,<6"]
    for m,p in [("accelerate","accelerate>=1,<2"),("PIL","pillow>=10")]:
        if importlib.util.find_spec(m) is None: faltantes.append(p)
if faltantes and INSTALAR_DEPENDENCIAS:
    try: subprocess.check_call([sys.executable,"-m","pip","install","-q",*faltantes])
    except subprocess.CalledProcessError:
        print("No se pudieron instalar todas las dependencias; los modelos no disponibles se identificarán.")
print("Modelos:",", ".join(MODELOS))
print("BETO:", "configurado" if RUTA_BETO_AJUSTADO else "no configurado; solo modo intención anotada")
''')

md('''
## 01 · Banco de prueba

Este banco de 77 ejemplos contiene solicitudes de actividades, preferencias, respuestas que aportan datos, correcciones, ambigüedades e intenciones que no deben activar extracción. En total, 50 valores esperados. Las etiquetas incluyen la respuesta correcta y el estado esperado.

Se reserva el banco de desarrollo original para comprobar el no solapamiento literal. La evaluación principal utiliza solo la V2.
''')

code("Preparar visualizaciones", '''
import base64, gzip, hashlib, csv, io, json, html
from datetime import date
from collections import Counter
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
try:
    from IPython.display import display, HTML
    HAY_IPYTHON=True
except ImportError:
    HAY_IPYTHON=False
    def display(x): print(x)

INK="#14243C"; MUTED="#69798D"; VERDE="#159A7B"; ROJO="#DC594F"; GRIS="#DCE5EE"
COLORES={"reglas":"#8694A8","nuextract3":"#2364D2","nuextract2":"#159A7B"}
def porcentaje(x): return "—" if x is None or pd.isna(x) else f"{100*x:.1f} %"
def numero(x,dec=2,unidad=""):
    return "—" if x is None or pd.isna(x) else (f"{x:,.{dec}f} "+unidad).strip()
def tarjetas(items):
    if not HAY_IPYTHON:
        print(" | ".join(f"{t}: {v}" for t,v in items)); return
    b=[]
    for t,v in items:
        b.append(f'<div style="flex:1;min-width:145px;border:1px solid #DCE5EE;border-top:4px solid #2364D2;border-radius:8px;padding:13px 15px;background:#F7F9FC"><div style="color:#69798D;font-size:12px;font-weight:600">{html.escape(str(t))}</div><div style="color:#14243C;font-size:23px;font-weight:700;margin-top:3px">{html.escape(str(v))}</div></div>')
    display(HTML('<div style="display:flex;flex-wrap:wrap;gap:12px;margin:12px 0">'+''.join(b)+'</div>'))
def tabla(df):
    if HAY_IPYTHON:
        try:
            display(df.style.hide(axis="index").format(na_rep="—").set_table_styles([
                {"selector":"th","props":[("background-color","#14243C"),("color","white"),("padding","8px 11px"),("text-align","left")]},
                {"selector":"td","props":[("padding","8px 11px"),("border-bottom","1px solid #DCE5EE"),("color","#14243C"),("white-space","normal"),("vertical-align","top")]},
                {"selector":"tr:nth-child(even)","props":[("background-color","#F6F8FC")]}]))
            return
        except Exception: pass
    display(df)
''')

code("Cargar y verificar las instantáneas incluidas", f'''
BANCO_EMBEBIDO = "{snapshot(BASE/"benchmark_extraccion_v2.json")}"
DESARROLLO_EMBEBIDO = "{snapshot(BASE/"benchmark_extraccion_v1.json")}"
CENTROS_EMBEBIDOS = "{snapshot(BASE.parent/"actividades"/"cmapm_centros.csv")}"
def decodificar(s): return gzip.decompress(base64.b64decode(s))
raw_banco=decodificar(BANCO_EMBEBIDO)
banco=json.loads(raw_banco)
desarrollo=json.loads(decodificar(DESARROLLO_EMBEBIDO))
centros={{int(r["centro_id"]):r["nombre"] for r in csv.DictReader(io.StringIO(decodificar(CENTROS_EMBEBIDOS).decode("utf-8")))}}
fecha=date.fromisoformat(banco["fecha_referencia"])
todos=banco["casos"]
assert len({{c["id"] for c in todos}})==len(todos)
assert not ({{c["texto"] for c in todos}} & {{c["texto"] for c in desarrollo["casos"]}}), "Solapamiento con desarrollo"
assert LIMITE_CASOS<=len(todos)
casos=todos[:LIMITE_CASOS] if LIMITE_CASOS else todos
hash_banco=hashlib.sha256(raw_banco).hexdigest()
hash_centros=hashlib.sha256(decodificar(CENTROS_EMBEBIDOS)).hexdigest()
hash_reglas="{hashlib.sha256(EXTRACTOR.read_bytes()).hexdigest()}"
hash_evaluador="{hashlib.sha256((BASE/"benchmark_extractores.py").read_bytes()).hexdigest()}"
tarjetas([("Consultas evaluadas",len(casos)),("Valores esperados",sum(len(c.get("datos",{{}}))+len(c.get("filtros",{{}})) for c in casos)),("Centros oficiales",len(centros)),("Casos de desarrollo excluidos",len(desarrollo["casos"]))])
tabla(pd.DataFrame([{{"Grupo":k.replace("_"," ").title(),"Consultas":v}} for k,v in Counter(c["grupo"] for c in casos).items()]))
if LIMITE_CASOS: print("MODO PRUEBA RÁPIDA: subconjunto no representativo.")
''')

md('''
## 02 · Candidatos y protocolo

- **Reglas contextuales:** versión V1 congelada. Diccionarios, expresiones regulares y validación de formatos.
- **NuExtract3:** extractor de salida estructurada sin ajuste fino; recibe la pregunta, petición, intención, campo esperado y plantillas de tipos.
- **NuExtract 2.0 (2B):** alternativa neuronal más ligera, misma información y protocolo.

Los modelos neuronales usan una barrera de alcance común, generación determinista y validación estricta del JSON y valores. Se distingue el resultado emitido del resultado bruto inválido; no se repara una salida para mejorar las métricas.

La intención anotada aísla la extracción. Con el checkpoint de BETO, repetimos los mismos casos con su intención predicha para medir la propagación de errores. El campo esperado sigue siendo información de estado del servidor. La barrera de 0,8 es provisional y no se ajusta con la prueba.

**Métricas:** exactitud del caso completo (estado + todos los valores), precisión/recall/F1 de campos, decisiones sin valores correctas, campos extra, valores erróneos, omisiones, extracciones indebidas y validez del esquema.
''')

code("Referencia determinista (implementación congelada)", EXTRACTOR.read_text(encoding="utf-8"))
code("Adaptadores neuronales, validador y medición", (BASE/"benchmark_extractores.py").read_text(encoding="utf-8"))
code("Auditar el protocolo y los formatos", '''
for c in todos:
    assert c["intencion"] in TODAS_INTENCIONES and c["estado"] in ESTADOS
    valores=bruto_de_resultado(c)
    assert bool(valores)==(c["estado"]=="extraido")
    for (g,k),v in valores.items():
        assert k in (FILTROS if g=="filtros" else DATOS_ADMITIDOS) and valor_valido(k,v,centros,fecha), (c["id"],k)
        if g=="datos": assert k==c["campo_esperado"]
assert set(c["intencion"] for c in todos)==TODAS_INTENCIONES
valida=validar_neuronal('{"estado":"extraido","datos":{"edad":71}}',"datos",{"edad":"integer"},centros,fecha)
assert valida[2] and valida[0]["datos"]["edad"]==71
for salida in ['no es JSON','{"estado":"extraido","datos":{"edad":71,"edad":72}}',
               '{"estado":"extraido","datos":{"dni":"00000001A"}}',
               '{"estado":"extraido","datos":{"edad":999}}',
               '{"estado":"aclaracion","datos":{"edad":71}}']:
    assert not validar_neuronal(salida,"datos",{"edad":"integer"},centros,fecha)[2]
tarjetas([("Conjunto de prueba","Verificado"),("13 intenciones","Incluidas"),("Validación estricta","Superada")])
''')

md('''
## 03 · Predicciones de BETO (opcional)

Sin el checkpoint ajustado no se estima el rendimiento del flujo completo: se evalúa únicamente la extracción con las etiquetas correctas. El modelo base de BETO no sustituye al clasificador entrenado.
''')

code("Preparar dispositivo y, si está disponible, ejecutar BETO", '''
import platform
dispositivo="cpu"
error_dispositivo=None
if any(m!="reglas" for m in MODELOS) or RUTA_BETO_AJUSTADO:
    try:
        import torch
        disponible=torch.cuda.is_available()
        if DISPOSITIVO=="cuda" and not disponible:
            error_dispositivo="Se ha solicitado CUDA, pero no está disponible."
        dispositivo="cuda" if disponible and DISPOSITIVO!="cpu" else "cpu"
    except ImportError:
        error_dispositivo="No se encuentra PyTorch."
hardware={"plataforma":platform.platform(),"cpu":platform.processor() or platform.machine(),
          "nucleos":os.cpu_count(),"dispositivo_neuronal":dispositivo,
          "gpu":torch.cuda.get_device_name(0) if dispositivo=="cuda" else None,
          "memoria_modo":MEMORIA_MODO}
tarjetas([("CPU",hardware["cpu"]),("GPU",hardware["gpu"] or "No utilizada"),("Dispositivo neuronal",dispositivo.upper())])
if dispositivo=="cpu" and any(m!="reglas" for m in MODELOS):
    print("Aviso: la inferencia neuronal en CPU puede tardar mucho. Se recomienda un runtime GPU.")
predicciones_beto=None; info_beto=None; error_beto=None
if RUTA_BETO_AJUSTADO:
    try:
        if error_dispositivo: raise RuntimeError(error_dispositivo)
        predicciones_beto,info_beto=predecir_beto(casos,RUTA_BETO_AJUSTADO,dispositivo)
        tarjetas([("Exactitud BETO",porcentaje(info_beto["exactitud_intencion"])),
                  ("Latencia mediana BETO",numero(info_beto["latencia_mediana_ms"],2,"ms"))])
    except Exception as exc:
        error_beto=f"{type(exc).__name__}: {exc}"
        print("BETO no evaluado:",error_beto)
else:
    print("Modo BETO omitido: deja el campo vacío o indica la ruta de su checkpoint ajustado.")
''')

md('''
## 04 · Ejecución de modelos

Cada modelo se carga una sola vez, se calienta con una consulta excluida del test y se ejecuta de forma secuencial. Los modelos no disponibles se registran como tales, sin inventar sus resultados; los errores por petición se penalizan. Para los modelos neuronales se distinguen los casos resueltos por reglas de alcance de los que realmente llaman a la red neuronal.
''')

code("Ejecutar el benchmark", '''
filas=[]; costes=[]; errores_modelos={}
for m in MODELOS:
    print("Evaluando",NOMBRES[m],"…",flush=True)
    try:
        if m!="reglas" and error_dispositivo: raise RuntimeError(error_dispositivo)
        ff,cc=ejecutar_modelo(m,casos,centros,fecha,dispositivo,PERMITIR_DESCARGAR_MODELOS,MAX_TOKENS,predicciones_beto)
        filas.extend(ff); costes.append(cc)
    except Exception as exc:
        errores_modelos[m]=f"{type(exc).__name__}: {exc}"
        print("No evaluado:",NOMBRES[m],errores_modelos[m])
        gc.collect()
        if dispositivo=="cuda": torch.cuda.empty_cache()
if not filas:
    raise RuntimeError("Ningún candidato pudo ejecutarse.")
df_predicciones=pd.DataFrame(filas)
evaluados=[c["modelo"] for c in costes]
resumen_filas=[]
for m in evaluados:
    for modo in sorted({r["modo"] for r in filas if r["modelo"]==m}):
        ff=[r for r in filas if r["modelo"]==m and r["modo"]==modo]
        c=resumen(ff)
        c.update(modelo=m,modo=modo)
        resumen_filas.append(c)
df_metricas=pd.DataFrame(resumen_filas)
df_coste=pd.DataFrame(costes)
tarjetas([("Candidatos evaluados",f"{len(evaluados)}/{len(MODELOS)}"),
          ("Predicciones",len(filas)),("Modos",len(df_metricas["modo"].unique()))])
''')

md('''
## 05 · Calidad del extractor

La precisión mide qué proporción de valores emitidos coincide con la referencia; el recall mide los valores objetivo recuperados. Un valor incorrecto cuenta tanto como falso positivo como falso negativo. La exactitud por caso exige estado y campos completamente correctos.
''')

code("Resumen de calidad y decisión", '''
v=df_metricas[df_metricas["modo"]=="anotada"]
tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Modo":"BETO real" if r.modo=="beto" else "Intención anotada",
    "Casos exactos":porcentaje(r.exactitud),"Precisión":porcentaje(r.precision),"Recall":porcentaje(r.recall),
    "F1":porcentaje(r.f1),"Campos correctos":f"{r.campos_correctos}/{r.campos_esperados}",
    "Indebidas":r.extracciones_indebidas,"Esquema válido":porcentaje(r.esquema_valido)}
    for r in df_metricas.itertuples()]))
tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Modo":r.modo,"Campos extra":r.campos_inventados,
    "Valores incorrectos":r.valores_erroneos,"Campos omitidos":r.campos_omitidos,
    "Campos extra antes de validar":r.campos_inventados_brutos,
    "Extracciones indebidas brutas":r.extracciones_indebidas_brutas,
    "Decisión sin valores correcta":porcentaje(r.decision_sin_valores_correcta),"Llamadas neuronales":r.llamadas_modelo}
    for r in df_metricas.itertuples()]))
print("Los errores de formato se penalizan en exactitud y esquema. Una salida inválida vacía no se cuenta como abstención correcta.")
''')

code("Visualizar calidad y errores por grupo", '''
from matplotlib.patches import Patch
SALIDA.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({"figure.dpi":125,"savefig.dpi":160,"figure.facecolor":"white","axes.facecolor":"white",
    "axes.axisbelow":True,"font.size":10,"axes.titleweight":"bold","text.color":INK,"axes.labelcolor":MUTED,
    "xtick.color":MUTED,"ytick.color":INK,"grid.color":"#E7EDF3","axes.spines.top":False,
    "axes.spines.right":False,"axes.spines.left":False,"legend.frameon":False})
leyenda=[Patch(color=COLORES[m],label=NOMBRES[m]) for m in evaluados]
def encabezado(fig,titulo,subtitulo):
    fig.suptitle(titulo,fontsize=17,fontweight="bold",x=.02,ha="left",y=.99,va="top")
    fig.text(.02,.99-.34/fig.get_figheight(),subtitulo,color=MUTED,fontsize=10,va="top")
def guardar(fig,nombre):
    fig.savefig(SALIDA/nombre,bbox_inches="tight",facecolor="white"); plt.show(); plt.close(fig)
def barras(ax,df,cols,etiquetas,titulo,unidad="",pc=False):
    df=df.set_index("modelo")
    y=np.arange(len(cols)); ancho=.68/len(evaluados)
    datos={m:pd.to_numeric(df.loc[m,cols],errors="coerce").to_numpy(dtype=float,copy=True)*(100 if pc else 1) for m in evaluados}
    finitos=[a for f in datos.values() for a in f if np.isfinite(a)]
    limite=119 if pc else max(finitos)*1.4 if finitos and max(finitos)>0 else 1
    for j,m in enumerate(evaluados):
        for i,x in enumerate(datos[m]):
            yy=y[i]+(j-(len(evaluados)-1)/2)*ancho
            if np.isfinite(x):
                ax.barh(yy,x,ancho*.85,color=COLORES[m])
                texto=f"{x:.1f}%" if pc else f"{x:,.3f}" if abs(x)<1 else f"{x:,.1f}"
                ax.text(x+limite*.015,yy,texto,va="center",fontsize=9)
            else: ax.text(limite*.015,yy,"—",va="center",color=MUTED)
    ax.set_yticks(y,etiquetas); ax.set_ylim(len(cols)-.5,-.5); ax.set_xlim(0,limite)
    if pc: ax.set_xticks([0,25,50,75,100])
    ax.set_title(titulo,loc="left",fontsize=12,pad=10); ax.set_xlabel("%" if pc else unidad)
    ax.grid(axis="x"); ax.tick_params(length=0)

fig,axs=plt.subplots(1,2,figsize=(13,5.2))
encabezado(fig,"Calidad de la extracción","Intención anotada · misma prueba para todos los candidatos")
barras(axs[0],v,["precision","recall","f1"],["Precisión","Recall","F1"],"Coincidencia exacta de campos",pc=True)
barras(axs[1],v,["exactitud","exactitud_estado","decision_sin_valores_correcta","esquema_valido"],
       ["Casos exactos","Estado correcto","Sin valores correcto","Esquema válido"],"Calidad de la decisión",pc=True)
fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados),bbox_to_anchor=(.5,.015))
fig.subplots_adjust(left=.11,right=.97,bottom=.18,top=.75,wspace=.50)
guardar(fig,"calidad_extraccion.png")

grupos=list(dict.fromkeys(c["grupo"] for c in casos))
por_grupo=[]
for m in evaluados:
    row={"modelo":m}
    for grupo in grupos:
        rr=[r for r in filas if r["modelo"]==m and r["modo"]=="anotada" and r["grupo"]==grupo]
        row[grupo]=resumen(rr)["exactitud"]
    por_grupo.append(row)
fig,ax=plt.subplots(figsize=(11,4.7))
encabezado(fig,"Robustez por tipo de petición","Exactitud del caso completo · intención anotada")
barras(ax,pd.DataFrame(por_grupo),grupos,[g.replace("_"," ").title() for g in grupos],"Casos exactos por grupo",pc=True)
fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados),bbox_to_anchor=(.5,.01))
fig.subplots_adjust(left=.23,right=.97,bottom=.18,top=.73)
guardar(fig,"calidad_por_grupo.png")
''')

md('''
## 06 · Propagación de errores de BETO

Solo aparece si se ha ejecutado el clasificador ajustado. Compara los mismos ejemplos con la intención anotada y con la predicción real, manteniendo el campo esperado. No mide la transcripción STT.
''')

code("Comparar el flujo condicionado por BETO", '''
if predicciones_beto is None:
    print("No hay predicciones reales de BETO; no se presenta una evaluación integrada.")
else:
    filas_comp=[]
    for m in evaluados:
        r=df_metricas[df_metricas["modelo"]==m].set_index("modo")
        a,b=r.loc["anotada"],r.loc["beto"]
        filas_comp.append({"Modelo":NOMBRES[m],"Exactitud anotada":porcentaje(a["exactitud"]),
            "Exactitud con BETO":porcentaje(b["exactitud"]),"Diferencia (pp)":numero(100*(b["exactitud"]-a["exactitud"]),1),
            "F1 anotada":porcentaje(a["f1"]),"F1 con BETO":porcentaje(b["f1"]),
            "Indebidas con BETO":int(b["extracciones_indebidas"])})
    tabla(pd.DataFrame(filas_comp))
    df_beto=pd.DataFrame([{"ID":c["id"],"Intención esperada":c["intencion"],
        "Predicha":predicciones_beto[c["id"]][0],"Confianza":porcentaje(predicciones_beto[c["id"]][1])}
        for c in casos if predicciones_beto[c["id"]][0]!=c["intencion"]])
    if len(df_beto): tabla(df_beto)
''')

md('''
## 07 · Coste computacional

La carga e inferencia se miden en el dispositivo disponible. El p95 refleja las consultas más lentas. La latencia neuronal de llamadas efectivas excluye las decisiones resueltas por la barrera previa. La RAM y VRAM son picos del proceso durante cada ejecución; la RAM puede usar un máximo acumulado si falta psutil. No son medidas de concurrencia ni del sistema PuenteVoz completo.
''')

code("Panel de coste y estimación económica", '''
coste_filas=[]
for c in costes:
    ff=[r for r in filas if r["modelo"]==c["modelo"] and r["modo"]=="anotada"]
    t=np.array([r["latencia_ms"] for r in ff])
    llamadas=[r["latencia_ms"] for r in ff if r["llamada_modelo"]]
    segundos_1000=float(t.mean())+(c["carga_s"]+c["calentamiento_s"])*1000/PETICIONES_ENTRE_RECARGAS
    coste_filas.append({**c,"p50_ms":float(np.percentile(t,50)),"p95_ms":float(np.percentile(t,95)),
        "p50_llamada_ms":float(np.median(llamadas)) if llamadas else None,"consultas_s":1000/float(t.mean()),
        "tiempo_1000_s":segundos_1000,"coste_1000_eur":segundos_1000*TARIFA_SERVIDOR_EUR_HORA/3600 if TARIFA_SERVIDOR_EUR_HORA>=0 else None})
df_coste=pd.DataFrame(coste_filas)
tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Dispositivo":r.dispositivo.upper(),
    "P50":numero(r.p50_ms,3,"ms"),"P95":numero(r.p95_ms,3,"ms"),
    "P50 llamada IA":numero(r.p50_llamada_ms,2,"ms"),"Consultas/s":numero(r.consultas_s,1),
    "Tiempo / 1.000":numero(r.tiempo_1000_s,2,"s"),"Coste / 1.000":numero(r.coste_1000_eur,4,"€")}
    for r in df_coste.itertuples()]))
fig,axs=plt.subplots(2,2,figsize=(13,7.4))
encabezado(fig,"Coste del extractor","Inferencia secuencial · incluir carga y memoria para elegir el candidato")
barras(axs[0,0],df_coste,["p50_ms","p95_ms"],["Mediana","Percentil 95"],"Latencia por consulta","ms")
barras(axs[0,1],df_coste,["carga_s","calentamiento_s"],["Carga","Calentamiento"],"Inicialización","s")
barras(axs[1,0],df_coste,["ram_incremento_pico_mib","vram_pico_mib"],["Incremento RAM","Pico VRAM"],"Memoria","MiB")
barras(axs[1,1],df_coste,["parametros_mib"],["Parámetros"],"Tamaño en memoria","MiB")
fig.legend(handles=leyenda,loc="lower center",ncol=len(evaluados),bbox_to_anchor=(.5,.04))
fig.text(.02,.015,"—: no medido/no aplicable. La carga inicial puede incluir la descarga de pesos.",color=MUTED,fontsize=9)
fig.subplots_adjust(left=.14,right=.97,bottom=.16,top=.82,hspace=.70,wspace=.50)
guardar(fig,"coste_extraccion.png")
''')

md('''
## 08 · Diagnóstico y exportación

Los errores permiten identificar formatos, ambigüedades o tipos que requieren trabajo. No se debe cambiar el modelo usando estos casos y volver a declarar el banco independiente.
''')

code("Inspeccionar errores", '''
fallos=df_predicciones[~df_predicciones["exacto"]]
tarjetas([("Casos no exactos",len(fallos)),("Extracciones indebidas",int(df_predicciones["extraccion_indebida"].sum())),
          ("Salidas inválidas",int((~df_predicciones["esquema_valido"]).sum()))])
if fallos.empty: print("No se han observado errores en las configuraciones ejecutadas.")
else:
    muestra=[]
    for model in evaluados:
        muestra.append(fallos[fallos["modelo"]==model].head(12))
    z=pd.concat(muestra)
    tabla(pd.DataFrame([{"Modelo":NOMBRES[r.modelo],"Modo":r.modo,"Petición":r.texto,"Campo":r.campo_esperado or "—",
       "Esperado":r.estado_esperado+" · "+r.esperado,"Obtenido":r.estado_predicho+" · "+r.predicho,
       "Error":r.error or "—"} for r in z.itertuples()]))
    print("Se exportan todas las predicciones, no solo los ejemplos mostrados.")
''')

code("Exportar CSV, JSON, imágenes y ZIP", '''
import shutil
SALIDA.mkdir(parents=True,exist_ok=True)
df_metricas.to_csv(SALIDA/"metricas_extraccion.csv",index=False)
df_predicciones.to_csv(SALIDA/"predicciones_extraccion.csv",index=False)
df_coste.to_csv(SALIDA/"coste_extraccion.csv",index=False)
def registros(df): return json.loads(df.to_json(orient="records",force_ascii=False))
salida_resumen={"version_banco":banco["version"],"sha256_banco":hash_banco,"sha256_centros":hash_centros,
                "sha256_reglas":hash_reglas,"sha256_evaluador":hash_evaluador,"repositorios":REPOS,
                "configuracion":{"modelos":MODELOS,"limite":LIMITE_CASOS,"max_tokens":MAX_TOKENS,
                   "dispositivo":DISPOSITIVO,"tarifa_eur_hora":TARIFA_SERVIDOR_EUR_HORA if TARIFA_SERVIDOR_EUR_HORA>=0 else None,
                   "peticiones_entre_recargas":PETICIONES_ENTRE_RECARGAS},
                "casos":len(casos),"hardware":hardware,"metricas":registros(df_metricas),
                "coste":registros(df_coste),"beto":info_beto,"error_beto":error_beto,"errores_modelos":errores_modelos}
(SALIDA/"resumen_extraccion.json").write_text(json.dumps(salida_resumen,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
ruta_zip=shutil.make_archive(str(SALIDA.resolve()),"zip",root_dir=SALIDA)
print("ZIP validable y listo:",ruta_zip)
import zipfile
with zipfile.ZipFile(ruta_zip) as z: assert z.testzip() is None
# Colab anterior tuvo problemas de descarga. Se imprime el resumen para copiarlo
# directamente en el chat si la interfaz no deja descargar el archivo.
print("\nRESUMEN COPIABLE:\n"+json.dumps(salida_resumen,ensure_ascii=False,indent=2,allow_nan=False))
'''.replace('+"\n",encoding', '+"\\n",encoding').replace('print("\nRESUMEN COPIABLE:\n"+','print("\\nRESUMEN COPIABLE:\\n"+'))

md('''
### Conclusión

Seleccionar el extractor por precisión, recall, exactitud y capacidad de abstenerse, teniendo en cuenta la latencia y los recursos. Para PuenteVoz los valores personales, requisitos explícitos y errores de autorización tienen un coste especial. La calidad aislada de extracción no garantiza el rendimiento del diálogo real.

La siguiente evaluación debe incluir transcripciones representativas y un test nuevo cuando se modifiquen reglas, prompts o modelos.
''')


def main():
    for i,c in enumerate(CELDAS,1):
        c["id"]=f"extraccion-{i:02d}"
    nb={"cells":CELDAS,"metadata":{"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},
        "language_info":{"name":"python","version":"3.10"},"colab":{"provenance":[]}},
        "nbformat":4,"nbformat_minor":5}
    ruta=RAIZ/"notebooks"/"PuenteVoz_benchmark_extractor.ipynb"
    ruta.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(ruta.name,len(CELDAS),"celdas")


if __name__=="__main__":
    main()
