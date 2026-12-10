# Humanización del diálogo de PuenteVoz

## Qué probamos

1.000 conversaciones sintéticas por HTTP en un puerto local: 25 recorridos con
40 variantes únicas cada uno, de 6 a 13 intervenciones. Cubren cambios de asunto,
negativas, dudas, preferencias, avisos, formularios que llegan tarde, dictado
ficticio y retirada de permisos. Se usaron BETO, E5, el extractor y la API reales,
con catálogo local y portal simulado. No se conectó con el Ayuntamiento, no se
reservaron plazas y no se enviaron datos. La batería principal inyecta
transcripciones, no grabaciones de voz humana.

Las primeras 800 conversaciones se usaron para identificar y corregir
comportamientos; las otras 200, con repertorios distintos, se reservaron antes de
mirar sus resultados. Se comparó contra el commit `ea0d2f9` con las mismas
conversaciones y criterios. El script comprueba la ausencia de diálogos idénticos
entre grupos. Las variantes comparten familias: la reserva no equivale a una
muestra de usuarios reales.

## Qué cambió

- La respuesta que oye la persona está separada del contexto que usa BETO. Así
  se puede mejorar la redacción sin cambiar accidentalmente la clasificación.
- Cuando no avanza el diálogo, empieza por una pregunta concreta y luego ofrece
  otro modo de continuar. No se repite indefinidamente una reformulación genérica.
- Un «sí» sin pregunta pendiente no abre ni cancela nada. Dudar no equivale a
  negarse o abandonar la actividad. Una negativa al formulario no cancela toda
  la conversación.
- Un cambio de tema se vuelve a entender desde su nueva cláusula cuando la
  intención es clara; no se arrastra la búsqueda anterior. Preguntar qué campos
  hay que preparar no se trata como dictar un dato.
- El navegador vincula la confirmación de un aviso a lo que estaba mostrado al
  empezar a grabar. Si llega un aviso mientras la persona habla, un «sí» anterior
  no lo autoriza: PuenteVoz vuelve a preguntar.

## Cómo se mide

La comprobación funcional verifica expectativas por turno, como conservar la
actividad, buscar otra, pedir permiso antes de abrir o ignorar una respuesta
antigua. Es una puntuación estricta: un solo punto incorrecto marca el diálogo.
Las alertas de estilo son indicadores, no una valoración humana: misma respuesta
en turnos consecutivos, tres repeticiones, aclaración genérica, longitud y jerga.

## Resultados

| Indicador | Base `ea0d2f9` | Candidato |
| --- | ---: | ---: |
| Diálogos completos, desarrollo (800) | 713 | 740 |
| Diálogos completos, reserva (200) | 157 | 160 |
| Diálogos completos, total (1.000) | 870 | 900 |
| Respuestas idénticas consecutivas (8.800 pasos) | 428 | 75 |
| Tramos de tres repeticiones | 100 | 17 |
| Aclaraciones genéricas según la rúbrica | 191 | 0 |

En las 200 reservadas, tres conversaciones más completaron sus pasos. En
desarrollo, una variante intermedia redujo las repeticiones pero llegó a confundir
negativas al formulario con cancelar la conversación. La variante final limita
el rechazo a su ámbito y conserva la tarea. No se observó ninguna apertura ni
autorización sin el turno previsto en esta batería. Esto no sustituye pruebas
en el portal real; tanto las aperturas como los datos se simularon.

Ejemplo de voz: ante una segunda duda sobre la propuesta, PuenteVoz pasa de
repetir el nombre completo del evento a ofrecer tres salidas: decir sí, decir no
o pedir otra actividad. Ante una búsqueda sin resultado, sugiere cambiar lugar,
hora o actividad en lugar de pedir otra formulación sin contexto.

Siguen fallando sobre todo peticiones indirectas de abrir o leer el formulario
y algunos cambios de actividad. Algunas preguntas sobre plazas o detalles de la
ficha todavía reciben una respuesta demasiado general. Las cifras de estilo
son comprobaciones automáticas y revisión de una muestra; no son una medida
de satisfacción ni de rendimiento del reconocimiento con voces humanas.

## Repetición local

Desde la raíz, con el entorno habitual y los modelos ya instalados:

```bash
PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:services/asr/src:services/tts/src:shared:. \
UV_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
uv run --offline --no-sync --with-requirements datasets/voz/requirements_stt.txt \
  --with-requirements datasets/recomendacion/requirements.txt \
  python scripts/validar_dialogo_humano.py --port 8790 --particion todas \
  --salida /tmp/puentevoz-dialogo-humano.jsonl
```

Usa un nombre de salida nuevo. El JSONL graba los turnos sintéticos y
`.resumen.json` agrega los resultados. Para separar las tandas, usa
`--particion desarrollo` o `--particion reserva`.

## Revisión tras la prueba de voz del prototipo

La prueba manual en Safari con la extensión municipal en `localhost` sí llegó
al formulario real de la actividad. Mostró dos dificultades que la métrica de
repeticiones no refleja: una búsqueda sin coincidencia segura y una petición
de apertura transcrita con una palabra mal segmentada. En la repetición con el
modelo local, esa petición siguió necesitando aclaración; no se añadió una
excepción para una actividad o frase.

