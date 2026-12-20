# PuenteVoz | Qué puede aportar Samsung y qué deben cambiar las webs

Investigación del 18 de diciembre de 2026 · Fases 3 y 4 · Fuentes primarias enlazadas. Las pruebas sobre móviles son propuestas salvo el perfil publicado por Qualcomm, que pertenece a un tercero.

## 3. La primera operación que trasladaría al móvil es la lectura en voz alta

Hoy el [cliente Android](../../android-app/app/src/main/java/com/frentesamsung/puentevoz/PuenteVozViewModel.kt) pide el audio al servidor si está disponible y usa TextToSpeech como alternativa. El [servidor](../../services/api/src/api/app.py) sintetiza las respuestas una a una por proceso. Es posible ensayar una política local aprovechando una función que ya existe. Así se puede estudiar la reducción de esperas sin cambiar el clasificador, la actividad ni el contenido de la respuesta.

En la prueba de texto con salida de voz, cada conversación de dos turnos añade dos llamadas a /voz. En una ráfaga de ocho sesiones hay 16 síntesis. Si cuatro clientes pueden leer localmente sus dos respuestas y no necesitan recurrir al servidor, quedarían ocho. La reducción del 50 % es de llamadas de síntesis. El resto del trabajo, el consumo móvil y los reintentos impiden equipararla a una reducción del 50 % del coste total.

### Qué comparar

