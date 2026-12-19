# Fase 2 · Escalabilidad por ráfagas

19 de diciembre de 2026 · [Resultados](resumen.csv) · [Gráfica](voz_servidor.png) · [Margen para el móvil](margen_movil.csv)

Se contrastaron los 51 grupos del resumen con los registros por réplica. 1.291 sesiones, 2.495 turnos, cero excepciones, turnos perdidos o discrepancias de ID y revisión. Las comprobaciones de contenido son específicas de los guiones y no acreditan aislamiento completo ni éxito de una inscripción.

| Sesiones simultáneas | P95 con audio, 1 T4 | P95 con audio, 2 T4 | En 2 s con 2 T4 | P95 hasta texto, 2 T4 |
|---:|---:|---:|---:|---:|
| 2 | 1,58 s | 1,19 s | 100 % | 0,34 s |
| 4 | 3,12 s | 1,89 s | 100 % | 0,52 s |
| 5 | 2,75 s | 2,44 s | 75 % | 0,61 s |
| 8 | 4,95 s | 3,72 s | 23,4 % | 0,89 s |
| 12 | 6,73 s | 5,31 s | 16,7 % | 1,35 s |
| 16 | 8,70 s | 7,01 s | 12,5 % | 1,76 s |
| 50 | 27,69 s | 22,63 s | 4 % | Sin medir |
| 100 | 57,13 s | 44,32 s | 2 % | Sin medir |

**Objetivo provisional.** Al menos el 95 % de turnos correctos en dos segundos. Con síntesis remota se alcanzó hasta 2 sesiones en una T4 y 4 en dos. Sin Piper, hasta 8 y al menos 16 respectivamente. Con dos T4 y 16 sesiones el p95 hasta texto deja 241 ms de presupuesto adicional constante. Si el tramo adicional durase 250 ms, quedarían 60/64 (93,75 %) dentro del plazo. Con 12 sesiones y 500 ms adicionales, 48/48. Son simulaciones sobre tiempos individuales, sin medición del teléfono.

**Saturación.** En la única ráfaga de 100 sesiones con dos GPU, la cola absorbió el 97,4 % de la suma de tiempos de turno. Cada GPU atendía un turno completo a la vez, incluida la síntesis en CPU. El ritmo pasó de 56,2 a 75,1 sesiones de dos turnos por minuto al añadir la segunda GPU. No extrapolar a tráfico sostenido ni atribuir el límite al hardware sin probar otra arquitectura.

**Qwen.** Las 87 peticiones ambiguas activaron el intérprete y obtuvieron el estado esperado. Ninguna llegó en dos segundos. Con un único cliente y una T4, p95 de 2,82 s. El control LoRA acertó las 24 extracciones forzadas. Con cuatro clientes y dos T4, el porcentaje en plazo cayó del 100 % al 78,1 % al añadir esta carga. No representa su frecuencia natural.

**Siguiente ensayo.** Repetir 3–6 clientes con voz y 12–16 sin Piper, alternar orden, medir cola por etapa y comparar con síntesis desacoplada. Probar carga sostenida con pausas y llegadas escalonadas antes de modelar 1.000 usuarios activos. Sigue pendiente validar el formulario por voz y la lectura en Galaxy.
