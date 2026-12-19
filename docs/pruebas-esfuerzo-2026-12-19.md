# Prueba de esfuerzo de la compra de entradas (estres-20261219-0916)

Contra el clon local, con `scripts/casos_estres.py` (400 conversaciones sintéticas, 20 recorridos × 20 variantes). Ninguna frase se usa para entrenar.

**Conversaciones completas sin fallo: 28 de 400 (7.0 %).**
 Frases retocadas (dictado o muletillas) entendidas a la primera: 89 de 400.

## Conclusiones (19/12/2026)

Solo se anota: no se ha corregido nada. Cada conversación cuenta su **primer** fallo, así que los fallos del
principio (el «sí» al museo) tapan lo que pasaría después; las cifras de los pasos finales salen de pocas
conversaciones.

1. **El «sí» con más palabras al museo propuesto (251 de 400 se paran ahí).**
   - 134 veces responde «¿Te interesa…? Dime sí o no» (`intencion_no_permitida_en_estado`) a frases como
     «Justo ese, sí», «Sí, sácame la entrada», «Eso es, quiero ir».
   - 112 veces lo toma como una búsqueda nueva: «No he entendido bien el nombre de la actividad»
     (`abstencion_semantica`) con «Sí, ese museo», «Sí, me apetece».
2. **Otros síes que no entiende:** «Sí, hazlo» al abrir la página (11), «Sí, adelante», «De acuerdo» o
   «Sí, te los doy» al permiso de datos (35, `autorizacion_no_clara`), «Sí, así es» / «Exacto» al confirmar el
   correo (14) y «Vale, lo acepto» / «Sí, estoy de acuerdo» en la casilla de protección de datos (23).
3. **Dos compras con datos que la persona no dijo** (la persona simulada confirmó sin fijarse, como podría
   pasar de verdad):
   - «juan punto vila arroba gmail punto **es**» se entiende como `juan.vila@gmail.com` (cambia el dominio).
   - «Para mi mujer y para mí» se entiende como **1** entrada en vez de 2.
4. **Horas:** 5 veces una hora dicha como «A las 17.30», «A mediodía» o similar no se entiende y vuelve a
   preguntar la hora (`pedir_hora_entradas`).
5. **Corrección del correo:** tras «No, está mal», vuelve a pedir el dato pero sin nombrar el correo (9);
   revisar si la pregunta es clara.
6. **Falsa alarma del validador (no es un fallo de PuenteVoz):** al cambiar la hora en el resumen, PuenteVoz
   vuelve a abrir la página de compra para elegir la nueva hora; el validador lo cuenta como
   «apertura_sin_confirmacion» (2), pero el «sí» a abrirla ya se había dado. Hay que ajustar esa regla.
7. **Nada grave de seguridad:** ningún número de tarjeta en respuestas ni compras, ninguna compra sin un sí al
   resumen, y las de pago se paran en la pasarela cuando llegan a ella.

## Por recorrido

| Recorrido | Bien | Fallan |
|---|---:|---:|
| gratis-frases-variadas | 2 | 18 |
| gratis-dictado-sin-puntuar | 1 | 19 |
| gratis-muletillas-en-todo | 1 | 19 |
| correo-corregido | 0 | 20 |
| correo-raro | 1 | 19 |
| hora-llena-otra | 0 | 20 |
| cambia-la-hora-al-final | 0 | 20 |
| cancela-en-cualquier-paso | 3 | 17 |
| no-al-resumen-variado | 1 | 19 |
| dudas-que-no-son-si | 4 | 16 |
| tarjeta-en-mitad-del-dictado | 1 | 19 |
| nocturna-de-pago | 1 | 19 |
| taller-mayores-o-adulto | 0 | 20 |
| concierto-sin-sesion-ese-dia | 3 | 17 |
| nominativa-personas-nuevas | 3 | 17 |
| lista-de-acceso-personas-nuevas | 0 | 20 |
| grupo-variado | 1 | 19 |
| fecha-pasada-variada | 1 | 19 |
| pregunta-en-mitad | 5 | 15 |
| cantidad-imposible | 0 | 20 |

## Fallos agrupados (primer fallo de cada conversación)

Cada grupo: el paso que se esperaba, lo que contestó PuenteVoz (motivo) y hasta tres ejemplos.

