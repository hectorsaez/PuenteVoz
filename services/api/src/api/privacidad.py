"""Modo privado: el servidor no deja rastro de los datos de los usuarios.

Se activa con `--modo-privado` o con PUENTEVOZ_MODO_PRIVADO=1 en .env. Durante las
pruebas puede estar desactivado; en producción debe estar activado. Con él:

- No se permite `--depurar` (escribiría transcripciones en el log).
- TEMPORAL: la búsqueda web (Anthropic y Tavily) sigue activa, así que la petición del
  usuario sí sale a esos servicios. Lo recomendable es sustituirla por un LLM local.
  STT y TTS ya son locales.
- Los logs no incluyen trazas de excepciones, cuyos mensajes podrían contener texto
  del usuario; solo el aviso y el tipo de error.
- Ninguna respuesta de la API puede guardarse en la caché del navegador o de un proxy.
- Las sesiones (y los datos personales que contengan, solo en memoria) caducan antes.
- El proceso no genera volcados de memoria (core dumps) si se cae.
"""

from __future__ import annotations

import logging
import os

TTL_SESION_PRIVADA = 600  # segundos sin actividad antes de borrar la sesión y sus datos


def activado_por_entorno() -> bool:
    return os.environ.get("PUENTEVOZ_MODO_PRIVADO", "").strip().lower() in ("1", "true", "si", "sí", "yes")


class SinDetalles(logging.Filter):
    """Quita trazas y argumentos de los registros: queda el mensaje fijo y el tipo de error."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[0] is not None:
            record.msg, record.args = f"{record.getMessage()} [{record.exc_info[0].__name__}]", None
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        return True


def configurar_logs_privados() -> None:
    """Un único destino de logs, a stderr y filtrado. Usar con uvicorn.run(log_config=None)."""
    raiz = logging.getLogger()
    for h in list(raiz.handlers):
        raiz.removeHandler(h)
    destino = logging.StreamHandler()
    destino.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
    destino.addFilter(SinDetalles())
    raiz.addHandler(destino)
    raiz.setLevel(logging.WARNING)


def desactivar_volcados_memoria() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError, OSError):
        pass
