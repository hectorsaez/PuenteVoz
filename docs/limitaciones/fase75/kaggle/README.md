# Fase 7.5 · Apertura simultánea de una convocatoria

20 de diciembre de 2026 · [Carga](resumen.csv) · [Admisión](admision.csv) · [Espera acumulada](colas.csv) · [Notebook](../../../../notebooks/PuenteVoz_Fase75_Kaggle.ipynb)

Se verificó la integridad del ZIP, las cinco huellas de audio y los 150 registros de réplica. Se recalcularon las 90 filas de carga y los recuentos de 10 controles de admisión. Los tiempos se miden desde el instante común programado hasta disponer del WAV o del texto en el servidor. La lectura local se simuló omitiendo la síntesis. Sin red, móvil ni envío de formularios.

## Aceptar peticiones y responder a tiempo

El control de admisión abre sesiones y las mantiene abiertas sin inferencia. Con 256 solicitudes, una réplica admitió 100 y rechazó 156. Dos admitieron 200 y rechazaron 56 con HTTP 503. El límite es de 100 sesiones por réplica de la API.

El ensayo de carga añade una cola previa que permite hasta 64 sesiones abiertas por réplica. Un turno de IA se procesa a la vez por GPU y la síntesis tiene su propia cola. Las peticiones comparten instante de llegada, pero las inferencias esperan su turno. Se completaron 8.928 de 8.928 consultas de un turno, sin rechazos ni discrepancias de identificación. Hubo 3.276 llamadas a Qwen. Solo una de 90 configuraciones logró el 95 % de respuestas correctas en dos segundos. Con 16 consultas sencillas, dos GPU y toda la voz delegada, las 16 llegaron a texto en plazo (P95 de 1,86 s).

## P95 del servidor para 256 peticiones simultáneas

| Consultas ambiguas | 1 T4 centralizada | 2 T4 centralizadas | 2 T4 y 75 % local | 2 T4 y 100 % local | Reducción al delegar toda la voz con 2 T4 |
|---|---:|---:|---:|---:|---:|
| 0 de 256 | 122,39 s | 104,62 s | 45,27 s | 27,63 s | 73,6 % |
| 26 de 256 | 162,00 s | 125,54 s | 76,76 s | 61,38 s | 51,1 % |
| 256 de 256 | 696,09 s | 378,39 s | 351,45 s | 340,39 s | 10,0 % |

Con todas las consultas ambiguas, pasar de una a dos réplicas centralizadas redujo el P95 un 45,6 %. Con dos GPU y lectura local total, la primera respuesta tardó 2,78 s, la mediana 178,55 s y la última 361,00 s. La espera acumulada representó el 98,44 % del tiempo agregado de respuesta. Se calcula sumando los intervalos de entrada y cola de IA y voz sobre la suma de las latencias individuales. La entrada incluye la planificación de las tareas y la espera anterior a abrir sesión.

El control sencillo posterior al vaciado respondió correctamente en las 90 configuraciones. La mayor latencia de esas sondas fue 853 ms. Es una comprobación puntual tras el pico. El máximo de RAM muestreado fue 3.697 MiB por proceso y el de memoria asignada por PyTorch fue 3.133 MiB por GPU.

Cada combinación se probó una vez en orden fijo, con tres peticiones sintéticas repetidas. El porcentaje de consultas ambiguas se redondeó al entero más próximo. Los percentiles de una ráfaga no representan una garantía de servicio ni son directamente comparables con los turnos escalonados de la fase 3.5. La cola previa pertenece al ensayo.
