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
  **solo acepta ese certificado**, comparando su huella SHA-256; cualquier otro servidor
  se rechaza. Sin HTTPS, Android no deja usar el micrófono.
- La dirección, el token y la huella se guardan en `puentevoz.properties` (generado por
  `scripts/certificado_lan.sh`, **no se versiona**) y se compilan dentro de la app.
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

La opción de red local fija la IP del portátil en esta Wi-Fi, así que no debería cambiar.
Si aun así cambia, `certificado_lan.sh` genera un certificado nuevo y hay que recompilar e
instalar la app. Lo más robusto es reservar además la IP del portátil en el router.

## Cortafuegos del portátil

Si `ufw` está activo, permite el puerto solo desde la subred (una vez):

```bash
sudo ufw allow from 192.168.18.0/24 to any port 8000 proto tcp
```

## Seguridad

El token va dentro del APK: quien tenga el APK y esté en la misma red puede usar el
servidor. Es aceptable en un entorno controlado de pruebas; para usuarios reales hará
falta un sistema de cuentas. No subas el APK ni `puentevoz.properties` a GitHub.
