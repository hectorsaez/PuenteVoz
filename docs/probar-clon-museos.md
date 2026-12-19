# Probar la compra de entradas con el clon de museos

El **clon** es una copia local de la web de venta de entradas de museos de València
(museosvalencia.omesa.es), con la misma estructura: cookies, calendario, cantidades, horas, formulario de datos
y casilla de protección de datos. Sirve para ver cómo PuenteVoz compra entradas **sin tocar la web real**: no
sale nada a internet, nada se compra de verdad y las compras se pierden al cerrar.

## Arrancarlo

```bash
./scripts/probar_clon_museos.sh            # PuenteVoz + clon, en el navegador de tu portátil
./scripts/probar_clon_museos.sh --tienda   # solo el clon, para verlo como lo vería una persona
./scripts/probar_clon_museos.sh --tablet   # PuenteVoz + clon para la app de la tablet (red local)
```

Cuando aparezca **«PuenteVoz listo»**, abre la dirección `http://localhost:8000/#t=…` que sale en la terminal
(el `#t=…` es la contraseña de esa sesión). Permite el micrófono o usa el botón «Escribir». Para parar: Ctrl+C.

Qué necesitas (lo comprueba el script):

- `models/BETO` y `data/resumen_benchmark.json`, como para arrancar PuenteVoz normalmente
  (`docs/artefactos_colab.md`).
- El Chromium de Playwright en `models/playwright`: si no está, el script lo instala la primera vez (necesita
  internet esa vez). En Linux, si faltan librerías del sistema: `uv run --group inscripcion playwright install-deps chromium`.
- Qwen (`models/llm/qwen2.5-1.5b-instruct`) es **opcional**: sin él se prueba solo con las reglas y BETO.
- No hace falta `.env`: si no tienes `PUENTEVOZ_TOKEN`, el script crea uno para esa sesión.

## Qué probar

Compra gratis completa (Museo de la Semana Santa Marinera, gratis como en la web real):

> «Quiero entradas para el museo de la Semana Santa Marinera» → «Sí» → «Sí» (abre la página) → «Dos» →
> «Mañana» → «A las once» → «Sí» (permiso de datos) → «maria punto garcia arroba gmail punto com» → «Sí» →
> «Sí» (protección de datos) → «Sí» (compra)

Al final da un localizador `SIM…` y la entrada en PDF, que se guarda en «Mis entradas».

Otros recorridos:

| Qué | Cómo empezar | Qué tiene que pasar |
|---|---|---|
| Evento de pago | «Quiero la visita nocturna a las Torres de Serranos» | Tras los datos se **para en la pasarela de pago**: PuenteVoz nunca pide ni dice datos de tarjeta |
| Día sin sesión | «Quiero ir al concierto de Navidad del Almudín» y pide «mañana» | Dice que ese día no hay y vuelve a preguntar el día |
| Gratis para mayores | «Quiero ir al taller familiar de Ciencias Naturales» → «Dos de mayores de sesenta y cinco» | Compra gratis |
| Datos nominativos | «Quiero ir a la ruta teatralizada de la muralla islámica» | Pide también nombre, apellidos, DNI y móvil |
| Cambiar la hora | En el resumen: «Mejor a las cinco de la tarde» | Repite el resumen con la nueva hora |
| Echarse atrás | «Cancela» en cualquier paso, o «No» al resumen | No compra nada |

Con `--tienda` puedes recorrer la misma compra a mano en `http://127.0.0.1:8765/apps/tickets/index.php` y
comparar.

## Lo que hay que saber

- Todo es de prueba: los eventos `c=90…94` son **inventados** y los correos y personas que uses no salen del
  portátil. Usa datos inventados igualmente.
- El servidor no guarda datos personales; el modo pruebas no graba audio salvo que se pida con
  `PUENTEVOZ_GUARDAR_AUDIO=1`.
- La compra en la **web real** (`scripts/museos_web_real.sh`) es otra cosa: aparta plazas de verdad y el último
  «sí» compra. Solo para quien quiera esa entrada y con sus propios datos.
- Pruebas automáticas contra el clon: `scripts/validar_museos.py` (200 casos) y, con `--casos casos_estres`, la
  prueba de esfuerzo de 400 conversaciones (`docs/pruebas-esfuerzo-2026-12-19.md`).
