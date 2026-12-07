# PuenteVoz — reconocimiento y síntesis de voz

## Estado a 5 de diciembre de 2026

Están implementados los adaptadores reutilizables de STT y TTS, el banco
de frases, el benchmark de cada módulo y sus notebooks autocontenidos.
Se han verificado las funciones y los dos flujos completos con dobles
de prueba, sin ejecutar ni descargar pesos de voz ni inventar resultados
de reconocimiento o valoraciones de personas. El equipo ejecutará los
modelos en Colab y decidirá las configuraciones definitivas con sus
resultados. Todavía no se ha conectado este módulo al orquestador.

## STT: candidatos y evaluación

| Candidato | Parámetros aproximados | Papel |
|---|---:|---|
| Whisper Tiny | 39 M | Referencia mínima |
| Whisper Base | 74 M | Compromiso de tamaño |
| Whisper Small | 244 M | Candidato de mayor capacidad |
| Whisper Turbo | 809 M | Referencia de calidad y velocidad |
| Wav2Vec2 XLSR-53 ES | — | Alternativa CTC, opcional |

Whisper usa las variantes multilingües, idioma español y transcripción
(no traducción). Las cuatro variantes se ejecutan por defecto; Wav2Vec2
se habilita desde la configuración. Los modelos no reciben las
transcripciones esperadas como pistas. Whisper usa la implementación
PyTorch oficial; los resultados no representan automáticamente la
velocidad de faster-whisper ni la inferencia cuantizada.

### Pruebas sobre personas mayores

Se intenta obtener 30 clips de participantes de 60+ y 30 de 20–59 con
edad autodeclarada de Common Voice español (partición test). Por defecto
se filtran acentos de España, duración 1–18 s y un máximo de dos clips
por locutor cuando se conserva su identificador. Se excluyen edades
desconocidas, menores de 20 años y textos repetidos. Los identificadores
de locutor se utilizan exclusivamente para el muestreo y no se exportan.

