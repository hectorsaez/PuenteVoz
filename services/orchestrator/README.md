# Orquestador de PuenteVoz — fase 1

## Objetivo

Conectar el clasificador BETO y el recomendador E5-small mediante un gestor
conversacional determinista. Recibe texto ya transcrito, conserva el contexto
por sesión y se detiene al aceptar una actividad. El localizador de formularios
y NuExtract3 se conectarán en la fase siguiente.

No es un nuevo modelo de IA: la elección de qué módulo invocar depende de
la intención, de las transiciones permitidas y de los controles de aplicación.
Los modelos se cargan una vez y se reutilizan entre intervenciones.

## Flujo y estados

```mermaid
flowchart TD
    A["Inicio"] -->|"Solicitar actividad"| B["BETO + E5-small"]
    B -->|"Propuesta válida"| C["Esperar aceptación"]
    B -->|"Abstención"| D["Esperar preferencia"]
    D -->|"Nueva petición/preferencia"| B
    C -->|"Rechazar / otra"| B
    C -->|"Aceptar explícitamente"| E["Revalidar disponibilidad"]
    E -->|"No disponible"| D
    E -->|"Disponible"| F["Actividad aceptada"]
    F --> G["Traspaso al localizador pendiente"]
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
`siguiente_modulo`. Este último solo toma el valor
`localizador_formulario` tras una aceptación explícita y revalidación; el
traspaso contiene los datos públicos de la actividad. No se envían nombres
personales, DNI, dirección particular, contraseñas ni datos bancarios.

El extractor de requisitos está disponible en `services/intent/src/extractor.py`,
pero todavía no está conectado al gestor. Los filtros estructurados
implementados son municipio, centro, ID de centro, fecha, edad, precio máximo,
modalidad, horario y accesibilidad. Un filtro desconocido (por ejemplo
`idioma`) produce abstención en vez de omitirse. Esto no resuelve todavía
la extracción de requisitos explícitos desde texto libre.

## Pruebas

Desde la raíz del proyecto:

```bash
uv run pytest services/orchestrator/tests -v
```

Se comprueban aceptación contextual, rechazo, alternativas, ausencia de
ofertas, preferencias, ambigüedad, cancelación, sesiones independientes,
errores de modelos y cierre posterior de una convocatoria. Se prueban
también el margen entre tipos, fuente, vigencia y filtros del adaptador.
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

En la instantánea del 4/12/2026 deben rechazarse todas las actividades
porque no existen inscripciones abiertas verificadas. Comprobar la
convocatoria del circo durante su plazo anunciado antes de la demo.

## Próximas fases

1. Validar BETO + E5 en el servidor con sus pesos completos, nuevas
   conversaciones y la configuración exacta de calibración.
2. Conectar y validar el extractor de preferencias y requisitos.
3. Implementar localización y validación del formulario real de la
   actividad aceptada, y conectar NuExtract3.
4. Gestionar los campos faltantes, confirmaciones, autorización de uso y
   almacenamiento por separado y formulario preparado sin envío definitivo.
5. Publicar una interfaz de servidor con sesiones autenticadas y conectar
   Android, STT y TTS. Evaluar el consumo y la latencia de extremo a extremo.

La fase 1 no implementa persistencia de datos personales, envío de formularios,
consentimiento, navegación web, autenticación ni concurrencia. No debe
presentarse como una inscripción real completa.
