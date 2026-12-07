"""Genera un notebook autocontenido del benchmark municipal."""

import base64
import gzip
import json
from pathlib import Path
from textwrap import dedent


BASE = Path(__file__).resolve().parent
CELDAS = []


def md(contenido):
    CELDAS.append({"cell_type": "markdown", "metadata": {}, "source": dedent(contenido).strip().splitlines(keepends=True)})


def code(contenido):
    CELDAS.append({"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": dedent(contenido).strip().splitlines(keepends=True)})


def snapshot(ruta):
    return base64.b64encode(gzip.compress(ruta.read_bytes(), mtime=0)).decode("ascii")


md('''
# PUENTEVOZ
### Evaluación del motor de recomendación

**Samsung Innovation Campus** · Prototipo CMAPM · Benchmark V2

---

| Objetivo | Modelos | Fuente | Ejecución |
|---|---|---|---|
| Relevancia, abstención y coste | TF-IDF · E5-small | CMAPM de València | Google Colab · CPU/GPU |

Este notebook es autocontenido. Ejecuta las celdas en orden para generar el informe comparativo, las visualizaciones y los archivos de resultados. La configuración inicial permite elegir modelos, dispositivo y criterios de abstención.

> **Criterio de evaluación:** calibración independiente del test. El ranking de referencia no habilita inscripciones cerradas. Las peticiones son sintéticas y los resultados no representan todavía una evaluación con usuarios reales.

**Recorrido:** Datos → Metodología → Ejecución → Resultados → Validación operativa → Diagnóstico → Coste → Exportación.
''')

code('''
# Configuración editable desde el formulario de Colab.
import os, sys, importlib.util, subprocess
from pathlib import Path

EVALUAR_TFIDF = True #@param {type:"boolean"}
EVALUAR_E5 = True #@param {type:"boolean"}
DISPOSITIVO_E5 = "auto" #@param ["auto", "cpu", "cuda"]
INSTALAR_FALTANTES = True #@param {type:"boolean"}
PRECISION_MIN_CALIBRACION = 0.90 #@param {type:"number"}
MAX_TASA_ACEPTACION_NEGATIVAS = 0.10 #@param {type:"number"}
REPETICIONES_LATENCIA = 2 #@param {type:"integer"}
# Una tarifa negativa desactiva la estimación económica.
TARIFA_SERVIDOR_EUR_HORA = -1.0 #@param {type:"number"}
TARIFA_EUR_HORA = TARIFA_SERVIDOR_EUR_HORA if TARIFA_SERVIDOR_EUR_HORA >= 0 else None
PETICIONES_ENTRE_RECARGAS = 10000 #@param {type:"integer"}
RUTA_CATALOGO = "" #@param {type:"string"}
RUTA_BENCHMARK = "" #@param {type:"string"}
SALIDA = Path(os.environ.get("PUENTEVOZ_SALIDA", "resultados_recomendador"))
MODELOS = [b for b, activo in (("tfidf",EVALUAR_TFIDF),("e5",EVALUAR_E5)) if activo]

# Permite verificar el notebook sin descargar E5 en un entorno local sin red.
if os.environ.get("PUENTEVOZ_TEST_TFIDF_ONLY") == "1":
    MODELOS = ["tfidf"]
    INSTALAR_FALTANTES = False
    REPETICIONES_LATENCIA = 1

assert MODELOS, "Selecciona al menos un modelo"
assert REPETICIONES_LATENCIA >= 1 and PETICIONES_ENTRE_RECARGAS >= 1
assert 0 <= PRECISION_MIN_CALIBRACION <= 1 and 0 <= MAX_TASA_ACEPTACION_NEGATIVAS <= 1
dependencias = {"numpy":"numpy", "sklearn":"scikit-learn", "pandas":"pandas", "matplotlib":"matplotlib"}
if "e5" in MODELOS:
    dependencias.update({"torch":"torch", "sentence_transformers":"sentence-transformers"})
if INSTALAR_FALTANTES:
    dependencias["psutil"] = "psutil"
faltantes = [paquete for modulo, paquete in dependencias.items() if importlib.util.find_spec(modulo) is None]
if faltantes and INSTALAR_FALTANTES:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *faltantes])
elif faltantes:
    print("Dependencias no disponibles:", faltantes)
print("Configuración preparada · Modelos:", ", ".join(MODELOS))
''')

md('''
## 01 · Datos y protocolo

El catálogo y el banco de pruebas están incluidos. Si se proporciona una versión actualizada, se utilizará en su lugar. El conjunto de calibración fija los umbrales; el conjunto de prueba se reserva para medir su generalización. Los hashes se conservan en la exportación para garantizar la trazabilidad.
''')

code('''
import base64, gzip, hashlib, json, unicodedata, html
from collections import Counter
from datetime import date
from urllib.parse import urlparse
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
try:
    from IPython.display import display, HTML
    HAY_IPYTHON = True
except ImportError:
    HAY_IPYTHON = False
    def display(x): print(x.to_string(index=False) if isinstance(x, pd.DataFrame) else x)

NOMBRES_MODELO = {"tfidf":"TF-IDF", "e5":"E5-small"}
COLORES_MODELO = {"tfidf":"#8694A8", "e5":"#2364D2"}
INK = "#14243C"; MUTED = "#69798D"; VERDE = "#159A7B"; ROJO = "#DC594F"; GRIS = "#DCE5EE"

def tarjetas(items):
    if not HAY_IPYTHON:
        print(" | ".join(f"{t}: {v}" for t,v in items)); return
    bloques = []
    for titulo,valor in items:
        bloques.append(f'<div style="flex:1;min-width:130px;border:1px solid #DCE5EE;border-top:4px solid #2364D2;border-radius:8px;padding:13px 15px;background:#F7F9FC"><div style="color:#69798D;font-size:12px;font-weight:600">{html.escape(str(titulo))}</div><div style="color:#14243C;font-size:25px;font-weight:700;margin-top:3px">{html.escape(str(valor))}</div></div>')
    display(HTML('<div style="display:flex;flex-wrap:wrap;gap:12px;margin:12px 0">'+''.join(bloques)+'</div>'))

def mostrar_tabla(df, formatos=None):
    try:
        style = (df.style.format(formatos or {}, na_rep="—").hide(axis="index")
            .set_table_styles([{"selector":"th", "props":[("background-color","#14243C"),("color","white"),("font-weight","600"),("text-align","left"),("padding","9px 12px")]},
                {"selector":"td", "props":[("padding","8px 12px"),("border-bottom","1px solid #E5EAF0"),("color","#14243C"),("white-space","normal"),("vertical-align","top")]},
                {"selector":"tr:nth-child(even)","props":[("background-color","#F6F8FC")]}]))
        if HAY_IPYTHON: display(style)
        else: display(df)
    except Exception:
        display(df)

def porcentaje(x): return "—" if x is None or pd.isna(x) else f"{100*x:.1f} %"
def numero(x,unidad="",dec=2): return "—" if x is None or pd.isna(x) else f"{x:,.{dec}f} {unidad}".strip()

DOMINIOS_PROTOTIPO = {"www.valencia.es"}

def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c)).strip()

def cargar_json(ruta_explicita, candidatos, snapshot_embebido):
    opciones = [Path(ruta_explicita)] if ruta_explicita else [Path(p) for p in candidatos]
    for ruta in opciones:
        if ruta.is_file():
            raw = ruta.read_bytes()
            return json.loads(raw), str(ruta.resolve()), hashlib.sha256(raw).hexdigest()
    if ruta_explicita:
        raise FileNotFoundError(ruta_explicita)
    raw = gzip.decompress(base64.b64decode(snapshot_embebido))
    return json.loads(raw), "instantánea incluida en el notebook", hashlib.sha256(raw).hexdigest()
''')

