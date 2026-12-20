# Fase 1 · ¿Cuánto cuesta entender una frase?

[Revisión de los 16 objetivos y corrección de energía](REVISION.md)

19 de diciembre de 2026 · MacBook Air M1, 8 GB de memoria unificada, CPU. Prueba local sin red.

**Small tardó 2,55 veces lo que tardó Base en transcribir el mismo audio.** El último resultado de Base fue «Quiero ir al Fisco, Wondarlán de Valencia». Small devolvió «Quiero ir al Cisco, Wonderland en Valencia». Small recuperó el nombre de la actividad, aunque ambos confundieron «circo». Es una pista para elegir qué probar con usuarios, insuficiente para estimar la precisión general.

## Componentes aislados

| Modelo | Carga (s) | P50 (ms) | P95 (ms) | RSS previo (MiB) | Pico RSS hasta terminar la carga (MiB) | Pico RSS global (MiB) | CPU media en núcleos equivalentes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Whisper Small | 3,24 | 1.509,04 | 1.610,75 | 269,8 | 1.272,6 | 1.327,8 | 1,00 |
| Whisper Base | 1,02 | 592,53 | 697,14 | 269,5 | 675,6 | 721,4 | 0,98 |
| Piper | 0,38 | 66,12 | 76,56 | 255,0 | 371,9 | 461,8 | 3,97 |
| BETO | 2,44 | 29,26 | 30,59 | 197,3 | 369,6 | 649,7 | 1,00 |
| E5-small | 1,17 | 10,31 | 12,94 | 429,6 | 883,1 | 906,2 | 0,99 |

Una carga por proceso, un calentamiento y 20 repeticiones de «Quiero ir al circo Wonderland en Valencia». Piper generó el WAV usado en ambas transcripciones. Percentiles por rango más próximo. Los tiempos de carga incluyen la inicialización de dependencias diferidas. Los picos incluyen intérprete y librerías, por lo que sumarlos sobreestimaría el consumo conjunto. CPU media = segundos de CPU del proceso divididos por segundos transcurridos en las 20 inferencias. PyTorch usa un hilo, Piper puede usar varios. Los datos originales están en los JSONL de esta carpeta.

## Reproducción

Con las dependencias y variables del [laboratorio](../README.md), desde la raíz del proyecto y con un directorio nuevo para los resultados.

```bash
OUT=$(mktemp -d)
for m in piper beto e5 base small; do
  python scripts/perfil_aislado.py "$m" "$OUT/frase.wav" > "$OUT/$m.jsonl" || break
done
python scripts/medir_limites.py voz --whisper small --niveles 1 --repeticiones 6 --instrumentar > "$OUT/sesiones.jsonl"
```

## Sesiones de voz con Whisper Small

Los 12 turnos cumplieron las comprobaciones previstas. Tres repeticiones por guion y un cliente. Mediana de 1,48 s por turno y 3,10 s por sesión de dos turnos, incluida la obtención de la respuesta en WAV. La API se ejecutó en memoria, sin red, reproducción, pausas humanas, portal ni Qwen. Los audios de esta tanda se generaron de nuevo. Aquí Small sí transcribió «circo» correctamente. El criterio de éxito comprueba la respuesta funcional, no exige una transcripción literal.

| Guion | Whisper | BETO | E5 | Piper | Mediana de sesión |
|---|---:|---:|---:|---:|---:|
| Circo y dirección | 2 | 1 | 2 | 2 | 3,37 s |
| Yoga y zona indiferente | 2 | 1 | 1 | 2 | 2,84 s |

Llamadas por sesión. Para BETO y E5 se cuentan ejecuciones del codificador BERT, identificadas por su dimensión de 768 y 384. La solicitud del WAV ocupó el 10,7 % del tiempo acumulado de los turnos. El resto incluye transcripción, diálogo y otras operaciones. Para priorizar la optimización probaría primero el reconocimiento de voz con nombres propios y grabaciones humanas.

Tras calentar, el RSS en cinco segundos de reposo osciló entre 2.377,7 y 2.395,7 MiB. El pico global fue 2.395,7 MiB (2,34 GiB). El RSS al terminar cada sesión varió entre 1.931,2 y 2.170,3 MiB. La residencia en memoria puede variar con la presión del sistema. Este pico no establece el mínimo de RAM necesario.

## Límites pendientes

El Mac no expone Metal ni CUDA y quedaban 1,5 GiB de disco. Se excluyeron Turbo y Qwen para evitar paginación excesiva. Los tensores de Qwen en FP32 requerirían unos 5,75 GiB solo en pesos, calculados a partir de las dimensiones del archivo local. Falta medir ambos modelos y el sistema completo, la VRAM total y por proceso, el uso de GPU y la energía. El script aislado permite ensayar en NVIDIA con --cuda y registra memoria de PyTorch, que excluye otras reservas. La opción qwen compara generación sin y con adaptador. Falta comprobar su frecuencia en trámites con formularios. No se ha ejecutado la variante CUDA.
