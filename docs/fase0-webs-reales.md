# Fase 0: qué hacen de verdad las webs reales

Fecha: 17/12/2026 · Relacionado: `docs/plan-inscripcion-servidor.md`, `docs/plan-captcha.md`

Esta revisión decide el camino:
- **A**: el navegador del servidor rellena la web real.
- **B**: se rellena dentro de la app, en la tablet.

Son dos webs: el portal de actividades del Ayuntamiento y la venta de entradas de museos.
En total lleva una hora, más o menos.

## Reglas (se cumplen en todos los pasos)

- **No enviar nada**, no escribir datos inventados y no pagar. Si una pantalla obliga a escribir datos para seguir, la revisión se para ahí.
- En valencia.es, abrir una ficha **puede reservar una plaza** durante un rato. Por eso solo se abre la ficha de **una actividad que alguien quiera hacer de verdad**, y se abre una sola vez.
- No intentar saltar ningún captcha. Basta con anotar que está.
- Todo lo que se guarde va a `revisiones/fase0/`, que no se sube a GitHub.

## Qué hace falta

- La tablet, con Chrome (no la app de PuenteVoz).
- El portátil con Chrome, para guardar las páginas completas.
- La hoja de resultados del final de este documento.

---

## Parte 1. Portal de actividades: www.valencia.es/apuntate-online/

### En la tablet

1. Abrir `https://www.valencia.es/apuntate-online/`. Anotar si carga a la primera, si sale una pantalla de «comprobando el navegador» o una espera, y cuánto tarda.
2. Buscar la actividad elegida y abrir su ficha. Anotar si la ficha dice **plazas libres** o **plazo abierto**.
3. Pulsar **«Inscribirse»** y anotar qué sale **antes** del formulario:
   - un aviso de requisitos (copiar el texto o hacer captura);
   - una petición de **iniciar sesión**, con las opciones que ofrece (correo, Google, Facebook, Cl@ve…);
   - la casilla **«No soy un robot»**;
   - nada: va directa al formulario.
4. Si pide iniciar sesión, buscar si hay forma de **seguir sin cuenta**. Captura en ambos casos. **Parar aquí** si no la hay.
5. En el formulario («Solicitud avanzada de inscripción»), anotar:
   - todas las casillas, con su nombre exacto y si llevan `*` (obligatoria);
   - las casillas para marcar: privacidad, empadronamiento, jubilación, boletín…;
   - si lleva **«No soy un robot»**. Si lo lleva, marcarlo y anotar si salen imágenes y si hay botón de **audio** (auriculares). No resolver las imágenes;
   - si avisa de un **tiempo límite** («su reserva caduca en…») y cuánto es.
6. Captura de cada pantalla. **Cerrar sin enviar.**

### En el portátil

7. Abrir la misma ficha **solo si no reserva plaza otra vez**; si hay duda, saltar este paso. Pulsar Ctrl+S, elegir «Página web completa» y guardarla como `revisiones/fase0/valencia-formulario.html`.
8. Guardar igual el listado (`valencia-listado.html`) y una ficha sin abrir el formulario (`valencia-ficha.html`).

### ¿Bloquea el navegador automático?

9. Con una sola apertura del **listado público** (no de una ficha) desde el navegador del servidor. Este comando no rellena ni pulsa nada:

   ```bash
   cd ~/PuenteVoz && PLAYWRIGHT_BROWSERS_PATH=models/playwright uv run --offline --no-sync --group inscripcion python - <<'EOF'
   from playwright.sync_api import sync_playwright
   with sync_playwright() as p:
       b = p.chromium.launch()
       r = b.new_page().goto("https://www.valencia.es/apuntate-online/", timeout=30000)
       print("estado:", r.status, "| servidor:", r.headers.get("server"))
       b.close()
   EOF
   ```

   Anotar el estado:
   - **200** con el listado de verdad: no bloquea a la entrada;
   - **403/503**, o una página de comprobación: **bloquea**, y el camino es el **B**.

