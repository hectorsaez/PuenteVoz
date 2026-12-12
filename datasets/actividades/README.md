# Catálogo de actividades de PuenteVoz

El recomendador del prototipo trabajará con actividades reales procedentes de
un conjunto reducido de webs previamente autorizadas por el equipo. La tarea
de extracción se mantiene separada de la recomendación: una página puede
contener varias actividades, y cada actividad tendrá su propio registro.

## Formato

`schema_actividad.json` define el formato común que deben producir los
extractores de las diferentes webs. Los atributos desconocidos se conservan
como `null`, listas vacías o estado `desconocida`; nunca se inventan horarios,
precios, accesibilidad, requisitos ni plazas.

| Grupo | Atributos |
|---|---|
| Identificación | ID, nombre, categoría, descripción, entidad |
| Ubicación | Municipio, zona, modalidad |
| Compatibilidad | Horarios, edades mínima y máxima, precio, accesibilidad, requisitos |
| Trazabilidad | URL de origen, validación de la fuente, fecha de verificación, estado de inscripción |

La URL de origen permite localizar posteriormente el formulario real; no
representa necesariamente una URL directa de inscripción.

## Fuentes

El 4 de diciembre de 2026 se ha seleccionado como única fuente del prototipo
la red de CMAPM del Ajuntament de València y su programa oficial de actividades.
La ampliación a otros proveedores queda reservada al producto final.
`fuentes_candidatas.json` registra sus páginas de información, catálogo y
formularios, junto con otras fuentes estudiadas pero no seleccionadas.

| Fuente | Actividades | Operación prevista |
|---|---|---|
| CMAPM — Ajuntament de València | Talleres, deporte, cultura y ocio | Inscripción en convocatoria municipal |

Se han descartado Bonadeacare y Sayca Geriatría porque sus formularios
de contacto no acreditan una inscripción concreta. Belart Formación,
CRYOGA Valencia y UI Formación se valoraron inicialmente, pero el equipo
decidió excluirlas al revisar su utilidad para el prototipo. La Fundación
Deportiva Municipal y los cursos +60 de la UPV también quedan fuera de
la selección inicial. La decisión concentra la prueba en la fuente
municipal, sin dar por válidas otras páginas o formularios por similitud.
La selección de la fuente no acredita que todas sus actividades tengan
plazas disponibles. Antes de recomendar cada actividad, deben verificarse sus
condiciones, su estado de inscripción y el destino del formulario. Las
convocatorias cerradas, futuras o de vigencia desconocida no se recomiendan
automáticamente. Una solicitud de plaza o clase de prueba no se presentará como
inscripción confirmada. No se realizará ningún envío ni pago en el prototipo.

## Catálogo municipal 2026–2027 (4 de diciembre de 2026)

