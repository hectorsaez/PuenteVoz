# Fase 1.5 · Validación complementaria

[Cuaderno de Kaggle](../../../notebooks/PuenteVoz_Fase15_Kaggle.ipynb) · [Control local](control_cpu.jsonl)

Usar Internet, una T4 y el dataset privado puentevoz_fase1.zip. Si se seleccionan dos T4 se usa la primera en serie para evitar diferencias de tarjeta y competencia por CPU. El cuaderno incorpora los dos CSV de compatibilidad. Ejecutar Run All y descargar resultados_fase15.zip desde Output. El cuaderno guarda resultados parciales por modelo.

## Qué se ha probado

En CPU, con el texto correcto inyectado en el canal de dictado y sin Whisper, Qwen ni síntesis, pasaron 5 de 6 guiones evaluables. Se verificaron la dirección, la búsqueda de yoga, el borrador, la corrección de 46010 a 46011 y la negativa a usar los datos. El dictado libre de un código postal dentro de una frase no llegó a la confirmación. La petición ambigua se observa sin asignarle una respuesta correcta única. Formularios simulados y fecha fija. Se generaron los 18 WAV y se comprobó el resumen local. La ejecución CUDA sigue pendiente.

## Lectura del ZIP

- **por_guion.csv y sesiones.csv** separan la entrada de referencia de la entrada de voz. Por cada modelo hay siete guiones de referencia y 21 sesiones de voz, de las que 18 tienen objetivo evaluable. Las duraciones de éxito deben compararse dentro del mismo guion. Un fallo detiene la sesión. La duración incluye crear y borrar la sesión y la generación de las respuestas, sin reproducción, red ni pausas humanas.
- **turnos.csv** registra el reconocimiento, la síntesis, la duración del WAV y las llamadas a Qwen. Si falla también la referencia, revisar el diálogo antes de culpar a Whisper. Las llamadas directas de qwen_directo.csv comprueban disponibilidad y quedan fuera de la tasa natural.
- **stt.csv y piper.csv** usan los mismos audios o texto fijo en cada proceso. Las repeticiones miden variabilidad de ejecución. La tasa de error por palabra penaliza diferencias entre cifras y palabras, por lo que también se comprueban valores finales en el borrador.
- **energia.csv** recoge los contadores brutos NVML por bloque, con reposo separado. Si falta el contador, dejar la energía sin estimar. Los fallos tempranos reducen la carga. No interpretar la energía de la tarjeta como consumo total ni el pico de PyTorch como VRAM completa.

## Grabaciones opcionales

Sin archivos extra la prueba usa Piper en español. Para evaluar otras voces, aportar únicamente grabaciones consentidas con los datos ficticios del guion, en un dataset privado, por ejemplo voces_pv15/V01/circo.wav. Se permiten subconjuntos, WAV mono PCM de 16 kHz recomendado. Las grabaciones humanas se analizan solo para precisión de transcripción. No se incluyen los audios en el ZIP de resultados.

- circo.wav — Quiero ir al circo Wonderland en Valencia
- lugar.wav — ¿Dónde es?
- yoga.wav — Quiero hacer yoga
- zona.wav — Me da igual
- acepto.wav — Sí, quiero apuntarme
- abrir.wav — Abre el formulario
- permiso.wav — Sí, autorizo
- nombre.wav — Marta
- cp.wav — Cuatro seis cero uno cero
- no.wav — No
- bien.wav — Cuatro seis cero uno uno
- si.wav — Sí
- dificil.wav — Si no me equivoco, el código que tengo apuntado es cuatro seis cero uno cero
- duda.wav — Quiero hacer algo de eso que hacen en el centro, pero no recuerdo el nombre
- barrio.wav — Busco un taller de pintura en Benimaclet
- barrio2.wav — Quiero hacer yoga en Russafa
- fecha.wav — El veintiocho de diciembre a las cuatro y media de la tarde
- lectura.wav — He encontrado una actividad en Valencia. ¿Quieres que te lea la dirección y el horario?
