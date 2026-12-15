# Plan: verificaciones «no soy un robot» (captcha) en la inscripción

Fecha: 14/12/2026 · Rama base: `feature/inscripcion-servidor` · Relacionado: `docs/plan-inscripcion-servidor.md`

## Decisión del equipo (14/12/2026)

El captcha se trabaja **en paralelo**, fuera de la línea principal, para no aumentar la complejidad actual del
proyecto. **Mientras no haya un método para resolverlo, se asume que los portales no tienen captcha.** En la
práctica no cambia nada en el código: si aparece una verificación, PuenteVoz se para y lo explica, como hasta
ahora. Este documento recoge lo investigado y el plan para cuando se retome.

## Objetivo y límite

Que una persona mayor pueda **completar la inscripción aunque el portal municipal pida una verificación**
(captcha), sin bloquearse ni tener que pedir ayuda, salvo como último recurso.

**Límite, que no cambia este plan:** PuenteVoz **no resuelve captchas por su cuenta**. No usa servicios de
resolución, reconocimiento de caracteres, modelos ni trucos para que el navegador del servidor parezca una
persona. Un captcha es un control de seguridad del Ayuntamiento: saltarlo puede incumplir sus condiciones de
uso y sería justo lo contrario de lo que el plan de inscripción promete («se para y lo explica: no se intenta
saltar»). La solución es que **la propia persona pase la verificación**, con el menor esfuerzo posible, y que
PuenteVoz haga todo lo demás.

## Situación actual

| Pieza | Qué hace hoy |
|---|---|
| `extension-municipal/portal.js` | Detecta la verificación por el texto («captcha», «recaptcha», «soy humano», «no soy un robot») → bloqueo `verificacion` |
| `resolver_pagina/inscripcion.py` | Con `verificacion` o `identificacion` el navegador del servidor se para: `EstadoPortal("bloqueo")` |
| `orquestador/gestor.py` | Dice «El portal municipal pide que completes una verificación» y ofrece abrir la página |
| `datasets/portal_simulado/` | Una variante «Yoga suave» con una casilla «no soy un robot» |

## Fase 0 — lo que ya sabemos del portal real (14/12/2026)

Una sola petición de lectura a la página pública `https://www.valencia.es/apuntate-online/` (sin abrir ninguna
ficha). Copia en `revisiones/captcha/` (no se versiona).

| Hallazgo | Detalle | Consecuencia |
|---|---|---|
| **El captcha es Google reCAPTCHA v2, casilla «No soy un robot»** | Componente `Captcha` de PrimeFaces 8.0 (`captcha.js` carga `google.com/recaptcha/api.js`), idioma `es`, sin `size: invisible` → casilla visible, con imágenes o audio si Google desconfía | Tipo **B**: la ruta A (relevo de imagen) no aplica |
| Está en el **registro de cuenta** | Formulario «Registrarse» (correo, contraseña, confirmación, política de privacidad). Es el único captcha de la página | Si la inscripción exige cuenta, hay además un paso de **identificación** (tipo D) |
| El portal tiene **cuentas de usuario** | «Acceso usuarios» con correo y contraseña, recuperación de contraseña e inicio con **Google o Facebook** | Hay que saber si se puede inscribir sin cuenta («Solicitud avanzada de inscripción», que conoce `portal.js`) |
| Está detrás de **F5 Distributed Cloud** | Cabeceras `server: volt-adc`, `x-volterra-location` y cookies `TS…` (F5 ASM/Advanced WAF). F5 anuncia que detecta navegadores sin pantalla y marcos de automatización | Explica el 503 del 13/12. **El navegador del servidor (Playwright) puede ser bloqueado aunque no haya captcha**: la inscripción desde el servidor podría no ser viable en el portal real |
| La detección actual **fallaría** con reCAPTCHA | `portal.js` busca «no soy un robot» en el texto del diálogo, pero reCAPTCHA lo pinta dentro de un iframe de Google que la página no puede leer | Detectarlo por estructura: iframe `google.com/recaptcha`, `.g-recaptcha` o el widget `Captcha` de PrimeFaces |
| El **audio** de reCAPTCHA puede no estar disponible | Google a veces lo sustituye por «tu red puede estar enviando consultas automáticas» | Con un navegador automatizado sería aún más probable; en el dispositivo de la persona, menos |

**Lo que falta por saber**, y solo se ve tras pulsar «Inscribirse» en una ficha (lo que puede reservar una plaza):
si la solicitud exige cuenta, si lleva su propio reCAPTCHA y si sale siempre o solo cuando Google desconfía. Lo
debe mirar una persona a mano, en la tablet, sin enviar nada (lista al final de este documento).

## Cómo se hará según el tipo de verificación

