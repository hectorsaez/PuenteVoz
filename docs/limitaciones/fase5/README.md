# Fase 5 · Qué debe preguntar PuenteVoz

[Demo para el jurado](PuenteVoz_Fase5.html) · [Errores por categoría](categorias.csv) · [52 errores identificados](revision.csv) · [Cálculo por grupo](limites.csv)

## Guion de 35 segundos

«El modelo identificó bien casi el 92 % de los campos, pero solo interpretó sin errores 54 de los 100 formularios. ¿Qué ocurre si, en lugar de intentar contestarlo todo, comprobamos primero qué hace falta? Al menos 64 de los 70 errores afectaron a campos opcionales. En una prueba de marcha nórdica, el modelo confundió la medicación habitual con observaciones. Con una ficha acordada con la entidad, PuenteVoz podría dejar esa pregunta fuera y seguir con la inscripción sin pedir información médica».

## Cómo mostrarlo

Abrir la demo sin conexión y avanzar por los tres botones. En la tercera pantalla seleccionar marcha nórdica y luego el taller, cuyo consentimiento requiere revisión. Cambiar la obligatoriedad para ver cómo se detendría el borrador. Las etiquetas y las predicciones son las del ensayo. El Centro La Plaza, sus fichas y las decisiones de la derecha son simulados. No se envían datos ni se ejecuta una inferencia nueva. La ficha de la demo ilustra una política por campo. La [propuesta de integración](../fase4/README.md) explica cómo llevarla al portal.

## Evidencia y límites

- Se compararon las anotaciones de 100 formularios (92 sintéticos y 8 reconstrucciones parciales) con las 25 categorías de la [salida del cuaderno](../../../notebooks/PuenteVoz_benchmark_formularios.ipynb). NuExtract3 acertó 791 de 861 campos y 54 formularios completos. El criterio de formulario exacto también exige que no se inventen campos.
- Los 70 errores sobre campos esperados incluyen siete omisiones. Los siete campos inventados se contabilizan aparte. Hubo 14 errores en 138 campos críticos. La criticidad es independiente de la obligatoriedad.
- La tabla de revisión conserva 52 casos correspondientes a 40 formularios. Se vinculó cada índice a su formulario, rótulo y categoría anotada. De ellos 51 eran opcionales y uno obligatorio. El JSON individual disponible procede del piloto de 40 formularios. No se usó para completar el banco ampliado.
- Para los otros 18 errores, el cuaderno conserva el número por grupo y categoría. En cada combinación, el máximo de errores obligatorios se limita al menor entre los campos obligatorios disponibles y los errores obligatorios conocidos más los aún sin localizar. El mínimo considera los errores obligatorios ya identificados y los que no caben en las posiciones opcionales. Ejemplo: en viajes hay 3 errores de fecha de actividad y solo 2 de las 10 fechas son obligatorias. Al menos un error es opcional.
- La suma acota los errores obligatorios entre 1 y 6, y los opcionales entre 64 y 69. Son límites aritméticos conservadores, no intervalos estadísticos. Había 680 campos opcionales y 181 obligatorios. El predominio de los opcionales influye en el recuento.
- No se puede afirmar que se evitarán 64 errores en producción ni calcular cuántas gestiones terminarían. La obligatoriedad se conoce por anotación y habría que verificarla en el portal. El 54 % mide clasificación completa, no abandonos.

## Siguiente validación

Comparar en los mismos formularios la preparación del borrador con HTML accesible y con HTML idéntico más ficha revisada por la entidad. Contar preguntas innecesarias, obligatorios correctos, datos excluidos solicitados, derivaciones justificadas y borradores íntegros. Revisar cualquier aceptación automática de consentimientos. La evaluación de sitios reales de 4.3 queda aplazada.

Para reproducir el análisis ejecutar `python docs/limitaciones/fase5/analizar.py` desde la raíz con pandas y lxml. Se usan el cuaderno guardado y el [banco ampliado](../../../datasets/formularios/formularios_evaluacion_ampliada.jsonl).
