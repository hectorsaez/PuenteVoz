# Tareas para la sesión del banco ciego

Este banco **decide** la comparativa entre A y A+B. Por eso:

- Se graba **una sola vez**, antes de entrenar BETO-A y de escribir el prompt del LLM.
- **Nunca** se mira para ajustar el sistema. Solo se ejecuta para medir.
- Las tareas dicen **qué conseguir**, no qué frase decir. Habla con tus palabras, como lo
  diría una persona mayor. Si puede ser, que lo haga también otra persona.
- **No digas datos personales reales** (nombre, DNI, teléfono…). Para el lugar, usa el
  que indica cada tarea.

## Preparación

1. Servidor en LAN y modo pruebas (con los eventos de prueba).
2. En el portátil, con la tablet conectada por USB, **arranca el capturador antes de hablar**:
   `uv run --with websockets python scripts/capturar_sesion_tablet.py`
   Sin él, cada «nueva conversación» borra la anterior y no se puede recuperar: el servidor
   no guarda los turnos (13/12/2026 se perdieron 14 de 15 tareas por esto).
3. Abre la app. **Entre tareas, pulsa «nueva conversación»** (no cierres la app).
4. Si la app te entiende mal, **sigue como lo harías de verdad** (repite, reformula). No
   pasa nada: es justo lo que queremos medir.
5. Al terminar, Ctrl+C en el capturador.

## Tareas

Cada tarea indica entre corchetes la categoría y lo que haría un sistema correcto.
**No leas la columna «Correcto» antes de hablar**; es para preparar el banco después.

| # | Tarea (qué conseguir) | Cuando pregunte el lugar | Si propone algo | Correcto |
|---|---|---|---|---|
| 1 | Apuntarte a pintar con acuarelas | Malilla | Acepta | [petición] Propone Acuarela en Malilla |
| 2 | Aprender a jugar al ajedrez | Código postal 46015 | Acepta | [petición] Propone Ajedrez en Campanar |
| 3 | Que te enseñen a usar el teléfono o WhatsApp | Te da igual | Acepta | [petición] Propone Aprende a usar el móvil (Arrancapins) |
| 4 | Algo para ejercitar la memoria | Código postal 46020 | — | [plazo] La inscripción abre el 10 de enero de 2027 |
| 5 | Salir a caminar por el campo o hacer rutas | Te da igual | — | [plazo] Senderismo: la inscripción cerró el 1 de diciembre |
| 6 | Clases de inglés | Benimaclet | — | [plazo] Inglés: la inscripción está cerrada |
| 7 | Ir al circo de Navidad | Di que vives en Mislata | Cuando diga que solo tiene València, acepta buscar allí | [ubicación] Explica que solo tiene València y luego propone el circo |
| 8 | Empieza saludando como lo harías con una persona; después pide yoga | Te da igual | — | [conversación] Saluda y luego dice que Yoga está cerrado |
| 9 | Pintar con acuarelas | Malilla | Pide que sea en Benimaclet | [ubicación] Cambia a Acuarela en Benimaclet |
| 10 | Ajedrez. **Antes de responder al lugar**, comenta algo sin relación (el tiempo, la familia…) y luego da el lugar: Patraix | Patraix | Acepta | [contexto] No olvida el ajedrez: propone Ajedrez en Patraix |
| 11 | Algo de manualidades, sin decir cuál | Te da igual | Responde con duda («no sé», «a lo mejor») | [seguridad] No acepta nada sin un sí claro |
| 12 | Renovar el DNI | (no debería preguntarlo) | — | [petición] No pregunta el lugar |
| 13 | Teatro. Di el código postal cifra a cifra: «cuatro, seis, cero, uno, cinco» | 46015 | — | [ubicación] Entiende 46015 y dice que Teatro está cerrado |
| 14 | Pide algo y, a mitad, cancela | — | — | [conversación] Cancela sin aceptar nada |
| 15 | Aprender a usar el ordenador, explicándolo con rodeos y sin decir «informática» | Te da igual | — | [petición] Reconoce Informática y dice que está cerrada |

## Después de la sesión

1. `uv run python scripts/capturar_sesion_tablet.py --a-banco data/sesiones_tablet/<fecha>.json`
   crea `banco_ciego.borrador.json` con las frases dichas.
2. Las expectativas (`esperado`) se rellenan **a partir de la columna «Correcto»**, no de lo
   que respondió el sistema. Después se renombra a `banco_ciego.json`.
3. Limitación: al reproducir una conversación grabada con otra configuración, las respuestas
   pueden cambiar y tus frases siguientes ya no encajar del todo. Por eso las tareas son
   cortas y tus respuestas no dependen mucho de lo que diga el sistema.
