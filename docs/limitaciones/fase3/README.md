# Fase 3 · El mismo asistente en móviles distintos

[Comparativa de dispositivos, reparto de modelos y pruebas](dispositivos.md) · [Simulador para la presentación](arquitectura.html) · [Dispositivos de referencia y memoria de los modelos](../samsung-accesibilidad.md)

## Presupuesto de tiempo para la voz local

[Comparar ráfagas con una y dos T4](margen_voz.html) · [Datos de contraste](../fase2/kaggle/margen_movil.csv)

La gráfica utiliza 1.360 turnos de la fase 2 en condiciones con y sin Piper, hasta 16 sesiones. Al sumar 250 ms de red y arranque local a cada tiempo hasta texto con dos T4, cumplen 48 de 48 turnos con 12 sesiones y 60 de 64 con 16. Para alcanzar el 95 % con 16 se necesitan al menos 61. La referencia con voz remota mide hasta el WAV en el servidor. No permite estimar directamente la experiencia en el teléfono.

Para el piloto, empezar con 12 sesiones y repetir con 16. Registrar el tiempo total de cada turno hasta el primer sonido y contrastarlo con el objetivo. Evitar sumar percentiles de componentes distintos. La carga sostenida se analizará aparte con la fase 2.5 v2.

## Qué propondría a Samsung

«Al abrirse las inscripciones, todos necesitan una respuesta a la vez. Hoy un mismo servidor prepara cada voz por turnos. Queremos que cada Galaxy capaz de leer en español haga esa parte por sí mismo. Quien tenga un móvil más antiguo seguirá recibiendo la respuesta del servidor. A Samsung le proponemos validar cuánto trabajo puede asumir cada gama sin perder claridad al pronunciar nombres, direcciones y fechas».

La oportunidad para Samsung es validar una experiencia accesible en distintos segmentos y, si ofrece acceso a optimizaciones propias, medir la ventaja adicional en el mismo terminal. Un Android de otra marca también puede procesar voz localmente. La ventaja comercial de Samsung queda por demostrar. No contamos con que una televisión, nevera o reloj ceda su procesador a la aplicación.

## Decisión por capacidad

| Ruta | En el dispositivo | En el servidor | Cuándo elegirla |
|---|---|---|---|
| A · Referencia | Grabar y reproducir | Whisper, diálogo y Piper | Web actual o terminal sin voz local adecuada |
| B · Primera prueba | Grabar y leer la respuesta | Whisper y diálogo | Voz española instalada, inteligible y verificada sin red |
| C · Segunda prueba | Transcribir y leer | Validación, diálogo y acceso al portal | El dictado local supera las pruebas con nombres y cifras |

El diálogo mantiene BETO, E5, reglas y Qwen cuando corresponda. Cada turno llega al servidor. En C puede evitarse el envío de audio, pero el texto puede contener datos personales. Si falla el dictado local, pedir permiso antes de enviar audio y conservar la revisión del turno para evitar duplicados. Sin conexión al servidor no se puede prometer que el plazo o las plazas estén actualizados.

### Hallazgos del repositorio

