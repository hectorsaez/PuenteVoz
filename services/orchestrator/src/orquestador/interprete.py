"""Intérprete LLM local de respaldo (opción B del plan A+B).

Interpreta las frases que las reglas no resuelven y devuelve una intención estructurada.
El gestor valida la actividad, el lugar y la fase antes de responder.

Genera localmente con Qwen y no registra lo que dice el usuario.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time

from .qwen import MODELO_QWEN, RAIZ, ModeloQwen

TIPOS = ("pedir_actividad", "dar_lugar", "sin_preferencia_lugar", "ajustar_preferencia", "detalle_actividad", "ver_formulario",
         "leer_campos", "aceptar", "rechazar", "descartar_busqueda", "saludo", "otra")
DETALLES = ("descripcion", "lugar", "horario", "precio", "plazo", "plazas", "inscripcion")
GGUF = RAIZ / "models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf"
# El GGUF se descomprime al cargar (~1 min). `convertir_gguf()` lo guarda una vez ya
# descomprimido y así carga en ~1 s. Sin red: se hace a partir del GGUF descargado.
CONVERTIDO = RAIZ / "models/llm/qwen2.5-1.5b-instruct-q4km-fp16"


def convertir_gguf(gguf: Path = GGUF, destino: Path = CONVERTIDO) -> Path:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(gguf.parent, gguf_file=gguf.name)
    modelo = AutoModelForCausalLM.from_pretrained(gguf.parent, gguf_file=gguf.name, dtype=torch.float16)
    modelo.save_pretrained(destino, safe_serialization=True)
    tok.save_pretrained(destino)
    return destino

SISTEMA = """Eres el oído de un asistente de voz que ayuda a personas mayores a apuntarse a actividades municipales de València. El texto viene de un reconocedor de voz y puede tener palabras mal oídas.

Clasifica la ÚLTIMA frase del usuario teniendo en cuenta la pregunta, la actividad actual y la decisión pendiente.
Interpreta el significado, incluidas las referencias indirectas a lo que se acaba de preguntar.
Responde SOLO con un objeto JSON. Incluye "tipo" y los campos que correspondan a esa clase.

tipo puede ser:
- "pedir_actividad": quiere una actividad. En "actividad" pon el nombre EXACTO de la lista que corresponde, aunque esté mal oída o dicha con otras palabras. Si no corresponde claramente a ninguna, usa "otra".
- "dar_lugar": indica dónde vive o dónde quiere que continúe la búsqueda. En "lugar" pon el barrio, municipio o código postal. Un cambio de lugar conserva la actividad si no pide otra.
- "sin_preferencia_lugar": indica que está dispuesto a buscar en cualquier zona o municipio.
- "ajustar_preferencia": pone una condición o cambia una preferencia de la actividad actual, por ejemplo el horario o el precio.
- "detalle_actividad": pregunta por la actividad actual. En "detalle" usa "descripcion", "lugar", "horario", "precio", "plazo", "plazas" o "inscripcion".
- "ver_formulario": pide que se abra o muestre la ficha actual. Pon "aceptacion_clara": true solo si quiere que se abra ahora. Una consulta sobre la ficha, sus efectos o lo que pide no autoriza a abrirla.
- "leer_campos": pregunta qué datos o casillas pide la ficha de inscripción actual.
- "aceptar": acepta la propuesta, opción o acción que el asistente acaba de ofrecer. Pon "aceptacion_clara": true solo si la frase, en ese contexto, expresa conformidad inequívoca. Si solo lo deduces corrigiendo una palabra mal oída, usa false.
- "rechazar": da a entender que prefiere descartar o posponer la propuesta, opción o acción pendiente.
- "descartar_busqueda": quiere abandonar la actividad que se está buscando. Una negativa sobre el lugar no abandona la actividad. Si pide otra actividad concreta, usa "pedir_actividad".
- "saludo": solo saluda.
- "otra": cualquier otra cosa o si dudas.

