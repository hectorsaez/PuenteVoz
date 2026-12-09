# Modelos e integración

El código y los experimentos desarrollados previamente para PuenteVoz se
han incorporado a la estructura compartida del proyecto. Se conserva el
clasificador inicial de tres clases y el localizador de páginas existentes.

| Componente | Implementación | Notebook | Estado |
|---|---|---|---|
| Intenciones contextuales | `services/orchestrator/src/orquestador/adaptadores.py` (`ClasificadorBETO`) | [Intenciones](../notebooks/PuenteVoz_benchmark_intenciones.ipynb) | BETO ajustado recuperado en `models/BETO/` |
| Recomendación | `services/intent/src/recomendar.py` y `RecomendadorE5` | [Recomendador](../notebooks/PuenteVoz_benchmark_recomendador.ipynb) | Pesos en `models/E5-small/` y calibración en `data/resumen_benchmark.json` |
| Extracción contextual | `services/intent/src/extractor.py` | [Extractor](../notebooks/PuenteVoz_benchmark_extractor.ipynb) | Reglas conectadas al orquestador; NuExtract3 evaluado como candidato |
| Formularios | `datasets/formularios/evaluar_modelos.py` | [Formularios](../notebooks/PuenteVoz_benchmark_formularios.ipynb) | NuExtract3 seleccionado; benchmark, no aún servicio de producción |
| STT | `services/asr/src/asr/`, `shared/modelos_voz.py` | [STT](../notebooks/PuenteVoz_benchmark_STT.ipynb) | Whisper y Wav2Vec2; selección pendiente |
| TTS | `services/tts/src/tts/`, `shared/modelos_voz.py` | [TTS](../notebooks/PuenteVoz_benchmark_TTS.ipynb) | Piper, Kokoro, MMS; selección pendiente |
| Orquestación | `services/orchestrator/src/orquestador/` | — | Sesiones, recomendación y localización de portal municipal tras aceptación |

Los benchmarks y el catálogo municipal están en `datasets/`. Los datos
reales de usuarios, audio privado, credenciales y pesos deben permanecer
fuera del control de versiones; `data/` y `models/` están ignorados.
Las dos pequeñas versiones ZIP del banco de formularios se conservan
porque el notebook ejecutado las utiliza como entradas en Colab. No
contienen pesos de modelos.

## Pruebas y ejecución

Usar Python 3.12 y `uv`, desde la raíz del proyecto. Las dependencias
pesadas se instalan de forma separada para no obligar a todo el equipo
a descargar modelos de voz o pesos neuronales al ejecutar las pruebas.

```bash
uv sync
uv run pytest
PYTHONPATH=services/intent/src uv run python datasets/extraccion/evaluar.py
PYTHONPATH=services/intent/src uv run python datasets/recomendacion/evaluar.py --backend tfidf
uv run --with-requirements datasets/formularios/requirements.txt python datasets/formularios/evaluar_modelos.py --verificar
```

Para importar los servicios desde scripts propios:

```bash
export PYTHONPATH=services/intent/src:services/orchestrator/src:services/asr/src:services/tts/src:shared
```

```python
from asr import STT
from tts import TTS
from extractor import Extractor
from recomendar import Recomendador, cargar_catalogo
from orquestador.adaptadores import ClasificadorBETO, RecomendadorE5
from orquestador.gestor import Orquestador
```

La instancia de un modelo neuronal requiere sus dependencias y pesos.
Los artefactos se han recuperado en la instalación local del 7/12/2026.
En otras máquinas, instalar el directorio `BETO/` ajustado en `models/BETO/`,
E5 en `models/E5-small/` y el JSON de calibración en `data/`.
No sustituir ese BETO por el modelo base sin ajuste fino. Véase la
[guía del orquestador](../services/orchestrator/README.md).
Consultar también [cómo recuperar los dos artefactos de Colab](artefactos_colab.md).

## Integración del prototipo por texto (7/12/2026)

La composición `crear_orquestador_prototipo` conecta BETO, el extractor de
reglas, E5-small y el modo municipal de `resolver_pagina`. Tras la aceptación
explícita y la revalidación de fechas, solo localiza un portal público de
inscripción. No rellena ni envía formularios. El catálogo incluye el circo de
Navidad con plazo del 7 al 17 de diciembre y enlace al portal municipal.
Los pesos BETO y los umbrales exactos de E5 se recuperaron mediante nuevas
ejecuciones de Colab el 7/12/2026. La comprobación de artefactos del
orquestador reconoce ambos modelos, las 13 etiquetas y el catálogo.
El 9/12/2026 se ejecutó el flujo conjunto en CPU con ambos checkpoints
recuperados y la calibración exacta. La prueba verificó las huellas de BETO
y de los tensores de E5 antes de cargar los modelos.

| Lectura municipal | Casos superados | Caso del circo tras aceptar |
|---|---:|---|
| HTTP desde el proceso local | 11/12 | `actividad_aceptada` · `fuente_no_verificada`. El proceso recibió un error de resolución DNS. |
| HTML oficial capturado el mismo día en Safari | 12/12 | `portal_localizado` · portal municipal del programa 4. |

