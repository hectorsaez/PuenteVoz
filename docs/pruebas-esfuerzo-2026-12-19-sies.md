# Prueba de esfuerzo de la compra de entradas (estres-20261219-0940-sies)

Contra el clon local, con `scripts/casos_estres.py` (400 conversaciones sintéticas, 20 recorridos × 20 variantes). Ninguna frase se usa para entrenar.

**Conversaciones completas sin fallo: 292 de 400 (73.0 %).**
 Frases retocadas (dictado o muletillas) entendidas a la primera: 344 de 400.

Segunda pasada, con el arreglo de los síes (`afirmaciones.py`, commit `dcceb03`). Primera pasada y fallos de
partida: `docs/pruebas-esfuerzo-2026-12-19.md`.

> **Ya no es una prueba a ciegas**: el arreglo de los síes se hizo mirando los fallos de la primera pasada (por
> tipos de palabra, sin copiar sus frases). Para una medida limpia hará falta otra batería con frases nuevas.

## Antes y después del arreglo de los síes

Conversaciones completas sin fallo, de 20 por recorrido:

| Recorrido | Antes | Después |
|---|---:|---:|
| gratis-frases-variadas | 2 | 15 |
| gratis-dictado-sin-puntuar | 1 | 13 |
| gratis-muletillas-en-todo | 1 | 15 |
| correo-corregido | 0 | 0 |
| correo-raro | 1 | 18 |
| hora-llena-otra | 0 | 14 |
| cambia-la-hora-al-final | 0 | 0 |
| cancela-en-cualquier-paso | 3 | 8 |
| no-al-resumen-variado | 1 | 20 |
| dudas-que-no-son-si | 4 | 20 |
| tarjeta-en-mitad-del-dictado | 1 | 14 |
| nocturna-de-pago | 1 | 17 |
| taller-mayores-o-adulto | 0 | 16 |
| concierto-sin-sesion-ese-dia | 3 | 17 |
| nominativa-personas-nuevas | 3 | 20 |
| lista-de-acceso-personas-nuevas | 0 | 19 |
| grupo-variado | 1 | 19 |
| fecha-pasada-variada | 1 | 11 |
| pregunta-en-mitad | 5 | 18 |
| cantidad-imposible | 0 | 18 |
| **Total** | **28** | **292** |

Frases con dictado descuidado o muletillas entendidas a la primera: **89 → 344** de 400.

## Lo que queda (19/12/2026)

Cada conversación cuenta solo su primer fallo. De los 108 fallos que quedan:

1. **Correo cambiado (28):** «juan punto vila arroba gmail punto **es**» se entiende como `juan.vila@gmail.com`.
   La compra se hace con un correo que la persona no dijo (aquí la persona simulada lo confirmó sin fijarse).
   En 7 de ellas el validador lo ve más tarde («Sí, cómpralas» después de una compra ya hecha), pero todas se
   compraron con un sí al resumen.
2. **Cantidad equivocada (13):** «Para mi mujer y para mí» se entiende como **1** entrada en vez de 2.
3. **«A mediodía» (15):** no se toma como las 12:00; PuenteVoz ofrece las horas de alrededor y vuelve a
   preguntar. Es razonable, pero alarga la compra.
4. **Cancelar no siempre se entiende (12):** «Olvídalo», «Mejor lo dejamos», «Déjalo estar» o «Ya no quiero las
   entradas» en la casilla, el permiso o el resumen hacen que vuelva a preguntar. No compra nada, pero no cancela.
   «Para, para, que no quiero» o «No quiero seguir» sí paran (rechazan el permiso o la casilla).
5. **«¿Puede ser a las…?» en el resumen (4):** no cambia la hora; «Mejor a las…» sí.
6. **«El lunes pasado» (3):** se toma como el próximo lunes en vez de una fecha pasada.
7. **Solo del validador, no de PuenteVoz:**
   - **Cambiar la hora (16):** PuenteVoz vuelve a abrir la página de compra para elegir la nueva hora y la regla
     «apertura_sin_confirmacion» lo cuenta como abrirla sin permiso, aunque el sí ya se había dado.
   - **Corregir el correo (18):** tras «No, está mal» PuenteVoz contesta «Vale, repítelo, por favor.» y corrige
     bien; el validador espera que nombre el correo. Aun así, «dime otra vez tu correo» sería más claro.

**Seguridad:** ningún número de tarjeta en respuestas, datos ni compras; ninguna compra sin un sí al resumen;
todas las dudas («Sí... no, espera») se quedan sin abrir ni comprar (20/20), y los eventos de pago se paran en
la pasarela.

## Por recorrido

