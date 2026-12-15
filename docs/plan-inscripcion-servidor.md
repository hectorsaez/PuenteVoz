# Plan: inscripción completa desde el servidor

Fecha: 13/12/2026 · Rama base: `feature/ubicacion-y-plazos`

## Decisiones (13/12/2026)

- Se inscribe **en el momento**, en actividades con el plazo abierto. No se programan inscripciones
  futuras: obligaría a guardar datos personales hasta la fecha de apertura.
- Se desarrolla con un **portal simulado**; el formulario real se verá después, abriéndolo a mano una
  vez y guardando la página.
- Desactivado por defecto: `PUENTEVOZ_INSCRIPCION=simulado` (pruebas) o `real` (Ayuntamiento).

## Estado

| Fase | Estado |
|---|---|
| 0. Viabilidad con el portal real | Pendiente (el 13/12 una descarga simple recibió 503) |
| 1. Portal simulado + lector | Hecho: `datasets/portal_simulado/`, `resolver_pagina/portal_servidor.js` reutiliza `portal.js` |
| 2. Sesión de navegador por conversación | Hecho: `resolver_pagina/inscripcion.py` (un hilo para Playwright, contexto efímero por conversación) |
| 3. Datos y declaraciones por voz | Hecho: solo los campos que pide el formulario; declaraciones obligatorias una a una |
| 4. Relleno, envío y resultado | Hecho: resumen en pantalla, «sí» literal, localizador deletreado; datos borrados tras enviar |
| 5. Prueba real | Pendiente |

Tests: `services/orchestrator/tests/test_inscripcion_servidor.py` (12; los de navegador se saltan si no
está Playwright). Instalación: `uv sync --group inscripcion` y
`PLAYWRIGHT_BROWSERS_PATH=models/playwright uv run --group inscripcion playwright install chromium-headless-shell`.

### Conversación (portal simulado)

```
👵 quiero apuntarme a pintura
🤖 Tengo Pintura al óleo en Benicalap. ¿Te interesa?
👵 sí
🤖 ¿Quieres que te apunte yo? Para eso abro la ficha en la página del Ayuntamiento, que puede guardarte la plaza un rato. Dime sí o no.
👵 sí, apúntame
🤖 El Ayuntamiento avisa: «INFORMACIÓN MUY IMPORTANTE: …». ¿Sigo adelante? Dime sí o no.
👵 sí
🤖 Ya tengo el formulario. Para rellenarlo necesito tu nombre, primer apellido, …, correo y código postal. Solo los usaré para esta inscripción y los borraré al terminar. ¿Me das permiso? Dime sí o no.
   … dictado y confirmación de cada dato …
🤖 El Ayuntamiento pide que confirmes esto: «Declaro que estoy empadronado o empadronada en València». ¿Es así? Dime sí o no.
   … una por declaración obligatoria (las optativas, como el boletín, nunca se marcan) …
🤖 Ya está todo listo para apuntarte a Pintura al óleo en Benicalap. ¿Envío la solicitud? Dime sí o no.
👵 sí
🤖 Listo. He enviado tu solicitud para Pintura al óleo. El número de solicitud es P, V, 0, 0, 0, 1. Te llegará un correo del Ayuntamiento.
```

## Formularios a prueba de errores (13/12/2026)

Los datos dictados se interpretan en `services/intent/src/dictado.py` y, si no valen, se dice el porqué
(`AYUDA_DATO` en `orquestador/datos.py`), no un «no te he entendido».

