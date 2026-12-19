# PuenteVoz · Revisión de fase 2.5

19 de diciembre de 2026 · [Datos por guion](por_guion.csv) · [Resumen](resumen.csv) · [Transcripción local](transcripciones_cpu.json) · [Pruebas de diálogo](dialogo_local.json)

Se completaron los 54 grupos, 3.897 sesiones y 7.506 turnos sin excepciones, pérdidas ni discrepancias de ID o revisión. Solo 2.091 sesiones cumplieron las comprobaciones funcionales. Las 1.806 restantes corresponden al mismo guion de circo, fallido incluso en el calentamiento. No son 1.806 voces distintas.

## Carga sostenida con 48 usuarios simulados y dos T4

| Modalidad | P95 global | Turnos correctos en 2 s | Yoga en 2 s | Sesiones correctas |
|---|---:|---:|---:|---:|
| Serie | 5,71 s | 22,7 % | 414/864 | 528/960 |
| Etapas | 4,39 s | 28,9 % | 528/864 | 528/960 |
| Solo texto de salida | 3,04 s | 42,6 % | 777/864 | 528/960 |

El p95 incluye respuestas incorrectas. Separar Piper redujo el p95 un 23,2 % en esta tanda y mejoró 6,25 puntos la tasa de turnos correctos en plazo. La diferencia se concentra en yoga. En cada modalidad, las 96 consultas ambiguas pidieron aclaración, todas fuera de plazo. Las 432 consultas de circo fallaron y el segundo turno invocó Qwen 432 veces adicionales. La mezcla de carga resultante no representa el funcionamiento previsto. Se midió hasta obtener el WAV o el texto según modalidad, sin reproducción ni red externa. El orden fijo de las modalidades limita las conclusiones causales.

## Diagnóstico del circo

Se verificaron los cinco WAV recibidos contra las huellas SHA-256 de esta tanda. Los cinco difieren de los de la fase 2. La misma entrada se reutilizó en todas las variantes de esta fase. El diagnóstico posterior en Kaggle confirmó la misma transcripción que el Mac y el motivo sin_oferta_ubicacion. La segunda intervención activó Qwen y devolvió pedir_ubicacion. Yoga pasó los dos turnos.

En el Mac, «Quiero ir al Fisco de Bonderland en Valencia» produjo una respuesta sin oferta. El motor local de diálogo sin Qwen recuperó la actividad y la dirección al sustituir solo Fisco por circo. Al corregir solo Bonderland pidió confirmación de la actividad. El guion fijo respondió «¿Dónde es?» en lugar de confirmar. Esto revela también un límite de la evaluación rígida.

## Decisión

Mantener la separación por etapas como candidata. No proyectar costes ni capacidad para 1.000 usuarios. El cuaderno omitió la extrapolación por los fallos funcionales. No corregir mediante sustituciones fijas específicas del circo. Conservar la muestra difícil como prueba de regresión y distinguir pedir aclaración de resolver el trámite.

El [cuaderno actualizado](../../../notebooks/PuenteVoz_Fase25_Kaggle.ipynb) guarda audios sintéticos, textos y motivos, y detiene la prueba si falla el calentamiento. Se probó el corte con un fallo simulado. [Celda para la sesión original](Diagnostico_Kaggle.txt).

## Prueba de vocabulario

En el Mac, aumentar a tres o cinco haces mantuvo «Fisco». El generador de contexto excluye nombres de más de 30 caracteres. Añadir la parte posterior al último signo de dos puntos de títulos largos cuando mide entre 2 y 30 caracteres produjo «Quiero ir al circo Wonderland en Valencia». Se conservó el sentido de las otras cuatro frases. Solo un título satisface la regla en este catálogo. El resultado es exploratorio y requiere probar otros títulos y voces, incluidos casos negativos para detectar falsos positivos.

[Salidas del Mac](transcripciones_subtitulos_cpu.json) · [Celda para verificar en Kaggle](Comprobar_vocabulario.txt).

## Verificación en Kaggle y repetición

Con el vocabulario ampliado pasaron los cinco turnos de tres diálogos sin síntesis de voz. Whisper transcribió «circo Wonderland» y la consulta «¿Dónde es?» produjo detalle_actividad. Ninguno de esos dos turnos activó Qwen. La única llamada a Qwen base correspondió a la consulta ambigua. Estos resultados describen los guiones usados para ajustar la prueba. Falta validar la generalización con otras voces y actividades.

El [cuaderno v2](../../../../notebooks/PuenteVoz_Fase25_v2_Kaggle.ipynb) reutiliza los cinco WAV verificados contra las huellas SHA-256 de la primera ejecución de la fase 2.5. La ampliación del vocabulario solo se activa en el laboratorio. Se verificaron en simulación tanto la ejecución con dos réplicas como la interrupción ante un fallo de calentamiento. Queda pendiente medir la carga en GPU. Comparar las modalidades dentro de la v2, ya que el cambio de diálogo también modifica el trabajo de Qwen y Piper.
