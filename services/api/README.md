# Servicio de entrada (móvil → PuenteVoz)

Una web app instalable (PWA) graba la voz con el micrófono del móvil y la envía
a un servidor que ejecuta STT → orquestador y devuelve la respuesta.

```
móvil (PWA) ──WAV 16 kHz──▶ POST /api/sesiones/{id}/audio ──▶ STT ──▶ orquestador ──▶ texto (+ url del portal)
```

- El cliente convierte la grabación a WAV PCM16 mono 16 kHz en el propio navegador;
  el servidor no necesita `ffmpeg` y funciona igual con Android e iOS.
- El audio y las transcripciones solo viven en memoria: no se guardan en disco ni en logs.
- Todas las rutas `/api/*` (salvo `/api/salud`) exigen un token `Authorization: Bearer`.
  Si no defines `PUENTEVOZ_TOKEN`, se genera uno aleatorio al arrancar.
- Las respuestas se leen en voz alta con **Piper** (local, en CPU, sin enviar el texto a
  servicios externos). `GET /api/sesiones/{id}/voz` devuelve el WAV de la última respuesta
  de esa sesión; no acepta texto arbitrario. La app tiene botones para silenciar (🔊/🔇)
  y repetir (🔁), y deja de hablar al empezar a grabar. `--sin-voz` la desactiva.

## Arrancar el servidor

Desde la raíz, con los pesos de BETO y E5 y la calibración instalados (ver
`docs/artefactos_colab.md`):

```bash
PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared \
uv run --with-requirements datasets/voz/requirements_stt.txt \
       --with-requirements datasets/recomendacion/requirements.txt \
       --with "piper-tts>=1.3" --with huggingface_hub \
python -m api --checkpoint-beto models/BETO --resumen-benchmark data/resumen_benchmark.json
```

`scripts/servidor_android.sh` hace lo mismo para la app Android y la web a la vez: lee
`PUENTEVOZ_TOKEN` de `.env`, escucha en `0.0.0.0:8000` (cambiable con `PUENTEVOZ_HOST` y
`PUENTEVOZ_PUERTO`) y pasa cualquier argumento extra a `python -m api`.

Opciones útiles: `--stt tiny|base|small|turbo|wav2vec2` (por defecto `small`),
`--sin-web` (solo catálogo municipal, sin claves), `--sin-voz`, `--port`, `--dispositivo cuda|cpu`.
Para la búsqueda en internet hacen falta `ANTHROPIC_API_KEY` y `TAVILY_API_KEY` en `.env`.

Al arrancar imprime una URL del tipo `http://localhost:8000/#t=<token>`. El token va
en el fragmento (`#t=`), que el navegador no envía al servidor ni queda en sus logs;
la app lo guarda en `sessionStorage` y lo borra de la barra de direcciones.

## Modo privado (datos sensibles)

PuenteVoz promete no guardar datos sensibles de sus usuarios. Durante las pruebas el
modo privado puede estar desactivado; **en producción debe estar activado**, con
`PUENTEVOZ_MODO_PRIVADO=1` en `.env` o con `--modo-privado`. Al arrancar, el servidor
indica si está activado o no, y `GET /api/salud` lo devuelve en `modo_privado`.

| Con el modo privado | Motivo |
|---|---|
| `--depurar` no se permite | Escribiría transcripciones en el log |
| Logs sin trazas de excepciones | Sus mensajes podrían contener texto del usuario |
| `Cache-Control: no-store` en `/api/*` | El navegador o un proxy no guardan respuestas ni audio |
| Sesiones caducan a los 10 min sin actividad (30 en pruebas) | Los datos personales en memoria duran lo mínimo |
| Sin volcados de memoria si el proceso se cae | No acaban datos en disco |

**Temporal:** la búsqueda web (Anthropic y Tavily) sigue activa también en modo privado,
así que la petición del usuario sale a esos servicios. Lo recomendable es sustituirla
por un LLM local que haga la búsqueda sin enviar el texto fuera del equipo.

Ya ocurre siempre, con o sin modo privado: el audio y las transcripciones solo se
procesan en memoria, STT (Whisper) y voz (Piper) son locales y el tráfico por Tailscale
va cifrado. La app Android guarda el último audio de respuesta en su caché
(`respuesta_piper.wav`); queda pendiente borrarlo en modo privado.

## Usarlo desde el móvil

