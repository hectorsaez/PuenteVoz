"""Arranca el servidor con los modelos reales.

    PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared \\
      uv run --with-requirements datasets/voz/requirements_stt.txt \\
      --with-requirements datasets/recomendacion/requirements.txt \\
      --with "piper-tts>=1.3" --with huggingface_hub \\
      python -m api --checkpoint-beto models/BETO --resumen-benchmark data/resumen_benchmark.json

Por defecto escucha solo en 127.0.0.1. Para usarlo desde el móvil, ver services/api/README.md.
"""

import argparse
import os
import secrets
from pathlib import Path

PRESENTACION = "{url}/#t={token}"
# Sesga a Whisper hacia el vocabulario esperado (eventos, trámites y verbos de petición).
PROMPT_STT = ("Conversación en español de España con un asistente de voz para apuntarse a eventos y "
              "actividades (maratón de Valencia, concierto, carrera popular, torneo, festival, feria, "
              "taller, curso, excursión, entradas, inscripción) y para hacer trámites: renovar el DNI, "
              "pasaporte, empadronamiento, certificado, NIE, cita previa, Seguridad Social.")


def prompt_con_catalogo(prompt, catalogo):
    """Añade al prompt de Whisper los nombres de las actividades y el formato del código postal.

    Así transcribe «acuarela» o «ajedrez» en vez de «acolera» o «ajegles». Whisper solo usa
    los últimos ~220 tokens del prompt, por eso la lista va recortada y sin repetidos.
    """
    import json
    try:
        nombres = {a["nombre"] for a in json.loads(Path(catalogo).read_text(encoding="utf-8"))
                   if len(a.get("nombre", "")) <= 30}
    except (OSError, ValueError, KeyError, TypeError):
        return prompt
    lista = ", ".join(sorted(nombres, key=str.casefold))[:600]
    # Sin frases de ejemplo al final: Whisper las repite tal cual ante silencio.
    return f"{prompt} Actividades: {lista}."


