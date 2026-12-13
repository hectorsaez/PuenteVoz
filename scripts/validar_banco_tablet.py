"""Reproduce el banco de frases reales de la tablet con BETO y E5 reales, solo texto y sin red.

Uso:
  PYTHONPATH=services/orchestrator/src:services/intent/src:shared uv run -q --with torch \
    --with "transformers>=4.48,<5" --with "sentence-transformers>=3.3,<6" \
    python scripts/validar_banco_tablet.py [--solo-fallos] [--json data/banco_tablet_resultado.json]

La fecha se fija en la del banco para que los plazos den siempre lo mismo. El portal se simula:
no se abre ninguna página. Las conversaciones con eventos inventados se saltan si no existe
datasets/actividades/eventos_prueba.json.

Resultado por turno: PASA, FALLA, CONOCIDO (falla prevista) o MEJORA (una falla prevista ya pasa).
Sale con código 1 solo si algo que debía pasar falla.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import sys
import tempfile

RAIZ = Path(__file__).resolve().parents[1]
BANCO = RAIZ / "datasets/dialogo_real/banco_tablet.json"
CATALOGO = RAIZ / "datasets/actividades/catalogo_cmapm.json"
EVENTOS = RAIZ / "datasets/actividades/eventos_prueba.json"


class PortalSimulado:
    """Las actividades reales tienen portal; las inventadas no (como en la tablet)."""

    def localizar(self, propuesta):
        from orquestador.gestor import ResultadoLocalizacion
        if propuesta.id.startswith("prueba_"):
            return ResultadoLocalizacion(None, "fuente_no_verificada")
        return ResultadoLocalizacion("https://www.valencia.es/apuntate-online/", "listado_municipal")


def comprobar(esperado: dict, r, s) -> list[str]:
    from orquestador.ubicacion import clave
    fallos = []
    if "motivo" in esperado:
        validos = esperado["motivo"] if isinstance(esperado["motivo"], list) else [esperado["motivo"]]
        if r.motivo not in validos:
            fallos.append(f"motivo {r.motivo} ≠ {'/'.join(validos)}")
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", type=Path, default=BANCO)
    ap.add_argument("--solo-fallos", action="store_true", help="mostrar solo los turnos que no pasan")
    ap.add_argument("--json", type=Path, help="guardar el resultado detallado")
    ap.add_argument("--dispositivo", default="cuda")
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
    gestor = crear_orquestador_prototipo(
        RAIZ / "models/BETO", Path(tmp.name), Calibracion.desde_benchmark(RAIZ / "data/resumen_benchmark.json"),
        args.dispositivo, modelo_e5_local=RAIZ / "models/E5-small", web=False, preguntar_ubicacion=True,
        reloj=lambda: hoy)
    Path(tmp.name).unlink()
    gestor.localizador = PortalSimulado()

    cuenta, por_categoria, detalle = Counter(), {}, []
    for conv in banco["conversaciones"]:
        if conv.get("eventos_prueba") and not hay_eventos:
            print(f"— {conv['id']}: saltada (faltan los eventos de prueba)")
            cuenta["saltada"] += 1
            continue
        conocido = conv.get("conocido") == "falla"
        s = gestor.crear_sesion()
        s.pregunta = "¿En qué puedo ayudarte?"
        lineas, turnos, ok_conv = [], [], True
        for t in conv["turnos"]:
            r = gestor.procesar(s, t["dice"])
            fallos = comprobar(t.get("esperado", {}), r, s)
            ok_conv &= not fallos
            turnos.append({"dice": t["dice"], "motivo": r.motivo, "estado": r.estado.value,
                           "responde": r.texto, "fallos": fallos})
            marca = "✔" if not fallos else "✘"
            lineas.append(f"   {marca} > {t['dice']}\n       [{r.estado.value} · {r.motivo}] {r.texto}"
                          + "".join(f"\n       ⚠ {f}" for f in fallos))
        resultado = ("MEJORA" if ok_conv else "CONOCIDO") if conocido else ("PASA" if ok_conv else "FALLA")
        cuenta[resultado] += 1
        por_categoria.setdefault(conv["categoria"], Counter())[resultado] += 1
        detalle.append({"id": conv["id"], "categoria": conv["categoria"], "resultado": resultado, "turnos": turnos})
        if not args.solo_fallos or resultado != "PASA":
            print(f"{resultado:9} {conv['id']} ({conv['categoria']}, {conv['origen']})")
            print("\n".join(lineas))

    print("\nResumen:", ", ".join(f"{k}: {v}" for k, v in sorted(cuenta.items())))
    for cat, c in sorted(por_categoria.items()):
        print(f"  {cat:13}", ", ".join(f"{k}: {v}" for k, v in sorted(c.items())))
    if args.json:
        args.json.write_text(json.dumps({"fecha": hoy.isoformat(), "resumen": cuenta, "conversaciones": detalle},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if cuenta["FALLA"] else 0


if __name__ == "__main__":
    sys.exit(main())
