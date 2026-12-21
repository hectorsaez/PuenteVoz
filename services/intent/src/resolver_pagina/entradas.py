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

import logging
import re
import time
import unicodedata
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from .inscripcion import Control, EstadoPortal, SesionPortal

# Peticiones de la página que se apuntan (cantidades, día, hora y respuesta: nunca llevan datos personales).
PETICIONES_A_REGISTRAR = ("listatickets.php", "guiasentrada.php", "prereserva2.php", "api/franjas.php",
                          "api/prerreserva.php")
# Peticiones del final de la compra: llevan los datos de la persona, así que solo se apunta que han ocurrido.
PETICIONES_SIN_CONTENIDO = ("formapago.php", "altaticket.php", "q.php")

# Paso 4 de la web real («Elija la forma de pago»): formas de pago, casillas, importe y botones, sin datos
# personales (solo rótulos y valores de los controles, nunca lo que se ha escrito).
_LEER_PAGO = """() => {
  const vis = e => !!e && !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const rotulo = el => {
    const l = el.id && document.querySelector(`label[for="${el.id}"]`);
    const t = ((l || el.closest('label') || el.parentElement || {}).innerText || '').trim();
    return t.split('\\n')[0].slice(0, 80);
  };
  const zona = document.getElementById('c4');
  const pagos = [...document.getElementsByName('pago')].map(r => ({valor: r.value, marcada: r.checked,
    rotulo: rotulo(r), visible: vis(r) || vis(r.parentElement)}));
  const casillas = zona ? [...zona.querySelectorAll('input[type=checkbox]')].map(x => ({id: x.id, nombre: x.name,
    marcada: x.checked, rotulo: rotulo(x)})) : [];
  const total = ((document.getElementById('importetotalfinal') || {}).innerText || '').trim();
  return {cargado: vis(zona) && zona.innerText.trim().length > 0, pagos, casillas, total,
          siguiente: vis(document.querySelector('#isig button'))};
}"""

# Lo que la web real pone en #c5 tras dar de alta la entrada: títulos y enlaces, sin el resto del texto.
_LEER_FINAL = """() => {
  const vis = e => !!e && !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const zona = document.getElementById('c5');
  if (!vis(zona)) return null;
  const texto = zona.innerText.trim();
  const loc = texto.match(/(?:localizador|n[ºo°.]*\\s*(?:de\\s*)?(?:reserva|pedido|operaci[oó]n|entrada)|c[oó]digo)\\s*:?\\s*([A-Z0-9][A-Z0-9-]{3,})/i);
  return {procesando: /procesa|espere/i.test(texto) && texto.length < 150, largo: texto.length,
    localizador: loc ? loc[1] : null,
    botones: [...zona.querySelectorAll('button,input[type=button],input[type=submit],[onclick]')].map(b =>
      ((b.innerText || b.value || '').trim().slice(0, 40) + ' → ' + (b.getAttribute('onclick') || '').slice(0, 100))).slice(0, 8),
    marcos: [...zona.querySelectorAll('iframe[src],embed[src],object[data]')].map(e =>
      (e.getAttribute('src') || e.getAttribute('data')).split('?')[0].slice(0, 120)),
    titulos: [...zona.querySelectorAll('h1,h2,h3,h4,strong,b')].map(e => e.innerText.trim().slice(0, 60)).slice(0, 8),
    enlaces: [...zona.querySelectorAll('a[href]')].map(a => ({texto: a.innerText.trim().slice(0, 40),
      ruta: a.getAttribute('href').split('?')[0].slice(0, 120), completo: a.href})).slice(0, 8),
    exito: /correctamente|gracias|localizador|confirmad|imprimir|descarg|realizad|enhorabuena|enviad/i.test(texto),
    fallo: /error|no se ha podido|agotad|caducad|finalizada/i.test(texto)};
}"""

# Pasos de la compra, sin datos personales (día, número de entradas, horas, fase): para ver dónde falla.
logger = logging.getLogger(__name__)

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

