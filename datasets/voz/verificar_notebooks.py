"""Comprueba los dos notebooks de extremo a extremo con dobles, sin pesos.

Las señales y valoraciones de este script son exclusivamente fixtures de
software. No se conservan ni se utilizan como resultados de calidad.
"""
import json
import os
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd


BASE=Path(__file__).parent


def ejecutar(tipo,tmp):
    p=BASE.resolve().parents[1]/"notebooks"/f"PuenteVoz_benchmark_{tipo}.ipynb"
    nb=json.loads(p.read_text())
    ns={}; os.environ["PUENTEVOZ_SALIDA"]=str(tmp/tipo)
    for i,c in enumerate(nb["cells"]):
        if c["cell_type"]!="code": continue
        s="".join(c["source"])
        titulo=c["source"][0]
        if "Configuración" in titulo:
            s=s.replace("INSTALAR_DEPENDENCIAS = True","INSTALAR_DEPENDENCIAS = False")
        exec(compile(s,f"{p.name}-{i}","exec"),ns)
        if "Configuración" in titulo:
            ns["MODELOS"]=["tiny","small"] if tipo=="STT" else ["piper","kokoro"]
            ns["DISPOSITIVO"]="cpu"; ns["MOSTRAR_MUESTRAS_CIEGAS"]=False
        if "Métricas, audio y utilidades" in titulo:
            ns["display"]=lambda x: None
        if "Cargador de corpus y evaluador STT" in titulo or "Adaptadores TTS y evaluación" in titulo:
            x=(.1*np.sin(np.arange(16000)*.05)).astype(np.float32)
            class WhisperDoble:
                def __init__(self,*args): self.parametros_mib=1
                def transcribir(self,y): return "hola" if np.any(y) else ""
            ns["Whisper"]=WhisperDoble
            if tipo=="STT":
                def cv(*args):
                    samples=[dict(id=f"cv{i}",texto="hola",audio=x,fuente="common_voice",grupo_edad=g,
                        franja=None,acento_espana=True,grupo="corpus_edad",criticos=[])
                        for i,g in enumerate(["60+","20-59"])]
                    return samples,{"reales_por_grupo":{"60+":1,"20-59":1},
                        "locutores_observados":{"60+":1,"20-59":1}}
                def sint(guiones):
                    return [{**c,"id":"sint-"+c["id"],"id_guion":c["id"],"audio":x,
                        "fuente":"dominio_sintetico","grupo_edad":"sintetico","franja":None,"acento_espana":None}
                        for c in guiones[:2]]
                ns.update(corpus_edades=cv,dominio_sintetico=sint)
            else:
                class TTSDoble:
                    def __init__(self,*args): self.parametros_mib=1; self.modelo_mib=2
                    def sintetizar(self,t,seed): return x,16000
                ns["TTS"]=TTSDoble
        if tipo=="TTS" and "Preparar y reproducir muestras ciegas" in titulo:
            ratings=tmp/"fixture.csv"
            pd.DataFrame([{"evaluador_id":f"fixture{j}","grupo_edad":g,"codigo":r["codigo"],
                "claridad":4,"naturalidad":4,"ritmo":4,"comprension":1}
                for j,g in enumerate(["60+","20-59"]) for r in ns["clave_escucha"]]).to_csv(ratings,index=False)
            ns["RUTA_CSV_VALORACIONES"]=str(ratings)
    with zipfile.ZipFile(str(tmp/tipo)+".zip") as z:
        assert z.testzip() is None
    if tipo=="TTS":
        assert len(ns["df_humana"])==4,ns.get("error_ratings")
    else:
        assert set(ns["df_metricas"]["grupo_edad"])>={"60+","20-59"}
    assert not ns["errores_modelos"],ns["errores_modelos"]
    print(tipo,"OK: flujo, gráficos, métricas y exportación con dobles.")


if __name__=="__main__":
    os.environ.setdefault("MPLBACKEND","Agg")
    with tempfile.TemporaryDirectory(prefix="puentevoz-verificacion-") as d:
        for tipo in ("STT","TTS"):
            ejecutar(tipo,Path(d))
