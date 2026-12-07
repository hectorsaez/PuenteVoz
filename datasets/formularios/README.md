# Evaluación de interpretación de formularios

Este conjunto de evaluación está destinado al sistema de interpretación de
formularios de PuenteVoz, no al clasificador BETO de intenciones. No es un conjunto de
entrenamiento: permite comparar modelos preentrenados antes de decidir si es
necesario un ajuste fino.

## Dataset

`formularios_evaluacion.jsonl` contiene 40 ejemplos (225 campos, 25 categorías):

- 30 formularios en castellano, 8 en valenciano y 2 bilingües.
- 37 formularios sintéticos diseñados manualmente y 3 reconstrucciones
  parciales de formularios publicados (Belart, SWEAT Fit y Neuronea).
  Estas tres reconstrucciones documentan su URL de referencia, no son copias
  verificadas del DOM, ni garantizan que el formulario esté disponible.
- Campos de identificación, contacto, domicilio, fecha, horario, preferencias,
  consentimientos diferenciados, campos ambiguos y campos excluidos del
  alcance (salud, documentación adjunta, credenciales y datos bancarios).
- Diferentes estructuras: etiquetas explícitas, anidadas, atributos ARIA,
  placeholders, listas desplegables, controles deshabilitados y ocultos.

Cada línea incluye el HTML vacío, las etiquetas semánticas correctas
(`esperado`) y la estructura anotada (`estructura_esperada`).
El banco no contiene valores de datos personales, no realiza solicitudes a
las páginas citadas y no envía formularios. Debe complementarse más adelante
con capturas consentidas o vacías de formularios reales en fuentes autorizadas.

## Modelos y protocolo

| Modelo | Repositorio |
|---|---|
| Schematron-3B | https://huggingface.co/inference-net/Schematron-3B |
| NuExtract3 | https://huggingface.co/numind/NuExtract3 |
| NuExtract-2.0-2B | https://huggingface.co/numind/NuExtract-2.0-2B |
| NuExtract-1.5-tiny | https://huggingface.co/numind/NuExtract-1.5-tiny |

El evaluador preprocesa el HTML de forma determinista. Extrae los controles
editables, la etiqueta visible o accesible, el tipo, la obligatoriedad y las
opciones. Descarta los controles ocultos o deshabilitados y botones de envío.
Todos los modelos reciben la misma representación y el mismo vocabulario de
categorías, utilizando el formato de plantilla propio de cada familia.
La salida debe contener exclusivamente los identificadores de los campos y
sus tipos semánticos, conforme a `schema_formularios.json`. En el resultado
final se unen los atributos objetivos obtenidos del HTML.

Se miden validez estricta de JSON y del esquema, exactitud semántica, cobertura,
exactitud por tipo y por idioma, formularios exactos, campos inventados,
omitidos y duplicados, errores en campos críticos, latencia y memoria.
Las respuestas inválidas no se reparan para inflar resultados. La inferencia
usa generación greedy en cada modelo. El evaluador no impone decodificación
restringida por JSON Schema; esta puede evaluarse posteriormente como una
configuración adicional. No se calcula una puntuación comparativa para
modelos sin resultados.

La predicción de un campo de privacidad no representa autorización del usuario.
Los campos excluidos y ambiguos deben bloquearse o revisarse antes de preparar
cualquier reserva, y la autorización debe gestionarse aparte por el gestor
conversacional.

## Ejecución reproducible

Desde esta carpeta, en un equipo con Python 3.10+ y acceso a Hugging Face:

```bash
python3 generar_formularios.py
python3 -m pip install -r requirements.txt
python3 evaluar_modelos.py --verificar
python3 evaluar_modelos.py --modelo schematron-3b --limite 2 --descargar --resultados resultados_prueba
python3 evaluar_modelos.py --descargar
```

El comando sin `--descargar` solo intenta utilizar pesos ya disponibles
localmente. Cada modelo se ejecuta en un proceso independiente para liberar
memoria; los pesos permanecen en la caché. Si la máquina tiene poco espacio,
conviene evaluar un modelo a la vez con `--modelo` y una caché con suficiente
capacidad (`--cache-dir`). Las versiones de pesos utilizadas pueden ocupar
aproximadamente 19 GB en conjunto a 16 bits, sin contar dependencias, archivos
adicionales ni memoria de inferencia. El código utiliza FP32 en CPU y FP16 en
GPU; un servidor con GPU y suficiente memoria es preferible para el benchmark.
El uso de una versión cuantizada sería una configuración distinta a medir.
Por seguridad, no se permite ejecutar código remoto por defecto; si una ficha
del modelo exige código personalizado, se debe revisar primero su repositorio
y solo después decidir si habilitar `--permitir-codigo-remoto`.

