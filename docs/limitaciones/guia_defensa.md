# PuenteVoz · Guía de defensa de las siete fases

**Qué ofrecemos hoy.** PuenteVoz permite buscar actividades por voz y ayuda a preparar un borrador en los portales compatibles. La persona conserva la revisión final. El prototipo se detiene antes del envío.

**Qué proponemos a Samsung.** Evaluar en Galaxy si la lectura local permite atender a más personas con el mismo servidor, incluidas las que necesitan recibir el audio desde la nube. El primer caso de uso sería una convocatoria municipal con un formulario acordado con la entidad.

## 1. Qué enseñar en dos minutos

| Tiempo | Recurso | Idea para explicar en voz alta |
|---|---|---|
| 0–15 s | Una convocatoria de actividades | «Imaginad que se abre el plazo de inscripción y muchas personas piden ayuda a la vez. ¿Cuánto tendrán que esperar? ¿Y qué sucede si el portal cambia una pregunta?» |
| 15–50 s | [Simulador, prueba de carga, 96 activos](fase7/simulador.html) | «Simulamos 96 personas, cada una con una consulta por minuto. En veinte minutos quedaron 392 consultas sin iniciar porque la anterior seguía abierta. Con las mismas dos GPU, al simular que el dispositivo leía tres de cada cuatro respuestas, pudimos atender las 1.920 consultas previstas». |
| 50–70 s | Mantener la pantalla y señalar la voz del servidor | «Lo más interesante ocurrió entre quienes seguían necesitando el audio del servidor. Para esos mismos usuarios simulados, el tiempo de respuesta del percentil 95 bajó de casi 33 segundos a menos de cuatro. Queremos comprobar esta ventaja en Galaxy». |
| 70–100 s | [PuenteVoz Compatible](fase4/PuenteVoz_Compatible.html) | «Ahora imaginad que el formulario pregunta por medicación. Antes de pedir un dato así, necesitamos saber si es obligatorio y para qué se solicita. Proponemos que cada entidad indique qué campos necesita y cómo comprobar el borrador». |
| 100–120 s | Cierre con una propuesta de piloto | «Empezaríamos con una convocatoria y un portal. Mediríamos cuántas personas preparan un borrador correcto sin ayuda, cuánto esperan y cuántos minutos de atención necesita la entidad. Si bajan las llamadas pero aumentan los abandonos, el piloto habrá fallado». |

En la pantalla se ve el resultado global. La comparación de quienes conservan el audio remoto corresponde a un [subgrupo emparejado](fase35/kaggle/voz_remota_comparable.csv). Si solo hay un minuto, conservar el ejemplo de las 392 consultas y la propuesta de piloto. Si el simulador falla, usar la [tabla de resultados](fase35/kaggle/README.md).

## 2. Inventario de objetivos y evidencia

| Fase y objetivo | Qué tenemos y qué aporta | Alcance pendiente |
|---|---|---|
| **1 y 1.5 · Elegir modelos y medir recursos** | [Voz](fase15/kaggle/README.md) y [energía y memoria](fase1/energia/README.md). Small y Turbo acertaron literalmente 12 de 18 frases de una persona. En audio sintético Small transcribió en 152 ms de mediana frente a 210 ms de Turbo. Justifica elegir Small como referencia provisional. | Una sola voz humana. Los errores en nombres impidieron completar los guiones sintéticos de borrador. El límite de PyTorch no establece la VRAM mínima física. |
| **2 y 2.5 · Localizar la saturación** | [Ráfagas](fase2/kaggle/README.md) y [carga sostenida v2](fase25/kaggle_v2/README.md). Con 16 sesiones simultáneas y dos T4, el P95 fue 7,01 s con audio y 1,76 s hasta texto en la fase 2. Justifica investigar la lectura local. | La entrega del texto precede al sonido. El objetivo sostenido del 95 % de turnos correctos en dos segundos sigue abierto. |
| **3 y 3.5 · Evaluar el reparto del trabajo** | [Ráfagas mixtas](fase3/kaggle/README.md), [lectura en tres dispositivos Apple](fase3/safari/README.md) y [20.160 intentos simulados](fase35/kaggle/README.md). La mejora alcanza también a quienes siguen recibiendo audio remoto. Es el argumento principal para Samsung. | En Kaggle se devolvió texto para simular la lectura local. Safari se midió por separado. Faltan Galaxy, red real y tiempo hasta el primer sonido. |
| **4 · Identificar usuario, comprador e integración** | [Mercado, precedentes y piloto](fase4/README.md) y [cronología](fase4/Linea_temporal.html). WAI-AGE, GOV.UK, BBVA y Samsung ofrecen precedentes de adaptación. La entidad podría contratar la integración y el ciudadano utilizarla por voz. | Auditoría 4.3 aplazada. Sin acuerdo con un portal ni medición de autonomía con personas mayores. Se desconoce la proporción de webs compatibles. |
| **5 · Mejorar la identificación de campos** | [Análisis histórico de NuExtract](fase5/README.md) y [comparación actual con Qwen](fase5/validacion/README.md). Las reglas experimentales recuperaron 27 asignaciones. Da un motivo para acordar las etiquetas con el portal. | Se usaron los mismos bancos para diseñar y evaluar las reglas. Falta integrarlas y validar la preparación completa de borradores en formularios nuevos. |
| **6 y 6.5 · Determinar cuándo compensa** | [Modelo de negocio](fase6/README.md) y [presupuesto con T4](fase65/README.md). Permite hablar de horas facturadas, coste por conversación y valor para la entidad. | Faltan facturas, patrones reales de demanda, contactos evitados y disposición a pagar. |
| **7 · Comunicar los resultados** | [Simulador sin conexión](fase7/simulador.html). Las tres vistas separan carga, proyección económica y energía. Se verificó la lógica de 22 configuraciones. | Queda revisar la legibilidad en la pantalla de la defensa. |

