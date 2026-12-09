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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--checkpoint-beto", required=True, type=Path)
    p.add_argument("--resumen-benchmark", required=True, type=Path)
    p.add_argument("--catalogo", type=Path, default=Path("datasets/actividades/catalogo_cmapm.json"))
    p.add_argument("--stt", default="small", help="tiny, base, small, turbo o wav2vec2")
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
    stt = STT(args.stt, args.dispositivo)
    token = None if args.sin_token else (os.environ.get("PUENTEVOZ_TOKEN") or secrets.token_urlsafe(16))
    sintetizador = None
    if not args.sin_voz:
        tts = TTS("piper")  # voz local, sin enviar texto a servicios externos
        sintetizador = tts.sintetizar_wav
    app = crear_app(transcriptor_de_stt(stt, leer_audio), gestor, token=token, sintetizador=sintetizador)

    esquema = "https" if args.ssl_certfile else "http"
    host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    url = f"{esquema}://{host}:{args.port}"
    print(f"\nPuenteVoz listo. Abre en el móvil: {PRESENTACION.format(url=url, token=token) if token else url}\n"
          "(en el móvil sustituye 'localhost' por la IP del portátil o la URL del túnel)\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile)


if __name__ == "__main__":
    main()
