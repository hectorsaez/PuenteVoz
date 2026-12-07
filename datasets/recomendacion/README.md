# Recomendador de actividades — prototipo

Primera versión basada en contenido. El clasificador BETO identifica la
intención `solicitar_actividad`. El recomendador recibe la petición transcrita
y un catálogo de actividades previamente extraído de fuentes autorizadas. No
necesita información identificativa ni un historial de inscripciones.

## Algoritmo

1. Representar cada actividad con sus atributos públicos y descripción.
2. Representar la petición con el mismo modelo de embeddings.
3. Ordenar mediante similitud coseno y conservar únicamente las actividades
   verificadas, con inscripción abierta y compatibles con restricciones
   explícitas.
4. Proponer un resultado y conservar alternativas para el diálogo; cuando el
   usuario rechace una opción, su ID puede excluirse de la siguiente consulta.

Se compararán dos configuraciones sin ajuste fino:

- **Multilingual E5-small** (`intfloat/multilingual-e5-small`), candidato
  semántico inicial, con los prefijos `query:` y `passage:`.
- **TF-IDF**, referencia clásica que combina n-gramas de palabras y caracteres.

Las puntuaciones coseno no son probabilidades de que una actividad guste al
usuario. El umbral de abstención se calibrará con un conjunto independiente.
Mientras tanto, la ordenación es una lista de candidatos, no una garantía de
adecuación.

## Ejecución

Desde la carpeta del proyecto:

```bash
export PYTHONPATH=services/intent/src
uv run python datasets/recomendacion/evaluar.py --backend tfidf
uv run --with-requirements datasets/recomendacion/requirements.txt python datasets/recomendacion/evaluar.py --backend e5
uv run python -m recomendar \
  --catalogo datasets/recomendacion/catalogo_pruebas.json \
  --peticion 'Quiero aprender a usar el ordenador' \
  --backend tfidf --permitir-pruebas --top-k 3
```

El backend E5 requiere `sentence-transformers` y los pesos del modelo. Puede
ejecutarse en Google Colab instalando las dependencias de `requirements.txt`.
No se ejecuta código remoto del repositorio del modelo.

`catalogo_pruebas.json` contiene actividades **sintéticas** que no existen
necesariamente como convocatorias reales. `peticiones_prueba.json` contiene
15 peticiones iniciales anotadas. Se usan exclusivamente para comprobar el
ranking y las reglas de exclusión. Las actividades sintéticas están bloqueadas
por defecto: `--permitir-pruebas` habilita expresamente su uso en evaluaciones.

## Resultado preliminar (4 de diciembre de 2026)

La referencia TF-IDF se ha ejecutado localmente sobre los 15 casos sintéticos:

| Métrica | Resultado |
|---|---:|
| Acierto de la primera recomendación (top-1) | 14/15 (93,33 %) |
| Una opción adecuada entre las tres primeras (top-3) | 15/15 (100 %) |
| MRR@3 | 0,9556 |
| Controles de exclusión | Superados |

El caso de estimulación cognitiva («ejercicios que me ayuden a recordar cosas»)
queda en tercera posición: es un ejemplo de la limitación léxica de TF-IDF que
conviene evaluar en el candidato E5. Estas cifras son una prueba funcional
preliminar, no una medición de precisión con actividades o usuarios reales.
E5 queda pendiente de ejecución en el entorno de inferencia con los pesos
disponibles; sus resultados no se han estimado ni atribuido a TF-IDF.

## Contrato de integración

```python
from recomendar import Recomendador

recomendador = Recomendador(catalogo, backend="e5")
opciones = recomendador.recomendar(
    peticion="Me gustaría hacer ejercicio suave",
    filtros={"municipio": "València", "edad": 70, "horario": "mañana"},
    top_k=3,
    excluidas=set(),
)
```

Los filtros son opcionales y representan restricciones ya identificadas por el
gestor conversacional. Si un dato como precio, horario o accesibilidad se
exige expresamente, el recomendador no considera compatible una actividad en
la que no se pueda comprobar ese dato. El siguiente componente recibe la
actividad seleccionada y su URL de origen para localizar el formulario.

## Prueba con el catálogo municipal de referencia (4/12/2026)

`evaluar_cmapm.py` compara el ranking de los 24 tipos de actividad del catálogo
municipal real. Para medir solo la pertinencia semántica, la prueba offline
incluye las actividades cerradas; esto no modifica el filtro de disponibilidad
de la aplicación. Se agrupan las ofertas de un mismo tipo al calcular top-1 y
top-3 para no contabilizar tres centros con la misma actividad como tres
alternativas distintas. `peticiones_cmapm.json` contiene 28 consultas con una
actividad esperada (entre ellas 3 con restricciones de centro) y 4 sin respuesta
en el catálogo. Las consultas son anotaciones preparadas para el desarrollo, no
transcripciones reales de usuarios.

| Métrica | TF-IDF |
|---|---:|
| Top-1 de referencia | 23/28 (82,14 %) |
| Top-3 de referencia | 24/28 (85,71 %) |
| MRR@3 | 0,8333 |
| Consultas con filtro de centro resueltas en top-1 | 3/3 |
| Actividades no vigentes recomendadas en el flujo real | 0 |

Se observan errores al expresar una necesidad sin mencionar literalmente el
nombre de la actividad: aprender a usar el ordenador, cantar en grupo,
actuar en un escenario o hacer ejercicio. El programa solo ofrece el título
y las sedes de numerosos talleres. La referencia clásica también fuerza una
opción irrelevante en las cuatro consultas fuera de catálogo; por tanto, no es
un recomendador apto para producción sin calibrar una abstención. Las
puntuaciones obtenidas no son probabilidades.

