# Guía de diseño accesible de PuenteVoz

Fecha: 14/12/2026 · Se aplica a la interfaz web (`services/api/src/api/web/`), la app Android y los textos que
PuenteVoz dice o muestra.

## Fuentes y qué aporta cada una

| Fuente | Qué aporta |
|---|---|
| [UI from Mars — Cómo crear un diseño UX/UI accesible](https://uifrommars.com/como-disenar-web-app-accesible/) | Criterios concretos: contraste 4,5:1 (3:1 texto grande), no usar solo el color, jerarquía y espaciado, sin mayúsculas en títulos, áreas táctiles separadas, estructura para lectores de pantalla, textos breves |
| [Designlab — Accessibility and inclusion resources for UX designers](https://designlab.com/blog/accessibility-resources-ux-design) | El *cómo* trabajar: accesibilidad desde el inicio y para todos, diseño inclusivo, lenguaje claro, personas de accesibilidad, simuladores y pruebas con personas, ética y patrones honestos, sesgo algorítmico y diseño sostenible. No da cifras técnicas: remite a recursos |
| [WCAG 2.2 del W3C](https://www.w3.org/TR/WCAG22/) | La referencia técnica de los dos anteriores (contraste 1.4.3, contraste de componentes 1.4.11, tamaño de objetivos 2.5.8, etc.) |

## 1. Principios

1. **Accesible desde el principio, no al final.** Cada cambio de interfaz pasa la lista de la sección 9 antes del
   commit. Un arreglo de accesibilidad posterior cuesta más y suele quedarse a medias.
2. **Para todas las personas, sin que tengan que preocuparse de si funcionará** (Designlab): baja visión,
   daltonismo, lector de pantalla, audífono, temblor, poca experiencia digital.
3. **Diseño inclusivo** (Microsoft Inclusive Design Toolkit, citado por Designlab):
   - *Reconocer la exclusión*: preguntarse a quién deja fuera cada decisión. Ejemplo: solo voz excluía a quien
     no puede hablar o está en un sitio ruidoso.
   - *Resolver para una persona y extender a muchas*: «Escribir» nació para quien no puede hablar y sirve a
     cualquiera en un lugar con ruido o sin intimidad.
   - *Aprender de la diversidad*: probar con personas mayores reales, no solo con el equipo.
4. **La voz no sustituye a la pantalla ni la pantalla a la voz.** Todo lo que se dice se ve escrito, y todo lo que
   se ve tiene etiqueta para el lector de pantalla.

## 2. Criterios concretos (estado)

| Criterio | Referencia | Estado en PuenteVoz |
|---|---|---|
| Contraste de texto ≥ 4,5:1 (≥ 3:1 en texto grande) | UI from Mars, WCAG 1.4.3 | Hecho y medido en los dos modos (commit `acfd813`) |
| Bordes de campos, iconos y foco ≥ 3:1 | WCAG 1.4.11 | Hecho: borde de casilla ≥ 4,8:1, foco 5:1 |
| Nunca solo el color | UI from Mars | Hecho: bolita con icono, errores con icono y `role="alert"`, «Confirmado» con marca |
| Áreas táctiles grandes y separadas | UI from Mars, WCAG 2.5.8 | Hecho: botones ≥ 48 px (hablar 84-128 px), separación 8-16 px |
| Sin títulos en mayúsculas | UI from Mars | Hecho (ningún `text-transform: uppercase`) |
| Jerarquía y bloques | UI from Mars | Hecho: cabecera, conversación, borrador y pie |
| Estructura para lectores de pantalla | UI from Mars | Hecho (v0.2.5): `lang="es"`, regiones `main`, cabecera, pie y «Letra y colores»; registro de conversación que anuncia quién habla («Tú:», «PuenteVoz:», «Aviso:»); etiquetas en botones. axe-core sin problemas. **Falta probar con TalkBack** |
| Desplazamiento con teclado | WCAG 2.1.1 | Hecho (v0.2.5): la conversación se enfoca y se desplaza con el teclado |
| Botones con rótulo, no solo icono | Persona José | Hecho en tableta (v0.2.5): «Repetir», «Voz», «Letra», «Nueva». En móvil, solo icono por espacio, con etiqueta para el lector |
| Texto ampliable | WCAG 1.4.4 | Hecho: cinco tamaños, hasta el doble («Enorme») |
| Movimiento reducido | WCAG 2.3.3 | Hecho: `prefers-reduced-motion` para las ondas y la bolita |
| Formularios con rótulo visible y ayuda | WCAG 3.3.2 | Hecho en «Escribir»; los datos dictados explican el error («la letra no cuadra») |

## 3. Lenguaje claro

Designlab remite a *plain language* (plainlanguage.gov). Para PuenteVoz:

- **Una idea y una pregunta** por respuesta hablada (regla ya vigente); los detalles, en pantalla o a demanda.
- Hecho en v0.2.5 para los avisos de la página del Ayuntamiento (sin «portal», «iniciar sesión», «verificación»,
  «navegador»). Queda «Ya puedes usar la extensión», solo en el ordenador con la extensión.
- Palabras de uso diario: «la página del Ayuntamiento» mejor que «el portal»; «apuntarte» mejor que «tramitar la
  inscripción»; nada de «sesión», «token», «formulario verificado» en lo que oye la persona.
- Fechas y números como se dicen («15 de enero»), nunca «2027-01-15».
- Decir qué hacer, no solo qué falló: «Me falta la arroba. Dímelo así: …».
- Frases cortas, en activa y en segunda persona («Te apunto», «Dime sí o no»).

## 4. Personas de accesibilidad de PuenteVoz

Designlab recomienda personas y arquetipos (UK Gov, Cambridge, W3C WAI) cuando no hay acceso continuo a usuarios.
No sustituyen a las pruebas con personas reales (sección 6). Son ficticias.

| Persona | Situación | Qué necesita | Qué lo cubre hoy |
|---|---|---|---|
| **Carmen, 79** | Cataratas, ve borroso; tableta en el salón | Letra muy grande, alto contraste, nada que dependa de distinguir colores | Letra hasta «Enorme», modo oscuro, contrastes medidos, iconos además del color |
| **Vicente, 83** | Audífono, oye mal la voz sintética | Todo lo hablado, también escrito; poder repetir | Burbujas con todo el texto, botón «Repetir», voz silenciable |
| **Amparo, 74** | Temblor en las manos (párkinson) | Botones grandes y separados, sin gestos precisos ni pulsaciones largas | Botón de hablar enorme, un toque para empezar y otro para parar, separación entre botones |
| **José, 71** | Poca experiencia digital; mezcla castellano y valenciano | Lenguaje claro, tolerancia a cómo habla, que nada se rompa si se equivoca | Lenguaje claro, «Corregir sin reiniciar», confirmación de cada dato. **Falta medir Whisper y BETO con su forma de hablar** |
| **Rosa, 77** | Voz débil tras un ictus; a veces no le salen las palabras | Otra forma de decir las cosas | «Escribir» con el teclado |

## 5. Ética y patrones honestos

Designlab dedica una sección a diseño ético y patrones oscuros. Reglas de PuenteVoz (algunas ya en el plan de
inscripción):

- **Nada se envía ni se acepta sin un «sí» literal** de la persona; ningún modelo puede darlo.
- **Las declaraciones legales se confirman una a una**; las casillas optativas (boletín, SMS) **nunca** se marcan.
- **Sin urgencias falsas** ni mensajes que presionen («¡quedan pocas plazas!») salvo que sea un dato real y útil.
- **Salir siempre es fácil**: «cancelar», «borra mis datos» y «no» funcionan en cualquier punto.
- **Los datos personales solo en memoria** y se borran al terminar; modo privado sin registros.
- **Consentimiento informado en las pruebas**: grabar audio (`PUENTEVOZ_GUARDAR_AUDIO=1`) solo con permiso de
  quien habla. **Falta una hoja de consentimiento escrita** para las sesiones con personas mayores (Designlab
  enlaza una plantilla de userfocus.co.uk).

## 6. Pruebas

| Prueba | Cómo | Estado |
|---|---|---|
| Automáticas | Tests de la interfaz (`.cjs`) y de la API; contraste medido con script | Hecho |
| **Auditoría axe-core** (WCAG 2.0-2.2 A/AA y buenas prácticas) | Playwright + axe-core 4.10.2 en móvil y tableta, claro y oscuro, con la casilla y el panel de letra abiertos | Hecho (v0.2.5): 0 problemas, 39-40 reglas superadas; queda 1 aviso de contraste en la casilla que axe no puede medir (medido a mano: cumple) |
| Navegador sin pantalla | Playwright: móvil y tableta, claro y oscuro, flujo completo | Hecho para «Escribir» |
| **Simulación** (Designlab: Funkify, *proxy persona testing*) | Recorrer las tareas de la app «siendo» cada persona de la sección 4: visión borrosa, temblor, sin audio… | **Pendiente** |
| **Lector de pantalla** | TalkBack en la tablet: escuchar toda una conversación sin mirar | **Pendiente** |
| **Personas mayores reales** | Sesiones con tareas (como el banco ciego), con hoja de consentimiento | Hecho el banco ciego con voz; **pendiente con la interfaz nueva** |

## 7. Sesgo algorítmico

Designlab recoge casos de sesgo en algoritmos. En PuenteVoz los modelos deciden qué se entiende y qué se
propone:

- **Whisper y BETO** pueden entender peor a algunas personas (voz envejecida, acento valenciano, mezcla de
  idiomas). Medir la tasa de acierto por grupo cuando haya grabaciones con permiso, no solo la media.
- **El recomendador** ordena por cercanía al barrio: comprobar que no deja fuera, en la práctica, a quien vive
  lejos de los centros.
- **Los modelos de respaldo** (Qwen, NuExtract3) nunca aceptan ni envían nada: solo proponen y la persona
  confirma.

## 8. Diseño sostenible

Designlab incluye diseño centrado en el planeta (Website Carbon, Ecograder). PuenteVoz:

- La interfaz pesa **47 KB** (unos 12 KB comprimidos de JS y CSS), sin fuentes externas ni CDN.
- Los modelos funcionan en local; los LLM solo entran cuando las reglas no bastan.
- Website Carbon y Ecograder miden webs públicas; PuenteVoz va en la red local, así que se vigila el peso a mano.

## 9. Lista para cada cambio de interfaz

- [ ] ¿A quién excluye? Repasar las cinco personas de la sección 4.
- [ ] Contraste medido en claro y oscuro (texto ≥ 4,5:1; bordes, iconos y foco ≥ 3:1).
- [ ] Ningún estado solo con color (icono y texto).
- [ ] Botones ≥ 48 px y separados ≥ 8 px; la acción principal, la más grande.
- [ ] Rótulos visibles y etiquetas para el lector de pantalla; foco visible y orden lógico.
- [ ] Funciona con letra «Enorme» y en móvil, tableta y horizontal.
- [ ] Textos en lenguaje claro; lo hablado, también escrito.
- [ ] Nada se envía sin «sí»; salir siempre es fácil; sin presión.
- [ ] Sin dependencias externas nuevas que pesen o rastreen.
- [ ] Probado (tests y navegador sin pantalla); si cambia el uso, también con TalkBack.

## Pendientes

1. Probar con **TalkBack** una conversación completa.
2. Sesión de **simulación por personas** (sección 4) con la interfaz actual.
3. **Hoja de consentimiento** para las sesiones de prueba con personas mayores y para grabar audio.
4. Revisar en **lenguaje claro** el resto de textos del gestor (`orquestador/gestor.py`, `datos.py`); los avisos
   del Ayuntamiento ya están (v0.2.5).
5. **Medir el sesgo** de Whisper y BETO por forma de hablar cuando haya grabaciones con permiso.
