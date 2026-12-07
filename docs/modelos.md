# Modelos e integración

El código y los experimentos desarrollados previamente para PuenteVoz se
han incorporado a la estructura compartida del proyecto. Se conserva el
clasificador inicial de tres clases y el localizador de páginas existentes.

| Componente | Implementación | Notebook | Estado |
|---|---|---|---|
| Intenciones contextuales | `services/orchestrator/src/orquestador/adaptadores.py` (`ClasificadorBETO`) | [Intenciones](../notebooks/PuenteVoz_benchmark_intenciones.ipynb) | BETO seleccionado; falta el checkpoint ajustado |
| Recomendación | `services/intent/src/recomendar.py` y `RecomendadorE5` | [Recomendador](../notebooks/PuenteVoz_benchmark_recomendador.ipynb) | E5-small seleccionado; calibración exacta pendiente |
| Extracción contextual | `services/intent/src/extractor.py` | [Extractor](../notebooks/PuenteVoz_benchmark_extractor.ipynb) | Reglas disponibles; NuExtract3 evaluado como candidato |
| Formularios | `datasets/formularios/evaluar_modelos.py` | [Formularios](../notebooks/PuenteVoz_benchmark_formularios.ipynb) | NuExtract3 seleccionado; benchmark, no aún servicio de producción |
| STT | `services/asr/src/asr/`, `shared/modelos_voz.py` | [STT](../notebooks/PuenteVoz_benchmark_STT.ipynb) | Whisper y Wav2Vec2; selección pendiente |
| TTS | `services/tts/src/tts/`, `shared/modelos_voz.py` | [TTS](../notebooks/PuenteVoz_benchmark_TTS.ipynb) | Piper, Kokoro, MMS; selección pendiente |
| Orquestación | `services/orchestrator/src/orquestador/` | — | Sesiones y fases de recomendación; traspaso al localizador pendiente |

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
Para ejecutar el diálogo con modelos reales, recuperar el directorio
`resultados_intenciones/BETO/` de Colab e instalarlo en `models/BETO/`;
guardar el JSON de calibración completo del recomendador en `data/`.
No sustituir ese BETO por el modelo base sin ajuste fino. Véase la
[guía del orquestador](../services/orchestrator/README.md).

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