## 3. Cifras para las preguntas del jurado

### ¿Cuánto mejora la espera?

Dos T4, 20 minutos por variante, una consulta por minuto y usuario, 10 % de consultas ambiguas. Cada usuario activo puede realizar varias consultas durante el bloque. El P95 es el tiempo que no supera el 95 % de los turnos procesados en el servidor.

| Con 96 usuarios activos | Voz centralizada | 75 % de voz local simulada |
|---|---:|---:|
| Consultas correctas de 1.920 previstas | 1.528 | 1.920 |
| P95 de todos los turnos procesados | 32,68 s | 3,29 s |
| P95 de los mismos usuarios que conservan el audio remoto | 32,78 s | 3,65 s |
| Turnos correctos en dos segundos sobre los previstos | 1,18 % | 79,91 % |

El 89,9 % de reducción corresponde al P95 global. **Completar todas las consultas no implica responder a tiempo.** De las 2.016 consultas ambiguas previstas en toda la fase 3.5, 330 se omitieron y las 1.686 iniciadas superaron dos segundos. El siguiente problema técnico es separar la espera en cola del tiempo dedicado a interpretar la ambigüedad. [Desglose](fase35/kaggle/desglose.csv).

### ¿Por qué utilizar Qwen solo en determinados pasos?

En una T4 sin límite adicional, la GPU consumió 34,70 J por sesión habitual de dos turnos y 167,61 J por sesión ambigua de un turno con Qwen. La segunda consumió 4,83 veces la energía de la primera. Cambia el guion, así que no podemos atribuir toda la diferencia al modelo. El menor límite de PyTorch superado fue 4 GiB. Con 3 GiB Qwen no pudo reservar otros 42 MiB. [Registro](fase1/energia/kaggle/error_3072.txt).

### ¿Entiende cualquier formulario?

El banco ampliado contiene 100 formularios y 181 campos obligatorios. De ellos, 131 pertenecen a categorías admitidas. La versión actual acertó 78 y la ampliación experimental 105. Son el 59,54 % y el 80,15 % de los compatibles. Si el jurado pregunta por **todos los obligatorios**, representan el 43,09 % y el 58,01 %. Activar el respaldo de Qwen no cambió las asignaciones en esos bancos. El ensayo parte de etiquetas ya anotadas y no evalúa el dictado de valores con LoRA.

La [demostración histórica](fase5/PuenteVoz_Fase5.html) usa NuExtract. Sirve para explicar el riesgo de interpretar campos opcionales. No usar sus porcentajes como resultados del sistema actual.

### ¿Quién paga y qué obtiene?

**Cliente inicial propuesto.** Una entidad municipal o un proveedor de portales que pueda reutilizar la integración. Los operadores privados son otro segmento posible. Samsung sería un socio tecnológico potencial.

**Ejemplo mensual de la fase 6.5.** Cinco entidades comparten una máquina durante 240 horas. Cada una genera 5.000 conversaciones. Por entidad, el coste estimado es 326,76 € y el precio equivalente es 524 € incluyendo el alta prorrateada. Un contacto de ocho minutos a 24 €/h equivale a 3,20 € de tiempo. Habría que evitar 164 contactos mensuales para compensar el precio. Comprobar también abandonos, correcciones y traslados a atención presencial.

**Ejemplo independiente de hora punta.** Para 1.000 usuarios a una consulta por minuto, la proyección pasa de 27 a 14 máquinas. Supone P95 de hasta cuatro segundos, reserva del 20 % y reparto perfecto. Mantener la misma flota las mismas horas supone cero ahorro de cómputo. El 48,15 % es una diferencia hipotética de coste en punta, no un descuento mensual demostrado. [Escenarios por frecuencia](fase65/dimensionamiento.csv).

## 4. Qué material usar en cada momento

- **En directo**. Abrir la prueba de carga en 96 usuarios y después la propuesta de integración. Mantener las dos ventanas preparadas.
- **En la reserva**. La cronología explica los precedentes. Las vistas de energía y proyección permiten responder preguntas técnicas. Para precios usar la fase 6.5, ya que las calculadoras anteriores parten de otros supuestos.
- **Para una futura validación**. Comparar el trámite habitual y el asistido con un portal autorizado. Registrar borradores correctos, ayuda, abandonos y espera hasta el primer sonido. Conservar la opción de atención humana.

Con el alcance actual se puede defender la propuesta sin nuevas pruebas. Las afirmaciones sobre autonomía real, ahorro comercial y rendimiento en Galaxy quedan como objetivos del piloto.

**[Fase 7.5 · Ráfagas extremas](fase75/kaggle/README.md)**. El 20 de diciembre se midieron hasta 256 solicitudes en el mismo instante. Con dos T4, delegar toda la voz redujo el P95 un 73,6 % en consultas sencillas y un 10,0 % cuando todas requerían Qwen. Son ráfagas de un turno con cola previa. La fase 3.5 distribuye los inicios a lo largo de cada minuto.
