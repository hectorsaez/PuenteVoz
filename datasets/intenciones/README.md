# Dataset de intenciones contextuales

El banco `intenciones_puentevoz.csv` contiene 650 ejemplos de castellano,
50 por cada una de las 13 intenciones de PuenteVoz. Se conservan el texto,
la pregunta anterior, la etiqueta y los metadatos de procedencia. Los
valores personales de los ejemplos propios son ficticios. El contexto
permite distinguir, por ejemplo, aceptar una actividad y autorizar el
tratamiento de un dato; ninguna predicción otorga permiso por sí sola.

## Procedencia y atribución

- 565 ejemplos propios sintéticos.
- 67 ejemplos de [MASSIVE v1.0, FitzGerald et al. (2022)](https://github.com/alexa/massive),
  entrenamiento `es-ES`, CC BY 4.0 según la documentación original del proyecto.
- 18 ejemplos de [MTOP, Li et al. (2021)](https://aclanthology.org/2021.eacl-main.257/),
  entrenamiento `es_XX`, consultados en [tasksource/mtop](https://huggingface.co/datasets/tasksource/mtop),
  CC BY-SA 4.0 según su ficha consultada en la investigación original.

Los 85 ejemplos públicos conservan identificadores de origen; 20 de ellos
se adaptaron lingüísticamente y todos se reetiquetaron para PuenteVoz.
Se mantienen las atribuciones y condiciones de cada fuente, incluidas las
de las adaptaciones correspondientes. Revisar dichas condiciones antes de
la redistribución pública del banco completo.

## Entrenamiento

Abrir [el notebook de intenciones](../../notebooks/PuenteVoz_benchmark_intenciones.ipynb)
en Google Colab y subir `intenciones_puentevoz_v2.csv` (v1 más peticiones libres de
eventos y trámites administrativos, y las frases reales del orquestador; se regenera con
`ampliar_peticiones_libres.py`). El notebook se genera a partir de
`benchmark_intenciones_colab.py`: edita el script y vuelve a convertirlo. El benchmark separa
473 ejemplos de entrenamiento, 88 de validación y 89 de prueba por grupos
de similitud textual. Compara BETO, DistilBERT, E5 y referencias TF-IDF.

BETO fue seleccionado en validación. En la prueba reservada reportada por
el equipo obtuvo 97,75 % de exactitud (87/89) y F1 macro 97,71 %;
hubo una autorización incorrecta. Son resultados históricos de desarrollo,
no una nueva ejecución ni una garantía en diálogos reales. El checkpoint
ajustado y el ZIP original de métricas no estaban en el directorio migrado.
