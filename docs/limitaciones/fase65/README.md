# Fase 6.5 · ¿Cuánto costaría atender las consultas de PuenteVoz?

19 de diciembre de 2026 · Estimación sin contratación. [Mediciones de Kaggle](../fase35/kaggle/README.md) · [Hipótesis comerciales](../fase6/README.md)

**Con 96 usuarios simulados, delegar la síntesis de voz en el 75 % de las sesiones permitió atender las 392 consultas que se omitían con la voz centralizada.** En ambos casos se usaron dos T4. El beneficio observado es atender más consultas con los mismos recursos. Para reducir la factura hay que conseguir que se facturen menos horas de servidor.

**Ningún ensayo alcanzó el objetivo del 95 % de turnos correctos en dos segundos.** Las 1.686 consultas ambiguas iniciadas superaron los dos segundos. Si esa demora persiste, con nueve consultas de dos turnos y una ambigua de un turno solo podrían llegar a tiempo 18 de cada 19 turnos (94,74 %), incluso eliminando las demás esperas. Conviene separar el tiempo en cola del tiempo de inferencia de Qwen antes de contratar más GPU. Los datos no permiten presupuestar un servicio que garantice ese objetivo. Tampoco miden el tiempo hasta que el usuario oye la respuesta, la finalización de inscripciones ni el consumo energético.

## Precio de referencia

