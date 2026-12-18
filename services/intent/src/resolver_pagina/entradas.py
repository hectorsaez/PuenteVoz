"""Compra de entradas de museos desde el navegador del servidor (Playwright): un solo adaptador para el clon
local y para la web real (museosvalencia.omesa.es).

La web de entradas va por pasos: número de entradas y fecha → hora → datos personales → «Versión para
imprimir» o, si hay importe, la pasarela de pago. Esta sesión hace los dos primeros pasos con lo que la persona
ha elegido y entrega el paso de datos con el mismo formato que un formulario de inscripción (`EstadoPortal`),
para que el diálogo lo trate igual: dictado, casillas, resumen y envío.

Todo se lee de la página, como lo vería una persona (estructura de la web real vista el 18/12/2026, que el clon
copia): el aviso de cookies se cierra con «Denegar»; si la página sale en valenciano se pulsa «CASTELLANO»; el día
se elige en el calendario (dos meses, «Ok»); cada cantidad, en su lista (.dropdown-ticket); las horas son celdas
de la tabla #tcontenido con las plazas libres; se sigue con el botón de la barra (#isig).

Reglas:
- Solo se habla con un origen: el clon (127.0.0.1) o, si se arranca así a propósito, la web real. Cualquier
  otra dirección se corta; si la página intenta ir a otra web (la pasarela de pago), se apunta y se para.
- Nada con efecto sin el «sí» de la persona: comprar es el envío, y lo decide el diálogo. Ojo: en la web real
  tocar una hora ya aparta plazas un rato (prerreserva), aunque no se compre.
- En la pasarela de pago se para: devuelve la fase «pago» con su dirección, para que la persona siga.
"""
from __future__ import annotations

import re
import time
import unicodedata
from datetime import date
from urllib.parse import urlparse

from .inscripcion import Control, EstadoPortal, SesionPortal

MARCA = "data-pv-control"
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
MESES_VA = ("gener", "febrer", "marc", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre",
            "novembre", "desembre")
# Listas sin etiqueta visible (en la web real su <label> está oculto y repite la del campo de al lado).
NOMBRES_OCULTOS = {"tipdoc": "Tipo de documento", "codvia": "Tipo de vía"}
# Avisos de error del paso de datos (los de la web real y el del clon).
AVISOS = ("#textoalerta", "#textogenerico", "#usuyaexiste", "#error-datos", "#notificacion")

# Lee el paso de datos personales y marca sus controles como lo hace portal_servidor.js.
_MARCAR_DATOS = """(ocultos) => {
  const limpio = t => (t || "").replace(/\\s+/g, " ").trim();
  const visible = el => !!el && el.offsetParent !== null && getComputedStyle(el).visibility !== "hidden";
  const email = document.getElementById("email");
  if (!visible(email)) return null;
  const form = document.getElementById("cuerpodatos") || email.closest("form") || document.body;
  document.querySelectorAll("[%(m)s]").forEach(el => el.removeAttribute("%(m)s"));
  const lista = [];
  for (const el of form.querySelectorAll("input,select")) {
    if (el.type === "hidden" || el.disabled) continue;
    const casilla = el.type === "checkbox";
    if (!casilla && !visible(el)) continue;
    if (casilla && !visible(el.parentElement)) continue;  // la de iCheck es invisible, pero su cuadro no
    const etiquetas = [...(el.labels || [])];
    const vista = etiquetas.find(visible);
    let etiqueta = vista ? limpio(vista.innerText.split("\\n")[0]) : ocultos[el.id] || limpio(el.getAttribute("aria-label"));
    etiqueta = etiqueta.replace(/:+$/, "").trim();
    if (!etiqueta) continue;
    // La casilla de protección de datos no lleva «required» en la web real, pero sin ella no deja seguir.
    const obligatorio = el.required || etiqueta.startsWith("*")
      || (casilla && (el.id === "condiciones" || /protecci[oó]n de dat|protecci[oó] de dades/i.test(etiqueta)));
    const nombre = etiqueta.replace(/^\\*\\s*/, "");
    const tipo = casilla ? "casilla" : el.tagName === "SELECT" ? "lista" : "texto";
    el.setAttribute("%(m)s", String(lista.length));
    lista.push({etiqueta: obligatorio && tipo !== "casilla" ? nombre + " *" : nombre, tipo, obligatorio,
                html: el.type || "text", opciones: tipo === "lista" ? [...el.options].map(o => limpio(o.text)) : []});
  }
  const enviar = document.querySelector("#isig button");
  if (enviar) enviar.setAttribute("%(m)s", "enviar");
  return lista;
}""" % {"m": MARCA}

