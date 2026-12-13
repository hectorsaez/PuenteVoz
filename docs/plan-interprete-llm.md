# Plan: BETO con paráfrasis (A) + intérprete LLM local (B)

Fecha: 13/12/2026 · Rama base: `feature/ubicacion-y-plazos`

## Objetivo

Que PuenteVoz entienda frases libres y mal transcritas sin perder la seguridad del
clasificador. Se combinan dos mejoras:

- **A. BETO reentrenado con paráfrasis**: más formas de decir cada intención,
  incluidas las erratas típicas de Whisper. Rápido (milisegundos) y sin cambios de
  arquitectura.
- **B. Intérprete LLM local de respaldo**: un modelo pequeño en el portátil que solo
  actúa cuando BETO o las reglas no entienden. Traduce la frase a una estructura
  cerrada; **nunca decide acciones**.

Se adopta **A+B** solo si las comparativas demuestran que mejora a **A sola** sin
acciones indebidas ni latencia excesiva.

## Punto de partida (medido)

Banco `datasets/dialogo_real/banco_tablet.json` (25 conversaciones reales):
**15 pasan, 10 fallos conocidos, 0 regresiones**. Los 10 fallos son de transcripción:
«acolera», «a Corena», «ajegles», «agentes», «Cenderismo», «Sin de ritmo»,
«Sin deorismo», «Benímarcab», «Fi.», «Con 26.011».

Hardware: RTX 4050 6 GB (el servidor usa ~2 GB), 16 núcleos, 14 GB de RAM.

---

## Fase 0 — Preparar la medición (antes de tocar modelos)

1. **Separar desarrollo y prueba.**
   - `banco_tablet.json` pasa a ser el **banco de desarrollo**: se puede mirar y ajustar.
   - Se crea un **banco ciego** (`banco_ciego.json`): una sesión nueva en la tablet
     con una lista de *tareas* («apúntate a algo de manualidades cerca de casa»), no de
     frases, para que se hable con naturalidad. Idealmente, también con alguna persona
     mayor. Este banco **no se usa nunca para entrenar ni para ajustar prompts**; si no,
     la comparativa estaría trucada.
2. **Ampliar el validador** `scripts/validar_banco_tablet.py`:
   - `--checkpoint-beto` para elegir el BETO (original o A);
   - `--interprete {ninguno,local}` para activar B;
   - medir por turno: latencia, si se llamó al LLM y qué devolvió;
   - comprobar **acciones indebidas**: aceptar, abrir un formulario o cambiar de fase
     sin un «sí» claro del usuario.
3. **`scripts/comparar_configuraciones.py`**: ejecuta las configuraciones sobre los
   bancos y genera una tabla en `data/comparativas/` (ignorado por git) y un resumen en
   `docs/`.
4. **Opcional, solo en modo pruebas**: guardar el audio de las pruebas (con permiso de
   quien habla) para repetir las comparativas también con Whisper. Nunca en modo privado.

Esfuerzo estimado: 0,5–1 día.

## Fase 1 — Opción A: paráfrasis y reentreno de BETO

1. **Paráfrasis por intención** en `datasets/intenciones/parafrasis_v1.csv`:
   - variantes coloquiales, de personas mayores, con rodeos y con muletillas;
   - erratas al estilo de Whisper (s/c/z, b/v, letras comidas, palabras partidas);
   - generación asistida por un LLM en desarrollo y **revisión a mano** de las etiquetas;
   - sin copiar frases del banco ciego.
2. **Reentrenar** con `scripts/entrenar_beto_local.py` (mismos hiperparámetros) en
   `models/BETO-A/`, conservando `models/BETO/` para comparar.
3. **Controles**: precisión en el test original (no debe bajar), tests unitarios,
   validadores del equipo y banco de desarrollo.
4. Avisar a los compañeros: si reentrenan el BETO «oficial», hay que unir los datos.

Esfuerzo estimado: 1–2 días.

## Fase 2 — Opción B: intérprete LLM local

### Diseño

```
frase → BETO + reglas ──(entienden)──→ acción normal
              │
         (no entienden: reparación, confianza baja, sin resultado)
              ↓
     Intérprete LLM local ← resumen del estado: actividad en curso,
              │              última pregunta, lista de barrios y actividades
              ↓
     JSON cerrado: {tipo, actividad, lugar, respuesta}
              ↓
     Validación: actividad ∈ catálogo, lugar ∈ barrios/municipios,
                 tipo ∈ lista permitida  ──(no válido)──→ reparación actual
              ↓
     El gestor ejecuta como si el usuario lo hubiera dicho claro
```

