"""Compra de entradas de museos desde el navegador del servidor (Playwright), solo contra el clon local.

La web de entradas (museosvalencia.omesa.es) va por pasos: número de entradas y fecha → hora → datos
personales → «Versión para imprimir» o, si hay importe, la pasarela de pago. Esta sesión hace los dos
primeros pasos con lo que la persona ha elegido y entrega el paso de datos con el mismo formato que un
formulario de inscripción (`EstadoPortal`), para que el diálogo lo trate igual: dictado, casillas, resumen y
envío. Reglas:

- Solo se habla con el clon (`clon_museos`, en 127.0.0.1); la web real no se abre nunca desde aquí.
- Nada con efecto sin el «sí» de la persona: comprar es el envío, y lo decide el diálogo.
- En la pasarela de pago se para: devuelve la fase «pago» con su dirección, para que la persona siga.
"""
from __future__ import annotations

import time
from datetime import date
from urllib.parse import urlparse

from .inscripcion import Control, EstadoPortal, SesionPortal

MARCA = "data-pv-control"

# Lee el paso de datos personales y marca sus controles como lo hace portal_servidor.js.
_MARCAR_DATOS = """() => {
  const limpio = t => (t || "").replace(/\\s+/g, " ").trim();
  const form = document.getElementById("paso-3");
  if (!form || form.hidden) return null;
  form.querySelectorAll("[%(m)s]").forEach(el => el.removeAttribute("%(m)s"));
  const lista = [];
  for (const el of form.querySelectorAll("input,select")) {
    if (el.disabled || el.type === "hidden") return null;
    const etiqueta = limpio(el.labels?.[0]?.innerText || el.getAttribute("aria-label")).replace(/:$/, "");
    if (!etiqueta) continue;
    const obligatorio = el.required || etiqueta.startsWith("*");
    const nombre = etiqueta.replace(/^\\*\\s*/, "");
    const tipo = el.type === "checkbox" ? "casilla" : el.tagName === "SELECT" ? "lista" : "texto";
    el.setAttribute("%(m)s", String(lista.length));
    lista.push({etiqueta: obligatorio && tipo !== "casilla" ? nombre + " *" : nombre, tipo, obligatorio,
                html: el.type || "text", opciones: tipo === "lista" ? [...el.options].map(o => limpio(o.text)) : []});
  }
  const enviar = document.getElementById("siguiente");
  if (enviar) enviar.setAttribute("%(m)s", "enviar");
  return lista;
}""" % {"m": MARCA}