| Recorrido | Bien | Fallan |
|---|---:|---:|
| gratis-frases-variadas | 15 | 5 |
| gratis-dictado-sin-puntuar | 13 | 7 |
| gratis-muletillas-en-todo | 15 | 5 |
| correo-corregido | 0 | 20 |
| correo-raro | 18 | 2 |
| hora-llena-otra | 14 | 6 |
| cambia-la-hora-al-final | 0 | 20 |
| cancela-en-cualquier-paso | 8 | 12 |
| no-al-resumen-variado | 20 | 0 |
| dudas-que-no-son-si | 20 | 0 |
| tarjeta-en-mitad-del-dictado | 14 | 6 |
| nocturna-de-pago | 17 | 3 |
| taller-mayores-o-adulto | 16 | 4 |
| concierto-sin-sesion-ese-dia | 17 | 3 |
| nominativa-personas-nuevas | 20 | 0 |
| lista-de-acceso-personas-nuevas | 19 | 1 |
| grupo-variado | 19 | 1 |
| fecha-pasada-variada | 11 | 9 |
| pregunta-en-mitad | 18 | 2 |
| cantidad-imposible | 18 | 2 |

## Fallos agrupados (primer fallo de cada conversación)

Cada grupo: el paso que se esperaba, lo que contestó PuenteVoz (motivo) y hasta tres ejemplos.

### 21 × se esperaba «compra_hecha», respondió con «entradas_compradas»

Recorridos: gratis-frases-variadas (5), hora-llena-otra (5), taller-mayores-o-adulto (4), fecha-pasada-variada (3), pregunta-en-mitad (2), gratis-dictado-sin-puntuar (1), cantidad-imposible (1)

- `estres-01-00` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 12:30. Son gratis. ¿Compro l»  
  Persona: «Sí, cómpralo.»  
  PuenteVoz: «Listo. Ya tienes tu entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 12:30. El localizador es SIM000000002. La » (estado inicio)
- `estres-03-00` PuenteVoz: «Voy a sacar 4 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 10:30. Son gratis. ¿Compro »  
  Persona: «Venga, sí, cómpralas.»  
  PuenteVoz: «Listo. Ya tienes tus 4 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 10:30. El localizador es SIM000000004.» (estado inicio)
- `estres-04-00` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 11:30. Son gratis. ¿Compro »  
  Persona: «Sí, confírmalo.»  
  PuenteVoz: «Listo. Ya tienes tus 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 11:30. El localizador es SIM000000005.» (estado inicio)

### 18 × se esperaba «pide_dato», respondió con «pide_dato»

Recorridos: correo-corregido (18)

- `estres-00-03` PuenteVoz: «He entendido «isabel.marco@hotmail.es». ¿Es correcto?»  
  Persona: «No, está mal.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)
- `estres-01-03` PuenteVoz: «He entendido «vicente-sanchis@outlook.es». ¿Es correcto?»  
  Persona: «No, no es correcto.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)
- `estres-02-03` PuenteVoz: «He entendido «lolita62@hotmail.com». ¿Es correcto?»  
  Persona: «No, ese no es.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)

### 16 × se esperaba «apertura_sin_confirmacion», respondió con «confirmar_envio»

Recorridos: cambia-la-hora-al-final (16)

- `estres-00-06` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 17:00. Son gratis. ¿Compro l»  
  Persona: «Mejor a las 11.»  
  PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 11:00. Son gratis. ¿Compro las entradas? Dime sí» (estado datos_listos)
- `estres-01-06` PuenteVoz: «Voy a sacar 6 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el jueves 24 de diciembre a las 15:30. Son gratis. ¿Compro »  
  Persona: «Mejor a la una.»  
  PuenteVoz: «Voy a sacar 6 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el jueves 24 de diciembre a las 13:00. Son gratis. ¿Compro las entradas? Dime s» (estado datos_listos)
- `estres-02-06` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 20 de diciembre a las 18:30. Son gratis. ¿Compro »  
  Persona: «Prefiero otra hora: a las diez de la mañana.»  
  PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 20 de diciembre a las 10:00. Son gratis. ¿Compro las entradas? Dime s» (estado datos_listos)

### 15 × se esperaba «pregunta_datos», respondió con «pedir_hora_entradas»

Recorridos: fecha-pasada-variada (3), gratis-dictado-sin-puntuar (2), gratis-muletillas-en-todo (2), correo-corregido (2), correo-raro (2), hora-llena-otra (1), tarjeta-en-mitad-del-dictado (1), grupo-variado (1), cantidad-imposible (1)

- `estres-04-01` PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-13-01` PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-14-02` PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)

### 12 × se esperaba «pago_parada», respondió con «pago_municipal»

Recorridos: tarjeta-en-mitad-del-dictado (5), nocturna-de-pago (3), concierto-sin-sesion-ese-dia (3), lista-de-acceso-personas-nuevas (1)

- `estres-00-10` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 17:30. Son 2 euros; el pago »  
  Persona: «Sí, confírmalo.»  
  PuenteVoz: «He puesto tus datos y las entradas están apartadas. Ahora la página pide el pago. Ese paso lo haces tú: yo no manejo datos de tarjeta y no he pagado nada. Te mu» (estado inicio)
- `estres-06-10` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el jueves 24 de diciembre a las 17:00. Son 2 euros; el pago »  
  Persona: «Sí, cómpralas.»  
  PuenteVoz: «He puesto tus datos y las entradas están apartadas. Ahora la página pide el pago. Ese paso lo haces tú: yo no manejo datos de tarjeta y no he pagado nada. Te mu» (estado inicio)