- **Cuándo entra**: solo en búsqueda (estados `inicio`, `espera_ubicacion`,
  `espera_preferencia`, `espera_aceptacion`) y solo si la vía normal falla. **Nunca**
  en la fase de datos personales.
- **Qué puede devolver**: `pedir_actividad(actividad)`, `dar_lugar(lugar)`,
  `aceptar`, `rechazar`, `saludo`, `no_se`. No hay más opciones.
- **Seguridad**:
  - un `aceptar` deducido por el LLM (p. ej. «Fi.» → sí) **no acepta directamente**:
    pide confirmación corta («¿Te apunto a Acuarela? Dime sí»);
  - la actividad y el lugar deben existir en el catálogo y en la lista de barrios;
  - si el LLM tarda más del límite (p. ej. 2 s) o falla, se sigue con la respuesta
    actual. PuenteVoz funciona igual sin LLM.
- **Privacidad**: todo local y sin red. En modo privado no se registra ni la entrada
  ni la salida del LLM.

### Implementación

1. Protocolo `Interprete` en el orquestador y adaptador `InterpreteLocal`.
   **En GPU** (decisión del 13/12/2026: en CPU competiría con Whisper y el servidor
   entero se ralentizaría). Como no hay `nvcc` para compilar `llama-cpp-python` con
   CUDA, se usa `transformers` con el PyTorch CUDA que ya tiene el proyecto, con
   generación corta y salida validada contra el esquema.
2. Pesos en `models/llm/` (norma: todo dentro de PuenteVoz). **Modelo elegido:
   Qwen2.5-1.5B-Instruct** (~3 GB en fp16, menos si se cuantiza; se mide en la fase 2). Decisión del 13/12/2026: por tiempo no
   se comparan tamaños; un modelo pequeño deja margen en la GPU y responde rápido. Si
   la comparativa no convence, el siguiente paso sería probar el de 3B.
3. Opción `--interprete {ninguno,local}` / `PUENTEVOZ_INTERPRETE`, **desactivada por
   defecto** hasta que la comparativa lo justifique.
4. Prompt corto con el estado, la lista de actividades del catálogo y los barrios,
   y ejemplos de erratas.
5. Tests con un intérprete doble (sin modelo) para la validación y la seguridad.

Esfuerzo estimado: 2–4 días.

## Fase 3 — Comparativas

### Configuraciones

| Nombre | BETO | Intérprete LLM | Papel |
|---|---|---|---|
| Base | original | no | referencia actual |
| **A** | con paráfrasis | no | **candidata 1** |
| B | original | sí | aísla el efecto del LLM |
| **A+B** | con paráfrasis | sí | **candidata 2** |

La decisión es entre **A** y **A+B**. Base y B cuestan poco de añadir y explican de
dónde sale cada mejora.

Solo se mide un modelo (Qwen2.5-1.5B-Instruct).

### Bancos

1. Banco de desarrollo (tablet, 25 conversaciones).
2. **Banco ciego** (sesión nueva): el que decide.
3. Validadores existentes del equipo (`scripts/validar_*`): solo para detectar
   regresiones.

### Métricas

| Métrica | Cómo se mide |
|---|---|
| Éxito | % de conversaciones que pasan, total y por categoría |
| Regresiones | casos que pasaban en Base y ya no |
| **Acciones indebidas** | aceptar, abrir formulario o avanzar sin un «sí» claro. **Debe ser 0** |
| Latencia | p50 y p95 por turno, y solo en turnos con LLM |
| Uso del LLM | % de turnos en que entra |
| Memoria | VRAM máxima con Whisper, BETO, E5 y el LLM cargados |
| Arranque | tiempo hasta «PuenteVoz listo» |

### Criterio de decisión (propuesta, a ajustar)

Se adopta **A+B** si, frente a **A**, en el banco ciego:

- mejora el éxito en al menos **10 puntos** (o resuelve al menos la mitad de los
  fallos de transcripción),
- **0 acciones indebidas** y 0 regresiones nuevas,
- latencia **p95 ≤ 2,5 s** por turno,
- cabe en la GPU junto al resto.

Si no se cumple, se queda **A** y el LLM se reconsidera (otro modelo o solo para la
búsqueda web).

Esfuerzo estimado: 0,5–1 día, más la sesión en la tablet.

## Fase 4 — Integración

- Documentar el resultado en `docs/` con la tabla de comparativas.
- Si gana A+B: activar el intérprete en `iniciar_servidor.sh` y añadirlo al mensaje de
  arranque. Valorar usar el mismo modelo para sustituir la búsqueda web por Claude o
  Tavily (pendiente desde el modo privado).