Las dos ejecuciones usaron `scripts/validar_flujo_real.py`. Quedaron registradas
en `data/integracion_real_2026-12-09.json` y
`data/integracion_html_municipal_2026-12-09.json`. Con la misma petición y
fechas simuladas, el día 6 devolvió `plazo_no_abierto`, el día 10 propuso el
circo y el día 18 devolvió `plazo_cerrado`. La respuesta «Sí, gracias» inició
la verificación del portal. BETO asignó 97,29 % a la intención inicial y
94,44 % a la aceptación. E5 dio una similitud de 0,86779 al circo.
La prueba con HTML oficial cubre el análisis del portal. La conexión HTTP
automatizada queda por comprobar desde el entorno de despliegue.

BETO se reentrenó desde el dataset versionado (650 ejemplos, SHA-256
`9d9858babd440afd9616db80d0e3bb26c4ac2f76014250943e5690e560a89b12`). El nuevo
benchmark reproduce exactamente las particiones, la historia de entrenamiento
de BETO y las métricas de test del 3/12/2026: 87/89 aciertos (97,75 %), F1
macro 97,71 %, un error de autorización y 14/14 casos de estrés correctos.
El ZIP íntegro de métricas se conserva en `data/resultados_intenciones_2026-12-07.zip`.
El checkpoint descargado usa Transformers 4.57.6 y `model.safetensors` con
SHA-256 `8c3e539c0b99985b10f0a99d10ccb5da30b49dea6bd140b1a1180eb887359fe4`.
Se validó la integridad del ZIP y el mapa de 13 etiquetas. No se afirma
identidad binaria con los pesos originales, que no se conservaron.

La recalibración de E5 reproduce el catálogo original del 4/12 (SHA-256
`f9327271ee86e733c6639387a012001d875d205b73e7a48e680cf9a7d22779b1`)
y el benchmark independiente. El umbral es `0.8376950621604919` y el margen
`0.014513015747070312`. Precisión de propuestas aceptadas en prueba:
42/43 (97,67 %); cobertura positiva: 42/56 (75 %); rechazo de negativas:
24/25 (96 %). El JSON completo y el ZIP se conservan localmente en `data/`.
También se ha exportado el modelo E5-small completo (`model.safetensors`,
tokenizador, pooling y normalización), verificado el ZIP y extraído en
`models/E5-small/`. Su SHA-256 de pesos es
`7a77d5da5ee721c7c740e4082447d3026b6521d3eac5edb93edb6aa88f03b7d7`.
La demo prioriza este directorio local, sin descargar el modelo. Colab usó
SentenceTransformers 5.7.0, Transformers 5.24.0 y PyTorch 2.14.1+cu130.

Verificación de esta integración: 105 tests del repositorio aprobados,
incluyendo fechas 6, 10 y 18 de diciembre, bloqueos de navegación externa,
rechazos, preferencias ambiguas y errores de localización. El extractor
mantiene 62/62 casos de desarrollo exactos. La comprobación de la fuente y
el portal oficiales se hizo documentalmente el 7/12; el intento de lectura
HTTP directa desde el entorno de desarrollo falló por `ConnectError`, por
lo que la lectura en el servidor continúa pendiente de validación real.

## Resultados históricos (antes de la migración)

| Modelo | Resultado informado | Limitación |
|---|---:|---|
| BETO | 97,75 % de exactitud en test reservado | Una autorización incorrecta |
| E5-small | 97,7 % de precisión de propuestas aceptadas | 75,0 % de cobertura de positivas |
| NuExtract3, extractor contextual | 87,8 % F1 | 43/50 valores correctos |
| NuExtract3, formularios ampliados | 91,87 % de exactitud semántica | 791/861 campos correctos |
| Reglas contextuales | 62/62 casos de desarrollo | Pruebas diseñadas junto a las reglas |

No son métricas de una nueva inferencia realizada al migrar el código.
Los notebooks de voz contienen el protocolo de evaluación; aún no hay
resultados reales que justifiquen elegir una configuración final.

## Verificación de la migración

- 46 tests aprobados (clasificador TF-IDF original, orquestador y voz con dobles).
- Extractor contextual: 62/62 casos exactos, 36/36 campos correctos.
- Recomendador TF-IDF: top-1 de 14/15 y top-3 de 15/15.
- Evaluador de formularios: verificados 40 y 100 formularios (225 y 861 campos).
- Se comprobaron los imports de los servicios y la lectura de los 182
  registros del catálogo.

La suite completa del repositorio no se pudo ejecutar en el entorno de
migración por ausencia de la dependencia `anthropic`. La verificación de
extremo a extremo de notebooks de voz requiere PyTorch, no instalado en
dicho entorno; las pruebas unitarias de voz sí se completaron. No se
descargaron pesos ni se invocaron APIs externas durante la migración.

## Documentación por módulo

- [Intenciones y atribuciones del dataset](../datasets/intenciones/README.md)
- [Recomendación](../datasets/recomendacion/README.md)
- [Catálogo municipal](../datasets/actividades/README.md)
- [Extracción contextual](../datasets/extraccion/README.md)
- [Formularios](../datasets/formularios/README.md)
- [STT/TTS](../datasets/voz/README.md)
- [Gestor conversacional](../services/orchestrator/README.md)

La integración no envía formularios, realiza pagos ni concede permisos de
tratamiento de datos. No se debe presentar la aceptación de una actividad
como una inscripción completada.