Una pregunta por un detalle, una condición o una muestra de interés general no confirma una acción pendiente. Si agradece, duda, cambia de tema o solo comenta lo que hará más adelante, no lo marques como aceptación. Distingue pedir que se abra una ficha de pedir que se envíe una inscripción. No supongas que una actividad corresponde solo porque aparece en la lista. Si dudas, usa "otra"."""

EJEMPLOS = [
    ("¿En qué puedo ayudarte?", "", "kiero aser tai chi",
     {"tipo": "pedir_actividad", "actividad": "Taichí", "lugar": ""}),
    ("¿En qué barrio o código postal vives? Si te da igual, dímelo.", "Coro", "en rusafa que es donde vivo",
     {"tipo": "dar_lugar", "actividad": "", "lugar": "Russafa"}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "Pues venga, me apetece ese plan",
     {"tipo": "aceptar", "aceptacion_clara": True}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "Necesitaría que fuera después de comer",
     {"tipo": "ajustar_preferencia"}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "¿A cuánto sale por persona?",
     {"tipo": "detalle_actividad", "detalle": "precio"}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "uf no eso no me va",
     {"tipo": "rechazar", "actividad": "", "lugar": ""}),
    ("¿Quieres que abra el formulario de la actividad?", "Pintura", "Póngamelo delante, que quiero echarle un ojo",
     {"tipo": "ver_formulario", "aceptacion_clara": True}),
    ("¿Quieres que busque la misma actividad en València?", "Pintura", "Prefiero seguir mirando por Manises",
     {"tipo": "dar_lugar", "lugar": "Manises"}),
    ("¿En qué puedo ayudarte?", "", "qué hora es",
     {"tipo": "otra", "actividad": "", "lugar": ""}),
]


@dataclass(frozen=True)
class Interpretacion:
    tipo: str
    actividad: str = ""
    lugar: str = ""
    detalle: str = ""
    aceptacion_clara: bool = False


def leer_json(texto: str) -> Interpretacion | None:
    m = re.search(r"\{.*?\}", texto, re.S)
    if not m:
        return None
    try:
        datos = json.loads(m[0])
    except ValueError:
        return None
    if not isinstance(datos, dict):
        return None
    tipo = str(datos.get("tipo", "")).strip()
    if tipo not in TIPOS:
        return None
    detalle = datos.get("detalle")
    return Interpretacion(tipo, str(datos.get("actividad") or "").strip(), str(datos.get("lugar") or "").strip(),
                          detalle if detalle in DETALLES else "", datos.get("aceptacion_clara") is True)


class InterpreteLocal:
    """Qwen2.5-1.5B-Instruct con el modelo base para interpretar el diálogo."""

    def __init__(self, ruta: Path | None = None, dispositivo: str = "auto", max_tokens: int = 96,
                 *, modelo: ModeloQwen | None = None):
        if modelo is None:
            if ruta is None and not os.environ.get("PUENTEVOZ_MODELO_QWEN") and not MODELO_QWEN.exists():
                ruta = CONVERTIDO if (CONVERTIDO / "config.json").is_file() else GGUF
            modelo = ModeloQwen(ruta, dispositivo)
        self.modelo = modelo
        self.max_tokens = max_tokens
        self.llamadas = 0
        self.ultimo_ms = 0.0

    def _mensajes(self, texto, pregunta, tema, actividades, barrios, paso):
        contexto = (f"Actividades del catálogo: {', '.join(actividades)}.\n"
                    f"Barrios: {', '.join(barrios)}.\n")
        mensajes = [{"role": "system", "content": SISTEMA + "\n\n" + contexto}]
        for p, t, frase, salida in EJEMPLOS:
            mensajes.append({"role": "user", "content": self._turno(p, t, frase)})
            mensajes.append({"role": "assistant", "content": json.dumps(salida, ensure_ascii=False)})
        mensajes.append({"role": "user", "content": self._turno(pregunta, tema, texto, paso)})
        return mensajes

    @staticmethod
    def _turno(pregunta, tema, frase, paso=""):
        decision = f"Decisión pendiente: {paso}\n" if paso else ""
        return (f"Pregunta del asistente: {pregunta or '—'}\n"
                f"Actividad de la que se habla: {tema or '—'}\n"
                f"{decision}"
                f"Frase del usuario: {frase}")

    def interpretar(self, texto: str, *, pregunta: str = "", tema: str | None = None,
                    actividades: list[str] = (), barrios: list[str] = (), paso: str = "") -> Interpretacion | None:
        inicio = time.perf_counter()
        self.llamadas += 1
        respuesta = self.modelo.generar(self._mensajes(texto, pregunta, tema, actividades, barrios, paso), self.max_tokens)
        self.ultimo_ms = (time.perf_counter() - inicio) * 1000
        return leer_json(respuesta)