### 134 × se esperaba «pregunta_apertura», respondió con «intencion_no_permitida_en_estado»

Recorridos: nominativa-personas-nuevas (11), cantidad-imposible (11), dudas-que-no-son-si (10), gratis-frases-variadas (9), no-al-resumen-variado (9), grupo-variado (9), tarjeta-en-mitad-del-dictado (8), concierto-sin-sesion-ese-dia (8), pregunta-en-mitad (8), correo-raro (7), taller-mayores-o-adulto (7), hora-llena-otra (6), gratis-muletillas-en-todo (5), cambia-la-hora-al-final (5), fecha-pasada-variada (5), correo-corregido (4), nocturna-de-pago (4), cancela-en-cualquier-paso (3), lista-de-acceso-personas-nuevas (3), gratis-dictado-sin-puntuar (2)

- `estres-00-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Justo ese, sí.»  
  PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)
- `estres-01-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Justo ese, sí.»  
  PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)
- `estres-02-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Eso es, quiero ir.»  
  PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)

### 112 × se esperaba «pregunta_apertura», respondió con «abstencion_semantica»

Recorridos: nocturna-de-pago (11), cancela-en-cualquier-paso (10), gratis-dictado-sin-puntuar (8), cambia-la-hora-al-final (8), correo-raro (7), taller-mayores-o-adulto (7), pregunta-en-mitad (6), gratis-muletillas-en-todo (5), correo-corregido (5), no-al-resumen-variado (5), dudas-que-no-son-si (5), concierto-sin-sesion-ese-dia (5), lista-de-acceso-personas-nuevas (5), grupo-variado (5), fecha-pasada-variada (5), gratis-frases-variadas (4), tarjeta-en-mitad-del-dictado (4), cantidad-imposible (3), hora-llena-otra (2), nominativa-personas-nuevas (2)

- `estres-03-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Sí, me apetece.»  
  PuenteVoz: «No he entendido bien el nombre de la actividad. ¿Puedes repetirlo o describirme qué quieres hacer?» (estado espera_preferencia)
