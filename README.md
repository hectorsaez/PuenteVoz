# PuenteVoz

Asistente de voz para ayudar a personas mayores a encontrar actividades e
iniciar su inscripción. Proyecto de Samsung Innovation Campus.

## Probar por voz

Desde la raíz del repositorio, con Python 3.12, `uv` y los
[artefactos de BETO y E5-small instalados](docs/artefactos_colab.md):

```bash
bash scripts/servidor_pruebas_voz.sh
```

Abre [PuenteVoz en localhost:8765](http://localhost:8765). El lanzador usa el
catálogo municipal de València y muestra las respuestas en pantalla. Elige
Whisper Turbo con MLX en Apple Silicon, Whisper Turbo con CUDA cuando PyTorch
detecta una GPU compatible y Whisper Base en CPU. Para escuchar las respuestas,
ejecuta `bash scripts/servidor_pruebas_voz.sh --con-voz` con Piper.

La [guía del servidor](services/api/README.md) explica cómo usar la app Android,
activar la búsqueda web y probar la extensión municipal.

## Flujo del prototipo

1. Whisper transcribe la petición. BETO identifica la intención y el orquestador
   conserva el contexto entre turnos.
2. E5-small interpreta la categoría desde la primera petición. El recomendador
   consulta primero el catálogo municipal y comprueba el barrio o distrito, el
   horario y el plazo de inscripción. Si la búsqueda web está habilitada,
   Tavily y Claude ayudan a localizar páginas cuando el catálogo no cubre la petición.
3. La persona puede cambiar preferencias sin perder la actividad, o preguntar
   por la dirección, el horario, el precio y las plazas. Con Piper, PuenteVoz lee
   propuestas más breves y puede repetirlas más despacio si se lo piden.
4. Tras una confirmación explícita, PuenteVoz puede mostrar el portal y ayudar a
   preparar los datos en la sesión. La inscripción se completa en el portal oficial.

## Estado

El prototipo por voz está integrado en `services/api`. Los módulos y notebooks
de experimentación están disponibles para reproducir los resultados.

| Pieza | Estado |
|---|---|
| `services/intent/src/clasificador_intenciones/` | Módulo del clasificador (TF-IDF + regresión logística) entrenado con datos de ejemplo |
| `notebooks/regresionlineal.ipynb` | Demo del clasificador |
| `services/intent/src/resolver_pagina/` | Módulo `resolver_pagina` |
| `services/intent/src/interprete/` | `interpretar(texto)`: une el clasificador con `resolver_pagina` |
| `notebooks/resolver_pagina.ipynb` | Demo del módulo (necesita claves) |
| `services/orchestrator/src/orquestador/` | Gestor de diálogo con BETO (13 intenciones), interpretación semántica y memoria de sesión |
| `services/intent/src/recomendar.py` | Recomendador E5-small y referencia TF-IDF |
| `services/intent/src/extractor.py` | Reglas de extracción contextual. El dictado puede usar NuExtract3 ajustado como respaldo en CUDA. |
| `services/asr/src/asr/` y `services/tts/src/tts/` | Interfaces STT y TTS con adaptadores compartidos en `shared/modelos_voz.py` |
| `datasets/` | Bancos de evaluación sintéticos, catálogo municipal y scripts de reproducibilidad |
| `notebooks/PuenteVoz_benchmark_*.ipynb` | Seis notebooks de experimentación |

Las pruebas del diálogo incluyen ejecuciones con pesos reales de BETO y E5-small.
Consulta la [guía de modelos integrados](docs/modelos.md) y los
[resultados de las pruebas de diálogo](docs/evaluacion-dialogo-usuarios.md).

## Módulos iniciales

`interpretar(texto)` conserva la interfaz del primer clasificador de intenciones
y del buscador web. El prototipo por voz usa el orquestador conversacional.

### Intenciones del clasificador inicial

- `signup`: quiere inscribirse en un evento.
- `recommend`: pide recomendaciones o planes.
- `otro`: cualquier otra cosa.

```python
from clasificador_intenciones import ClasificadorIntenciones
clf = ClasificadorIntenciones().entrenar()   # con los ejemplos incluidos
clf.clasificar("quiero apuntarme a la charla")   # Prediccion(intencion='signup', confianza=0.78)
```

Si la confianza queda por debajo del umbral (0.5) devuelve `otro`. `guardar(ruta)` y
`cargar(ruta)` persisten el modelo (por ejemplo en `models/`); `cargar` usa pickle, así
que solo debe leer ficheros propios. Los datos son ejemplos escritos a mano (95 frases):
hay que sustituirlos por transcripciones reales del ASR antes de fiarse de las métricas.

### interprete

Punto de entrada del servicio de intención: clasifica la frase y, solo si es `signup`,
llama a `resolver_pagina`.

```python
from interprete import interpretar
interpretar("inscribeme en el maraton de valencia", ciudad_por_defecto=None)
# {"intencion": "signup", "confianza": 0.55, "pagina": {"accion": "enviar", "url": "...", ...}}
```

- `signup`: añade `pagina`, el dict de `resolver_pagina` (con su propia `accion` y `confianza`).
- `recommend` y `otro`: devuelven `intencion` y `confianza`.
- Los errores de `resolver_pagina` (claves, red, API) no se capturan: decide el llamador.

Prueba rápida con las claves del `.env`, desde la raíz:

```bash
PYTHONPATH=services/intent/src uv run python -m interprete "quiero apuntarme al maraton de valencia"
```

### resolver_pagina

```python
from resolver_pagina import resolver_pagina
resolver_pagina("inscribeme en el maraton de valencia")
```

Flujo: extraer entidad y tipo (Haiku) → buscar (Tavily) → filtrar → elegir (Haiku, con
los dominios oficiales marcados) → verificar la página → comprobar el plazo (Haiku) →
decidir → seguir enlaces hasta el formulario.

Devuelve una `accion`:

- `enviar`: confianza alta y página verificada; se entrega la URL.
- `confirmar`: confianza media o página no verificada; hay que confirmar con el usuario.
- `plazo_cerrado`: la página indica que el plazo ya terminó; incluye `plazo` con la fecha.
- `no_encontrado`: no hay resultado fiable.

Si encuentra el formulario de inscripción desde la página elegida, lo añade en
`url_inscripcion` (sin cambiar la `accion`).

Los umbrales (0.8 y 0.5) son provisionales y deben ajustarse con casos reales.

| Módulo | Contenido |
|---|---|
| `esquemas.py` | `Entidad`, `Eleccion`, `Plazo` |
| `clientes.py` | Clientes de Anthropic y Tavily (se crean al usarlos) y la llamada JSON al LLM |
| `web.py` | Búsqueda, dominios oficiales, descarga de páginas (con respaldo a Tavily), enlaces y frases de plazo |
| `resolver.py` | Pasos con LLM, `decidir` y `resolver_pagina` |

## Estructura

```
configs/        configuración
data/           datos (no se versionan)
datasets/       benchmarks y catálogo público/sintético reproducible
docker/         imágenes
models/         modelos entrenados (no se versionan)
notebooks/      prototipos y experimentos
services/       asr · intent (clasificador_intenciones, resolver_pagina) · orchestrator · tts
shared/         adaptadores comunes de voz
docs/           documentación de integración de modelos
tests/          tests de integración
```

## Puesta en marcha

Requisitos: Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

### Claves de API

Las claves van en un fichero `.env` en la raíz. Está en `.gitignore`: no se
sube al repositorio y no debe compartirse ni pegarse en otros ficheros.

| Variable | Uso |
|---|---|
| `ANTHROPIC_API_KEY` | Extracción, elección y plazo en `resolver_pagina` (Claude) |
| `TAVILY_API_KEY` | Búsqueda web y lectura de páginas |

Si una clave se expone, revócala y genera una nueva.

### Tests

```bash
uv run pytest
```

Son offline: no necesitan red ni claves. Cubren el clasificador inicial,
`resolver_pagina`, `interprete`, el orquestador y voz con dobles de modelos.

### Notebooks

```bash
uv run jupyter lab
```

## Siguientes pasos

- Validar por voz con personas mayores la comprensión de las respuestas y la
  recuperación cuando hay dudas.
- Validar con voz real el dictado híbrido de reglas contextuales y NuExtract3 ajustado.