Se ha extraído la información pública del [directorio oficial de centros](https://www.valencia.es/documents/d/guest/listado-cmapm-1-pdf),
del [programa anual](https://www.valencia.es/documents/d/guest/20260506-castellano-pdf)
y de las [condiciones de inscripción](https://www.valencia.es/cas/inicio/-/content/programa-actividades-mayores-2026-2027).
Las tablas multicolumna del PDF se han transcrito revisando su disposición
visual para no mezclar los centros de actividades contiguas. Los domicilios y
teléfonos proceden del directorio actualizado de octubre de 2026, que se usa
con preferencia sobre las direcciones del programa de mayo.

| Archivo | Contenido |
|---|---|
| `cmapm_centros.csv` | 51 centros con identificador, dirección, código postal, teléfono y barrio. |
| `zonas_valencia.json` | 87 barrios y 19 distritos oficiales, con alias en castellano y formas habituales de dictado. |
| `cmapm_programa_2026_2027.json` | Asociaciones de talleres/actividades físicas con sus sedes; sesiones de visitas culturales, requisitos y procedencia. |
| `cmapm_convocatorias.json` | Convocatorias socioculturales verificadas individualmente. |
| `construir_catalogo_cmapm.py` | Normalización, unión con el directorio, controles de integridad y construcción reproducible del catálogo. |
| `catalogo_cmapm.json` | Catálogo final de 182 registros de referencia y convocatorias; es la entrada del recomendador. |

Cada registro distingue el **tipo de actividad** de la **oferta en un centro o
fecha concreta**. Los 182 registros corresponden a 24 tipos, no a 182
actividades diferentes. Tres registros pertenecen a otras sedes o grupos
municipales que aparecen en el mismo programa; dos son convocatorias de
ámbito municipal sin centro asignado. Se identifican por `sede_tipo` y no se
confunden con los 51 CMAPM.

| Tipo de oferta | Registros |
|---|---:|
| Talleres y cursos (13 tipos) | 59 |
| Actividades físicas (5 tipos) | 69 |
| Visitas culturales (4 itinerarios) | 52 |
| Convocatorias socioculturales específicas | 2 |
| Total | **182** |

Se ha comprobado que están recogidos los 51 centros, que las visitas culturales
asignan exactamente una sesión a cada CMAPM (además de una sesión del grupo de
jubilados del Ayuntamiento), que no hay IDs de oferta duplicados y que las URL
pertenecen al dominio municipal autorizado. Las categorías se han normalizado
manualmente. No se inventan los datos ausentes.

### Estado de la disponibilidad

| Estado de inscripción | Registros al 4/12/2026 | Registros al 7/12/2026 |
|---|---:|---:|
| Cerrada | 181 | 181 |
| Próxima | 1 | 0 |
| Plazo abierto anunciado, actividad localizada en el portal | 0 | 1 |

El plazo general de inscripción del programa anual terminó el 25 de mayo de
2026. No importa que una actividad o visita se celebre en el futuro: la fecha
de la actividad no determina si se puede solicitar plaza actualmente. La
convocatoria de la Semana de las Personas Mayores también está cerrada.

La convocatoria del [circo de Navidad](https://www.valencia.es/cas/mayores/inicio/-/content/circo-actividades-personas-mayores)
anuncia inscripción online del **7 al 17 de diciembre de 2026** y celebración
el 28 de diciembre a las 16:30. El 7/12 se ha comprobado el periodo anunciado
y la presencia de la actividad en el [portal del programa 4](https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4).
El catálogo pasa a `abierta` con evidencia documental registrada, sin acreditar
plazas, acceso individual ni envío de solicitudes. La condición de mayor de
60 años se representa conservadoramente como 61 en edad entera, junto a los
requisitos publicados. La demo exige revalidación del plazo y lectura del
portal, sin iniciar sesión ni transmitir datos personales.

### Auditoría crítica de la fuente

| Atributo | Registros con información |
|---|---:|
| Precio publicado (programa gratuito) | 180/182 |
| Fecha de actividad | 54/182 |
| Descripción | 54/182 |
| Horario concreto | 1/182 |
| Accesibilidad física verificada | 0/182 |
| Dirección de la sede o centro asociado | 181/182 |
| Centro CMAPM identificado | 177/182 |
| Barrio de la sede o centro asociado identificado | 177/182 |

La fuente es adecuada por su carácter oficial, público objetivo y variedad de
ofertas; en cambio, está limitada por la estacionalidad de las inscripciones,
la ausencia de información detallada sobre horarios, plazas y accesibilidad y
la presentación en PDF de parte de sus datos. Los 182 registros **no son
182 opciones disponibles**. El portal es común a diversas actividades, tiene
funciones de registro/acceso de usuarios y debe verificarse cuál es el
formulario correspondiente a la actividad aceptada. La selección de la fuente
no autoriza la presentación de ninguna solicitud.

### Barrios y distritos

El nomenclátor sigue los códigos y nombres del padrón municipal de 2026.
El directorio de recursos municipales aporta el barrio del centro. Para Carpesa
se ha comprobado la ficha del centro y, para la sede de Marxalenes, el barrio
del parque donde se encuentra actualmente. La ficha del circo publica la
dirección y el catálogo identifica el distrito de Campanar. [Padrón de València 2026](https://www.valencia.es/estadistica/Padron/2026/Padron2026Cast.pdf) · [Recursos públicos para personas mayores](https://www.valencia.es/documents/20142/640264/Recursos%2520P%25C3%25BAblicos%2520Personas%2520Mayores.pdf/0c316d69-57fb-8df1-0130-25de00c1b00d) · [Centro de Carpesa](https://www.valencia.es/es/-/infociudad-centro-municipal-de-actividades-para-personas-mayores-carpesa) · [Parque de Marxalenes](https://jardins.valencia.es/es/jardin/parque-de-marxalenes) · [Emplazamiento del circo en Campanar](https://vlcparticipa.valencia.es/budgets/8/investments/9166)

«Barrio de Campanar» filtra por ese barrio. «Distrito de Campanar» incluye
también Sant Pau, Les Tendetes y El Calvari. En las visitas culturales, el
filtro geográfico se refiere al centro asociado y la ficha indica el destino.

## Construcción y actualización

```bash
python3 datasets/actividades/construir_catalogo_cmapm.py
PYTHONPATH=services/intent/src python3 datasets/recomendacion/evaluar_cmapm.py --backend tfidf
```

La primera extracción es documental y asistida: se ha consultado el contenido
público y registrado su estructura. La descarga directa de HTML/PDF no ha
podido ejecutarse desde el entorno local por restricciones de red; por tanto,
todavía no se acredita un extractor web automático en vivo. El script
reconstruye y valida el catálogo a partir de los datos transcritos. La anterior
`catalogo_referencia_municipal.json` se conserva como referencia histórica de
la primera fase, pero ya no es la entrada principal.

Para actualizar una convocatoria, se revisará su página y el formulario
público, y se modificarán la fecha de verificación, el estado y la evidencia
de apertura en `cmapm_convocatorias.json`. El constructor no permite convertir
una convocatoria futura en abierta solo porque haya llegado su fecha: durante
el plazo requiere `apertura_confirmada: true` y `evidencia_apertura` no vacía
para aceptar ese estado. Si no puede comprobarse, se mantiene como desconocida
o no disponible. El recomendador volverá a bloquearla una vez superado el plazo.

## Siguiente fase

1. Integrar E5-small, seleccionado en el benchmark ampliado de recomendación.
2. Revalidar la convocatoria del circo durante la demo, distinguiendo su plazo
   abierto de la disponibilidad efectiva de plazas.
3. Pasar del portal localizado al detector de formularios específico, sin enviar
   la inscripción.

No se necesitan datos personales para construir este catálogo. El extractor
solo procesa información pública de actividades y no envía formularios.
