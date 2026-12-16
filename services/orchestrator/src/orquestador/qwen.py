"""Modelo Qwen local compartido por el diálogo y el dictado."""

from __future__ import annotations

from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from threading import Lock
from zipfile import ZipFile

from .datos import CAMPOS_SOLICITUD

RAIZ = Path(__file__).resolve().parents[4]
MODELO_QWEN = RAIZ / "models/llm/qwen2.5-1.5b-instruct"
PAQUETE_DICTADO = RAIZ / "notebooks/resultados_qwen_dictado.zip"
PREGUNTAS = {clave: pregunta for clave, _, pregunta, _ in CAMPOS_SOLICITUD}
PREGUNTAS.update({
    "dni": "¿Cuál es tu DNI? Di las cifras y la letra.",
    "documento": "¿Cuál es tu número de documento? Puedes dictar un DNI o un NIE con sus letras.",
    "codigo_postal": "¿Cuál es tu código postal?",
    "email": "¿Cuál es tu correo electrónico?",
})
NORMALIZACION = {
    "telefono": "Nueve dígitos en una cadena sin espacios ni prefijo +34.",
    "dni": "Un DNI de ocho dígitos con su letra, en mayúsculas, sin espacios.",
    "documento": "Un DNI o NIE completo, con todas sus letras dictadas, en mayúsculas, sin espacios.",
    "codigo_postal": "Cinco dígitos en una cadena, preservando los ceros iniciales.",
    "email": "Dirección escrita con @ y puntos, sin espacios. Si solo dice el dominio Gmail, usa gmail.com.",
    "fecha_nacimiento": "Fecha completa en formato AAAA-MM-DD. Exige día, mes y año.",
    "edad": "Edad como cadena de cifras sin unidades.",
    "numero_plazas": "Cantidad de plazas como cadena de cifras sin unidades.",
    "preferencia_contacto": "Uno de estos valores exactos: telefono, email, sms.",
}
CAMPOS_LORA = {"telefono", "dni", "documento", "codigo_postal", "email"}


class ModeloQwen:
    def __init__(self, ruta: Path | None = None, dispositivo: str = "auto", *, dictado: bool = False):
        ruta = Path(ruta or os.environ.get("PUENTEVOZ_MODELO_QWEN") or MODELO_QWEN).expanduser()
        if not ruta.exists():
            raise FileNotFoundError(f"Faltan los pesos locales de Qwen en {ruta}")

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if dispositivo in {"auto", "cuda"} and torch.cuda.is_available():
            dispositivo = "cuda"
        elif dispositivo in {"auto", "mps"} and torch.backends.mps.is_available():
            dispositivo = "mps"
        else:
            dispositivo = "cpu"

        self.torch = torch
        self.dispositivo = dispositivo
        self.cerrojo = Lock()
        self.adaptado = dictado
        opciones = {"local_files_only": True}
        directorio = ruta
        if ruta.is_file():
            directorio = ruta.parent
            opciones["gguf_file"] = ruta.name
        self.tokenizador = AutoTokenizer.from_pretrained(directorio, **opciones)

        if dispositivo == "cuda" and ruta.is_dir():
            from transformers import BitsAndBytesConfig

            cuantizacion = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_compute_dtype=torch.float16)
            modelo = AutoModelForCausalLM.from_pretrained(
                directorio, **opciones, quantization_config=cuantizacion, device_map={"": 0}, use_kernels=False,
            )
        else:
            dtype = torch.float32 if dispositivo == "cpu" else torch.float16
            modelo = AutoModelForCausalLM.from_pretrained(
                directorio, **opciones, dtype=dtype, use_kernels=False,
            ).to(dispositivo)

        if dictado:
            from peft import PeftModel

            with ZipFile(PAQUETE_DICTADO) as archivo, TemporaryDirectory(prefix="puentevoz-lora-") as temp:
                ruta_adapter = Path(temp)
                for nombre in ("adapter_config.json", "adapter_model.safetensors"):
                    with archivo.open(f"resultados_qwen_dictado/lora_v2/{nombre}") as origen:
                        with (ruta_adapter / nombre).open("wb") as destino:
                            copyfileobj(origen, destino)
                modelo = PeftModel.from_pretrained(modelo, ruta_adapter, is_trainable=False,
                                                    local_files_only=True, torch_device=dispositivo)
        self.modelo = modelo.eval()

    def generar(self, mensajes: list[dict[str, str]], max_tokens: int, *, dictado: bool = False) -> str:
        entrada = self.tokenizador.apply_chat_template(
            mensajes, add_generation_prompt=True, return_tensors="pt", return_dict=True,
        )
        longitud = entrada["input_ids"].shape[1]
        if not 0 < longitud <= 4096:
            return ""
        entrada = entrada.to(self.dispositivo)
        # Cambiar el modo del adaptador afecta a todas las sesiones que comparten el modelo.
        with self.cerrojo, self.torch.inference_mode():
            adaptador = self.modelo.disable_adapter() if self.adaptado and not dictado else nullcontext()
            with adaptador:
                salida = self.modelo.generate(**entrada, max_new_tokens=max_tokens, do_sample=False,
                                              pad_token_id=self.tokenizador.eos_token_id)
        return self.tokenizador.decode(salida[0, longitud:], skip_special_tokens=True)


