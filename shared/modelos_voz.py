"""Adaptadores locales de STT/TTS reutilizables en el servidor de PuenteVoz.

Los pesos se cargan una vez por instancia. La inferencia no utiliza APIs
externas. La primera carga puede descargar pesos públicos; no envía texto
ni grabaciones a servicios de inferencia.
"""

import io
import os
import math
import platform
import re
import wave
from pathlib import Path
from threading import Lock

import numpy as np
from scipy.signal import resample_poly

SR = 16000
PIPER_REPO = "rhasspy/piper-voices"
PIPER_VOZ = "es_ES-davefx-medium"
PIPER_RUTA = "es/es_ES/davefx/medium/" + PIPER_VOZ + ".onnx"
WAV2VEC_REPO = "jonatasgrosman/wav2vec2-large-xlsr-53-spanish"
KOKORO_REPO = "hexgrad/Kokoro-82M"
MMS_REPO = "facebook/mms-tts-spa"
TURBO_MLX_REPO = "mlx-community/whisper-large-v3-turbo-q4"
MODELOS_WHISPER = ("tiny", "base", "small", "turbo")
MODELOS_STT = (*MODELOS_WHISPER, "wav2vec2", "turbo-mlx", "auto")
MODELOS_TTS = ("piper", "kokoro", "mms")


