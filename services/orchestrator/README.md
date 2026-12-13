# Orquestador de PuenteVoz — prototipo por texto

## Objetivo

Conectar el clasificador BETO y el recomendador E5-small mediante un gestor
conversacional determinista. Recibe texto ya transcrito, conserva el contexto
por sesión, extrae preferencias mediante reglas y, tras una aceptación
explícita, conecta con `resolver_pagina.resolver_actividad_catalogo` para
localizar el portal municipal. El servidor puede usar NuExtract3 ajustado como respaldo
al interpretar las etiquetas y al resolver el dictado de cada campo, con validación y
confirmación de cada dato. «Esa clase no» descarta la ficha y conserva las preferencias.
Una negativa explícita al tipo de actividad excluye también sus otras fichas.

No es un nuevo modelo de IA: la elección de qué módulo invocar depende de
la intención, de las transiciones permitidas y de los controles de aplicación.
Los modelos se cargan una vez y se reutilizan entre intervenciones.

## Flujo y estados

```mermaid
flowchart TD
    A["Inicio"] -->|"Solicitar actividad"| B["BETO + extractor + E5-small"]
    B -->|"Propuesta válida"| C["Esperar aceptación"]
    B -->|"Abstención"| D["Esperar preferencia"]
    D -->|"Nueva petición/preferencia"| B
    C -->|"Rechazar / otra"| B
    C -->|"Aceptar explícitamente"| E["Revalidar disponibilidad"]
    E -->|"No disponible"| D
    E -->|"Disponible"| F["Actividad aceptada"]
    F --> G["Localizador municipal"]
    G -->|"Portal verificado"| H["Portal localizado"]
    G -->|"Sin verificar"| F
```

La cancelación termina la búsqueda y limpia sus datos temporales. Las
intenciones desconocidas, poco confiables o incompatibles con el estado
no avanzan el flujo. Una negativa inequívoca no se convierte en aceptación
aunque BETO prediga `aceptar_actividad`. Aceptar una actividad **no equivale
a autorizar el almacenamiento o uso de datos ni a completar una inscripción**.

## Implementación

| Archivo | Responsabilidad |
|---|---|
| `gestor.py` | Estados, sesión, transiciones, respuestas y autorización de la elección de actividad. |
| `adaptadores.py` | Inferencia del checkpoint BETO y puente de E5 con el catálogo, umbral, margen y filtros de disponibilidad. |
| `prototipo.py` | Composición real de BETO, extractor, E5 y localizador; reloj de València. |
| `demo.py` | Demostración por texto con los modelos reales cuando estén disponibles. |
| `test_orquestador.py` | Pruebas deterministas con dobles de los modelos; no requiere pesos ni acceso web. |

BETO recibe la misma pareja de entradas con la que fue entrenado: pregunta
anterior y texto de usuario. Para esta primera fase se usa una barrera
provisional de confianza de 0,8, **no calibrada**; queda pendiente evaluar
su impacto en diálogos reales. La pregunta anterior es la que emitió el
gestor, no una etiqueta generada artificialmente para el usuario.

E5 toma la petición y las preferencias, agrupa los tipos de actividad y
exige umbral y margen. El contraste semántico incluye las referencias
municipales cerradas; la propuesta solo puede ser una oferta abierta del
tipo mejor puntuado y compatible. Si el tipo preferido está cerrado,
no se ofrece otro distinto por el simple hecho de estar abierto. La
vigencia se comprueba de nuevo sobre el catálogo al aceptar.
El catálogo debe mantenerse actualizado: esta comprobación no navega por
internet ni acredita por sí sola el estado en vivo del formulario.

## Contrato de integración

El servidor es dueño de la sesión. La app Android debe enviar la
transcripción o audio al servidor, no el estado, la intención predicha,
ni un permiso. La API y la gestión de cuentas se implementarán después.

```python
sesion = gestor.crear_sesion()
resultado = gestor.procesar(
    sesion,
    texto="Me gustaría hacer ejercicio suave",
    filtros={"centro": "Patraix"},  # Solo si un extractor ya lo ha comprobado.
)
respuesta = resultado.como_dict()
```

La respuesta contiene identificador de sesión, estado, pregunta/respuesta de
voz, propuesta pública (o `null`), motivo de abstención/error y
`siguiente_modulo` y `url_portal`. El valor `mostrar_portal` solo se entrega
tras la aceptación explícita, revalidación del catálogo y lectura del portal
municipal. El modo antiguo sin localizador conserva el traspaso
`localizador_formulario`. El traspaso contiene exclusivamente los datos públicos de la actividad. No se envían nombres
personales, DNI, dirección particular, contraseñas ni datos bancarios.

El extractor de requisitos está conectado al gestor en la composición
`crear_orquestador_prototipo`. Los filtros estructurados
implementados son municipio, centro, ID de centro, fecha, edad, precio máximo,
modalidad, horario y accesibilidad. Un filtro desconocido (por ejemplo
`idioma`) produce abstención en vez de omitirse. Una extracción ambigua
invalida la propuesta anterior y pide aclaración: no se busca ignorando
la preferencia. La extracción personal sigue fuera de este prototipo.

