"""Enlaces de un solo uso a páginas del clon de museos, para abrirlas desde la tablet.

El clon (scripts/clon_museos.py) solo escucha en 127.0.0.1 del portátil, así que la tablet no puede abrir la
pasarela de pago ni la entrada en PDF que PuenteVoz le pasa. El servidor cambia esas direcciones por
`/clon-museos/<código>` y reenvía SOLO esa página, su hoja de estilos y, si es la pasarela, el botón «Pagar» del
pago simulado y la entrada en PDF de esa misma compra:

- el código es aleatorio y caduca a los 30 minutos; no hay forma de pedir otra página del clon con él;
- la ruta no lleva el token de la API porque la abre el navegador al pulsar el enlace (no puede añadir la
  cabecera): el código hace de llave y solo vale para esa página;
- no se guarda nada en disco ni en los registros.
"""
from __future__ import annotations

import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

PREFIJO = "/clon-museos/"
ESTILO = "apps/tickets/estilo.css"
TIPOS = ("text/html", "text/css", "application/pdf")
MAXIMO = 5 * 2**20


class PuenteClon:
    def __init__(self, url_clon: str, caducidad: float = 1800):
        u = urlparse(url_clon)
        if u.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("El clon de museos tiene que estar en este equipo (127.0.0.1).")
        self.origen = f"{u.scheme}://{u.netloc}"
        self.caducidad = caducidad
        self._enlaces: dict[str, tuple[str, float]] = {}
        self._cerrojo = threading.Lock()

    def reescribir(self, url: str | None) -> str | None:
        """Una dirección del clon pasa a ser un enlace de un solo uso del servidor; las demás no cambian."""
        if not url or not url.startswith(self.origen + "/"):
            return url
        codigo = secrets.token_urlsafe(24)
        ahora = time.monotonic()
        with self._cerrojo:
            self._enlaces = {k: v for k, v in self._enlaces.items() if v[1] > ahora}
            self._enlaces[codigo] = (url[len(self.origen):], ahora + self.caducidad)
        return PREFIJO + codigo

    @staticmethod
    def permitidas(ruta: str, metodo: str) -> set[str]:
        """Lo que se puede pedir con el código de `ruta`, además de ella misma (sin la barra inicial)."""
        if metodo == "POST":
            m = re.fullmatch(r"/apps/tickets/pago/(SIM\d{9})", ruta)
            return {f"apps/tickets/pago/{m[1]}/pagar"} if m else set()
        m = re.fullmatch(r"/apps/tickets/(?:pago|imprimir|descargar)/(SIM\d{9})(?:\.pdf)?", ruta)
        pdf = {f"apps/tickets/descargar/{m[1]}.pdf", f"apps/tickets/imprimir/{m[1]}.pdf"} if m else set()
        return {ESTILO} | pdf

    def destino(self, codigo: str, resto: str = "", metodo: str = "GET") -> str | None:
        """La ruta del clon a la que lleva el código (o una de las que permite). None si no vale."""
        with self._cerrojo:
            enlace = self._enlaces.get(codigo)
        if enlace is None or enlace[1] <= time.monotonic():
            return None
        if not resto:
            return enlace[0] if metodo == "GET" else None
        return "/" + resto if resto in self.permitidas(enlace[0], metodo) else None

    def pedir(self, codigo: str, resto: str = "", metodo: str = "GET") -> tuple[int, bytes, dict[str, str]]:
        ruta = self.destino(codigo, resto, metodo)
        if ruta is None:
            return 404, b"El enlace ha caducado. Pide a PuenteVoz que te lo vuelva a dar.", {
                "Content-Type": "text/plain; charset=utf-8"}
        try:
            peticion = urllib.request.Request(self.origen + ruta, data=b"" if metodo == "POST" else None,
                                              method=metodo)
            with urllib.request.urlopen(peticion, timeout=10) as r:
                estado, cuerpo, cabeceras = r.status, r.read(MAXIMO + 1), r.headers
        except urllib.error.HTTPError as e:
            return e.code, b"", {"Content-Type": "text/plain; charset=utf-8"}
        except OSError:
            return 502, b"El clon de museos no responde.", {"Content-Type": "text/plain; charset=utf-8"}
        tipo = cabeceras.get("Content-Type", "")
        if len(cuerpo) > MAXIMO or not tipo.startswith(TIPOS):
            return 502, b"", {"Content-Type": "text/plain; charset=utf-8"}
        salida = {"Content-Type": tipo, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        if cabeceras.get("Content-Disposition"):
            salida["Content-Disposition"] = cabeceras["Content-Disposition"]
        if tipo.startswith("text/html"):
            cuerpo = self._enlaces_por_el_codigo(cuerpo.decode("utf-8", "replace"), codigo).encode("utf-8")
        return estado, cuerpo, salida

    def _enlaces_por_el_codigo(self, html: str, codigo: str) -> str:
        """Lo permitido (estilos, «Pagar», el PDF) pasa por el mismo código; los demás enlaces del clon
        (listado, inicio…) se quedan en texto, porque desde la tablet no llevarían a ningún sitio."""
        ruta = self.destino(codigo) or ""
        permitidas = self.permitidas(ruta, "GET") | self.permitidas(ruta, "POST")

        def cambiar(m: re.Match) -> str:
            atributo, destino = m[1], m[2]
            return f'{atributo}="{PREFIJO}{codigo}/{destino}"' if destino in permitidas else m[0]

        html = re.sub(r'(href|action)="/(apps/tickets/[^"]*)"', cambiar, html)
        return re.sub(r'<a\b[^>]*href="/apps/tickets/[^"]*"[^>]*>(.*?)</a>', r"<span>\1</span>", html, flags=re.S)