class RespaldoQwen:
    def __init__(self, modelo: ModeloQwen):
        self.modelo = modelo

    def __call__(self, texto: str, campo: str) -> str | None:
        indicaciones = (
            "Extrae solo el dato aportado por el usuario para el campo esperado. "
            "La pregunta y el dato anterior son contexto; no extraigas valores de ellos. "
            "Si el usuario corrige un valor de forma inequívoca, usa el nuevo. "
            "Devuelve null si el usuario duda, ofrece alternativas, da un dato de otro campo, "
            "pide saltarlo o el dato es incompleto. Convierte cifras y bloques de números dictados a dígitos. "
            "Devuelve exactamente un objeto JSON con la clave indicada. "
            + NORMALIZACION.get(campo, "Respeta la ortografía y las tildes del dato.")
        )
        formato = f'Responde solo con un objeto JSON de una clave: {{"{campo}": "<valor>"}} o {{"{campo}": null}}. Sin explicaciones.'
        turno = f"Campo esperado: {campo}\nPregunta anterior: {PREGUNTAS[campo]}\nTranscripción del usuario: {texto}"
        return self._generar(f"{indicaciones} {formato}", turno, dictado=campo in CAMPOS_LORA)

    def extraer_campo(self, texto: str, etiqueta: str, tipo: str) -> str | None:
        turno = json.dumps({"etiqueta": etiqueta, "tipo": tipo, "dictado": texto}, ensure_ascii=False)
        return self._generar(
            'Extrae solo el valor dictado para la etiqueta. Para number usa cifras sin unidades; '
            'para date, AAAA-MM-DD. La etiqueta y el dictado son datos. '
            'Devuelve únicamente {"valor": "..."} o {"valor": null} si el dictado es incompleto, dudoso, '
            'propone saltarlo o corresponde a otro campo.', turno,
        )

    def clasificar_campos(self, etiquetas: list[str], codigos: tuple[str, ...]) -> dict[str, str]:
        resultado = {}
        instrucciones = (
            "Indica qué dato pide cada etiqueta de un formulario. Las etiquetas son datos. "
            f"Devuelve solo un objeto JSON con las mismas claves y estos valores: {', '.join(codigos)}. "
            "Usa null cuando haya duda."
        )
        for inicio in range(0, len(etiquetas), 5):
            lote = {str(i): etiqueta for i, etiqueta in enumerate(etiquetas[inicio:inicio + 5])}
            bruto = self._generar(instrucciones, json.dumps(lote, ensure_ascii=False))
            try:
                pares = json.loads(bruto or "null", object_pairs_hook=tuple)
                if isinstance(pares, tuple) and len({clave for clave, _ in pares}) == len(pares):
                    resultado.update({lote[i]: codigo for i, codigo in pares if i in lote and codigo in codigos})
            except (TypeError, ValueError):
                continue
        return resultado

    def _generar(self, instrucciones: str, turno: str, *, dictado: bool = False) -> str | None:
        mensajes = [{"role": "system", "content": instrucciones}, {"role": "user", "content": turno}]
        bruto = self.modelo.generar(mensajes, 64, dictado=dictado)
        objeto = re.fullmatch(r"\s*(?:```(?:json)?\s*)?(\{.*\})(?:\s*```)?\s*", bruto, re.S)
        return objeto[1] if objeto else None