## Evaluación realizada (3 de diciembre de 2026)

El banco y el evaluador están creados y comprobados: los 40 formularios y los
225 campos objetivo coinciden con la extracción de estructuras, y las pruebas
negativas de JSON inválido, omisiones, campos inventados y duplicados pasan.

### Entorno y procedimiento

La primera ejecución local no pudo descargar los pesos debido a las
restricciones de red y la ausencia de dependencias de inferencia. Se trasladó
por tanto la evaluación a Google Colab, con una GPU NVIDIA Tesla T4 de
15.360 MiB de VRAM, instalación de dependencias y descarga de pesos de
Hugging Face. Se realizó una prueba de dos formularios con NuExtract-1.5-tiny
para comprobar el funcionamiento del evaluador y posteriormente se ejecutó el
banco completo con:

```bash
python evaluar_modelos.py --descargar --device cuda
```

Los cuatro modelos se evaluaron sucesivamente, en FP16, sin ajuste fino y con
el mismo conjunto de 40 formularios. Se completaron las 160 inferencias sin
errores de ejecución. Los resultados siguientes proceden del registro de
ejecución de Colab compartido el 3 de diciembre de 2026. La carpeta
`resultados/` local contiene los registros del intento local bloqueado y no
debe confundirse con los resultados obtenidos posteriormente en Colab.

### Comparación cuantitativa

| Métrica | Schematron-3B | NuExtract3 | NuExtract-2.0-2B | NuExtract-1.5-tiny |
|---|---:|---:|---:|---:|
| Formularios evaluados | 40 | 40 | 40 | 40 |
| JSON válido | 100 % | 100 % | 100 % | 92,50 % |
| Cumplimiento del esquema | 97,50 % | **100 %** | 77,50 % | 5 % |
| Formularios exactos | 8/40 | **35/40** | 5/40 | 1/40 |
| Exactitud semántica global | 69,33 % | **97,33 %** | 53,78 % | 1,78 % |
| Exactitud sobre campos detectados | 74,64 % | **97,33 %** | 69,94 % | 50 % |
| Cobertura de los campos | 92,89 % | **100 %** | 76,89 % | 3,56 % |
| Campos omitidos | 16 | **0** | 52 | 217 |
| Campos inventados | 11 | **0** | 29 | 16 |
| Campos duplicados | 0 | 0 | 0 | 0 |
| Errores en campos críticos | 20/32 | **1/32** | 20/32 | 31/32 |
| Exactitud macro por categorías | 67,60 % | **97,50 %** | 52,47 % | 1,36 % |
| Latencia mediana (s) | 5,71 | 8,76 | 3,91 | 4,89 |
| VRAM pico asignada (MiB) | 6.329,10 | 9.069,38 | 4.310,47 | 997,44 |

La exactitud global representa los campos anotados que se identifican y
clasifican correctamente sobre los 225 campos esperados. La exactitud
condicionada a los campos detectados no penaliza del mismo modo las omisiones
y por tanto no debe emplearse como única métrica. Un formulario se considera
exacto si todos sus campos se clasifican correctamente, sin omisiones,
duplicados ni campos inventados. Cuando la salida no cumple el esquema, el
evaluador no contabiliza como válidas sus predicciones parciales.
El uso de VRAM recoge el pico de memoria asignada por PyTorch, no toda la
memoria residente del dispositivo. La latencia corresponde a inferencia por
formulario y no al proceso completo de inscripción.

### Resultado por idioma

| Idioma | Schematron-3B | NuExtract3 | NuExtract-2.0-2B | NuExtract-1.5-tiny |
|---|---:|---:|---:|---:|
| Castellano (30 formularios) | 67,65 % | **97,65 %** | 47,65 % | 1,76 % |
| Valenciano (8 formularios) | 72,73 % | **95,45 %** | 70,45 % | 2,27 % |
| Bilingüe (2 formularios) | 81,82 % | **100 %** | 81,82 % | 0 % |

Los porcentajes indican exactitud semántica global. NuExtract3 también obtuvo
el 100 % en las tres reconstrucciones parciales de formularios públicos y el
97,17 % en los 37 formularios sintéticos. El reducido número de casos por
idioma y de reconstrucciones impide concluir que estos porcentajes se
mantendrán en formularios reales nuevos.

