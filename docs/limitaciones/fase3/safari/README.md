# Lectura local en Safari · 19 de diciembre de 2026

[93 mediciones](mediciones.csv) · [Prueba de servidor](../kaggle/README.md)

Las tres pruebas terminaron con una voz marcada como local, desconexión declarada y valoración de inteligibilidad favorable. Se comparó la misma secuencia en cada equipo. El saludo inicial se separó de seis frases repetidas cinco veces. Los percentiles de inicio usan rango más próximo sobre 30 observaciones. El tiempo total del CSV incluye la lectura completa.

| Equipo declarado | Safari | Voz | Saludo | P50 | P95 |
|---|---|---|---:|---:|---:|
| Mac M1 | 27.2 | Mónica, es-ES | 1 ms | 4 ms | 5 ms |
| iPhone 17 | 27.2 | Mónica, es-ES | 2 ms | 4 ms | 6 ms |
| iMac i5 | 17.6 | Diego, es-AR | 358 ms | 37 ms | 40 ms |

El reloj se detiene cuando Safari comunica el inicio de la locución. La salida por el altavoz puede llegar después. El saludo es una única observación con una frase distinta. No permite estimar un arranque en frío típico. Cambian la voz y el navegador en el iMac. Para aislar esas diferencias conviene repetir con Mónica si está disponible y medir el primer sonido mediante grabación externa. No se usaron Galaxy ni se evaluó la comprensión con personas mayores.

## Sensibilidad al retraso adicional

Con 16 sesiones y delegación total, 304 de los 320 turnos deben llegar en dos segundos para cumplir el 95 %. El tiempo hasta texto del turno 304 ordenado fue 1.707,94 ms. Quedan 292,06 ms para toda demora adicional si fuese constante. Se sumó a cada uno de los 320 tiempos el P95 de inicio de cada equipo como valor fijo y una demora hipotética adicional de transporte y cliente.

| Demora adicional aparte del inicio | Mac M1 | iPhone 17 | iMac i5 |
|---|---:|---:|---:|
| 100 ms | 320/320 | 320/320 | 320/320 |
| 250 ms | 314/320 | 314/320 | 305/320 |
| 300 ms | 302/320 | 301/320 | 291/320 |

Esta simulación comprueba la sensibilidad al retraso. La red, la captura y la salida acústica reales siguen pendientes. No se han emparejado observaciones reales de extremo a extremo. La prueba de Kaggle solo incluye circo y yoga en ráfagas.
