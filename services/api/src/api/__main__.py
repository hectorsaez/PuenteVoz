"""Arranca el servidor con los modelos reales.

    PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared \\
      uv run --with-requirements datasets/voz/requirements_stt.txt \\
      --with-requirements datasets/recomendacion/requirements.txt \\
      --with "piper-tts>=1.3" --with huggingface_hub \\
      python -m api --checkpoint-beto models/BETO --resumen-benchmark data/resumen_benchmark.json

Por defecto escucha solo en 127.0.0.1. Para usarlo desde el móvil, ver services/api/README.md.
"""

import argparse
import logging
import os
import secrets
from functools import partial
from pathlib import Path

PRESENTACION = "{url}/#t={token}"
# Sesga a Whisper hacia el vocabulario esperado en actividades, barrios y trámites.
PROMPT_STT = ("Conversación en español de España sobre inscripciones: maratón de Valencia, concierto, carrera popular, "
              "torneo, festival, feria, talleres, cursos, excursiones, entradas y centros de mayores. "
              "Trámites: DNI, pasaporte, empadronamiento, certificado, NIE, cita previa y Seguridad Social. "
              "Barrios y distritos de València: Benimaclet, Russafa, Ruzafa, el Cabanyal, "
              "La Malva-rosa, l'Eixample, la Saïdia, Campanar, Patraix, Benicalap, Benimàmet, "
              "Faitanar, Les Cases de Bàrcena, Massarrojos, Torrefiel, Nou Moles y Poblats Marítims.")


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


def cargar_qwen(gestor, modo: str, dispositivo: str, *, dictado: bool) -> tuple[str, str]:
    estado_interprete = "desactivado."
    estado_dictado = "solo reglas."
    if modo == "ninguno" and not dictado:
        return estado_interprete, estado_dictado

    from orquestador.interprete import CONVERTIDO, GGUF, InterpreteLocal
    from orquestador.qwen import ModeloQwen, RespaldoQwen

    try:
        modelo = ModeloQwen(dispositivo=dispositivo, dictado=dictado)
    except Exception as error:
        motivo = f"Qwen no cargó: {type(error).__name__}; consulta services/api/README.md"
        logging.getLogger(__name__).warning("%s", motivo)
        if modo == "local":
            estado_interprete = f"desactivado ({motivo})."
            if (isinstance(error, FileNotFoundError) and not os.environ.get("PUENTEVOZ_MODELO_QWEN")
                    and ((CONVERTIDO / "config.json").is_file() or GGUF.is_file())):
                try:
                    gestor.interprete = InterpreteLocal(dispositivo=dispositivo)
                    estado_interprete = "Qwen2.5-1.5B con los pesos anteriores del intérprete."
                except Exception as error_interprete:
                    logging.getLogger(__name__).warning("Falló el arranque del intérprete (%s).",
                                                        type(error_interprete).__name__)
        if dictado:
            estado_dictado = f"solo reglas ({motivo})."
        return estado_interprete, estado_dictado

    if modo == "local":
        gestor.interprete = InterpreteLocal(modelo=modelo)
        estado_interprete = f"Qwen2.5-1.5B en {modelo.dispositivo}."
    if dictado:
        gestor.extractor.respaldo = RespaldoQwen(modelo)
        estado_dictado = f"reglas contextuales + Qwen2.5-1.5B con LoRA en {modelo.dispositivo}."
    return estado_interprete, estado_dictado