# Tipos de entrada de la tabla del paso 1: nombre, detalle, precio y las cantidades de su lista.
_LEER_TIPOS = """() => [...document.querySelectorAll("#tablaprecios tbody tr")].map(tr => {
  const celda = tr.querySelector("td");
  const entrada = tr.querySelector("input.numero");
  if (!celda || !entrada) return null;
  const lineas = celda.innerText.split("\\n").map(t => t.replace(/\\s+/g, " ").trim()).filter(Boolean);
  const valores = [...tr.querySelectorAll(".dropdown-ticket div")].map(d => parseInt(d.textContent, 10))
    .filter(n => n > 0);
  const precio = parseFloat((tr.children[1]?.innerText || "0").replace(",", ".")) || 0;
  return {nombre: lineas[0] || "", resto: lineas.slice(1), precio, entrada: entrada.id,
          min: parseInt(entrada.min, 10) || 0, max: parseInt(entrada.max, 10) || 0, valores};
}).filter(Boolean)"""

# Horas del paso 2: la hora está en la cabecera de la fila y las plazas libres en la celda.
_LEER_FRANJAS = """() => [...document.querySelectorAll("#tcontenido tr")].map(tr => {
  const th = tr.querySelector("th"), td = tr.querySelector("td");
  if (!th || !td) return null;
  const hora = (th.innerText.match(/\\d{1,2}:\\d{2}/) || [""])[0].padStart(5, "0");
  const libres = parseInt(td.innerText, 10) || 0;
  return hora ? [hora, (td.getAttribute("onclick") || "").includes("elijehora") ? libres : 0] : null;
}).filter(Boolean)"""

# Días del calendario abierto: los de cada mes que se pueden elegir.
_LEER_DIAS = """() => [...document.querySelectorAll(".daterangepicker .drp-calendar")].map(cal => ({
  mes: (cal.querySelector("th.month")?.innerText || "").trim(),
  libres: [...cal.querySelectorAll("td")].filter(td => !td.classList.contains("off")
    && td.classList.contains("available")).map(td => +td.innerText),
  todos: [...cal.querySelectorAll("td")].filter(td => !td.classList.contains("off")).map(td => +td.innerText),
}))"""


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c))


def id_tipo(nombre: str) -> str:
    """«Individual» → «individual», «Mayores de 65» → «mayores»: la clave del tipo en el diálogo."""
    palabras = re.findall(r"[a-z]+", _sin_tildes(nombre))
    return palabras[0] if palabras else "entrada"


def mes_del_calendario(texto: str) -> tuple[int, int] | None:
    """«Diciembre 2026» (o «Desembre 2026») → (2026, 12)."""
    m = re.fullmatch(r"\s*([^\d\s]+)\s+(\d{4})\s*", _sin_tildes(texto))
    if not m:
        return None
    nombre = m[1]
    for meses in (MESES, MESES_VA):
        if nombre in meses:
            return int(m[2]), meses.index(nombre) + 1
    return None