def audio_mono(x, origen, destino=SR):
    """Convierte una señal de entrada (frames[, canales]) a mono float32."""
    if not isinstance(origen, (int, np.integer)) or not isinstance(destino, (int, np.integer)):
        raise ValueError("Frecuencia de muestreo no entera.")
    if origen <= 0 or destino <= 0:
        raise ValueError("Frecuencia de muestreo inválida.")
    r = np.asarray(x)
    if np.issubdtype(r.dtype, np.integer):
        info = np.iinfo(r.dtype)
        if info.min == 0:
            x = (r.astype(np.float32) - (info.max + 1) / 2) / ((info.max + 1) / 2)
        else:
            x = r.astype(np.float32) / max(abs(info.min), info.max)
    else:
        x = r.astype(np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("Audio vacío, no finito o con forma inválida.")
    if origen != destino:
        div = math.gcd(int(origen), int(destino))
        x = resample_poly(x, int(destino)//div, int(origen)//div).astype(np.float32)
    return x


def leer_audio(origen):
    """Lee archivo o bytes de audio. soundfile cubre WAV/FLAC/MP3 modernos."""
    entrada = io.BytesIO(origen) if isinstance(origen, (bytes, bytearray)) else origen
    try:
        import soundfile as sf
        x, frecuencia = sf.read(entrada, dtype="float32")
        return x, int(frecuencia)
    except ImportError:
        from scipy.io import wavfile
        frecuencia, x = wavfile.read(entrada)
        return x, int(frecuencia)


def audio_a_wav(x, sr, pico_objetivo=None):
    """Devuelve audio PCM16 WAV sin persistir el texto ni el audio."""
    x, medidas = validar_audio(x, sr)
    pico = medidas["pico"]
    escala = min(1., 1./pico) if pico_objetivo is None else float(pico_objetivo)/max(pico,1e-8)
    pcm = np.round(np.clip(x*escala,-1,1)*32767).astype("<i2")
    buffer=io.BytesIO()
    with wave.open(buffer,"wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())
    return buffer.getvalue()


def dispositivo_solicitado(modo="auto"):
    if modo not in {"auto","cpu","cuda"}:
        raise ValueError("Dispositivo debe ser auto, cpu o cuda.")
    if modo=="cpu":
        return "cpu"
    import torch
    if modo=="cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA solicitada, pero no disponible.")
    return "cuda" if torch.cuda.is_available() else "cpu"


def es_eco_del_prompt(texto,prompt):
    """Whisper, con prompt inicial, a veces «transcribe» el propio prompt ante silencio o ruido.

    Puede repetir cualquier trozo (el principio o el final), no solo el comienzo.
    """
    t=re.sub(r"[\s.,;:¡!¿?]+"," ",texto.casefold()).strip()
    p=re.sub(r"[\s.,;:¡!¿?]+"," ",(prompt or "").casefold()).strip()
    return bool(prompt) and len(t)>=20 and t in p


# Letras del castellano y del valenciano. Whisper (sobre todo large-v3/turbo) a veces se sale del
# idioma aunque se le fije el español: «Sí, me interesa» → «Þín myndir í það».
LETRAS_ESPERADAS = frozenset("abcdefghijklmnopqrstuvwxyzáéíóúüñàèòïç")


def es_otro_idioma(texto):
    """True si la transcripción tiene letras ajenas al castellano y al valenciano (þ, ð, æ, cirílico…)."""
    return any(c.isalpha() and c not in LETRAS_ESPERADAS for c in texto.casefold())


def es_repeticion(texto, veces=3):
    """Bucle de Whisper: el mismo trozo de varias palabras repetido («Pintura al óleo, Pintura al óleo, …»).

    Un «sí, sí, sí» no cuenta: solo trozos de dos palabras o más.
    """
    trozos = [t for t in (re.sub(r"\s+", " ", x).strip() for x in re.split(r"[.,;:¡!¿?]+", texto.casefold())) if t]
    return any(len(t.split()) >= 2 and trozos.count(t) >= veces for t in set(trozos))


def texto_whisper(resultado, prompt):
    segmentos = resultado.get("segments") or []
    if segmentos and all(s.get("no_speech_prob", 0) > .6 and s.get("avg_logprob", 0) < -1
                         for s in segmentos):
        return ""
    texto = resultado["text"].strip()
    # Mejor «no te he oído» que buscar con una frase inventada.
    if es_eco_del_prompt(texto, prompt) or es_otro_idioma(texto) or es_repeticion(texto):
        return ""
    return texto


class Whisper:
    ultimo_crudo=""
    prompt=None      # vocabulario esperado; sesga la transcripción hacia esos términos
    beam_size=1      # 1 = voraz (el de los benchmarks); mayor = más preciso y algo más lento

    def __init__(self,nombre,dispositivo):
        if nombre not in MODELOS_WHISPER:
            raise ValueError("Variante Whisper no admitida.")
        import whisper
        cuda=dispositivo=="cuda"
        # En GPU se carga en CPU y se pasa a fp16 antes de subirlo: whisper lo sube en fp32
        # (turbo ocuparía ~3,2 GB y no cabe en una GPU de 4 GB). Las LayerNorm deben seguir en fp32.
        # PUENTEVOZ_MODELOS_WHISPER permite guardar los pesos dentro del proyecto (por defecto, ~/.cache/whisper).
        self.modelo=whisper.load_model(nombre,device="cpu" if cuda else dispositivo,
                                       download_root=os.environ.get("PUENTEVOZ_MODELOS_WHISPER"))
        self.dispositivo=dispositivo
        self.parametros_mib=sum(p.numel()*p.element_size() for p in self.modelo.parameters())/2**20
        if cuda:
            self.modelo.half()
            for m in self.modelo.modules():
                if isinstance(m,whisper.model.LayerNorm): m.float()
            self.modelo.to(dispositivo)

    def transcribir(self,x):
        r=self.modelo.transcribe(x,language="es",task="transcribe",fp16=self.dispositivo=="cuda",
                                 temperature=0,beam_size=self.beam_size,condition_on_previous_text=False,
                                 initial_prompt=self.prompt,verbose=None)
        self.ultimo_crudo=r["text"].strip()  # antes de los filtros; solo para el guardado de pruebas
        return texto_whisper(r, self.prompt)


class WhisperMLX:
    dispositivo = "metal"
    parametros_mib = None

    def __init__(self, prompt):
        if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
            raise ValueError("turbo-mlx requiere macOS con Apple Silicon.")
        try:
            import mlx.core as mx
            from mlx_whisper import transcribe
        except ImportError as error:
            raise RuntimeError("Instala mlx-whisper para usar turbo-mlx.") from error
        if not mx.metal.is_available():
            raise RuntimeError("turbo-mlx requiere acceso a la GPU mediante Metal.")

        self.mx = mx
        self.transcribe = transcribe
        self.prompt = prompt
        self.cerrojo = Lock()
        # Carga los pesos en la caché del motor al arrancar, antes del primer turno.
        self._transcribir(np.zeros(SR, dtype=np.float32), None)

    def _transcribir(self, audio, prompt):
        with self.cerrojo, self.mx.stream(self.mx.gpu):
            return self.transcribe(audio, path_or_hf_repo=TURBO_MLX_REPO,
                                   language="es", task="transcribe", temperature=0.0,
                                   condition_on_previous_text=False, initial_prompt=prompt, verbose=None)

    def transcribir(self, audio):
        return texto_whisper(self._transcribir(audio, self.prompt), self.prompt)


class Wav2Vec2:
    def __init__(self,dispositivo):
        import torch
        from transformers import AutoProcessor,AutoModelForCTC
        self.torch=torch; self.dispositivo=dispositivo
        self.p=AutoProcessor.from_pretrained(WAV2VEC_REPO,trust_remote_code=False)
        self.modelo=AutoModelForCTC.from_pretrained(WAV2VEC_REPO,trust_remote_code=False).to(dispositivo).eval()
        if dispositivo=="cuda": self.modelo.half()
        self.parametros_mib=sum(p.numel()*p.element_size() for p in self.modelo.parameters())/2**20

    def transcribir(self,x):
        t=self.p(x,sampling_rate=SR,return_tensors="pt").input_values.to(self.dispositivo)
        if self.dispositivo=="cuda": t=t.half()
        with self.torch.inference_mode():
            ids=self.modelo(t).logits.argmax(dim=-1).cpu()
        return self.p.batch_decode(ids)[0].strip()


class STT:
    """Interfaz para el servidor: audio → transcripción, sin acciones implícitas."""
    def __init__(self,nombre="small",dispositivo="auto",max_segundos=60,*,prompt=None,beam_size=1):
        if nombre not in MODELOS_STT: raise ValueError("Modelo STT no admitido.")
        if not isinstance(beam_size,int) or beam_size<1: raise ValueError("beam_size debe ser un entero positivo.")
        if max_segundos<=0: raise ValueError("Duración máxima inválida.")
        self.nombre=nombre
        self.max_segundos=max_segundos
        if nombre == "turbo-mlx":
            if dispositivo != "auto" or beam_size != 1:
                raise ValueError("turbo-mlx requiere dispositivo auto y un solo haz.")
            self.modelo = WhisperMLX(prompt)
            self.dispositivo = self.modelo.dispositivo
        else:
            self.dispositivo = dispositivo_solicitado(dispositivo)
            if nombre == "auto":
                self.nombre = "turbo" if self.dispositivo == "cuda" else "base"
            if nombre == "wav2vec2":
                self.modelo = Wav2Vec2(self.dispositivo)
            else:
                self.modelo = Whisper(self.nombre, self.dispositivo)
                self.modelo.prompt = prompt
                self.modelo.beam_size = beam_size
        self.parametros_mib=self.modelo.parametros_mib

    def transcribir(self,audio,frecuencia=SR):
        x=audio_mono(audio,frecuencia)
        if len(x)/SR>self.max_segundos:
            raise ValueError("Audio supera el límite de duración; segmentar antes de transcribir.")
        if np.max(np.abs(x)) < 1e-5:
            return ""
        return self.modelo.transcribir(x)

    def transcribir_archivo(self,origen):
        x,sr=leer_audio(origen)
        return self.transcribir(x,sr)


def cargar_piper(permitir_descarga=True):
    from huggingface_hub import hf_hub_download
    from piper import PiperVoice
    ruta=hf_hub_download(PIPER_REPO,filename=PIPER_RUTA,local_files_only=not permitir_descarga)
    cfg=hf_hub_download(PIPER_REPO,filename=PIPER_RUTA+".json",local_files_only=not permitir_descarga)
    return PiperVoice.load(ruta,config_path=cfg),Path(ruta).stat().st_size/2**20


def piper_sintetizar(voice, texto, *, despacio=False):
    # Con «¡Hola!» Piper sube mucho el tono (unos 235 Hz frente a 130 de una frase normal): suena chillón.
    # Se leen las exclamaciones como una pausa corta.
    texto = re.sub(r"!\s*(?=\S)", ", ", texto.replace("¡", "")).replace("!", ".")
    opciones = {}
    if despacio:
        from piper import SynthesisConfig
        opciones["syn_config"] = SynthesisConfig(length_scale=1.3)
    buffer=io.BytesIO()
    with wave.open(buffer,"wb") as w:
        voice.synthesize_wav(texto, w, **opciones)
    x,rate=leer_audio(buffer.getvalue())
    return audio_mono(x,rate,rate),rate


def validar_audio(x,sr):
    x=np.asarray(x,dtype=np.float32).reshape(-1)
    if not len(x) or sr<=0 or not np.isfinite(x).all():
        raise ValueError("Audio inválido")
    pico=float(np.max(np.abs(x)))
    rms=float(np.sqrt(np.mean(np.square(x,dtype=np.float64))))
    if rms<1e-5: raise ValueError("Audio prácticamente silencioso")
    return x,{"duracion_s":len(x)/sr,"pico":pico,"rms":rms,
              "fraccion_saturada":float(np.mean(np.abs(x)>=1))}


class TTS:
    """Interfaz para el servidor: texto → señal WAV; voces preentrenadas."""
    def __init__(self,nombre="piper",dispositivo="auto",voz_kokoro="em_alex"):
        if nombre not in MODELOS_TTS: raise ValueError("Modelo TTS no admitido.")
        self.nombre=nombre
        self.dispositivo="cpu" if nombre=="piper" else dispositivo_solicitado(dispositivo)
        self.parametros_mib=None
        self.modelo_mib=None
        if nombre=="piper":
            self.modelo,self.modelo_mib=cargar_piper()
        elif nombre=="kokoro":
            if voz_kokoro not in {"em_alex","ef_dora","em_santa"}:
                raise ValueError("Voz española Kokoro no admitida.")
            from kokoro import KPipeline
            self.modelo=KPipeline(lang_code="e",repo_id=KOKORO_REPO,device=self.dispositivo)
            self.voz=voz_kokoro
            red=getattr(self.modelo,"model",None)
            if red is not None and hasattr(red,"parameters"):
                self.parametros_mib=sum(p.numel()*p.element_size() for p in red.parameters())/2**20
        else:
            import torch
            from transformers import VitsModel,AutoTokenizer
            self.torch=torch
            self.tokenizador=AutoTokenizer.from_pretrained(MMS_REPO,trust_remote_code=False)
            self.modelo=VitsModel.from_pretrained(MMS_REPO,trust_remote_code=False).to(self.dispositivo).eval()
            self.parametros_mib=sum(p.numel()*p.element_size() for p in self.modelo.parameters())/2**20

    def sintetizar(self, texto, semilla=42, *, despacio=False):
        if not isinstance(texto,str) or not texto.strip():
            raise ValueError("El texto está vacío.")
        if self.nombre=="piper":
            return piper_sintetizar(self.modelo, texto, despacio=despacio)
        if despacio:
            raise ValueError("La voz pausada requiere Piper.")
        if self.nombre=="kokoro":
            import torch
            torch.manual_seed(semilla)
            partes=[]
            for r in self.modelo(texto,voice=self.voz,speed=1.0,split_pattern=r"\n+"):
                a=r.audio if hasattr(r,"audio") else r[2]
                if a is None: continue
                if hasattr(a,"detach"): a=a.detach().cpu().numpy()
                partes.append(np.asarray(a,dtype=np.float32).reshape(-1))
            if not partes: raise ValueError("Kokoro no produjo señal")
            return np.concatenate(partes),24000
        self.torch.manual_seed(semilla)
        inputs=self.tokenizador(texto,return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            out=self.modelo(**inputs).waveform
        return out.detach().cpu().numpy().reshape(-1).astype(np.float32),int(self.modelo.config.sampling_rate)

    def sintetizar_wav(self, texto, semilla=42, *, despacio=False):
        x,sr=self.sintetizar(texto, semilla, despacio=despacio)
        return audio_a_wav(x,sr)