- Una prueba final en la tablet con el servidor real.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| El LLM se inventa actividades o un «sí» | Esquema cerrado, validación contra el catálogo y confirmación de aceptaciones |
| Comparativa engañosa por usar los mismos datos | Banco ciego separado, nunca usado para ajustar |
| GPU justa (6 GB) con todo cargado | Medir VRAM en la fase 2; cuantizar a 8 o 4 bits si no cabe. No pasar a CPU: frenaría todo el servidor |
| Un modelo de 1,5B entiende peor que uno de 3B | Esquema cerrado y ejemplos en el prompt; si no basta, probar el de 3B |
| Respuestas lentas para personas mayores | Solo se llama en frases dudosas, con límite de tiempo y la respuesta actual como respaldo |
| BETO divergente del equipo | Compartir `parafrasis_v1.csv` y reentrenar juntos |

## Calendario orientativo

| Fase | Duración |
|---|---|
| 0. Medición y banco ciego | 0,5–1 día |
| 1. Opción A | 1–2 días |
| 2. Opción B | 1,5–3 días |
| 3. Comparativas | 0,5–1 día + sesión de tablet |
| 4. Integración | 0,5 días |

Las duraciones son estimaciones; dependen sobre todo de la revisión de paráfrasis y de
cuánto cueste afinar el prompt del intérprete.

---

## Registro de la fase 2 (13/12/2026)

- **Descarga mínima**: un solo fichero `qwen2.5-1.5b-instruct-q4_k_m.gguf` (1,04 GB, frente a
  2,9 GB del modelo original). Se descomprime una vez a `models/llm/qwen2.5-1.5b-instruct-q4km-fp16`
  (sin red) para que cargue en ~1 s; después funciona con `HF_HUB_OFFLINE=1`.
- **En GPU a 4 bits (bitsandbytes NF4)**: en fp16 (3,4 GB) no cabía; a 8 bits era 2–4 veces más
  lento. A 4 bits: ~1,6 GB de VRAM y 0,6–0,9 s por frase.
- **Dónde entra**: frases no entendidas en búsqueda (`MOTIVOS_INTERPRETE`) y búsquedas sin
  resultado (corrige la actividad una vez por petición y lo dice: «Creo que dices…»). Nunca en
  la fase de datos. «Aceptar» por interpretación solo pregunta «¿Te apunto a…? Dime sí».
- **Banco de desarrollo (tablet)**:

| Config | Éxito | Acc. indebidas | Regresiones | Turnos con LLM | p95 turno con LLM | VRAM (sin Whisper) |
|---|---|---|---|---|---|---|
| Base | 64 % | 0 | 0 | — | — | 0,9 GB |
| A | 64 % | 0 | 0 | — | — | 0,9 GB |
| B | 76 % | 0 | 0 | 14/61 | ~0,8 s | 2,6 GB |
| A+B | 76 % | 0 | 0 | 13/61 | ~0,8 s | 2,6 GB |

  Corrige bien «ajegles» y «agentes» (Ajedrez) y «Cenderismo» (Senderismo). Se equivoca con
  «acolera» (dice Arte floral) y «a Corena» (dice Coro), aunque lo anuncia y no acepta nada.
- **Pendiente**: banco ciego (decide A frente a A+B) y comprobar que todo cabe con Whisper
  cargado en el servidor real.

## Mejoras tras la fase 2 (13/12/2026)

- **Corrector fonético sin LLM** (`orquestador/parecido.py`): compara cómo suena la frase con los
  nombres del catálogo («Cenderismo» → Senderismo, «ajegles» → Ajedrez). Umbral 0,7 y margen
  0,08; no adivina si hay empate. Se anuncia igual que el intérprete («Creo que dices…»). Va
  antes del LLM, así que el LLM entra la mitad de veces (7 de 80 turnos).
- **Recomendaciones**: «¿qué me recomiendas?», «¿qué hay?», «dime varias opciones» → pregunta el
  lugar y dice hasta tres actividades abiertas, la más cercana primero. Se elige con «la primera»,
  «la segunda»… o diciendo el nombre. Un «sí» a «¿Buscamos otra?» también las propone.
- **Varias actividades en una frase** («yoga o pilates»): si solo una está abierta, la propone; si
  hay varias, las nombra; si están todas cerradas, ofrece las abiertas.
- **Mapa de proximidad** (`datasets/actividades/barrios_vecinos.csv` + `orquestador/proximidad.py`):
  qué barrios con centro lindan entre sí. La distancia es el número de barrios por cruzar; hasta 2
  se considera cerca. Sustituye la resta de códigos postales, que daba saltos absurdos
  (Benimaclet 46020 → Patraix 46018). El mapa está hecho a mano y es revisable.
