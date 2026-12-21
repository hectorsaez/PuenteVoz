"""Cines ABC (venta en reservaentradas.com): cartelera y sesiones de una película.

Solo se LEE, como haría una persona mirando la cartelera; nunca se elige butaca ni se compra nada:

- La cartelera de cada cine sale de la API pública que usa la propia web de Cines ABC
  (`https://<cine>.reservaentradas.com/<cine>/index?recinto=<n>&key=apirswebapp`, visto el 21/12/2026). Solo trae
  las sesiones de HOY, así que sirve para saber qué películas hay en cada cine.
- Las sesiones de todos los días salen de la página de la película en www.reservaentradas.com (`url_de_compra`):
  pestañas de día («Ma 22 / 12») y, en cada una, las sesiones con su sala, plazas libres y el enlace directo a la
  elección de butacas (`/entrada/<provincia>/<cine>/<película>/<sesión>/?step=2`). Ese enlace es lo que PuenteVoz
  muestra a la persona: desde ahí elige butacas, confirma y paga ella misma (Redsys). El servidor no abre esa
  página, así que no bloquea butacas ni ve datos personales.
"""
from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

import httpx

# Cines de la cadena (subdominio en reservaentradas.com, número de recinto), según la web de Cines ABC.
CINES = (("abcpark", 2), ("abcgranturia", 171), ("abcelsaler", 172), ("abcgandia", 173), ("abcelx", 174))
CLAVE_API = "apirswebapp"  # clave pública de la web de Cines ABC (va en cada petición de su propia web)
WEB = "https://www.reservaentradas.com"
AGENTE = "Mozilla/5.0 (X11; Linux x86_64) PuenteVoz/1.0 (asistente de voz accesible)"
TIEMPO = httpx.Timeout(15.0, connect=5.0)

# Enlace de una sesión a la elección de butacas: lo único que se da a la persona.
ENLACE_BUTACAS = re.compile(r"^https://www\.reservaentradas\.com/entrada/[a-z0-9-]+/[a-z0-9-]+/[a-z0-9-]+/(\d+)/\?step=2$")
FICHA_PELICULA = re.compile(r"^https://www\.reservaentradas\.com/sesiones/([a-z0-9-]+)/([a-z0-9-]+)/([a-z0-9-]+)/(\d+)/?$")


@dataclass(frozen=True)
class SesionCine:
    id: str
    fecha: date
    hora: str  # «18:15»
    sala: str | None
    formato: str | None  # «DIGITAL», «VOSE»…
    libres: int | None  # plazas disponibles (None si la página no lo dice)
    aforo: int | None
    url_butacas: str

    @property
    def momento(self) -> datetime:
        return datetime.combine(self.fecha, datetime.strptime(self.hora, "%H:%M").time())

    @property
    def version_original(self) -> bool:
        return bool(self.formato and re.search(r"\bV\.?O\b|\bVOSE\b|\bVERSI[OÓ]N ORIGINAL\b", self.formato.upper()))


# --- Cartelera -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Pelicula:
    titulo: str  # «Ahora los suegros son ellos»
    cine: str  # «ABC Park»
    subdominio: str  # «abcpark»
    municipio: str
    url: str  # página de la película en reservaentradas.com (sesiones de todos los días)


def _get(url: str, cliente: httpx.Client | None = None) -> httpx.Response:
    if cliente is not None:
        r = cliente.get(url)
    else:
        r = httpx.get(url, headers={"User-Agent": AGENTE}, timeout=TIEMPO, follow_redirects=False)
    r.raise_for_status()
    return r


def nombre_cine(nombre: str) -> str:
    """«ABC PARK» → «ABC Park»; «ABC GRAN TURIA» → «ABC Gran Turia»."""
    return " ".join(p if p == "ABC" else p.capitalize() for p in nombre.split())


def titulo_pelicula(titulo: str) -> str:
    """«AHORA LOS SUEGROS SON ELLOS» → «Ahora los suegros son ellos» (se lee y se oye mejor)."""
    t = " ".join(titulo.split())
    if t == t.upper():
        t = t.lower()
        t = t[:1].upper() + t[1:]
        # Tras «:» o « - » empieza otra frase: «Dune: Parte tres».
        t = re.sub(r"([:.!?]\s+|\s-\s+)(\w)", lambda m: m[1] + m[2].upper(), t)
    return t


