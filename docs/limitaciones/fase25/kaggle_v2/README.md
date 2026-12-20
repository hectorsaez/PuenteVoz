# Fase 2.5 v2 · Qué cambia al delegar la voz

19 de diciembre de 2026 · [Resumen](resumen.csv) · [Por minuto](minutos.csv) · [Primera ejecución](../kaggle/README.md)

Las huellas de los cinco WAV sintéticos coinciden con la primera ejecución. Se verificaron 3.897 sesiones distintas y 7.506 turnos completos en los registros de las réplicas, sin excepciones ni fallos en los controles de contenido e identificación. Las 1.806 repeticiones del circo transcribieron correctamente la petición inicial. El ajuste se hizo sobre este mismo ejemplo. No mide generalización ni inscripciones completadas.

## Carga sostenida

Dos Tesla T4, 48 usuarios simulados, una sesión por minuto por usuario durante 20 minutos por variante. Las 960 sesiones de cada modalidad incluyen 432 de circo, 432 de yoga y 96 ambiguas. El p95 es el tiempo que no supera el 95 % de los turnos.

| Modalidad | P95 global | Turnos en 2 s | Circo en 2 s | Yoga en 2 s | Ambiguos en 2 s |
|---|---:|---:|---:|---:|---:|
| Serie | 3,15 s | 1.592/1.824 (87,28 %) | 786/864 | 806/864 | 0/96 |
| Etapas | 3,26 s | 1.615/1.824 (88,54 %) | 799/864 | 816/864 | 0/96 |
| Hasta texto | 2,72 s | 1.692/1.824 (92,76 %) | 846/864 | 846/864 | 0/96 |

Separar las colas mejora 1,26 puntos el porcentaje en plazo frente a serie, aunque empeora el p95 en 109 ms. Una tanda por variante y orden fijo impiden atribuir una ventaja estable. La ejecución inicial activó Qwen por error en el segundo turno del circo. No comparar velocidades entre versiones como si tuvieran la misma carga.

Las consultas ambiguas activaron Qwen y recibieron la aclaración esperada. Con 96 turnos fuera de plazo, aun acertando en tiempo todos los demás, el techo sería 1.728/1.824 = 94,74 %. Para alcanzar el objetivo hacen falta 1.733 turnos en plazo. En modo texto faltaron 41. Conviene desglosar clasificación, espera e inferencia de Qwen y ensayar el mismo guion con y sin interpretación generativa, controlando la calidad de las aclaraciones.

## Ráfagas y límites

Con dos T4 y guiones de circo y yoga se logró el 95 % en dos segundos hasta cuatro sesiones con WAV en ambas rutas. Hasta texto se cumplió en todos los niveles probados hasta 16 (96/96 a ese nivel, p95 de 1,79 s). No se midieron red, reproducción ni demora del teléfono. La fase 3 debe contrastar cómo se comportan quienes siguen esperando un WAV al aumentar la proporción de lectura local. Las [proyecciones](escenarios_1000.csv) son escenarios de demanda y no validan el objetivo de latencia ni costes reales.
