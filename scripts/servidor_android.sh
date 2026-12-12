#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env ]]; then
  echo "Error: falta el archivo .env con PUENTEVOZ_TOKEN." >&2
  exit 1
fi

set -a
source .env
set +a

if [[ -z "${PUENTEVOZ_TOKEN:-}" ]]; then
  echo "Error: PUENTEVOZ_TOKEN está vacío en .env." >&2
  exit 1
fi

fuser -k 8000/tcp 2>/dev/null || true

cleanup() {
  echo -e "\nDeteniendo servidor PuenteVoz y liberando recursos..."
  fuser -k 8000/tcp 2>/dev/null || true
}
trap cleanup EXIT INT TERM

PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared \
uv run --with-requirements datasets/voz/requirements_stt.txt \
       --with "piper-tts>=1.3" --with huggingface_hub \
python -c '
import os, numpy as np, uvicorn
from pathlib import Path
from modelos_voz import STT, TTS, leer_audio
from extractor import Extractor  # noqa: E402
from orquestador.adaptadores import (
    FILTROS_IMPLEMENTADOS,
    LocalizadorCatalogo,
    LocalizadorCompuesto,
    LocalizadorWeb,
    preferencias_cmapm,
    propuesta_catalogo,
    tipos_cmapm,
)
from orquestador.prototipo import fecha_valencia
from orquestador.gestor import (
    AFIRMATIVAS,
    CANCELACIONES,
    NEGATIVAS,
    Orquestador,
    Prediccion,
    ResultadoBusqueda,
    normalizar_respuesta,
)
from recomendar import Recomendador as MotorRec, cargar_catalogo, compatible
from api.app import crear_app
from api.audio import transcriptor_de_stt

class NLU:
    SOL = {"quiero","busco","apuntarme","inscribirme","curso","taller","actividad","gimnasia","yoga","informatica","pintura","natacion","hacer"}
    def clasificar(self, texto, contexto):
        lit = normalizar_respuesta(texto)
        if lit in CANCELACIONES: return Prediccion("cancelar_proceso", 0.98)
        if "¿Te gustaría apuntarte?" in contexto or "¿Te interesa " in contexto:
            if lit in AFIRMATIVAS: return Prediccion("aceptar_actividad", 0.95)
            if lit in NEGATIVAS: return Prediccion("rechazar_actividad", 0.95)
        if any(k in contexto.lower() for k in ("nombre y apellidos", "dni o nie", "teléfono", "telefono", "borrador")):
            return Prediccion("proporcionar_datos", 0.92)
        if set(lit.split()) & self.SOL: return Prediccion("solicitar_actividad", 0.92)
        return Prediccion("intencion_desconocida", 0.45)

class Rec:
    def __init__(self):
        acts = cargar_catalogo(Path("datasets/actividades/catalogo_cmapm.json"))
        self.m = MotorRec(acts, backend="tfidf")
    def preferencias(self, peticion, filtros):
        return preferencias_cmapm(self.m.actividades, peticion, filtros, fecha_valencia())
    def buscar(self, peticion, filtros, rechazados):
        if set(filtros) - FILTROS_IMPLEMENTADOS: return ResultadoBusqueda(None, "restriccion_no_soportada")
        p = self.m.puntuar(peticion)
        tipos = tipos_cmapm(self.m.actividades, peticion)
        for i in np.argsort(-p, kind="stable"):
            a = self.m.actividades[int(i)]
            t = a.get("actividad_tipo_id") or a.get("categoria") or a["id"]
            if t not in rechazados and (not tipos or t in tipos) and compatible(a, filtros, permitir_pruebas=True):
                return ResultadoBusqueda(propuesta_catalogo(a, t, round(float(p[int(i)]), 4)), "propuesta")
        return ResultadoBusqueda(None, "sin_oferta_disponible")
    def vigente(self, prop, filtros):
        return any(a["id"] == prop.id and compatible(a, filtros, permitir_pruebas=True) for a in self.m.actividades)

from resolver_pagina import resolver_actividad_catalogo
from resolver_pagina.catalogo import DOMINIOS
from resolver_pagina.web import url_autorizada

def resolver_con_respaldo(nombre, url_fuente, url_tramite):
    res = resolver_actividad_catalogo(nombre, url_fuente, url_tramite)
    if res.get("accion") == "mostrar_portal":
        return res
    destino = url_tramite or url_fuente
    if destino and url_autorizada(destino, DOMINIOS):
        return {"accion": "mostrar_portal", "url": destino, "url_fuente": url_fuente}
    return res

try:
    localizador = LocalizadorCompuesto(
        LocalizadorWeb(),
        LocalizadorCatalogo(resolver=resolver_con_respaldo),
    )
except Exception:
    localizador = LocalizadorCatalogo(resolver=resolver_con_respaldo)

gestor = Orquestador(
    clasificador=NLU(),
    recomendador=Rec(),
    extractor=Extractor(),
    localizador=localizador,
)

stt = STT("small", "auto")
try:
    sintetizador = TTS("piper").sintetizar_wav
except Exception as e:
    print("Aviso Piper TTS:", e)
    sintetizador = None

app = crear_app(
    transcriptor_de_stt(stt, leer_audio),
    gestor,
    token=os.environ["PUENTEVOZ_TOKEN"],
    sintetizador=sintetizador,
    servir_web=False
)
print("\n[OK] API PuenteVoz blindada escuchando en http://fa507nur.local:8000")
print("     Pulsa Ctrl+C o cierra esta tarea en VS Code para apagar y liberar recursos.\n")
uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning", server_header=False)
'