def peliculas_de_cine(datos: dict) -> list[Pelicula]:
    """Películas en cartelera de un cine (las que tienen venta abierta en su página de sesiones)."""
    cine = nombre_cine(datos.get("Nombre") or "")
    municipio = (datos.get("Localidad") or "").strip()
    peliculas, vistas = [], set()
    for evento in datos.get("Eventos") or []:
        url = (evento.get("url_de_compra") or "").strip()
        m = FICHA_PELICULA.match(url)
        titulo = titulo_pelicula(evento.get("Titulo") or "")
        if not m or not cine or not titulo or url in vistas:
            continue
        vistas.add(url)
        peliculas.append(Pelicula(titulo, cine, m[2], municipio, url))
    return sorted(peliculas, key=lambda p: p.titulo.casefold())


class CarteleraABC:
    """Lo que el diálogo necesita de los Cines ABC, con una caché corta (la cartelera cambia poco en minutos;
    las plazas libres sí, por eso las sesiones se guardan menos)."""

    def __init__(self, cines=CINES, *, ahora=datetime.now, cliente: httpx.Client | None = None,
                 cache_cartelera: float = 600, cache_sesiones: float = 60):
        self.cines = tuple(cines)
        self.ahora = ahora
        self.cliente = cliente
        self._cache_cartelera, self._cache_sesiones = cache_cartelera, cache_sesiones
        self._cartelera: dict[str, tuple[float, list[Pelicula]]] = {}
        self._sesiones: dict[str, tuple[float, list[SesionCine]]] = {}

    @staticmethod
    def _reloj() -> float:
        import time
        return time.monotonic()

    def peliculas(self, subdominios: set[str] | None = None) -> list[Pelicula]:
        """Cartelera de los cines pedidos (todos si None). Un cine que no responde se salta; si no responde
        ninguno, excepción."""
        resultado, fallos, pedidos = [], 0, 0
        for subdominio, recinto in self.cines:
            if subdominios is not None and subdominio not in subdominios:
                continue
            pedidos += 1
            guardada = self._cartelera.get(subdominio)
            if guardada and self._reloj() - guardada[0] < self._cache_cartelera:
                resultado += guardada[1]
                continue
            url = f"https://{subdominio}.reservaentradas.com/{subdominio}/index?recinto={recinto}&key={CLAVE_API}"
            try:
                peliculas = peliculas_de_cine(_get(url, self.cliente).json())
            except (httpx.HTTPError, ValueError):
                fallos += 1
                continue
            self._cartelera[subdominio] = (self._reloj(), peliculas)
            resultado += peliculas
        if pedidos and fallos == pedidos:
            raise ConnectionError("No responde la cartelera de los Cines ABC.")
        return resultado

    def sesiones(self, pelicula: Pelicula) -> list[SesionCine]:
        guardada = self._sesiones.get(pelicula.url)
        if guardada and self._reloj() - guardada[0] < self._cache_sesiones:
            ahora = self.ahora()
            return [s for s in guardada[1] if s.momento > ahora]
        sesiones = sesiones_de_pelicula(pelicula.url, self.ahora(), self.cliente)
        self._sesiones[pelicula.url] = (self._reloj(), sesiones)
        return sesiones


# --- Sesiones de una película ---------------------------------------------------------------------

_PESTANA = re.compile(r'<a\b[^>]*\bdata-toggle="tab"[^>]*\bhref="#([\w-]+)"[^>]*>(.*?)</a>', re.S)
_PANEL = re.compile(r'<div\b[^>]*\bid="([\w-]+)"[^>]*\bclass="tab-pane\b[^"]*"', re.S)
_TROZO = re.compile(
    r'<p\b[^>]*>\s*([^<>]{1,40}?)\s*</p>'  # formato («DIGITAL», «VOSE»)
    r'|popover-content="([^"]*)"'  # «Sala: C1 · Plazas disponibles: 71 / 78»
    r'|<a\b[^>]*\bhref="(https://www\.reservaentradas\.com/entrada/[^"]+)"[^>]*>\s*(\d{1,2}:\d{2})\s*</a>', re.S)
_ANALITICA = re.compile(r"window\.reAnalyticsSesiones\s*=\s*(\{.*?\});", re.S)


