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

Proyecto en fase inicial. `resolver_pagina` ya es un módulo en `services/intent/src`;
el clasificador sigue siendo un prototipo en `notebooks/` y el resto de servicios
son solo la estructura de carpetas.

| Pieza | Estado |
|---|---|
| `notebooks/regresionlineal.ipynb` | Prototipo del clasificador de intenciones (TF-IDF + regresión logística) con datos de ejemplo |
| `services/intent/src/resolver_pagina/` | Módulo `resolver_pagina` (con tests en `services/intent/tests`) |
| `notebooks/resolver_pagina.ipynb` | Demo del módulo (necesita claves) |
| `services/asr`, `orchestrator`, `tts` | Carpetas vacías |

### Intenciones

- `signup`: quiere inscribirse en un evento.
- `recommend`: pide recomendaciones o planes.
- `otro`: cualquier otra cosa.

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
docker/         imágenes
models/         modelos entrenados (no se versionan)
notebooks/      prototipos y experimentos
services/       asr · intent (resolver_pagina) · orchestrator · tts
shared/         código común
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

Son offline: no necesitan red ni claves.

### Notebooks

```bash
uv run jupyter lab
```

## Siguientes pasos

- Pasar el clasificador de intenciones a `services/intent/src` como módulo.
- Sustituir los datos de ejemplo por transcripciones reales del ASR.
- Definir la interfaz entre el orquestador y los servicios.