**El micrófono solo funciona en páginas HTTPS** (o en `localhost`), así que abrir
`http://<ip-del-portátil>:8000` en el móvil no sirve. Dos formas de resolverlo:

- **Red local + app PuenteVoz (WebView).** En un entorno controlado donde todos usan la
   misma Wi-Fi: `./iniciar_servidor.sh` con la red 1 (local) fija la IP y abre el puerto 8000 por HTTPS solo a la propia
   subred, y la app de `android-webview/` abre la web sin navegador. Ver
   [android-webview/README.md](../../android-webview/README.md).
0. **Tailscale (recomendado para el equipo).** Con Tailscale instalado y la sesión iniciada
   en el portátil y en el móvil (misma tailnet), y con MagicDNS y HTTPS Certificates activados
   en el panel de Tailscale, ejecuta `./scripts/tailscale_https.sh`: publica el puerto en
   `https://<equipo>.<tailnet>.ts.net` con un certificado válido, solo dentro de la tailnet.
   Abre en el móvil `https://<equipo>.<tailnet>.ts.net/#t=<token>`; en la app Android pon esa
   URL `https://…` en `ConfigServidor.HOST`. Con `PUENTEVOZ_HOST=127.0.0.1` en `.env` el
   servidor deja de estar expuesto en la red local. `./scripts/tailscale_https.sh apagar` lo retira.
1. **Túnel HTTPS (lo más simple).** Con el servidor escuchando en `127.0.0.1`,
   crea un túnel (por ejemplo `cloudflared tunnel --url http://localhost:8000` o
   Tailscale con `tailscale serve`) y abre en el móvil la URL HTTPS que te dé,
   añadiendo `/#t=<token>`. El túnel hace público el servidor mientras esté activo:
   el token es lo único que protege el acceso y el uso de tus claves de pago.
2. **Red local con certificado propio.** Genera un certificado de confianza con
   `mkcert` (instalando su CA en el móvil) y arranca con
   `--host 0.0.0.0 --ssl-certfile cert.pem --ssl-keyfile clave.pem`.
   Con un certificado autofirmado sin instalar, muchos móviles bloquean el micrófono.

Una vez abierta, en Chrome/Android: menú → «Instalar aplicación» (o «Añadir a pantalla
de inicio»). En iOS: Compartir → «Añadir a pantalla de inicio».

`--sin-token` desactiva la autenticación y solo se permite con `--host 127.0.0.1`.
No expongas el servidor a internet sin token.

## Pruebas

```bash
uv run pytest services/api
```

Usan dobles de STT y orquestador: no requieren modelos, red ni micrófono. La interfaz
del navegador (captura de micrófono, conversión a WAV) no tiene tests automáticos y
conviene probarla en un móvil real. En particular, la reproducción automática de la voz
depende de las políticas del navegador (iOS es el más estricto).

### Prueba del formulario municipal en Safari o Chrome para Mac

En Safari, ve a **Safari → Ajustes → Avanzado** y activa las funciones para desarrolladores web.
En **Ajustes → Desarrollador → Añadir extensión temporal**, selecciona
`services/api/extension-municipal`. Activa PuenteVoz en **Extensiones** y permite el acceso
a la demo en localhost y al portal www.valencia.es cuando Safari te lo pida.
Recarga la demo si estaba abierta. La instalación temporal caduca al salir de Safari o tras 24 horas.

Si el portal muestra un aviso cuyo único efecto identificable es dejar ver el
formulario, PuenteVoz te muestra el texto y pregunta si puede pulsar ese botón.
Un sí en el turno siguiente autoriza solo ese aviso, en esa página, una vez.
Tras pulsarlo, la extensión intenta leer los campos de la misma solicitud.
Si cambia el aviso, el sitio pide iniciar sesión o verificar la identidad, o menciona
privacidad, pagos, firma o envío, el agente no pulsa nada y ofrece «Revisar en el portal».
El acceso es de lectura; no se rellenan datos ni se envía la inscripción.

El aviso informativo municipal sobre correo, SMS y requisitos de edad, padrón y
jubilación tiene un tratamiento específico. Si coincide con el diálogo
informativo oficial y dispone de su cruz de cierre, PuenteVoz pregunta si
puede cerrarlo. Si la ficha correcta ya está cargada, solo extrae las etiquetas y deja intacto el aviso.
Cuando hace falta cerrar, el agente usa solo esa cruz: no afirma que la persona reúna
los requisitos ni selecciona una casilla de condiciones.



