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

Proyecto en fase inicial. Hoy existen prototipos en `notebooks/`; los servicios
de `services/` son solo la estructura de carpetas.

| Pieza | Estado |
|---|---|
| `notebooks/regresionlineal.ipynb` | Prototipo del clasificador de intenciones (TF-IDF + regresión logística) con datos de ejemplo |
| `notebooks/resolver_pagina.ipynb` | Prototipo de `resolver_pagina`: extrae el evento, busca con Tavily, elige y verifica la página |
| `services/asr`, `intent`, `orchestrator`, `tts` | Carpetas vacías |

### Intenciones

- `signup`: quiere inscribirse en un evento.
- `recommend`: pide recomendaciones o planes.
- `otro`: cualquier otra cosa.

### resolver_pagina

Devuelve una `accion`:

- `enviar`: confianza alta y página verificada; se entrega la URL.
- `confirmar`: confianza media o página no verificada; hay que confirmar con el usuario.
- `no_encontrado`: no hay resultado fiable.

Los umbrales (0.8 y 0.5) son provisionales y deben ajustarse con casos reales.

## Estructura

```
configs/        configuración
data/           datos (no se versionan)
docker/         imágenes
models/         modelos entrenados (no se versionan)
notebooks/      prototipos y experimentos
services/       asr · intent · orchestrator · tts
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
| `TAVILY_API_KEY` | Búsqueda web |
| Clave del proveedor del LLM | Extracción y elección en `resolver_pagina`; el nombre exacto de la variable está en la primera celda del notebook |

Si una clave se expone, revócala y genera una nueva.

### Notebooks

```bash
uv run jupyter lab
```

## Siguientes pasos

- Pasar el clasificador y `resolver_pagina` a `services/intent/src` como módulo.
- Sustituir los datos de ejemplo por transcripciones reales del ASR.
- Definir la interfaz entre el orquestador y los servicios.