| Tipo | Ejemplos | Ruta | Por qué |
|---|---|---|---|
| **A. Imagen o texto propio del portal** | «Escribe los caracteres de la imagen», suma sencilla, pregunta | **Relevo**: el servidor enseña la imagen en la tablet, la persona dice o escribe la respuesta y PuenteVoz la pone en la casilla | La respuesta es de la persona; el servidor solo la traslada |
| **B. Desafío de terceros** | reCAPTCHA v2 (casilla e imágenes), hCaptcha, Cloudflare Turnstile visible | **En el dispositivo**: la inscripción se hace en el propio navegador de la app, la persona toca la casilla y PuenteVoz la guía por voz y rellena el resto | Estos desafíos van ligados al navegador donde se muestran; reenviar los toques desde el servidor no es legítimo y además suele fallar |
| **C. Invisible** | reCAPTCHA v3, Turnstile gestionado | **En el dispositivo** (igual que B) | Puntúan el navegador; el del servidor puede salir sospechoso y no se debe disimular |
| **D. Identidad** | Cl@ve, certificado digital, usuario y contraseña | **Sin cambios: se para y se explica** | Es identificación personal, no un captcha; queda fuera |

En todos los casos: si la persona no puede (no ve bien la imagen, falla tres veces), se ofrece **audio** si el
portal lo tiene y, si no, **pedir ayuda a alguien o llamar al teléfono de atención municipal**, conservando lo ya
dictado durante la sesión (nunca después: los datos se borran al terminar).

### Ruta A — relevo de imagen (navegador del servidor)

```
El navegador del servidor ve la verificación
  ↓  captura SOLO el elemento del captcha (imagen) y, si existe, su versión en audio
La tablet la muestra grande, con «Otra imagen» y «Escuchar» (si el portal lo ofrece)
  ↓  «El Ayuntamiento quiere comprobar que eres una persona. Dime o escribe lo que ves.»
La persona responde (voz o teclado; las letras se interpretan con dictado.py: «be de Barcelona»…)
  ↓  PuenteVoz lee la respuesta para confirmarla: «He entendido K, 7, M, 2. ¿Lo pongo?»
Se escribe en la casilla y se sigue · si el portal la rechaza: nueva imagen (máximo 3 intentos)
```

- Nada sale a terceros: la imagen va del navegador del servidor a la tablet y se descarta.
- En modo privado no se registra ni la imagen ni la respuesta.
- Ojo con el tiempo: la imagen puede caducar y la plaza reservada también. Se mide el tiempo de cada paso.

### Ruta B/C — inscripción en el propio dispositivo

La app Android ya muestra PuenteVoz en un WebView. Se añade una **vista del portal dentro de la app**:

```
PuenteVoz sabe (fase 0) que ese portal pide un desafío de terceros
  ↓  en lugar del navegador del servidor, abre la ficha en un WebView de la app (solo el dominio del portal)
La persona sigue hablando con PuenteVoz (panel inferior); PuenteVoz guía por voz:
  «Toca la casilla que dice "No soy un robot"».
  ↓  un script inyectado SOLO en el portal (misma lógica que portal.js) lee el formulario,
     lo rellena con los datos dictados y detecta el resultado
Resumen y «sí» literal antes de enviar, como ahora
```

- El captcha lo resuelve la persona en su dispositivo: es su navegador y su interacción real.
- Reutiliza la detección de campos de `portal.js` y el relleno de `portal_servidor.js`.
- En el navegador del ordenador ya existe la extensión municipal; esta ruta es para la tablet y el móvil.
- Es la pieza más grande del plan: cambios en la APK (WebView del portal, inyección limitada a su origen,
  puente seguro WebView ↔ PuenteVoz) y una versión nueva de la app.

### Qué cambia con lo encontrado

- **La ruta principal pasa a ser la B (en el dispositivo).** Con reCAPTCHA v2 y F5 delante, la verificación y,
  probablemente, todo el envío tienen que hacerse en el navegador de la persona. Es lo legítimo y además lo que
  tiene más posibilidades de funcionar.
- **La inscripción desde el servidor queda como modo de pruebas** (portal simulado) hasta comprobar en la fase 0
  que el portal real no la bloquea. No se intentará disimular el navegador automático.
- **Si la solicitud exige cuenta:** la persona tendría que tener cuenta (o crearla, con su reCAPTCHA y la
  confirmación por correo). PuenteVoz puede guiarla por voz, pero la contraseña la escribe ella y nunca se
  guarda (tipo D). Esto hay que plantearlo también al Ayuntamiento.
- **La detección (fase 1) se hace por estructura**, no por texto, para que reCAPTCHA no pase inadvertido.

## Vía institucional (en paralelo y la más sólida)

Pedir al Ayuntamiento (servicio de personas mayores o sede electrónica):

