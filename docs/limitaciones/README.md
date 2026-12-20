# PuenteVoz · Limitaciones y defensa del producto

[Guía de las siete fases, guion y preguntas del jurado](guia_defensa.md) · [Simulador final](fase7/simulador.html) · [Estado de los objetivos](estado_revision.md)

El contenido siguiente recoge la investigación inicial. Para la presentación, consultar los resultados posteriores enlazados en la guía.

## Investigación inicial de las fases 1 a 4

[Revisión de los 16 objetivos y corrección de energía](fase1/REVISION.md)

18 de diciembre de 2026 · Rama presentacion-limitaciones · Base 8ac92d5. Las modificaciones afectan al laboratorio y al validador. El servidor de producción conserva su comportamiento.

[Panel interactivo](panel.html) · [Mediciones CSV](resumen.csv) · [Samsung, precedentes y guion](samsung-accesibilidad.md) · [Pendientes](pendientes.md)

**Para el jurado.** «Al pasar de 50 a 100 clientes, el tiempo de respuesta de los turnos más lentos casi se duplicó, aunque todas las consultas de texto de la prueba terminaron bien. Con el audio encontramos un problema distinto. Hacer que las transcripciones esperasen su turno eliminó las excepciones en nuestro ensayo. Aun así, el sistema podía entender mal una palabra y perder la gestión. Por eso medimos por separado cuánto tarda, si responde y si resuelve la tarea».

## 1 · Perfil computacional

[Ampliación del 19 de diciembre · Perfiles aislados y sesiones con Whisper Small](fase1/README.md)

MacBook Air M1, ocho núcleos, 8 GB de memoria unificada. CPU, un hilo interno de PyTorch y concurrencia por sesiones. Otros procesos y bibliotecas como ONNX Runtime pueden usar más hilos. Ejecución con modelos locales, sin navegación externa. El entorno no expone Metal. No se cargó Qwen. La escasez de espacio libre, entre unos 350 MiB y 1,4 GiB, y la presión de memoria pueden afectar a la velocidad. No usar estos tiempos para presupuestar una GPU.

Mediciones de [perfil.jsonl](perfil.jsonl). Un calentamiento y diez repeticiones por prueba. El p95 de diez valores por rango más próximo es el máximo. El tiempo de CPU suma el trabajo del proceso en los diez ensayos y puede superar el tiempo de reloj.

| Operación | P50 ms | P95 ms | CPU acumulada s |
|---|---:|---:|---:|
| Whisper Base, transcribir WAV sintético | 646,08 | 1.202,65 | 7,022 |
| Piper, sintetizar frase de entrada | 96,27 | 138,34 | 4,042 |
| BETO, clasificar petición | 27,43 | 29,58 | 0,277 |
| E5-small, codificar una consulta | 9,89 | 12,13 | 0,100 |
| Regla de validación numérica de 46010 | 0,01 | 0,01 | <0,001 |

La frase de prueba fue «Quiero ir al circo Wonderland en Valencia». El texto devuelto por Whisper Base alteró el nombre. El tiempo de Piper depende de la longitud de la respuesta. No sumar medianas de componentes para estimar la latencia completa. La generación de las cuatro muestras de audio precede a la medición de Piper.

Pico RSS del proceso en texto de **1.292,7 MiB**, en texto con salida Piper de **1.572,4 MiB** y en voz Base en serie de **1.649,6 MiB**. RSS es memoria residente, varía por paginación y reutilización. En el JSON se indica el antes y después de cada carga. Los pesos mapeados pueden hacerse residentes solo al inferir. No se puede atribuir esa diferencia en exclusiva a cada modelo ni sumar RAM y VRAM en este Mac.

## 2 · Escalabilidad y fiabilidad