- **Banco de desarrollo**: de 64 % a 80 % en las 25 conversaciones originales, sin LLM. Con LLM
  igual (los fallos que quedan, «acolera», «a Corena», «Benímarcab», «26.011», «Sin de ritmo», no
  los arregla ninguno de los dos). 0 acciones indebidas.

## Registro de la fase 3 (13/12/2026)

- **Antes de medir**: se unió `main` (commit `cf6cdf7`) y se instalaron los pesos oficiales del equipo
  (release `modelos-2026-12-07`). Desde entonces **Base = BETO oficial**; BETO-A sigue partiendo del BETO
  base de Hugging Face más las paráfrasis.
- **Banco ciego** (`datasets/dialogo_real/banco_ciego.json`): sesión en la tablet con Whisper
  large-v3-turbo. 11 conversaciones (varias tareas por conversación; no se hicieron las tareas 3, 4, 5,
  9, 10 y 14), 30 turnos con expectativa, sacadas de la columna «Correcto».

| Config | Ciego | Acc. indebidas | Regresiones | p95 turno con LLM | Desarrollo |
|---|---|---|---|---|---|
| Base | 64 % | 0 | — | — | 79 % |
| A | 55 % | 0 | 1 | — | 85 % |
| B | **82 %** | 0 | 0 | ~1,4 s | 79 % |
| A+B | 73 % | 0 | 1 | ~1,8 s | 85 % |

- **Criterio A+B frente a A**: +18 puntos, 0 acciones indebidas, p95 < 2,5 s y cabe en la GPU (4,3 GB de
  6 con Whisper Turbo, BETO, E5 y el LLM). **Se cumple.**
- **Pero B supera a A+B** en el banco ciego: BETO-A pierde una conversación que el BETO oficial resuelve
  (`c09`). Con 11 conversaciones, una conversación son 9 puntos: la diferencia A/oficial no es concluyente.
- Fallan en todas las configuraciones: `c07` (vive en Mislata) y `c10` (código postal cifra a cifra).
- **Latencia**: el turno con LLM ronda 1,4–2,2 s, más que en la fase 2 (~0,8 s). A eso hay que sumar
  Whisper Turbo en el servidor real.
- **Whisper Turbo** se sale del idioma en frases cortas (islandés, portugués) y repite nombres del prompt.
  Se añadieron filtros (`es_otro_idioma`, `es_repeticion`) y la opción `PUENTEVOZ_GUARDAR_AUDIO=1` para
  guardar el audio de las pruebas y comparar small y Turbo con voz real.

## Fase 4 — Integración (13/12/2026)

- **Decisión**: BETO oficial + intérprete Qwen (configuración B). BETO-A no mejoró al oficial en el banco
  ciego y así no nos separamos del modelo del equipo.
- `scripts/servidor_android.sh` (y por tanto `iniciar_servidor.sh`) arranca con el intérprete activado;
  `PUENTEVOZ_INTERPRETE=ninguno` lo apaga. Solo se carga en GPU: sin CUDA o si el modelo no carga, el
  servidor sigue sin él y lo dice al arrancar («Intérprete LLM: …»). Antes, con `--dispositivo auto`, se
  cargaba en CPU por error.
- Prueba de extremo a extremo con audio: «Vale, me interesa» no se reconocía como sí (solo se aceptaban
  frases exactas) y el corrector fonético lo convertía en «Baile en línea». Ahora, en `espera_aceptacion`,
  una frase hecha solo de piezas afirmativas y sin negaciones cuenta como sí (`es_afirmacion`).
- Medición final: desarrollo Base 79 % / B 79 %; ciego Base 64 % / **B 82 %**; 0 acciones indebidas,
  0 regresiones; turno con LLM p95 ≈ 0,9–1,3 s (la medida de 1,4–2,2 s se tomó con otras pruebas en
  paralelo). VRAM del servidor: ~2,6 GB con Whisper small; ~4,3 GB con Turbo.
- **Propuestas más humanas** (decisión del usuario, 13/12/2026): por voz, una idea y una pregunta
  («Tengo Ajedrez en Campanar. Es gratis. ¿Te interesa?»); en pantalla, todos los detalles. Fechas en
  palabras («15 de enero de 2027», sin año si es el actual). Dirección, hora, precio, plazo («¿Hasta
  cuándo me puedo apuntar?») y plazas se responden si se preguntan. Cambia el formato que trajo `main`:
  hay que comentarlo con el equipo.