| Equipo de referencia | Dato verificable | Ensayo y pregunta |
|---|---|---|
| [Galaxy A16 4G, 128 GB](https://www.samsung.com/es/smartphones/galaxy-a/galaxy-a16-black-128gb-sm-a165fzkbeub/) | 4 GB de RAM | Comenzar por voz del sistema y reglas simples. ¿Se conserva la fluidez en equipos modestos? |
| [Galaxy S25, 128 GB](https://www.samsung.com/es/business/smartphones/galaxy-s/galaxy-s25-sm-s931bzsdeub/buy/) | 12 GB de RAM y Snapdragon 8 Elite | Probar además transcripción local y después BETO cuantizado. ¿Se reduce la espera sin perder nombres ni cifras? |
| [OnePlus 13, variante de 12 GB](https://www.oneplus.com/global/13/specs) | Misma familia de chip y capacidad nominal de RAM similar | Control fuera de Samsung. Mantener la misma aplicación, modelos y versión de Android cuando sea posible. |

Son variantes concretas. La RAM instalada no equivale a memoria disponible para la aplicación. La comparación entre Galaxy permite estudiar diferencias de gama. Comparar dos terminales de gama similar ayuda a separar la marca del hardware, aunque quedan diferencias de controladores, refrigeración y sistema. Para probar una ventaja del ecosistema habría que comparar **en el mismo Galaxy** la ruta genérica y una optimización específica disponible para desarrolladores.

### Evidencia externa y alcance

- [Samsung describe una estrategia de IA híbrida](https://news.samsung.com/global/human-centric-hybrid-ai-opens-up-new-possibilities). Es un precedente de diseño. No presupone acceso a funciones privadas de Galaxy AI ni a la potencia de otros dispositivos del hogar.
- [Qualcomm AI Hub, ensayo j568l7z0g](https://aihub.qualcomm.com/jobs/j568l7z0g) publicó para el Galaxy S25 con Android 15 una estimación de **66,1 ms** y **131–137 MB** en inferencia del codificador de Whisper Small en NPU. Falta, entre otras etapas, la decodificación. No comparar ese número con los tiempos completos de Whisper Base en el Mac. No encontramos una medición equivalente de ese mismo codificador en el OnePlus seleccionado.
- Android permite consultar [si una voz necesita red](https://developer.android.com/reference/android/speech/tts/Voice#isNetworkConnectionRequired()) y [si existe reconocimiento en el dispositivo](https://developer.android.com/reference/android/speech/SpeechRecognizer#isOnDeviceRecognitionAvailable(android.content.Context)). Confirmar idioma, modelo instalado y funcionamiento desconectado. Un reconocedor del sistema puede usar un modelo distinto de Whisper. Separar esa comparación de la de hardware.
- Si se exportan modelos, validar los operadores, precisión y acelerador realmente utilizado. [ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/NNAPI-ExecutionProvider.html) documenta opciones de ejecución Android y posibles retornos a CPU. La disponibilidad de una NPU no garantiza que ejecute el modelo completo.

### Qué cabe en memoria

Cálculo sobre las formas de los tensores de los ficheros locales safetensors. MiB ideales de parámetros, sin activaciones, cachés, adaptadores, escalas de cuantización, índices ni memoria de Android. INT8 e INT4 son escenarios aritméticos, no modelos convertidos.

| Modelo | Elementos almacenados | FP32 | FP16 | INT8 | INT4 |
|---|---:|---:|---:|---:|---:|
| BETO | 109.860.877 | 419,1 | 209,5 | 104,8 | 52,4 |
| E5-small | 117.653.760 | 448,8 | 224,4 | 112,2 | 56,1 |
| Qwen2.5 1.5B | 1.543.714.304 | 5.888,8 | 2.944,4 | 1.472,2 | 736,1 |

La ruta CPU del [modelo Qwen](../../services/orchestrator/src/orquestador/qwen.py) solicita FP32. Solo los parámetros supondrían unos 5,75 GiB. La ruta CUDA contempla NF4. El intérprete y el dictado pueden compartir modelo y alternar LoRA bajo un cerrojo. No presupuestar dos copias salvo que se desplieguen por separado.

### Protocolo para decidir el reparto

1. **Control centralizado.** Medir el tiempo desde que termina el dictado hasta el primer sonido reproducido. Registrar la respuesta y si cumple el objetivo. Mantener el mismo servidor, red, catálogo y carga.
2. **Híbrida A.** Priorizar voz local comprobada en español y dejar el resto en servidor. Comparar inteligibilidad de nombres, plazos y cifras. Comprobar la vuelta a Piper cuando falte la voz instalada.
3. **Híbrida B.** Añadir transcripción en el dispositivo donde esté disponible. Medir errores en topónimos y cifras y número de aclaraciones. Enviar al servidor únicamente la información necesaria para cada tarea. Que el audio se quede en el dispositivo no implica que la transcripción deje de contener datos personales.
4. **Adaptativa.** Probar reglas y después BETO en local. Mantener catálogo actualizado, acceso al portal y Qwen en servidor inicialmente. Medir decisiones sensibles y exigir confirmación independiente. No repartir información de usuarios entre aparatos de terceros.
5. Alternar el orden de las configuraciones. Repetir audios idénticos con permisos y datos ficticios. Registrar versión, acelerador, tiempos de arranque y en caliente, memoria, errores y consumo durante 20 minutos. Usar [Power Profiler](https://developer.android.com/studio/profile/power-profiler) donde haya soporte o medidor externo. Comparar la temperatura inicial y final y las latencias de los últimos cinco minutos.
6. Elegir la ruta más rápida que mantenga los aciertos y no introduzca acciones sin permiso en la batería. Si no se acredita equivalencia, conservar el modo anterior. Un objetivo propuesto para el piloto es p95 inferior a 3 s. El p95 de laboratorio termina al recibir el WAV, antes de reproducirlo.

**Modelo de demanda.** Para U usuarios activos, r turnos por usuario y minuto y fracción efectiva f de respuestas leídas localmente, la demanda de síntesis remota es U × r × (1 − f) por minuto. Si una instancia dedica d segundos por síntesis, la ocupación teórica de su sintetizador serial es U × r × (1 − f) × d / 60. Por encima de 1 se acumula cola bajo carga continua. Para dimensionar se necesita medir d con la longitud real de las respuestas y la carga del resto del sistema. El tiempo de /voz incluye espera, por lo que no equivale a d.

## 4. Internet ya se ha adaptado a personas mayores

| Hito | Qué cambió | Aplicación concreta a PuenteVoz |
|---|---|---|
| [1999 · WCAG 1.0, W3C](https://www.w3.org/press-releases/1999/wcag/) | El W3C adoptó pautas de accesibilidad para que más personas con discapacidad pudieran consultar la web. | Mostrar cómo una etiqueta explícita permite a un lector de pantalla identificar qué se está pidiendo. |
| [2008–2010 · WAI-AGE](https://www.w3.org/WAI/WAI-AGE/) | El proyecto europeo estudió el envejecimiento y difundió recursos específicos para la web. Finalizó en 2010. | Dar tiempo para responder, repetir instrucciones y mantener lo ya introducido. Consultar la [guía del W3C para usuarios mayores](https://www.w3.org/WAI/older-users/). |
| [Febrero de 2022 · Protocolo bancario español](https://portal.mineco.gob.es/eu-es/comunicacion/Orriak/220221_np_banca.aspx) | Las entidades asumieron compromisos de simplificación de lenguaje y vistas en webs, aplicaciones y cajeros para personas mayores. | Acordar con las organizaciones qué datos se necesitan y mantener asistencia humana. Es un compromiso sectorial, no una medición de impacto. |
| [Abril de 2022 · BBVA España](https://www.bbva.com/es/es/bbva-lanza-una-adaptacion-de-su-app-en-espana-para-el-colectivo-senior/) | Una vista simplificada reunió movimientos, transferencias y petición de citas para clientes sénior. | Simplificar una tarea concreta. Preguntar qué actividad interesa antes de mostrar al usuario un catálogo entero. |

**Puente con vuestro estudio.** Una fecha puede referirse al nacimiento de la persona o al día de la actividad. Enseñar dos controles visualmente idénticos y revelar sus etiquetas. El W3C explica cómo [asociar controles y etiquetas](https://www.w3.org/WAI/tutorials/forms/labels/) y [comunicar errores y resultados](https://www.w3.org/WAI/tutorials/forms/notifications/). Una etiqueta accesible facilita interpretar el control. Para transferir información y confirmar una solicitud siguen haciendo falta permisos y mecanismos de integración.

En el [estudio propio de NuExtract3](../../datasets/formularios/README.md) se clasificaron bien 791 de 861 campos y se interpretaron íntegramente 54 de 100 formularios. Son formularios de prueba, no cien gestiones de personas mayores. Los errores en categorías desconocidas o excluidas sumaron 50 de los 70 errores. Una integración que explicite qué campos se pueden usar permite atacar ese problema. Queda por medir el efecto comparando los mismos formularios antes y después.

### Guion de 35 segundos

«En 1999, el W3C publicó sus primeras pautas de accesibilidad web. Años después estudió qué barreras encontraban las personas mayores. Y en España, la banca llegó a rediseñar sus aplicaciones para simplificar operaciones cotidianas. ¿Qué ocurre si a un asistente le pedimos algo tan simple como rellenar una fecha? ¿Es mi fecha de nacimiento o la fecha de la actividad? En nuestra prueba, el modelo acertó casi el 92 % de los campos, pero solo interpretó sin errores 54 de cada 100 formularios. Por eso proponemos trabajar con las entidades para que expliquen de forma inequívoca qué dato necesitan y para qué».

**Prueba de utilidad pendiente.** Hacer que personas mayores completen dos tareas equivalentes, alternando el orden del portal y PuenteVoz. Medir por separado encontrar la convocatoria, preparar los datos y terminar en un portal de prueba. Registrar ayuda, tiempo, errores y abandonos. Los precedentes justifican el diseño, pero no permiten afirmar que ya se ha ganado autonomía.
