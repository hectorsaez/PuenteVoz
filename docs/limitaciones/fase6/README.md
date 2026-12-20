# Fase 6 · ¿Qué tendría que pasar para que PuenteVoz fuese rentable?

19 de diciembre de 2026 · [Calculadora interactiva](PuenteVoz_Fase6.html) · [Tres escenarios](escenarios.csv) · [Sensibilidad](sensibilidad.csv)

**Decisión provisional.** Buscar un proveedor de portales que gestione varias entidades con demanda complementaria. Antes de vender el servicio por separado, medir dos umbrales del ejemplo central. Para lograr un margen de contribución del 30 % hacen falta al menos cinco clientes equivalentes si se comparte una instancia 240 horas al mes. Para que el cliente cubra el precio con tiempo liberado hay que evitar 164 contactos mensuales. Son condiciones a contrastar, no ventas ni ahorros demostrados.

## 1. Qué sabemos

| Referencia pública | Configuración | Precio mostrado por hora | Coste aritmético por 240 h |
|---|---|---:|---:|
| [OVHcloud España, Cloud GPU, l4-180](https://www.ovhcloud.com/es-es/public-cloud/prices/) | 2 L4 de 24 GB, 45 vCore y 180 GB RAM | 1,50 € | 360 € |
| [Scaleway, PAR-1, L4-2-24G](https://www.scaleway.com/en/pricing/gpu/) | 2 L4 de 24 GB, 16 vCPU y 96 GB RAM | 1,58 € | 379,20 € |

Se comparan tarifas horarias publicadas, sin sumar IVA, descuentos ni compromisos. Verificar región, disponibilidad, almacenamiento, IP, tráfico y condiciones de facturación antes de contratar. Las horas pagadas incluyen espera y calentamiento. Un presupuesto de 240 horas requiere limitar o programar el servicio. No cubre disponibilidad permanente. Para 30 días completos a tarifa horaria usar 720 horas. Un solo servidor tampoco garantiza redundancia.

En [Kaggle 2.5 v2](../fase25/kaggle_v2/README.md) dos T4 completaron 960 sesiones sintéticas en unos 20 minutos por variante, con 88,54 % de turnos en plazo en la modalidad por etapas. Los guiones tenían uno o dos turnos. Las L4 son distintas y no se han probado. La [fase 3](../fase3/kaggle/README.md) acredita mejoras de latencia en ráfagas. Mientras se facture la misma infraestructura durante las mismas horas, delegar la voz no cambia por sí solo la factura.

## 2. Oferta que pondría a prueba

Alta única de 900 € por portal, 249 € de cuota mensual y 0,05 € por gestión iniciada, agrupando reintentos de una misma gestión. Sin cobro por pregunta. Proponer un tope presupuestario en la negociación. Acordar un identificador de gestión y una regla de deduplicación. Excluir sesiones técnicas, duplicados y errores del servicio del contador facturable. Los escenarios asumen que los inicios ya están depurados. Las cifras representan una hipótesis de venta sin validación comercial.

**Costes supuestos por entidad.** Integración inicial de 20 h a 35 €/h (700 €), soporte al mismo coste, 30 €/mes de otros servicios y 0,01 € variable por conversación como provisión para tráfico, registros y servicios auxiliares. Sustituir estas provisiones por mediciones. Quedan fuera captación comercial, I+D, costes generales, cumplimiento específico y alta disponibilidad adicional. El margen calculado es de contribución, no beneficio neto.

**Criterio de éxito.** Una gestión puede requerir varias conversaciones. Se supone una media de 1,25. El borrador correcto contiene todos los datos obligatorios verificados y revisados por el usuario. En la aplicación no se envía la solicitud. El coste por inscripción completada queda sin determinar. Las tasas de éxito se han elegido para explorar escenarios y no proceden de Qwen, NuExtract3 ni de los guiones sintéticos.

| Mensual por entidad | Piloto | Compartido | Red |
|---|---:|---:|---:|
| Conversaciones / gestiones iniciadas | 1.000 / 800 | 5.000 / 4.000 | 15.000 / 12.000 |
| Entidades de igual uso / horas de una instancia | 1 / 80 | 5 / 240 | 10 / 720 |
| Horas de soporte | 2 | 4 | 8 |
| Borradores correctos supuestos | 70 % | 85 % | 90 % |
| Coste de operación sin alta | 230 € | 292 € | 568 € |
| Coste equivalente con implantación | 288,33 € | 350,33 € | 626,33 € |
| Coste por conversación / borrador correcto | 0,288 / 0,515 € | 0,070 / 0,103 € | 0,042 / 0,058 € |
| Factura mensual recurrente | 289 € | 449 € | 849 € |
| Precio equivalente con alta | 364 € | 524 € | 924 € |
| Margen de contribución equivalente | 20,8 % | 33,1 % | 32,2 % |
| Contactos evitados por 100 inicios | 5 | 10 | 12 |
| Horas liberadas | 5,3 | 53,3 | 192 |
| Valor del tiempo menos precio | −236 € | +756 € | +3.684 € |

Se reparte el alta de ambas partes entre 12 meses de servicio. Si solo hay una campaña breve, reducir ese plazo. En el caso compartido la primera factura sería 1.349 €, las siguientes 449 €. Sin el alta, el margen recurrente es 157 / 449 = 35,0 %. Los escenarios varían simultáneamente varios factores. El ahorro de la columna Red no puede atribuirse únicamente a la escala.

## 3. Qué puede tumbar la propuesta

- **Infraestructura.** La parte mensual del servidor es 360 / 5 = 72 € por cliente. El resto del coste equivalente suma 278,33 €. Para un margen del 30 % quedan 524 × 0,70 − 278,33 = 88,47 € por cliente para infraestructura. Cuatro clientes aportarían 90 € cada uno de coste y cinco 72 €. Con servidor dedicado el margen cae al −21,8 %. Si compartir resulta inviable por simultaneidad de picos o requisitos de aislamiento, habría que cambiar la oferta.
- **Mantenimiento.** Pasar de cuatro a seis horas de soporte reduce el margen al 19,8 %. Dos servidores en vez de uno lo reducen al 19,4 %. Cambiar solo el precio horario a 1,58 € lo deja en 32,4 %. Priorizar el mantenimiento por portal en la validación.
- **Beneficio del comprador.** A ocho minutos y 24 €/h, un contacto equivale a 3,20 €. Se necesitan 164 contactos menos sobre 4.000 gestiones, 4,1 por cada 100. Con 160, faltan 12 €. El coste laboral de 24 €/h es un supuesto del piloto. El [INE, ETCL 2T 2026](https://www.ine.es/dyngs/Prensa/ETCL2T26.htm) informa de 26,18 €/hora efectiva en el agregado, sin identificar el coste del equipo de atención concreto. Medir atención presencial y telefónica, abandonos y retrabajo. El tiempo liberado puede reasignarse sin reducir nóminas.
- **Volumen.** No se ha medido que una entidad produzca 5.000 conversaciones al mes. En el escenario central las cinco juntas promedian 1,74 conversaciones por minuto de servicio. La media oculta las aperturas simultáneas. Solicitar distribución por minuto y estacionalidad antes de dimensionar.

## 4. Cómo sustituir las hipótesis

1. Con la fase 3.5 comparar a igual demanda, pérdidas, tiempo de vaciado, cola, p95 y aciertos en plazo por ruta y ambigüedad. No atribuir a los 192 usuarios activos 192 conexiones concurrentes.
2. Repetir una franja representativa sobre la instancia comercial, incluyendo conversaciones completas, correcciones y reintentos. Dividir la factura total de la ventana por las conversaciones servidas y, por separado, por los borradores correctos. Con cero éxitos el coste por éxito queda indefinido.
3. Pedir al comprador volúmenes y contactos por canal antes y durante el piloto, además de tiempo medio, coste laboral, abandono y acuerdos de servicio. Validar voluntad de pago y esfuerzo de integración. Para empresas privadas añadir únicamente margen por reservas adicionales atribuibles y confirmadas.
4. Si el mismo nivel de calidad permite retirar una instancia durante 100 horas facturables, el ahorro bruto a 1,50 €/h sería 150 € para el conjunto. Si no se retira, el beneficio puede ser solo menos espera. No presupuestar ese ahorro hasta demostrarlo.

**Frase para la presentación.** «¿Cuánto tendría que mejorar la atención para justificar el precio? En una entidad con 4.000 gestiones al mes, nuestro ejemplo se sostiene si se evitan algo más de cuatro consultas de ocho minutos por cada cien gestiones. Eso es lo que queremos medir en el piloto».

Reproducción desde esta carpeta con Python 3.10+ y Node. Ejecutar `python modelo.py` para regenerar la calculadora y escenarios, y `python verificar.py` para cotejar ocho casos entre Python y JavaScript. No se contrató infraestructura ni se modificó la aplicación.
