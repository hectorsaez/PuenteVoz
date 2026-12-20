# Fase 3.5 · Carga sostenida híbrida

[Cuaderno autónomo](../../../notebooks/PuenteVoz_Fase35_Kaggle.ipynb). Ejecutar con dos T4, Internet y puentevoz_fase1.zip. Por defecto se programan nueve bloques de veinte minutos. Para repartir las cargas usar CARGAS = [48], [96] o [192] en ejecuciones separadas. Registrar cualquier diferencia de hardware. Mantener todos los porcentajes de una misma carga en una misma sesión.

Cada usuario intenta iniciar un diálogo por minuto, con desfase estable, pausa de 6 a 12 segundos entre turnos y dos consultas ambiguas cada veinte sesiones. Los cinco audios son sintéticos. Se compara el mismo calendario por nivel. En el caso mixto, el 75 % de los usuarios recibe texto. El resto recibe WAV con Piper en una cola independiente. Se rota el orden de las condiciones. La comparación centralizada corresponde al procesamiento por etapas, no al procesamiento en serie.

- resumen.csv recoge intentos programados, aciertos, solicitudes omitidas por ocupación, rechazos al alcanzar 96 sesiones por réplica, excepciones, tiempo de vaciado, máximo de memoria residente muestreada por proceso y pico de memoria asignada por PyTorch por GPU.
- desglose.csv separa las respuestas hasta texto o WAV, con y sin ambigüedad. Para medir el beneficio indirecto comparar la ruta WAV con 0 y 75 % local a igual demanda.
- minutos.csv permite detectar crecimiento de las colas y pérdidas. Los turnos ausentes cuentan en el denominador de aciertos en dos segundos. El P95 solo incluye turnos observados.

Evaluar saturación mediante pérdidas, evolución de las colas y ritmo efectivo de sesiones correctas, por separado del objetivo del 95 % en dos segundos. No extrapolar un límite preciso entre dos niveles. Los resultados excluyen la red y reproducción. La simulación acelerada local verificó 20.160 intentos, 38.304 turnos previstos y el rechazo de un registro incompleto. Queda pendiente la ejecución real en Kaggle.
