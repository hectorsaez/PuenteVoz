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

## Consulta de campos de un formulario

`consulta_formulario.csv` amplía el clasificador con `consultar_campos_formulario`.
Contiene ejemplos positivos y peticiones parecidas que corresponden a otra acción.
Las particiones se asignan por frase y cada frase se combina con distintos contextos
del diálogo. La cabeza lineal se entrena sobre las representaciones del BETO ajustado
y utiliza el CSV v2 como fuente adicional de negativos.

Desde la raíz, con el checkpoint y las dependencias de BETO instalados:

```bash
PYTHONPATH=services/orchestrator/src uv run --with transformers --with torch \
  python datasets/intenciones/entrenar_consulta_formulario.py
```

El script exporta los coeficientes que carga `ClasificadorBETO`. Si se cambia de
checkpoint, vuelve a entrenar la cabeza sobre el nuevo encoder.


## Apertura del formulario

La intención «abrir formulario» usa una cabeza sobre BETO congelado, solo si hay un formulario
municipal pendiente. El CSV `apertura_formulario.csv` se usa para entrenamiento y validación,
no se carga durante el diálogo. En producción se usa la frase y el contexto, y la intención
detectada solo solicita confirmación. Solo el siguiente turno afirmativo autoriza abrir el portal.
El modelo base de trece intenciones y la cabeza para leer campos no se reentrenan.

```bash
PYTHONPATH=services/orchestrator/src uv run --with transformers --with torch \
  python datasets/intenciones/entrenar_apertura_formulario.py
```

En la prueba reservada se reconocieron 20 de 27 pares de frase y contexto. Ninguno
de los 48 negativos fue marcado como petición de apertura. Es una prueba pequeña, no
una garantía en conversación real.


## Diagnóstico de peticiones ambiguas y acciones no disponibles

Una cabeza sobre BETO congelado distingue entre una referencia ambigua, una acción no
disponible y una petición que debe continuar por el clasificador habitual. El CSV
diagnostico_peticiones.csv solo se lee en entrenamiento. En el orquestador la ambigüedad
se comprueba al inicio o al aclarar una búsqueda, no al confirmar una acción ni al dictar datos.
Los límites del portal y la confirmación explícita no dependen de la clasificación.
Una actividad entendida pero sin una oferta verificada sigue el flujo del recomendador.

    PYTHONPATH=services/orchestrator/src uv run --with transformers --with torch python datasets/intenciones/entrenar_diagnostico_peticiones.py

En la prueba reservada de la cabeza se reconocieron 48/48 pares de acción no disponible
y 36/36 ambiguos, y se conservaron 69/72 normales. Los tres errores corresponden a una misma
frase indirecta para leer casillas en tres contextos. La integración prioriza la consulta
de campos si también la reconoce y se prueba aparte por HTTP. Son ejemplos sintéticos,
no una estimación de rendimiento general.