def tipos_de_la_tabla(filas: list[dict]) -> list[dict]:
    """Los tipos de entrada como los usa el diálogo, leídos de la tabla del paso 1."""
    tipos, vistos = [], set()
    for f in filas:
        clave = id_tipo(f["nombre"])
        while clave in vistos:
            clave += "_"
        vistos.add(clave)
        resto = list(f["resto"])
        nota = next((r for r in resto if _sin_tildes(r).startswith("minimo")), None)
        detalle = " ".join(r for r in resto if r != nota)
        valores = f["valores"] or ([n for n in range(max(f["min"], 1), f["max"] + 1)] if f["max"] else [])
        minimo = max(min(valores) if valores else 1, f["min"], 1)
        maximo = min(max(valores) if valores else f["max"], f["max"] or 10**6)
        tipos.append({"id": clave, "nombre": f["nombre"], "detalle": detalle, "nota": nota, "precio": f["precio"],
                      "minimo": minimo, "maximo": maximo, "entrada": f["entrada"]})
    return tipos


class SesionEntradas(SesionPortal):
    """Un intento de compra de una conversación. No guarda datos personales."""

    def __init__(self, navegador, nombre: str, url: str, origen: str):
        super().__init__(navegador, nombre, None)
        self.url = url
        self.origen = origen
        self.info: dict | None = None
        self._entradas: dict[str, str] = {}  # id del tipo → id de su casilla de cantidad (s1, s2…)
        self._salida: str | None = None  # a dónde quiso ir la página fuera de su web (la pasarela de pago)
        self._usada = False  # ya se pasó del paso 1 alguna vez: para otro día se recarga la página
        self._eleccion: tuple[dict[str, int], date] | None = None  # lo último elegido en el paso 1

    # --- en el hilo del navegador ---------------------------------------------------------
    def _filtrar(self, ruta):
        req = ruta.request
        u = urlparse(req.url)
        if f"{u.scheme}://{u.netloc}" != self.origen:
            if req.is_navigation_request() and req.frame == self._pagina.main_frame:
                self._salida = req.url  # p. ej. la pasarela del banco: la abre la persona, no el servidor
            return ruta.abort()
        if req.resource_type in {"image", "media", "font"}:
            return ruta.abort()
        return ruta.continue_()

    def _visible(self, selector: str) -> bool:
        loc = self._pagina.locator(selector)
        try:
            return loc.count() > 0 and loc.first.is_visible() and loc.first.evaluate(
                "e => getComputedStyle(e).visibility !== 'hidden'")
        except Exception:
            return False

    def _esperar(self, condicion: str, espera: float | None = None) -> bool:
        limite = time.monotonic() + (espera or self.navegador.espera)
        while time.monotonic() < limite:
            try:
                if self._pagina.evaluate(condicion):
                    return True
            except Exception:
                pass  # navegación en curso
            self._pagina.wait_for_timeout(150)
        return False

    def _quieta(self):
        """Espera a que la página termine de pedir cosas (la tabla del día se carga aparte)."""
        try:
            self._pagina.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        self._pagina.wait_for_timeout(300)

    def _cerrar_cookies(self):
        aviso = self._pagina.locator("#gdpr-cookie-message")
        if aviso.count() and aviso.first.is_visible():
            aviso.first.get_by_text("Denegar", exact=True).first.click()
            self._pagina.wait_for_timeout(300)

    def _en_castellano(self):
        """La web real sale en valenciano: se pulsa «CASTELLANO», como haría una persona."""
        barra = self._pagina.locator("#icen")
        if barra.count() and _sin_tildes(barra.inner_text()).startswith("paso"):
            return
        enlace = self._pagina.locator("a", has_text=re.compile(r"^\s*CASTELLANO\s*$"))
        if enlace.count():
            enlace.first.click()
            self._quieta()
            if "sesion finalizada" in _sin_tildes(self._pagina.inner_text("body")):
                self._pagina.reload(wait_until="domcontentloaded")
                self._quieta()
            self._cerrar_cookies()

    def _preparar(self) -> bool:
        """Cookies fuera, en castellano y con la tabla de entradas a la vista."""
        self._quieta()
        self._cerrar_cookies()
        self._en_castellano()
        return self._esperar("() => document.querySelectorAll('#tablaprecios input.numero').length > 0")

    def _recargar(self) -> bool:
        """Como una persona que vuelve a empezar: la web real, al volver del paso 2 y pedir otro día, deja la
        tabla de horas vacía (visto el 18/12/2026). En el paso 2 no hay nada apartado: recargar no cuesta nada."""
        self._pagina.goto(self._pagina.url, wait_until="domcontentloaded", timeout=20000)
        return self._preparar()

    def _abrir(self) -> EstadoPortal:
        nav = self.navegador._arrancar()
        self._contexto = nav.new_context(service_workers="block", accept_downloads=False, locale="es-ES",
                                         viewport={"width": 1280, "height": 1600})
        self._contexto.route("**/*", self._filtrar)
        self._pagina = self._contexto.new_page()
        self._contexto.on("page", lambda p: p.close() if p is not self._pagina else None)
        self._pagina.set_default_timeout(8000)
        self._pagina.goto(self.url, wait_until="domcontentloaded", timeout=20000)
        if not self._preparar():
            return EstadoPortal("ficha_no_encontrada")
        tipos = tipos_de_la_tabla(self._pagina.evaluate(_LEER_TIPOS))
        if not tipos:
            return EstadoPortal("ficha_no_encontrada")
        self._entradas = {t["id"]: t.pop("entrada") for t in tipos}
        # Las horas no se saben hasta el paso 2 (dependen del día): el diálogo las toma de allí.
        self.info = {"tipos": tipos, "franjas": [], "fechas": self._dias_con_sesion()}
        return EstadoPortal("entradas")

    # --- calendario ---------------------------------------------------------------------------
    def _abrir_calendario(self) -> bool:
        if not self._visible(".daterangepicker"):
            self._pagina.click("#desfecha")
        return self._esperar("() => !!document.querySelector('.daterangepicker th.month')", 4)

    def _cerrar_calendario(self):
        if self._visible(".daterangepicker .cancelBtn"):
            self._pagina.click(".daterangepicker .cancelBtn")
        elif self._visible(".daterangepicker"):
            self._pagina.keyboard.press("Escape")

    def _dias_con_sesion(self) -> list[str] | None:
        """Los días que se pueden elegir en los dos meses que enseña el calendario. Si se puede cualquier día
        desde hoy (los museos), None; si son pocos (un evento), la lista «dd/mm/aaaa»."""
        try:
            if not self._abrir_calendario():
                return None
            meses = self._pagina.evaluate(_LEER_DIAS)
        except Exception:
            return None
        finally:
            self._cerrar_calendario()
        hoy = date.today()
        libres, cerrados = [], 0
        for m in meses:
            ym = mes_del_calendario(m["mes"])
            if ym is None:
                return None
            for d in m["todos"]:
                dia = date(ym[0], ym[1], d)
                if dia < hoy:
                    continue
                if d in m["libres"]:
                    libres.append(dia)
                else:
                    cerrados += 1
        if not cerrados or len(libres) > 10:  # un museo (quizá cerrado algún día): que decida la página
            return None
        return [f"{d:%d/%m/%Y}" for d in sorted(libres)]

    def _poner_fecha(self, fecha: date) -> bool:
        """Elige el día en el calendario y pulsa «Ok». La tabla de entradas se vuelve a cargar a cero."""
        objetivo = f"{fecha:%d/%m/%Y}"
        if self._pagina.input_value("#desfecha") == objetivo:
            return True
        if not self._abrir_calendario():
            return False
        for _ in range(14):
            ym = mes_del_calendario(self._pagina.locator(".daterangepicker th.month").first.inner_text())
            if ym is None:
                break
            if ym == (fecha.year, fecha.month):
                calendario = self._pagina.locator(".daterangepicker .drp-calendar").first
                break
            siguiente = self._pagina.locator(".daterangepicker").first.locator(".drp-calendar").nth(1)
            ym2 = mes_del_calendario(siguiente.locator("th.month").inner_text()) if siguiente.count() else None
            if ym2 == (fecha.year, fecha.month):
                calendario = siguiente
                break
            flecha = "th.next" if (fecha.year, fecha.month) > ym else "th.prev"
            self._pagina.locator(f".daterangepicker {flecha}").first.click()
            self._pagina.wait_for_timeout(150)
        else:
            calendario = None
        if calendario is None:
            self._cerrar_calendario()
            return False
        dia = calendario.locator("td.available:not(.off)").filter(has_text=re.compile(rf"^\s*{fecha.day}\s*$"))
        if dia.count() != 1:
            self._cerrar_calendario()
            return False
        dia.click()
        if self._visible(".daterangepicker .applyBtn"):
            self._pagina.click(".daterangepicker .applyBtn")
        self._quieta()
        return self._pagina.input_value("#desfecha") == objetivo and self._esperar(
            "() => document.querySelectorAll('#tablaprecios input.numero').length > 0")

    # --- pasos ----------------------------------------------------------------------------------
    def _poner_cantidad(self, tipo: str, n: int) -> bool:
        entrada_id = self._entradas.get(tipo)
        if entrada_id is None:
            return n == 0
        entrada = self._pagina.locator(f"#{entrada_id}")
        if entrada.input_value() == str(n):
            return True
        entrada.click()
        opcion = entrada.locator("xpath=..").locator(".dropdown-ticket div").filter(
            has_text=re.compile(rf"^\s*{n}\s*$"))
        if opcion.count() < 1:
            return False
        opcion.first.click()
        self._pagina.locator("#tablaprecios thead").first.click()  # sale de la casilla, como una persona
        self._pagina.wait_for_timeout(400)
        return entrada.input_value() == str(n)

    def _leer_franjas(self) -> dict[str, int] | None:
        """Horas con sus plazas libres; {} si la tabla sale vacía (ese día no hay visitas, p. ej. el domingo
        20/12/2026 en la web real); None si la tabla no llega a salir."""
        if not self._esperar("() => !!document.querySelector('#tcontenido')"):
            return None
        self._quieta()
        return dict(self._pagina.evaluate(_LEER_FRANJAS))

    def _elegir(self, cantidades: dict[str, int], fecha: date) -> EstadoPortal:
        """Paso 1 (fecha y entradas) → paso 2. Devuelve las plazas libres de cada hora."""
        p = self._pagina
        if self._usada and not self._recargar():
            return EstadoPortal("error", errores=("La página no ha vuelto a cargar.",))
        self._usada = True
        self._eleccion = (dict(cantidades), fecha)
        if not self._poner_fecha(fecha):
            return EstadoPortal("rechazada", errores=("La página no admite esa fecha.",))
        for tipo in self._entradas:  # primero a cero lo que no se pide
            if tipo not in cantidades and p.locator(f"#{self._entradas[tipo]}").input_value() not in ("", "0"):
                self._poner_cantidad(tipo, 0)
        for tipo, n in cantidades.items():
            if not self._poner_cantidad(tipo, n):
                return EstadoPortal("rechazada", errores=("La página no admite ese número de entradas.",))
        if not self._esperar("() => { const s = document.getElementById('isig');"
                             " return !!s && getComputedStyle(s).visibility !== 'hidden' && s.offsetParent !== null; }", 3):
            return EstadoPortal("rechazada", errores=("La página no admite esa fecha o ese número de entradas.",))
        p.click("#isig button")
        libres = self._leer_franjas()
        if libres is None:
            return EstadoPortal("error", errores=("La página no muestra los horarios.",))
        if not libres:
            return EstadoPortal("rechazada", errores=("Ese día no hay horarios.",))
        return EstadoPortal("franjas", libres=tuple(libres.items()))

    def _elegir_hora(self, hora: str) -> EstadoPortal:
        """Paso 2 → paso 3 (datos personales), que se entrega como formulario. En la web real, tocar la hora
        aparta las plazas un rato."""
        p = self._pagina
        if self._visible("#email"):  # cambiar la hora desde los datos: se vuelve a empezar con lo mismo
            if self._eleccion is None or self._elegir(*self._eleccion).fase != "franjas":
                return EstadoPortal("error")
        if not self._leer_franjas():
            return EstadoPortal("error")
        fila = p.locator("#tcontenido tr").filter(has=p.locator("th", has_text=re.compile(rf"^\s*{hora}\s*$")))
        celda = fila.locator("td[onclick*='elijehora']")
        if celda.count() != 1:
            return EstadoPortal("rechazada", errores=("No quedan plazas a esa hora.",))
        if "amarillo" not in (celda.get_attribute("class") or ""):
            celda.click()
            if not self._esperar(
                    "() => { const s = document.getElementById('isig');"
                    " return !!document.querySelector('#tcontenido td.amarillo')"
                    " && getComputedStyle(s).visibility !== 'hidden'; }", 6):
                return EstadoPortal("rechazada", errores=("No quedan plazas a esa hora.",))
        p.click("#isig button")
        if not self._esperar("() => { const e = document.getElementById('email'); return !!e && e.offsetParent !== null; }"):
            return EstadoPortal("error")
        return self._leer_formulario({})

    def _leer_formulario(self, e) -> EstadoPortal:
        lista = self._pagina.evaluate(_MARCAR_DATOS, NOMBRES_OCULTOS)
        if not lista:
            return EstadoPortal("error")
        controles = tuple(Control(i, c["etiqueta"], c["tipo"], bool(c["obligatorio"]), tuple(c["opciones"]))
                          for i, c in enumerate(lista))
        campos = tuple((c["etiqueta"], c["html"]) for c in lista if c["tipo"] != "casilla")
        self.formulario = EstadoPortal("formulario", campos=campos, controles=controles, se_puede_enviar=True)
        return self.formulario

    def _avisos(self) -> tuple[str, ...]:
        textos = []
        for selector in AVISOS:
            if self._visible(selector):
                t = " ".join(self._pagina.locator(selector).first.inner_text().split())
                if t:
                    textos.append(t)
        return tuple(textos)

    def _enviar(self) -> EstadoPortal:
        p = self._pagina
        boton = p.locator(f'[{MARCA}="enviar"]')
        if boton.count() != 1 or not boton.is_visible():
            return EstadoPortal("error", errores=("No encuentro el botón para seguir.",))
        self._salida = None
        boton.click()
        limite = time.monotonic() + self.navegador.espera
        while time.monotonic() < limite:
            p.wait_for_timeout(300)
            try:
                if self._salida:  # la página quiso ir a otra web: la pasarela de pago
                    return EstadoPortal("pago", url=self._salida)
                if "/apps/tickets/pago/" in p.url:
                    return EstadoPortal("pago", url=p.url)
                if self._visible("#c4 #localizador"):  # final del clon
                    localizador = p.locator("#localizador").inner_text().strip()
                    href = p.locator("#descargar").get_attribute("href") or ""
                    url = p.url.split("?", 1)[0].rsplit("/", 1)[0] + "/" + href if href else None
                    return EstadoPortal("enviada", localizador=localizador, url=url)
                if avisos := self._avisos():
                    return EstadoPortal("rechazada", errores=avisos)
            except Exception:
                continue  # navegación en curso
        return EstadoPortal("error", errores=("La página no ha confirmado la compra.",))

    # --- API pública ------------------------------------------------------------------------
    def elegir(self, cantidades: dict[str, int], fecha: date) -> EstadoPortal:
        return self._ejecutar(self._elegir, dict(cantidades), fecha)

    def elegir_hora(self, hora: str) -> EstadoPortal:
        return self._ejecutar(self._elegir_hora, hora)
