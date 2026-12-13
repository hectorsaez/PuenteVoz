"""Pruebas funcionales sin descargar pesos ni acceder a grabaciones reales."""

import io
import json
import sys
import tempfile
import types
import unittest
import wave
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

import modelos_voz as mv
import stt_benchmark as stt
import tts_benchmark as tts
from voz_comun import acierto_criticos,distancia,errores_texto,ruido_snr


BASE=Path(__file__).parent
BANCO=json.loads((BASE/"banco_voz.json").read_text())


def onda():
    return (.1*np.sin(np.arange(16000)*.05)).astype(np.float32)


class WhisperDoble:
    def __init__(self,*args):
        self.parametros_mib=1
        self.n=0
    def transcribir(self,x):
        self.n+=1
        return "hola" if np.any(x) else ""


class PromptYHaces(unittest.TestCase):
    def test_eco_del_prompt(self):
        prompt="Conversación sobre inscripciones: maratón de Valencia, concierto, taller."
        self.assertTrue(mv.es_eco_del_prompt("Conversación sobre inscripciones: maratón de Valencia.",prompt))
        self.assertFalse(mv.es_eco_del_prompt("Quiero apuntarme al maratón de Valencia.",prompt))
        self.assertFalse(mv.es_eco_del_prompt("Maratón.",prompt))   # corto: no se descarta
        self.assertFalse(mv.es_eco_del_prompt("Conversación sobre inscripciones",None))

    def test_otro_idioma(self):
        for texto in ("Það er gott.", "Привет, как дела?", "Æble og pære."):
            self.assertTrue(mv.es_otro_idioma(texto), texto)
        for texto in ("Sí, me interesa.", "Vull anar a la plaça de l'Eixample.", "Benimàmet, 46015", "¿Qué tal?"):
            self.assertFalse(mv.es_otro_idioma(texto), texto)

    def test_repeticion(self):
        self.assertTrue(mv.es_repeticion("Taller de cocina, taller de cocina, taller de cocina,"))
        self.assertFalse(mv.es_repeticion("Sí, sí, sí."))
        self.assertFalse(mv.es_repeticion("Quiero cocina, por favor. Cocina."))

    def test_texto_whisper_descarta_alucinaciones(self):
        for texto in ("Það er gott.", "Taller de cocina, taller de cocina, taller de cocina"):
            self.assertEqual(mv.texto_whisper({"text": texto, "segments": []}, None), "")
        self.assertEqual(mv.texto_whisper({"text": " Sí, sí, sí. ", "segments": []}, None), "Sí, sí, sí.")

    def test_stt_pasa_prompt_y_haces_a_whisper(self):
        with patch.object(mv,"Whisper",WhisperDoble),patch.object(mv,"dispositivo_solicitado",return_value="cpu"):
            m=mv.STT("small","cpu",prompt="vocabulario",beam_size=5)
            self.assertEqual((m.modelo.prompt,m.modelo.beam_size),("vocabulario",5))
            self.assertEqual(mv.STT("small","cpu").modelo.beam_size,1)
            with self.assertRaises(ValueError):
                mv.STT("small","cpu",beam_size=0)

    def test_stt_auto_elige_turbo_en_cuda_y_base_en_cpu(self):
        torch = types.ModuleType("torch")
        torch.cuda = types.SimpleNamespace(is_available=Mock())
        with patch.dict(sys.modules, {"torch": torch}), patch.object(mv, "Whisper", side_effect=WhisperDoble) as whisper:
            for cuda, pedido, esperado in ((True, "auto", ("turbo", "cuda")),
                                          (False, "auto", ("base", "cpu")),
                                          (True, "cpu", ("base", "cpu")),
                                          (True, "cuda", ("turbo", "cuda"))):
                with self.subTest(cuda=cuda, pedido=pedido):
                    torch.cuda.is_available.return_value = cuda
                    stt = mv.STT("auto", pedido)
                    self.assertEqual((stt.nombre, stt.dispositivo), esperado)
                    whisper.assert_called_with(*esperado)

    def test_turbo_mlx_calienta_gpu_y_aplica_prompt_y_filtro(self):
        prompt = "Conversación sobre inscripciones en Faitanar."
        mlx = types.ModuleType("mlx")
        mlx.core = types.ModuleType("mlx.core")
        mlx.core.gpu = object()
        mlx.core.stream = Mock(side_effect=lambda dispositivo: nullcontext())
        mlx.core.metal = types.SimpleNamespace(is_available=lambda: True)
        whisper = types.ModuleType("mlx_whisper")
        whisper.transcribe = Mock(side_effect=[
            {"text": ""},
            {"text": "En Faitanar."},
            {"text": prompt},
            {"text": "Ruido", "segments": [{"no_speech_prob": .9, "avg_logprob": -2}]},
        ])
        with patch.dict(sys.modules, {"mlx": mlx, "mlx.core": mlx.core, "mlx_whisper": whisper}), \
             patch.object(mv.platform, "system", return_value="Darwin"), \
             patch.object(mv.platform, "machine", return_value="arm64"):
            modelo = mv.STT("turbo-mlx", prompt=prompt)
            self.assertEqual(modelo.dispositivo, "metal")
            self.assertEqual(modelo.transcribir(onda()), "En Faitanar.")
            self.assertEqual(modelo.transcribir(onda()), "")
            self.assertEqual(modelo.transcribir(onda()), "")
            with self.assertRaises(ValueError):
                mv.STT("turbo-mlx", beam_size=5)

        arranque, primer_turno, *_ = whisper.transcribe.call_args_list
        np.testing.assert_array_equal(arranque.args[0], np.zeros(mv.SR))
        self.assertIsNone(arranque.kwargs["initial_prompt"])
        self.assertEqual(primer_turno.kwargs["initial_prompt"], prompt)
        self.assertEqual(primer_turno.kwargs["path_or_hf_repo"], mv.TURBO_MLX_REPO)
        self.assertEqual(primer_turno.kwargs["language"], "es")
        self.assertEqual(mlx.core.stream.call_args.args, (mlx.core.gpu,))