Si ya tenías una versión anterior, vuelve a cargar la carpeta de la extensión y recarga PuenteVoz.
Comprueba que Safari muestra la versión **0.7.0**. El resultado correcto es que el borrador y sus
campos aparezcan en PuenteVoz, no que la app te deje en un enlace. Si el portal pide iniciar sesión,
no se leen ni se copian esos campos de acceso.

En Chrome, abre `chrome://extensions`, activa **Modo de desarrollador**, pulsa **Cargar descomprimida**
y selecciona `services/api/extension-municipal`. Si ya tenías la extensión instalada, recárgala
desde el gestor de extensiones. Después recarga la demo.
Para reproducir el caso del catálogo, añade `--sin-web --port 8000` al comando de arranque.
El catálogo se consulta sin claves de búsqueda. La lectura del portal municipal requiere internet.

En una conversación nueva, di «Me gustaría reservar invitaciones para el circo Wonderland en Valencia»,
acepta la propuesta y pide ver la solicitud, por ejemplo «Muéstrame aquí el impreso de inscripción».
La intención se clasifica con BETO sin comparar la frase con una lista. PuenteVoz te pedirá una
confirmación explícita: di «sí» para continuar. La extensión busca en una pestaña en segundo plano un
único botón **Inscribirse** asociado a esa actividad. Solo devuelve campos si identifica la **Solicitud
avanzada de inscripción** de la actividad. Abrir la solicitud puede iniciar una reserva temporal.

El **Borrador de inscripción** aparece en PuenteVoz y el asistente anuncia sus primeros campos.
Di «dime qué datos pide el formulario» para oír la lista completa. Si aceptas la ayuda y autorizas
el uso de datos, el asistente pide y confirma los campos
compatibles uno a uno. Los valores confirmados se conservan en memoria en la sesión de PuenteVoz.
El Ayuntamiento recibe únicamente la apertura de la ficha y la solicitud inicial del portal. El
borrador no se copia al portal ni se envía como inscripción. Si el portal pide identificación o la
solicitud es ambigua, PuenteVoz detiene la apertura.

Para comprobar otros formularios públicos en los dominios admitidos, añade `--with playwright` a
`uv run` en el arranque e instala Chromium con `uv run --with playwright playwright install chromium`.
PuenteVoz muestra los campos que ha logrado identificar. Cuando solo ha localizado una página,
la identifica como tal.


### Prueba local del diagnóstico de peticiones

Usa un puerto TCP local con BETO y E5 reales, catálogo local y un formulario simulado.
Las frases se envían a la misma API de la app. Para añadir Whisper con audio sintético
de macOS, usa la opción --audio (requiere la voz Mónica y el modelo base ya descargado).

    PYTHONPATH=services/api/src:services/orchestrator/src:services/intent/src:shared uv run --offline --no-sync --with-requirements datasets/voz/requirements_stt.txt --with-requirements datasets/recomendacion/requirements.txt python scripts/validar_diagnostico_por_puerto.py --port 8765 --audio

No realiza pagos, inscripciones ni solicitudes al Ayuntamiento. El servidor de prueba
solo escucha en 127.0.0.1 y se cierra al terminar.

La regresión del circo comprueba en una misma sesión que «Gracias» deja la oferta
pendiente, «¡Sí!» elige la actividad sin abrir ni enviar el formulario, y repetir
la petición, incluso con «silco», indica el siguiente paso sin repetir la búsqueda.
Para reproducir el diálogo completo también con audio sintético, añade `--voz-neutra`
a `--audio`. Es el ajuste de la demo para este caso corto: Whisper Base con
`--stt-prompt "" --haces 5`, sin cambiar los valores por defecto del servidor.

La prueba también verifica «Muestra el formulario» a la primera, después de
elegir una actividad, y con una respuesta intermedia. BETO recibe el mismo contexto
de formulario pendiente aunque cambie la última respuesta visible. La petición no
abre el portal: solo un sí en el turno siguiente envía la orden a la extensión.

Las conversaciones de recuperación comprueban que un resultado no verificable,
una negativa, el silencio o una frase dudosa no condicionan una petición nueva.
El catálogo local no sustituye al buscador de trámites y no permite tramitar el DNI.
