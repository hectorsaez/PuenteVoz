# Extractor contextual de información — versión de desarrollo

BETO identifica la intención a partir de la transcripción y la pregunta
anterior. El extractor identifica los valores correspondientes: conocer
la intención no permite deducir automáticamente todos los campos.

## Contrato

| Intenciones de BETO | Extracción |
|---|---|
| `solicitar_actividad`, `proporcionar_preferencia` | Filtros candidatos para el recomendador. El texto sigue aportando la relevancia semántica a E5. |
| `proporcionar_dato`, `corregir_dato` | Únicamente el valor del campo que el servidor espera, con confirmación posterior. |
| Otras nueve intenciones | Sin extracción; la máquina de estados gestiona confirmaciones, rechazos, consentimientos y cancelaciones. |

El servidor proporciona el campo esperado (no se adivina a partir de la
pregunta), y una fecha de referencia cuando sea necesario resolver fechas.
No se confunden datos personales con filtros de actividades ni una respuesta
con un permiso de tratamiento. No se guarda ningún dato.

```python
from extractor import Extractor
from datetime import date

extractor = Extractor()
resultado = extractor.extraer(
    "Quiero hacer yoga en Patraix por la mañana",
    "solicitar_actividad",
    fecha_referencia=date(2026, 12, 4)
)
print(resultado.como_dict())
# estado: extraido; filtros: centro_id=39, horario=mañana
```

Los estados son `extraido`, `sin_datos`, `aclaracion`, `bloqueado` y
`no_aplica`. Si hay ambigüedad se devuelve una aclaración sin valores
parciales. Cualquier dato personal extraído requiere confirmación. Cuando
se conoce la confianza de BETO se aplica una barrera provisional de 0,8
(pendiente de calibrar).

## Primera implementación

Se utiliza una referencia determinista: diccionario oficial de centros
CMAPM, expresiones regulares, normalización, formatos y validación estructural.
Se admiten centro, municipio, horario, fecha, precio máximo, modalidad, edad,
idioma y requisitos explícitos de accesibilidad. La extracción de un idioma
no confirma que haya una actividad disponible en ese idioma; el recomendador
debe abstenerse si no puede verificar el filtro. Los filtros candidatos
requieren validar si son restricciones obligatorias o preferencias.

Se admiten 14 tipos de datos solicitados del esquema de NuExtract3:
nombre, apellidos, nombre completo, DNI/NIE, fecha de nacimiento, edad,
teléfono, correo, dirección, código postal, localidad, provincia, número
de plazas y preferencia de contacto. Algunos formatos dictados sencillos
se convierten a valores normalizados. La validación de formato (por ejemplo,
la letra de control de un DNI) no verifica identidad ni propiedad.

No se admiten campos desconocidos, credenciales, datos bancarios,
información médica ni consentimientos. Una expresión regular no garantiza
la detección de todos los datos sensibles en texto libre.

## Evaluación funcional

```bash
PYTHONPATH=services/intent/src uv run python -B datasets/extraccion/evaluar.py
```

El banco incluye 62 casos sintéticos: peticiones, preferencias, respuestas
dictadas, correcciones, situaciones ambiguas, fuera de alcance y las 13
intenciones. Contiene 36 campos esperados. La ejecución local del 4/12/2026
obtuvo 62/62 casos exactos, 36/36 campos correctos, cero campos erróneos u
omitidos y cero extracciones en los casos anotados como bloqueados,
ambiguos o no aplicables. La latencia mediana de la lógica determinista
fue aproximadamente 0,02 ms sin incluir BETO ni STT.

Estos son **controles de desarrollo**, escritos junto a las reglas. No
constituyen un resultado de generalización ni una evaluación de BETO real:
se proporciona la intención anotada para aislar el extractor. El conjunto
usa exclusivamente valores ficticios de formato, sin perfiles de usuarios.

## Notebook de comparación (4/12/2026)

[`PuenteVoz_benchmark_extractor.ipynb`](../../notebooks/PuenteVoz_benchmark_extractor.ipynb)
es autocontenido y está preparado para Google Colab. Usa
`benchmark_extraccion_v2.json` (77 ejemplos nuevos, 50 valores esperados)
sin solapamiento literal con los 62 casos de desarrollo. Compara las reglas
V1 congeladas, [NuExtract3](https://huggingface.co/numind/NuExtract3) y
[NuExtract 2.0 2B](https://huggingface.co/numind/NuExtract-2.0-2B), sin
fine-tuning. Los candidatos neuronales generan JSON con una plantilla por
intención y campo esperado. Se validan alcance, tipos y formato.

Resultados de Colab compartidos por el equipo (intención anotada):

| Métrica de prueba V2 | Reglas V1 | NuExtract3 | NuExtract 2.0 2B |
|---|---:|---:|---:|
| Casos completos exactos | 77,9 % | 80,5 % | 31,2 % |
| Campos correctos | 32/50 | 43/50 | 5/50 |
| Precisión | 91,4 % | 89,6 % | 100 % |
| Recall | 64,0 % | 86,0 % | 10,0 % |
| F1 | 75,3 % | 87,8 % | 18,2 % |
| Campos omitidos / valores incorrectos | 15 / 3 | 6 / 1 | 45 / 0 |
| Campos extra / extracciones indebidas | 0 / 0 | 4 / 1 | 0 / 0 |
| Campos extra antes de validar | 0 | 8 | 49 |
| Extracciones indebidas brutas | 0 | 5 | 11 |
| Decisiones correctas sin valores | 100 % | 84,8 % | 57,6 % |
| Esquema válido | 100 % | 92,2 % | 31,2 % |
| P50 / P95 (ms) | 0,085 / 0,719 | 2.001 / 6.238 | 862 / 2.950 |
| P50 de llamada neuronal (ms) | — | 5.339 | 2.309 |
| Dispositivo | CPU | CUDA | CUDA |

Las omisiones de las reglas muestran su limitación ante paráfrasis y formatos
nuevos. NuExtract3 tiene mayor cobertura y F1 y mejora la exactitud de datos
personales (81,8 % frente al 59,1 %), pero resuelve peor la ambigüedad (64,3 %
frente al 100 %). El 2B apenas recupera campos: su precisión del 100 % no
compensa su bajo recall y los fallos de esquema. Se propone probar una
estrategia híbrida que mantenga los bloqueos y la abstención de las reglas,
intente resolver los campos inequívocos de manera determinista y recurra a
NuExtract3 en los casos restantes. No se puede inferir la calidad o latencia
del híbrido a partir de los agregados: requiere un banco nuevo y validación.
El ZIP original de esta ejecución aún no se ha archivado. No se han ajustado
las reglas a partir de estos resultados. Para generar el notebook:

```bash
python3 datasets/extraccion/generar_notebook_extraccion.py
```

En Colab, activar GPU y ejecutar todas las celdas. La ruta del checkpoint
BETO ajustado es opcional; si no está disponible se deja completamente
vacía. El modo adicional con BETO mide los mismos ejemplos con sus
predicciones reales. Se exportan CSV, PNG, JSON y ZIP validado, además de
un resumen copiable en la última celda para evitar depender de la descarga.

## Pendiente

Evaluar la estrategia híbrida y elegir configuración; medir el
resultado integrado con el checkpoint real de BETO, nuevas transcripciones
representativas y un test nuevo cuando se ajusten reglas o prompts. No se ha
conectado este módulo al orquestador.