HTTPX contra FastAPI por ASGI en memoria, un proceso. Sin puertos, red, reproducción, micrófonos ni solicitudes municipales. Fecha del catálogo fijada en el 10/12/2026. Alternamos dos guiones de dos turnos, pedir el circo y preguntar por su dirección, o pedir yoga y aceptar cualquier zona después de que se solicite ubicación. Se comprueba la presencia de Wonderland y Baroja o los motivos pedir_ubicacion y plazo_cerrado, además del identificador y número de revisión. No son inscripciones completas. Concurrencia significa clientes lanzados juntos, no inferencias que hayan empezado simultáneamente.

| Clientes simultáneos | Texto p95 | Texto y Piper p95 | Voz Base en serie p95 |
|---:|---:|---:|---:|
| 1 | 0,067 s | 0,357 s | 0,774 s |
| 2 | 0,103 s | 0,539 s | 1,379 s |
| 4 | — | 1,093 s | 2,516 s |
| 5 | 0,238 s | — | — |
| 8 | — | 6,453 s | 5,239 s |
| 10 | 0,499 s | — | — |
| 20 | 1,038 s | — | — |
| 50 | 2,633 s | — | — |
| 100 | 5,081 s | — | — |

- **Ráfagas de texto.** Cuatro repeticiones por nivel, 752 de 752 sesiones correctas. Con el objetivo exploratorio de p95 menor de 3 s, 50 fue el mayor nivel ensayado que pasó. No se midieron niveles entre 50 y 100. El almacén admite por defecto 100 sesiones activas, un límite de configuración distinto del rendimiento.
- **Carga sostenida corta.** Dos lotes de 10 clientes × 12 sesiones con una pausa de 1 s entre turnos. 240/240 correctas en 31,064 s sumados, p95 de 416 ms. No representa una jornada ni un patrón humano validado.
- **Texto con respuesta hablada.** Dos repeticiones por nivel y 30/30 correctas. El cerrojo de Piper serializa la síntesis. A ocho clientes la latencia se disparó. La cola, la longitud del audio y la presión de memoria pueden influir. No se aisló la contribución de cada causa.
- **Audio sintético de entrada y salida.** Dos repeticiones por nivel. Sin protección, las dos sesiones individuales respondieron y las 28 concurrentes acabaron con excepciones. En [voz.jsonl](voz.jsonl) se registraron 23 errores de dimensiones vacías y 5 de capa Linear. Con un bloqueo de laboratorio solo alrededor de la transcripción se obtuvieron 30/30 respuestas completas sin excepción, pero 0/30 sesiones pasaron ambos turnos. «Me da igual» se transcribió como «Mede igual». Son cuatro frases de una misma voz sintética repetidas, insuficientes para estimar precisión poblacional. No afirmar que toda versión de Whisper falla con dos usuarios. No se modificó el servicio real.
- **Interpretación.** Las latencias se calculan sobre turnos que devolvieron respuesta, excluyendo el calentamiento. En voz llegan hasta recibir el WAV completo. No se imputa tiempo cero a excepciones. Una transcripción incorrecta cambia la respuesta y su longitud. Por eso no cabe concluir que añadir Whisper acelera Piper. No hubo discrepancias de ID o revisión en los turnos devueltos. Eso no certifica el aislamiento completo de datos.

### Contraste con Whisper Small

Con la transcripción en serie y los mismos dos guiones, Small cumplió 6 de 6 repeticiones frente a 0 de 6 con Base en niveles de 1 y 2 clientes. Con dos clientes, el p95 pasó de 1,38 a 3,35 segundos (ocho turnos por modelo). Pico del proceso Small de 1.851,4 MiB. Se reconoció «Bonderland» en lugar de «Wonderland», pero el catálogo permitió responder con la ficha esperada. La prueba evalúa la resolución del guion, no la transcripción literal. Las mediciones se realizaron en momentos distintos y con diferente presión de memoria. No inferir una tasa general de éxito. Ver [small.jsonl](small.jsonl).

### Prueba funcional con 1.000 diálogos sintéticos

Se ejecutó el validador del proyecto con el portal simulado y el catálogo del 17/12/2026, 25 familias y 8.120 pasos. El clasificador memoriza inferencias repetidas en este validador. No usar sus tiempos para dimensionar el servidor. [Resumen](dialogos.json) y [desglose](desglose.json).