Se toma una máquina de Google Cloud en Iowa con 8 vCPU, 30 GiB de RAM y dos T4. La [tarifa N1](https://cloud.google.com/products/compute/pricing/general-purpose?hl=en) de 0,379998 USD/h más [dos T4](https://cloud.google.com/products/compute/gpus-pricing?hl=en) a 0,35 USD/h cada una equivale a **1,009 €/h**, con el [cambio del BCE](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) del 18 de diciembre de 2026 de 1,0704 USD por euro. [Configuraciones compatibles](https://docs.cloud.google.com/compute/docs/gpus?hl=es).

Como contraste, una N1 de 16 vCPU con dos T4 costaría 1,364 €/h. Dos [g4dn.xlarge de AWS](https://docs.aws.amazon.com/ec2/latest/instancetypes/ac.html) con una T4 cada una sumarían 0,983 €/h al [precio inicial publicado por Vantage](https://instances.vantage.sh/aws/ec2/g4dn.xlarge?currency=USD) de 0,526 USD/h por máquina. Son comparaciones de precio. Cambian la CPU, la memoria o la distribución entre máquinas y no se ha probado su rendimiento.

Las cifras excluyen impuestos, descuentos, discos, transferencia de datos, balanceadores y arranque. Falta cotizar la región de despliegue en España y comprobar disponibilidad y cuotas. No se contrató infraestructura.

## Coste de cómputo por consulta

Cada bloque ofrecía una consulta por usuario y minuto durante 20 minutos. Se divide el coste de esos 20 minutos más el tiempo de terminar las consultas pendientes entre las sesiones que superaron las comprobaciones. Se usa la tarifa comercial sobre los tiempos medidos en Kaggle. La voz local se simuló devolviendo texto. El móvil y la red quedan fuera de la medición.

| Usuarios | Voz local | Correctas / previstas | P95 del turno en servidor | €/1.000 correctas a carga continua |
|---:|---:|---:|---:|---:|
| 48 | 0 % | 960/960 | 3,37 s | 0,354 |
| 48 | 75 % | 960/960 | 2,65 s | 0,353 |
| 48 | 100 % | 960/960 | 2,59 s | 0,353 |
| 96 | 0 % | 1.528/1.920 | 32,68 s | 0,223 |
| 96 | 75 % | 1.920/1.920 | 3,29 s | 0,176 |
| 96 | 100 % | 1.920/1.920 | 2,66 s | 0,176 |
| 192 | 0 % | 1.584/3.840 | 73,71 s | 0,220 |
| 192 | 75 % | 3.152/3.840 | 34,21 s | 0,110 |
| 192 | 100 % | 3.840/3.840 | 7,97 s | 0,089 |

El P95 recoge los turnos procesados. Las omisiones se cuentan aparte. A 192 usuarios con toda la voz local, el coste unitario parece atractivo, pero solo el 35,55 % de los turnos previstos cumplió el objetivo de dos segundos.

Con 96 usuarios y 75 % de voz local, el cómputo por 1.000 consultas correctas pasa de 0,176 € a 0,706 € si se trabaja a ese ritmo una cuarta parte del tiempo pagado y el resto se permanece inactivo. Al 10 % asciende a 1,764 €. Esta proporción describe horas facturadas con carga, no el uso de la GPU. [Costes por nivel de actividad](coste_por_sesion.csv).

## ¿Cuántas máquinas habría que contratar?

Para explorar presupuestos se eligió el mayor nivel ensayado sin omisiones ni fallos y con P95 de servidor de hasta cuatro segundos. Es un criterio ilustrativo posterior a las pruebas. Los niveles resultantes fueron 48, 96 y 96 consultas/minuto. Se reservó el 20 % de capacidad y se supuso reparto perfecto entre máquinas. Se redondea hacia arriba la demanda por minuto dividida entre 38,4 o 76,8. Cada máquina aporta dos T4.

| Activos a una consulta/min por persona | Máquinas con 0 % local | Con 75 % local | Con 100 % local | Coste centralizado €/h | Coste híbrido €/h |
|---:|---:|---:|---:|---:|---:|
| 100 | 3 | 2 | 2 | 3,03 | 2,02 |
| 500 | 14 | 7 | 7 | 14,13 | 7,06 |
| 1.000 | 27 | 14 | 14 | 27,24 | 14,13 |
| 5.000 | 131 | 66 | 66 | 132,17 | 66,59 |
| 10.000 | 261 | 131 | 131 | 263,34 | 132,17 |

Con 1.000 usuarios, la diferencia estimada del 48,15 % solo se aplica a la hora punta si se prescinde de 13 máquinas. Con 10 horas punta y otras 230 con una máquina, el coste pasaría de 504,48 a 373,32 € al mes, un 26 %. Con la misma flota encendida las mismas horas, el ahorro sería cero.

Si cada usuario consulta cada cinco minutos, el cálculo baja a seis máquinas frente a tres. Cada diez minutos serían tres frente a dos. Con eficiencia del 80 % y una consulta por minuto serían 33 frente a 17. El salto de 48 a 96 refleja los niveles ensayados. No conocemos el límite intermedio ni hemos probado el escalado entre máquinas. Antes de decidir una compra conviene ensayar 60, 72 y 84 usuarios, medir el audio en el dispositivo y repetir con tráfico irregular.

[Dimensionamiento por frecuencia](dimensionamiento.csv) · [Sensibilidad a la latencia, reserva y eficiencia](sensibilidad_capacidad.csv). «Sin referencia» indica que ningún nivel medido cumple el filtro.

## Viabilidad por entidad

El modelo mensual de la fase 6 reparte las horas pagadas entre entidades con el mismo volumen. Es independiente del ejemplo de 1.000 usuarios en hora punta. Incluye una máquina, 30 € fijos por entidad, 0,01 € por conversación, soporte a 35 €/h e integración de 20 horas amortizada en 12 meses. El precio propuesto es de 900 € de alta, 249 €/mes y 0,05 € por trámite intentado sin volver a cobrar los reintentos. Se suponen 1,25 conversaciones por intento.

| Escenario | Entidades | Horas pagadas al mes | Conversaciones/entidad | Soporte por entidad | Coste/conversación | Coste mensual | Precio mensual con alta prorrateada | Margen de contribución | Valor neto para la entidad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Piloto | 1 | 80 | 1.000 | 2 h | 0,2491 € | 249,05 € | 364 € | 31,6 % | −236 € |
| Compartido | 5 | 240 | 5.000 | 4 h | 0,0654 € | 326,76 € | 524 € | 37,6 % | +756 € |
| Red | 10 | 720 | 15.000 | 8 h | 0,0394 € | 590,98 € | 924 € | 36,0 % | +3.684 € |

En el escenario compartido, 48,43 € del coste mensual por entidad corresponden al servidor. Con dos máquinas el margen baja al 28,4 %. Para alcanzar el 30 % harían falta al menos tres entidades con una máquina o seis con dos, siempre que la demanda quepa en esa infraestructura. El supuesto de un 85 % de borradores válidos daría 0,0961 € por borrador y sigue pendiente de validación.

Cada contacto de ocho minutos a 24 €/h equivale a 3,20 € de tiempo del personal. Se suponen 5, 10 y 12 contactos evitados por cada 100 intentos, respectivamente. En el escenario compartido se necesitan **164 contactos evitados al mes** para cubrir 524 €. Si se evitasen 400, el tiempo liberado valdría 1.280 € y el retorno estimado sería del 144 % sobre el precio equivalente. El piloto solo evitaría 40 y necesitaría 114. La entidad tendría que medir las consultas de soporte antes y después y comprobar si puede aprovechar el tiempo liberado. No se han demostrado ahorros de caja ni disposición a pagar.

[Escenarios comerciales](negocio.csv) incluye variaciones del 25 % en tarifa y conserva la referencia anterior de 1,50 €/h con L4 para comparar presupuestos. No se presume rendimiento equivalente.

## Reproducción

Ejecutar `python3 docs/limitaciones/fase65/calcular.py` desde la raíz. El [script](calcular.py) utiliza la biblioteca estándar, el [resumen de Kaggle](../fase35/kaggle/resumen.csv) y el [modelo económico](../fase6/modelo.py). Regenera los cuatro CSV sin conexión. El cuaderno de energía y formularios sigue pendiente y no interviene en estas estimaciones.
