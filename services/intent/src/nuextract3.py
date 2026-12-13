"""Inferencia local del adaptador de PuenteVoz entrenado para el dictado."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Lock

MODELO = "numind/NuExtract3"
REVISION = "c99dc8f5641b866aa0192b6ea78f84bf9f3535f1"
BANCO = "31ab4869ca68e5bb9f0167b1573f62da661e2f5a70196d90ce17b81e540726e8"
DIRECTORIO = Path(__file__).resolve().parents[3] / "models" / "NuExtract3"
ADAPTADOR = DIRECTORIO / "adaptador"
CACHE_BASE = DIRECTORIO / "base"
MAX_ENTRADA = 512
MAX_SALIDA = 96

PREGUNTAS = {
    "telefono": "¿Cuál es tu teléfono de contacto?",
    "dni": "¿Cuál es tu DNI? Di las cifras y la letra.",
    "documento": "¿Cuál es tu número de documento? Puedes dictar un DNI o un NIE con sus letras.",
    "codigo_postal": "¿Cuál es tu código postal?",
    "email": "¿Cuál es tu correo electrónico?",
}
CAMPOS = frozenset(PREGUNTAS)
NORMALIZACION = {
    "telefono": "Nueve dígitos en una cadena sin espacios ni prefijo +34.",
    "dni": "Un DNI de ocho dígitos con su letra, en mayúsculas, sin espacios.",
    "documento": "Un DNI o NIE completo, con todas sus letras dictadas, en mayúsculas, sin espacios.",
    "codigo_postal": "Cinco dígitos en una cadena, preservando los ceros iniciales.",
    "email": "Dirección escrita con @ y puntos, sin espacios. Si solo dice el dominio Gmail, usa gmail.com.",
}


def comprobar_adaptador(ruta: Path) -> None:
    for archivo in ("adapter_config.json", "adapter_model.safetensors"):
        if not (ruta / archivo).is_file():
            raise FileNotFoundError(f"Falta {archivo} en el adaptador de NuExtract3.")
    manifiesto = json.loads((ruta.parent / "experimento.json").read_text(encoding="utf-8"))
    if (manifiesto.get("modelo"), manifiesto.get("revision_hf"), manifiesto.get("banco_sha256")) != (
            MODELO, REVISION, BANCO):
        raise ValueError("El adaptador pertenece a otra revisión del modelo o del banco de dictado.")
    config = json.loads((ruta / "adapter_config.json").read_text(encoding="utf-8"))
    if config.get("base_model_name_or_path") != MODELO or config.get("peft_type") != "LORA":
        raise ValueError("La configuración del adaptador no corresponde a NuExtract3 LoRA.")


class NuExtract3Local:
    def __init__(self, adaptador: Path):
        comprobar_adaptador(adaptador)
        import torch
        from peft import PeftModel, prepare_model_for_kbit_training
        from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig

        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        cuantizacion = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                         bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype)
        opciones = {"revision": REVISION, "cache_dir": CACHE_BASE, "local_files_only": True,
                    "trust_remote_code": False}
        self.procesador = AutoProcessor.from_pretrained(MODELO, **opciones)
        self.tokenizador = self.procesador.tokenizer
        if self.tokenizador.eos_token_id is None:
            raise ValueError("El tokenizador de NuExtract3 necesita un token de fin.")
        if self.tokenizador.pad_token_id is None:
            self.tokenizador.pad_token = self.tokenizador.eos_token
        base = AutoModelForImageTextToText.from_pretrained(
            MODELO, **opciones, dtype=dtype, quantization_config=cuantizacion, device_map={"": 0},
        )
        # La preparación numérica reproduce la restauración del adaptador en el notebook.
        base.config.use_cache = False
        base.config.text_config.use_cache = False
        base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)
        self.modelo = PeftModel.from_pretrained(base, adaptador, is_trainable=False).eval()
        self.dispositivo = next(self.modelo.parameters()).device
        self.torch = torch
        self.cerrojo = Lock()

    def __call__(self, texto: str, campo: str) -> str | None:
        instrucciones = (
            "Extrae solo el dato aportado por el usuario para el campo esperado. "
            "La pregunta y el dato anterior son contexto; no extraigas valores de ellos. "
            "Si el usuario corrige un valor de forma inequívoca, usa el nuevo. "
            "Devuelve null si el usuario duda, ofrece alternativas, da un dato de otro campo, "
            "pide saltarlo o el dato es incompleto. Convierte cifras y bloques de números dictados a dígitos. "
            "Devuelve exactamente un objeto JSON con la clave indicada. " + NORMALIZACION[campo]
        )
        turno = (f"Campo esperado: {campo}\nPregunta anterior: {PREGUNTAS[campo]}\n"
                 f"Transcripción del usuario: {texto}")
        mensajes = [{"role": "user", "content": [{"type": "text", "text": turno}]}]
        # El servidor atiende sesiones en paralelo. Se serializa la generación en la GPU.
        with self.cerrojo, self.torch.inference_mode():
            prompt = self.procesador.apply_chat_template(
                mensajes, tokenize=False, add_generation_prompt=True,
                template=json.dumps({campo: "string"}), instructions=instrucciones, enable_thinking=False,
            )
            tokens = self.tokenizador.encode(prompt, add_special_tokens=False)
            if not tokens or len(tokens) > MAX_ENTRADA:
                return None
            ids = self.torch.tensor([tokens], device=self.dispositivo)
            salida = self.modelo.generate(
                input_ids=ids, attention_mask=self.torch.ones_like(ids), max_new_tokens=MAX_SALIDA,
                do_sample=False, use_cache=True, pad_token_id=self.tokenizador.pad_token_id,
                eos_token_id=self.tokenizador.eos_token_id,
            )
            return self.tokenizador.decode(salida[0, ids.shape[1]:], skip_special_tokens=True,
                                           clean_up_tokenization_spaces=False)