code(f'''
CATALOGO_EMBEBIDO = "{snapshot(BASE.parent / 'actividades' / 'catalogo_cmapm.json')}"
BENCHMARK_EMBEBIDO = "{snapshot(BASE / 'benchmark_recomendador_cmapm_v1.json')}"

catalogo, origen_catalogo, hash_catalogo = cargar_json(RUTA_CATALOGO, ["catalogo_cmapm.json", "datasets/actividades/catalogo_cmapm.json", "../actividades/catalogo_cmapm.json", "/content/catalogo_cmapm.json"], CATALOGO_EMBEBIDO)
benchmark, origen_benchmark, hash_benchmark = cargar_json(RUTA_BENCHMARK, ["benchmark_recomendador_cmapm_v1.json", "datasets/recomendacion/benchmark_recomendador_cmapm_v1.json", "/content/benchmark_recomendador_cmapm_v1.json"], BENCHMARK_EMBEBIDO)
casos = []
for grupo in benchmark["grupos"]:
    for split in ("calibracion", "prueba"):
        for i, peticion in enumerate(grupo[split], 1):
            casos.append({{"id": f"{{split}}_{{grupo['tipo']}}_{{i}}", "split": split, "peticion": peticion, "esperadas": [grupo["tipo"]], "filtros": {{}}}})
for i, caso in enumerate(benchmark["casos_adicionales"], 1):
    casos.append({{"id": f"extra_{{i:03d}}", "filtros": {{}}, **caso}})
fecha_snapshot = max(a["fecha_verificacion"] for a in catalogo)
datos_info = {{"catalogo": origen_catalogo, "sha256_catalogo": hash_catalogo, "benchmark": origen_benchmark, "sha256_benchmark": hash_benchmark, "fecha_snapshot": fecha_snapshot, "version_benchmark": benchmark["version"]}}
tarjetas([("Ofertas del catálogo",len(catalogo)),("Tipos de actividad",len({{a["actividad_tipo_id"] for a in catalogo}})),("Consultas del benchmark",len(casos)),("Instantánea",fecha_snapshot)])
mostrar_tabla(pd.DataFrame([{{"Partición": "Calibración" if s=="calibracion" else "Prueba", "Con respuesta": sum(c["split"]==s and bool(c["esperadas"]) for c in casos), "Sin respuesta": sum(c["split"]==s and not c["esperadas"] for c in casos), "Con filtros":sum(c["split"]==s and bool(c["filtros"]) for c in casos)}} for s in ("calibracion", "prueba")]))
print("Estados de inscripción:", " · ".join(f"{{k}}: {{v}}" for k,v in Counter(a["estado_inscripcion"] for a in catalogo).items()))
print("Versión del benchmark:", benchmark["version"])
''')

md('''
### Validación de datos

Se comprueban IDs y fuentes, particiones sin peticiones duplicadas y compatibilidad de las anotaciones. Las ofertas del mismo tipo se agrupan para evitar duplicar las alternativas.
''')

code('''
def compatible_ubicacion(a, filtros):
    if filtros.get("municipio") and normalizar(a["municipio"]) != normalizar(filtros["municipio"]): return False
    if filtros.get("centro_id") is not None and a.get("centro_id") != filtros["centro_id"]: return False
    if filtros.get("centro") and normalizar(a.get("centro_nombre") or "") != normalizar(filtros["centro"]): return False
    if filtros.get("fecha_actividad") and a.get("fecha_inicio") != filtros["fecha_actividad"]: return False
    return True

tipos_catalogo = {a["actividad_tipo_id"] for a in catalogo}
assert len({a["id"] for a in catalogo}) == len(catalogo), "IDs de oferta duplicados"
assert len({c["id"] for c in casos}) == len(casos), "IDs de petición duplicados"
assert len({normalizar(c["peticion"]) for c in casos}) == len(casos), "Peticiones duplicadas"
for a in catalogo:
    assert a["origen"] == "web" and urlparse(a["url_fuente"]).scheme == "https" and urlparse(a["url_fuente"]).hostname in DOMINIOS_PROTOTIPO
    assert a["estado_inscripcion"] in {"abierta", "cerrada", "proxima", "desconocida"}
    date.fromisoformat(a["fecha_verificacion"])
for c in casos:
    assert c["split"] in {"calibracion", "prueba"}
    assert set(c["esperadas"]) <= tipos_catalogo
    compatibles = {a["actividad_tipo_id"] for a in catalogo if compatible_ubicacion(a,c["filtros"])}
    if c["esperadas"]: assert set(c["esperadas"]) <= compatibles, f"Anotación incompatible: {c['peticion']}"
    if c.get("tipo_solicitado"): assert c["tipo_solicitado"] not in compatibles, f"Negativo mal anotado: {c['peticion']}"
for split in ("calibracion", "prueba"):
    assert set.union(set(), *(set(c["esperadas"]) for c in casos if c["split"] == split)) == tipos_catalogo, "Faltan tipos en una partición"
tarjetas([("Integridad del catálogo","OK"),("Etiquetas y filtros","OK"),("Particiones independientes","OK")])
''')

md('''
## 02 · Metodología

- **TF-IDF:** representación de n-gramas de palabras y caracteres, como en la referencia inicial del proyecto.
- **E5-small multilingüe:** embeddings congelados con los prefijos `query:` y `passage:`; similitud coseno de vectores normalizados.

Se utiliza la misma representación de actividades que el recomendador del proyecto. Los campos desconocidos permanecen desconocidos. La evaluación de relevancia agrupa resultados por tipo y aplica los filtros de ubicación, pero ignora la vigencia. Así no se atribuye al modelo la inexistencia actual de inscripciones abiertas. Las puntuaciones coseno no son probabilidades.
''')