def mensaje_listo(url_local, url_movil=None, ip=None, token=None):
    """Texto de arranque: dirección del equipo, del móvil y un ejemplo de uso."""
    enlace = lambda u: PRESENTACION.format(url=u.rstrip("/"), token=token) if token else u
    lineas = ["", "PuenteVoz listo.", f"  En este equipo: {enlace(url_local)}"]
    if url_movil:
        lineas.append(f"  En el móvil:     {enlace(url_movil)}")
        if url_movil.startswith("http://"):
            lineas.append("                   (sin HTTPS el navegador del móvil no deja usar el micrófono)")
    else:
        lineas.append("  En el móvil:     no disponible (escucha solo en este equipo; ver scripts/tailscale_https.sh)")
    if ip:
        lineas.append(f"  IP del equipo:   {ip}")
    if url_movil and "ts.net" not in url_movil and url_movil.startswith("https://"):
        lineas += ["", "En el móvil (conectado a la misma Wi-Fi que este equipo):",
                   "  - App PuenteVoz (android-webview): ábrela y ya está; usa esta dirección y este certificado.",
                   f"  - Navegador: {enlace(url_movil)}",
                   "    (mostrará un aviso de certificado propio: es esperado en la red local)"]
    elif url_movil:
        lineas += ["", "Ejemplo para abrir la web en el móvil:",
                   "  1. Abre la app de Tailscale en el móvil y comprueba que está conectada."
                   if "ts.net" in url_movil else "  1. Conecta el móvil a la misma red Wi-Fi que este equipo.",
                   f"  2. En Chrome (o Safari), escribe: {enlace(url_movil)}",
                   "  3. Permite el micrófono y, si quieres, «Añadir a pantalla de inicio».",
                   f"App Android: en ConfigServidor.HOST pon {url_movil.rstrip('/')}"]
    return "\n".join(lineas) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--checkpoint-beto", required=True, type=Path)
    p.add_argument("--resumen-benchmark", required=True, type=Path)
    p.add_argument("--catalogo", type=Path, default=Path("datasets/actividades/catalogo_cmapm.json"))
    p.add_argument("--stt", default="small", help="tiny, base, small, turbo o wav2vec2")
    p.add_argument("--stt-prompt", default=PROMPT_STT,
                   help="Vocabulario esperado para Whisper (cadena vacía = sin prompt).")
    p.add_argument("--haces", type=int, default=5, help="Haces de la búsqueda de Whisper (1 = voraz, más rápido).")
    p.add_argument("--depurar", action="store_true",
                   help="Registra transcripciones y predicciones de BETO (contiene lo que dice el usuario).")
    p.add_argument("--dispositivo", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--modelo-e5-local", type=Path)
    p.add_argument("--sin-web", action="store_true", help="Solo catálogo municipal, sin búsqueda en internet.")
    p.add_argument("--interprete", choices=["ninguno", "local"],
                   default=os.environ.get("PUENTEVOZ_INTERPRETE", "ninguno"),
                   help="local: intérprete LLM de respaldo en GPU (Qwen2.5-1.5B en models/llm). "
                        "Solo entra cuando no se entiende una frase; local y sin red.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--ssl-certfile", type=Path)
    p.add_argument("--ssl-keyfile", type=Path)
    p.add_argument("--sin-voz", action="store_true", help="No sintetiza las respuestas (no carga Piper).")
    p.add_argument("--sin-token", action="store_true", help="Desactiva la autenticación (solo en local).")
    p.add_argument("--url-movil", help="URL con la que el móvil llega al servidor (p. ej. la de Tailscale).")
    p.add_argument("--ip-movil", help="IP del equipo que se muestra como referencia al arrancar.")
    p.add_argument("--redes-permitidas",
                   help="Redes que pueden conectarse, separadas por comas (p. ej. 192.168.18.0/24,127.0.0.0/8).")
    p.add_argument("--modo-privado", action="store_true",
                   help="No deja rastro de datos de usuarios (ver api/privacidad.py). "
                        "También con PUENTEVOZ_MODO_PRIVADO=1.")
    args = p.parse_args()
    from .privacidad import activado_por_entorno
    args.modo_privado = args.modo_privado or activado_por_entorno()
    if args.modo_privado and args.depurar:
        p.error("--depurar escribe lo que dice el usuario en el log: no se permite en modo privado.")
    if bool(args.ssl_certfile) != bool(args.ssl_keyfile):
        p.error("--ssl-certfile y --ssl-keyfile van juntos.")
    if args.sin_token and args.host not in ("127.0.0.1", "localhost"):
        p.error("--sin-token solo se permite escuchando en 127.0.0.1.")

    import uvicorn

    if args.modo_privado:
        from .privacidad import configurar_logs_privados, desactivar_volcados_memoria
        configurar_logs_privados()
        desactivar_volcados_memoria()
        # TEMPORAL: la búsqueda web (Anthropic y Tavily) sigue activa en modo privado.
        # Lo recomendable es sustituirla por un LLM local para que el texto no salga del equipo.
    from modelos_voz import STT, TTS, leer_audio
    from orquestador.adaptadores import Calibracion
    from orquestador.prototipo import crear_orquestador_prototipo

    from .app import crear_app
    from .audio import transcriptor_de_stt

    ruta_e5 = args.modelo_e5_local
    if ruta_e5 is None and Path("models/E5-small").is_dir():
        ruta_e5 = Path("models/E5-small")
    gestor = crear_orquestador_prototipo(
        args.checkpoint_beto, args.catalogo, Calibracion.desde_benchmark(args.resumen_benchmark),
        "cuda" if args.dispositivo == "cuda" else "cpu", modelo_e5_local=ruta_e5, web=not args.sin_web,
        preguntar_ubicacion=True)
    if args.interprete == "local":
        from orquestador.interprete import InterpreteLocal
        gestor.interprete = InterpreteLocal(dispositivo="cuda" if args.dispositivo == "cuda" else "cpu")
        print("Intérprete LLM local activado (Qwen2.5-1.5B).", flush=True)
    stt = STT(args.stt, args.dispositivo, prompt=prompt_con_catalogo(args.stt_prompt, args.catalogo) if args.stt_prompt else None, beam_size=args.haces)
    transcriptor = transcriptor_de_stt(stt, leer_audio)
    if args.depurar:
        import logging
        from .depuracion import ClasificadorRegistrado, transcriptor_registrado
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
        logging.getLogger("api.depuracion").setLevel(logging.INFO)
        gestor.clasificador = ClasificadorRegistrado(gestor.clasificador)
        transcriptor = transcriptor_registrado(transcriptor)
    token = None if args.sin_token else (os.environ.get("PUENTEVOZ_TOKEN") or secrets.token_urlsafe(16))
    sintetizador = None
    if not args.sin_voz:
        tts = TTS("piper")  # voz local, sin enviar texto a servicios externos
        sintetizador = tts.sintetizar_wav
    extra = {}
    if args.modo_privado:
        from .privacidad import TTL_SESION_PRIVADA
        extra = {"ttl": TTL_SESION_PRIVADA, "modo_privado": True}
    if args.redes_permitidas:
        extra["redes_permitidas"] = args.redes_permitidas.split(",")
    app = crear_app(transcriptor, gestor, token=token, sintetizador=sintetizador, **extra)

    esquema = "https" if args.ssl_certfile else "http"
    host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    url = f"{esquema}://{host}:{args.port}"
    print(mensaje_listo(url, args.url_movil, args.ip_movil, token), flush=True)
    print("Modo privado: ACTIVADO (sin logs de usuario ni caché; la búsqueda web sigue activa, temporal)." if args.modo_privado
          else "Modo privado: desactivado (modo de pruebas). Actívalo con PUENTEVOZ_MODO_PRIVADO=1 en .env.",
          flush=True)
    opciones_log = {"log_config": None} if args.modo_privado else {}
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile, **opciones_log)


if __name__ == "__main__":
    main()