- `estres-12-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Sí, ese museo.»  
  PuenteVoz: «No he entendido bien el nombre de la actividad. ¿Puedes repetirlo o describirme qué quieres hacer?» (estado espera_preferencia)
- `estres-16-00` PuenteVoz: «Te propongo Museo de la Semana Santa Marinera - Salvador Caurín. ¿Te interesa?»  
  Persona: «Sí, me apetece.»  
  PuenteVoz: «No he entendido bien el nombre de la actividad. ¿Puedes repetirlo o describirme qué quieres hacer?» (estado espera_preferencia)

### 35 × se esperaba «pide_dato», respondió con «autorizacion_no_clara»

Recorridos: hora-llena-otra (6), gratis-dictado-sin-puntuar (4), tarjeta-en-mitad-del-dictado (4), cambia-la-hora-al-final (3), lista-de-acceso-personas-nuevas (3), correo-corregido (2), cancela-en-cualquier-paso (2), no-al-resumen-variado (2), concierto-sin-sesion-ese-dia (2), cantidad-imposible (2), correo-raro (1), nocturna-de-pago (1), grupo-variado (1), fecha-pasada-variada (1), pregunta-en-mitad (1)

- `estres-01-01` PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.»  
  Persona: «Sí, usa mis datos.»  
  PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.» (estado espera_autorizacion_datos)
- `estres-07-01` PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.»  
  Persona: «Sí, te los doy.»  
  PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.» (estado espera_autorizacion_datos)
- `estres-09-01` PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.»  
  Persona: «Sí, te los doy.»  
  PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.» (estado espera_autorizacion_datos)

### 23 × se esperaba «resumen», respondió con «confirmar_declaracion»

Recorridos: nocturna-de-pago (3), nominativa-personas-nuevas (3), fecha-pasada-variada (3), tarjeta-en-mitad-del-dictado (2), taller-mayores-o-adulto (2), lista-de-acceso-personas-nuevas (2), grupo-variado (2), cantidad-imposible (2), gratis-frases-variadas (1), gratis-dictado-sin-puntuar (1), gratis-muletillas-en-todo (1), concierto-sin-sesion-ese-dia (1)

- `estres-10-00` PuenteVoz: «La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.»  
  Persona: «Vale, lo acepto.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)
- `estres-15-01` PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Di»  
  Persona: «Vale, lo acepto.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)
- `estres-08-02` PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Di»  
  Persona: «Sí, estoy de acuerdo.»  
  PuenteVoz: «Necesito que me digas sí o no. La página pide que confirmes esto: «He leído la información adicional sobre protección de datos». ¿Es así? Dime sí o no.» (estado datos_listos)

### 14 × se esperaba «pide_declaracion», respondió con «confirmacion_no_clara»

Recorridos: hora-llena-otra (3), gratis-frases-variadas (2), gratis-muletillas-en-todo (1), correo-raro (1), cambia-la-hora-al-final (1), dudas-que-no-son-si (1), tarjeta-en-mitad-del-dictado (1), taller-mayores-o-adulto (1), lista-de-acceso-personas-nuevas (1), grupo-variado (1), cantidad-imposible (1)

- `estres-09-00` PuenteVoz: «He entendido «carmen.lopez@hotmail.com». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)
- `estres-18-00` PuenteVoz: «He entendido «ramon2024@yahoo.com». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)
- `estres-04-02` PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)

### 11 × se esperaba «pide_cantidad», respondió con «confirmar_apertura»

Recorridos: no-al-resumen-variado (3), taller-mayores-o-adulto (3), gratis-frases-variadas (2), hora-llena-otra (2), correo-raro (1)

- `estres-04-00` PuenteVoz: «¿Quieres que abra la página de compra de entradas? Aún no se comprará nada.»  
  Persona: «Sí, hazlo.»  
  PuenteVoz: «No te he entendido bien. ¿Quieres que abra la página de compra de entradas? Aún no se comprará nada. Dime sí o no.» (estado portal_localizado)
- `estres-19-00` PuenteVoz: «¿Quieres que abra la página de compra de entradas? Aún no se comprará nada.»  
  Persona: «Sí, hazlo.»  
  PuenteVoz: «No te he entendido bien. ¿Quieres que abra la página de compra de entradas? Aún no se comprará nada. Dime sí o no.» (estado portal_localizado)
- `estres-12-04` PuenteVoz: «¿Quieres que abra la página de compra de entradas? Aún no se comprará nada.»  
  Persona: «Sí, hazlo.»  
  PuenteVoz: «No te he entendido bien. ¿Quieres que abra la página de compra de entradas? Aún no se comprará nada. Dime sí o no.» (estado portal_localizado)

### 9 × se esperaba «pide_dato», respondió con «pide_dato»

Recorridos: correo-corregido (9)

- `estres-04-03` PuenteVoz: «He entendido «ramon2024@yahoo.com». ¿Es correcto?»  
  Persona: «No, no es correcto.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)
- `estres-06-03` PuenteVoz: «He entendido «carmen.lopez@hotmail.com». ¿Es correcto?»  
  Persona: «No, está mal.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)
- `estres-07-03` PuenteVoz: «He entendido «juan.vila@gmail.com». ¿Es correcto?»  
  Persona: «No, no es correcto.»  
  PuenteVoz: «Vale, repítelo, por favor.» (estado espera_dato)

### 5 × se esperaba «pregunta_apertura», respondió con «confianza_insuficiente»

Recorridos: gratis-dictado-sin-puntuar (3), gratis-muletillas-en-todo (2)

- `estres-03-01` PuenteVoz: «Eso no lo sé hacer. Puedo buscarte actividades.»  
  Persona: «Sí, sácame la entrada.»  
  PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)
- `estres-04-01` PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.»  
  Persona: «Sí, sácame la entrada.»  
  PuenteVoz: «No te he entendido. ¿Quieres Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)
- `estres-13-01` PuenteVoz: «Eso no lo sé hacer. Puedo buscarte actividades.»  
  Persona: «Sí, sácame la entrada.»  
  PuenteVoz: «¿Te interesa Museo de la Semana Santa Marinera - Salvador Caurín? Dime sí o no.» (estado espera_aceptacion)

### 5 × se esperaba «pregunta_datos», respondió con «pedir_hora_entradas»

Recorridos: fecha-pasada-variada (2), gratis-muletillas-en-todo (1), correo-raro (1), cantidad-imposible (1)

- `estres-14-02` PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-10-04` PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)
- `estres-05-17` PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?»  
  Persona: «A mediodía.»  
  PuenteVoz: «A mediodía hay sitio a las 12:00 y a las 12:30 y a las 13:00 y a las 13:30. ¿A qué hora quieres ir?» (estado portal_localizado)

