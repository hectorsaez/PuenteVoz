# Fase 1.5 · Resultados del 19 de diciembre de 2026

[Comparativa](comparativa.csv) · [Diseño de la prueba](../README.md)

Las tres ejecuciones terminaron en una T4. Las huellas de los 18 audios sintéticos coinciden entre modelos. Se verificaron 63 sesiones sintéticas, 21 de referencia y, por separado, 18 grabaciones de un único identificador de voz humana. No se puede comparar por edades ni atribuir a personas reales los fallos de los formularios simulados.

## Decisión provisional

Mantener Small como referencia de rendimiento. Turbo cometió un error de palabra menos en 108 palabras humanas (19 frente a 20). Ambos acertaron literalmente 12 de 18 frases. Base acertó 5. Con los 18 WAV sintéticos repetidos tres veces, Small tardó 152 ms de mediana en transcribir y Turbo 210 ms. El resultado depende del audio utilizado. Las 54 inferencias por modelo no equivalen a 54 voces.

| Guion sintético | Base | Small | Turbo |
|---|---:|---:|---:|
| Circo y dirección | 0/3 | 3/3 | 3/3 |
| Yoga y zona | 3/3 | 3/3 | 3/3 |
| Denegación del permiso | 0/3 | 3/3 | 3/3 |
| Borrador sencillo | 0/3 | 0/3 | 0/3 |
| Corrección del código | 0/3 | 0/3 | 0/3 |
| Dictado libre | 0/3 | 0/3 | 0/3 |

La prueba se detiene al primer desvío. Base perdió el circo al inicio. Small reconoció «Nete» y Turbo «Nerte» al oír «Marta». Los nueve intentos de borrador de cada uno se detuvieron ahí. Por tanto, ni la corrección del código por voz ni la confirmación final quedaron evaluadas en esos recorridos. El fallo de Base en denegación tampoco demuestra que ignore el rechazo.

Con texto de referencia, cada configuración superó 5/6 guiones. El dictado largo del código postal devolvió dato_no_valido sin invocar LoRA. Hay que revisar las reglas de activación del extractor manteniendo la validación de cifras. La frase contiene «si no me equivoco», una expresión de duda. Conviene acordar si se espera confirmación o repetición y añadir una versión sin duda antes de calificarla como fallo del producto.

## Medición y límites

- Los modelos Small y Turbo transcribieron los códigos sintéticos como 46010 y 46011 en todas las repeticiones aisladas. La tasa de error por palabra compara palabras con cifras y penaliza la representación. Para voces humanas el CSV registra recuentos, sin transcripción ni valor normalizado. No se puede corregir retrospectivamente su WER ni verificar esas cifras.
- La petición ambigua se excluye del acierto. En las nueve sesiones de audio de ese tipo, Qwen intervino y el turno tardó entre 2,62 y 2,78 s. En los demás guiones no se registraron llamadas naturales. Se cumplieron los 12 controles directos de cada ruta de Qwen sobre ejemplos repetidos. No equivalen a una integración de dictado exitosa.
- Piper tardó 257, 258 y 256 ms de mediana con la misma frase en los tres procesos. No se observa una penalización importante de Turbo en este control. Los bloques de energía incluyen fallos y la petición ambigua. No representan energía por trámite completado.
- Antes de probar escala, comparar «Marta» y «Me llamo Marta» con distintos hablantes, comprobar el valor guardado y ensayar una corrección. Evaluar por separado los códigos postales en cifras y palabras, y añadir una prueba que empiece en el campo del código para que el nombre no bloquee el diagnóstico. Mantener el guion original como referencia.
