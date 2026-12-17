"""Búsqueda y lectura de páginas web. Aquí no se llama al LLM."""
import re
import unicodedata
from html import unescape
from urllib.parse import urljoin, urlparse

import httpx

from .clientes import tavily
from .esquemas import Entidad

# --- búsqueda ---------------------------------------------------------------------------------

EXCLUIR = ["facebook.com", "instagram.com", "twitter.com", "x.com", "tiktok.com", "pinterest.com",
           "reddit.com", "youtube.com", "wikipedia.org", "viagogo.com", "stubhub.com"]  # redes y reventa

EMBAJADA = re.compile(r"exteriores\.gob\.es/(?:Consulados|Embajadas|Representaciones)", re.I)

PALABRAS_BUSQUEDA = {"con_entradas": "inscripción entradas registro",
                     "actividad_municipal": "inscripción Ayuntamiento plazo",
                     "tramite_administrativo": "cita previa sede electrónica trámite oficial"}


def buscar(ent: Entidad, max_resultados: int = 8, *, dominios: frozenset[str] = frozenset()) -> list[dict]:
    q = " ".join(filter(None, [ent.evento, ent.organismo if ent.tipo == "tramite_administrativo" else None,
                               PALABRAS_BUSQUEDA[ent.tipo], ent.ciudad, ent.fecha]))
    if dominios:
        resultados = tavily().search(query=q, max_results=max_resultados, search_depth="basic",
                                     include_domains=sorted(dominios))["results"]
        return [r for r in resultados if url_autorizada(r["url"], dominios)]
    if ent.tipo == "tramite_administrativo":
        # Los trámites se hacen en la sede oficial, pero las gestorías y guías de terceros dominan
        # una búsqueda abierta. Se juntan dos búsquedas con la misma consulta y cada una con sus
        # dominios: los de administración (estatal: DNI, pasaporte…) y los del ayuntamiento
        # (padrón…). Si se mezclaran en una sola, lo municipal desplazaría a lo estatal.
        # La estatal va sin ciudad: con ella solo salen resultados autonómicos y municipales.
        base = " ".join(filter(None, [ent.evento, ent.organismo, "cita previa"]))
        busquedas = [(base, list(SUFIJOS_ADMIN))]
        if ent.ciudad and _slug(ent.ciudad):  # valencia.es, madrid.es…
            busquedas.append((q, [f"{_slug(ent.ciudad)}.es", f"{_slug(ent.ciudad)}.cat"]))
        out = []
        for consulta, d in busquedas:
            # Se piden más resultados que en un evento: embajadas y consulados (el usuario está en
            # España) llenan los primeros puestos de trámites como el DNI y se descartan después.
            res = tavily().search(query=consulta, max_results=15, search_depth="basic",
                                  include_domains=d)["results"]
            out += [x for x in res if not EMBAJADA.search(x["url"])][:max_resultados]
        if out:
            return out
    r = tavily().search(query=q, max_results=max_resultados, search_depth="basic", exclude_domains=EXCLUIR)
    return r["results"]  # cada uno: title, url, content, score


def filtrar(resultados: list[dict]) -> list[dict]:
    vistos, out = set(), []
    for x in resultados:
        host = urlparse(x["url"]).netloc.removeprefix("www.")
        if any(host == d or host.endswith("." + d) for d in EXCLUIR) or x["url"] in vistos:
            continue
        vistos.add(x["url"]); out.append(x)
    return out


# --- fuentes oficiales --------------------------------------------------------------------------

SUFIJOS_ADMIN = ("gob.es", "gva.es", "gencat.cat", "euskadi.eus", "juntadeandalucia.es", "europa.eu")


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in s if unicodedata.category(ch) != "Mn"))


def es_oficial(url: str, ciudad: str | None = None) -> bool:
    """Heurística: dominio de administración, o dominio propio de la ciudad buscada (valencia.es)."""
    host = urlparse(url).netloc.lower().removeprefix("www.")
    if any(host == d or host.endswith("." + d) for d in SUFIJOS_ADMIN):
        return True
    if ciudad and _slug(ciudad):
        return re.fullmatch(rf"(?:[a-z0-9-]+\.)*{_slug(ciudad)}\.(?:es|cat|eus|gal)", host) is not None
    return False


# --- contenido de páginas y verificación --------------------------------------------------------

PISTAS = re.compile(r"inscri|registr|reserv|cita previa|tr[aá]mite|solicit|entradas?|tickets?|register|sign.?up|book", re.I)

CABECERAS_HTML = {"Accept": "text/html"}
CABECERAS_NAVEGADOR = {**CABECERAS_HTML, "User-Agent": "Mozilla/5.0"}
_CACHE: dict[str, str] = {}  # url -> contenido; solo se guardan los éxitos


def _extraer(url: str) -> str:
    """Contenido (markdown) de la página vía Tavily; '' si no hay clave, red o la página no es extraíble."""
    if url in _CACHE:
        return _CACHE[url]
    try:
        res = tavily().extract(urls=[url])["results"]
        texto = res[0]["raw_content"] if res else ""
    except Exception:
        return ""
    if texto:
        _CACHE[url] = texto
    return texto


def contenido_pagina(url: str) -> str:
    """HTML por httpx; si la web lo rechaza (WAF, 4xx/5xx) o falla, markdown por Tavily. '' si nada funciona."""
    try:
        r = httpx.get(url, timeout=5, follow_redirects=True, headers=CABECERAS_NAVEGADOR)
        if r.status_code < 400:
            return r.text
    except httpx.HTTPError:
        pass
    return _extraer(url)