code('''
import time, gc, platform, threading, math

def texto_actividad(a):
    partes = [a["nombre"], f"Categoría: {a['categoria']}", a["descripcion"], f"Modalidad: {a['modalidad']}", f"Municipio: {a['municipio']}"]
    for campo, etiqueta in (("zona","Zona"), ("centro_nombre","Centro"), ("direccion_sede","Dirección de la sede"), ("destino_actividad","Destino"), ("fecha_inicio","Fecha")):
        if a.get(campo): partes.append(f"{etiqueta}: {a[campo]}")
    if a.get("horarios"): partes.append("Horario: " + ", ".join(a["horarios"]))
    if a.get("accesibilidad"): partes.append("Accesibilidad: " + ", ".join(a["accesibilidad"]))
    if a.get("precio_euros") is not None: partes.append("Gratuita" if a["precio_euros"]==0 else f"Precio: {a['precio_euros']} euros")
    return ". ".join(partes)

textos = [texto_actividad(a) for a in catalogo]
MODELO_E5 = "intfloat/multilingual-e5-small"

def elegir_dispositivo():
    if DISPOSITIVO_E5 == "cpu": return "cpu"
    import torch
    if DISPOSITIVO_E5 == "cuda" and not torch.cuda.is_available(): raise RuntimeError("GPU solicitada, pero no disponible")
    return "cuda" if torch.cuda.is_available() else "cpu"

def sincronizar(dispositivo):
    if dispositivo == "cuda":
        import torch
        torch.cuda.synchronize()

class ModeloRanking:
    def __init__(self, backend):
        self.backend = backend
        self.dispositivo = elegir_dispositivo() if backend == "e5" else "cpu"
        self.parametros_mb = None
        self.n_parametros = None
        sincronizar(self.dispositivo)
        t = time.perf_counter()
        if backend == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.pipeline import FeatureUnion
            self.modelo = FeatureUnion([("palabras", TfidfVectorizer(ngram_range=(1,2), strip_accents="unicode")), ("caracteres", TfidfVectorizer(analyzer="char_wb",ngram_range=(3,5),strip_accents="unicode"))])
        elif backend == "e5":
            from sentence_transformers import SentenceTransformer
            self.modelo = SentenceTransformer(MODELO_E5, device=self.dispositivo, trust_remote_code=False)
            self.n_parametros = sum(p.numel() for p in self.modelo.parameters())
            self.parametros_mb = sum(p.numel()*p.element_size() for p in self.modelo.parameters()) / (1024**2)
        else: raise ValueError(backend)
        sincronizar(self.dispositivo)
        self.carga_s = time.perf_counter()-t
        t = time.perf_counter()
        if backend == "tfidf":
            self.indice = self.modelo.fit_transform(textos)
            self.indice_mb = sum(x.nbytes for x in (self.indice.data,self.indice.indices,self.indice.indptr))/(1024**2)
        else:
            self.indice = self.modelo.encode(["passage: "+x for x in textos], batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
            self.indice_mb = self.indice.nbytes/(1024**2)
        sincronizar(self.dispositivo)
        self.index_s = time.perf_counter()-t
        self.dimension = int(self.indice.shape[1])

    def puntuar(self, peticion):
        if self.backend == "tfidf":
            from sklearn.metrics.pairwise import cosine_similarity
            return cosine_similarity(self.modelo.transform([peticion]), self.indice)[0]
        vector = self.modelo.encode(["query: "+peticion], batch_size=1, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)[0]
        return self.indice @ vector

def ranking_referencia(modelo, caso, k=3):
    puntuaciones = modelo.puntuar(caso["peticion"])
    orden = np.argsort(-puntuaciones, kind="stable")
    tipos_vistos = set()
    top = []
    for i in orden:
        a = catalogo[int(i)]
        if not compatible_ubicacion(a, caso["filtros"]): continue
        tipo = a["actividad_tipo_id"]
        if tipo in tipos_vistos: continue
        tipos_vistos.add(tipo)
        top.append({"tipo":tipo,"id":a["id"],"centro":a.get("centro_nombre"),"score":float(puntuaciones[i])})
        if len(top) >= k: break
    return top

def prediccion(modelo, caso):
    top = ranking_referencia(modelo, caso)
    posicion = next((i+1 for i,a in enumerate(top) if a["tipo"] in caso["esperadas"]),None)
    return {**caso,"ranking":top,"posicion":posicion,"score_top1":top[0]["score"] if top else None, "margen":top[0]["score"]-top[1]["score"] if len(top)>1 else 0.0}
''')

md('''
### Calibración y criterios de decisión

El sistema acepta una propuesta si la similitud del primer resultado supera un umbral y si la diferencia respecto al segundo tipo es suficiente. Ambos valores se seleccionan exclusivamente en calibración, maximizando aciertos aceptados bajo dos restricciones configurables: precisión de las propuestas aceptadas ≥ 90 % y aceptación de peticiones sin respuesta ≤ 10 %. Si ningún candidato útil cumple, se permite abstenerse de todo. Los límites son criterios iniciales, no garantías de seguridad.

**Top-1/Top-3/MRR@3** miden el ranking de las consultas positivas antes de la abstención. **Precisión de las aceptadas** mide la fracción de propuestas efectivamente acertadas, contando como errores tanto las propuestas incorrectas a consultas positivas como las emitidas a consultas sin respuesta. **Cobertura** mide cuántas consultas positivas reciben propuesta. **Rechazo de negativas** mide la abstención cuando no hay coincidencia. Las métricas se presentan también tras la calibración, sin cambiar el test.
''')

code('''
def acepta(p, umbral, margen):
    return p["score_top1"] is not None and p["score_top1"] >= umbral and p["margen"] >= margen

def division(n,d): return n/d if d else None

def metricas(peticiones, umbral=-1.01, margen=0.0):
    pos = [p for p in peticiones if p["esperadas"]]
    neg = [p for p in peticiones if not p["esperadas"]]
    aceptadas = [p for p in peticiones if acepta(p,umbral,margen)]
    acertadas = sum(p["posicion"]==1 for p in aceptadas)
    aceptadas_pos = sum(bool(p["esperadas"]) for p in aceptadas)
    aceptadas_neg = len(aceptadas)-aceptadas_pos
    precision = division(acertadas,len(aceptadas))
    recall = division(acertadas,len(pos))
    f1 = 2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else 0.0
    return {"n":len(peticiones), "n_pos":len(pos),"n_neg":len(neg),
        "top1":division(sum(p["posicion"]==1 for p in pos),len(pos)),
        "top3":division(sum(p["posicion"] is not None for p in pos),len(pos)),
        "mrr3":division(sum(1/p["posicion"] if p["posicion"] else 0 for p in pos),len(pos)),
        "aceptadas":len(aceptadas),"acertadas_aceptadas":acertadas,
        "falsas_aceptaciones":len(aceptadas)-acertadas,"negativas_aceptadas":aceptadas_neg,
        "precision_aceptadas":precision,"cobertura_pos":division(aceptadas_pos,len(pos)),
        "recall_correctas":recall,"f1_correctas":f1,
        "rechazo_negativas":division(len(neg)-aceptadas_neg,len(neg)),"tasa_aceptacion_negativas":division(aceptadas_neg,len(neg)),
        "pos_abstenidas":len(pos)-aceptadas_pos,"neg_abstenidas":len(neg)-aceptadas_neg,
        "pos_aceptadas_incorrectas":aceptadas_pos-acertadas}

def calibrar(pred_cal):
    scores = [p["score_top1"] for p in pred_cal if p["score_top1"] is not None]
    margenes = [p["margen"] for p in pred_cal]
    if not scores: return {"umbral":1.01,"margen":0.0,"metricas":metricas(pred_cal,1.01,0.0)}
    umbrales = sorted({-1.01, max(scores)+1e-6, *scores})
    candidatos_margen = sorted({0.0,max(margenes)+1e-6,*margenes})
    mejor = None
    for u in umbrales:
        for m in candidatos_margen:
            r = metricas(pred_cal,u,m)
            if r["tasa_aceptacion_negativas"] is not None and r["tasa_aceptacion_negativas"] > MAX_TASA_ACEPTACION_NEGATIVAS + 1e-12: continue
            if r["aceptadas"] and r["precision_aceptadas"] < PRECISION_MIN_CALIBRACION: continue
            # Maximizar aciertos aceptados; ante empate, menos errores y luego umbrales más conservadores.
            clave = (r["acertadas_aceptadas"], -r["falsas_aceptaciones"], -(r["tasa_aceptacion_negativas"] or 0), u, m)
            if mejor is None or clave > mejor[0]: mejor = (clave, {"umbral":u,"margen":m,"metricas":r})
    return mejor[1]
''')