En la instantánea del 4 de diciembre no hay ninguna inscripción abierta
verificada: el sistema devuelve una lista vacía en las 32 consultas. Esto es
el resultado correcto de seguridad funcional, no un fallo del ranking.
La futura actividad del circo no debe convertirse en recomendable hasta
comprobar la apertura. E5 queda pendiente de ejecución con sus pesos en un
entorno con acceso a red.

```bash
PYTHONPATH=services/intent/src uv run python datasets/recomendacion/evaluar_cmapm.py --backend tfidf
PYTHONPATH=services/intent/src uv run --with-requirements datasets/recomendacion/requirements.txt python datasets/recomendacion/evaluar_cmapm.py --backend e5
```

En las consultas reales, `--centro-id`, `--centro` y `--fecha-actividad` permiten
filtrar según datos extraídos de la petición. La localización del formulario
parte de la información pública de la oferta y `url_tramite`; identificar la
actividad y el formulario visible seguirá siendo responsabilidad del componente
web y del detector, no del recomendador.

## Notebook de benchmark V2 (4/12/2026)

El notebook `PuenteVoz_benchmark_recomendador.ipynb`, reproducible con
`python3 datasets/recomendacion/generar_notebook_recomendador.py`, es
un notebook autocontenido preparado para Colab. Contiene instantáneas del
catálogo y del banco `benchmark_recomendador_cmapm_v1.json` (120 consultas:
39 de calibración y 81 de prueba independiente), y permite sustituirlas por
versiones actualizadas. Compara TF-IDF y E5-small sin ajuste fino, calibra la
abstención con umbral y margen, valida el filtrado por disponibilidad, y
exporta predicciones, métricas y gráficos de calidad y coste.

La versión V2 organiza el informe en ocho bloques, con configuración editable
desde Colab y celdas de implementación plegadas. Incluye indicadores clave,
tablas comparativas, distribución de decisiones, un mapa de similitud y
margen para analizar la abstención, ejemplos de error y un panel de coste.
El ZIP generado al finalizar reúne los CSV, JSON y gráficos PNG. El protocolo
de evaluación, los modelos y las particiones se mantienen sin cambios.

El coste incluye inicialización, construcción del índice, latencia, rendimiento,
tamaño del índice, memoria RAM/VRAM y una estimación opcional del coste por
1.000 consultas con la tarifa real del servidor. Los tiempos se miden en el
hardware que ejecuta el notebook y no incluyen los otros módulos de PuenteVoz.

### Resultado definitivo de la comparación offline

| Métrica en prueba (56 positivas y 25 negativas) | TF-IDF | E5-small |
|---|---:|---:|
| Top-1 | 75,0 % | **94,6 %** |
| Top-3 | 85,7 % | **100 %** |
| MRR@3 | 0,795 | **0,973** |
| Precisión aceptadas | 92,5 % | **97,7 %** |
| Cobertura positiva | 67,9 % | **75,0 %** |
| Rechazo de negativas | 92 % | **96 %** |
| Correctas propuestas | 37 | **42** |
| Falsas aceptaciones | 3 | **1** |
| Positivas abstenidas | 18 | **14** |
| Negativas rechazadas | 23 | **24** |

E5-small fue seleccionado en calibración: 100 % de precisión, 88,5 % de
cobertura positiva y ninguna falsa aceptación. Umbral y margen aproximados:
0,8377 y 0,0145; TF-IDF: 0,1879 y 0,0340. Los valores publicados son
redondeados; deben recuperarse los valores completos de la exportación.

Los tres errores Top-1 de E5 (jardinería, gimnasia y bailes de salón)
se abstienen correctamente. La falsa aceptación de italiano → inglés
requiere tratar los requisitos explícitos como filtros, no confiar solo
en la cercanía semántica. Las actividades sin disponibilidad verificada
se bloquean: se superaron ocho controles operativos y ninguna inscripción
estaba abierta el 4/12/2026.

| Coste medido (Colab) | TF-IDF, CPU | E5-small, CUDA |
|---|---:|---:|
| Latencia p50 / p95 | 3,06 / 3,65 ms | 12 / 13,8 ms |
| Consultas/s | 319,2 | 82,1 |
| Incremento RAM | 76 MiB | 1.268,5 MiB |
| Pico VRAM | No aplicable | 514,6 MiB |
| Tiempo estimado/1.000 consultas | 3,2 s | 15,5 s |

Se mantiene E5-small sin fine-tuning, cargado una vez y con el índice
precalculado. La prueba V2 se ejecutó localmente con TF-IDF y el equipo
comunicó la comparación completa desde Colab. Falta archivar su ZIP,
probar nuevos ejemplos independientes y medir el coste integrado. Las cifras
provienen de consultas sintéticas anotadas, no de usuarios reales.

## Siguientes pasos

1. Validar fuentes y obtener actividades concretas con inscripción vigente.
2. Integrar la configuración E5 seleccionada con BETO y el gestor
   conversacional de aceptación/rechazo.
3. Reservar un nuevo banco de prueba independiente y comprobar los filtros
   explícitos y la abstención en el catálogo vigente.
4. Incorporar, más adelante, el histórico de interacciones y evaluar el
   recomendador híbrido o colaborativo.