def cargar_inscripcion(gestor, modo, clon_museos=None, museos_real=False):
    """Navegador del servidor para apuntar a la persona sin que toque el portal municipal.

    simulado: portal de pruebas en datasets/portal_simulado (no sale nada a internet).
    real: el portal del Ayuntamiento. Envía solicitudes de verdad tras el «sí» final de la persona.
    """
    solo_entradas = modo == "no"
    if solo_entradas and not (clon_museos or museos_real):
        return "desactivada (la ficha se abre en el navegador de la persona)."
    try:
        from resolver_pagina.inscripcion import NavegadorMunicipal
        simulado = Path("datasets/portal_simulado") if modo == "simulado" else None
        navegador = NavegadorMunicipal(portal_simulado=simulado, cualquier_actividad=simulado is not None,
                                       clon_museos=clon_museos, museos_real=museos_real,
                                       inscripcion_municipal=not solo_entradas)
        if not navegador.disponible():
            return "desactivada (falta Playwright: uv sync --group inscripcion)."
    except Exception as e:
        logging.getLogger(__name__).warning("No se pudo arrancar el navegador de inscripción: %s", e)
        return f"desactivada (no se pudo arrancar: {type(e).__name__})."
    gestor.portal = navegador
    if solo_entradas:
        return "solo compra de entradas de museos (las fichas municipales se abren en el navegador de la persona)."
    if modo == "simulado":
        # Para probar el formulario con cualquier actividad abierta, aunque su ficha no enlace al portal.
        from orquestador.adaptadores import LocalizadorPortalSimulado
        gestor.localizador = LocalizadorPortalSimulado(gestor.localizador)
        return "PORTAL SIMULADO (pruebas: no se envía nada al Ayuntamiento)."
    return "REAL: envía solicitudes al portal del Ayuntamiento tras el «sí» final."


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--checkpoint-beto", required=True, type=Path)
    p.add_argument("--resumen-benchmark", required=True, type=Path)
    p.add_argument("--catalogo", type=Path, default=Path("datasets/actividades/catalogo_cmapm.json"))
    p.add_argument("--stt", default="small", help="tiny, base, small, turbo, turbo-mlx, wav2vec2 o auto (Turbo con CUDA, Base con CPU)")
    p.add_argument("--stt-prompt", default=PROMPT_STT,
                   help="Vocabulario esperado para Whisper (cadena vacía = sin prompt).")
    p.add_argument("--haces", type=int, help="Haces de la búsqueda de Whisper (5 por defecto, 1 para turbo-mlx).")
    p.add_argument("--stt-cpu", action="store_true", help="Ejecuta Whisper en CPU y deja CUDA a otros modelos.")
    p.add_argument("--medir-stt", action="store_true", help="Registra la duración del STT en cada turno.")
    p.add_argument("--guardar-audio", action="store_true",
                   help="Solo pruebas, con permiso de quien habla: guarda el audio y la transcripción de cada "
                        "turno en data/audio_pruebas/. No se permite con --modo-privado.")
    p.add_argument("--depurar", action="store_true",
                   help="Registra transcripciones y predicciones de BETO (contiene lo que dice el usuario).")
    p.add_argument("--dispositivo", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--modelo-e5-local", type=Path)
    p.add_argument("--sin-web", action="store_true", help="Usa solo el catálogo municipal.")
    p.add_argument("--con-web", dest="sin_web", action="store_false",
                   help="Activa la búsqueda externa cuando el catálogo no cubre la petición.")
    p.add_argument("--interprete", choices=["ninguno", "local"],
                   default=os.environ.get("PUENTEVOZ_INTERPRETE", "local"),
                   help="local: intérprete Qwen2.5-1.5B en CPU, Metal o CUDA según el equipo. "
                        "Solo entra cuando no se entiende una frase; local y sin red.")
    p.add_argument("--clon-museos", default=None, metavar="URL",
                   help="compra de entradas contra el clon local (scripts/clon_museos.py), p. ej. http://127.0.0.1:8765")
    p.add_argument("--museos-real", action="store_true",
                   help="compra de entradas en la web REAL de museos (museosvalencia.omesa.es). Solo para una "
                        "persona que quiere esas entradas y da sus propios datos: tocar una hora ya aparta plazas.")
    p.add_argument("--cines-abc", action="store_true",
                   help="«Quiero ir al cine»: cartelera y sesiones de los Cines ABC (solo lectura); la persona "
                        "elige butacas y paga en la web del cine.")
    p.add_argument("--inscripcion", choices=["no", "simulado", "real"],
                   default=os.environ.get("PUENTEVOZ_INSCRIPCION", "no"),
                   help="simulado: PuenteVoz rellena y envía la inscripción en un portal de pruebas; "
                        "real: en el portal del Ayuntamiento (envía de verdad tras el «sí» final).")
    p.add_argument("--sin-qwen-dictado", action="store_true", help="Usa solo reglas al extraer datos dictados.")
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
    if args.guardar_audio and args.modo_privado:
        p.error("--guardar-audio no se permite en modo privado.")
    usa_mlx = args.stt == "turbo-mlx"
    haces = args.haces if args.haces is not None else (1 if usa_mlx else 5)
    dispositivo_stt = "cpu" if args.stt_cpu else args.dispositivo
    if usa_mlx and (haces != 1 or dispositivo_stt != "auto"):
        p.error("turbo-mlx requiere --dispositivo auto y --haces 1.")

    import uvicorn

    if args.modo_privado:
        from .privacidad import configurar_logs_privados, desactivar_volcados_memoria
        configurar_logs_privados()
        desactivar_volcados_memoria()
        # TEMPORAL: la búsqueda web externa sigue activa en modo privado.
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
    estado_interprete, estado_dictado = cargar_qwen(
        gestor, args.interprete, args.dispositivo, dictado=not args.sin_qwen_dictado,
    )
    print(f"Intérprete LLM: {estado_interprete}", flush=True)
    print(f"Extracción de datos: {estado_dictado}", flush=True)
    if args.cines_abc:
        from resolver_pagina.cines_abc import CarteleraABC
        gestor.cines = CarteleraABC()
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
        logging.getLogger("orquestador.cine").setLevel(logging.INFO)  # pasos sin datos personales
        print("Cines ABC: cartelera y sesiones en vivo; la persona elige butacas y paga en la web del cine.", flush=True)
    if args.museos_real and args.clon_museos:
        p.error("--museos-real y --clon-museos no se pueden usar a la vez.")
    print(f"Inscripción desde el servidor: "
          f"{cargar_inscripcion(gestor, args.inscripcion, args.clon_museos, args.museos_real)}", flush=True)
    if args.clon_museos and getattr(gestor.portal, "compra_entradas", False):
        print(f"Compra de entradas: contra el clon de museos en {args.clon_museos} (nunca la web real).", flush=True)
    if args.museos_real:  # los pasos de la compra (sin datos personales) van al registro del servidor
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
        logging.getLogger("resolver_pagina.entradas").setLevel(logging.INFO)
    if args.museos_real and getattr(gestor.portal, "compra_entradas", False):
        print("ATENCIÓN: compra de entradas en la WEB REAL de museos (museosvalencia.omesa.es). Al elegir una hora "
              "se apartan plazas de verdad y el «sí» final compra de verdad. Solo con los datos de la persona que "
              "va a ir.", flush=True)
    if usa_mlx:
        print("Cargando Whisper Turbo en Metal. Si es el primer arranque, se descargarán los pesos.", flush=True)
    stt = STT(args.stt, dispositivo_stt,
              prompt=prompt_con_catalogo(args.stt_prompt, args.catalogo) if args.stt_prompt else None,
              beam_size=haces)
    carpeta_audio = None
    if args.guardar_audio:
        from datetime import datetime
        carpeta_audio = Path("data/audio_pruebas") / f"{datetime.now():%Y-%m-%d_%H%M%S}"
        print(f"Guardando el audio de cada turno en {carpeta_audio} (modo pruebas).", flush=True)
    transcriptor = transcriptor_de_stt(stt, leer_audio, medir=args.medir_stt, guardar=carpeta_audio)
    if args.depurar or args.medir_stt:
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    if args.medir_stt:
        logging.getLogger("api.audio").setLevel(logging.INFO)
    if args.depurar:
        from .depuracion import ClasificadorRegistrado, transcriptor_registrado
        logging.getLogger("api.depuracion").setLevel(logging.INFO)
        gestor.clasificador = ClasificadorRegistrado(gestor.clasificador)
        transcriptor = transcriptor_registrado(transcriptor)
    token = None if args.sin_token else (os.environ.get("PUENTEVOZ_TOKEN") or secrets.token_urlsafe(16))
    sintetizador = sintetizador_lento = None
    if not args.sin_voz:
        tts = TTS("piper")  # voz local, sin enviar texto a servicios externos
        sintetizador = tts.sintetizar_wav
        sintetizador_lento = partial(sintetizador, despacio=True)
    extra = {}
    if args.modo_privado:
        from .privacidad import TTL_SESION_PRIVADA
        extra = {"ttl": TTL_SESION_PRIVADA, "modo_privado": True}
    if args.redes_permitidas:
        extra["redes_permitidas"] = args.redes_permitidas.split(",")
    if args.clon_museos and getattr(gestor.portal, "compra_entradas", False):
        extra["clon_museos"] = args.clon_museos  # la tablet abre la pasarela y el PDF a través del servidor
    app = crear_app(transcriptor, gestor, token=token, sintetizador=sintetizador,
                    sintetizador_lento=sintetizador_lento, **extra)

    esquema = "https" if args.ssl_certfile else "http"
    host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    url = f"{esquema}://{host}:{args.port}"
    print(f"\nSTT: {stt.nombre} ({stt.dispositivo})", flush=True)
    print(mensaje_listo(url, args.url_movil, args.ip_movil, token), flush=True)
    print("Modo privado: ACTIVADO (sin logs de usuario ni caché; la búsqueda web sigue activa, temporal)." if args.modo_privado
          else "Modo privado: desactivado (modo de pruebas). Actívalo con PUENTEVOZ_MODO_PRIVADO=1 en .env.",
          flush=True)
    opciones_log = {"log_config": None} if args.modo_privado else {}
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile, **opciones_log)


if __name__ == "__main__":
    main()