md('''
### Medición de recursos

Medimos el tiempo de carga (que puede incluir la descarga inicial de E5), construcción del índice del catálogo, dimensión y tamaño en memoria del índice. Tras calentamiento, medimos latencia por consulta completa (vectorización, similitud, filtros y ranking), incluyendo sincronización GPU si corresponde.

Se registra mediana, p95, media, rendimiento aproximado en consultas/segundo, memoria residente del proceso y pico de memoria PyTorch de GPU. Si `psutil` no está disponible, se presenta el máximo RSS acumulado del proceso como medida menos precisa. El tamaño de parámetros de E5 es el tamaño de sus tensores en ejecución, no necesariamente el del checkpoint descargado.

Si se conoce la tarifa real del servidor, la celda calcula una estimación del coste por 1.000 consultas, amortizando la carga y el índice según la frecuencia de recarga configurada. No incluye STT, TTS, navegación, NuExtract3, tiempos de red ni concurrencia: no es el coste completo de PuenteVoz.
''')

code('''
try:
    import psutil
    MEMORIA_MODO = "RSS muestreado del proceso"
    def rss_mb(): return psutil.Process(os.getpid()).memory_info().rss/(1024**2)
except ImportError:
    import resource
    MEMORIA_MODO = "máximo RSS acumulado del proceso (fallback)"
    def rss_mb():
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r/(1024**2) if sys.platform == "darwin" else r/1024

class MonitorRAM:
    def __enter__(self):
        self.inicio = rss_mb(); self.pico = self.inicio; self.detener = threading.Event()
        def observar():
            while not self.detener.wait(0.02): self.pico = max(self.pico,rss_mb())
        self.hilo = threading.Thread(target=observar,daemon=True); self.hilo.start()
        return self
    def __exit__(self,*args):
        self.detener.set(); self.hilo.join(); self.pico=max(self.pico,rss_mb())

hardware = {"plataforma":platform.platform(),"cpu":platform.processor() or platform.machine(),"nucleos_logicos":os.cpu_count(),"memoria_modo":MEMORIA_MODO}
try:
    hardware["ram_total_gib"] = psutil.virtual_memory().total/(1024**3)
except NameError: hardware["ram_total_gib"] = None
if "e5" in MODELOS:
    try:
        import torch
        hardware["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        hardware["version_torch"] = torch.__version__
    except ImportError: hardware["gpu"] = None
else: hardware["gpu"] = None
tarjetas([("CPU",hardware["cpu"]),("Núcleos lógicos",hardware["nucleos_logicos"]),("GPU",hardware.get("gpu") or "No utilizada"),("RAM total",numero(hardware.get("ram_total_gib"),"GiB",1))])

def medir_modelo(backend):
    gc.collect()
    dispositivo = elegir_dispositivo() if backend=="e5" else "cpu"
    if dispositivo=="cuda":
        import torch
        torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
    with MonitorRAM() as ram:
        modelo = ModeloRanking(backend)
        for c in casos[:3]: prediccion(modelo,c)  # calentamiento separado
        sincronizar(dispositivo)
        predicciones = []
        tiempos = []
        for repeticion in range(REPETICIONES_LATENCIA):
            for c in casos:
                sincronizar(dispositivo); t=time.perf_counter()
                p=prediccion(modelo,c)
                sincronizar(dispositivo); tiempos.append((time.perf_counter()-t)*1000)
                if repeticion==0: predicciones.append(p)
        if dispositivo=="cuda":
            vram_asignada = torch.cuda.max_memory_allocated()/(1024**2)
            vram_reservada = torch.cuda.max_memory_reserved()/(1024**2)
        else: vram_asignada = vram_reservada = None
        m=float(np.mean(tiempos))
        total_s_1000 = m + (modelo.carga_s+modelo.index_s)*1000/PETICIONES_ENTRE_RECARGAS
        coste={"modelo":backend,"dispositivo":dispositivo,"carga_s":modelo.carga_s,"indice_s":modelo.index_s,
            "dimension":modelo.dimension,"indice_mb":modelo.indice_mb,"parametros_mb":modelo.parametros_mb,"n_parametros":modelo.n_parametros,
            "latencia_media_ms":m,"latencia_p50_ms":float(np.percentile(tiempos,50)),"latencia_p95_ms":float(np.percentile(tiempos,95)),
            "latencia_max_ms":max(tiempos),"n_mediciones":len(tiempos),"consultas_por_segundo":1000/m if m else None,
            "tiempo_estimado_1000_consultas_s":total_s_1000,"coste_estimado_1000_eur":total_s_1000/3600*TARIFA_EUR_HORA if TARIFA_EUR_HORA is not None else None,
            "vram_pico_asignada_mb":vram_asignada,"vram_pico_reservada_mb":vram_reservada}
    coste.update({"ram_inicio_mb":ram.inicio,"ram_pico_mb":ram.pico,"ram_incremento_pico_mb":max(0,ram.pico-ram.inicio),"memoria_modo":MEMORIA_MODO})
    del modelo; gc.collect()
    if dispositivo=="cuda": torch.cuda.empty_cache()
    return predicciones,coste
''')

md('''
## 03 · Ejecución del benchmark

Cada modelo se carga e indexa una sola vez. Se mide el rendimiento después del calentamiento, se eligen los umbrales en calibración y se evalúa la configuración congelada en prueba. Un modelo que falle queda marcado como no evaluado.
''')

