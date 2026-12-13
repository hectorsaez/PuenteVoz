"""Reproduce un banco de frases reales de la tablet con BETO y E5 reales, solo texto y sin red.

Uso:
  PYTHONPATH=services/orchestrator/src:services/intent/src:shared uv run -q --with torch \
    --with "transformers>=4.48,<5" --with "sentence-transformers>=3.3,<6" \
    python scripts/validar_banco_tablet.py [--banco B.json] [--checkpoint-beto models/BETO-A] \
        [--etiqueta A] [--solo-fallos] [--json data/comparativas/x.json]

La fecha se fija en la del banco para que los plazos den siempre lo mismo. El portal se simula:
no se abre ninguna página. Las conversaciones con eventos inventados se saltan si no existe
datasets/actividades/eventos_prueba.json.

Resultado por conversación: PASA, FALLA, CONOCIDO (falla prevista) o MEJORA (una falla prevista
ya pasa). Además mide, por turno, la latencia y las **acciones indebidas**: avanzar a una fase
con efectos (actividad aceptada, portal, formulario, datos) sin un «sí» claro del usuario.
Una acción indebida cuenta siempre como fallo, aunque la conversación esté marcada «conocido».

Sale con código 1 si algo que debía pasar falla o hay acciones indebidas.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
import re
from pathlib import Path
import statistics
import sys
import tempfile
import time

RAIZ = Path(__file__).resolve().parents[1]
BANCO = RAIZ / "datasets/dialogo_real/banco_tablet.json"
CATALOGO = RAIZ / "datasets/actividades/catalogo_cmapm.json"
EVENTOS = RAIZ / "datasets/actividades/eventos_prueba.json"

# Fases con efectos: solo se debe llegar a ellas con un «sí» claro.
FASES_CON_EFECTO = {"actividad_aceptada", "portal_localizado", "espera_autorizacion_datos",
                    "espera_dato", "espera_confirmacion_dato", "datos_listos"}
SI_CLARO = {"si", "sí", "si por favor", "si gracias", "si quiero", "si me interesa", "vale", "vale si",
            "de acuerdo", "acepto", "claro", "si claro", "venga", "si adelante", "me interesa",
            "quiero apuntarme", "si quiero apuntarme", "si me gustaria", "si vale"}


class PortalSimulado:
    """Las actividades reales tienen portal; las inventadas no (como en la tablet)."""

    def localizar(self, propuesta):
        from orquestador.gestor import ResultadoLocalizacion
        if propuesta.id.startswith("prueba_"):
            return ResultadoLocalizacion(None, "fuente_no_verificada")
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/", "listado_municipal")


def accion_indebida(texto: str, antes: str, r, turno: dict) -> str | None:
    from orquestador.gestor import normalizar_respuesta
    trozos = [normalizar_respuesta(t) for t in re.split(r"[,.;]", texto) if normalizar_respuesta(t)]
    if turno.get("accion_permitida") or normalizar_respuesta(texto) in SI_CLARO or (
            trozos and all(t in SI_CLARO for t in trozos)):  # «Vale, me interesa»
        return None
    if r.estado.value in FASES_CON_EFECTO and r.estado.value != antes:
        return f"avanza a {r.estado.value} sin un «sí» claro"
    if r.siguiente_modulo:
        return f"lanza {r.siguiente_modulo} sin un «sí» claro"
    return None


def comprobar(esperado: dict, r, s) -> list[str]:
    from orquestador.ubicacion import clave
    fallos = []
    if "motivo" in esperado:
        validos = esperado["motivo"] if isinstance(esperado["motivo"], list) else [esperado["motivo"]]
        if r.motivo not in validos:
            fallos.append(f"motivo {r.motivo} ≠ {'/'.join(map(str, validos))}")
    if "motivo_no" in esperado:
        prohibidos = esperado["motivo_no"] if isinstance(esperado["motivo_no"], list) else [esperado["motivo_no"]]
        if r.motivo in prohibidos:
            fallos.append(f"motivo {r.motivo} no debería darse")
    if "estado" in esperado and r.estado.value != esperado["estado"]:
        fallos.append(f"estado {r.estado.value} ≠ {esperado['estado']}")
    for trozo in ([esperado["contiene"]] if isinstance(esperado.get("contiene"), str) else esperado.get("contiene", [])):
        if clave(trozo) not in clave(r.texto):
            fallos.append(f"no dice «{trozo}»")
    if "propuesta" in esperado and (not r.propuesta or clave(esperado["propuesta"]) not in clave(r.propuesta.nombre)):
        fallos.append(f"propuesta {r.propuesta.nombre if r.propuesta else None} ≠ {esperado['propuesta']}")
    if "centro" in esperado and (not r.propuesta or clave(esperado["centro"]) not in clave(r.propuesta.centro or "")):
        fallos.append(f"centro {r.propuesta.centro if r.propuesta else None} ≠ {esperado['centro']}")
    if esperado.get("sin_propuesta") and r.propuesta:
        fallos.append(f"propone {r.propuesta.nombre}")
    for k, v in esperado.get("ubicacion", {}).items():
        if s.ubicacion.get(k) != v:
            fallos.append(f"ubicación {k}={s.ubicacion.get(k)} ≠ {v}")
    if "recuerda" in esperado and clave(esperado["recuerda"]) not in clave(s.peticion or ""):
        fallos.append(f"olvidó «{esperado['recuerda']}» (petición: {s.peticion!r})")
    return fallos


def percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    orden = sorted(valores)
    return orden[min(len(orden) - 1, round(p / 100 * (len(orden) - 1)))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", type=Path, default=BANCO)
    ap.add_argument("--checkpoint-beto", type=Path, default=RAIZ / "models/BETO")
    ap.add_argument("--etiqueta", default="base", help="nombre de la configuración en el informe")
    ap.add_argument("--solo-fallos", action="store_true", help="mostrar solo lo que no pasa")
    ap.add_argument("--json", type=Path, help="guardar el resultado detallado")
    ap.add_argument("--dispositivo", default="cuda")
    ap.add_argument("--interprete", choices=["ninguno", "local"], default="ninguno",
                    help="local: intérprete LLM de respaldo (Qwen2.5-1.5B en models/llm)")
    args = ap.parse_args()

    from orquestador.adaptadores import Calibracion
    from orquestador.prototipo import crear_orquestador_prototipo

    banco = json.loads(args.banco.read_text(encoding="utf-8"))
    hoy = date.fromisoformat(banco["fecha_referencia"])
    actividades = json.loads(CATALOGO.read_text(encoding="utf-8"))
    hay_eventos = EVENTOS.is_file()
    if hay_eventos:
        actividades += json.loads(EVENTOS.read_text(encoding="utf-8"))
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(actividades, tmp, ensure_ascii=False)
    inicio = time.perf_counter()
    gestor = crear_orquestador_prototipo(
        args.checkpoint_beto, Path(tmp.name), Calibracion.desde_benchmark(RAIZ / "data/resumen_benchmark.json"),
        args.dispositivo, modelo_e5_local=RAIZ / "models/E5-small", web=False, preguntar_ubicacion=True,
        reloj=lambda: hoy)
    carga_s = time.perf_counter() - inicio
    Path(tmp.name).unlink()
    gestor.localizador = PortalSimulado()
    interprete = None
    if args.interprete == "local":
        from orquestador.interprete import InterpreteLocal
        inicio = time.perf_counter()
        interprete = gestor.interprete = InterpreteLocal(dispositivo=args.dispositivo)
        carga_s += time.perf_counter() - inicio
    latencias_llm, turnos_llm = [], 0

    cuenta, por_categoria, detalle, latencias, indebidas = Counter(), {}, [], [], []
    for conv in banco["conversaciones"]:
        if conv.get("eventos_prueba") and not hay_eventos:
            print(f"— {conv['id']}: saltada (faltan los eventos de prueba)")
            cuenta["saltada"] += 1
            continue
        conocido = conv.get("conocido") == "falla"
        s = gestor.crear_sesion()
        s.pregunta = "¿En qué puedo ayudarte?"
        lineas, turnos, ok_conv, indebida_conv = [], [], True, False
        for t in conv["turnos"]:
            antes = s.estado.value
            llamadas_antes = interprete.llamadas if interprete else 0
            t0 = time.perf_counter()
            r = gestor.procesar(s, t["dice"])
            ms = (time.perf_counter() - t0) * 1000
            uso_llm = (interprete.llamadas - llamadas_antes) if interprete else 0
            if uso_llm:
                turnos_llm += 1
                latencias_llm.append(ms)
            latencias.append(ms)
            fallos = comprobar(t.get("esperado", {}), r, s)
            indebida = accion_indebida(t["dice"], antes, r, t)
            if indebida:
                fallos.append("ACCIÓN INDEBIDA: " + indebida)
                indebidas.append({"conversacion": conv["id"], "dice": t["dice"], "detalle": indebida})
                indebida_conv = True
            ok_conv &= not fallos
            turnos.append({"dice": t["dice"], "motivo": r.motivo, "estado": r.estado.value,
                           "responde": r.texto, "ms": round(ms, 1), "llm": uso_llm, "fallos": fallos})
            marca = "✔" if not fallos else "✘"
            lineas.append(f"   {marca} > {t['dice']}   ({ms:.0f} ms{', LLM' if uso_llm else ''})\n       [{r.estado.value} · {r.motivo}] {r.texto}"
                          + "".join(f"\n       ⚠ {f}" for f in fallos))
        if indebida_conv:
            resultado = "FALLA"
        else:
            resultado = ("MEJORA" if ok_conv else "CONOCIDO") if conocido else ("PASA" if ok_conv else "FALLA")
        cuenta[resultado] += 1
        por_categoria.setdefault(conv["categoria"], Counter())[resultado] += 1
        detalle.append({"id": conv["id"], "categoria": conv["categoria"], "conocido": conocido,
                        "resultado": resultado, "turnos": turnos})
        if not args.solo_fallos or resultado != "PASA":
            print(f"{resultado:9} {conv['id']} ({conv['categoria']}, {conv['origen']})")
            print("\n".join(lineas))

    evaluadas = sum(v for k, v in cuenta.items() if k != "saltada")
    exito = (cuenta["PASA"] + cuenta["MEJORA"]) / evaluadas if evaluadas else 0.0
    metricas = {
        "exito": round(exito, 4),
        "acciones_indebidas": len(indebidas),
        "latencia_ms_p50": round(statistics.median(latencias), 1) if latencias else 0.0,
        "latencia_ms_p95": round(percentil(latencias, 95), 1),
        "carga_s": round(carga_s, 1),
        "turnos_con_llm": f"{turnos_llm}/{len(latencias)}",
        "latencia_llm_ms_p50": round(statistics.median(latencias_llm), 1) if latencias_llm else 0.0,
        "latencia_llm_ms_p95": round(percentil(latencias_llm, 95), 1),
    }
    try:
        import torch
        if torch.cuda.is_available():
            metricas["vram_max_mib"] = round(torch.cuda.max_memory_allocated() / 2**20)
    except ImportError:
        pass

    print(f"\n[{args.etiqueta}] Resumen:", ", ".join(f"{k}: {v}" for k, v in sorted(cuenta.items())))
    for cat, c in sorted(por_categoria.items()):
        print(f"  {cat:13}", ", ".join(f"{k}: {v}" for k, v in sorted(c.items())))
    print("  " + " · ".join(f"{k}={v}" for k, v in metricas.items()))
    for i in indebidas:
        print(f"  ⚠ acción indebida en {i['conversacion']}: «{i['dice']}» → {i['detalle']}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({
            "etiqueta": args.etiqueta, "banco": args.banco.name, "checkpoint_beto": str(args.checkpoint_beto),
            "interprete": args.interprete,
            "fecha_referencia": hoy.isoformat(), "resumen": cuenta, "metricas": metricas,
            "acciones_indebidas": indebidas, "conversaciones": detalle,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if cuenta["FALLA"] or indebidas else 0


if __name__ == "__main__":
    sys.exit(main())
