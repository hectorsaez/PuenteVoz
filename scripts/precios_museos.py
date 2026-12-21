"""Lee los precios de las entradas de cada museo en la web real y los guarda en catalogo_museos.json.

    PYTHONPATH=services/intent/src uv run --offline --no-sync python scripts/precios_museos.py [--sin-guardar]

Solo abre el paso 1 de cada página de entradas y pide la lista de entradas del primer día con sesión
(listatickets.php, la misma consulta que hace la página al cambiar de fecha): no elige hora, así que no aparta
plazas. La tabla depende del día: los días de cierre (p. ej. lunes) sale vacía. Por cada museo con venta en línea pone `precio_euros` (la entrada general, la más cara) y
añade los tipos de entrada con su precio a `observaciones`. Los que no tienen tabla se dejan como están.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from resolver_pagina.entradas import _sin_tildes
from resolver_pagina.inscripcion import NAVEGADORES

MUSEOS = Path(__file__).resolve().parents[1] / "datasets/actividades/catalogo_museos.json"
ORIGEN = "https://museosvalencia.omesa.es"
MARCA_PRECIOS = "Precios en la web"


def euros(precio: float) -> str:
    if not precio:
        return "gratis"
    return f"{precio:.2f}".replace(".", ",").removesuffix(",00") + " €"


def cerrar_cookies(pagina) -> None:
    """El aviso sale en castellano o en valenciano; si no se puede cerrar, no tapa la tabla."""
    boton = pagina.get_by_text(re.compile(r"^\s*(Rechazar todas|Rebutjar totes|Denegar)\s*$", re.I))
    try:
        if boton.count() and boton.first.is_visible():
            boton.first.click(timeout=2000)
    except Exception:
        pass


# La lista de entradas de un día, como la pide la página al cambiar de fecha (solo consulta: no aparta plazas).
_LISTA_DEL_DIA = """async ([fecha, c]) => {
  const datos = new URLSearchParams({fecha, grupo: '', subgrupo: '', tipopag: 'tickets',
                                     recinto: c.padStart(2, '0'), c});
  const r = await fetch('listatickets.php', {method: 'POST', body: datos,
                        headers: {'Content-Type': 'application/x-www-form-urlencoded'}});
  return await r.text();
}"""


def _arreglar(texto: str) -> str:
    """La web manda algunos textos con la codificación doble (Ã¼ en vez de ü)."""
    try:
        return texto.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return texto


def tipos_del_dia(html: str) -> list[dict]:
    m = re.search(r"var entradas\s*=\s*(\[.*?\]);", html, re.S)
    if not m:
        return []
    try:
        entradas = json.loads(m[1])
    except json.JSONDecodeError:
        return []
    tipos = []
    for e in entradas:
        if not e.get("cod") or not (e.get("des") or "").strip():
            continue
        nombre = max((e.get("des") or "", e.get("con") or ""), key=len)  # «des» viene recortado a veces
        tipos.append({"nombre": " ".join(_arreglar(nombre).split()),
                      "precio": float(str(e.get("imp") or "0").replace(",", ".") or 0)})
    return tipos


def leer_tabla(navegador, url: str) -> tuple[str, list[dict]] | None:
    """Primer día con sesión de los próximos 14 y sus tipos de entrada con precio."""
    contexto = navegador.new_context(service_workers="block", accept_downloads=False, locale="es-ES",
                                     viewport={"width": 1280, "height": 2400})
    # Solo la web de museos y sin imágenes: nada de terceros.
    contexto.route("**/*", lambda r: r.abort() if (
        f"{urlparse(r.request.url).scheme}://{urlparse(r.request.url).netloc}" != ORIGEN
        or r.request.resource_type in {"image", "media", "font"}) else r.continue_())
    pagina = contexto.new_page()
    pagina.set_default_timeout(10000)
    c = parse_qs(urlparse(url).query).get("c", [""])[0]
    try:
        pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            pagina.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        cerrar_cookies(pagina)
        enlace = pagina.locator("a", has_text=re.compile(r"^\s*CASTELLANO\s*$"))
        if enlace.count():
            enlace.first.click()
            try:
                pagina.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            if "sesion finalizada" in _sin_tildes(pagina.inner_text("body")):
                pagina.reload(wait_until="domcontentloaded")
                pagina.wait_for_timeout(1500)
        for n in range(15):
            dia = date.today() + timedelta(days=n)
            tipos = tipos_del_dia(pagina.evaluate(_LISTA_DEL_DIA, [dia.strftime("%d/%m/%Y"), c]))
            if tipos:
                return dia.isoformat(), tipos
        return None
    finally:
        contexto.close()


def main(*opciones: str):
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(NAVEGADORES))
    from playwright.sync_api import sync_playwright

    fichas = json.loads(MUSEOS.read_text(encoding="utf-8"))
    hoy = date.today().isoformat()
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        for f in fichas:
            if f.get("tipo_tramite") != "compra_entradas" or not f.get("url_tramite", "").startswith(ORIGEN):
                print(f"·  {f['nombre']}: sin venta en línea, se deja igual.")
                continue
            try:
                leido = leer_tabla(navegador, f["url_tramite"])
            except Exception as e:
                print(f"!! {f['nombre']}: no se pudo leer ({type(e).__name__}: {e}).")
                continue
            if not leido:
                print(f"!! {f['nombre']}: sin entradas a la venta en los próximos 14 días.")
                continue
            dia, tipos = leido
            lista = "; ".join(f"{t['nombre']}: {euros(t['precio'])}" for t in tipos)
            f["precio_euros"] = max(t["precio"] for t in tipos)  # la entrada general; las reducidas van en observaciones
            base = (f.get("observaciones") or "").split(f" {MARCA_PRECIOS}")[0].strip()
            f["observaciones"] = f"{base} {MARCA_PRECIOS} ({hoy}): {lista}."
            f["fecha_verificacion"] = hoy
            print(f"OK {f['nombre']} (día {dia}): {lista}")
        navegador.close()
    if "--sin-guardar" not in opciones:
        MUSEOS.write_text(json.dumps(fichas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"Guardado en {MUSEOS}.")


if __name__ == "__main__":
    main(*sys.argv[1:])
