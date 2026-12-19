"""Informe de la prueba de esfuerzo (`casos_estres.py`): fallos agrupados por recorrido y por paso, con ejemplos.

    python scripts/informe_estres.py data/estres-AAAAMMDD-HHMM.jsonl > docs/pruebas-esfuerzo-AAAA-MM-DD.md
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def main(ruta: Path):
    filas = [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines()]
    total, bien = len(filas), sum(not f["primer_fallo"] for f in filas)
    por_familia = defaultdict(Counter)
    grupos = defaultdict(list)  # (paso que falla, motivo de la respuesta) → ejemplos
    muletillas = Counter()
    for f in filas:
        por_familia[f["familia"]]["ok" if not f["primer_fallo"] else "fallo"] += 1
        for p in f["pasos"]:
            if "muletillas" in p and p["muletillas"]:
                muletillas["dichas"] += 1
                muletillas["entendidas"] += not p.get("no_entendida")
        if not f["primer_fallo"]:
            continue
        pasos = f["pasos"]
        i = next((n for n, p in enumerate(pasos) if p.get("error")), len(pasos) - 1)
        p = pasos[i]
        antes = pasos[i - 1] if i else {}
        clave = (f["primer_fallo"], p.get("motivo") or p.get("error") or "?")
        grupos[clave].append({"id": f["id"], "familia": f["familia"], "pregunta": antes.get("respuesta", ""),
                              "dice": p.get("usuario", ""), "responde": p.get("respuesta", ""),
                              "estado": p.get("estado")})
    print(f"# Prueba de esfuerzo de la compra de entradas ({ruta.stem})\n")
    print(f"Contra el clon local, con `scripts/casos_estres.py` (400 conversaciones sintéticas, 20 recorridos × 20 "
          f"variantes). Ninguna frase se usa para entrenar.\n")
    print(f"**Conversaciones completas sin fallo: {bien} de {total} ({100 * bien / total:.1f} %).**")
    if muletillas["dichas"]:
        print(f" Frases retocadas (dictado o muletillas) entendidas a la primera: {muletillas['entendidas']} de "
              f"{muletillas['dichas']}.")
    print("\n## Por recorrido\n\n| Recorrido | Bien | Fallan |\n|---|---:|---:|")
    for familia, c in por_familia.items():
        print(f"| {familia} | {c['ok']} | {c['fallo']} |")
    print("\n## Fallos agrupados (primer fallo de cada conversación)\n")
    print("Cada grupo: el paso que se esperaba, lo que contestó PuenteVoz (motivo) y hasta tres ejemplos.\n")
    for (objetivo, motivo), ejemplos in sorted(grupos.items(), key=lambda x: -len(x[1])):
        familias = Counter(e["familia"] for e in ejemplos)
        print(f"### {len(ejemplos)} × se esperaba «{objetivo}», respondió con «{motivo}»\n")
        print("Recorridos: " + ", ".join(f"{k} ({n})" for k, n in familias.most_common()) + "\n")
        for e in ejemplos[:3]:
            print(f"- `{e['id']}` PuenteVoz: «{e['pregunta'][:140]}»  \n  Persona: «{e['dice']}»  \n"
                  f"  PuenteVoz: «{e['responde'][:160]}» (estado {e['estado']})")
        print()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