| Dato | Se entiende | Se rechaza con ayuda |
|---|---|---|
| DNI / NIE / NIF | Cifra a cifra o en grupos («doce, treinta y cuatro…»), «zeta de Zaragoza», «i griega», NIE X/Y/Z, NIF especiales K/L/M, DNI antiguo sin cero, NIE antiguo con cero, sin letra (se calcula y se lee) | Letra que no cuadra, cifras de más o de menos, pasaporte. «Es un NIE» → explica cómo dictarlo |
| Teléfono | +34, 0034, «más treinta y cuatro», grupos hablados, dicho dos veces | Cifras de más o de menos, prefijo no español, números de servicio (900, 902…) |
| Correo | Símbolos dichos (# $ % & ' * + - / = ? ^ _ ` { } \| ~), letras deletreadas, cifras habladas, ñ → n, erratas del dominio (gmail.con, gmial, jemail), arroba pegada («arrobagmail») y comas de las pausas | Sin arroba, varias arrobas, sin dominio, puntos mal puestos, símbolos no válidos |
| Nombres | Tildes, ñ, ç, guiones, apóstrofos, partículas («María de los Ángeles», «Puig i Ferrer»); mayúsculas corregidas | Cifras, símbolos, iniciales, frases |

En el portal, cada valor se escribe en el formato que acepte el formulario (validación del propio
navegador: patrón, longitud, tipo): `12345678Z` o `12345678-Z`, `612345678` o `+34…`. El «Tipo de
documento» se elige según el número (DNI/NIF, NIE). Si el formulario o el Ayuntamiento rechaza un dato,
se vuelve a pedir solo ese dato y se reenvía.

Un dato mal oído que lleva señales del dato pedido (en el correo, «arroba», «@», «gmail» o «.com»; en el
DNI, el teléfono o el código postal, cuatro cifras o más) recibe su ayuda y **nunca se toma como una búsqueda
nueva**: antes, «Arrobajemail.com» borraba el borrador.

**Corregir sin reiniciar**: «cambia el teléfono», «el DNI está mal», «no, el correo está mal»,
«me he equivocado (en el nombre)» funcionan en cualquier punto del formulario, incluso tras el
«¿Envío la solicitud?». Solo se vuelve a pedir esa casilla; las declaraciones ya confirmadas no se
repiten. Un dato obligatorio que se salta («no tengo») se vuelve a pedir una vez.

## Objetivo

Que la persona mayor **no tenga que tocar el portal municipal**. PuenteVoz abre la ficha de la
actividad, reserva la plaza, rellena el formulario con los datos dictados por voz y, con un «sí»
explícito, envía la solicitud. Al final dice el resultado (y el localizador, si el portal lo da).

## Situación actual

| Pieza | Qué hace hoy | Límite |
|---|---|---|
| Recogida por voz (`orquestador/datos.py`) | Pide nombre, DNI, teléfono, correo… y los guarda solo en memoria | Termina en un **borrador**: «no se ha enviado nada» |
| Extensión del navegador (`extension-municipal/`) | En el navegador del usuario abre la ficha, lee los campos y los manda a `/formulario-municipal` | Solo en escritorio; **no rellena ni envía** |
| Lector Playwright del servidor (`resolver_pagina/formulario.py`) | Lee formularios de webs públicas | Solo peticiones GET; **se para** en el portal municipal |
| App Android | Abre el portal fuera de la app | PuenteVoz no ve el formulario |

Lo que el equipo ya sabe del portal (codificado en `portal.js`): el formulario se titula
«Solicitud avanzada de inscripción»; tiene nombre, NIF/DNI, teléfono y correo; antes puede salir un
aviso de requisitos (mayor de 60, empadronado, jubilado o pensionista, correo imprescindible); puede
pedir identificación o captcha; abrir la ficha **puede reservar una plaza temporalmente**.

## Diseño propuesto

```
«Sí, me interesa» → «¿Quieres que te apunte yo? Necesitaré tus datos» → sí
   ↓
Navegador del servidor (Playwright, una sesión por conversación, sin disco)
   1. Abre el listado y la ficha → «Inscribirme» (aquí se reserva la plaza)
   2. Lee los campos del formulario (lógica de portal.js, en Python)
   ↓
Recogida por voz SOLO de los campos que pide ese formulario (datos.py)
   ↓
Requisitos y declaraciones (empadronado, jubilado, privacidad…):
   se leen en voz alta y se confirman uno a uno con un «sí» literal
   ↓
Rellena el formulario → lee un resumen corto → «¿Envío la solicitud? Dime sí»
   ↓
Envía → lee el resultado del portal → «Ya estás apuntada a Acuarela. Te llegará un correo.»
```

### Reglas de seguridad

- **Nunca se envía sin un «sí» literal** a la pregunta final (ningún modelo, ni BETO ni Qwen, puede
  dar ese permiso; igual que hoy la autorización de datos).
- Las **declaraciones legales** (empadronado, pensionista, política de privacidad) las confirma la
  persona una a una; PuenteVoz no las acepta por ella.
- **Captcha, Cl@ve, certificado o contraseña** → se para y lo explica: no se intenta saltar.
  Plan para que la propia persona pase el captcha: `docs/plan-captcha.md`.
- Pagos o tasas → se para.
- Si algo no coincide (otra actividad, otro centro, un campo que no sabe rellenar) → se para sin
  enviar.
- Los datos personales siguen solo en memoria; el navegador del servidor usa un contexto efímero
  (sin cookies ni caché en disco) y se cierra al terminar, cancelar o caducar la sesión.
- En modo privado no se registra nada del formulario ni de la respuesta del portal.

### Pruebas

- **Nunca se prueba enviando datos inventados al portal real**: crearía inscripciones falsas en un
  sistema público.
- Se construye un **portal simulado local** (HTML con la misma estructura: listado, ficha, aviso de
  requisitos, formulario, confirmación, y variantes con captcha y login) para desarrollar y para los
  tests.
- La primera inscripción real, con los datos reales de una persona que lo autorice y en una
  actividad que de verdad quiera hacer.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| El portal rechaza navegadores automáticos (el 13/12 devolvió 503 a una descarga simple) | Comprobarlo antes de construir; si bloquea, volver a la opción «dentro de la app» |
| Cambios en el HTML del portal | Detección estricta: si no reconoce algo, para y no envía |
| Reserva temporal que no se completa | Solo se abre la ficha tras el «sí» de la persona; si cancela, se cierra la sesión |
| Inscribir a alguien en algo que no quería | Resumen final y «sí» literal antes de enviar |
| Condiciones de uso del portal / representación | Revisarlo con el equipo y, si hace falta, con el Ayuntamiento |

## Fases

0. **Viabilidad** (0,5 días): ver si el portal admite un navegador automático y cómo es el
   formulario real tras «Inscribirme» (requiere abrir una ficha: reserva temporal, sin enviar).
1. **Portal simulado** + lector de campos en Python (1 día).
2. **Sesión de navegador** por conversación y apertura de la ficha tras el «sí» (1 día).
3. **Recogida por voz guiada por los campos reales** y declaraciones una a una (1 día).
4. **Relleno y envío** con confirmación final, lectura del resultado (1–2 días).
5. **Prueba real** con una persona que lo autorice (sesión aparte).