### Análisis de NuExtract3

Se selecciona **NuExtract3 como modelo base provisional**. Ha clasificado
correctamente 219 de los 225 campos, ha detectado todos los campos sin
inventar ninguno y ha producido una salida ajustada al esquema en los 40
formularios. Las otras alternativas consumen menos memoria, pero presentan
una exactitud claramente inferior y más errores en las categorías críticas.

| Categoría con errores | Aciertos | Exactitud | Errores |
|---|---:|---:|---:|
| `desconocido` | 5/8 | 62,50 % | 3 |
| `dato_no_permitido` | 8/9 | 88,89 % | 1 |
| `fecha_actividad` | 10/11 | 90,91 % | 1 |
| `nombre` | 20/21 | 95,24 % | 1 |

Las otras 21 categorías alcanzaron un 100 % de acierto en este banco. Entre
los errores destaca el de `dato_no_permitido`, que obliga a aplicar controles
independientes del modelo para impedir que los campos excluidos se equiparen
a datos autorizados. También se debe mejorar su capacidad de abstención ante
campos ambiguos. La interpretación de casillas de privacidad no acredita el
consentimiento del usuario.

### Siguientes pruebas y limitaciones

1. Revisar las respuestas individuales correspondientes a los seis errores,
   distinguiendo confusiones semánticas de posibles problemas en el esquema o
   en la representación de la entrada.
2. Evaluar instrucciones más precisas y comprobaciones de campos críticos,
   utilizando un conjunto independiente para evitar sobreajustar las pruebas.
3. Comparar una variante cuantizada de NuExtract3 con la versión FP16 para
   determinar su impacto en precisión, latencia y memoria.
4. Ampliar la evaluación con formularios reales vacíos de nuevas fuentes
   autorizadas; documentar por separado los formularios ambiguos o dinámicos.
5. Integrar validadores deterministas de estructura y privacidad y verificar
   el flujo de preparación de formularios sin envío definitivo.

No se plantea realizar ajuste fino de momento: el rendimiento inicial de
NuExtract3 justifica avanzar con un modelo preentrenado y comprobar su
generalización antes de invertir en entrenamiento adicional. El 97,33 % no
representa la precisión de PuenteVoz en un entorno real de extremo a extremo.

## Segunda evaluación: banco ampliado en español

Se ha creado `formularios_evaluacion_ampliada.jsonl`, independiente del banco
piloto. Contiene 100 formularios, 861 campos objetivo y las mismas 25
categorías semánticas. Todos los ejemplos están adaptados al español de
España con terminología de inscripciones, DNI/NIE, apellidos, domicilios,
turnos y documentos administrativos. No contiene valores personales.

| Grupo | Formularios |
|---|---:|
| Reconstrucciones de nuevas referencias públicas | 8 |
| Cultura | 10 |
| Deporte | 10 |
| Formación | 10 |
| Municipal | 10 |
| Socialización y asociaciones | 10 |
| Viajes y visitas | 10 |
| Ambigüedad | 10 |
| Privacidad y datos excluidos | 10 |
| Formularios complejos | 12 |
| **Total** | **100** |

Se incluyeron 125 campos de categoría `desconocido`, 61 de
`dato_no_permitido` y 77 de consentimiento de privacidad, comercial o
aceptación de condiciones. Es un banco de estrés deliberadamente más difícil,
no una muestra aleatoria de la frecuencia real de cada campo. En particular,
una casilla que combina finalidades sin posibilidad de distinguirlas se
clasifica como desconocida para requerir revisión. Una categoría semántica
no acredita por sí sola a qué persona corresponde el dato (por ejemplo,
representante o acompañante); esa vinculación requiere verificación separada.

Los 92 formularios sintéticos se diseñaron expresamente para el benchmark. Las
8 reconstrucciones parciales se basan en etiquetas o requisitos publicados
por Espiral Xestión Cultural, MACVAC, Biblioteca Pública de Albox, IPCE,
True North Language School, Colegio Oficial de Fisioterapeutas de la
Comunidad Valenciana, portal municipal de Valencia y Mindic. Cada registro
incluye su URL de referencia. Los atributos y las opciones de reconstrucción
son ilustrativos; no son capturas verificadas del DOM ni acreditan plazas
disponibles o que la actividad esté dirigida a mayores. No se gestionan
pagos, mecanismos de verificación, adjuntos, credenciales ni datos clínicos.