---

## Parte 2. Venta de entradas de museos: museosvalencia.omesa.es

### En la tablet

1. Abrir `https://museosvalencia.omesa.es/apps/tickets/index.php` y anotar si carga y cuánto tarda.
2. Elegir un museo **con entrada gratuita** y pulsar comprar.
   - **Paso 1, entradas y fecha.** Anotar:
     - los tipos de entrada y los precios;
     - si se elige el día con un calendario o escribiéndolo;
     - si hay límite de entradas.
     
     Elegir 1 entrada y un día.
   - **Paso 2, hora.** Anotar:
     - cómo se muestran las horas;
     - cómo se ven las que están **llenas**;
     - si sale un tiempo límite.
   - **Paso 3, datos.** Anotar:
     - las casillas y cuáles llevan `*`;
     - las casillas de privacidad;
     - si pide **iniciar sesión**;
     - si sale **captcha**.
     
     **Parar aquí, sin escribir datos.**
3. Volver al inicio con un museo o evento **de pago** y llegar igual hasta el paso 3, sin escribir datos.
   - Anotar si el importe aparece antes de los datos.
   - El paso del pago no se ve sin escribir datos; no forzarlo.
4. Hacer captura de cada paso.

### En el portátil

5. Guardar con Ctrl+S cada paso del museo gratuito:
   - `revisiones/fase0/museos-listado.html`;
   - `museos-paso1.html`;
   - `museos-paso2.html`;
   - `museos-paso3.html`.

   El HTML sirve para comparar con el clon (`datasets/portal_simulado/museos/`), del que salen los selectores de `entradas.py`.
6. Repetir con el comando del paso 9 de la parte 1, cambiando la dirección por la del listado de museos.

---

## Hoja de resultados

| Pregunta | valencia.es | Museos |
|---|---|---|
| Carga en la tablet (sí/no, segundos) | | |
| Pantalla de comprobación del navegador | | |
| Navegador del servidor: estado HTTP | 200 (18/12, listado) | 200 (18/12, listado) |
| Pide iniciar sesión (en qué paso) | | |
| Se puede seguir sin cuenta | | |
| Captcha (sí/no, en qué paso, tipo) | | |
| Captcha con audio | | |
| Tiempo límite de la reserva | | |
| Casillas obligatorias (nombres exactos) | | |
| Casillas para marcar (privacidad, declaraciones) | | |
| Diferencias con nuestro simulado o clon | | |
| Páginas guardadas en `revisiones/fase0/` | | |

## Resultado del paso 9 (18/12/2026)

Una sola carga del listado público de cada web con el navegador del servidor (Chromium sin pantalla de Playwright,
sin disimularlo), sin abrir fichas ni pulsar nada. Las páginas y el resumen están en `revisiones/fase0/`
(`*-listado-servidor.html`, `navegador-servidor-2026-12-18.json`), fuera de git.

| | valencia.es | Museos |
|---|---|---|
| Estado HTTP | **200** en 5,9 s; redirige a `actividades.xhtml` | **200** en 5,8 s |
| Pantalla de comprobación del navegador | No | No |
| Delante | F5 (`server: volt-adc`, `x-volterra-location: md2-mad`) | IIS 10, sin cortafuegos visible |
| Captcha en el listado | reCAPTCHA v2 cargado, pero dentro del diálogo oculto de **registro de cuenta**; no impide ver el listado | No |
| Contenido | El listado de verdad: «Programa de actividades para mayores 2026/2027», áreas, «Iniciar sesión», «Comprobar estado inscripción» | El listado de verdad, con los mismos 16 códigos de compra que el clon (`c=0…16` salvo el 14); el Museo Fallero no tiene venta en línea, igual que en el clon |

