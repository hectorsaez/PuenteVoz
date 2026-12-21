"""Traspaso a la pasarela de pago del banco desde la web real de entradas de museos.

La plaza apartada vive en la sesión del navegador del servidor, pero el pago lo hace la persona en su móvil.
Cuando la web del museo va a mandar al banco, lo hace con un formulario (POST) que lleva el pedido firmado
(p. ej. Redsys: Ds_SignatureVersion, Ds_MerchantParameters, Ds_Signature), nunca datos de tarjeta. El servidor
no lo envía: lo guarda aquí y da un enlace de un solo uso, `/pasarela-museos/<código>`, que al abrirse en el
móvil envía ese mismo formulario al banco desde el navegador de la persona. La tarjeta la escribe ella en la
página del banco; PuenteVoz no la ve nunca.

- El código es aleatorio y caduca a los 30 minutos; solo está en memoria (nada en disco ni en los registros).
- Solo se aceptan destinos https.
"""
from __future__ import annotations

import html
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

PREFIJO = "/pasarela-museos/"
CADUCIDAD = 1800.0


@dataclass(frozen=True)
class EnvioPasarela:
    accion: str  # dirección del banco (https)
    campos: tuple[tuple[str, str], ...]  # campos ocultos del formulario, tal cual
    metodo: str = "post"


_envios: dict[str, tuple[EnvioPasarela, float]] = {}
_cerrojo = threading.Lock()


def destino_valido(accion: str) -> bool:
    u = urlparse(accion or "")
    return u.scheme == "https" and bool(u.hostname)


def registrar(envio: EnvioPasarela, *, ahora: float | None = None) -> str:
    """Guarda el envío y devuelve la ruta de un solo uso para abrirlo desde el móvil."""
    if not destino_valido(envio.accion):
        raise ValueError("La pasarela de pago tiene que ser una dirección https.")
    ahora = time.monotonic() if ahora is None else ahora
    codigo = secrets.token_urlsafe(24)
    with _cerrojo:
        for k in [k for k, (_, fin) in _envios.items() if fin <= ahora]:
            del _envios[k]
        _envios[codigo] = (envio, ahora + CADUCIDAD)
    return PREFIJO + codigo


def obtener(codigo: str, *, ahora: float | None = None) -> EnvioPasarela | None:
    ahora = time.monotonic() if ahora is None else ahora
    with _cerrojo:
        guardado = _envios.get(codigo)
        if guardado is None:
            return None
        if guardado[1] <= ahora:
            del _envios[codigo]
            return None
        return guardado[0]


def pagina_envio(envio: EnvioPasarela) -> str:
    """Página que envía el formulario al banco nada más abrirse (y con un botón por si no hay JavaScript)."""
    campos = "\n".join(f'<input type="hidden" name="{html.escape(n, quote=True)}" value="{html.escape(v, quote=True)}">'
                       for n, v in envio.campos)
    metodo = "get" if envio.metodo.lower() == "get" else "post"
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ir a la página de pago</title>
<style>body{{font:1.25rem/1.5 system-ui,sans-serif;margin:2rem 1rem;color:#111;background:#fff}}
button{{font:inherit;padding:.8rem 1.4rem;border-radius:.5rem;border:2px solid #0b57d0;background:#0b57d0;color:#fff}}
@media (prefers-color-scheme: dark){{body{{color:#eee;background:#111}}}}</style></head>
<body><p>Abriendo la página de pago del banco…</p>
<form id="pasarela" method="{metodo}" action="{html.escape(envio.accion, quote=True)}">
{campos}
<button type="submit">Ir a pagar</button>
</form>
<p>Si no se abre sola, pulsa «Ir a pagar». Los datos de la tarjeta los escribes tú en la página del banco.</p>
<script>document.getElementById("pasarela").submit();</script>
</body></html>"""