def _fecha_de_pestana(texto: str, hoy: date) -> date | None:
    m = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})", re.sub(r"<[^>]+>", " ", texto))
    if not m:
        return None
    try:
        d = date(hoy.year, int(m[2]), int(m[1]))
    except ValueError:
        return None
    if d < hoy - timedelta(days=60):  # «2 / 1» visto en diciembre: enero del año que viene
        d = date(hoy.year + 1, d.month, d.day)
    return d


def _numero(patron: str, texto: str) -> int | None:
    m = re.search(patron, texto)
    return int(m[1]) if m else None


def sesiones_en_pagina(pagina: str, hoy: date) -> list[SesionCine]:
    """Las sesiones que muestra la página de la película, día a día (pestañas y paneles)."""
    dias = {}
    for m in _PESTANA.finditer(pagina):
        d = _fecha_de_pestana(m[2], hoy)
        if d is not None:
            dias[m[1]] = d
    paneles = [(m[1], m.start()) for m in _PANEL.finditer(pagina) if m[1] in dias]
    fin_paneles = pagina.find("reAnalyticsSesiones")
    sesiones = []
    for i, (clave, inicio) in enumerate(paneles):
        fin = paneles[i + 1][1] if i + 1 < len(paneles) else (fin_paneles if fin_paneles > inicio else len(pagina))
        formato = popover = None
        for t in _TROZO.finditer(pagina, inicio, fin):
            if t[1] is not None:
                formato = html_lib.unescape(t[1]).strip() or None
            elif t[2] is not None:
                popover = re.sub(r"<[^>]+>", " ", html_lib.unescape(t[2]))
            else:
                url = html_lib.unescape(t[3])
                enlace = ENLACE_BUTACAS.match(url)
                if not enlace:
                    continue
                texto = popover or ""
                sala = re.search(r"Sala:\s*([^\s]+)", texto)
                hh, mm = t[4].split(":")
                sesiones.append(SesionCine(
                    id=enlace[1], fecha=dias[clave], hora=f"{int(hh):02d}:{mm}", sala=sala[1] if sala else None,
                    formato=formato, libres=_numero(r"disponibles:\s*(\d+)", texto),
                    aforo=_numero(r"disponibles:\s*\d+\s*/\s*(\d+)", texto), url_butacas=url))
                popover = None
    return sesiones


def sesiones_en_analitica(pagina: str, url_pelicula: str) -> list[SesionCine]:
    """Respaldo: la lista de sesiones que la página deja para su analítica (fecha y hora, sin plazas)."""
    m, f = _ANALITICA.search(pagina), FICHA_PELICULA.match(url_pelicula)
    if not m or not f:
        return []
    try:
        datos = json.loads(m[1])
    except json.JSONDecodeError:
        return []
    provincia, subdominio, slug, _ = f.groups()
    sesiones = []
    for sid, s in datos.items():
        try:
            momento = datetime.fromisoformat(s["session_datetime"])
        except (KeyError, TypeError, ValueError):
            continue
        if not str(sid).isdigit():
            continue
        url = f"{WEB}/entrada/{provincia}/{subdominio}/{slug}/{sid}/?step=2"
        sesiones.append(SesionCine(id=str(sid), fecha=momento.date(), hora=momento.strftime("%H:%M"),
                                   sala=s.get("item_category5"), formato=s.get("item_category4"),
                                   libres=None, aforo=None, url_butacas=url))
    return sesiones


def sesiones_de_pelicula(url_pelicula: str, ahora: datetime | None = None,
                         cliente: httpx.Client | None = None) -> list[SesionCine]:
    """Sesiones a la venta de una película en un cine, de la más próxima a la más lejana. Las que ya han
    empezado no se ofrecen. Error de red o página rara → excepción (el diálogo enseña la página)."""
    if not FICHA_PELICULA.match(url_pelicula or ""):
        raise ValueError("No es la página de una película en reservaentradas.com.")
    ahora = ahora or datetime.now()
    pagina = _get(url_pelicula, cliente).text
    sesiones = sesiones_en_pagina(pagina, ahora.date()) or sesiones_en_analitica(pagina, url_pelicula)
    unicas = {s.id: s for s in sesiones if urlparse(s.url_butacas).hostname == "www.reservaentradas.com"}
    return sorted((s for s in unicas.values() if s.momento > ahora), key=lambda s: (s.momento, s.id))