code('''
resultados = {}
errores_modelos = {}
for backend in MODELOS:
    try:
        print("Evaluando",backend,"...")
        preds,coste = medir_modelo(backend)
        cal = [p for p in preds if p["split"]=="calibracion"]
        test = [p for p in preds if p["split"]=="prueba"]
        configuracion = calibrar(cal)
        u,m = configuracion["umbral"],configuracion["margen"]
        resultados[backend] = {"predicciones":preds,"coste":coste,"calibracion":configuracion,"prueba":metricas(test,u,m),"prueba_sin_abstencion":metricas(test),"prueba_ubicacion":metricas([p for p in test if p["filtros"]],u,m)}
        print(f"{backend}: evaluación completada — umbral={u:.4f}, margen={m:.4f}")
    except Exception as exc:
        errores_modelos[backend]=f"{type(exc).__name__}: {exc}"
        print("Modelo no evaluado:",backend,errores_modelos[backend])

if not resultados: raise RuntimeError("No se ha podido evaluar ningún modelo.")
df_calibracion = pd.DataFrame([{"modelo":b,"umbral":r["calibracion"]["umbral"],"margen":r["calibracion"]["margen"],**r["calibracion"]["metricas"]} for b,r in resultados.items()])
df_metricas = pd.DataFrame([{"modelo":b,**r["prueba"]} for b,r in resultados.items()])
df_coste = pd.DataFrame([r["coste"] for r in resultados.values()])
df_ubicacion = pd.DataFrame([{"modelo":b,**r["prueba_ubicacion"]} for b,r in resultados.items()])
if errores_modelos: print("Errores de ejecución:", errores_modelos)
# Candidato seleccionado únicamente por calibración; el test se usa para informar de la generalización.
candidato_calibracion = max(resultados, key=lambda b:(resultados[b]["calibracion"]["metricas"]["acertadas_aceptadas"],-resultados[b]["calibracion"]["metricas"]["falsas_aceptaciones"],-resultados[b]["coste"]["latencia_p95_ms"]))
print("Evaluación completada:",len(resultados),"de",len(MODELOS),"modelos")
''')

md('''
## 04 · Resultados y decisión

El candidato provisional se elige con la calibración, no con los resultados de prueba. Las métricas siguientes permiten valorar su generalización, el equilibrio entre precisión y cobertura, y el riesgo residual de emitir una propuesta incorrecta.
''')

code('''
r = resultados[candidato_calibracion]["prueba"]
tarjetas([("Candidato por calibración",NOMBRES_MODELO[candidato_calibracion]),("Top-1 en prueba",porcentaje(r["top1"])),("Precisión aceptadas",porcentaje(r["precision_aceptadas"])),("Rechazo de negativas",porcentaje(r["rechazo_negativas"]))])

tabla_cal = pd.DataFrame([{"Modelo":NOMBRES_MODELO[b],"Umbral":numero(v["calibracion"]["umbral"],dec=4),"Margen":numero(v["calibracion"]["margen"],dec=4),"Precisión":porcentaje(v["calibracion"]["metricas"]["precision_aceptadas"]),"Cobertura":porcentaje(v["calibracion"]["metricas"]["cobertura_pos"]),"Errores aceptados":v["calibracion"]["metricas"]["falsas_aceptaciones"]} for b,v in resultados.items()])
print("Calibración de umbrales")
mostrar_tabla(tabla_cal)

tabla_test = pd.DataFrame([{"Modelo":NOMBRES_MODELO[b],"Top-1":porcentaje(v["prueba"]["top1"]),"Top-3":porcentaje(v["prueba"]["top3"]),"MRR@3":numero(v["prueba"]["mrr3"],dec=3),"Precisión aceptadas":porcentaje(v["prueba"]["precision_aceptadas"]),"Cobertura +":porcentaje(v["prueba"]["cobertura_pos"]),"Rechazo −":porcentaje(v["prueba"]["rechazo_negativas"]),"Errores aceptados":v["prueba"]["falsas_aceptaciones"]} for b,v in resultados.items()])
print("Prueba independiente — métricas principales")
mostrar_tabla(tabla_test)

tabla_filtros=pd.DataFrame([{"Modelo":NOMBRES_MODELO[b],"Positivas":v["prueba_ubicacion"]["n_pos"],"Negativas":v["prueba_ubicacion"]["n_neg"],"Top-1":porcentaje(v["prueba_ubicacion"]["top1"]),"Precisión aceptadas":porcentaje(v["prueba_ubicacion"]["precision_aceptadas"]),"Rechazo −":porcentaje(v["prueba_ubicacion"]["rechazo_negativas"])} for b,v in resultados.items()])
print("Casos con restricciones de centro o fecha")
mostrar_tabla(tabla_filtros)
''')

md('''
## 05 · Validación operativa

El ranking offline nunca autoriza una acción. Se reproduce el filtro de fuente y vigencia del recomendador; se comprueba la instantánea y se construyen casos de prueba temporales en memoria para verificar bloqueos. No se modifican los registros originales ni se envían formularios. La comprobación de requisitos personales y consentimiento sigue siendo responsabilidad del gestor conversacional.
''')

code('''
def elegible_real(a, filtros, fecha):
    url = urlparse(a.get("url_fuente") or "")
    if a.get("origen") != "web" or url.scheme!="https" or url.hostname not in DOMINIOS_PROTOTIPO: return False
    if a.get("fuente_validada") is not True or not a.get("fecha_verificacion") or a.get("estado_inscripcion")!="abierta": return False
    inicio,fin = a.get("fecha_apertura_inscripcion"),a.get("fecha_limite_inscripcion")
    if inicio and fecha < date.fromisoformat(inicio): return False
    if fin and fecha > date.fromisoformat(fin): return False
    return compatible_ubicacion(a,filtros)

fecha_consulta = date.fromisoformat(fecha_snapshot)
elegibles = [a for a in catalogo if elegible_real(a,{},fecha_consulta)]
assert all(a["estado_inscripcion"]=="abierta" for a in elegibles)
base_prueba = {**catalogo[0],"estado_inscripcion":"abierta","fecha_apertura_inscripcion":fecha_snapshot,"fecha_limite_inscripcion":fecha_snapshot,"fuente_validada":True}
comprobaciones = {
    "abierta_en_fecha":elegible_real(base_prueba,{},fecha_consulta),
    "bloqueo_cerrada":not elegible_real({**base_prueba,"estado_inscripcion":"cerrada"},{},fecha_consulta),
    "bloqueo_futura":not elegible_real({**base_prueba,"estado_inscripcion":"proxima"},{},fecha_consulta),
    "bloqueo_desconocida":not elegible_real({**base_prueba,"estado_inscripcion":"desconocida"},{},fecha_consulta),
    "bloqueo_fuente_no_validada":not elegible_real({**base_prueba,"fuente_validada":False},{},fecha_consulta),
    "bloqueo_dominio_no_autorizado":not elegible_real({**base_prueba,"url_fuente":"https://example.org/actividad"},{},fecha_consulta),
    "bloqueo_centro_incompatible":not elegible_real(base_prueba,{"centro_id":999},fecha_consulta),
    "bloqueo_plazo_vencido":not elegible_real({**base_prueba,"fecha_limite_inscripcion":"2000-01-01"},{},fecha_consulta),
}
assert all(comprobaciones.values()), comprobaciones
tarjetas([("Controles superados",f"{sum(comprobaciones.values())}/{len(comprobaciones)}"),("Inscripciones abiertas",len(elegibles)),("Fecha de referencia",fecha_snapshot)])
labels_controles={"abierta_en_fecha":"Permitir convocatoria abierta en fecha", "bloqueo_cerrada":"Bloquear inscripción cerrada", "bloqueo_futura":"Bloquear convocatoria futura", "bloqueo_desconocida":"Bloquear vigencia desconocida", "bloqueo_fuente_no_validada":"Bloquear fuente no validada", "bloqueo_dominio_no_autorizado":"Bloquear dominio externo", "bloqueo_centro_incompatible":"Bloquear centro incompatible", "bloqueo_plazo_vencido":"Bloquear plazo vencido"}
mostrar_tabla(pd.DataFrame([{"Control":labels_controles[k],"Resultado":"Superado" if v else "Fallido"} for k,v in comprobaciones.items()]))
if not elegibles: print("Conclusión operativa: el sistema debe abstenerse en esta instantánea; no hay actividad abierta verificada.")
''')

