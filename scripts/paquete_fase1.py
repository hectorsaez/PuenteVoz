"""Empaquetado local para Kaggle. Ejecutar desde la raíz de PuenteVoz."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

destino = Path("data/puentevoz_fase1.zip")
with ZipFile(destino, "w", compression=ZIP_DEFLATED, compresslevel=1) as z:
    for root in (
        "models/BETO",
        "models/E5-small",
        "services/api/src",
        "services/intent/src",
        "services/orchestrator/src",
        "datasets/actividades",
    ):
        for path in sorted(Path(root).rglob("*")):
            if (
                path.suffix in {".json", ".py", ".safetensors", ".txt"}
                and not path.name.startswith(".")
                and not path.is_symlink()
            ):
                z.write(path)
    for path in (
        "datasets/actividades/cmapm_centros.csv",
        "datasets/actividades/barrios_vecinos.csv",
        "data/resumen_benchmark.json",
        "shared/modelos_voz.py",
        "scripts/perfil_aislado.py",
        "scripts/medir_limites.py",
    ):
        z.write(path)
    with ZipFile("notebooks/resultados_qwen_dictado.zip") as original:
        for name in ("adapter_model.safetensors", "adapter_config.json"):
            z.writestr(
                "lora/" + name, original.read("resultados_qwen_dictado/lora_v2/" + name)
            )
    z.writestr("pv_fase1_v1.txt", "PuenteVoz fase 1")
print(destino, destino.stat().st_size)
