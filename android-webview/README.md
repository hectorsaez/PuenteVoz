# App PuenteVoz (WebView)

App Android que abre la web de PuenteVoz a pantalla completa, sin navegador ni enlaces:
el usuario toca el icono y ya está hablando con PuenteVoz. La interfaz es la misma web
que sirve el servidor, así que la app y la web se comportan siempre igual.

Pensada para un **entorno controlado** en el que el portátil servidor y los móviles
están en la misma red Wi-Fi. La app nativa anterior sigue en `../android-app`.

## Cómo funciona

- El servidor se arranca con `./iniciar_servidor.sh` (o Ctrl+Shift+B en VS Code) eligiendo
  la red **1 = red local**. Fija la IP del portátil en esta Wi-Fi (`scripts/ip_fija.sh`)
  y abre el puerto **8000 por HTTPS** solo para la propia subred
  (p. ej. `192.168.18.0/24`) y para el portátil; el resto recibe un 403.
- El certificado HTTPS es propio (`scripts/certificado_lan.sh`, en `data/certs/`). La app
  **solo acepta la clave de ese servidor**, comparando la huella SHA-256 de su clave pública;
  cualquier otro servidor se rechaza. La clave se crea una vez y se conserva: si cambia la IP,
  el certificado se renueva con la misma clave y la app sigue valiendo. Sin HTTPS, Android no
  deja usar el micrófono.
- **La app no depende de la IP.** Al arrancar prueba la última dirección que funcionó y la de
  la compilación; si no responden, busca el servidor en la Wi-Fi (mDNS, servicio
  `_puentevoz._tcp`, que anuncia `scripts/anunciar_lan.py` en modo red local). Si tampoco lo
  encuentra (hay Wi-Fi que bloquean mDNS), pide escribir la dirección que muestra el portátil
  («En el móvil: https://…»). Antes de cargar la página y enviar el token comprueba la clave.
- La dirección inicial, el token y la huella de la clave se guardan en `puentevoz.properties`
  (generado por `scripts/certificado_lan.sh`, **no se versiona**) y se compilan dentro de la app.
- Solo carga páginas del servidor; los enlaces externos (p. ej. el portal municipal) se
  abren en el navegador. El micrófono solo se concede al servidor.
- No permite copias de seguridad en la nube y borra caché e historial al cerrarse.

## Compilar e instalar

```bash
./scripts/certificado_lan.sh                 # desde la raíz: crea puentevoz.properties
cd android-webview
./gradlew assembleDebug                      # o abre la carpeta en Android Studio
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Solo hay que recompilar si cambian el token o la clave (`certificado_lan.sh --clave-nueva`,
que guarda la anterior en `data/certs/`). Un cambio de red o de IP no lo requiere.

## Cortafuegos del portátil

Si `ufw` está activo, permite el puerto solo desde la subred (una vez):

```bash
sudo ufw allow from 192.168.18.0/24 to any port 8000 proto tcp
```

## Seguridad

El token va dentro del APK: quien tenga el APK y esté en la misma red puede usar el
servidor. Es aceptable en un entorno controlado de pruebas; para usuarios reales hará
falta un sistema de cuentas. No subas el APK ni `puentevoz.properties` a GitHub.
