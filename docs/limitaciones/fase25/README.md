# Fase 2.5 · ¿Mejora la respuesta al separar Piper?

[Cuaderno de Kaggle](../../../notebooks/PuenteVoz_Fase25_v2_Kaggle.ipynb) · [Referencia de la fase 2](../fase2/kaggle/README.md)

Ejecutar en una sesión nueva con Internet, dos T4 y el dataset privado puentevoz_fase1.zip. No requiere las voces humanas. La v2 incluye los cinco WAV sintéticos originales y amplía el vocabulario de Whisper con los subtítulos cortos del catálogo. Descargar resultados_fase25_v2.zip incluso si hay errores. Se guardan registros parciales y el cuaderno incluye los scripts. Las modificaciones afectan al laboratorio, sin cambios en el servicio desplegado.

## Experimento

- **Serie.** Cada réplica libera al siguiente usuario tras obtener el WAV. Es la referencia de la fase 2.
- **Etapas.** El procesamiento de entrada y diálogo permanece protegido por una cola. La síntesis se procesa en una segunda cola independiente. Mientras se genera el WAV de una sesión, la siguiente puede transcribirse. Se conserva el orden de cada usuario. No se ejecutan dos llamadas simultáneas al mismo reconocedor.
- **Texto.** Mismo audio de entrada, entrega de texto sin Piper. Para valorar el móvil faltan síntesis local, reproducción, red y consumo.

Las ráfagas recorren 1, 2, 3, 4, 5, 6, 8, 12 y 16 sesiones con una GPU, y desde 2 con dos GPU. Tres repeticiones por variante con orden rotatorio y audios compartidos. Se concentran en los niveles en que la fase anterior empezó a superar los dos segundos. Son 1.017 sesiones con ambas configuraciones.

Con todas las GPU disponibles se prueban tres bloques de 20 minutos, uno por variante. Los 48 usuarios simulados inician una sesión por minuto en instantes escalonados, con pausa de 6 a 12 segundos entre turnos. Una de cada diez sesiones pide aclaración y emplea un solo turno. Las demás usan dos. El reparto supone 960 sesiones y 1.824 turnos por modalidad. Un usuario aún ocupado pierde el siguiente intento. Las pausas son supuestos y no provienen de usuarios observados. El orden sostenido es fijo y el estado térmico puede afectar al resultado. Los intentos pendientes se terminan antes de cambiar de bloque.

## Cómo decidir

Comparar serie y etapas con la misma carga. Exigir que se mantengan la corrección y el aislamiento de sesión, y comparar los turnos correctos dentro de 2 s y el p95. Si el agregado perjudica a las consultas ambiguas, mostrar ambas categorías. El 95 % es una meta de laboratorio. Un fallo de identificador o revisión requiere investigar. La comparación con texto acaba antes de generar la voz. El ensayo no mide formularios completos.

En resumen.csv se recogen las esperas de cada cola, sin sumar sus p95. En minutos.csv las sesiones se agrupan por minuto previsto de inicio. incompletos.json permite detectar lotes interrumpidos. El rendimiento de cada minuto depende de las respuestas previas.

## Escenarios de escala

escenarios_1000.csv ofrece estimaciones solo para bloques íntegros sin fallos. Para 1.000 usuarios activos se ensayan intervalos medios de 1, 5 y 10 minutos entre sesiones y proporciones de consultas ambiguas del 0 %, 10 % y 25 %. El resto se reparte entre circo y yoga a partes iguales. Se supone un 70 % de utilización y réplicas independientes con recursos equivalentes. En serie se suma el servicio medio de ambas etapas, en paralelo se usa el mayor de ambos promedios. Se multiplica por sesiones por segundo, se divide entre 0,70 y se redondea hacia arriba. El resultado depende de la mezcla de consultas, del uso compartido de CPU y del comportamiento bajo carga. No predice esperas ni garantiza el objetivo de dos segundos.

## Verificación

Simulación acelerada de 3.897 sesiones con 54 grupos, prueba de un turno ausente, resumen y gráficos. Prueba local corta de la API con BETO, E5, transcripciones de referencia y Piper en los modos de audio. Sin mediciones reales de GPU en esta fase hasta ejecutar el cuaderno.
