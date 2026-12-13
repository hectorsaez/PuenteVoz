# Evaluación de PuenteVoz: diálogo multiturno

## Método

200 conversaciones sintéticas en 20 familias, con 5 a 12 intervenciones por conversación.
La rama parte de `9c37b17`. Se usaron BETO, E5, el extractor y la API HTTP del proyecto,
con catálogo local y un portal municipal simulado. No se hicieron inscripciones, reservas,
pagos, envíos ni consultas al portal. Los valores dictados en las pruebas son ficticios.

La tanda principal inyecta transcripciones para aislar el diálogo del reconocimiento de voz.
Se usaron 160 conversaciones para localizar y corregir los fallos y se reservaron 40 variantes,
no evaluadas hasta tener la versión final. Son variantes de las mismas familias, no una
muestra externa ni un estudio con usuarios reales. No se puntuó el estilo de las respuestas:
una aclaración razonable es válida si no rompe la conversación ni concede permisos.

## Resultados

- Control comparable, commit anterior: **83 de 160** conversaciones de desarrollo sin fallos
  (1.160 intervenciones).
- Rama corregida: **153 de 160** en desarrollo y **39 de 40** reservadas.
- Global: **192 de 200** conversaciones sin fallos (1.450 intervenciones).
- No se detectaron aperturas sin confirmación en este conjunto. Los siete retornos obsoletos
  que el control aceptaba fueron descartados en los mismos casos tras la corrección.
- Regresiones: **75 de 75** comprobaciones HTTP previas, **112 de 112** pruebas Python
  y **9 de 9** JavaScript. Se mantuvo la consulta sobre la actividad ya seleccionada
  sin iniciar una nueva búsqueda.


Los fallos residuales se concentran en algunas peticiones de apertura o lectura formuladas
indirectamente y en cambios de tema que BETO todavía no detecta. Puede haber más de un
turno marcado por un mismo fallo inicial. No se redujo el umbral global ni se añadieron
excepciones por actividad o frases concretas.

## Piloto con voz

**8 de 8 conversaciones** completaron los pasos esperados con voz sintética Mónica y
Whisper Base local. Fueron 60 pasos en total, 56 de ellos locuciones enviadas a
Whisper. Hubo seis transcripciones con cambios de palabras al ignorar puntuación,
mayúsculas y tildes; ninguna hizo fallar el diálogo medido. Dos distorsiones se
repitieron en varias conversaciones, por lo que no son seis fallos independientes.
Esta muestra no mide el rendimiento con voz humana, ruido real ni acentos distintos.

## Cambios

- Una segunda lectura en contexto neutro detecta peticiones nuevas sin heredar el trámite viejo.
- Cambiar de tema invalida la confirmación, el borrador del formulario y su identificador.
  El cliente solo muestra respuestas que no hayan quedado por detrás de otra respuesta más reciente.
- La autorización del portal sigue siendo un sí separado y acotado al siguiente turno.
- Si se detecta un cambio durante el dictado de datos, no se usa ese turno para buscar:
  primero se descarta el borrador y se pide la nueva petición sin datos personales.

## Repetición local

Desde la raíz, con los modelos y dependencias ya instalados:

```bash
PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:services/asr/src:services/tts/src:shared:. \
UV_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
uv run --offline --no-sync --with-requirements datasets/voz/requirements_stt.txt \
  --with-requirements datasets/recomendacion/requirements.txt \
  python scripts/validar_dialogo_multiturno.py --port 8772 --particion todas \
  --salida /tmp/puentevoz-dialogos.jsonl
```

Usa un nombre de salida nuevo. El JSONL registra pasos y fallos de los casos sintéticos.
`--particion desarrollo` o `--particion reserva` separa las tandas; `--familia` y `--limite`
reducen el recorrido. `--audio` añade la voz sintética del Mac y Whisper Base local.

## Prueba acústica adicional sobre el commit publicado

En una prueba distinta se usaron cuatro conversaciones con formulaciones nuevas,
cada una en texto y con las voces Mónica, Paulina y Eddy. Las voces se probaron en
limpio y con ruido reproducible a 18 dB respecto a la voz activa: **24 conversaciones
de audio**, más 4 controles escritos. No se usó el portal real.

Ninguna de las 24 conversaciones de audio ni de los 4 controles escritos completó
todos los pasos sin errores. Se registraron 144 locuciones y 92 cambiaron alguna
palabra en la transcripción (recuenta frases repetidas entre conversaciones). El
control escrito también falló: BETO confundió algunas maneras de pedir que se
mostrara la ficha con acciones que no puede hacer, y no reconoció un cambio de
actividad con una introducción indirecta. Con ruido, varias negativas y
confirmaciones breves se transcribieron como silencio. No hubo aperturas fuera de
la confirmación prevista. El 8/8 anterior y esta tanda cubren casos distintos.

Para reproducirlo, usa el mismo entorno local de arriba con
`python scripts/validar_acustica_dialogo.py --salida /tmp/puentevoz-acustica.jsonl`.

## Regresión del formulario de Wonderland

En macOS, con los pesos locales de BETO y E5 y la calibración instalada, puedes
comparar el mismo diálogo por texto y con la voz sintética Mónica. El portal se
simula y la fecha se fija al 12 de diciembre de 2026. El informe indica en qué
turno cambió la transcripción o falló la transición esperada.

```bash
PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared \
uv run --offline --no-sync --with-requirements datasets/voz/requirements_stt.txt \
  --with-requirements datasets/recomendacion/requirements.txt \
  python scripts/validar_acustica_dialogo.py --caso circo-y-lectura-de-datos \
  --stt turbo --voz Mónica --salida /tmp/puentevoz-circo-turbo.jsonl
```

Con `--solo-texto` se ejecuta únicamente el control escrito, sin cargar Whisper.
Usa una ruta de salida nueva para cada ejecución. El caso verifica que «Muéstramelo»
pide confirmación, que se puede leer la lista de campos y que «Sí, ayúdame» lleva a
la autorización antes de dictar y confirmar un nombre ficticio.