El localizador utiliza la ficha y URL de trámite del catálogo, comparte
las reglas del localizador existente y comprueba la presencia de la actividad
en la página pública. Solo admite el host HTTPS `www.valencia.es`, no sigue
redirecciones externas ni usa APIs de búsqueda en este flujo. El destino es
un portal de inscripción, no se afirma que exista un formulario específico
rellenable, plazas disponibles o una solicitud completada.

## Recogida de datos personales (solo en memoria)

Tras localizar el portal, el sistema ofrece preparar los datos de la solicitud
(`recoger_datos=True`, activo en `crear_orquestador_prototipo`). No rellena ni envía
ningún formulario: solo los recoge y los confirma.

```mermaid
flowchart TD
    P["Portal localizado"] -->|"¿Quieres que te ayude? Sí"| A["Espera autorización"]
    A -->|"Sí claro"| D["Espera dato"]
    A -->|"Cualquier «no»"| P
    D -->|"Valor válido"| C["Espera confirmación"]
    D -->|"Saltar"| D
    C -->|"Sí"| D
    C -->|"No / otro valor"| D
    D -->|"Sin campos"| L["Datos listos"]
    L -->|"Borra mis datos"| P
```

Campos (en `datos.py`): nombre completo, DNI, teléfono y correo. Cada valor se valida con el
extractor (letra del DNI, formato de teléfono y correo) y se confirma por voz antes de aceptarlo.

Garantías:

- **Memoria solamente.** Los datos viven en la `Sesion` (fuera de su `repr`) y nunca se escriben
  en disco. Se borran al cancelar, al decir «borra mis datos», al empezar otra petición, al
  cerrar la sesión (`DELETE`) y al caducar por inactividad.
- **La autorización es literal.** Solo un sí inequívoco la concede; cualquier «no» en la frase
  la rechaza. BETO no interviene (una predicción `autorizar_*` no basta) y en los estados de
  dictado solo vigila la cancelación: el valor lo decide el campo esperado y su formato.
- **Registro.** Con `--depurar`, en los turnos de dictado el log no escribe ni la transcripción
  ni el texto, solo intención y confianza (`api.depuracion.sensible`).
- Los resúmenes finales no repiten los datos; solo la confirmación de cada valor los lee en voz alta.

## Pruebas

Desde la raíz del proyecto:

```bash
uv run pytest services/orchestrator/tests -v
```

Se comprueban aceptación contextual, rechazo, alternativas, ausencia de
ofertas, preferencias, ambigüedad, cancelación, sesiones independientes,
errores de modelos y cierre posterior de una convocatoria. Se prueban
también el margen entre tipos, fuente, vigencia y filtros del adaptador.
Las pruebas integradas simulan el 6, 10 y 18 de diciembre, la extracción
de preferencias, la aceptación explícita y el resultado del localizador
con HTTP e inferencia sustituidos por dobles.
Las pruebas son funcionales de control y no miden nuevamente la calidad
de los modelos reales.

## Ejecución con modelos reales

Se requiere el directorio BETO ajustado que exportó Colab (incluye pesos,
configuración de etiquetas y tokenizador), E5-small disponible en el entorno,
las dependencias de ambos modelos y los umbrales completos del benchmark.
El adaptador no usa el BETO base como sustituto del checkpoint entrenado.

```bash
PYTHONPATH=services/orchestrator/src:services/intent/src uv run --with-requirements datasets/recomendacion/requirements.txt python -m orquestador.demo \
  --checkpoint-beto models/BETO \
  --resumen-benchmark data/resumen_benchmark.json \
  --dispositivo-beto cpu
```

Si únicamente se dispone de las tablas de Colab, recuperar los valores
exactos con `print(resultados["e5"]["calibracion"]["umbral"], resultados["e5"]["calibracion"]["margen"])`
en el runtime original. Se pueden introducir los dos valores recuperados
mediante `--umbral-e5` y `--margen-e5` en lugar de `--resumen-benchmark`.
Las cifras del README están redondeadas.

La instantánea revisada el 7/12/2026 incluye la convocatoria del circo
con plazo publicado del 7 al 17 de diciembre y el portal del programa 4.
El recomendador bloquea esa oferta fuera de las fechas. El lector directo
debe poder acceder a ambos documentos desde el servidor de la demo; si no,
el sistema no entrega un portal como verificado. Consultar la [guía de
recuperación de artefactos](../../docs/artefactos_colab.md).

## Próximas fases

1. Validar BETO + E5 en el servidor con sus pesos completos, nuevas
   conversaciones y la configuración exacta de calibración.
2. Evaluar el extractor conectado con predicciones reales de BETO y STT.
3. Medir el dictado con NuExtract3 en el servidor con CUDA y transcripciones reales.
4. Gestionar los campos faltantes, confirmaciones, autorización de uso y
   almacenamiento por separado y formulario preparado sin envío definitivo.
5. Publicar una interfaz de servidor con sesiones autenticadas y conectar
   Android, STT y TTS. Evaluar el consumo y la latencia de extremo a extremo.

La fase actual no implementa persistencia de datos personales, envío de formularios,
consentimiento, autenticación ni concurrencia. No debe
presentarse como una inscripción real completa.
