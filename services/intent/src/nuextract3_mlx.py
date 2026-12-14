"""NuExtract3 de 4 bits con el adaptador PEFT de PuenteVoz en Apple Silicon."""

import json
from pathlib import Path
from threading import Lock

from nuextract3 import MAX_SALIDA, NuExtract3, comprobar_adaptador

MODELO_MLX = "numind/NuExtract3-mlx-4bits"
PREFIJO_PEFT = "base_model.model.model.language_model."
SUFIJO_A = ".lora_A.weight"
SUFIJO_B = ".lora_B.weight"


def aplicar_lora(modelo, adaptador: Path) -> None:
    import mlx.core as mx
    import mlx.nn as nn

    class LinealLoRA(nn.Module):
        def __init__(self, base, a, b, escala):
            super().__init__()
            self.base = base
            self.a = a
            self.b = b
            self.escala = escala

        def __call__(self, entrada):
            salida = self.base(entrada)
            ajuste = ((entrada.astype(self.a.dtype) @ self.a.T) @ self.b.T) * self.escala
            return salida + ajuste.astype(salida.dtype)

    config = json.loads((adaptador / "adapter_config.json").read_text(encoding="utf-8"))
    if (config.get("use_dora") or config.get("use_rslora") or config.get("rank_pattern")
            or config.get("alpha_pattern") or config.get("fan_in_fan_out")):
        raise ValueError("MLX requiere el adaptador LoRA de rango y escala uniformes de PuenteVoz.")

    rango = config["r"]
    escala = config["lora_alpha"] / rango
    pesos = mx.load(str(adaptador / "adapter_model.safetensors"))
    claves_a = {clave.removesuffix(SUFIJO_A) for clave in pesos if clave.endswith(SUFIJO_A)}
    claves_b = {clave.removesuffix(SUFIJO_B) for clave in pesos if clave.endswith(SUFIJO_B)}
    if not claves_a or claves_a != claves_b or len(pesos) != 2 * len(claves_a):
        raise ValueError("El adaptador contiene pares LoRA incompletos o pesos inesperados.")

    modulos = dict(modelo.named_modules())
    for clave in sorted(claves_a):
        if not clave.startswith(PREFIJO_PEFT):
            raise ValueError(f"Capa LoRA desconocida: {clave}")
        sufijo = clave.removeprefix(PREFIJO_PEFT)
        nombres = [nombre for nombre in (f"language_model.model.{sufijo}", f"language_model.{sufijo}")
                   if nombre in modulos]
        if len(nombres) != 1:
            raise ValueError(f"No se encuentra una capa MLX única para {sufijo}.")
        nombre = nombres[0]
        base = modulos[nombre]
        a = pesos[clave + SUFIJO_A]
        b = pesos[clave + SUFIJO_B]
        if isinstance(base, nn.QuantizedLinear):
            entradas = base.scales.shape[-1] * base.group_size
        elif isinstance(base, nn.Linear):
            entradas = base.weight.shape[1]
        else:
            raise ValueError(f"La capa MLX {nombre} no es lineal.")
        if a.shape != (rango, entradas) or b.shape != (base.weight.shape[0], rango):
            raise ValueError(f"Dimensiones LoRA incompatibles en {nombre}.")
        padre, atributo = nombre.rsplit(".", 1)
        setattr(modulos[padre], atributo, LinealLoRA(base, a, b, escala))


class NuExtract3MLX(NuExtract3):
    def __init__(self, adaptador: Path, modelo: str = MODELO_MLX):
        comprobar_adaptador(adaptador)
        import mlx.core as mx
        from mlx_vlm import generate, load

        if not mx.metal.is_available():
            raise RuntimeError("NuExtract3 MLX requiere acceso a Metal.")
        self.modelo, self.procesador = load(modelo, trust_remote_code=False)
        aplicar_lora(self.modelo, adaptador)
        self.tokenizador = self.procesador.tokenizer
        self.generar_mlx = generate
        self.cerrojo = Lock()

    def _inferir(self, prompt: str, tokens: list[int]) -> str:
        return self.generar_mlx(
            self.modelo, self.procesador, prompt, max_tokens=MAX_SALIDA, verbose=False,
        ).text
