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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--checkpoint-beto", required=True, type=Path)
    p.add_argument("--resumen-benchmark", required=True, type=Path)
    p.add_argument("--catalogo", type=Path, default=Path("datasets/actividades/catalogo_cmapm.json"))
    p.add_argument("--stt", default="small", help="tiny, base, small, turbo, turbo-mlx, wav2vec2 o auto (Turbo con CUDA, Base con CPU)")
    p.add_argument("--stt-prompt", default=PROMPT_STT,
                   help="Vocabulario esperado para Whisper (cadena vacía = sin prompt).")
    p.add_argument("--haces", type=int, help="Haces de la búsqueda de Whisper (5 por defecto, 1 para turbo-mlx).")
    p.add_argument("--medir-stt", action="store_true", help="Registra la duración del STT en cada turno.")
    p.add_argument("--depurar", action="store_true",
                   help="Registra transcripciones y predicciones de BETO (contiene lo que dice el usuario).")
    p.add_argument("--dispositivo", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--modelo-e5-local", type=Path)
    p.add_argument("--sin-web", action="store_true", help="Solo catálogo municipal, sin búsqueda en internet.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--ssl-certfile", type=Path)
    p.add_argument("--ssl-keyfile", type=Path)
    p.add_argument("--sin-voz", action="store_true", help="No sintetiza las respuestas (no carga Piper).")
    p.add_argument("--sin-token", action="store_true", help="Desactiva la autenticación (solo en local).")
    args = p.parse_args()
    if bool(args.ssl_certfile) != bool(args.ssl_keyfile):
        p.error("--ssl-certfile y --ssl-keyfile van juntos.")
    if args.sin_token and args.host not in ("127.0.0.1", "localhost"):
        p.error("--sin-token solo se permite escuchando en 127.0.0.1.")
    usa_mlx = args.stt == "turbo-mlx"
    haces = args.haces if args.haces is not None else (1 if usa_mlx else 5)
    if usa_mlx and (haces != 1 or args.dispositivo != "auto"):
        p.error("turbo-mlx requiere --dispositivo auto y --haces 1.")

    import uvicorn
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
        "cuda" if args.dispositivo == "cuda" else "cpu", modelo_e5_local=ruta_e5, web=not args.sin_web)
    if usa_mlx:
        print("Cargando Whisper Turbo en Metal. Si es el primer arranque, se descargarán los pesos.", flush=True)
    stt = STT(args.stt, args.dispositivo, prompt=args.stt_prompt or None, beam_size=haces)
    transcriptor = transcriptor_de_stt(stt, leer_audio, medir=args.medir_stt)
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
    app = crear_app(transcriptor, gestor, token=token, sintetizador=sintetizador,
                    sintetizador_lento=sintetizador_lento)

    esquema = "https" if args.ssl_certfile else "http"
    host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    url = f"{esquema}://{host}:{args.port}"
    print(f"\nSTT: {stt.nombre} ({stt.dispositivo})\n"
          f"PuenteVoz listo. Abre en el móvil: {PRESENTACION.format(url=url, token=token) if token else url}\n"
          "(en el móvil sustituye 'localhost' por la IP del portátil o la URL del túnel)\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile)


if __name__ == "__main__":
    main()
