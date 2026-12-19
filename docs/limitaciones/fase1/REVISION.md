# Revisión de fase 1 · PuenteVoz

19 de diciembre de 2026 · [Datos de Kaggle](kaggle/README.md) · [Pruebas del Mac](README.md) · [Gráfica](kaggle/tiempo_memoria.png)

**Dictamen.** 11 objetivos cumplidos en el laboratorio, 4 parciales y 1 pendiente. Hay evidencia para elegir una configuración provisional de ensayo. Aún no se puede dimensionar un despliegue. Los diez trabajos de Kaggle finalizaron sin errores. Las 18 sesiones corresponden a tres repeticiones de dos guiones en tres configuraciones.

| Nº | Objetivo acordado | Estado | Evidencia y alcance |
|---|---|---|---|
| 1 | Identificar modelos y funciones | Cumplido | Whisper transcribe, BETO clasifica, E5 recomienda, las reglas y Qwen extraen, Qwen interpreta y Piper sintetiza. |
| 2 | RAM del prototipo parcial | Cumplido | Mac con Base, pico de 1.649,6 MiB de memoria residente. |
| 3 | Latencias individuales disponibles | Cumplido | Perfilar por separado permite distinguir inferencia y carga. Hay 20 repeticiones por tarea en T4. |
| 4 | Entorno NVIDIA | Cumplido | Dos T4 de 15 GiB para repartir las pruebas aisladas. Integración en una T4. |
| 5 | RAM y VRAM individual | Cumplido | [Tabla](kaggle/componentes.csv) por proceso. Incluye intérprete y librerías. Piper usa CPU. No atribuirle la VRAM de fondo de la tarjeta ni sumar procesos. |
| 6 | CPU y GPU | Cumplido | Con Small y Qwen, 1,73 núcleos equivalentes y 19,5 % medio de utilización GPU muestreada en la tanda activa. La utilización media no permite calcular réplicas. |
| 7 | Comparar Base, Small y Turbo | Parcial | Las tres variantes se midieron aisladas. Falta Base integrada en T4 y una comparación de precisión con voces variadas. |
| 8 | Qwen intérprete y extractor | Cumplido | Tareas individuales de yoga y código postal, más controles previos con los otros modelos residentes. P50 de 1.931 y 1.314 ms. No son tiempos de un trámite. |
| 9 | Frecuencia de intervención | Parcial | En los 24 turnos con Qwen disponible hubo 24 llamadas a Whisper, 24 a Piper, 12 a BETO, 18 a E5 y 0 a Qwen. Faltan formularios y peticiones ambiguas. |
| 10 | Reposo y actividad | Cumplido | Small con Qwen, 2.954 MiB de RAM tras calentamiento, 5.153 MiB de pico global, 3.062 MiB de VRAM por PID en reposo y durante los turnos. Reposo breve. |
| 11 | Latencia de una conversación completa | Parcial | Con Small y Qwen la mediana de dos turnos fue 1,082 s hasta obtener los WAV. Falta un recorrido de principio a fin hasta el borrador, con corrección y confirmación. Sin pausas humanas, red o reproducción. |
| 12 | Energía por conversación | Parcial | Energía bruta estimada de la tarjeta. Falta CPU, resto de máquina, móvil y conversación larga. |
| 13 | Cuellos de botella | Cumplido | La petición de audio ocupa el 61,5 % del tiempo acumulado de los turnos con Small y Qwen. Probar prioridad de lectura local. |
| 14 | Hardware mínimo y recomendado | Pendiente | Una T4 de 15 GiB funcionó en serie. Un pico de 3.062 MiB no demuestra que basten 4 GiB. Faltan comparaciones de hardware y carga sostenida. |
| 15 | Tabla y gráfica | Cumplido | [Revisión cuantitativa](kaggle/revision.csv) y [gráfica para la presentación](kaggle/tiempo_memoria.png). |
| 16 | Conclusiones | Cumplido | Small queda como referencia provisional por sus resultados integrados y menor memoria frente a Turbo. |

## Tres correcciones que afectan a la defensa

1. **Respuesta útil y transcripción exacta son métricas diferentes.** El sistema recuperó el circo incluso con «Bonderland» y «Wunderland». Small sin Qwen reconoció «Wonderland». El laboratorio regeneró audio en cada proceso integrado. No hay huellas que demuestren que los WAV fueron idénticos. No atribuir el cambio a Qwen, que no se invocó en esos turnos. Con doce turnos por variante el p95 por rango más próximo coincide con el máximo.
2. **Turbo no fue más lento en todas las pruebas.** En el audio aislado su p50 fue 245 ms frente a 274 ms de Small. Con Qwen residente, la media de turno subió de 542 a 766 ms. La solicitud del WAV explica aritméticamente 185 de los 223 ms de diferencia, aproximadamente el 83 %. Incluye espera y procesamiento de la petición. Faltan texto de respuesta, duración del WAV y tiempos internos para determinar la causa. Las medianas por turno fueron 461 y 680 ms, respectivamente.
3. **La estimación energética original omitía los bordes de cada sesión.** Se interpoló linealmente el contador acumulado NVML entre las dos muestras que rodean cada extremo. Medianas por sesión de dos turnos, en julios de GPU, sin descontar reposo.

| Configuración | Ventana original | Ventana interpolada |
|---|---:|---:|
| Small | 31,66 | 36,12 |
| Small con Qwen | 32,03 | 34,88 |
| Turbo con Qwen | 62,82 | 68,13 |

La diferencia pequeña entre las dos primeras filas no demuestra ahorro al cargar Qwen. [Detalle por sesión](kaggle/energia_sesiones.csv). Los originales se conservan. Para reproducir la revisión desde la raíz, con Matplotlib instalado, ejecutar `python scripts/revisar_fase1.py data/kaggle19/resultados_fase1.zip docs/limitaciones/fase1/kaggle`.

## Prueba de cierre antes de medir concurrencia

- **Prioridad 1.** Con una T4 y un cliente, usar una sola copia de cada audio, registrar su huella y alternar Base, Small y Turbo con el mismo catálogo, fecha y estado del servidor. Incluir nombres propios, barrios y cifras. Medir exactitud por campo y éxito por guion. Separar repeticiones de rendimiento y diversidad de voces.
- **Prioridad 2.** Recorrer una actividad hasta el borrador sin envío. Añadir una petición ambigua, dictado, corrección y confirmación con datos ficticios. Registrar si se invoca cada ruta de Qwen, el tiempo y si la salida es válida. Si una ruta queda a cero, revisarla con un control dirigido separado. No contar llamadas forzadas como frecuencia natural.
- **Prioridad 3.** Reproducir un mismo texto en Piper, registrar duración del audio y latencia de síntesis. Comparar por separado la generación y la entrega al cliente. Medir energía en bloques largos con contador al inicio y al final. No usar estos julios como precio de producción.

Reservar para la fase 2 el dimensionamiento definitivo según las sesiones correctas en plazo bajo carga. No se ha ejecutado una tanda adicional en GPU durante esta revisión.
