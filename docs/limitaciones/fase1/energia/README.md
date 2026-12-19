# Energía y límite de memoria

[Resultados calculados](estimaciones.csv) · [Registros de origen](../kaggle/energia_sesiones.csv) · [Prueba adicional](../../../../notebooks/PuenteVoz_Energia_Formularios.ipynb)

Se usa la media de julios interpolados para extrapolar energía acumulada y la mediana para describir la sesión típica. Cada configuración realizó seis sesiones de dos turnos en una T4. Small con Qwen residente consumió aproximadamente 36,16 J de GPU por sesión de media (10,05 Wh por mil sesiones iguales). Turbo con Qwen consumió 68,46 J (19,02 Wh por mil). Los audios no fueron idénticos entre configuraciones y Qwen no intervino en los turnos. No equivalen a energía de una inscripción ni incluyen CPU, dispositivo, arranque o inactividad entre usuarios.

Configuración probada en serie con Small y Qwen: una T4 de 15 GiB, pico de 5.153 MiB de RAM del proceso y 3.062 MiB de VRAM atribuida al proceso. El hardware mínimo no está establecido. Son picos observados durante ese ensayo, no requisitos totales del dispositivo.

En Kaggle usar una T4, Internet y puentevoz_fase1.zip. Run All en sesión nueva. El cuaderno solicita límites de memoria del asignador de PyTorch de 6, 4, 3 y 2 GiB tras una referencia sin límite adicional. Cada proceso debe cargar, calentar y completar ambos tipos de guion. Separar errores funcionales de falta de memoria. El límite más bajo superado no equivale a una GPU física de ese tamaño. CUDA y otras librerías pueden utilizar memoria adicional. No se restringe la RAM del host ni se simula el rendimiento de una tarjeta inferior.

Se registra potencia en reposo y consumo bruto de GPU por bloque mediante contador NVML o integración de muestras. Comparar por separado 12 sesiones ordinarias y 5 ambiguas. Los bloques no incluyen el arranque. Un ensayo en otro equipo y medición de energía de pared seguirían siendo necesarios para afirmar un mínimo físico o consumo total.
