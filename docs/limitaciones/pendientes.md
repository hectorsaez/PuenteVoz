# Registro de límites y pendientes · 19/12/2026

| Fase | Qué queda sin demostrar | Motivo y siguiente prueba |
|---|---|---|
| 1 · Comparación | Base integrada, transcripción con voces variadas y síntesis con texto fijo | [Revisión](fase1/REVISION.md). La tanda T4 ya midió VRAM, GPU, temperatura, RAM y CPU. Falta separar el tiempo interno de síntesis del de la petición. |
| 1 · Modelos | Frecuencia de Qwen en formularios y latencia hasta el borrador | Los controles individuales funcionaron. Cero llamadas a Qwen durante los guiones. Repetir con ambigüedad, dictado y corrección. |
| 1 · Energía y hardware | Consumo del sistema completo y mínimo de hardware | Solo se ha estimado la energía de la tarjeta. Validar equipos y carga sostenida. |
| 2 · Escala | Capacidad de producción, cola exacta, concurrencia de 200 sesiones, varias réplicas y resistencia prolongada | No se pudo abrir un puerto local. ASGI en memoria evita esa dependencia. El almacén limita las sesiones a 100 por defecto. Hacer una prueba de admisión por separado, con telemetría de colas, y sostener la carga al menos 20 minutos con pausas reales. No usar portales públicos. |
| 2 · Audio | Precisión en voces humanas y solución definitiva a la concurrencia | Se repitieron cuatro frases sintéticas. La serialización es solo un control experimental. Comparar workers independientes con una cola limitada, probar varios acentos, WER y exactitud de nombres y cifras. Medir hasta el primer sonido en el cliente y comprobar posibles cruces de audio entre sesiones. |
| 2 · Validación | Éxito del trámite completo y comparación directa con la batería histórica | Cambiaron los recorridos. Acordar qué nombres deben confirmarse, revisar los 120 pasos y ejecutar las dos versiones con idénticos guiones. Los 1.000 casos son secuenciales y simulados. Falta medir casos de formulario complejos bajo concurrencia con Qwen. |
| 3 · Galaxy | Latencia, batería, NPU, memoria y ahorro por dispositivo | Sin teléfono físico conectado para las pruebas, sin medición en Galaxy ni migración de pesos. Ejecutar el protocolo de samsung-accesibilidad.md. La fracción de lectura local del panel es una hipótesis. No se contrató infraestructura externa. |
| 4 · Inclusión | Impacto en autonomía y reducción de consultas | Las fuentes documentan precedentes, no el impacto de PuenteVoz. Falta piloto con mayores y una entidad, tareas alternadas y datos ficticios. |
| Economía | Coste unitario real y margen de venta | Fase 6. Falta una instancia representativa con tarifa verificada, horas ociosas, demanda y gestiones correctas medidas. Dividir el coste total del periodo entre las gestiones correctas. No usar el ritmo de dos turnos como inscripciones por hora. |

No se cambió la aplicación desplegada ni se realizó ninguna inscripción. Los resultados son locales a la rama y no se han publicado en GitHub. El panel se comprobó en sus cálculos y datos, sin prueba visual en un Galaxy.