class SesionEntradas(SesionPortal):
    """Un intento de compra de una conversación. No guarda datos personales."""

    def __init__(self, navegador, nombre: str, url: str):
        super().__init__(navegador, nombre, None)
        self.url = url
        self.info: dict | None = None

    # --- en el hilo del navegador ---------------------------------------------------------
    def _filtrar(self, ruta):
        req = ruta.request
        u = urlparse(req.url)
        if f"{u.scheme}://{u.netloc}" != self.navegador.origen_clon:
            return ruta.abort()
        if req.resource_type in {"image", "media", "font"}:
            return ruta.abort()
        return ruta.continue_()

    def _abrir(self) -> EstadoPortal:
        nav = self.navegador._arrancar()
        self._contexto = nav.new_context(service_workers="block", accept_downloads=False, locale="es-ES")
        self._contexto.route("**/*", self._filtrar)
        self._pagina = self._contexto.new_page()
        self._contexto.on("page", lambda p: p.close() if p is not self._pagina else None)
        self._pagina.set_default_timeout(8000)
        self._pagina.goto(self.url, wait_until="domcontentloaded", timeout=20000)
        info = self._pagina.evaluate("() => window.MUSEO || null")
        if not info or not info.get("tipos"):
            return EstadoPortal("ficha_no_encontrada")
        self.info = {"tipos": [{k: t.get(k) for k in ("id", "nombre", "detalle", "nota", "precio", "minimo", "maximo")}
                               for t in info["tipos"]],
                     "franjas": list(info["franjas"]), "fechas": info.get("fechas")}
        return EstadoPortal("entradas")

    def _esperar(self, condicion: str) -> bool:
        limite = time.monotonic() + self.navegador.espera
        while time.monotonic() < limite:
            if self._pagina.evaluate(condicion):
                return True
            self._pagina.wait_for_timeout(150)
        return False

    def _leer_franjas(self) -> dict[str, int]:
        if not self._esperar("() => document.querySelectorAll('#franjas .franja').length > 0"):
            return {}
        return self._pagina.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#franjas .franja')]
            .map(b => [b.dataset.hora, +b.querySelector('.plazas').textContent]))""")

    def _elegir(self, cantidades: dict[str, int], fecha: date) -> EstadoPortal:
        """Paso 1 (fecha y entradas) → paso 2. Devuelve las plazas libres de cada hora en `info`."""
        p = self._pagina
        if p.locator("#paso-1").is_hidden():
            while p.locator("#anterior").is_visible():
                p.click("#anterior")
        p.click("#vaciar")
        p.fill("#fecha", f"{fecha:%d/%m/%Y}")
        for tipo, n in cantidades.items():
            p.select_option(f"#cantidad-{tipo}", str(n))
        if not p.locator("#siguiente").is_visible():
            return EstadoPortal("rechazada", errores=("La página no admite esa fecha o ese número de entradas.",))
        p.click("#siguiente")
        libres = self._leer_franjas()
        if not libres:
            return EstadoPortal("error", errores=("La página no muestra los horarios.",))
        return EstadoPortal("franjas", libres=tuple(libres.items()))

    def _elegir_hora(self, hora: str) -> EstadoPortal:
        """Paso 2 → paso 3 (datos personales), que se entrega como formulario."""
        p = self._pagina
        if p.locator("#paso-3").is_visible():
            p.click("#anterior")
            self._leer_franjas()
        boton = p.locator(f'.franja[data-hora="{hora}"]')
        if boton.count() != 1 or boton.is_disabled():
            return EstadoPortal("rechazada", errores=("No quedan plazas a esa hora.",))
        boton.click()
        if not self._esperar("() => !document.getElementById('siguiente').hidden"):
            return EstadoPortal("error")
        p.click("#siguiente")
        if not self._esperar("() => !document.getElementById('paso-3').hidden"):
            return EstadoPortal("error")
        return self._leer_formulario({})

    def _leer_formulario(self, e) -> EstadoPortal:
        lista = self._pagina.evaluate(_MARCAR_DATOS)
        if not lista:
            return EstadoPortal("error")
        controles = tuple(Control(i, c["etiqueta"], c["tipo"], bool(c["obligatorio"]), tuple(c["opciones"]))
                          for i, c in enumerate(lista))
        campos = tuple((c["etiqueta"], c["html"]) for c in lista if c["tipo"] != "casilla")
        self.formulario = EstadoPortal("formulario", campos=campos, controles=controles, se_puede_enviar=True)
        return self.formulario

    def _enviar(self) -> EstadoPortal:
        p = self._pagina
        boton = p.locator(f'[{MARCA}="enviar"]')
        if boton.count() != 1 or not boton.is_visible():
            return EstadoPortal("error", errores=("No encuentro el botón para seguir.",))
        boton.click()
        limite = time.monotonic() + self.navegador.espera
        while time.monotonic() < limite:
            p.wait_for_timeout(300)
            try:
                if "/apps/tickets/pago/" in p.url:
                    return EstadoPortal("pago", url=p.url)
                if p.locator("#paso-4").is_visible():
                    localizador = p.locator("#localizador").inner_text().strip()
                    href = p.locator("#descargar").get_attribute("href") or ""
                    url = p.url.split("?", 1)[0].rsplit("/", 1)[0] + "/" + href if href else None
                    return EstadoPortal("enviada", localizador=localizador, url=url)
                error = p.locator("#error-datos")
                if error.is_visible() and error.inner_text().strip():
                    return EstadoPortal("rechazada", errores=(error.inner_text().strip(),))
            except Exception:
                continue  # navegación en curso
        return EstadoPortal("error", errores=("La página no ha confirmado la compra.",))

    # --- API pública ------------------------------------------------------------------------
    def elegir(self, cantidades: dict[str, int], fecha: date) -> EstadoPortal:
        return self._ejecutar(self._elegir, dict(cantidades), fecha)

    def elegir_hora(self, hora: str) -> EstadoPortal:
        return self._ejecutar(self._elegir_hora, hora)