md('''
## 06 · Diagnóstico visual

Primero comparamos la capacidad de ordenar alternativas. Después observamos qué sucede cuando el recomendador decide aceptar o abstenerse. Los porcentajes de ranking y de decisión usan denominadores distintos; las barras muestran tanto la calidad como los riesgos de cada modelo.
''')

code('''
from matplotlib.patches import Patch, Rectangle

SALIDA.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({
    "figure.dpi":125, "savefig.dpi":170, "figure.facecolor":"white",
    "axes.facecolor":"white", "axes.axisbelow":True, "axes.titleweight":"bold",
    "axes.labelcolor":MUTED, "axes.edgecolor":GRIS, "text.color":INK,
    "xtick.color":MUTED, "ytick.color":INK, "xtick.labelsize":9,
    "ytick.labelsize":10, "grid.color":"#E7EDF3", "grid.linewidth":0.8,
    "axes.spines.top":False, "axes.spines.right":False,
    "axes.spines.left":False, "font.size":10, "legend.frameon":False,
})
modelos = df_metricas["modelo"].tolist()
leyenda_modelos = [Patch(color=COLORES_MODELO[b],label=NOMBRES_MODELO[b]) for b in modelos]

def cabecera_figura(fig,titulo,subtitulo):
    fig.suptitle(titulo,fontsize=17,fontweight="bold",x=.02,ha="left",y=.99,va="top")
    fig.text(.02,.99-.34/fig.get_figheight(),subtitulo,color=MUTED,fontsize=10,va="top")

def guardar_figura(fig,nombre):
    fig.savefig(SALIDA/nombre,bbox_inches="tight",facecolor="white")
    plt.show()
    plt.close(fig)

def panel_barras(ax,df,claves,etiquetas,titulo,unidad="",pc=False):
    tabla=df.set_index("modelo")
    y=np.arange(len(claves))
    ancho=.66/len(modelos)
    datos={b:pd.to_numeric(tabla.loc[b,claves],errors="coerce").to_numpy(dtype=float,copy=True)*(100 if pc else 1) for b in modelos}
    valores=[v for serie in datos.values() for v in serie if np.isfinite(v)]
    maximo=max(valores,default=0)
    limite=116 if pc else maximo*1.35 if maximo>0 else 1
    for j,b in enumerate(modelos):
        desplazamiento=(j-(len(modelos)-1)/2)*ancho
        for i,v in enumerate(datos[b]):
            yy=y[i]+desplazamiento
            if np.isfinite(v):
                ax.barh(yy,v,ancho*.84,color=COLORES_MODELO[b])
                texto=f"{v:.1f}%" if pc else f"{v:,.2f}" if abs(v)<10 else f"{v:,.1f}"
                ax.text(v+limite*.015,yy,texto,va="center",fontsize=9,color=INK)
            else:
                ax.text(limite*.015,yy,"—",va="center",color=MUTED,fontsize=9)
    ax.set_yticks(y,etiquetas)
    ax.set_xlim(0,limite)
    if pc: ax.set_xticks([0,25,50,75,100],["0","25","50","75","100"])
    ax.set_ylim(len(claves)-.5,-.5)
    ax.set_title(titulo,loc="left",pad=12,fontsize=12)
    ax.set_xlabel("%" if pc else unidad)
    ax.grid(axis="x")
    ax.tick_params(axis="both",length=0)

fig,axs=plt.subplots(1,2,figsize=(13,4.6))
cabecera_figura(fig,"Calidad del recomendador","Prueba independiente · valores más altos indican mejor rendimiento")
panel_barras(axs[0],df_metricas,["top1","top3","mrr3"],["Top-1","Top-3","MRR@3"],"Calidad del ranking",pc=True)
panel_barras(axs[1],df_metricas,["precision_aceptadas","cobertura_pos","rechazo_negativas"],["Precisión","Cobertura positiva","Rechazo de negativas"],"Decisión con abstención",pc=True)
fig.legend(handles=leyenda_modelos,loc="lower center",ncol=len(modelos),bbox_to_anchor=(.5,.015))
fig.subplots_adjust(left=.10,right=.97,bottom=.22,top=.75,wspace=.50)
guardar_figura(fig,"calidad_recomendador.png")

df_confusion=pd.DataFrame([{"modelo":b,"correctas_aceptadas":r["prueba"]["acertadas_aceptadas"],"positivas_incorrectas_aceptadas":r["prueba"]["pos_aceptadas_incorrectas"],"negativas_aceptadas":r["prueba"]["negativas_aceptadas"],"positivas_abstenidas":r["prueba"]["pos_abstenidas"],"negativas_abstenidas":r["prueba"]["neg_abstenidas"]} for b,r in resultados.items()])

def panel_decisiones(ax,claves,colores,titulo):
    for i,b in enumerate(modelos):
        datos=[resultados[b]["prueba"][c] for c in claves]
        total=sum(datos)
        inicio=0
        for n,color in zip(datos,colores):
            if not total or not n: continue
            pct=100*n/total
            ax.barh(i,pct,left=inicio,color=color,height=.55)
            if pct>=7:
                ax.text(inicio+pct/2,i,str(n),ha="center",va="center",color="white" if color!=GRIS else INK,fontweight="bold")
            inicio+=pct
    ax.set_yticks(range(len(modelos)),[NOMBRES_MODELO[b] for b in modelos])
    ax.set_xlim(0,100); ax.set_xticks([0,25,50,75,100],["0%","25%","50%","75%","100%"])
    ax.set_ylim(len(modelos)-.25,-.75); ax.set_title(titulo,loc="left",pad=12,fontsize=12)
    ax.tick_params(axis="both",length=0); ax.grid(axis="x")

fig,axs=plt.subplots(1,2,figsize=(13,3.8))
cabecera_figura(fig,"¿Cuándo propone y cuándo se abstiene?","Proporción de consultas de cada tipo · números dentro de las barras = consultas")
panel_decisiones(axs[0],["acertadas_aceptadas","pos_aceptadas_incorrectas","pos_abstenidas"],[VERDE,ROJO,GRIS],"Existe una actividad compatible")
panel_decisiones(axs[1],["neg_abstenidas","negativas_aceptadas"],[VERDE,ROJO],"No existe una actividad compatible")
fig.legend(handles=[Patch(color=VERDE,label="Decisión correcta"),Patch(color=ROJO,label="Propuesta errónea"),Patch(color=GRIS,label="Abstención en positivas")],loc="lower center",ncol=3,bbox_to_anchor=(.5,.01))
fig.subplots_adjust(left=.09,right=.98,bottom=.22,top=.70,wspace=.33)
guardar_figura(fig,"decisiones_abstencion.png")
mostrar_tabla(df_confusion.rename(columns={"modelo":"Modelo","correctas_aceptadas":"Correctas propuestas","positivas_incorrectas_aceptadas":"Positivas erróneas","negativas_aceptadas":"Negativas propuestas","positivas_abstenidas":"Positivas abstenidas","negativas_abstenidas":"Negativas rechazadas"}).assign(Modelo=lambda d:d["Modelo"].map(NOMBRES_MODELO)))
''')