| Conjunto | Cumplen todas las expectativas | Pasos |
|---|---:|---:|
| Desarrollo | 694/800 (86,75 %) | 6.496 |
| Reserva | 150/200 (75 %) | 1.624 |
| Total | 844/1.000 (84,4 %) | 8.120 |

El [resultado histórico](../humanizacion-dialogo-1000.md) de 900/1.000 utilizaba 8.800 pasos. Cambiaron los guiones y el flujo de apertura. No presentar la diferencia de 56 como deterioro demostrado ni el 90 % como resultado de la rama actual.

El primer incumplimiento de 79 de los 156 guiones fallidos fue la confirmación de datos. En el total de pasos, las 120 comprobaciones de confirma_dato exigían espera_confirmacion_dato. En 79 se pasó a espera_dato sin motivo de error, en 40 a espera_dato con dato_no_valido y en una se volvió al inicio. El [gestor](../../services/orchestrator/src/orquestador/gestor.py) acepta algunos nombres literales sin confirmación y pide el siguiente campo. El [evaluador](../../scripts/validar_dialogo_multiturno.py) aún exige esa confirmación. Revisar el contrato antes de recalificar, sin sumar aciertos retroactivamente.

## 3 y 4 · Decisión de diseño

Priorizar la lectura en el terminal, ya contemplada como alternativa en Android. En el [panel](panel.html) se puede cambiar el número de usuarios, turnos y proporción de lecturas locales. La simulación cuenta solicitudes remotas. El [estudio de dispositivos y accesibilidad](samsung-accesibilidad.md) incluye tres terminales de referencia, un perfil independiente de Qualcomm, la cronología con fuentes y un guion oral. No se atribuye al ecosistema Samsung una reducción de coste no medida.

## Reproducción desde la raíz

Requiere Python 3.12 y las dependencias del proyecto, los paquetes de datasets/voz/requirements_stt.txt y datasets/recomendacion/requirements.txt, psutil, piper-tts, httpx y los pesos locales de BETO, E5-small, Whisper Base o Small, Piper es_ES-davefx-medium y data/resumen_benchmark.json. Usar un entorno preparado y con espacio libre. En esta máquina se reutilizaron dependencias de la caché de uv. Los JSON incluyen versiones. La batería de 1.000 casos usa un fichero nuevo para evitar sobrescribir trazas.

```bash
export PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
OUT=$(mktemp -d)
python scripts/medir_limites.py perfil --repeticiones 10 > "$OUT/perfil.jsonl"
python scripts/medir_limites.py texto --niveles 1,2,5,10,20,50,100 --repeticiones 4 > "$OUT/texto.jsonl"
python scripts/medir_limites.py texto --niveles 10 --repeticiones 2 --rondas 12 --pausa 1 > "$OUT/sostenido.jsonl"
python scripts/medir_limites.py salida --repeticiones 2 > "$OUT/salida.jsonl"
python scripts/medir_limites.py voz --repeticiones 2 > "$OUT/voz.jsonl"
python scripts/medir_limites.py voz --serie --repeticiones 2 > "$OUT/serie.jsonl"
python scripts/medir_limites.py voz --serie --whisper small --niveles 1,2 --repeticiones 2 > "$OUT/small.jsonl"
python scripts/resumir_limites.py "$OUT"
python scripts/validar_dialogo_humano.py --interno --particion todas --hoy 2026-12-17 --salida "$OUT/dialogos.jsonl"
python scripts/auditar_dialogos.py "$OUT/dialogos.jsonl" > "$OUT/desglose.json"
```

El CSV usa el rango más próximo sobre los turnos agrupados por nivel. Las tasas por minuto incluyen altas y bajas de sesión, sin tiempos entre lotes. La opción --serie es experimental. El panel conserva los datos de esta ejecución. Para repetición en GPU, comprobar en el servidor las dependencias CUDA y bitsandbytes y usar --cuda. No extrapolar cifras de CPU.