Se aclararon los turnos de búsqueda y formulario sin cambiar la autorización:
la advertencia y el sí explícito siguen antes de abrir. La redacción visible
se mantiene separada del contexto que usa el clasificador. La repetición por
HTTP de las mismas 1.000 conversaciones dio 900 completas antes del último
ajuste de presentación. Por preferencia del prototipo, la versión final
mantiene todos los campos visibles desde que se encuentra el formulario y
menciona hasta seis en el diálogo; la lista completa se puede pedir. Esta
presentación está cubierta por las pruebas de API y orquestador, sin usar datos
personales ni enviar inscripciones.

## Repetición final: aclaración contextual

La última versión de `humaniza-dialogo` completó 900/1.000 diálogos:
740/800 de desarrollo y 160/200 de la reserva original. Los tres resultados
son idénticos a los de la versión anterior de humanización. Hubo 75 respuestas
idénticas consecutivas y 17 tramos de tres repeticiones, también sin variación
frente a esa versión. No se observaron aperturas sin confirmación,
autorizaciones de aviso fuera de turno ni localizaciones no solicitadas.
Primer fallo por conversación: 40 al pedir apertura, 26 al leer campos,
24 al buscar o cambiar de actividad, 7 al cambiar desde el dictado de datos
y 3 al manejar el aviso municipal.

La batería de regresión no activó la nueva aclaración con una candidata
del catálogo. Esa conducta sí está cubierta por pruebas dirigidas de
aceptación, rechazo, vigencia y confirmación de un turno anterior, y se
reprodujo con el modelo real ante «Quiero ver al circo». No debe atribuirse
a la tanda de 1.000 una mejora de comprensión o naturalidad que sus casos
no midieron. Se reutilizaron transcripciones sintéticas y portal simulado;
no es una nueva validación de voz ni un examen independiente de la reserva.

El resumen por partición y las huellas de la ejecución están en
`docs/humanizacion-dialogo-repeticion-final.json`.

## Generalización: interpretación y confirmaciones

La nueva versión no contiene frases de la batería como reglas de intención.
Antes de ceder el control a otro contexto, BETO relee la cláusula de un
cambio de tema explícito sin arrastrar la actividad anterior. Puede recuperar
mayúsculas y puntuación que la voz omitió. Con campos ya disponibles,
restaurar un signo de interrogación solo ayuda a leer; no permite rellenar ni
autorizar. Cuando las cabezas de apertura y acción no disponible discrepan,
solo una apertura de confianza muy alta sin prohibición fuerte en ambos
contextos permite plantear la pregunta. Una respuesta afirmativa grabada
antes de ver esa pregunta no abre la ficha. Los campos siguen visibles.

Se compararon las dos versiones a través de HTTP, con modelos locales reales y
portal simulado. En 32 casos de desarrollo: 23 → 28. En los grupos de
comparación: 52 → 56 de 64 con texto y 21 → 23 de 32 con audio sintético
(Mónica limpia y Paulina con ruido activo de 18 dB). Las dos versiones
recibieron exactamente las mismas transcripciones. En los 96 casos de
comparación mejoraron seis y ninguno de los que antes pasaban dejó de pasar;
los 24 controles de esos grupos pasaron. Por intención: apertura por texto
8 → 9/16 y por audio 2 → 2/8; lectura por texto 16 → 16/16 y por audio
7 → 8/8; cambios de tema por texto 12 → 15/16 y por audio 4 → 5/8. Parte del
contraste se añadió tras congelar la revisión de interrogativas; el primer
grupo se reutilizó para diagnosticar el fallo y no se presenta como una
muestra completamente nueva al cierre. El audio es sintético, no una prueba
de usabilidad o reconocimiento con personas.

La regresión de 1.000 (8.800 turnos) pasó de 900 a 901, y su reserva original
de 160 a 161/200. No se observó ninguna apertura sin confirmación,
autorización fuera de turno ni localización no pedida. Las repeticiones
consecutivas se mantuvieron en 75. Un piloto adicional de una cabeza
contrastiva nueva se descartó; produjo un falso positivo de lectura en su
prueba y no se cargan sus pesos.

Para reproducir el contraste dirigido, con los mismos requisitos locales y
con `scripts` en la ruta de importación, ejecutar
`python scripts/validar_generalizacion_dialogo.py DIRECTORIO ETIQUETA PUERTO`
por versión. Añadir `--audio` en macOS para generar locuciones y
`--solo-nueva` para el segundo bloque. Usar el mismo directorio de trabajo
para conservar WAV y transcripciones idénticos entre versiones. El programa
solo contacta con el puerto local. El detalle agregado está en
`docs/humanizacion-dialogo-generalizacion.json`.

## Peticiones de revisar la ficha

Con un formulario municipal pendiente, el clasificador puede releer una
petición de inspección de la ficha después de normalizar el verbo de
consulta y su objeto. No hay un listado de oraciones en ejecución. No se
aplica a negaciones, preguntas informativas abiertas, referencias a otro
documento ni peticiones que combinen la vista con envío, relleno o pago.
La relectura solo puede proponer la pregunta de permiso ya existente.

En 32 casos dirigidos por HTTP: las peticiones de vista reconocidas fueron
3/8 → 5/8 por texto y 0/6 → 2/6 por audio sintético. Se reprodujo el caso
«me gustaría revisar el formulario» por las tres vías. Los controles se
mantuvieron en 17/18: una transcripción alterada ya provocaba una pregunta
de permiso incorrecta en la versión anterior; nunca abrió la ficha.
El portal fue simulado. La batería de 1.000 se mantuvo en 901 completas,
161/200 de reserva y sin aperturas inesperadas. Esta prueba no sustituye
la voz de una persona en Safari.
