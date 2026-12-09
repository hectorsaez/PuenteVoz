# Recuperación de BETO y calibración E5 desde Colab

Los ZIP `resultados_intenciones.zip` de la ejecución anterior solo contienen
métricas y predicciones. **No contienen los pesos ajustados de BETO.** El
orquestador exige el checkpoint real de 13 etiquetas y la calibración exacta.
El script y el notebook de intenciones se han alineado con el máximo de
15 épocas de la ejecución conservada; un reentrenamiento no garantiza
recuperar exactamente el mismo checkpoint.

## BETO ajustado

**Recuperado el 7/12/2026.** La sesión original había caducado, por lo que
se reentrenó BETO en una copia de Colab con el dataset versionado y la
configuración original. Las particiones, historia de entrenamiento y métricas
de test coinciden exactamente con las de la ejecución del 3/12/2026. El
checkpoint verificado está en `models/BETO/` y el ZIP de resultados en
`data/resultados_intenciones_2026-12-07.zip`. La comprobación del orquestador
ha validado las 13 etiquetas y los artefactos de ambos modelos. Estos
archivos están instalados localmente y no se versionan en GitHub.

El procedimiento siguiente permite reproducir la recuperación en otra máquina.

1. Abrir la sesión de Colab donde se entrenó BETO. Comprobar si existe el
   archivo `resultados_intenciones/BETO/model.safetensors`.
2. Si existe, ejecutar la nueva última celda de
   [PuenteVoz_benchmark_intenciones.ipynb](../notebooks/PuenteVoz_benchmark_intenciones.ipynb)
   o copiarla al notebook original. Descarga `BETO_puentevoz.zip` con el
   directorio `BETO/` completo (pesos, configuración y tokenizador).
3. Si la sesión ya perdió sus archivos, ejecutar nuevamente el notebook
   con GPU y subir `datasets/intenciones/intenciones_puentevoz.csv`. Será
   un nuevo entrenamiento: conservar métricas, particiones y configuración
   de esa nueva ejecución. No dar por reproducidas las cifras antiguas.
4. Extraer el directorio `BETO/` dentro de `models/` en PuenteVoz. No subir
   los pesos a GitHub (`models/` está ignorado).

Para recuperar el artefacto de una sesión original todavía activa:

```python
from pathlib import Path
import shutil
from google.colab import files

checkpoint = Path("resultados_intenciones/BETO")
assert (checkpoint / "model.safetensors").is_file(), "No se conservan los pesos"
zip_beto = shutil.make_archive("BETO_puentevoz", "zip", root_dir=checkpoint.parent, base_dir="BETO")
files.download(zip_beto)
```

## Calibración E5-small

El modelo `intfloat/multilingual-e5-small` ya es el modelo preentrenado
seleccionado: no necesita un checkpoint ajustado propio. Sí necesita los
umbrales y margen completos, no los valores redondeados de las tablas.

**Recuperada el 7/12/2026:** se ha repetido la ejecución original en una copia
del notebook de Colab y guardado la exportación exacta en
`data/resumen_benchmark.json`, junto con `data/resultados_recomendador_2026-12-07.zip`.
El umbral `0.8376950621604919` y el margen `0.014513015747070312` reproducen
las métricas publicadas. El hash del catálogo original y el del benchmark
coinciden con los archivos del repositorio de esa ejecución. No hace falta
repetir este paso mientras se mantenga dicha calibración.

También se ha guardado la exportación del modelo preentrenado en
`models/E5-small/`. La demo lo utiliza si existe, sin consultar Hugging Face
para cargar los pesos. Si se instala en otra ruta, se puede indicar
`--modelo-e5-local /ruta/E5-small`.

- Si la sesión original sigue activa, descargar `resumen_benchmark.json`
  del directorio de resultados del recomendador.
- Si no está disponible, ejecutar el [notebook corregido del recomendador](../notebooks/PuenteVoz_benchmark_recomendador.ipynb)
  en Colab. Este notebook sí corresponde al benchmark de recomendación:
  usa calibración y prueba separadas y exporta el JSON completo y el ZIP.
  Descargar `resumen_benchmark.json` de esa exportación y guardar los resultados.

Guardar el JSON en `data/resumen_benchmark.json` (crear `data/` si no existe).
En Colab, si la sesión sigue activa, se puede descargar directamente:

```python
from google.colab import files
files.download(str(SALIDA / "resumen_benchmark.json"))
```

## Comprobar la instalación

Estructura local (sin subir estos artefactos a GitHub):

```text
models/BETO/config.json
models/BETO/model.safetensors
models/BETO/tokenizer_config.json
models/BETO/vocab.txt (o tokenizer.json)
models/E5-small/model.safetensors
models/E5-small/modules.json
data/resumen_benchmark.json
```

Desde la raíz del proyecto:

```bash
PYTHONPATH=services/orchestrator/src:services/intent/src uv run python -m orquestador.demo \
  --checkpoint-beto models/BETO \
  --resumen-benchmark data/resumen_benchmark.json \
  --comprobar-artefactos
```

Esta comprobación verifica presencia y etiquetas de los archivos, estructura
de la calibración y catálogo. No acredita inferencia. Cuando estén presentes,
ejecutar la demo con `uv run --with-requirements datasets/recomendacion/requirements.txt`
y retirar `--comprobar-artefactos`. Véase el [README del orquestador](../services/orchestrator/README.md).