class Verificacion(unittest.TestCase):
    def test_audio_pcm_y_mono(self):
        x=np.column_stack([np.ones(8000,dtype=np.int16)*16384]*2)
        y=mv.audio_mono(x,8000)
        self.assertEqual(len(y),16000)
        self.assertAlmostEqual(float(np.median(y)),.5,places=2)
        with self.assertRaises(ValueError): mv.audio_mono(x,0)
        with self.assertRaises(ValueError): mv.audio_mono(np.array([np.nan]),16000)

    def test_wav_serializable(self):
        b=mv.audio_a_wav(onda(),16000)
        with wave.open(io.BytesIO(b),"rb") as w:
            self.assertEqual((w.getnchannels(),w.getframerate(),w.getsampwidth()),(1,16000,2))
        x,sr=mv.leer_audio(b)
        np.testing.assert_allclose(mv.audio_mono(x,sr),onda(),atol=5e-5)
        with self.assertRaises(ValueError): mv.audio_a_wav(np.zeros(10),16000)

    def test_api_stt(self):
        with patch.object(mv,"Whisper",WhisperDoble):
            m=mv.STT("small","cpu",max_segundos=2)
            self.assertEqual(m.transcribir(onda()),"hola")
            self.assertEqual(m.transcribir_archivo(mv.audio_a_wav(onda(),16000)),"hola")
            with self.assertRaises(ValueError): m.transcribir(np.ones(48000))
            self.assertEqual(m.modelo.n,2)

    def test_api_tts(self):
        with patch.object(mv,"cargar_piper",return_value=(object(),1)), patch.object(mv,"piper_sintetizar",return_value=(onda(),16000)):
            m=mv.TTS("piper","cpu")
            self.assertTrue(m.sintetizar_wav("Hola").startswith(b"RIFF"))
            with self.assertRaises(ValueError): m.sintetizar("")

    def test_piper_aumenta_la_duracion_cuando_se_pide_repetir_despacio(self):
        def voz_wav(texto, wav, **opciones):
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(np.full(160, 1000, dtype="<i2").tobytes())

        piper = types.ModuleType("piper")
        piper.SynthesisConfig = types.SimpleNamespace
        voz = types.SimpleNamespace(synthesize_wav=Mock(side_effect=voz_wav))
        with patch.dict(sys.modules, {"piper": piper}):
            mv.piper_sintetizar(voz, "Hola", despacio=True)
            mv.piper_sintetizar(voz, "Hola")
        lenta, normal = voz.synthesize_wav.call_args_list
        self.assertGreater(lenta.kwargs["syn_config"].length_scale, 1)
        self.assertEqual(normal.kwargs, {})

    def test_metricas(self):
        self.assertEqual(distancia(["a","b"],["a","c"]),1)
        self.assertEqual(acierto_criticos("prueba@example.invalid",[["prueba arroba example punto invalid"]]),(1,1))
        self.assertEqual(acierto_criticos("guardes",[["no guardes"]]),(0,1))
        self.assertTrue(errores_texto("", "hola")["alucinacion_sin_voz"])
        self.assertFalse(errores_texto("", "")["alucinacion_sin_voz"])

    def test_ruido_reproducible(self):
        a=onda(); b=ruido_snr(a,10,42)
        np.testing.assert_array_equal(b,ruido_snr(a,10,42))
        snr=10*np.log10(np.mean(a*a)/np.mean((b-a)**2))
        self.assertAlmostEqual(float(snr),10,places=2)

    def test_corpus_edades(self):
        rows=[
            {"age":"sixties","accent":"España","client_id":"a","sentence":"uno"},
            {"age":"seventies","accent":"España","client_id":"a","sentence":"dos"},
            {"age":"eighties","accent":"España","client_id":"b","sentence":"tres"},
            {"age":"thirties","accent":"España","client_id":"c","sentence":"cuatro"},
            {"age":"fifties","accent":"México","client_id":"d","sentence":"cinco"},
            {"age":"twenties","accent":"España","client_id":"e","sentence":"seis"},
            {"age":None,"accent":"España","client_id":"f","sentence":"siete"},
        ]
        for r in rows: r["audio"]={"array":onda(),"sampling_rate":16000}
        class DatasetDoble(list):
            def cast_column(self,*args): return self
            def shuffle(self,**kwargs): return self
        fake=types.ModuleType("datasets")
        fake.Audio=lambda **kwargs: object()
        fake.load_dataset=lambda *args,**kwargs: DatasetDoble(rows)
        with patch.dict(sys.modules,{"datasets":fake}):
            muestras,info=stt.corpus_edades("fixture",2,True,42,100,1)
        self.assertEqual(info["reales_por_grupo"],{"60+":2,"20-59":2})
        self.assertEqual(info["locutores_observados"],{"60+":2,"20-59":2})
        self.assertTrue(all("client_id" not in m for m in muestras))
        self.assertEqual(len(stt.condiciones_audio(muestras,True,10,42)),10)

    def test_resultado_escucha_solo_bloques_completos(self):
        clave=[{"codigo":"A","modelo":"piper","id":"T01"},
               {"codigo":"B","modelo":"kokoro","id":"T01"}]
        rows=[
            {"evaluador_id":"fixture1","grupo_edad":"60+","codigo":c,"claridad":4,
             "naturalidad":3,"ritmo":5,"comprension":1} for c in ("A","B")]
        rows.append({"evaluador_id":"fixture2","grupo_edad":"20-59","codigo":"A",
                     "claridad":4,"naturalidad":3,"ritmo":5,"comprension":0})
        with tempfile.TemporaryDirectory() as tmp:
            ruta=Path(tmp)/"test.csv"
            pd.DataFrame(rows).to_csv(ruta,index=False)
            _,r=tts.evaluar_valoraciones(ruta,clave)
            self.assertEqual(len(r),2)
            self.assertEqual(set(r["grupo_edad"]),{"60+"})
            pd.DataFrame(rows[-1:]).to_csv(ruta,index=False)
            _,r=tts.evaluar_valoraciones(ruta,clave)
            self.assertTrue(r.empty)

    def test_banco_voz(self):
        self.assertEqual(len(BANCO["stt"]),24)
        self.assertEqual(len(BANCO["tts"]),18)
        self.assertEqual(len({x["intencion"] for x in BANCO["stt"]}),13)


if __name__=="__main__":
    unittest.main(verbosity=2)