md('''
### Frontera de abstención

La zona verde indica las consultas con similitud y margen suficientes según la calibración. Los puntos corresponden únicamente al conjunto de prueba. Una puntuación alta no equivale por sí sola a una probabilidad de acierto y las escalas de TF-IDF y E5 no son directamente comparables.
''')

code('''
fig,axs=plt.subplots(1,len(modelos),figsize=(6.6*len(modelos),4.8),squeeze=False)
cabecera_figura(fig,"Mapa de decisión","Zona sombreada = aceptación · líneas discontinuas = límites fijados en calibración")
for ax,b in zip(axs.ravel(),modelos):
    r=resultados[b]
    casos_test=[p for p in r["predicciones"] if p["split"]=="prueba" and p["score_top1"] is not None]
    u,m=r["calibracion"]["umbral"],r["calibracion"]["margen"]
    xx=[p["score_top1"] for p in casos_test]+[u]
    yy=[p["margen"] for p in casos_test]+[m]
    dx=max(max(xx)-min(xx),.05)*.08
    dy=max(max(yy)-min(yy),.02)*.12
    xmin,xmax=min(xx)-dx,max(xx)+dx
    ymin,ymax=min(0,min(yy))-dy,max(yy)+dy
    ax.add_patch(Rectangle((u,m),xmax-u,ymax-m,facecolor=VERDE,alpha=.12,linewidth=0))
    ax.axvline(u,color=VERDE,linestyle="--",linewidth=1.2)
    ax.axhline(m,color=VERDE,linestyle="--",linewidth=1.2)
    for seleccion,color,marker,label in [
        (lambda p:p["posicion"]==1,VERDE,"o","Top-1 correcto"),
        (lambda p:bool(p["esperadas"]) and p["posicion"]!=1,ROJO,"X","Top-1 incorrecto"),
        (lambda p:not p["esperadas"],MUTED,"s","Sin respuesta válida"),
    ]:
        puntos=[p for p in casos_test if seleccion(p)]
        ax.scatter([p["score_top1"] for p in puntos],[p["margen"] for p in puntos],c=color,marker=marker,s=40,alpha=.85,label=label,edgecolors="white",linewidths=.6)
    ax.set(xlim=(xmin,xmax),ylim=(ymin,ymax),xlabel="Similitud del primer resultado",ylabel="Margen respecto al segundo")
    ax.set_title(f"{NOMBRES_MODELO[b]}   |   u = {u:.3f} · m = {m:.3f}",loc="left",fontsize=12,pad=10)
    ax.grid(True)
    ax.tick_params(length=0)
handles,labels=axs.ravel()[0].get_legend_handles_labels()
fig.legend(handles,labels,loc="lower center",ncol=3,bbox_to_anchor=(.5,.005))
fig.subplots_adjust(left=.10,right=.97,bottom=.20,top=.77,wspace=.27)
guardar_figura(fig,"frontera_abstencion.png")
''')

md('''
### Errores que merece la pena investigar

Las falsas aceptaciones implican una propuesta equivocada. Los fallos de Top-1 pueden quedar bloqueados por la abstención o recuperarse entre las tres primeras alternativas. Estos datos sirven para plantear hipótesis futuras, no para ajustar y volver a evaluar el mismo test.
''')

code('''

filas=[]
for b,r in resultados.items():
    u,m=r["calibracion"]["umbral"],r["calibracion"]["margen"]
    for p in r["predicciones"]:
        top=p["ranking"]
        aceptar=acepta(p,u,m)
        filas.append({"modelo":b,"id":p["id"],"split":p["split"],"peticion":p["peticion"],"esperadas":" | ".join(p["esperadas"]),"top1":top[0]["tipo"] if top else None,"top3":" | ".join(a["tipo"] for a in top),"posicion":p["posicion"],"score_top1":p["score_top1"],"margen":p["margen"],"aceptada":aceptar,"correcta_aceptada":aceptar and p["posicion"]==1,"filtros":json.dumps(p["filtros"],ensure_ascii=False)})
df_predicciones=pd.DataFrame(filas)
tipo_nombres={}
for a in catalogo:
    tipo_nombres.setdefault(a["actividad_tipo_id"],a["nombre"])
def nombre_tipos(ids):
    if not ids: return "Sin coincidencia válida"
    return " · ".join(tipo_nombres.get(t,t.replace("_"," ")) for t in ids.split(" | "))

prueba=df_predicciones[df_predicciones["split"]=="prueba"]
falsas=prueba[prueba["aceptada"] & ~prueba["correcta_aceptada"]]
fallos=prueba[(prueba["esperadas"]!="") & (prueba["posicion"]!=1)]
tarjetas([("Falsas aceptaciones",len(falsas)),("Fallos de ranking Top-1",len(fallos))])
print("Falsas aceptaciones · todas las consultas")
if falsas.empty:
    print("No se han observado falsas aceptaciones en prueba.")
else:
    mostrar_tabla(pd.DataFrame([{"Modelo":NOMBRES_MODELO[p.modelo],"Petición":p.peticion,"Esperada":nombre_tipos(p.esperadas),"Propuesta":nombre_tipos(p.top1),"Similitud":numero(p.score_top1,dec=3),"Margen":numero(p.margen,dec=3)} for p in falsas.itertuples()]))
print("Fallos Top-1 · hasta 20 ejemplos")
if fallos.empty:
    print("No se han observado fallos Top-1 en las consultas positivas.")
else:
    mostrar_tabla(pd.DataFrame([{"Modelo":NOMBRES_MODELO[p.modelo],"Petición":p.peticion,"Esperada":nombre_tipos(p.esperadas),"Primeras tres alternativas":nombre_tipos(p.top3),"Posición":"Fuera de Top-3" if pd.isna(p.posicion) else int(p.posicion)} for p in fallos.head(20).itertuples()]))
''')

