# Fase 3 · ¿Qué gana quien sigue necesitando voz del servidor?

[Resumen de las 24 combinaciones de carga y ruta](resumen.csv) · 19 de diciembre de 2026

Con ocho sesiones simultáneas, al delegar seis lecturas, el servidor preparó el audio de las dos restantes en dos segundos o menos en 38 de 40 turnos. Sin delegar ninguna, lo logró en 35 de 160. El efecto se mantiene al comparar exactamente los mismos puestos de la ráfaga, guiones y repeticiones.

## Solo turnos que reciben audio del servidor

| Sesiones simultáneas | P95 con 0 % local | P95 con 75 % local | En 2 s con 0 % local | En 2 s con 75 % local |
|---|---:|---:|---:|---:|
| 8 | 3,89 s | 1,86 s | 35/160 | 38/40 |
| 12 | 5,60 s | 2,28 s | 25/240 | 49/60 |
| 16 | 7,41 s | 3,21 s | 28/320 | 34/80 |

En la comparación emparejada se seleccionaron del escenario centralizado solo los turnos que seguían recibiendo WAV con un 75 % de delegación. Los aciertos en plazo pasaron de 7 a 38 sobre 40, de 4 a 49 sobre 60 y de 7 a 34 sobre 80, respectivamente. El WAV estuvo listo antes en 168 de 180 pares. La secuencia de llegada del segundo turno puede cambiar cuando cambia la duración del primero.

## Alcance

Dos T4, diez ráfagas por condición, cinco niveles de delegación y tres tamaños de grupo. Se verificaron 1.800 sesiones y 3.600 turnos sin errores en los controles de guion o identificadores. Se reprodujeron las 24 filas del resumen desde los registros. Los cinco WAV coinciden con la fase 2.5. La carga solo utilizó circo y yoga, sin llamadas a Qwen.

Con todas las lecturas delegadas y 16 sesiones, los 320 turnos llegaron a texto en dos segundos. El p95 fue de 1,708 s. Sumar 250 ms fijos por turno dejaría 315/320 dentro del plazo. Es una simulación. Falta medir la demora variable de red, el inicio audible, la calidad de las voces y los reintentos. Con delegación total no queda grupo de voz remota.

La medición termina cuando el servidor tiene listo el texto o el WAV. El 95 % con ocho sesiones y seis lecturas delegadas corresponde únicamente a los turnos de voz remota. La prueba no acredita capacidad sostenida, inscripciones completas ni una ventaja exclusiva de Samsung.
