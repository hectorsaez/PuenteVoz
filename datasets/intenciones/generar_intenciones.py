"""Genera el corpus de 13 intenciones de PuenteVoz (50 filas por clase).

Uso: python3 generar_intenciones.py /ruta/amazon-massive-dataset-1.0.tar.gz
Los ejemplos públicos son de MASSIVE (CC BY 4.0) y MTOP (CC BY-SA 4.0), split train en español.
Las frases propias son sintéticas y no representan datos de usuarios reales.
"""

import csv
import json
import random
import re
import sys
import tarfile
from collections import Counter
from pathlib import Path

LABELS = [
    'solicitar_actividad', 'proporcionar_preferencia', 'aceptar_actividad',
    'rechazar_actividad', 'proporcionar_dato', 'confirmar_dato', 'corregir_dato',
    'autorizar_almacenamiento', 'rechazar_almacenamiento', 'autorizar_uso_datos',
    'rechazar_uso_datos', 'cancelar_proceso', 'intencion_desconocida',
]

CONTEXTS = {
    'inicio': ['¿En qué puedo ayudarte?', 'Dime, ¿qué te gustaría hacer?', ''],
    'preferencia': ['¿Qué horario te viene bien?', '¿Qué condiciones prefieres para la actividad?', '¿Hay algo que deba tener en cuenta al buscar?', '¿Qué días tienes libres?'],
    'actividad': ['¿Te interesa esta actividad?', '¿Quieres que preparemos la inscripción a esta actividad?', '¿Qué te parece la actividad que te he propuesto?', '¿Te quedas con esta opción?'],
    'dato': ['¿Qué dato falta en tu ficha?', '¿Puedes decirme el dato que pide el formulario?', 'Necesito que me indiques ese dato, por favor.'],
    'verificar': ['¿Es correcto el dato que acabo de leer?', '¿He entendido bien lo que me has dicho?', '¿Confirmas que ese dato es correcto?', '¿Lo he apuntado correctamente?'],
    'guardar': ['¿Quieres que guarde este dato en tu perfil para futuras gestiones?', '¿Me autorizas a conservar este dato para otra ocasión?', '¿Deseas que recuerde este dato para la próxima vez?', '¿Puedo guardar este dato en tu cuenta?'],
    'usar': ['¿Me autorizas a utilizar los datos indicados para este formulario?', '¿Puedo usar tus datos para preparar la inscripción a esta actividad?', '¿Das permiso para emplear esos datos con esta entidad?', '¿Autorizas el uso de los datos para esta gestión concreta?'],
}