md('''
## 07 · Coste computacional

Comparativa en el dispositivo de ejecución. La latencia p95 muestra el tiempo que no supera el 95 % de las consultas. La RAM es el incremento de pico observado durante la carga e inferencia; la VRAM es el pico de memoria asignada por PyTorch. El símbolo «—» significa que no existe una medición aplicable, no que sea cero.
''')

code('''
fig,axs=plt.subplots(2,2,figsize=(13,7.3))
cabecera_figura(fig,"Coste del recomendador","Menos tiempo y menos memoria son preferibles, a igualdad de calidad")
panel_barras(axs[0,0],df_coste,["latencia_p50_ms","latencia_p95_ms"],["Mediana","Percentil 95"],"Latencia por consulta","ms")
panel_barras(axs[0,1],df_coste,["carga_s","indice_s"],["Carga del modelo","Creación del índice"],"Inicialización","s")
panel_barras(axs[1,0],df_coste,["ram_incremento_pico_mb","vram_pico_asignada_mb"],["Incremento RAM","Pico VRAM"],"Memoria","MiB")
panel_barras(axs[1,1],df_coste,["indice_mb","parametros_mb"],["Índice","Parámetros"],"Tamaño en memoria","MiB")
fig.legend(handles=leyenda_modelos,loc="lower center",ncol=len(modelos),bbox_to_anchor=(.5,.04))
fig.text(.02,.015,"La carga inicial puede incluir la descarga del modelo. —: no aplicable o no medido.",color=MUTED,fontsize=9)
fig.subplots_adjust(left=.14,right=.97,bottom=.17,top=.81,hspace=.72,wspace=.50)
guardar_figura(fig,"coste_recomendador.png")

print("Resumen de rendimiento")
mostrar_tabla(pd.DataFrame([{"Modelo":NOMBRES_MODELO[b],"Dispositivo":c["dispositivo"].upper(),"Peticiones/s":numero(c["consultas_por_segundo"],dec=1),"Tiempo / 1.000 consultas":numero(c["tiempo_estimado_1000_consultas_s"],"s",1),"Coste / 1.000 consultas":numero(c["coste_estimado_1000_eur"],"€",4),"Mediciones":c["n_mediciones"]} for b,r in resultados.items() for c in [r["coste"]]]))
print("Medición de memoria:",MEMORIA_MODO)
if TARIFA_EUR_HORA is None:
    print("Coste económico no calculado: especifica la tarifa del servidor en la configuración.")
''')

md('''
## 08 · Exportación y conclusiones

Se guardan los resultados completos para reproducir el análisis: métricas de calibración y prueba, costes, predicciones, controles, configuración, hashes y gráficos. Los CSV conservan las métricas numéricas sin cambios de escala y permiten análisis posteriores.
''')

code('''
import shutil

for nombre,df in (("metricas_calibracion",df_calibracion),("metricas_prueba",df_metricas),("metricas_ubicacion",df_ubicacion),("coste",df_coste),("confusion_abstencion",df_confusion),("predicciones",df_predicciones)):
    df.to_csv(SALIDA/(nombre+".csv"),index=False)
resumen={"datos":datos_info,"hardware":hardware,"configuracion":{"modelos":MODELOS,"precision_min_cal":PRECISION_MIN_CALIBRACION,"max_aceptacion_negativas_cal":MAX_TASA_ACEPTACION_NEGATIVAS,"repeticiones_latencia":REPETICIONES_LATENCIA,"tarifa_eur_hora":TARIFA_EUR_HORA,"peticiones_entre_recargas":PETICIONES_ENTRE_RECARGAS},"candidato_provisional_calibracion":candidato_calibracion,"resultados":resultados,"errores_modelos":errores_modelos,"controles_disponibilidad":comprobaciones,"elegibles_snapshot":len(elegibles)}
(SALIDA/"resumen_benchmark.json").write_text(json.dumps(resumen,ensure_ascii=False,indent=2,allow_nan=False)+"\\n",encoding="utf-8")
paquete=shutil.make_archive(str(SALIDA.resolve()),"zip",root_dir=SALIDA)
tarjetas([("Archivos de resultados",len(list(SALIDA.glob("*.*")))),("Modelos evaluados",len(resultados)),("Formato","CSV · JSON · PNG")])
print("ZIP listo para descargar:",paquete)
if HAY_IPYTHON:
    from IPython.display import FileLink
    ruta_zip=Path(paquete)
    if ruta_zip.parent==Path.cwd(): display(FileLink(ruta_zip.name))
''')

md('''
### Conclusión y siguientes pasos

- La elección para el prototipo debe considerar la precisión y cobertura tras abstención, el rechazo de consultas incompatibles y el coste computacional. Un modelo rápido que propone opciones incorrectas no es aceptable.
- La prueba de disponibilidad no demuestra que podamos conseguir plazas: la red municipal tiene un calendario de inscripción y exige comprobaciones adicionales de elegibilidad y formulario. Si no hay oferta abierta, la abstención es correcta.
- La evaluación usa peticiones anotadas de desarrollo y descripciones públicas incompletas. Se necesita un nuevo conjunto independiente con transcripciones de voz de usuarios reales debidamente autorizadas, además de pruebas con STT y de extremo a extremo.
- Si se elige o reajusta el modelo a partir del test mostrado aquí, se deberá reservar otro test no observado para medir la mejora sin sobreajuste.
''')


def main():
    titulos = iter([
        "Configuración del benchmark", "Importaciones y componentes de presentación",
        "Cargar catálogo y banco de pruebas", "Validar integridad de los datos",
        "Construir el motor de ranking", "Definir métricas y calibración",
        "Preparar medición de coste y dispositivo", "Ejecutar los modelos seleccionados",
        "Resumen comparativo", "Verificar controles de disponibilidad",
        "Visualizar calidad y decisiones", "Visualizar fronteras de aceptación",
        "Analizar casos de error", "Visualizar coste y rendimiento",
        "Exportar resultados",
    ])
    for i,c in enumerate(CELDAS,1):
        c["id"] = f"puentevoz-{i:02d}"
        if c["cell_type"]=="code":
            titulo=next(titulos)
            c["source"].insert(0,f'#@title {titulo} {{ display-mode: "form" }}\n')
            c["metadata"]={"cellView":"form","jupyter":{"source_hidden":True}}
    notebook={
        "cells":CELDAS,
        "metadata":{
            "kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},
            "language_info":{"name":"python","version":"3.10"},
            "colab":{"provenance":[]}
        },
        "nbformat":4,"nbformat_minor":5,
    }
    ruta=BASE.parents[1]/"notebooks"/"PuenteVoz_benchmark_recomendador.ipynb"
    ruta.write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(ruta.name, len(CELDAS), "celdas")


if __name__ == "__main__": main()