1. **Alternativa accesible** al captcha (audio u otra modalidad). Las pautas WCAG la exigen para el contenido no
   textual, y muchas personas mayores no pueden con un captcha de imágenes.
2. **Un canal para servicios de asistencia**: una API de inscripción o una vía sin captcha para un servicio
   identificado, con las salvaguardas que pidan.
3. **Aclarar la representación**: que alguien (o algo) rellene en nombre de la persona con su consentimiento. Ya
   estaba como riesgo abierto en el plan de inscripción.

Si el Ayuntamiento ofrece 2, las rutas A y B pasan a ser un plan de contingencia.

## Fases

| Fase | Qué | Esfuerzo | Depende de |
|---|---|---|---|
| **0. Saber qué hay** | Hecho en parte (ver arriba): reCAPTCHA v2 en el registro, cuentas de usuario, F5 delante. Falta mirar a mano la solicitud tras «Inscribirse» (lista al final) | 0,5 días | Nada. **Bloquea el resto** |
| 1. Detección por tipo | Distinguir A, B, C y D por la estructura de la página (iframe de reCAPTCHA, hCaptcha o Turnstile; imagen junto a una casilla de «código»), no solo por el texto. Mensajes por tipo en el gestor, sin perder los datos ni la plaza | 0,5–1 día | 0 |
| 2. Ruta A | Relevo de imagen y audio, respuesta por voz o teclado con confirmación, reintentos | 1–1,5 días | **No aplica al portal actual** (usa reCAPTCHA); queda para otros portales |
| 3. Ruta B/C | Vista del portal en la app, script de relleno, guía por voz, versión nueva de la APK. **Ruta principal** | 2–4 días | 0, 1 |
| 4. Vía institucional | Escrito al Ayuntamiento con las tres peticiones | En paralelo | Equipo |
| 5. Prueba real | Con una persona que lo autorice, en una actividad que quiera hacer | Sesión aparte | 2 o 3 |

## Pruebas

- **Nunca contra el portal real con datos inventados** (regla del plan de inscripción).
- Portal simulado ampliado con variantes: imagen con respuesta conocida, imagen con audio, casilla, desafío
  invisible que rechaza, imagen que caduca y tres fallos seguidos.
- Tests como los de `test_inscripcion_servidor.py`: el servidor nunca rellena la verificación por su cuenta;
  la respuesta siempre sale de un turno de la persona; tras tres fallos se para sin enviar; en modo privado no
  se guarda nada.

## Métricas

| Métrica | Para qué |
|---|---|
| % de inscripciones que pasan la verificación | ¿La ruta funciona? |
| Intentos y tiempo por verificación | ¿Caduca la plaza o la imagen? |
| Abandonos en ese paso | ¿Hace falta otra alternativa? |
| Veces que se pide ayuda o audio | ¿El captcha es accesible para este público? Sirve de argumento ante el Ayuntamiento |

## Riesgos

| Riesgo | Mitigación |
|---|---|
| El portal real no tiene captcha o lo tiene solo a veces | La fase 0 lo dice; si no hay, el plan se queda en la detección (fase 1) |
| La persona no puede resolverlo (vista, motricidad) | Audio si existe; si no, ayuda de otra persona o teléfono municipal; argumento para la vía institucional |
| La plaza o la imagen caducan mientras se responde | Medir tiempos en la fase 0; pedir la verificación lo más tarde posible; avisar del tiempo |
| Cambia el tipo de captcha | Detección estricta: si no se reconoce, se para y se explica (como hoy) |
| Tentación de automatizarlo | Fuera del plan por diseño; los tests comprueban que la respuesta siempre viene de la persona |

## Lista para mirar a mano la solicitud real (fase 0, sin enviar nada)

Hacerlo **en la tablet**, en el navegador, con una actividad que a la persona le interese de verdad (abrir la
ficha puede reservar una plaza un rato). No escribir datos inventados ni pulsar «Enviar».

1. Abrir `https://www.valencia.es/apuntate-online/`, buscar la actividad y pulsar «Inscribirse».
2. Anotar qué sale antes del formulario: aviso de requisitos, petición de iniciar sesión, captcha o nada.
3. Si pide **iniciar sesión**: ¿hay alguna forma de seguir sin cuenta? Captura de la pantalla.
4. En la **solicitud**: ¿lleva la casilla «No soy un robot»? ¿Al marcarla aparecen imágenes? ¿Tiene el botón de
   **audio** (auriculares) y funciona?
5. Anotar cuánto tiempo da la página antes de caducar la plaza o la verificación, si lo dice.
6. Guardar la página (menú del navegador → «Descargar página» o captura) y cerrar sin enviar.

Con eso se cierra la fase 0 y se decide entre la ruta B en la app y la vía institucional.
