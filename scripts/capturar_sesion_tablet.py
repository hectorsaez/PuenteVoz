"""Captura en segundo plano las conversaciones de la app PuenteVoz (WebView) de la tablet.

Lee la pantalla de la app cada pocos segundos con las herramientas de depuración del WebView
(adb + Chrome DevTools Protocol) y guarda cada conversación en
data/sesiones_tablet/<fecha>.json (ignorado por git). Cuando el chat se vacía
(«nueva conversación»), cierra la actual y empieza otra, así no se pierde nada.

Solo para pruebas: requiere la app de depuración (WebView depurable) y el móvil conectado
por USB con depuración activa. No captura audio, solo el texto que ya se ve en pantalla.

Uso:
  uv run --with websockets python scripts/capturar_sesion_tablet.py [--cada 2]
  (Ctrl+C para terminar)

Después, para preparar el banco ciego:
  uv run python scripts/capturar_sesion_tablet.py --a-banco data/sesiones_tablet/<fecha>.json
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys

RAIZ = Path(__file__).resolve().parents[1]
ADB = os.environ.get("ADB", str(Path.home() / "Android/Sdk/platform-tools/adb"))
PUERTO = 9333
SALIDA = RAIZ / "data/sesiones_tablet"
LEER = ("JSON.stringify([...document.querySelectorAll('.burbuja')]"
        ".map(e => [e.classList.contains('usuario') ? 'usuario' : 'sistema', e.innerText.trim()]))")


class SinWebView(Exception):
    """La app no está abierta (o se está reiniciando)."""


def conectar() -> str:
    """Redirige el socket de depuración del WebView y devuelve la URL WebSocket de la página."""
    sockets = subprocess.run([ADB, "shell", "cat", "/proc/net/unix"], capture_output=True, text=True,
                             check=True).stdout
    nombres = re.findall(r"webview_devtools_remote_\d+", sockets)
    if not nombres:
        raise SinWebView("No encuentro el WebView: ¿está la app PuenteVoz abierta y la tablet conectada?")
    subprocess.run([ADB, "forward", f"tcp:{PUERTO}", f"localabstract:{nombres[0]}"], check=True,
                   capture_output=True)
    import urllib.request
    with urllib.request.urlopen(f"http://localhost:{PUERTO}/json") as r:
        paginas = [p for p in json.load(r) if p.get("type") == "page"]
    if not paginas:
        raise SinWebView("El WebView no tiene ninguna página abierta.")
    return paginas[0]["webSocketDebuggerUrl"]


async def capturar(cada: float) -> None:
    import websockets
    SALIDA.mkdir(parents=True, exist_ok=True)
    destino = SALIDA / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    conversaciones: list[list[list[str]]] = []
    actual: list[list[str]] = []
    print(f"Capturando en {destino.relative_to(RAIZ)} (Ctrl+C para terminar)…", flush=True)
    avisado = False
    while True:
        # Si la app se cierra o se reinicia, se espera y se reconecta sin perder lo capturado.
        try:
            url = conectar()
        except (SinWebView, subprocess.CalledProcessError, OSError) as e:
            if not avisado:
                print(f"  (esperando a la app: {e})", flush=True)
                avisado = True
            await asyncio.sleep(cada)
            continue
        if avisado:
            print("  (app conectada)", flush=True)
            avisado = False
        try:
            async with websockets.connect(url, max_size=None) as ws:
                n = 0
                while True:
                    n += 1
                    await ws.send(json.dumps({"id": n, "method": "Runtime.evaluate",
                                              "params": {"expression": LEER, "returnByValue": True}}))
                    while True:
                        r = json.loads(await ws.recv())
                        if r.get("id") == n:
                            break
                    burbujas = json.loads(r["result"]["result"].get("value") or "[]")
                    if burbujas[:len(actual)] != actual and actual:
                        # El chat se ha vaciado o cambiado: empieza una conversación nueva.
                        conversaciones.append(actual)
                        print(f"  conversación {len(conversaciones)} cerrada ({len(actual)} burbujas)", flush=True)
                    if burbujas != actual:
                        for quien, texto in burbujas[len(actual):] if burbujas[:len(actual)] == actual else burbujas:
                            print(f"  [{quien}] {texto}", flush=True)
                        actual = burbujas
                    todas = conversaciones + ([actual] if actual else [])
                    destino.write_text(json.dumps({"capturado": datetime.now().isoformat(timespec="seconds"),
                                                   "conversaciones": todas}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
                    await asyncio.sleep(cada)
        except (websockets.exceptions.ConnectionClosed, OSError, KeyError) as e:
            print(f"  (conexión con la app perdida: {type(e).__name__}; reintentando)", flush=True)
            await asyncio.sleep(cada)


def a_banco(ruta: Path) -> None:
    """Convierte una captura en el esqueleto de banco_ciego.json (las expectativas se rellenan
    a partir de las tareas, no de lo que respondió el sistema)."""
    captura = json.loads(ruta.read_text(encoding="utf-8"))
    conversaciones = []
    habladas = [c for c in captura["conversaciones"] if any(quien == "usuario" for quien, _ in c)]
    for i, conv in enumerate(habladas, 1):
        turnos = [{"dice": texto, "esperado": {}, "respondio_base": None} for quien, texto in conv
                  if quien == "usuario"]
        # Guardar lo que respondió el sistema solo como referencia para revisar.
        respuestas = [texto for quien, texto in conv if quien == "sistema"][1:]
        for turno, respuesta in zip(turnos, respuestas):
            turno["respondio_base"] = respuesta
        conversaciones.append({"id": f"tarea_{i:02d}", "tarea": None, "categoria": None,
                               "origen": f"ciego-{ruta.stem}", "turnos": turnos})
    destino = RAIZ / "datasets/dialogo_real/banco_ciego.borrador.json"
    destino.write_text(json.dumps({
        "_descripcion": "BORRADOR del banco ciego. Rellenar 'tarea', 'categoria' y 'esperado' según "
                        "tareas_banco_ciego.md y renombrar a banco_ciego.json. No ajustar el sistema "
                        "mirando este banco.",
        "fecha_referencia": captura["capturado"][:10], "conversaciones": conversaciones,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Borrador con {len(conversaciones)} conversaciones: {destino.relative_to(RAIZ)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cada", type=float, default=2.0, help="segundos entre lecturas")
    ap.add_argument("--a-banco", type=Path, help="convertir una captura en borrador de banco")
    args = ap.parse_args()
    if args.a_banco:
        a_banco(args.a_banco)
        return
    try:
        asyncio.run(capturar(args.cada))
    except KeyboardInterrupt:
        print("\nCaptura terminada.")


if __name__ == "__main__":
    main()
