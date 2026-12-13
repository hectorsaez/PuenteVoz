# Comparativas guardadas

Copias de `data/comparativas/` (que no se versiona) generadas con
`uv run python scripts/comparar_configuraciones.py --bancos tablet`.

- `2026-12-13_fase2/`: fase 2 del plan A+B (intérprete Qwen). Banco de 25 conversaciones.
  Base 64 %, A 64 %, B 76 %, A+B 76 %.
- `2026-12-13_mejoras/`: corrector fonético, recomendaciones, varias opciones y mapa de barrios.
  Banco ampliado a 33 conversaciones (8 nuevas, escritas por el autor). Todas las configuraciones
  85 %; sobre las 25 originales, 80 % sin LLM.

Es el banco de **desarrollo**: sirve para depurar, no para decidir. La decisión entre A y A+B se
toma con el banco ciego (`datasets/dialogo_real/tareas_banco_ciego.md`).