Se mantiene la misma entrada normalizada, instrucciones, plantilla y
configuración de generación que se utilizaron en la comparación inicial.
La ampliación incorpora etiquetas accesibles mediante ARIA, controles
ocultos y deshabilitados, listas de selección, fechas, denominaciones
abreviadas, múltiples fechas, campos de terceros y formularios de hasta
18 campos. El parser ya ha superado las comprobaciones estructurales de los
100 formularios y las 861 anotaciones; el banco de 40 formularios también
sigue superando sus pruebas. Se verificó que los 100 nuevos formularios
tienen secuencias de campos distintas entre sí y que ninguna coincide
exactamente con las del conjunto piloto. Esta verificación no equivale a resultados de
inferencia del modelo.

### Ejecutar exclusivamente NuExtract3 en Colab

Subir `formularios_ampliados.zip`, descomprimirlo en una carpeta nueva e
instalar las dependencias si es necesario. Desde dicha carpeta:

```bash
python evaluar_modelos.py --dataset formularios_evaluacion_ampliada.jsonl --verificar
python evaluar_modelos.py --modelo nuextract3 --dataset formularios_evaluacion_ampliada.jsonl --descargar --device cuda --resultados resultados_ampliados
```

El evaluador admite ahora un archivo de entrada alternativo, no obliga a
limitarse a 40 casos y calcula las métricas por grupo además del origen,
idioma y categoría. La evaluación original permanece separada. Si los
pesos ya están en la caché de la sesión, se puede omitir `--descargar`.
La nueva ejecución generará `resultados_ampliados/nuextract3.json` con las
respuestas individuales y las métricas. Se recomienda conservarla antes de
cerrar la sesión de Colab.

El criterio de selección será mantener una alta exactitud global (objetivo
inicial del 95 %), cobertura prácticamente completa y ausencia de campos
inventados, prestando especial atención a los errores críticos. El resultado
debe compararse por categorías y grupos, no únicamente mediante una media.
Ningún porcentaje sustituye los controles de privacidad y la evaluación
posterior con formularios reales de fuentes autorizadas. Si se ajustan las
instrucciones a partir de este banco, será necesario evaluar la variante en
un tercer conjunto independiente.

### Resultados del banco ampliado (3 de diciembre de 2026)

La ejecución de NuExtract3 se completó en Colab sin errores de inferencia.
Los resultados se han verificado en las salidas de
[`PuenteVoz_benchmark_formularios.ipynb`](../../notebooks/PuenteVoz_benchmark_formularios.ipynb); el JSON íntegro de los 100
casos queda pendiente de incorporar al repositorio.

| Métrica | Resultado |
|---|---:|
| Formularios evaluados | 100 |
| Campos clasificados correctamente | 791/861 |
| Exactitud semántica global | 91,87 % |
| Exactitud macro | 96,06 % |
| Cobertura | 99,19 % (854/861) |
| JSON y esquema válidos | 100 % ambos |
| Formularios exactos | 54/100 |
| Omisiones | 7 |
| Campos inventados | 7 (0,81 % de las predicciones) |
| Duplicados | 0 |
| Errores críticos | 14/138 |
| Latencia mediana | 12,01 s por formulario |
| Latencia P95 | 21,35 s por formulario |
| VRAM pico asignada | 9.168,18 MiB |

Los 70 errores se concentran principalmente en `desconocido` (38/125
incorrectos) y `dato_no_permitido` (12/61 incorrectos); juntos representan
el 71,43 % de los errores. Sin estas categorías, el acierto es 655/675
(97,04 %), exclusivamente como diagnóstico. Entre las confusiones que
requieren especial atención hay campos desconocidos interpretados como
observaciones o DNI, campos excluidos interpretados como observaciones y
fechas de actividad interpretadas como fechas de nacimiento. El grupo
de socialización y asociaciones presenta la menor exactitud (81,43 %)
y concentra las siete omisiones y los siete campos inventados.

**Decisión vigente:** conservar NuExtract3 sin modificaciones en su prompt
ni pesos para el prototipo. Las mejoras del sistema se centrarán en
validación estructural y semántica independiente, comprobación del alcance
permitido, confirmación de datos ambiguos y separación de la autorización
respecto a la interpretación del HTML. La evaluación cuantizada, cambios
del prompt o fine-tuning se posponen. El rendimiento y los objetivos de
ambos modelos del proyecto se documentan en el
[README general de PuenteVoz](../../README.md).