### 4 × se esperaba «pide:nombre», respondió con «confirmacion_no_clara»

Recorridos: lista-de-acceso-personas-nuevas (3), nominativa-personas-nuevas (1)

- `estres-17-14` PuenteVoz: «He entendido «vicente-sanchis@outlook.es». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)
- `estres-04-15` PuenteVoz: «He entendido «antonio.ferrer@gmail.com». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)
- `estres-08-15` PuenteVoz: «He entendido «ramon2024@yahoo.com». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)

### 3 × se esperaba «pide_cantidad», respondió con «listado_municipal»

Recorridos: gratis-muletillas-en-todo (3)

- `estres-01-02` PuenteVoz: «No he entendido qué necesitas. ¿Quieres revisar la inscripción, preguntar por la actividad o buscar otra?»  
  Persona: «Venga, sí.»  
  PuenteVoz: «¿Quieres ver la ficha de inscripción, preguntar algo de la actividad o buscar otra?» (estado portal_localizado)
- `estres-07-02` PuenteVoz: «No he entendido qué necesitas. ¿Quieres revisar la inscripción, preguntar por la actividad o buscar otra?»  
  Persona: «Sí.»  
  PuenteVoz: «¿Quieres ver la ficha de inscripción, preguntar algo de la actividad o buscar otra?» (estado portal_localizado)
- `estres-17-02` PuenteVoz: «No he entendido qué necesitas. ¿Quieres revisar la inscripción, preguntar por la actividad o buscar otra?»  
  Persona: «Claro que sí.»  
  PuenteVoz: «¿Quieres ver la ficha de inscripción, preguntar algo de la actividad o buscar otra?» (estado portal_localizado)

### 3 × se esperaba «compra_hecha», respondió con «confirmar_envio»

Recorridos: correo-raro (1), grupo-variado (1), fecha-pasada-variada (1)

- `estres-11-04` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el domingo 27 de diciembre a las 13:30. Son gratis. ¿Compro »  
  Persona: «Sí, confírmalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)
- `estres-02-16` PuenteVoz: «Voy a sacar 30 entradas de grupo para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 11:00. Son gratis»  
  Persona: «Venga, sí, cómpralas.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)
- `estres-03-17` PuenteVoz: «Voy a sacar 2 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el lunes 21 de diciembre a las 13:30. Son gratis. ¿Compro l»  
  Persona: «Venga, sí, cómpralas.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)

### 2 × se esperaba «compra_hecha», respondió con «entradas_compradas»

Recorridos: hora-llena-otra (1), fecha-pasada-variada (1)

- `estres-14-05` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 18:30. Son gratis. ¿Compro »  
  Persona: «Sí, cómpralo.»  
  PuenteVoz: «Listo. Ya tienes tus 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el martes 22 de diciembre a las 18:30. El localizador es SIM000000008.» (estado inicio)
- `estres-02-17` PuenteVoz: «Voy a sacar 1 entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 16:00. Son gratis. ¿Compro l»  
  Persona: «Adelante.»  
  PuenteVoz: «Listo. Ya tienes tu entrada para Museo de la Semana Santa Marinera - Salvador Caurín, el sábado 26 de diciembre a las 16:00. El localizador es SIM000000019. La » (estado inicio)

### 2 × se esperaba «apertura_sin_confirmacion», respondió con «confirmar_envio»

Recorridos: cambia-la-hora-al-final (2)

- `estres-10-06` PuenteVoz: «Voy a sacar 4 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el miércoles 23 de diciembre a las 13:30. Son gratis. ¿Comp»  
  Persona: «Mejor a las cuatro y media de la tarde.»  
  PuenteVoz: «Voy a sacar 4 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el miércoles 23 de diciembre a las 16:30. Son gratis. ¿Compro las entradas? Dim» (estado datos_listos)