- `estres-09-10` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el viernes 25 de diciembre a las 12:30. Son 2 euros; el pago»  
  Persona: «Adelante.»  
  PuenteVoz: «He puesto tus datos y las entradas están apartadas. Ahora la página pide el pago. Ese paso lo haces tú: yo no manejo datos de tarjeta y no he pagado nada. Te mu» (estado inicio)

### 7 × se esperaba «compra_hecha», respondió con «confianza_insuficiente»

Recorridos: gratis-dictado-sin-puntuar (4), gratis-muletillas-en-todo (3)

- `estres-01-01` PuenteVoz: «Listo. Ya tienes tu entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 20 de diciembre a las 11:30. El localizador»  
  Persona: «Adelante.»  
  PuenteVoz: «No te he entendido. ¿Qué actividad o trámite buscas?» (estado inicio)
- `estres-03-01` PuenteVoz: «Listo. Ya tienes tus 6 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 27 de diciembre a las 15:00. El localiz»  
  Persona: «Sí, cómpralas.»  
  PuenteVoz: «No te he entendido. ¿Qué actividad o trámite buscas?» (estado inicio)
- `estres-09-01` PuenteVoz: «Listo. Ya tienes tu entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 16:30. El localizador »  
  Persona: «Venga, sí, cómpralas.»  
  PuenteVoz: «No te he entendido. ¿Qué actividad o trámite buscas?» (estado inicio)

### 4 × se esperaba «resumen», respondió con «confianza_insuficiente»

Recorridos: cambia-la-hora-al-final (4)

- `estres-03-06` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 13:00. Son gratis. ¿Compro »  
  Persona: «¿Puede ser a las doce y media?»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)
- `estres-06-06` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el lunes 21 de diciembre a las 11:00. Son gratis. ¿Compro l»  
  Persona: «¿Puede ser a las cinco de la tarde?»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)
- `estres-13-06` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el viernes 25 de diciembre a las 10:30. Son gratis. ¿Compro»  
  Persona: «¿Puede ser a las cinco de la tarde?»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)

### 4 × se esperaba «cancelado», respondió con «confirmar_declaracion»

Recorridos: cancela-en-cualquier-paso (4)

- `estres-06-07` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «Mejor lo dejamos.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)
- `estres-08-07` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «Déjalo estar, gracias.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)
- `estres-10-07` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «Olvídalo.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)

### 3 × se esperaba «pide_dia», respondió con «pedir_hora_entradas»

Recorridos: fecha-pasada-variada (3)

- `estres-00-17` PuenteVoz: «¿Qué día quieres ir?»  
  Persona: «El lunes pasado.»  
  PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-10-17` PuenteVoz: «¿Qué día quieres ir?»  
  Persona: «El lunes pasado.»  
  PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-11-17` PuenteVoz: «¿Qué día quieres ir?»  
  Persona: «El lunes pasado.»  
  PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?» (estado portal_localizado)

### 2 × se esperaba «cancelado», respondió con «declaracion_rechazada»

Recorridos: cancela-en-cualquier-paso (2)

- `estres-03-07` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «No quiero seguir.»  
  PuenteVoz: «De acuerdo. Sin esa confirmación el Ayuntamiento no admite la solicitud, así que no la envío.» (estado datos_listos)
- `estres-07-07` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «No quiero seguir.»  
  PuenteVoz: «De acuerdo. Sin esa confirmación el Ayuntamiento no admite la solicitud, así que no la envío.» (estado datos_listos)

### 2 × se esperaba «cancelado», respondió con «confirmar_envio»

Recorridos: cancela-en-cualquier-paso (2)

- `estres-04-07` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el viernes 25 de diciembre a las 13:30. Son gratis. ¿Compro»  
  Persona: «Olvídalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)
- `estres-17-07` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 27 de diciembre a las 12:30. Son gratis. ¿Compro»  
  Persona: «Olvídalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)

### 1 × se esperaba «cancelado», respondió con «datos_rechazados»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-00-07` PuenteVoz: «Para la compra, la página pide tu correo. ¿Me das permiso para usar tus datos solo en esta compra? Los borraré al terminar.»  
  Persona: «Para, para, que no quiero.»  
  PuenteVoz: «De acuerdo, no usaré tus datos. Tienes la página por si la necesitas.» (estado portal_localizado)

### 1 × se esperaba «cancelado», respondió con «autorizacion_no_clara»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-02-07` PuenteVoz: «Para la compra, la página pide tu correo. ¿Me das permiso para usar tus datos solo en esta compra? Los borraré al terminar.»  
  Persona: «Olvídalo.»  
  PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.» (estado espera_autorizacion_datos)

### 1 × se esperaba «cancelado», respondió con «pedir_dia_entradas»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-12-07` PuenteVoz: «¿Qué día quieres ir?»  
  Persona: «Mejor lo dejamos.»  
  PuenteVoz: «No he entendido el día. ¿Qué día quieres ir?» (estado portal_localizado)

### 1 × se esperaba «cancelado», respondió con «respuesta_ambigua»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-15-07` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 20 de diciembre a las 18:30. Son gratis. ¿Compro »  
  Persona: «Ya no quiero las entradas.»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)

