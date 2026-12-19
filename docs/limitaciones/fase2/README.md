# Fase 2 · ¿Cuántas personas reciben una respuesta útil a tiempo?

**Objetivo provisional de ingeniería.** Que al menos el 95 % de los turnos previstos entregue la respuesta correcta para su sesión en 2 s o menos, sin cruces de identificador o revisión. Contabilizar los errores y los turnos perdidos como incumplimientos. Mostrar también 1 y 3 s para ver cuánto depende el resultado del umbral elegido. Un cruce de sesión obliga a investigar antes de seguir, aunque el porcentaje sea alto.

## Qué respalda la investigación

[Cao y colaboradores](https://doi.org/10.1080/10447318.2024.2348225) estudiaron la activación del asistente y el diálogo por separado. La satisfacción y comodidad de las personas mayores disminuyeron al aumentar el tiempo de respuesta durante el diálogo. [Un estudio con 17 participantes de 61 a 86 años](https://doi.org/10.1007/s12369-026-01407-w) registró una reducción de la mediana de 9,8 a 4,7 s y una subida de usabilidad de 56,2 a 66,9 puntos. Cambiaron también el reconocimiento y la gestión de turnos, por lo que la mejora no se puede atribuir solo a la espera. Ninguno demuestra que los usuarios de PuenteVoz abandonen a los 2 s.

**Validación pendiente.** Con consentimiento y datos ficticios, alternar tres tiempos hasta el primer sonido útil (1, 2 y 3 s), en orden contrabalanceado, manteniendo iguales las respuestas y la voz. Registrar el tiempo observado desde que la persona acaba de hablar, las repeticiones antes de la respuesta, los abandonos, la necesidad de ayuda y la satisfacción tras cada condición. Distinguir la señal «te he oído» del contenido útil. Separar el piloto con personas mayores de la evaluación con personas ciegas y recoger necesidades que se solapen. El laboratorio mide hasta el WAV completo dentro del servidor. Faltan red, detección del fin del habla y reproducción.

## Evidencia local y pregunta de la prueba

En el Mac, solo texto, 0 de 160 turnos superaron 2 s con 20 sesiones, 105 de 400 con 50 y 469 de 800 con 100. Con texto de entrada y voz de salida, 21 de 32 superaron 2 s con ocho sesiones. Son ráfagas distintas. No extrapolar a voz completa ni a capacidad comercial. [Datos originales](../resumen.csv).

## Diseño y ejecución

1. Abrir PuenteVoz_Fase2_Kaggle.ipynb cuando haya terminado la fase 1. Reutilizar puentevoz_fase1.zip como único dataset del proyecto. Internet activo. Para comparar, utilizar dos GPU iguales. Iniciar una sesión limpia si quedaron modelos cargados.
2. La configuración elegida es Whisper Small con Qwen NF4 y el adaptador LoRA disponibles. En [fase 1.5](../fase15/kaggle/README.md) Small y Turbo resolvieron los mismos tres guiones sintéticos de seis evaluables. Small tardó menos en transcribir esta batería. Se mantiene la fecha de prueba del catálogo y se generan cinco WAV una sola vez. Las réplicas verifican su huella antes de utilizarlos.
3. Ejecutar Run All con las dos T4. Primero se mide una réplica y después dos. Un turno a la vez por GPU, reparto de sesiones fijo y equilibrado entre guiones. Los valores son propios de esta estrategia. La memoria se informa por réplica, sin sumar tarjetas. La espera en cola se distingue del tiempo de servicio. El primer turno también incluye crear la sesión.
4. Descargar resultados_fase2.zip, incluso si hay algún fallo. Revisar ejecucion.log, resumen.csv, umbrales.csv y concurrencia.png. El umbral exploratorio es el último nivel consecutivo con el 95 % o más de turnos previstos correctos dentro de 2 s, sin excepciones ni discrepancias de ID o revisión. Una respuesta ausente cuenta en el denominador. No se puede deducir capacidad sostenida de las ráfagas.

### Tanda del 19 de diciembre · 1.291 sesiones previstas en total

| Escenario | Sesiones con 1 GPU | Sesiones con 2 GPU | Pregunta |
|---|---:|---:|---|
| Voz completa | 386 | 382 | ¿Cuándo deja de cumplirse el objetivo en consultas de circo y yoga? |
| Sin Piper | 172 | 168 | ¿Qué parte del tiempo del servidor se podría evitar? Falta sumar la lectura local. |
| Ambigua | 45 | 42 | ¿Cuánto tarda en pedir una aclaración? Verificar las llamadas espontáneas de Qwen. |
| LoRA | 48 | 48 | ¿Cómo cambia la espera al añadir una extracción directa por cada cuatro sesiones? |

Las consultas usan dos turnos y las ambiguas uno. El ensayo de voz usa 1, 2, 3, 4, 5, 6, 8, 12, 16, 32, 50 y 100 clientes, desde 2 con dos GPU. Cuatro ráfagas hasta 8, dos hasta 32 y una por nivel a 50 y 100. El escenario sin Piper llega hasta 16, el ambiguo hasta 8 y el control LoRA usa 4 y 8. Son pruebas sintéticas con un solo audio por frase y API en memoria. El formulario y la corrección del nombre siguen pendientes como pruebas funcionales. No extrapolar a 1.000 usuarios. Repetir alrededor del umbral y sostener la carga antes de dimensionar.

**Verificación local.** Se simuló la coordinación de procesos, el reparto, la agregación y un turno ausente. Se generaron los cinco audios con Piper. La ejecución en Kaggle se completó el 19 de diciembre. [Consultar resultados y límites](kaggle/README.md).

**Arquitectura de despliegue propuesta.** Un distribuidor asignaría cada nueva sesión a la réplica con menor espera prevista y mantendría su afinidad. Estimar la demora con los tiempos recientes de servicio y la cola actual. Si la espera prevista más el procesamiento supera el presupuesto, ofrecer aviso y reintento sin duplicar la petición. Limitar a un turno pendiente por sesión y descartar peticiones canceladas. El cuaderno usa reparto alterno para aislar el efecto de añadir hardware. Quedan por probar la admisión dinámica y el procesamiento por lotes de consultas independientes de BETO y E5. [NVIDIA, ejecución concurrente](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/model_execution.html) y [agrupación de solicitudes](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/tutorials/Conceptual_Guide/Part_2-improving_resource_utilization/README.html).

**Frase para la presentación.** «Si cien personas preguntan a la vez, ¿cuántas reciben la respuesta correcta a tiempo? Hemos medido esa proporción porque una respuesta rápida que pierde la actividad tampoco ayuda».