# Cada bloque contiene enunciados propios, sin generar identidades reales.
# Las respuestas breves se entienden en su pregunta previa, no por sí solas.
SYNTH = {
1: '''Me gustaría apuntarme a un curso de informática.
Oye, a ver si me encuentras algo para hacer ejercicio.
Quiero aprender a pintar con acuarelas.
¿Sabes de algún taller de memoria por aquí?
Me apetece salir y conocer gente del barrio.
¿Podrías buscarme algún curso donde enseñen a usar el móvil?
Mira, estoy buscando clases de baile.
Querría participar en alguna excursión organizada.
A ver si hay alguna actividad cultural para esta semana.
Quiero ir a un taller de cocina, por favor.
Me gustaría hacer algo de gimnasia suave.
¿Hay algún grupo para salir a caminar?
Estoy interesado en algún curso de inglés para principiantes.
¿Puedes encontrarme algo relacionado con la lectura?
Busco una actividad para ocupar las tardes.
Ahora que tengo tiempo quisiera aprender cerámica.
Me haría ilusión apuntarme a un coro.
¿Qué actividades hay por mi zona para gente de mi edad?
Quiero hacer un poco de teatro, si hay algo.
Necesito encontrar alguna actividad para conocer a otras personas.
¿Me ayudas a buscar un taller de fotografía?
Quisiera hacer algo al aire libre este mes.
Me gustaría participar en una visita guiada.
¿Hay algún curso de manualidades que pueda hacer?
A ver qué me recomiendas para ejercitar la memoria.
Estoy pensando en apuntarme a natación.
Quiero probar alguna actividad nueva.
Me interesaría un taller de jardinería.
¿Qué podría hacer para no quedarme toda la mañana en casa?
Busca algún curso de historia que me pueda gustar.''',
2: '''Prefiero que sea por las mañanas.
A mí me viene mejor después de comer.
Los martes no puedo.
Que no tenga que coger dos autobuses, por favor.
Me gustaría que fuese cerca de casa.
Si puede ser gratuito, mejor.
No quisiera gastar más de veinte euros al mes.
Tengo libres las tardes de los jueves.
Mira, mejor una actividad tranquila.
Que no sea demasiado tarde, que luego oscurece.
Me gustan más las clases en grupo.
Preferiría que no hubiera escaleras.
Los fines de semana suelo estar con mis hijos.
Por la mañana temprano no me viene bien.
Me apetece algo de nivel principiante.
Si es en castellano, estupendo.
Que dure como mucho una hora.
Mejor en un lugar al que pueda llegar andando.
No me importa que sea de pago si es barato.
Los lunes y miércoles me van bien.
Me gustaría que hubiera asientos para descansar.
Prefiero los talleres de pocas personas.
En invierno me va mejor un sitio cubierto.
No quiero actividades muy intensas.
Que termine antes de las seis.
Mejor durante la semana que en sábado.
De lunes a viernes tengo bastante disponibilidad.
Preferiría empezar la semana que viene.
Si hay un grupo de mi edad, mejor.
Que esté bien comunicado con el metro.
Me gustan las cosas prácticas, más que la teoría.
De momento solo puedo ir una vez a la semana.
El viernes por la tarde lo tengo libre.
No demasiado lejos, que no conduzco.
Me encantaría que fuese al aire libre.
No tengo problema con el horario.
Prefiero una clase que vaya despacio.
Los miércoles después de desayunar.
Que sea accesible para ir con bastón.
Sobre las once me iría bien.''',
3: '''Sí, esa me interesa.
Vale, me quedo con esa.
Me parece una buena opción.
Esa actividad me gustaría hacerla.
Pues sí, quiero apuntarme a esa.
Adelante con esa actividad.
La verdad es que me apetece bastante.
Mira, esa está muy bien para mí.
Perfecto, esa es la que quiero.
Creo que esa me vendría estupendamente.
Sí, vamos con la que me acabas de decir.
Quiero que empecemos con esa.
Me convence lo que me has contado.
Esa opción me encaja.
Estupendo, me interesa participar.
Sí, hazme la gestión para esa actividad.
Me parece bien ese taller.
La actividad que has mencionado me gusta.
Pues esa, por favor.
Esa me viene de perlas.
Me hace ilusión ir a esa.
Sí, elijo esa propuesta.
Me quedaría con la que acabas de sugerir.
Esa me parece ideal.
Sí, vamos a preparar esa inscripción.
De acuerdo, quiero hacerla.
Me conformo con esa, está bien.
Venga, esa misma.
Por mí, esa está bien.
Sí, he decidido hacer esa.
Me interesa esa en concreto.
La propuesta me parece acertada.
Esa es justo la clase de cosa que buscaba.
Sí, probemos con esa.
Me parece que esa es la mejor para mí.
La acepto, gracias.
Me encaja lo que propones.
Sí, me animaré a ir.
Esa opción es la que prefiero.
Bueno, me apunto a esa.
Sí.
De acuerdo.
Eso es.
Adelante.
Claro que sí.
Muy bien.
Vale.
Perfecto.
Por supuesto.''',
4: '''No me convence esa actividad, ¿hay otra?
Mejor búscame una alternativa.
Esa no me apetece.
¿Podemos mirar otra cosa?
No creo que ese taller sea para mí.
Mira, no me acaba de gustar esa opción.
No me interesa la que acabas de mencionar.
¿Tienes alguna otra propuesta?
Prefiero que me enseñes otra.
Esa la descarto.
No, esa no me viene bien.
Quisiera elegir una diferente.
Esa actividad no es lo que buscaba.
¿No hay otra disponible?
La verdad, no me hace ilusión esa.
No voy a elegir esa actividad.
Venga, enséñame la siguiente.
Esa propuesta no me encaja.
No me quedo con esa.
¿Me puedes recomendar algo distinto?
No creo que disfrute de ese curso.
Quiero otra opción, por favor.
Esa no es la que quiero.
No me parece adecuada para mí.
Descarta esa y muéstrame otra.
Me gustaría ver más opciones.
El taller que dices no me convence.
No me interesa ese plan en particular.
La siguiente, si eres tan amable.
No quiero apuntarme a esa pero sí ver otras.
No elegiría esa actividad.
¿Qué más tienes?
Vaya, esa no es para mí.
Prefiero seguir mirando actividades.
No me decido por esa.
Esa opción no me llama la atención.
No, vamos a la siguiente.
Otra, por favor.
No es de mi gusto.
Busquemos alguna alternativa a esa.
No.
Prefiero que no.
No, gracias.
Esa no.
Mejor no.
No me parece bien.
No, esa no.
Negativo.
No la quiero.''',
5: '''Me llamo Carmen.
Mi primer apellido es Lozano.
Los dos apellidos son Montes y Soler.
Mi nombre completo es Teresa del Valle.
Apunta mi nombre, Joaquín.
El segundo apellido es Medina, con eme.
Vivo en Valencia.
Mi código postal es cuarenta y seis mil uno.
En la calle de la Luna, número doce.
Soy del barrio de Benimaclet.
La localidad es Mislata.
Es el cuarto piso, puerta dos.
La provincia es Valencia.
Mi dirección es plaza del Olivo, número ocho.
Es un bajo, no tiene número de piso.
Nací el quince de abril de mil novecientos cincuenta y seis.
Tengo sesenta y ocho años.
Mi fecha de nacimiento es el tres de noviembre de mil novecientos cincuenta y dos.
Setenta y dos años.
El carné termina en letra T.
Mi DNI de prueba es cero cero cero cero cero cero cero cero T.
El número del documento es uno dos tres cuatro cinco seis siete ocho, letra A.
El móvil de prueba es cero cero cero uno dos tres cuatro cinco seis.
El teléfono fijo que estoy dando es cero cero cero cuatro cinco seis siete ocho nueve.
Te lo digo despacio: cero uno dos tres cuatro cinco seis siete ocho.
Mi correo de ejemplo es carmen arroba example punto invalid.
Es pepe punto soler arroba example punto invalid.
El correo se escribe marta, guion bajo, test, arroba example punto invalid.
Creo que el correo es prueba arroba example punto invalid.
Mi nombre es María José, son dos nombres.
Ángel, con tilde en la a.
El nombre de pila es Antonio.
Me apellido Pérez.
Es el número treinta y cinco de la calle.
Mi domicilio está en la segunda planta.
El código postal acaba en cero tres.
Apunta bien, puerta B de la escalera izquierda.
Mi dirección de correo es usuario arroba example punto invalid.
El documento que tengo es el DNI.
Soy de nacionalidad española.
La fecha es el dos de febrero de mil novecientos sesenta.
Vivo en el municipio de Burjassot.
Es una casa, sin escalera ni puerta.
Mi nombre lleva una hache intercalada.
Es el nombre compuesto Ana María.
Mi teléfono de ejemplo empieza por cero cero cero.
La letra del carné es la zeta.
Apunta el portal dos.
El número de la vivienda es veintisiete.
El correo es ejemplo punto usuario arroba example punto invalid.''',
6: '''Sí, lo has apuntado bien.
Así es como se escribe.
Es correcto lo que acabas de leerme.
Sí, ese es mi nombre.
El número que has repetido está bien.
Efectivamente, esa es mi dirección.
Sí, ese es el correo.
Lo has entendido perfectamente.
El apellido es tal y como has dicho.
Confirmo que la fecha es esa.
Sí, coincide con lo que pone en el carné.
Está bien, no hay que modificarlo.
Eso es, lo has cogido bien.
Exactamente, esos son los números.
La letra que has leído es la correcta.
Sí, la calle se llama así.
Está todo bien escrito.
Correcto, ese es el código postal.
Sí, acertaste con el piso.
El teléfono está bien tal como lo has dicho.
Por mí está correcto lo que tienes anotado.
Sí, así consta en mi ficha.
Ese dato es el bueno.
No hay ningún error en lo que has repetido.
Eso es justo lo que te he dictado.
Sí, eso es lo que quería decir.
La información que me has leído es exacta.
Lo confirmo, está bien.
Tal cual, no hace falta corregirlo.
Sí, esos son mis apellidos.
Vale, lo has escrito correctamente.
El formulario tiene el dato correcto.
Está bien puesto.
Sí, el número coincide.
Es verdad, lo tienes bien.
No veo ninguna equivocación.
Exacto, la fecha que dices.
Me has entendido bien, gracias.
Así está perfecto.
Correcto.
Sí.
De acuerdo.
Eso es.
Adelante.
Claro que sí.
Muy bien.
Vale.
Perfecto.
Por supuesto.
Exactamente.''',
7: '''No, lo has apuntado mal.
Perdona, ese no es mi teléfono.
El segundo apellido no es ese.
Te has equivocado en la letra del carné.
No, la calle lleva una ese al final.
El número de portal es quince, no cincuenta.
Quería decir martes, no jueves.
Mi nombre lleva tilde, corrígelo por favor.
No es el piso tercero, es el segundo.
Hay un cero de más en el número.
No es así, te lo vuelvo a decir.
El correo lleva un punto antes del apellido.
La fecha no coincide con la que te he dado.
El último número es un cuatro, no un cinco.
No, la localidad es otra.
Has entendido otra cosa.
Perdona, me he explicado mal con la dirección.
La primera letra debería ser una eme.
No, ese apellido es de mi marido.
Ese es el teléfono antiguo, no el actual.
El dato que acabas de leer no es correcto.
Cambia ese seis por un siete.
No escribas las dos palabras juntas.
El mes es febrero, no enero.
Te falta una cifra al final.
La puerta es la B, no la D.
No es mi correo, has oído mal.
El código postal está equivocado.
La edad que has indicado no es la que te he dicho.
Hay que rectificar lo que figura ahí.
No, ese no era el dato.
Ese número no corresponde a mi dirección.
La letra va en mayúscula y es una erre.
No he dicho ese nombre.
Has cambiado el orden de los apellidos.
Te falta el segundo nombre.
Ese no, lo voy a dictar otra vez.
No es lo que te he dicho.
El documento tiene otra letra.
Está mal escrito.
No.
Prefiero que no.
No, gracias.
Eso no.
Mejor no.
No está bien.
No, así no.
Negativo.
Incorrecto.
Hay un error.''',
8: '''Sí, guarda ese dato para otra ocasión.
Puedes dejarlo anotado en mi perfil.
Me parece bien que lo conserves para futuras actividades.
Quiero que lo recuerdes la próxima vez.
Guárdalo, así no tendré que repetirlo.
Sí, permite que quede registrado en mi cuenta.
Te autorizo a guardar este dato.
Anótalo de forma permanente en mi ficha.
Ese dato puedes conservarlo.
Por mí puedes guardarlo para las próximas inscripciones.
Quiero tenerlo ya guardado aquí.
Sí, que se quede en mi cuenta.
Puedes recordar mi teléfono para la próxima vez.
Deja mi correo en el perfil, por favor.
No me importa que conserves mi dirección para mis gestiones.
Está bien que lo almacenes.
Me conviene que lo tengas apuntado en adelante.
Sí, registra el dato para más adelante.
Te doy permiso para conservarlo.
Déjalo guardado para cuando vuelva a pedir una actividad.
Me gustaría que no me lo preguntaras cada vez, puedes guardarlo.
Sí, consérvalo en mi ficha.
Autorizo que almacenes este dato en el perfil.
Puedes incluirlo en los datos que ya tienes de mí.
Guarda esa información en mi cuenta.
Haz que quede registrado para futuras veces.
Sí, quiero que se conserve en mi perfil.
Claro, apunta ese dato para la próxima gestión.
Te doy mi consentimiento para almacenarlo.
Me parece correcto conservar esa información.
Sí, guardarlo para el futuro me viene bien.
Lo puedes mantener en mi ficha personal.
Déjalo allí anotado para otra vez.
Sí, guarda el dato que te acabo de dar.
Permito que lo conserves después de terminar.
Quiero que lo tengas disponible en adelante.
Conserva este dato en la cuenta, por favor.
Sí, puedes archivarlo en mi perfil.
Estoy de acuerdo con que lo guardes.
Que se quede registrado para mis próximas actividades.
Sí.
De acuerdo.
Eso es.
Adelante.
Claro que sí.
Muy bien.
Vale.
Perfecto.
Por supuesto.
Sí, por favor.''',
9: '''No quiero que guardes ese dato.
Prefiero que no lo conserves para otra vez.
No lo dejes anotado en mi perfil.
Ese dato no quiero que quede registrado.
No te doy permiso para almacenarlo.
Cuando terminemos, no lo recuerdes.
No lo guardes en mi cuenta, por favor.
Prefiero volver a decirlo la próxima ocasión.
No quiero que aparezca en mi ficha personal.
Que no se quede guardado después de la gestión.
No autorizo que conserves esa información.
No hace falta que lo memorices.
No me interesa tener el dato guardado.
Mejor no lo almacenes.
No, prefiero que me lo preguntes cada vez.
Ese dato no lo incluyas en mi perfil.
No quiero dar consentimiento para guardarlo.
No lo apuntes para el futuro.
No me gustaría que quedase en mi cuenta.
No permito que se archive ese dato.
La próxima vez ya te lo diré de nuevo.
No quiero que recuerdes esta información en otras ocasiones.
Prefiero no conservar ese dato aquí.
No, no lo mantengas después de acabar.
No me parece bien que se almacene.
Te pido que no lo guardes de forma permanente.
No lo añadas a los datos que tienes de mí.
No des de alta ese dato en mi ficha.
No quiero que quede guardado para otra inscripción.
No consiento su almacenamiento.
Dejemos ese dato sin guardar.
No me conviene que lo recuerdes.
Mejor no dejar constancia permanente de eso.
No, no quiero que se conserve en el perfil.
No lo guardes en ningún sitio para la próxima vez.
No quiero que lo tengas disponible en el futuro.
Prefiero que no figure en mi cuenta.
No permito que lo retengas cuando terminemos.
No deseo guardar esta información.
Nada de guardarlo para futuras gestiones.
No.
Prefiero que no.
No, gracias.
Eso no.
Mejor no.
No me parece bien.
No, así no.
Negativo.
De ninguna manera.
No, por favor.''',
10: '''Sí, puedes utilizar esos datos en este formulario.
Te autorizo a usar mi información para esta actividad.
Adelante, rellena la ficha con los datos que me has leído.
Estoy de acuerdo con que los emplees en esta inscripción.
Puedes poner mi nombre y teléfono en el formulario de esa entidad.
Sí, permite usar los datos para esta gestión concreta.
Te doy permiso para cumplimentar el formulario con esa información.
Me parece bien que utilices esos datos para apuntarme.
Autorizo el uso de los datos que has indicado.
Sí, los puedes emplear para preparar la inscripción.
No tengo inconveniente en que uses esos datos aquí.
Puedes incluir esa información en el formulario de la actividad.
Consiento que utilices mi correo para esta inscripción.
Sí, usa los datos necesarios que me has mencionado.
De acuerdo con utilizar mi ficha en este trámite.
Te permito emplear mi dirección en ese formulario.
Puedes completar los campos con esos datos.
Sí, doy mi consentimiento para esta gestión.
Autorizo que uses esa información con la entidad que me has dicho.
Por mí puedes rellenar los campos indicados.
Puedes usar el documento que te he facilitado para esta ficha.
Acepto que esos datos se incorporen a este formulario.
Sí, haz la preparación con esa información.
Puedes hacer uso de mis datos para la actividad que hemos elegido.
Te doy autorización para utilizar lo que te he contado en esta solicitud.
Estoy conforme con los datos y la entidad que me has indicado.
Me parece correcto emplear esos datos para esta inscripción.
Sí, quiero que los utilices para este formulario.
Permito que uses mi ficha personal para preparar esta gestión.
Puedes introducir los datos que acabamos de revisar.
Te doy mi conformidad para el uso de esa información aquí.
Sí, utiliza ese dato para completar el campo pendiente.
Consiento el uso de esos datos en esta ocasión.
Puedes aprovechar los datos de mi cuenta para este formulario.
Estoy de acuerdo con que se utilicen para la actividad propuesta.
Sí, adelante con los datos que hemos confirmado.
Te doy permiso para ese destinatario y esa finalidad.
Los datos que has mencionado puedes ponerlos en la ficha.
Sí, autoriza su uso para este trámite.
Acepto que los emplees para preparar el formulario.
Sí.
De acuerdo.
Eso es.
Adelante.
Claro que sí.
Muy bien.
Vale.
Perfecto.
Por supuesto.
Sí, por favor.''',
11: '''No autorizo que utilices esos datos para el formulario.
No quiero que emplees mi información en esta inscripción.
No puedes poner mi teléfono en esa ficha.
Prefiero que no uses mis datos para esa actividad.
No te doy permiso para rellenar el formulario con esa información.
No estoy de acuerdo con el uso de los datos que has leído.
No quiero que se utilicen mis datos para esa entidad.
No consiento que emplees esa información en este trámite.
No quiero que introduzcas mi dirección en ese formulario.
No, no te autorizo a usar mi perfil para esto.
No estoy conforme con esos datos para esta gestión.
Prefiero que mis datos no se incluyan en la solicitud.
No tienes mi consentimiento para usar esa información.
No permito que se utilicen esos datos en la inscripción.
No quiero que rellenes ningún campo con esos datos.
Por favor, no uses el correo que tienes guardado.
No doy mi autorización para esa finalidad.
No quiero que mi DNI se ponga en el formulario.
No me parece adecuado que uses esos datos ahí.
No acepto el uso de mi información con esa organización.
No des permiso para emplear ese dato.
No quiero que compartas esa información con esa entidad.
No autorizo el tratamiento de esos datos para esta gestión.
Prefiero no facilitar mis datos para esta actividad.
No estoy dispuesto a que se usen mis datos en ese formulario.
Te pido que no utilices la información personal de mi cuenta.
No me parece bien que la uses en esta solicitud.
No doy el visto bueno a emplear esos datos.
No quiero que completes el formulario utilizando lo que te he dado.
No doy mi consentimiento para esta inscripción con esos datos.
Esos datos no los utilices para apuntarme.
Me niego a que emplees esa información en el formulario.
No tienes autorización para introducir mi número de documento.
No permito que se usen los datos que acabas de enumerar.
No quiero que los pongas en la ficha de esa actividad.
No, no los uses para esta ocasión.
No me gustaría facilitar esos datos al destinatario indicado.
No acepto que los utilices para preparar la inscripción.
No te doy el permiso que me estás pidiendo.
Prefiero que el formulario no se cumplimente con mis datos.
No.
Prefiero que no.
No, gracias.
Eso no.
Mejor no.
No me parece bien.
No, así no.
Negativo.
De ninguna manera.
No, por favor.''',
12: '''Déjalo, que ya no quiero seguir.
Para, no hace falta que continúes con esto.
Quiero cancelar la gestión que estamos haciendo.
Mira, mejor lo dejamos aquí.
Ya no quiero apuntarme a nada ahora.
Perdona, detenemos el proceso.
Olvídate de esta petición, por favor.
No sigamos con la inscripción.
He cambiado de idea, quiero terminar la conversación.
Lo dejamos por hoy.
No hace falta que busques más actividades.
Ya está, no prepares ningún formulario.
Anula la solicitud que estamos haciendo.
No quiero continuar con el trámite.
Interrumpe lo que estás haciendo.
Me retiro de la gestión, gracias.
Mejor lo hablamos otro día.
No vamos a seguir con esto.
Deja de buscar para mí, por favor.
Cancela el proceso actual.
Quiero salir de esta gestión.
Ya no necesito hacer nada de esto.
Mejor cerramos la solicitud.
No quiero pasar al siguiente paso.
Quiero abandonar este trámite.
No hace falta continuar, muchas gracias.
Vamos a parar aquí mismo.
Da por terminada mi petición.
He decidido no seguir adelante con la gestión.
No quiero que sigas preparando nada.
De momento no quiero hacer ninguna inscripción.
Para la búsqueda, voy a dejarlo.
Mejor terminamos el proceso ahora.
No sigas, ya haré esto en otro momento.
Ya está bien por hoy, gracias.
Deja la gestión sin terminar.
Prefiero cerrar todo y empezar otro día.
Retira mi solicitud actual.
Pon fin a lo que estábamos haciendo.
No quiero hacer más pasos en este trámite.
Cancela esto, por favor.
No quiero continuar la conversación sobre la inscripción.
Mejor no hagamos ninguna gestión ahora.
Déjalo estar.
Se acabó, no sigamos.
Quiero terminar aquí.
Olvida esta solicitud.
No prepares nada más.
Paramos el trámite, gracias.
Basta por hoy, lo dejamos.''',
13: '''¿Me puedes decir quién ganó el partido ayer?
Quisiera saber cómo se hace una tortilla de patatas.
¿Puedes llamar a mi hija?
Ponme la radio un rato, por favor.
Mira, no entiendo bien qué me estás preguntando.
¿Y eso para qué sirve exactamente?
No he oído lo último que has dicho.
Mmm, no sé, tendría que pensarlo.
¿Me lo puedes repetir más despacito?
No estoy seguro, déjame pensarlo.''',
}