def url_autorizada(url: str, dominios: frozenset[str]) -> bool:
    """Política más estricta para el prototipo: HTTPS y host exacto."""
    try:
        u = urlparse(url)
        return (u.scheme == "https" and u.hostname in dominios
                and u.username is None and u.password is None
                and u.port in (None, 443))
    except (ValueError, TypeError, AttributeError):
        return False


def leer_pagina_autorizada(url: str, dominios: frozenset[str]) -> tuple[str, str] | None:
    """Lectura pública acotada; nunca sigue una redirección fuera de los dominios."""
    try:
        with httpx.Client(timeout=5, follow_redirects=False) as cliente:
            for _ in range(4):
                if not url_autorizada(url, dominios):
                    return None
                for cabeceras in (CABECERAS_HTML, CABECERAS_NAVEGADOR):
                    with cliente.stream("GET", url, headers=cabeceras) as r:
                        if r.status_code == 403 and cabeceras is CABECERAS_HTML:
                            continue
                        if r.status_code in (301, 302, 303, 307, 308):
                            destino = r.headers.get("location")
                            if not destino:
                                return None
                            url = urljoin(url, destino)
                            break
                        if r.status_code != 200 or "html" not in r.headers.get("content-type", "").lower():
                            return None
                        contenido = bytearray()
                        for bloque in r.iter_bytes():
                            contenido.extend(bloque)
                            if len(contenido) > 2_000_000:
                                return None
                        return url, contenido.decode(r.encoding or "utf-8", errors="replace")
    except (httpx.HTTPError, ValueError, LookupError):
        return None
    return None


def verificar(url: str, ent: Entidad, *, exigir_ciudad: bool = False) -> bool:
    h = contenido_pagina(url)
    palabras = [p for p in re.findall(r"\w{4,}", ent.evento.lower())]
    if exigir_ciudad and ent.ciudad and ent.tipo != "tramite_administrativo":
        from extractor import CIUDADES, clave

        ciudad = clave(ent.ciudad)
        variantes = {ciudad, *(alias for alias, canonica in CIUDADES.items() if clave(canonica) == ciudad)}
        contenido = f" {clave(h)} "
        if not any(f" {nombre} " in contenido for nombre in variantes):
            return False
    return bool(PISTAS.search(h)) and (not palabras or any(p in h.lower() for p in palabras))


# --- enlace al formulario -----------------------------------------------------------------------

ENLACE_MD = re.compile(r"(?<!!)\[([^\]]{0,120})\]\((https?://[^)\s]+)")
PISTAS_ENLACE = re.compile(r"apunt|inscri|cita|solicit|formulario|tr[aá]mite|reserv|registr|entradas?|tickets?|sign.?up|register", re.I)
NO_ENLACE = re.compile(r"\.(?:jpe?g|png|gif|svg|webp|pdf|docx?|xlsx?|zip)(?:[?#]|$)|/documents/|^(?:mailto|tel):", re.I)
PLATAFORMAS = ("pretix.eu", "eventbrite.es", "eventbrite.com", "ticketmaster.es", "entradas.com", "tickets.com", "sport-ticket.com")


def _sitio(host: str) -> str:
    return ".".join(host.removeprefix("www.").split(".")[-2:])


def _mismo_o_permitido(url: str, base: str, ciudad: str | None) -> bool:
    h, hb = urlparse(url).netloc.lower(), urlparse(base).netloc.lower()
    return (_sitio(h) == _sitio(hb) or es_oficial(url, ciudad)
            or any(h == d or h.endswith("." + d) for d in PLATAFORMAS))


def elegir_enlace(contenido: str, url_pagina: str, ciudad: str | None = None) -> str | None:
    """Mejor enlace de inscripción del markdown de una página; None si no hay ninguno claro."""
    mejor, puntos = None, 0
    for texto, href in ENLACE_MD.findall(contenido):
        if NO_ENLACE.search(href) or href.split("#")[0] == url_pagina or not _mismo_o_permitido(href, url_pagina, ciudad):
            continue
        p = 2 * bool(PISTAS_ENLACE.search(texto)) + 2 * bool(PISTAS_ENLACE.search(urlparse(href).path))
        if p > puntos:
            mejor, puntos = href, p
    return mejor


def buscar_formulario(url: str, ciudad: str | None = None) -> str | None:
    texto = _extraer(url)  # siempre vía Tavily: devuelve markdown con los enlaces
    return elegir_enlace(texto, url, ciudad) if texto else None


# --- frases de plazo ------------------------------------------------------------------------------

PALABRAS_PLAZO = re.compile(
    r"plazo|hasta el|hasta la|desde el|a partir del|finaliza|termina|cierra|cerrad|abre|abiert|agotad|ballot|sorteo|inscripci",
    re.I)
_FECHA = re.compile(
    r"\b20\d\d\b|\d{1,2}[/-]\d{1,2}|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre",
    re.I)


def _limpiar_html(h: str) -> str:
    h = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", h)
    h = re.sub(r"(?i)</?(?:p|div|li|ul|ol|br|h[1-6]|nav|tr|section|article|header|footer)\b[^>]*>", "\n", h)
    h = unescape(re.sub(r"(?s)<[^>]+>", " ", h))
    return "\n".join(l for l in (re.sub(r"\s+", " ", l).strip() for l in h.split("\n")) if l)


def fragmentos_plazo(texto: str, max_chars: int = 3000) -> str:
    """Frases con palabras de plazo y, además, un año, un mes o una fecha (sin duplicados, tope de tamaño)."""
    out, vistos, n = [], set(), 0
    for f in re.split(r"(?<=[.!?])\s+|\n+", _limpiar_html(texto) if "<" in texto else texto):
        f = f.strip()[:400]
        if f and f not in vistos and PALABRAS_PLAZO.search(f) and _FECHA.search(f):
            vistos.add(f); out.append(f); n += len(f)
            if n >= max_chars:
                break
    return "\n".join(out)