# Lo que pone la web tras «Siguiente» con tarjeta (q.php en #c4): el formulario que va al banco, sin enviarlo.
# Se prefiere el de id «pasarela» (pago normal, sin guardar la tarjeta); los de guardar tarjeta (pasarelaform2/3)
# y el pago dentro de la página (forminsite, InSite) no se usan.
_LEER_PASARELA = """origen => {
  const zona = document.getElementById('c4') || document.body;
  const fuera = f => { try { return new URL(f.action, location.href).origin !== origen; } catch (e) { return false; } };
  const descartar = new Set(['forminsite', 'pasarelaform2', 'pasarelaform3']);
  const forms = [...document.querySelectorAll('form')].filter(f => !descartar.has(f.id) && fuera(f));
  const f = forms.find(x => x.id === 'pasarela') || forms.find(x => [...x.elements].some(e => /^Ds_/.test(e.name)));
  const formulario = f ? {accion: new URL(f.action, location.href).href, metodo: (f.method || 'get').toLowerCase(),
    campos: [...f.elements].filter(e => e.name && e.type !== 'submit' && e.type !== 'button'
      && (!['checkbox', 'radio'].includes(e.type) || e.checked)).map(e => [e.name, e.value])} : null;
  return {formulario, formularios: [...document.querySelectorAll('form')].map(x => x.id || '(sin id)'),
          insite: !!document.getElementById('tokenINSITE') || !!zona.querySelector('iframe[src*="redsys"]'),
          largo: (zona.innerText || '').trim().length};
}"""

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
        self._salida_envio: tuple[str, str, str | None] | None = None  # (método, dirección, cuerpo) de esa salida
        self._usada = False  # ya se pasó del paso 1 alguna vez: para otro día se recarga la página
        self._eleccion: tuple[dict[str, int], date] | None = None  # lo último elegido en el paso 1
        self._tablas: list[str] = []
        self._alta: int | None = None  # estado HTTP de altaticket.php (la web real da de alta la entrada)  # días de las tablas de entradas que ha recibido la página (web real)

    # --- en el hilo del navegador ---------------------------------------------------------
    def _filtrar(self, ruta):
        req = ruta.request
        u = urlparse(req.url)
        if f"{u.scheme}://{u.netloc}" != self.origen:
            if req.is_navigation_request() and req.frame == self._pagina.main_frame:
                self._salida = req.url  # p. ej. la pasarela del banco: la abre la persona, no el servidor
                # Lo que la página iba a mandar al banco (pedido firmado, nunca tarjeta): se guarda para que lo
                # envíe el navegador de la persona (pasarela.py). El servidor no llega a abrir el banco.
                self._salida_envio = (req.method, req.url, req.post_data)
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

    def _pulsar(self, loc, evento: str = "click", que: str = "") -> None:
        """Pulsa UNA sola vez, como una persona. Primero se comprueba sin pulsar (trial) que se puede: la web
        real, al pulsar «Siguiente» o una hora, se queda congelada esperando a su servidor (peticiones
        síncronas), así que un clic que «tarda» ya se ha hecho y repetirlo avanza dos pasos o deshace la hora
        (visto el 18/12/2026). Solo si algo lo tapa de verdad se manda el evento que espera la página."""
        loc = loc.first
        try:
            loc.evaluate("e => e.scrollIntoView({block: 'center'})")
        except Exception:
            pass
        try:
            loc.click(trial=True, timeout=3000)
        except Exception as e:
            logger.info("Compra: %s tapado (%s): se manda el evento «%s».", que or "?", type(e).__name__, evento)
            loc.dispatch_event(evento)
            return
        loc.click(timeout=30000, no_wait_after=True)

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

    def _registrar_respuesta(self, respuesta):
        """Apunta las peticiones de la compra que no llevan datos personales (y lo que contesta la web)."""
        try:
            url = respuesta.url
            ruta = urlparse(url).path.rsplit("/", 1)[-1]
            if ruta == "altaticket.php":
                self._alta = respuesta.status
            if ruta in PETICIONES_SIN_CONTENIDO:
                logger.info("Compra: %s %s [%s] (contenido no apuntado: lleva datos personales)",
                            respuesta.request.method, ruta, respuesta.status)
                return
            if not any(n in url for n in PETICIONES_A_REGISTRAR):
                return
            envio = (respuesta.request.post_data or "")[:200]
            if "listatickets" in url:
                self._tablas.append(parse_qs(respuesta.request.post_data or "").get("fecha", [""])[0])
            texto = " ".join(respuesta.text().split())[:200] if "listatickets" not in url else "(tabla)"
            logger.info("Compra: %s %s [%s] envía «%s» → «%s»", respuesta.request.method,
                        urlparse(url).path.rsplit("/", 1)[-1], respuesta.status, envio, texto)
        except Exception:
            pass

    def _paso(self) -> int | None:
        """El paso en el que está la página, leído del título de la barra («Paso 2: …»)."""
        try:
            m = re.search(r"(\d)", self._pagina.locator("#icen").first.inner_text())
            return int(m[1]) if m else None
        except Exception:
            return None

    def _cerrar_cookies(self):
        """Rechaza las cookies no necesarias. El aviso cambió el 21/12/2026: antes «Denegar»
        (#gdpr-cookie-message, como el clon), ahora «Rechazar todas» / «Rebutjar totes». Si no se puede
        cerrar se sigue: la tabla de entradas está debajo y la página funciona igual."""
        boton = self._pagina.get_by_text(re.compile(r"^\s*(Denegar|Rechazar todas|Rebutjar totes)\s*$", re.I))
        try:
            if boton.count() and boton.first.is_visible():
                boton.first.click(timeout=3000)
                self._pagina.wait_for_timeout(300)
        except Exception as e:
            logger.info("Compra: no se pudo cerrar el aviso de cookies (%s); se sigue.", type(e).__name__)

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

    def _empezar_de_nuevo(self) -> bool:
        """Como una persona que vuelve a entrar: un contexto nuevo del navegador (sesión nueva en la web).
        Recargar no sirve en la web real: guarda la sesión anterior y, al volver al paso 2, o deja la tabla
        de horas vacía o, al marcar una hora, no enseña «Siguiente» (visto el 18/12/2026). Lo que hubiera
        apartado la sesión anterior se suelta solo al caducar."""
        logger.info("Compra: se empieza de nuevo con una sesión nueva.")
        self._cerrar()
        return self._cargar() is not None

    def _cargar(self) -> list[dict] | None:
        """Abre la página en un contexto nuevo y devuelve los tipos de entrada (None si no hay compra)."""
        nav = self.navegador._arrancar()
        self._contexto = nav.new_context(service_workers="block", accept_downloads=False, locale="es-ES",
                                         viewport={"width": 1280, "height": 2400})
        self._contexto.route("**/*", self._filtrar)
        self._pagina = self._contexto.new_page()
        self._pagina.on("response", self._registrar_respuesta)
        self._contexto.on("page", lambda p: p.close() if p is not self._pagina else None)
        self._pagina.set_default_timeout(8000)
        self._pagina.goto(self.url, wait_until="domcontentloaded", timeout=20000)
        if not self._preparar() and not self._saltar_a_dia_con_sesion():
            logger.warning("Compra: %s no tiene tabla de entradas.", urlparse(self.url).path)
            return None
        tipos = tipos_de_la_tabla(self._pagina.evaluate(_LEER_TIPOS))
        if not tipos:
            return None
        self._entradas = {t["id"]: t.pop("entrada") for t in tipos}
        return tipos

    def _abrir(self) -> EstadoPortal:
        tipos = self._cargar()
        if not tipos:
            return EstadoPortal("ficha_no_encontrada")
        # Las horas no se saben hasta el paso 2 (dependen del día): el diálogo las toma de allí.
        self.info = {"tipos": tipos, "franjas": [], "fechas": self._dias_con_sesion()}
        logger.info("Compra: abierta %s con %d tipos de entrada (%s).", urlparse(self.url).query, len(tipos),
                    ", ".join(f"{t['id']} {t['minimo']}-{t['maximo']}" for t in tipos))
        return EstadoPortal("entradas")

    # --- calendario ---------------------------------------------------------------------------
    def _abrir_calendario(self) -> bool:
        if not self._visible(".daterangepicker"):
            self._pulsar(self._pagina.locator("#desfecha"), que="la fecha")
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

    def _saltar_a_dia_con_sesion(self, dias: int = 14) -> bool:
        """La tabla de entradas es la del día elegido y la página abre con hoy: si hoy el museo cierra (los
        lunes, visto el 21/12/2026) sale vacía. Se elige en el calendario el siguiente día con entradas, como
        haría una persona. Elegir día no aparta plazas (eso pasa al elegir hora)."""
        if self.origen == self.navegador.origen_clon or self._pagina.locator("#desfecha").count() == 0:
            return False
        hoy = date.today()
        for n in range(1, dias + 1):
            try:
                if self._poner_fecha(hoy + timedelta(days=n)):
                    logger.info("Compra: hoy no hay entradas; la página queda en el %s.", hoy + timedelta(days=n))
                    return True
            except Exception as e:
                logger.info("Compra: no se pudo elegir el día %s (%s).", hoy + timedelta(days=n), type(e).__name__)
        return False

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
            self._pulsar(self._pagina.locator(f".daterangepicker {flecha}"), que="la flecha del calendario")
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
        recibidas = len(self._tablas)
        self._pulsar(dia, que=f"el día {fecha.day} del calendario")
        if self._visible(".daterangepicker .applyBtn"):
            self._pulsar(self._pagina.locator(".daterangepicker .applyBtn"), que="«Ok» del calendario")
        self._quieta()
        # La web real pide en segundo plano la tabla de ese día y, al llegar, pone las cantidades a 0: hay que
        # esperarla antes de elegir cantidades (si no, al tocar la hora no queda ninguna entrada que apartar).
        if self.origen != self.navegador.origen_clon:
            limite = time.monotonic() + 15
            while objetivo not in self._tablas[recibidas:] and time.monotonic() < limite:
                self._pagina.wait_for_timeout(200)
            if objetivo not in self._tablas[recibidas:]:
                logger.warning("Compra: no ha llegado la tabla de entradas del %s.", objetivo)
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
        self._pulsar(entrada, "focus", que=f"la cantidad #{entrada_id}")
        opcion = entrada.locator("xpath=..").locator(".dropdown-ticket div").filter(
            has_text=re.compile(rf"^\s*{n}\s*$"))
        if opcion.count() < 1:
            return False
        self._pulsar(opcion, "mousedown", que=f"el {n} de la lista #{entrada_id}")
        try:
            self._pagina.locator("#tablaprecios thead").first.click(timeout=3000)  # sale de la casilla
        except Exception:
            entrada.evaluate("e => e.blur()")
        self._pagina.wait_for_timeout(400)
        return entrada.input_value() == str(n)

    def _leer_franjas(self) -> dict[str, int] | None:
        """Horas con sus plazas libres; {} si la tabla sale vacía (ese día no hay visitas, p. ej. el domingo
        20/12/2026 en la web real); None si la tabla no llega a salir."""
        if not self._esperar("() => !!document.querySelector('#tcontenido')"):
            return None
        self._quieta()
        return dict(self._pagina.evaluate(_LEER_FRANJAS))

    def _entradas_en_la_web(self) -> int | None:
        """Las entradas que la web real tiene apuntadas (su variable `entradas`); None en el clon."""
        try:
            return self._pagina.evaluate("""() => window.entradas && typeof window.entradas === 'object'
                && !Array.isArray(window.MUSEO) && !window.MUSEO
                ? Object.values(window.entradas).reduce((a, e) => a + (parseInt(e.total, 10) || 0), 0) : null""")
        except Exception:
            return None

    def _elegir(self, cantidades: dict[str, int], fecha: date, reintento: bool = False) -> EstadoPortal:
        """Paso 1 (fecha y entradas) → paso 2. Devuelve las plazas libres de cada hora."""
        if (self._usada or reintento) and not self._empezar_de_nuevo():
            return EstadoPortal("error", errores=("La página no ha vuelto a cargar.",))
        p = self._pagina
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
        total = sum(cantidades.values())
        en_la_web = self._entradas_en_la_web()
        if en_la_web is not None and en_la_web != total:
            logger.warning("Compra: antes de «Siguiente» la web tiene %s entradas y se pidieron %d.", en_la_web, total)
            return EstadoPortal("rechazada", errores=("La página no admite ese número de entradas.",))
        self._pulsar(p.locator("#isig button"), que="«Siguiente» del paso 1")
        libres = self._leer_franjas()
        en_la_web = self._entradas_en_la_web()
        if libres and en_la_web is not None and en_la_web != total:
            # Algo de la página ha vuelto a poner las cantidades a 0 después de «Siguiente».
            logger.warning("Compra: en el paso 2 la web tiene %s entradas y se pidieron %d.", en_la_web, total)
            if not reintento:
                return self._elegir(cantidades, fecha, reintento=True)
            return EstadoPortal("error", errores=("La página ha perdido las entradas elegidas.",))
        if libres is None:
            logger.warning("Compra: el %s no sale la tabla de horas.", f"{fecha:%d/%m/%Y}")
            return EstadoPortal("error", errores=("La página no muestra los horarios.",))
        con_sitio = sum(1 for n in libres.values() if n >= sum(cantidades.values()))
        logger.info("Compra: %s, %d entrada(s): %d horas, %d con sitio (%s).", f"{fecha:%d/%m/%Y}",
                    sum(cantidades.values()), len(libres), con_sitio,
                    ", ".join(f"{h}={n}" for h, n in libres.items()))
        if not libres:
            return EstadoPortal("rechazada", errores=("Ese día no hay horarios.",))
        return EstadoPortal("franjas", libres=tuple(libres.items()))

    def _elegir_hora(self, hora: str) -> EstadoPortal:
        """Paso 2 → paso 3 (datos personales), que se entrega como formulario. En la web real, tocar la hora
        aparta las plazas un rato."""
        p = self._pagina
        if self._paso() != 2:  # p. ej. cambiar la hora desde los datos: se vuelve a empezar con lo mismo
            logger.info("Compra: para elegir hora se está en el paso %s: se vuelve al paso 2.", self._paso())
            if self._eleccion is None or self._elegir(*self._eleccion).fase != "franjas":
                return EstadoPortal("error")
            p = self._pagina  # la de la sesión nueva
        if not self._leer_franjas():
            return EstadoPortal("error")
        fila = p.locator("#tcontenido tr").filter(has=p.locator("th", has_text=re.compile(rf"^\s*{hora}\s*$")))
        celda = fila.locator("td[onclick*='elijehora']")
        if celda.count() != 1:
            logger.warning("Compra: a las %s no hay celda que se pueda pulsar (filas con esa hora: %d).", hora,
                           fila.count())
            return EstadoPortal("rechazada", errores=("No quedan plazas a esa hora.",))
        if "amarillo" not in (celda.get_attribute("class") or ""):
            self._pulsar(celda, que=f"la hora {hora}")
            if not self._esperar(
                    "() => { const s = document.getElementById('isig');"
                    " return !!document.querySelector('#tcontenido td.amarillo')"
                    " && getComputedStyle(s).visibility !== 'hidden'; }", 10):
                logger.warning("Compra: tras pulsar las %s no sale «Siguiente» (%s).", hora, p.evaluate(
                    """() => ({marcadas: [...document.querySelectorAll('#tcontenido td.amarillo')].length,
                       siguiente: getComputedStyle(document.getElementById('isig')).visibility,
                       minimoclick: String(window.minimoclick), totalclick: String(window.totalclick),
                       pestana: String(window.pestanasel),
                       entradas: JSON.stringify(window.entradas || null).slice(0, 300),
                       selectores: [...document.querySelectorAll('[id^=entradaf]')].map(e => e.id + '=' + e.value).slice(0, 6),
                       avisos: [...document.querySelectorAll('.alert, .notificacion, #notificacion, [class*=notif]')]
                         .filter(e => e.offsetParent !== null && getComputedStyle(e).display !== 'none')
                         .map(e => e.innerText.trim()).filter(Boolean).slice(0, 3)})"""))
                if p.evaluate("() => String(window.totalclick)") == "0":
                    return EstadoPortal("rechazada", errores=("La web no deja apartar plazas a esa hora.",))
                return EstadoPortal("rechazada", errores=("No quedan plazas a esa hora.",))
        logger.info("Compra: hora %s marcada (plazas apartadas).", hora)
        self._pulsar(p.locator("#isig button"), que="«Siguiente» del paso 2")
        if not self._esperar("() => { const e = document.getElementById('email'); return !!e && e.offsetParent !== null; }"):
            logger.warning("Compra: tras la hora %s no sale el formulario de datos.", hora)
            return EstadoPortal("error")
        estado = self._leer_formulario({})
        logger.info("Compra: formulario de datos con %d campos (fase %s).", len(estado.controles), estado.fase)
        return estado

    def _leer_formulario(self, e) -> EstadoPortal:
        lista = self._pagina.evaluate(_MARCAR_DATOS, NOMBRES_OCULTOS)
        if not lista:
            return EstadoPortal("error")
        controles = tuple(Control(i, c["etiqueta"], c["tipo"], bool(c["obligatorio"]), tuple(c["opciones"]))
                          for i, c in enumerate(lista))
        campos = tuple((c["etiqueta"], c["html"]) for c in lista if c["tipo"] != "casilla")
        self.formulario = EstadoPortal("formulario", campos=campos, controles=controles, se_puede_enviar=True)
        return self.formulario

    def _marcar_casilla(self, loc, marcar: bool):
        """La casilla de protección de datos de la web real la lleva iCheck: la casilla de verdad es invisible y
        la tapa un cuadro; un clic de Playwright no le cambia el estado (visto el 19/12/2026). Se marca con el
        propio iCheck (o con su cuadro, en el clon) y se comprueba que ha quedado como se pide."""
        hecho = loc.evaluate("""(el, marcar) => {
          if (el.checked === marcar) return true;
          if (window.jQuery && window.jQuery.fn && window.jQuery.fn.iCheck) {
            window.jQuery(el).iCheck(marcar ? "check" : "uncheck");
          } else {
            const cuadro = el.parentElement && el.parentElement.querySelector("ins.iCheck-helper, ins");
            (cuadro || el).click();
          }
          if (el.checked !== marcar) {  // último recurso: el valor y su evento, como lo haría la página
            el.checked = marcar;
            el.dispatchEvent(new Event("change", {bubbles: true}));
          }
          return el.checked === marcar;
        }""", marcar)
        logger.info("Compra: casilla de protección de datos %s.", ("marcada" if marcar else "sin marcar")
                    if hecho else "NO ha cambiado")
        if not hecho:
            raise RuntimeError("La casilla de protección de datos no cambia.")

    def _forma_de_pago(self) -> EstadoPortal:
        """Paso 4 de la web real (visto el 19/12/2026 tras enviar los datos): «Elija la forma de pago». Su
        «Siguiente» (evaluaFPago) da de alta la entrada (altaticket.php) si la forma de pago no es tarjeta, o
        lleva a la pasarela (q.php) si lo es. Aquí solo se sigue sola una entrada GRATIS sin más condiciones
        que aceptar: la persona ya ha dicho «sí» a comprarla. Cualquier otra cosa se para sin comprar nada."""
        p = self._pagina
        info = None
        limite = time.monotonic() + 15
        while time.monotonic() < limite:
            info = p.evaluate(_LEER_PAGO)
            if info["cargado"] and (info["pagos"] or info["total"]):
                break
            p.wait_for_timeout(300)
        logger.info("Compra: paso 4 (forma de pago): %s", info)
        if not info or not info["cargado"]:
            return EstadoPortal("error", errores=("La página no ha mostrado la forma de pago.",))
        importe = re.sub(r"[^\d,.]", "", info["total"]).replace(",", ".")
        try:
            gratis = float(importe or "0") == 0
        except ValueError:
            gratis = False
        if not gratis:
            return self._traspasar_pago(info)
        pendientes = [c["rotulo"] or c["id"] for c in info["casillas"] if not c["marcada"]]
        if pendientes:  # condiciones que la persona no ha oído: no se marcan por ella
            return EstadoPortal("rechazada", errores=(f"La página pide aceptar también: «{pendientes[0]}»",))
        if info["pagos"] and not any(x["marcada"] for x in info["pagos"]):
            for opcion in info["pagos"]:  # la primera forma de pago que no sea tarjeta
                p.evaluate("""v => { const r = [...document.getElementsByName('pago')].find(x => x.value === v);
                                     r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }""",
                           opcion["valor"])
                if not p.evaluate("() => typeof esPagoTarjeta === 'function' && !!esPagoTarjeta('pago')"):
                    break
        if p.evaluate("() => typeof esPagoTarjeta === 'function' && !!esPagoTarjeta('pago')"):
            return EstadoPortal("rechazada", errores=("La página solo ofrece pagar con tarjeta",))
        if not info["siguiente"]:
            return EstadoPortal("error", errores=("No encuentro el botón para terminar la compra.",))
        logger.info("Compra: se pulsa «Siguiente» en la forma de pago (alta de la entrada gratuita).")
        self._salida = None
        self._alta = None
        self._pulsar(p.locator("#isig button"), que="«Siguiente» de la forma de pago")
        # La web pone «Procesando…» en #c5 y lo cambia por la respuesta de altaticket.php: se espera a esa
        # respuesta (visto el 19/12/2026: leer antes daba solo el «Procesando…» y la compra sí se había hecho).
        final = None
        limite = time.monotonic() + max(self.navegador.espera, 60)
        while time.monotonic() < limite:
            p.wait_for_timeout(500)
            if self._salida:
                logger.info("Compra: tras la forma de pago la página va a otra web: %s", urlparse(self._salida).netloc)
                return EstadoPortal("pago", url=self._salida)
            try:
                final = p.evaluate(_LEER_FINAL)
            except Exception:
                continue
            if self._alta is not None and final and not final["procesando"] and final["largo"]:
                break
        resumen = {k: v for k, v in (final or {}).items() if k != "enlaces"}
        resumen["enlaces"] = [(e["texto"], e["ruta"]) for e in (final or {}).get("enlaces", [])]
        logger.info("Compra: final tras la forma de pago: %s", resumen)
        logger.info("Compra: altaticket.php respondió %s.", self._alta)
        if avisos := self._avisos():
            return EstadoPortal("rechazada", errores=avisos)
        # El alta respondida bien y sin texto de fallo es la compra hecha (así llegó el correo del museo).
        if self._alta != 200 or not final or final["fallo"] or final["procesando"]:
            return EstadoPortal("error", errores=("La página no ha confirmado la compra.",))
        descarga = next((e["completo"] for e in final["enlaces"]
                         if re.search(r"pdf|imprim|descarg|ticket", e["ruta"] + e["texto"], re.I)), None)
        return EstadoPortal("enviada", localizador=final.get("localizador"), url=descarga)

    def _traspasar_pago(self, info: dict) -> EstadoPortal:
        """Entrada de pago (paso 4 de la web real): se pulsa «Siguiente» con la tarjeta como forma de pago para
        que la web prepare el pedido (q.php), y lo que la web iba a mandar al banco se guarda para que lo envíe
        el navegador de la persona (pasarela.py). El servidor nunca abre el banco ni ve la tarjeta. Si la web
        pide la tarjeta dentro de su propia página (InSite), eso no se puede pasar al móvil: se para."""
        from .pasarela import EnvioPasarela, destino_valido, registrar

        p = self._pagina
        pendientes = [c["rotulo"] or c["id"] for c in info["casillas"] if not c["marcada"]]
        if pendientes:  # condiciones que la persona no ha oído: no se marcan por ella
            return EstadoPortal("rechazada", errores=(f"La página pide aceptar también: «{pendientes[0]}»",))
        if not p.evaluate("() => typeof esPagoTarjeta === 'function' && !!esPagoTarjeta('pago')"):
            tarjeta = next((x for x in info["pagos"] if "TARJETA" in (x["rotulo"] or "").upper() and x["visible"]), None)
            if tarjeta is None:
                return EstadoPortal("rechazada", errores=("La página no ofrece pagar con tarjeta",))
            p.evaluate("""v => { const r = [...document.getElementsByName('pago')].find(x => x.value === v);
                                 r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }""",
                       tarjeta["valor"])
        if not info["siguiente"]:
            return EstadoPortal("error", errores=("No encuentro el botón para seguir al pago.",))
        logger.info("Compra: se pulsa «Siguiente» en la forma de pago (%s; se prepara el pago para el móvil).",
                    info["total"])
        self._salida = None
        self._salida_envio = None
        self._pulsar(p.locator("#isig button"), que="«Siguiente» de la forma de pago (tarjeta)")
        envio = None
        visto = None
        limite = time.monotonic() + max(self.navegador.espera, 30)
        while time.monotonic() < limite:
            p.wait_for_timeout(400)
            if self._salida_envio:  # la página intentó ir sola al banco: se cortó y se guarda lo que enviaba
                metodo, accion, cuerpo = self._salida_envio
                campos = tuple((k, v) for k, vs in parse_qs(cuerpo or "", keep_blank_values=True).items() for v in vs)
                if metodo.upper() == "GET":
                    u = urlparse(accion)
                    campos = tuple((k, v) for k, vs in parse_qs(u.query, keep_blank_values=True).items() for v in vs)
                    accion = u._replace(query="").geturl()
                envio = EnvioPasarela(accion, campos, metodo.lower())
                break
            try:
                visto = p.evaluate(_LEER_PASARELA, self.origen)
            except Exception:
                continue
            if visto["formulario"]:
                f = visto["formulario"]
                envio = EnvioPasarela(f["accion"], tuple((n, v) for n, v in f["campos"]), f["metodo"])
                break
        if envio is None:
            resumen = {k: v for k, v in (visto or {}).items() if k != "formulario"}
            logger.warning("Compra: tras «Siguiente» con tarjeta no aparece la pasarela: %s", resumen)
            if visto and visto.get("insite"):
                return EstadoPortal("rechazada", errores=("La web del museo pide la tarjeta dentro de su propia "
                                                          "página, y esa página no la puedo pasar a tu móvil",))
            if avisos := self._avisos():
                return EstadoPortal("rechazada", errores=avisos)
            return EstadoPortal("error", errores=("La página no ha preparado el pago.",))
        if not destino_valido(envio.accion):
            logger.warning("Compra: la pasarela no es https (%s): no se pasa al móvil.", urlparse(envio.accion).scheme)
            return EstadoPortal("error", errores=("La página de pago no es segura.",))
        # Solo el banco y los nombres de los campos: los valores llevan el pedido (y quizá el nombre o el correo).
        logger.info("Compra: pago preparado para el móvil: %s %s, campos %s.", envio.metodo.upper(),
                    urlparse(envio.accion).netloc, ", ".join(n for n, _ in envio.campos))
        return EstadoPortal("pago", url=registrar(envio))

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
        logger.info("Compra: se pulsa «Siguiente» con los datos (compra).")
        self._pulsar(boton, que="«Siguiente» con los datos")
        limite = time.monotonic() + self.navegador.espera
        while time.monotonic() < limite:
            p.wait_for_timeout(300)
            try:
                if self._salida:  # la página quiso ir a otra web: la pasarela de pago
                    logger.info("Compra: la página va a otra web (pasarela): %s", urlparse(self._salida).netloc)
                    return EstadoPortal("pago", url=self._salida)
                if "/apps/tickets/pago/" in p.url:
                    return EstadoPortal("pago", url=p.url)
                if self._visible("#c4 #localizador"):  # final del clon
                    localizador = p.locator("#localizador").inner_text().strip()
                    href = p.locator("#descargar").get_attribute("href") or ""
                    url = p.url.split("?", 1)[0].rsplit("/", 1)[0] + "/" + href if href else None
                    return EstadoPortal("enviada", localizador=localizador, url=url)
                if avisos := self._avisos():
                    logger.warning("Compra: la página no acepta los datos: %s", " | ".join(avisos)[:300])
                    return EstadoPortal("rechazada", errores=avisos)
                if self.origen != self.navegador.origen_clon and self._paso() == 4:
                    return self._forma_de_pago()
            except Exception:
                continue  # navegación en curso
        # Lo que se ve tras comprar en la web real aún no se conoce: el título y la dirección ayudan a adaptarlo.
        try:
            logger.warning("Compra: final no reconocido. Dirección %s, paso «%s», título «%s».",
                           urlparse(p.url).path, p.locator("#icen").first.inner_text() if p.locator("#icen").count()
                           else "", p.title())
        except Exception:
            pass
        return EstadoPortal("error", errores=("La página no ha confirmado la compra.",))

    # --- API pública ------------------------------------------------------------------------
    def elegir(self, cantidades: dict[str, int], fecha: date) -> EstadoPortal:
        return self._ejecutar(self._elegir, dict(cantidades), fecha)

    def elegir_hora(self, hora: str) -> EstadoPortal:
        return self._ejecutar(self._elegir_hora, hora)
