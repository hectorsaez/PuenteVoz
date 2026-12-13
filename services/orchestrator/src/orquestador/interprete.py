"""Intérprete LLM local de respaldo (opción B del plan A+B).

Solo entra cuando BETO y las reglas no entienden una frase. Traduce la frase a una estructura
cerrada; **no decide nada**: el gestor valida la actividad contra el catálogo y el lugar contra
la lista de barrios y municipios, y no acepta nada sin un «sí» claro.

Funciona sin red: carga un GGUF de models/llm con `transformers` en GPU. No registra lo que
dice el usuario.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import time

TIPOS = ("pedir_actividad", "dar_lugar", "aceptar", "rechazar", "saludo", "otra")
RAIZ = Path(__file__).resolve().parents[4]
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

Clasifica la ÚLTIMA frase del usuario y responde SOLO con un objeto JSON:
{"tipo": "...", "actividad": "...", "lugar": "..."}

tipo puede ser:
- "pedir_actividad": quiere una actividad. En "actividad" pon el nombre EXACTO de la lista que corresponde, aunque esté mal oída o dicha con otras palabras. Si no corresponde claramente a ninguna, usa "otra".
- "dar_lugar": dice dónde vive o dónde buscar. En "lugar" pon el barrio, municipio o código postal (de la lista si está mal oído).
- "aceptar": dice que sí a la propuesta.
- "rechazar": dice que no a la propuesta.
- "saludo": solo saluda.
- "otra": cualquier otra cosa o si dudas.

No inventes. Si dudas, "otra". Deja vacíos los campos que no apliquen."""

EJEMPLOS = [
    ("¿En qué puedo ayudarte?", "", "kiero aser tai chi",
     {"tipo": "pedir_actividad", "actividad": "Taichí", "lugar": ""}),
    ("¿En qué barrio o código postal vives? Si te da igual, dímelo.", "Coro", "en rusafa que es donde vivo",
     {"tipo": "dar_lugar", "actividad": "", "lugar": "Russafa"}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "pues venga vamos",
     {"tipo": "aceptar", "actividad": "", "lugar": ""}),
    ("Tengo Coro en Patraix. ¿Te interesa?", "Coro", "uf no eso no me va",
     {"tipo": "rechazar", "actividad": "", "lugar": ""}),
    ("¿En qué puedo ayudarte?", "", "qué hora es",
     {"tipo": "otra", "actividad": "", "lugar": ""}),
]


@dataclass(frozen=True)
class Interpretacion:
    tipo: str
    actividad: str = ""
    lugar: str = ""


def leer_json(texto: str) -> Interpretacion | None:
    m = re.search(r"\{.*?\}", texto, re.S)
    if not m:
        return None
    try:
        datos = json.loads(m[0])
    except ValueError:
        return None
    tipo = str(datos.get("tipo", "")).strip()
    if tipo not in TIPOS:
        return None
    return Interpretacion(tipo, str(datos.get("actividad") or "").strip(), str(datos.get("lugar") or "").strip())


class InterpreteLocal:
    """Qwen2.5-1.5B-Instruct en GPU con `transformers`, comprimido a 4 bits (bitsandbytes NF4).

    Medido el 13/12/2026 (RTX 4050 6 GB): ~1,6 GB de VRAM y 0,6–0,9 s por frase. En fp16
    ocupaba 3,4 GB y no cabía junto a Whisper, BETO y E5; en 8 bits era 2–4 veces más lento.
    Necesita `bitsandbytes` y `accelerate` (sin compilador CUDA).
    """

    def __init__(self, ruta: Path | None = None, dispositivo: str = "cuda", max_tokens: int = 48):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        ruta = Path(ruta) if ruta else (CONVERTIDO if (CONVERTIDO / "config.json").is_file() else GGUF)
        if not ruta.exists():
            raise FileNotFoundError(f"No encuentro el modelo del intérprete: {ruta}")
        self.torch = torch
        if ruta.is_dir() and dispositivo == "cuda":
            from transformers import BitsAndBytesConfig
            self.tok = AutoTokenizer.from_pretrained(ruta)
            q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                   bnb_4bit_compute_dtype=torch.float16)
            # use_kernels=False: sin él, transformers ≥5 pide kernels a la Hub y falla sin red.
            self.modelo = AutoModelForCausalLM.from_pretrained(ruta, quantization_config=q, device_map="cuda",
                                                               use_kernels=False).eval()
        elif ruta.is_dir():
            self.tok = AutoTokenizer.from_pretrained(ruta)
            self.modelo = AutoModelForCausalLM.from_pretrained(ruta, dtype=torch.float32).to(dispositivo).eval()
        else:
            self.tok = AutoTokenizer.from_pretrained(ruta.parent, gguf_file=ruta.name)
            self.modelo = AutoModelForCausalLM.from_pretrained(
                ruta.parent, gguf_file=ruta.name, dtype=torch.float16).to(dispositivo).eval()
        self.dispositivo = dispositivo
        self.max_tokens = max_tokens
        self.llamadas = 0
        self.ultimo_ms = 0.0

    def _mensajes(self, texto, pregunta, tema, actividades, barrios):
        contexto = (f"Actividades del catálogo: {', '.join(actividades)}.\n"
                    f"Barrios: {', '.join(barrios)}.\n")
        mensajes = [{"role": "system", "content": SISTEMA + "\n\n" + contexto}]
        for p, t, frase, salida in EJEMPLOS:
            mensajes.append({"role": "user", "content": self._turno(p, t, frase)})
            mensajes.append({"role": "assistant", "content": json.dumps(salida, ensure_ascii=False)})
        mensajes.append({"role": "user", "content": self._turno(pregunta, tema, texto)})
        return mensajes

    @staticmethod
    def _turno(pregunta, tema, frase):
        return (f"Pregunta del asistente: {pregunta or '—'}\n"
                f"Actividad de la que se habla: {tema or '—'}\n"
                f"Frase del usuario: {frase}")

    def interpretar(self, texto: str, *, pregunta: str = "", tema: str | None = None,
                    actividades: list[str] = (), barrios: list[str] = ()) -> Interpretacion | None:
        inicio = time.perf_counter()
        self.llamadas += 1
        entrada = self.tok.apply_chat_template(self._mensajes(texto, pregunta, tema, actividades, barrios),
                                               add_generation_prompt=True, return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            salida = self.modelo.generate(entrada, max_new_tokens=self.max_tokens, do_sample=False,
                                          pad_token_id=self.tok.eos_token_id)
        respuesta = self.tok.decode(salida[0, entrada.shape[1]:], skip_special_tokens=True)
        self.ultimo_ms = (time.perf_counter() - inicio) * 1000
        return leer_json(respuesta)
