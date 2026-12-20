# PuenteVoz · Resultados de Kaggle del 19 de diciembre de 2026

[Revisión de los 16 objetivos y corrección de energía](../REVISION.md)

**Decisión para la fase 2.** Usar Whisper Small con Qwen disponible bajo demanda. Medir aparte la penalización de invocar el extractor. Mantener Turbo como alternativa si mejora el reconocimiento en una muestra diversa de voces humanas.

Dos Tesla T4 de 15 GiB para repartir las pruebas aisladas. Las tres pruebas integradas se realizaron en una sola T4. Las diez ejecuciones terminaron sin error. Se revisaron los 36 turnos, incluida la sesión y la revisión. Cada configuración repitió tres veces los mismos dos guiones sintéticos de dos turnos, sin red ni portales externos.

| Configuración | Sesiones correctas | Mediana por sesión | Mediana por turno | Máximo por turno | RAM pico del proceso | VRAM pico del proceso |
|---|---:|---:|---:|---:|---:|---:|
| Small | 6/6 | 1,069 s | 460 ms | 816 ms | 2.765 MiB | 1.702 MiB |
| Small con Qwen | 6/6 | 1,082 s | 461 ms | 871 ms | 5.153 MiB | 3.062 MiB |
| Turbo con Qwen | 6/6 | 1,542 s | 680 ms | 1.172 ms | 5.757 MiB | 4.210 MiB |

La VRAM se refiere al pico muestreado por PID, incluido el arranque. No sumar los picos aislados. El objetivo provisional de dos segundos por turno se cumplió en 36/36 ocasiones hasta disponer del WAV. Falta medir reproducción y experiencia en el móvil. Con 12 turnos por variante el p95 por rango más próximo coincide con el máximo.

## Lectura crítica

- **Qwen.** Las 12 sesiones con el modelo disponible no lo invocaron. Los controles previos reconocieron yoga y extrajeron 46010. En las pruebas aisladas, la mediana de 20 inferencias fue 1,931 s para interpretar y 1,314 s para dictar. Conservar Qwen en memoria aumentó el pico observado en 1.360 MiB de VRAM con Small. Los tiempos de las sesiones no permiten estimar el coste de un formulario.
- **Whisper.** La mediana aislada de Turbo fue 245 ms frente a 274 ms de Small y 161 ms de Base. El orden cambió al medir el sistema completo. Small devolvió «Bonderland» y Turbo «Wunderland» en la frase del circo. El sistema recuperó la actividad prevista. No se midió la calidad de Base en las conversaciones integradas de Kaggle.
- **Síntesis.** Con Small y Qwen la solicitud del WAV ocupó el 61,5 % del tiempo total de los turnos, calculado como suma de voz_ms dividida por suma de ms. Con Turbo y Qwen fue el 67,8 %. Incluye la petición interna. El ensayo no permite atribuir la diferencia únicamente al reconocedor. Probar lectura local y medir hasta el primer sonido útil.
- **Energía.** Las medianas de energía GPU en ventanas parciales fueron 31,66, 32,03 y 62,82 J, en el orden de la tabla. El muestreo omite los bordes de cada sesión y el consumo de CPU. No usar para fijar tarifas ni para calcular el coste total.
- **Límites.** No se ha medido la concurrencia en GPU, la tasa de uso real de Qwen, el mínimo de hardware ni el ahorro en un Galaxy. Los 18 éxitos describen dos guiones, no 18 personas distintas.

[Componentes](componentes.csv) · [Integración](integracion.csv) · [Sesiones](sesiones.csv) · [Estado](estado.csv)