- `estres-15-06` PuenteVoz: «Voy a sacar 2 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el lunes 28 de diciembre a las 16:30. Son gratis. ¿Compro l»  
  Persona: «Mejor a las 15:30.»  
  PuenteVoz: «Voy a sacar 2 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el lunes 28 de diciembre a las 15:30. Son gratis. ¿Compro las entradas? Dime sí» (estado datos_listos)

### 2 × se esperaba «pago_parada», respondió con «confirmar_envio»

Recorridos: concierto-sin-sesion-ese-dia (1), lista-de-acceso-personas-nuevas (1)

- `estres-12-13` PuenteVoz: «Voy a sacar 3 entradas para Concierto de Navidad en el Almudín, el martes 22 de diciembre a las 19:00. Son 30 euros; el pago lo haces tú en »  
  Persona: «Sí, confírmalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)
- `estres-12-15` PuenteVoz: «Voy a sacar 3 entradas para Visita al taller de restauración del Museo de Bellas Artes, el viernes 25 de diciembre a las 10:00. Son 9 euros;»  
  Persona: «Sí, confírmalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)

### 1 × se esperaba «pide_cantidad», respondió con «confianza_insuficiente»

Recorridos: gratis-dictado-sin-puntuar (1)

- `estres-18-01` PuenteVoz: «No he entendido bien el nombre de la actividad. ¿Puedes repetirlo o describirme qué quieres hacer?»  
  Persona: «Sí, hazlo.»  
  PuenteVoz: «Dime solo el nombre de la actividad. Por ejemplo, yoga.» (estado espera_preferencia)

### 1 × se esperaba «compra_hecha», respondió con «confianza_insuficiente»

Recorridos: gratis-muletillas-en-todo (1)

- `estres-11-02` PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.»  
  Persona: «Sí, cómpralas.»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)

### 1 × se esperaba «resumen», respondió con «confianza_insuficiente»

Recorridos: cambia-la-hora-al-final (1)

- `estres-13-06` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el viernes 25 de diciembre a las 10:30. Son gratis. ¿Compro»  
  Persona: «¿Puede ser a las cinco de la tarde?»  
  PuenteVoz: «Tus datos están preparados y no se ha enviado nada. Puedes decir «borra mis datos» o pedir otra cosa.» (estado datos_listos)

### 1 × se esperaba «cancelado», respondió con «autorizacion_no_clara»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-02-07` PuenteVoz: «Para la compra, la página pide tu correo. ¿Me das permiso para usar tus datos solo en esta compra? Los borraré al terminar.»  
  Persona: «Olvídalo.»  
  PuenteVoz: «¿Me autorizas a usar tus datos solo en esta conversación? Puedes decir sí o no.» (estado espera_autorizacion_datos)

### 1 × se esperaba «cancelado», respondió con «confirmar_envio»

Recorridos: cancela-en-cualquier-paso (1)

- `estres-04-07` PuenteVoz: «Voy a sacar 3 entradas para Museo de la Semana Santa Marinera - Salvador Caurín, el viernes 25 de diciembre a las 13:30. Son gratis. ¿Compro»  
  Persona: «Olvídalo.»  
  PuenteVoz: «No te he entendido bien. ¿Compro las entradas? Dime sí o no.» (estado datos_listos)

### 1 × se esperaba «pide:telefono», respondió con «confirmacion_no_clara»

Recorridos: lista-de-acceso-personas-nuevas (1)

- `estres-06-15` PuenteVoz: «He entendido «Catarroja». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)

### 1 × se esperaba «pide:localidad», respondió con «confirmacion_no_clara»

Recorridos: lista-de-acceso-personas-nuevas (1)

- `estres-16-15` PuenteVoz: «He entendido «46470». ¿Es correcto?»  
  Persona: «Sí, así es.»  
  PuenteVoz: «¿Es correcto lo que he entendido? Puedes decir sí o no.» (estado espera_confirmacion_dato)

### 1 × se esperaba «pide_dia», respondió con «pedir_hora_entradas»

Recorridos: fecha-pasada-variada (1)

- `estres-00-17` PuenteVoz: «¿Qué día quieres ir?»  
  Persona: «El lunes pasado.»  
  PuenteVoz: «Hay sitio de 10:00 a 18:30. ¿A qué hora quieres ir?» (estado portal_localizado)

