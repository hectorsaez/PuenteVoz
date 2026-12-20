# ¿Qué aporta ampliar las reglas del sistema actual?

[Evaluador](../../../../scripts/validar_campos_actuales.py) · [Detalle de los 100 formularios](ampliado_reglas.csv) · [Piloto](piloto_reglas.csv)

La rama usa CampoPortal y codigos_formulario. Orquestador._registrar_campos también puede pedir a ExtractorDictado y RespaldoQwen que clasifiquen etiquetas obligatorias pendientes. Esto es distinto de dictar valores con LoRA. El experimento reutiliza el registro de campos real y, únicamente ante la ausencia de código normalizado, prueba sinónimos y patrones de nombres, edad, domicilio y fecha. No modifica la aplicación.

| Banco | Campos obligatorios | Categorías compatibles (campos) | Coincidencias exactas sin Qwen | Con ampliación sin Qwen |
|---|---:|---:|---:|---:|
| Ampliado | 181 | 131 | 78 (59,54 %) | 105 (80,15 %) |
| Piloto | 23 | 15 | 10 (66,67 %) | 13 (86,67 %) |

En el ampliado se recuperaron 27 asignaciones, sin nuevas discrepancias. Las tres discrepancias previas corresponden a primer_apellido frente a la anotación más general apellidos. No son necesariamente fallos operativos. Las etiquetas sin código normalizado pueden seguir por un campo genérico. Las 50 posiciones obligatorias de categorías ajenas al vocabulario no se contabilizan como éxitos. La prueba parte de rótulos, tipos y obligatoriedad ya anotados, no mide su detección en el HTML.

Ambos bancos se consultaron al diseñar la propuesta, por lo que estos resultados son de desarrollo. No indican tasas de éxito en nuevas webs ni de inscripciones. En Kaggle, el respaldo de Qwen registró [38 lotes en el ampliado](ampliado_qwen.json) y [4 en el piloto](piloto_qwen.json). Al comparar fila por fila, las asignaciones con y sin respaldo fueron idénticas en los [181 campos del ampliado](ampliado_qwen.csv) y los [23 del piloto](piloto_qwen.csv). La ganancia observada corresponde a la ampliación de reglas, aún experimental. No se evaluó el efecto de LoRA sobre el dictado de valores. Revisar errores de destinatario y consentimiento antes de considerar cambios en el servicio.
