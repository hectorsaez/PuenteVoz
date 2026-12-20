# Fase 3.5 · Resultados recuperados de Kaggle

[Resumen](resumen.csv) · [Rutas y ambigüedad](desglose.csv) · [Evolución por minuto](minutos.csv) · [Mismos usuarios con voz remota](voz_remota_comparable.csv)

Se verificó la integridad del ZIP, las cinco huellas de audio y los 18 cierres de réplica. Al recalcular los tres CSV desde los registros con resumir_fase35.py se reprodujeron todos los resultados. El reinicio de Safari no dejó bloques incompletos.

Dos Tesla T4, nueve bloques de veinte minutos, un intento por usuario y minuto y un 10 % de consultas ambiguas. Cada sesión habitual tiene dos turnos y cada ambigua uno. De 20.160 intentos, 16.824 cumplieron las comprobaciones y 3.336 se omitieron porque la sesión anterior seguía abierta. De 38.304 turnos previstos se procesaron 31.962. Sin excepciones, rechazos por el límite de admisión ni discrepancias de identificación registradas. El guion simula una consulta, no una inscripción.

| Activos | Voz local simulada | Sesiones correctas / previstas | Turnos correctos en ≤ 2 s | P95 observado |
|---:|---:|---:|---:|---:|
| 48 | 0 % | 960/960 | 86,08 % | 3,37 s |
| 48 | 75 % | 960/960 | 90,84 % | 2,65 s |
| 48 | 100 % | 960/960 | 92,05 % | 2,59 s |
| 96 | 0 % | 1.528/1.920 | 1,18 % | 32,68 s |
| 96 | 75 % | 1.920/1.920 | 79,91 % | 3,29 s |
| 96 | 100 % | 1.920/1.920 | 86,02 % | 2,66 s |
| 192 | 0 % | 1.584/3.840 | 0,37 % | 73,71 s |
| 192 | 75 % | 3.152/3.840 | 2,33 % | 34,21 s |
| 192 | 100 % | 3.840/3.840 | 35,55 % | 7,97 s |

El P95 solo incluye tiempos observados. El porcentaje en plazo incluye las pérdidas como incumplimientos. La medición termina en el WAV o en el texto según la ruta. Faltan red, síntesis del terminal y reproducción. La réplica con mayor consumo muestreado alcanzó 3.239,2 MiB de RSS y el pico de memoria asignada por PyTorch fue de 3.097,4 MiB por GPU. No equivalen al consumo total del equipo.

## Efecto sobre quienes dependen del servidor

Se seleccionaron los mismos identificadores de usuarios simulados y minutos de la ruta WAV al 75 % y al 0 %. Con 96 activos se pasó de 10 a 701 turnos en plazo sobre los mismos 912 previstos. Las pérdidas pasaron de 181 a cero. El P95 observado bajó de 32,78 a 3,65 segundos. Con 192 activos solo el 1,92 % de esos turnos llegó en plazo al delegar el 75 %. Una ejecución por escenario y una mezcla fija de guiones limitan la generalización.

## Qué limita la capacidad

La primera carga ensayada con pérdidas fue 96 activos para el 0 % y 192 para el 75 %. Al 100 % no hubo pérdidas, aunque con 192 activos el P95 aumentó de 7,20 a 8,37 s entre los cinco primeros y últimos minutos. No determina capacidad indefinida. Ninguna configuración alcanzó el objetivo del 95 % en dos segundos. De 2.016 consultas ambiguas, 330 no llegaron a iniciarse y las otras 1.686 invocaron Qwen y excedieron el plazo. Incluso si todos los demás turnos llegaran a tiempo, el techo con esa mezcla sería 18/19 = 94,74 %. Conviene medir por separado la espera en cola y la interpretación de peticiones ambiguas.

Para presupuestar, distinguir capacidad de completar guiones y calidad de respuesta. No extrapolar a gestiones comerciales ni atribuir ahorro monetario sin conocer las horas facturadas.
