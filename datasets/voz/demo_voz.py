"""Prueba manual de los adaptadores de voz, sin arrancar el orquestador."""

import argparse
from pathlib import Path

from modelos_voz import MODELOS_STT, MODELOS_TTS, STT, TTS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="modo",required=True)
    stt=sub.add_parser("stt",help="Transcribir un audio de prueba.")
    stt.add_argument("--modelo",choices=MODELOS_STT,default="small")
    stt.add_argument("--audio",type=Path,required=True)
    stt.add_argument("--dispositivo",choices=["auto","cpu","cuda"],default="auto")
    tts=sub.add_parser("tts",help="Generar un WAV con una respuesta de prueba.")
    tts.add_argument("--modelo",choices=MODELOS_TTS,default="piper")
    tts.add_argument("--texto",required=True)
    tts.add_argument("--salida",type=Path,required=True)
    tts.add_argument("--voz-kokoro",choices=["em_alex","ef_dora","em_santa"],default="em_alex")
    tts.add_argument("--dispositivo",choices=["auto","cpu","cuda"],default="auto")
    a=p.parse_args()
    if a.modo=="stt":
        if not a.audio.is_file(): p.error("El archivo de audio no existe.")
        modelo=STT(a.modelo,a.dispositivo)
        print(modelo.transcribir_archivo(a.audio))
    else:
        if a.salida.suffix.lower()!=".wav": p.error("La salida debe tener extensión .wav.")
        if a.salida.exists(): p.error("El archivo de salida ya existe; elige otro.")
        modelo=TTS(a.modelo,a.dispositivo,a.voz_kokoro)
        audio=modelo.sintetizar_wav(a.texto)
        a.salida.parent.mkdir(parents=True,exist_ok=True)
        a.salida.write_bytes(audio)
        print("WAV generado:",a.salida)


if __name__=="__main__":
    main()
