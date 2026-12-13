# Prueba de PuenteVoz con personas mayores

Empezad con un piloto de 8 a 12 personas mayores de València. Buscad variedad de
barrios, formas de hablar y familiaridad con asistentes de voz. Usad una actividad
del catálogo con inscripción vigente y preparad sus horarios, sede y precio
antes de cada sesión. La tarea acaba al confirmar el resultado con la persona.

## Tareas por voz

Dad la tarea en lenguaje cotidiano. Dejad que cada persona elija cómo pedirla
y cómo continuar. Si necesita ayuda, anotad en qué punto se la disteis.

| Tarea para la persona | Qué debe conseguir PuenteVoz |
|---|---|
| Buscar un plan para salir con alguien sin tener una actividad en mente. | Hacer una pregunta concreta y usar después lo que ya sabe de la búsqueda. |
| Preguntar dónde se hace la actividad propuesta y pedir que repita la respuesta. | Referirse a la misma actividad y repetir la información en la misma sesión. |
| Buscar en una zona y luego aceptar otras zonas, con preferencia por la tarde. | Retirar la restricción anterior y mantener la actividad y el horario deseados. |
| Preguntar por una actividad que solo interesa si es gratuita. | Comprobar el precio o explicar que falta verificarlo. Esperar una aceptación directa para avanzar. |
| Cambiar de actividad a mitad de la conversación, explicándolo con tus palabras. | Entender el cambio y seguir la nueva búsqueda. |
| Volver a una pregunta anterior para corregir la preferencia. | Conservar la búsqueda y ofrecer un punto claro desde el que continuar. |

Para comprobar la repetición en audio, arrancad con
`bash scripts/servidor_pruebas_voz.sh --con-voz` si tenéis instalada la voz de Piper.
Usad el mismo catálogo y dispositivo en ambas versiones. Si comparáis versiones,
alternad cuál se prueba primero y utilizad tareas equivalentes.

## Qué anotar

Usad un código por participante. Anotad la tarea, si se completó sin ayuda,
cuántas veces hubo que repetir o reformular, si se perdió la actividad o una
preferencia y si se intentó avanzar sin una aceptación clara. Distinguid los
errores de transcripción de los casos en que la transcripción era correcta y
falló el diálogo. Para recoger ejemplos pedid permiso y anotad solo fragmentos
anonimizados, sin datos de inscripción.

Mantened las conversaciones de algunas personas fuera del desarrollo hasta
congelar la mejora. Comparad el porcentaje de tareas completas sin ayuda y las
repeticiones por tarea. Revisad aparte las pérdidas de contexto y los avances
sin aceptación, aunque la tarea termine correctamente. La evaluación sintética
del repositorio sirve para repetir los mismos escenarios tras cada cambio.

## Prueba de consultas durante una propuesta

El banco incluye 36 conversaciones de desarrollo y 24 formulaciones de reserva.
Empieza con una propuesta real del catálogo y comprueba si el asistente responde
sobre ella cuando se pregunta por el lugar, el horario, el precio o las plazas.
También comprueba la repetición y que las dudas sigan dentro de la conversación
sin abrir el portal. La fecha se fija al 12 de diciembre de 2026 para que el
resultado se pueda repetir.

```bash
PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared \
uv run --with-requirements datasets/voz/requirements_stt.txt \
  --with-requirements datasets/recomendacion/requirements.txt \
  --with httpx \
  python scripts/validar_naturalidad_dialogo.py --particion reserva
```

El programa registra las respuestas de la API usando las transcripciones
sintéticas del banco. Cuenta también las palabras que se envían al lector y las
que se muestran en pantalla. El piloto con personas permite valorar cómo se
entiende la respuesta al escucharla y si hace falta reformular la pregunta.

La comparación con BETO y E5 locales pasó de 7 a 29 casos correctos de 36 en
desarrollo. La primera pasada de reserva completó 19 de 24 casos. Tras
incorporar la orientación para inscribirse, la repetición dio 20 de 24.
Los cuatro fallos restantes se repartieron entre dirección y disponibilidad
de plazas. La propuesta de Wonderland pasó de 48 palabras en pantalla a
35 para el lector de voz.