**Qué significa:** a la entrada, ninguna de las dos webs bloquea al navegador del servidor (el 503 del 13/12 era
con una descarga simple, no con un navegador). Esto **no** decide todavía el camino A: F5 puede comportarse distinto
al abrir una ficha o enviar, y falta ver si la solicitud de valencia.es pide cuenta o lleva su propio reCAPTCHA.
Eso solo se sabe con la parte a mano (pasos 1–6) y con la ficha de una actividad que alguien quiera hacer.

## Museos: compra recorrida hasta los datos y adaptador (18/12/2026)

Con el navegador del servidor, en el Museo de la Semana Santa Marinera (`c=12`, gratis), 1 entrada individual para
el 19/12 a las 12:00, parando en la pantalla de datos **sin escribir nada**. Páginas, capturas y el JavaScript
público de cada paso en `revisiones/fase0/museos-paso*` y `revisiones/fase0/js/` (fuera de git).

| | Web real | Clon antes del 18/12 |
|---|---|---|
| Al entrar | Aviso de cookies que tapa la página («Denegar») y la página en **valenciano** («CASTELLANO» la cambia; entrar ya con `idioma=castellano` da «Sesión finalizada») | Sin aviso, en castellano |
| Día | Calendario emergente (`#desfecha`, dos meses, «Ok»); al cambiar de día la tabla se vuelve a cargar con las cantidades a 0 | `#fecha`, escrito |
| Cantidad | Casilla `#s1`, `#s2`… con su lista (`.dropdown-ticket`). Individual 1–50, grupos 10–300 | Desplegable `#cantidad-…` (1–10 y 10–50) |
| Seguir | Botón de la barra de abajo (`#isig`) | `#siguiente` |
| Horas | Tabla `#tcontenido`: la hora en la cabecera de la fila y las plazas libres en una celda verde | `.franja` |
| Al tocar una hora | **Aparta las plazas** (`prereserva2.php`). La plaza del 19/12 a las 12:00 seguía apartada 45 minutos después | Nada |
| Datos | `email` (el único con «*»), `nombre`, `apellidos`, `tipdoc` + `dni`, `codvia` + `direccion`, `cp`, `textolocalidad`, `textoprovincia`, `movil`, `codpais`; casilla `condiciones` tapada por iCheck y **sin `required`**, pero sin marcarla no deja seguir | Ids propios, casilla con `required` |
| Captcha | No | No |
| Día sin visitas | La tabla de horas sale vacía (domingo 20/12/2026): el adaptador lo lee como «Ese día no hay horarios» | Todos los días tienen horas |

**Hecho:** el clon copia ahora esa estructura (cookies, calendario, listas, tabla de horas, plazas apartadas que
caducan a los 15 minutos, mismos ids, casilla tapada) y `resolver_pagina/entradas.py` es un solo adaptador que lo
lee todo de la página, igual en el clon que en la real. `scripts/probar_museos_real.py` (o el lanzador `scripts/museos_web_real.sh`, opción 1) lo prueba contra la web
real **hasta ver las horas**, sin tocar ninguna: funciona (16 horas leídas el 19/12 y el 05/02/2027). El servidor
solo usa la web real con `--museos-real` (nunca a la vez que `--clon-museos`).

**Sin ver todavía:** qué sale en la web real después de pulsar «Siguiente» con los datos (el justificante de una
entrada gratis y la pasarela de una de pago). Eso solo se sabe con la primera compra real de una persona que quiere
esas entradas y da sus propios datos. Si el adaptador no reconoce lo que sale, el diálogo dice que no ha podido
confirmarlo y que mire su correo antes de repetir.

## Cómo se decide

| Resultado | Camino |
|---|---|
| El navegador del servidor recibe 200, no hay captcha y no pide cuenta | **A**: adaptar los lectores al HTML guardado y activar el modo `real` |
| Bloquea el navegador del servidor **o** hay captcha | **B**: rellenar dentro de la app; el captcha lo toca la persona |
| Pide cuenta sin alternativa | PuenteVoz guía, pero la contraseña la escribe la persona y nunca se guarda |

Se puede decidir por separado para cada web. Por ejemplo, museos por A y valencia.es por B.