- [La app nativa](../../../android-app/app/src/main/java/com/frentesamsung/puentevoz/PuenteVozViewModel.kt) prioriza la voz del servidor y usa TextToSpeech como respaldo. Para B, invertir la prioridad solo si la voz española pasa la prueba sin red. Conservar textoVoz, ritmo de lectura, repetición, interrupción y silencio. Ante fallo, cancelar la lectura local y recuperar la misma respuesta una sola vez. [La web](../../../services/api/src/api/web/app.js) solicita /voz. El cliente WebView no hereda automáticamente el código Kotlin de la app nativa.
- [La API](../../../services/api/src/api/app.py) protege el sintetizador con un bloqueo compartido por proceso. La entrada /texto marca escrito=True. En [el gestor](../../../services/orchestrator/src/orquestador/gestor.py), _extraer_dato_motivo exige letra en la ruta escrita de documentos. Para C hay que distinguir una transcripción de una entrada tecleada, preservar la revisión y comprobar los mismos requisitos de validación y confirmación de /audio. Probar con datos ficticios. El cambio está pendiente.
- [Android Voice](https://developer.android.com/reference/android/speech/tts/Voice#isNetworkConnectionRequired()) permite detectar si la voz exige red. Usar además una prueba sin conexión del componente aislado. [ML Kit Speech Recognition](https://developers.google.com/ml-kit/genai/speech-recognition/android) permite usar grabaciones idénticas. El proyecto declara minSdk 26 y Kotlin 2.2.10. La API en beta exige además comprobar modelo e idioma en ejecución. El modo básico requiere API 31 o superior. El avanzado incluye ciertos Galaxy S26 y Pixel, entre otros. No suponer que un S25 lo admite sin comprobar checkStatus. No se ha integrado esta dependencia.

## Qué enseña el simulador

La primera parte multiplica usuarios activos por turnos por minuto y aplica por separado las fracciones resueltas localmente. Con 1.000 usuarios, dos turnos por minuto y un 60 % de salidas locales se evitan 1.200 de 2.000 síntesis remotas por minuto. Es una hipótesis de demanda, sin equivalencia directa en GPU, energía o euros.

La segunda parte usa [texto con salida de voz](../salida.jsonl) y [Whisper Small](../fase1/sesiones.jsonl). Para cada turno sustituye el tiempo de solicitud del WAV por un valor editable. Con ocho clientes de texto, 11 de 32 turnos llegaron en dos segundos o menos. Si generar el audio local tardase 250 ms y el tramo previo permaneciese idéntico, llegarían 24 de 32. Los otros ocho ya superaban el objetivo antes de la síntesis. La concurrencia altera las colas, por lo que este cálculo no predice el rendimiento de una arquitectura desplegada. En las doce respuestas de voz Small con un cliente, ya se cumplía el objetivo en todos los casos. Un dispositivo lento podría empeorar el resultado.

## Cómo demostrarlo

1. Repetir A y B en el mismo Galaxy A16 y Galaxy S25. Añadir OnePlus 13 como control de gama alta. Para equipos compatibles, repetir C. Comparar después Android genérico y una integración Samsung sobre el mismo Galaxy. [El portal para socios](https://aisdk.developer.samsung.com/overview) es una vía a explorar, sin acceso confirmado ni funciones concretas presupuestas.
2. Usar [Samsung Remote Test Lab](https://developer.samsung.com/remote-test-lab) para verificar instalación, voces, compatibilidad y reproducción de muestras ficticias en equipos disponibles. La [transmisión de audio](https://developer.samsung.com/sdp/blog/en/2021/03/17/whats-new-in-remote-test-lab) añade demora. No cronometrar el sonido desde el navegador remoto. Para batería, micrófono real y percepción del usuario se requieren pruebas físicas.
3. Alternar el orden de las rutas en el mismo equipo, versión, Wi-Fi y servidor. Repetir los mismos audios de Wonderland, Benimaclet, Russafa, fecha y código postal. Separar inicio en frío y uso estable. Registrar al menos 30 repeticiones por condición para exploración, sin confundir repeticiones con voces distintas.
4. Medir p50 y p95 desde fin de habla hasta primer sonido útil, exactitud de nombres y cifras, respuesta correcta en plazo, ayudas, llamadas a /voz y /audio, bytes, reintentos, consumo y temperatura. Mantener el WAV completo como métrica secundaria comparable con Kaggle. Si se acepta un dato incorrecto o se reproduce el turno de otra sesión, detener el piloto e investigar. Priorizar B solo si reduce carga sin empeorar la experiencia ni la corrección.

**Estado a 19 de diciembre de 2026.** Análisis del código, investigación documental y simulación terminados. Sin cambios en la app, sin acceso a SDK de socios ni pruebas en teléfonos, sin cifras medidas de ahorro. Kaggle podrá caracterizar el servidor. No sustituye a la validación del cliente.

## Resultados posteriores

[Lectura en los tres equipos Apple](safari/README.md) · [Ráfagas híbridas en Kaggle](kaggle/README.md)
