# Fase 3 · Qué puede asumir cada dispositivo

**Decisión para el prototipo.** Empezar por la lectura local. El móvil puede leer la respuesta mientras el servidor atiende al siguiente usuario. La pregunta comercial es si también disminuye la espera de los usuarios que dependen del servidor. La fase 3 compara ese grupo por separado.

## 1 y 3 · Gamas Galaxy y controles de otros fabricantes

| Segmento | Samsung | Control Android | Primera prueba adicional tras validar la voz |
|---|---|---|---|
| 4 GB | [Galaxy A16 4G, 128 GB](https://www.samsung.com/es/business/smartphones/galaxy-a/galaxy-a16-black-128gb-sm-a165fzkbeub/buy/) | [OPPO A40, 4 GB, Snapdragon 6s 4G Gen 1](https://www.oppo.com/es/smartphones/series-a/a40/specs/) | Mantener escucha, interrupción y repetición al cambiar de aplicación. Medir recargas por presión de memoria. |
| 8 GB | [Galaxy A56 5G, Exynos 1580](https://www.samsung.com/es/business/smartphones/galaxy-a/galaxy-a56-5g-awesome-graphite-256gb-sm-a566bzkceub/buy/) | [Redmi Note 14 5G, Dimensity 7025-Ultra](https://www.mi.com/es/product/redmi-note-14-5g/specs/) | Probar dictado del sistema en español sin red y medir errores de nombres y cifras. |
| 12 GB | [Galaxy S25, Snapdragon 8 Elite](https://www.samsung.com/es/business/smartphones/galaxy-s/galaxy-s25-sm-s931bzsgeub/buy/) | [OnePlus 13, Snapdragon 8 Elite](https://www.oneplus.com/global/13/specs) | Comparar el mismo modelo de transcripción, versión, precisión, audios y duración. Medir degradación térmica durante 20 minutos. |

Son variantes de referencia. Los pares de 4 y 8 GB comparten capacidad nominal de RAM y difieren en otros componentes. El par de 12 GB permite aproximar también el procesador. La RAM disponible y la aceleración efectiva se miden en ejecución. Sin resultados físicos no hay clasificación de ganadores. Para atribuir una mejora a Samsung se debe repetir en el mismo Galaxy con la optimización específica activada y desactivada.

## 2 · Selección de modelos

| Componente | Evidencia actual | Decisión |
|---|---|---|
| Voz del sistema | La app Android ya tiene un respaldo. Safari ofrece una prueba independiente. | Primera candidata en todos los equipos. Exigir voz local española, pronunciación y reproducción sin red. |
| Piper | Pico del proceso de 462 MiB en el M1 con CPU. | Mantener como respaldo de servidor para dispositivos sin voz adecuada. |
| Whisper Base y Small | En el M1, p95 de 697 y 1.611 ms y picos de 721 y 1.328 MiB. Una frase sintética repetida. | Ensayar Base primero por tiempo y memoria. Contrastar con Small ante errores. Validar voces humanas antes de enviar transcripciones al diálogo. |
| Reglas, BETO y E5-small | BETO y E5 suman unos 217 MiB solo en pesos si se cuantizaran íntegramente a 8 bits. | Las reglas de formato pueden asistir al dictado. Conservar validación, intención y catálogo en servidor. Adelantar un clasificador aislado sigue requiriendo consulta del estado remoto. |
| Qwen 1.5B y LoRA | Unos 736 MiB ideales para pesos a 4 bits, sin cachés ni ejecución. El código CPU solicita FP32. | Servidor compartido para consultas ambiguas y extracción. Sin implementación móvil validada. |

[Medidas locales](../fase1/README.md) · [Cálculos de pesos y referencias](../samsung-accesibilidad.md). Los picos incluyen el entorno Python. El dictado de sistema puede usar otro motor.

## 4 · Arquitectura adaptativa propuesta

1. Al iniciar, detectar idioma, voz instalada, disponibilidad sin red, preferencias y estado del dispositivo. Revalidar si cambia el motor. Una marca o una cifra de RAM por sí solas nunca habilitan una ruta.
2. **A, servidor.** Si falta voz local fiable, enviar el audio autorizado y recibir el WAV. Conservar siempre el texto y la función de repetir.
3. **B, lectura local.** Si pasa el control, enviar el audio, recibir el texto de voz y omitir la petición de síntesis. Ante error, cancelar la lectura y pedir una sola vez el WAV de esa revisión. Si ya empezó a sonar, ofrecer repetir. Descartar respuestas antiguas cuando el usuario interrumpe.
4. **C, dictado y lectura locales.** Solo tras validar reconocimiento, confirmación de datos y compatibilidad del servidor. La API actual trata /texto como escritura. Antes de activar C debe distinguir dictado y teclado. Ante fallo, pedir permiso antes de transmitir audio. Sin conexión, explicar que no se pueden consultar plazas ni plazos.
5. Conservar B solo si mejora la espera sin perder claridad, control por voz ni corrección. Comparar por equipo el p95 de fin de habla a primer sonido, fallos y reintentos. Un cruce de sesiones o aceptación incorrecta de un dato crítico detiene el piloto.

## Pruebas independientes

**Servidor.** [PuenteVoz_Fase3_Kaggle.ipynb](../../../notebooks/PuenteVoz_Fase3_Kaggle.ipynb). Internet, dos T4 y el dataset privado puentevoz_fase1.zip. Diez repeticiones de 8, 12 y 16 sesiones con 0, 25, 50, 75 y 100 % de lectura delegada. Comparar por separado a quienes reciben WAV frente al 0 % y a quienes reciben texto frente al 100 %. Observar fallos antes de interpretar el p95. Al 100 % no queda grupo WAV. Los segundos turnos se envían en cuanto llega el resultado, sin esperar la reproducción. El experimento caracteriza ráfagas sintéticas y no incluye reintentos móviles, red ni consumo.

**Safari.** Descomprimir [PuenteVoz_Safari.zip](PuenteVoz_Safari.zip) en el M1, conservar ambos archivos juntos y ejecutar Iniciar.command en una red privada. El lanzador necesita Python 3. Abrir la dirección de red que aparece en Terminal en los otros equipos antes de desconectar ninguno. La página no solicita micrófono ni transmite resultados. Cerrar el servidor con Ctrl+C cuando hayan cargado las tres páginas. En cada dispositivo seleccionar el equipo correcto y, si existe, la misma voz española. Desconectar la red, ejecutar en primer plano y anotar pronunciaciones incorrectas. Guardar el JSON antes de recargar. Si Safari lo abre como texto, usar Compartir y Guardar en Archivos. Si no aparece voz local, registrar la incidencia. No contabilizarla como latencia cero.

El [indicador de voz local](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) se contrasta con funcionamiento sin red. El [evento de inicio](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisUtterance/start_event) mide el aviso de Safari. Para medir el primer sonido físico, grabar con otro equipo la pantalla y el altavoz. Separar la primera lectura de las 30 siguientes. El primer intento no garantiza un arranque en frío. El M1 y el i5 permiten comparar equipos completos, sin aislar el efecto del chip. El iPhone 17 aporta evidencia móvil de Safari. Ninguno acredita rendimiento de Android o NPU Galaxy.