# Selección de frases reales del corpus de Amazon, conservadas literalmente.
EVENT_IDS = '7814 8378 8379 8663 11572 11574 11575 11579 11639 11640 11684 11686 11749 11769 11783 11788 11797 11804 11805 11838'.split()
NEGATIVE_IDS = '65 66 101 106 108 176 183 186 206 243 257 277 282 300 335 347 370 432 433 447 479 531 553 554 583 584 594 604 605 606 611 632 640 654 656'.split()
# Extraemos expresiones temporales (no el comando de alarma completo) y
# las recontextualizamos como respuesta a una pregunta de disponibilidad.
TIME_IDS = [('1', 'time'), ('172', 'time'), ('235', 'time'), ('416', 'time'),
            ('417', 'time'), ('418', 'time'), ('1721', 'timeofday'),
            ('1772', 'time'), ('2507', 'time'), ('535', 'time')]

# MTOP: filas verificadas en https://huggingface.co/datasets/tasksource/mtop/viewer
# Procedencia original: Li et al. (2021), https://aclanthology.org/2021.eacl-main.257/
MTOP_EVENTS = [
    ('3231343937353937', 'Hay algún partido de tenis mañana por la noche'),
    ('3139393833363631', 'Hay algo divertido para mañana'),
    ('3139393831333934', 'Cosas que hacer el próximo viernes'),
]
MTOP_TIMES = [
    ('3231323432333132', 'recuérdame llamar al plomero esta tarde', 'Esta tarde'),
    ('3231323431383730', 'Recuérdame ir al oculista mañana a la una', 'Mañana a la una'),
    ('3231323430303530', 'Recuérdame visitar al ginecólogo el miércoles a las 4 de la tarde.', 'El miércoles a las cuatro de la tarde'),
    ('3231323338373134', 'Me recuerdas, por favor, crear una cita mañana a primera hora de la tarde', 'Mañana a primera hora de la tarde'),
    ('3231323338333135', 'Recuérdame echar gasolina mañana por la mañana', 'Mañana por la mañana'),
    ('3231323338383435', 'recuérdame mi cita el viernes en la noche', 'El viernes por la noche'),
    ('3231323335393830', 'Crear recordatorio para recoger a Robert a las 2 de la tarde.', 'A las dos de la tarde'),
    ('3139393837363632', '¿Qué está sucediendo en Baton Rouge, LA la próxima semana el martes?', 'El martes de la semana que viene'),
    ('3139393831333934', 'Cosas que hacer el próximo viernes', 'El próximo viernes'),
    ('3231343030363939', 'Recuérdame que Bruce llegará pasado mañana.', 'Pasado mañana'),
]
MTOP_NEGATIVES = [
    ('3231323430383035', 'Recuérdame sobre la clase de ciclismo mañana'),
    ('3231323339343530', 'Recuérdame que compre comida de gato mañana'),
    ('3231323338303438', 'Cancela mi recordatorio para la cena del viernes'),
    ('3231323337343238', 'Borra el recordatorio para buscar el periódico mañana'),
    ('3231323335353930', '¿Tengo algún recordatorio para mañana?'),
]

