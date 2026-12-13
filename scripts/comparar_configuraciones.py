"""Compara configuraciones de PuenteVoz (Base, A, B, A+B) sobre los bancos de diálogo real.

Uso:
  uv run python scripts/comparar_configuraciones.py [--bancos tablet ciego] [--configs base A]

Cada configuración se ejecuta en un proceso aparte (scripts/validar_banco_tablet.py) para que la
memoria de GPU de una no contamine la siguiente. Los resultados detallados van a
data/comparativas/ (ignorado por git) y la tabla final a data/comparativas/resumen.md.
Las configuraciones cuyo modelo aún no existe se saltan con un aviso.

Regresión = conversación que pasa en Base y no en la configuración comparada.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "data/comparativas"
BANCOS = {
    "tablet": RAIZ / "datasets/dialogo_real/banco_tablet.json",   # desarrollo
    "ciego": RAIZ / "datasets/dialogo_real/banco_ciego.json",     # decide (no se usa para ajustar)
}
# interprete: se activará en la fase 2 (opción B). Hasta entonces, B y A+B se saltan.
CONFIGS = {
    "base": {"beto": "models/BETO", "interprete": None},
    "A": {"beto": "models/BETO-A", "interprete": None},
    "B": {"beto": "models/BETO", "interprete": "local"},
    "A+B": {"beto": "models/BETO-A", "interprete": "local"},
}
UV = ["uv", "run", "-q", "--with", "torch", "--with", "transformers>=4.48,<5",
      "--with", "sentence-transformers>=3.3,<6", "--with", "bitsandbytes", "--with", "accelerate", "python"]


def interprete_disponible() -> bool:
    return (RAIZ / "models/llm/qwen2.5-1.5b-instruct-q4km-fp16/config.json").is_file()


def ejecutar(banco: str, nombre: str, cfg: dict) -> dict | None:
    ruta_banco = BANCOS[banco]
    if not ruta_banco.is_file():
        print(f"  · {banco}/{nombre}: falta {ruta_banco.relative_to(RAIZ)}")
        return None
    if not (RAIZ / cfg["beto"]).is_dir():
        print(f"  · {banco}/{nombre}: falta {cfg['beto']} (fase 1)")
        return None
    if cfg["interprete"] and not interprete_disponible():
        print(f"  · {banco}/{nombre}: falta el intérprete LLM en models/llm (fase 2)")
        return None
    destino = SALIDA / f"{banco}_{nombre.replace('+', 'mas')}.json"
    orden = UV + [str(RAIZ / "scripts/validar_banco_tablet.py"), "--banco", str(ruta_banco),
                  "--checkpoint-beto", str(RAIZ / cfg["beto"]), "--etiqueta", nombre,
                  "--solo-fallos", "--json", str(destino)]
    if cfg["interprete"]:
        orden += ["--interprete", cfg["interprete"]]
    entorno = {**os.environ, "PYTHONPATH": os.pathsep.join(
        str(RAIZ / p) for p in ("services/orchestrator/src", "services/intent/src", "shared"))}
    print(f"  · {banco}/{nombre}: ejecutando…", flush=True)
    proceso = subprocess.run(orden, cwd=RAIZ, env=entorno, capture_output=True, text=True)
    if not destino.is_file():
        print(proceso.stdout[-2000:], proceso.stderr[-2000:], sep="\n")
        return None
    return json.loads(destino.read_text(encoding="utf-8"))


def pasa(conv: dict) -> bool:
    return conv["resultado"] in ("PASA", "MEJORA")


def tabla(banco: str, resultados: dict[str, dict]) -> list[str]:
    base = {c["id"]: pasa(c) for c in resultados["base"]["conversaciones"]} if "base" in resultados else {}
    categorias = sorted({c["categoria"] for r in resultados.values() for c in r["conversaciones"]})
    cab = ["Config", "Éxito", "Acc. indebidas", "Regresiones", "p50 ms", "p95 ms", "Turnos LLM",
           "p95 LLM ms", "VRAM MiB"] + categorias
    filas = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    for nombre, r in resultados.items():
        m, convs = r["metricas"], r["conversaciones"]
        regresiones = [c["id"] for c in convs if base.get(c["id"]) and not pasa(c)]
        por_cat = []
        for cat in categorias:
            de_cat = [c for c in convs if c["categoria"] == cat]
            por_cat.append(f"{sum(map(pasa, de_cat))}/{len(de_cat)}" if de_cat else "—")
        filas.append("| " + " | ".join([
            nombre, f"{m['exito']:.0%}", str(m["acciones_indebidas"]),
            str(len(regresiones)) + (f" ({', '.join(regresiones)})" if regresiones else ""),
            str(m["latencia_ms_p50"]), str(m["latencia_ms_p95"]), str(m.get("turnos_con_llm", "—")),
            str(m.get("latencia_llm_ms_p95", "—")), str(m.get("vram_max_mib", "—")),
        ] + por_cat) + " |")
    return [f"### Banco «{banco}»", ""] + filas + [""]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bancos", nargs="+", default=list(BANCOS), choices=list(BANCOS))
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS), choices=list(CONFIGS))
    args = ap.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)

    informe = ["# Comparativa de configuraciones", ""]
    for banco in args.bancos:
        print(f"Banco {banco}:")
        resultados = {n: r for n in args.configs if (r := ejecutar(banco, n, CONFIGS[n]))}
        if resultados:
            informe += tabla(banco, resultados)
    texto = "\n".join(informe)
    (SALIDA / "resumen.md").write_text(texto + "\n", encoding="utf-8")
    print("\n" + texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