- Fuente inicial: [Common Voice 17.0 español](https://huggingface.co/datasets/Thermostatic/CommonVoice-17.0-Spanish-Filtered).
- Alternativa: [Common Voice 23.0 de Bookbot](https://huggingface.co/datasets/bookbot/common_voice_23_0_es), cuya ficha conserva la edad y el acento, pero no el identificador de locutor.
- Corpus general opcional: [HiTZ, corpus compuesto español](https://huggingface.co/datasets/HiTZ/composite_corpus_es_v1.0), particiones test_oslr y test_parl.

La disponibilidad efectiva, revisión y cantidad de audios se comprueban
en la ejecución. Si la fuente inicial falla o falta uno de los grupos,
se intenta la alternativa sin mezclar corpus. En caso de muestra
insuficiente se muestran los conteos encontrados. Nunca se inventan
grabaciones ni se atribuye edad a audios sintéticos. Se puede desactivar
el filtro de España para explorar otras variedades del español. Las
comparaciones son descriptivas: los datos son leídos, el acento y edad
son autodeclarados y puede existir solapamiento con datos de entrenamiento.
No se garantiza una muestra representativa de la población mayor.

El banco incluye 24 peticiones del dominio y las 13 intenciones de
PuenteVoz, con nombres de centros, fechas, números, negaciones,
correcciones y permisos. Se sintetizan con una voz pública de Piper y
se evalúan por separado. Todo clip puede probarse limpio y con ruido
gaussiano reproducible a 10 dB; se añaden silencio y ruido sin habla.
El ruido artificial no reproduce por sí solo un entorno real.

Hay una plantilla CSV para grabaciones voluntarias de los guiones:
id_guion, archivo, grupo_edad (60+ o 20-59). La voz de una persona es
información personal: utilizar grabaciones públicas o consentimiento
explícito para el entorno de evaluación. Preferir el servidor local para
grabaciones privadas y no dictar datos personales reales.

Métricas: WER, CER, coincidencia exacta, conservación de términos
críticos, transcripciones espurias en silencio, latencia p50/p95,
RTF, RAM, VRAM y coste opcional. Se desglosan por fuente, edad y
condición. El checkpoint ajustado de BETO es opcional: permite medir las
intenciones correctas con texto de referencia frente a las predicciones
STT, sin sustituir el clasificador por BETO preentrenado.

## TTS: candidatos y evaluación

| Modelo/voz | Papel | Licencia/consideración |
|---|---|---|
| Piper es_ES-davefx-medium | Candidato ligero de español de España, CPU | Motor GPLv3; consultar ficha de voz (dataset CC0) |
| Kokoro 82M, em_alex | Alternativa compacta con voces en español, CPU/GPU | Pesos Apache 2.0 |
| MMS-TTS Spanish | Referencia neuronal independiente, CPU/GPU | CC-BY-NC-4.0; comparación de investigación |

No se clonan voces. Se prueban 18 respuestas propias de PuenteVoz,
dos repeticiones por candidato por defecto, con frases breves, confirmaciones,
negaciones, fechas, nombres y preguntas de autorización. Se conserva
una síntesis WAV por frase y modelo. Se mide audio válido, ritmo
estimado, latencia, RTF, memoria y coste; Piper usa CPU.

Un Whisper fijo y configurable actúa como proxy de inteligibilidad
mediante WER/CER y reconocimiento de términos críticos. Las síntesis
ausentes se penalizan. Los resultados del proxy no equivalen a MOS,
naturalidad ni comprensión humana.

### Escucha ciega de mayores

El notebook genera códigos anónimos de audio para seis frases
comparables por candidato, un orden aleatorio reproducible y una clave
separada para el facilitador. Los voluntarios escuchan sin ver el texto
ni el modelo, explican qué entendieron y valoran claridad, naturalidad
y ritmo entre 1 y 5. El facilitador registra comprensión correcta (0/1).
Se recomienda comenzar con 3–5 personas de 60+ y otro grupo de control,
como prueba exploratoria de usabilidad, no como muestra representativa.
Se pueden hacer pausas y terminar voluntariamente.

La plantilla solo incluye un identificador pseudónimo del evaluador,
grupo de edad, código de audio y puntuaciones. El sistema agrega primero
por persona y modelo, excluye comparaciones incompletas por frase y
separa los grupos 60+ y 20–59. No se crean puntuaciones si todavía no
hay valoraciones reales.

## Ejecutar los notebooks

- [PuenteVoz_benchmark_STT.ipynb](../../notebooks/PuenteVoz_benchmark_STT.ipynb)
- [PuenteVoz_benchmark_TTS.ipynb](../../notebooks/PuenteVoz_benchmark_TTS.ipynb)

Abrir cada uno en un runtime de Colab independiente con GPU y ejecutar
todas las celdas. La configuración por defecto selecciona los cuatro
Whisper y los tres TTS; se puede reducir el número de audios o de modelos
para una comprobación rápida. Las rutas opcionales se dejan vacías.
El notebook de TTS exporta la plantilla de valoraciones y los audios; si
se completan posteriormente, asignar la ruta del CSV y volver a ejecutar
la celda de valoraciones y la exportación usando la misma clave.

Se guardan CSV, PNG, JSON y ZIP validado. La última celda muestra un
resumen copiable sin depender de la descarga de Colab. Las inferencias
son locales al runtime; solo se descargan modelos y fuentes públicas.

## Integración futura en el servidor

El módulo `modelos_voz.py` no depende de Jupyter, Pandas ni Matplotlib.
STT acepta señal o archivo y devuelve texto. TTS acepta texto y devuelve
señal o bytes WAV PCM16. Cargar una instancia de cada modelo para
reutilizar los pesos; los nombres de los ejemplos son provisionales,
no una selección ya validada.

Ejecutar desde el directorio del proyecto:

```bash
PYTHONPATH=shared uv run --with-requirements datasets/voz/requirements_stt.txt python datasets/voz/demo_voz.py stt --modelo small --audio prueba.wav
PYTHONPATH=shared uv run --with-requirements datasets/voz/requirements_tts.txt python datasets/voz/demo_voz.py tts --modelo piper --texto "Buenos días" --salida respuesta.wav
```

Regeneración y verificaciones sin pesos:

```bash
python3 datasets/voz/generar_notebooks_voz.py
uv run pytest datasets/voz/test_voz.py
uv run --with torch python -B datasets/voz/verificar_notebooks.py
```

Los archivos de requisitos de STT y TTS sirven como referencia para
preparar entornos de inferencia. Instalar PyTorch adecuado al hardware;
para Kokoro se necesita espeak-ng. Whisper, Kokoro y MMS pueden usar GPU.
Piper se ejecuta en CPU para reducir presión sobre la memoria GPU.

## Documentación consultada

- [Whisper, repositorio oficial y tamaños](https://github.com/openai/whisper).
- [Wav2Vec2 español, ficha del modelo](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-spanish).
- [Piper, API Python](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md).
- [Piper, ficha davefx](https://huggingface.co/rhasspy/piper-voices/blob/main/es/es_ES/davefx/medium/MODEL_CARD).
- [Kokoro 82M, ficha y voces](https://huggingface.co/hexgrad/Kokoro-82M).
- [MMS-TTS español](https://huggingface.co/facebook/mms-tts-spa).

La decisión final requiere revisar las licencias concretas para un
eventual producto y medir latencia integrada con los demás componentes.