def build(archive):
    with tarfile.open(archive, 'r:gz') as tar:
        source = {r['id']: r for r in map(json.loads, tar.extractfile('1.0/data/es-ES.jsonl')) if r['partition'] == 'train'}
    rng = random.Random(42)
    rows = []
    ctx_keys = {1:'inicio',2:'preferencia',3:'actividad',4:'actividad',5:'dato',6:'verificar',7:'verificar',8:'guardar',9:'guardar',10:'usar',11:'usar',12:'inicio',13:'inicio'}

    def add(label, text, context, origin='PuenteVoz_sintetico_IA', source_id='', source_type='sintetico', original=''):
        rows.append(dict(texto=text, contexto=context, intencion=LABELS[label-1], label=label,
                         fuente=origin, id_fuente=source_id, tipo_fuente=source_type, texto_original=original))

    for label, blob in SYNTH.items():
        phrases = blob.splitlines()
        if label == 1:
            phrases = phrases[:-len(MTOP_EVENTS)]
        elif label == 2:
            # Sustituimos diez ejemplos sintéticos por expresiones del corpus.
            # Conservamos las preferencias no temporales para cubrir otros atributos.
            skip = {i for i in [0,1,2,7,9,13,19,24,26,32]}
            phrases = [phrase for i, phrase in enumerate(phrases) if i not in skip]
        for i, phrase in enumerate(phrases):
            if label == 12:
                # La cancelación debe poder reconocerse en cualquier estado.
                key = list(CONTEXTS)[i % len(CONTEXTS)]
            elif label == 13 and i >= 4:
                # Incertidumbre, dudas y petición de repetición no son permiso.
                key = ['usar','guardar','verificar','actividad','preferencia','usar'][i-4]
            else:
                key = ctx_keys[label]
            add(label, phrase, rng.choice(CONTEXTS[key]))

    def massive(label, id_, context):
        entry = source[id_]
        add(label, entry['utt'], context, 'MASSIVE_es-ES_v1.0_train', id_, 'publico_literal', entry['utt'])

    for id_ in EVENT_IDS:
        massive(1, id_, rng.choice(CONTEXTS['inicio']))
    for i, (id_, slot) in enumerate(TIME_IDS):
        entry = source[id_]
        fragment = re.search(r'\[' + slot + r'\s*:\s*([^\]]+)\]', entry['annot_utt']).group(1).strip()
        # La expresión “por la mañana” ya incluye preposición; las horas no.
        phrase = fragment if fragment.startswith('por ') else 'A la ' + fragment if fragment == 'una' else 'A las ' + fragment
        add(2, phrase, CONTEXTS['preferencia'][0], 'MASSIVE_es-ES_v1.0_train', id_, 'publico_adaptado', entry['utt'])
    massive(3, '144', CONTEXTS['actividad'][0])
    massive(4, '143', CONTEXTS['actividad'][0])
    for i, id_ in enumerate(NEGATIVE_IDS):
        massive(13, id_, rng.choice(CONTEXTS['inicio'] if i < 30 else CONTEXTS[list(CONTEXTS)[i % len(CONTEXTS)]]))

    for id_, phrase in MTOP_EVENTS:
        add(1, phrase, rng.choice(CONTEXTS['inicio']), 'MTOP_es_XX_train', id_, 'publico_literal', phrase)
    for id_, original, phrase in MTOP_TIMES:
        add(2, phrase, rng.choice([CONTEXTS['preferencia'][0], CONTEXTS['preferencia'][3]]), 'MTOP_es_XX_train', id_, 'publico_adaptado', original)
    for id_, phrase in MTOP_NEGATIVES:
        add(13, phrase, rng.choice(CONTEXTS['inicio']), 'MTOP_es_XX_train', id_, 'publico_literal', phrase)

    counts = Counter(r['label'] for r in rows)
    assert counts == {i:50 for i in range(1,14)}, counts
    keys = [(r['texto'].casefold().strip(), r['contexto'].casefold().strip()) for r in rows]
    assert len(set(keys)) == len(keys), 'Hay pares texto-contexto repetidos'
    rng.shuffle(rows)
    path = Path(__file__).with_name('intenciones_puentevoz.csv')
    fields = ['id','texto','contexto','intencion','label','fuente','id_fuente','tipo_fuente','texto_original']
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for i, r in enumerate(rows, 1):
            writer.writerow({'id': f'PV{i:04d}', **r})
    print(path, len(rows), sorted(counts.items()), Counter(r['tipo_fuente'] for r in rows))


if __name__ == '__main__':
    build(sys.argv[1])
