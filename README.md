# PuenteVoz

Asistente de voz para eventos. Proyecto de Samsung Innovation Campus.

Convierte lo que dice el usuario en una acción: transcribe el audio, detecta la
intención y, si quiere apuntarse a un evento, busca en internet la página de
inscripción más adecuada.

## Flujo

```
audio → ASR (STT) → clasificador de intenciones → orquestador → TTS → audio
                          │
                          ├─ signup    → resolver_pagina (búsqueda web + LLM)
                          ├─ recommend → recomendación de eventos
                          └─ otro      → respuesta genérica
```

## Estado

Proyecto en fase de integración. El clasificador inicial de intenciones y
`resolver_pagina` siguen disponibles en `services/intent/src`; `interprete` los une.
Además, se han incorporado los modelos y experimentos del equipo para la
clasificación contextual, recomendación, extracción, voz y orquestación.

| Pieza | Estado |
|---|---|
| `services/intent/src/clasificador_intenciones/` | Módulo del clasificador (TF-IDF + regresión logística) entrenado con datos de ejemplo |
| `notebooks/regresionlineal.ipynb` | Demo del clasificador |
| `services/intent/src/resolver_pagina/` | Módulo `resolver_pagina` |
| `services/intent/src/interprete/` | `interpretar(texto)`: une el clasificador con `resolver_pagina` |
| `notebooks/resolver_pagina.ipynb` | Demo del módulo (necesita claves) |
| `services/orchestrator/src/orquestador/` | Gestor de diálogo con BETO (13 intenciones) y E5-small; requiere checkpoint y calibración |
| `services/intent/src/recomendar.py` | Recomendador E5-small y referencia TF-IDF |
| `services/intent/src/extractor.py` | Extractor contextual mediante reglas; benchmark de NuExtract3 aparte |
| `services/asr/src/asr/` y `services/tts/src/tts/` | Interfaces STT y TTS con adaptadores compartidos en `shared/modelos_voz.py` |
| `datasets/` | Bancos de evaluación sintéticos, catálogo municipal y scripts de reproducibilidad |
| `notebooks/PuenteVoz_benchmark_*.ipynb` | Seis notebooks de experimentación |

El flujo conversacional nuevo no sustituye todavía a `interpretar(texto)`.
Ya conecta BETO, extractor contextual, E5 y el localizador municipal tras una
aceptación explícita. Devuelve un portal localizado, no una inscripción
completada; no envía datos. La selección definitiva de voz, NuExtract3 como
servicio y las pruebas con pesos reales quedan pendientes. Consulte la
[guía de modelos integrados](docs/modelos.md) para ejecutar las pruebas,
preparar los pesos y conocer los resultados anteriores.

### Intenciones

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
- `recommend` y `otro`: solo `intencion` y `confianza` (la recomendación de eventos aún no existe).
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

- Validar BETO y E5 con el checkpoint ajustado y la calibración original; decidir el punto de entrada común con `interprete`.
- Sustituir los datos de ejemplo por transcripciones reales del ASR.
- Conectar el orquestador a voz, extracción contextual y al localizador de formularios sin enviar inscripciones.
