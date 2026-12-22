<p align="center">
  <img src="services/api/src/api/web/icono-192.png" alt="Icono de PuenteVoz" width="112">
</p>

<h1 align="center">PuenteVoz</h1>

<p align="center">
  <b>Un asistente de voz en castellano para que las personas mayores encuentren actividades y preparen su inscripción.</b><br>
  Proyecto final de Samsung Innovation Campus en la Universitat Politècnica de València (2026)
</p>

> **In English:** PuenteVoz is a Spanish-language voice assistant that helps older adults find local activities and draft their sign-up. It combines speech recognition, a fine-tuned intent classifier, semantic recommendation and a LoRA-adapted LLM.

## El problema

Muchas personas mayores saben qué actividad quieren hacer, pero dependen de un familiar para apuntarse por internet. PuenteVoz convierte ese trámite en una conversación:

> «Me gustaría hacer alguna actividad cultural»

El asistente pregunta lo que le falta (zona, horario), propone una actividad del catálogo municipal de València, responde dudas y, tras una confirmación explícita, ayuda a preparar un borrador de la solicitud. **El envío queda siempre en manos de la persona**, en el portal oficial.

## Cómo funciona

```mermaid
flowchart LR
    A[Voz o texto] --> B[Whisper<br>transcripción]
    B --> C[BETO<br>13 intenciones]
    C --> D[Orquestador<br>memoria de sesión]
    D --> E[E5-small<br>recomendación]
    D --> F[Reglas + Qwen2.5 LoRA<br>extracción de datos]
    E --> G[Respuesta<br>en texto y voz con Piper]
    F --> G
```

- **Conversación con contexto:** se puede cambiar de barrio, rechazar una propuesta o corregir un dato sin empezar de nuevo.
- **Recomendación con criterio:** si no hay una coincidencia fiable, no la fuerza.
- **Dictado verificado:** reglas para teléfono, DNI, correo y código postal, con un modelo de respaldo.
- **Privacidad:** en la configuración documentada, audio y transcripciones se procesan en memoria y la sesión ordinaria caduca tras diez minutos de inactividad.
- **Búsqueda web opcional:** Tavily y Claude, cuando el catálogo no cubre la petición.

## Resultados

| Qué medimos | Resultado |
|---|---|
| Clasificación de intenciones (BETO) | 87 de 89 frases de prueba (97,75 %) |
| Precisión del recomendador (E5-small) | 42 de 43 propuestas correctas |
| Cobertura del recomendador | 42 de 56 consultas con opción compatible (75 %) |
| Diálogos completos superados | 900 de 1.000; 160 de 200 en el conjunto reservado |
| Latencia mediana en conversaciones de dos turnos | 1,08 s* |

<sub>*Whisper Small y Qwen sobre una GPU NVIDIA T4, sin contar intervenciones humanas, red ni reproducción del audio.</sub>

Son pruebas de prototipo, con datos en buena parte sintéticos. **Todavía no se ha validado con personas mayores**, y ese es el siguiente paso.

## Tecnologías

**IA y NLP:** PyTorch, Transformers, Whisper, BETO, Multilingual E5, Qwen2.5 con LoRA, Piper, scikit-learn  
**Backend:** Python 3.12, FastAPI, Uvicorn, uv, pytest  
**Clientes:** aplicación web instalable (PWA), Android (Kotlin), extensión de navegador

## Decisiones de ingeniería

- **Un solo modelo base para dos tareas.** NuExtract3 era más exacto en dos de tres pruebas de dictado, pero junto al resto superaba los 6 GB de VRAM del equipo. Elegimos Qwen2.5 con LoRA y lo reutilizamos para interpretar y extraer.
- **Evaluar el recorrido entero.** Las pruebas con una ficha municipal real mostraron errores que no se veían midiendo cada modelo por separado.
- **Medir los límites.** Con dos GPU, el percentil 95 pasó de 1,89 s con 4 sesiones a 44,32 s con 100. Estudiamos generar la voz en el dispositivo para aliviar el servidor.

## Probarlo

Requisitos: Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/hectorsaez/PuenteVoz.git
cd PuenteVoz
uv sync
uv run pytest
```

Para el asistente por voz hacen falta además los pesos de BETO y E5-small, que **no se incluyen en el repositorio** ([cómo obtenerlos](docs/artefactos_colab.md)). Con ellos instalados:

```bash
bash scripts/servidor_pruebas_voz.sh --con-voz
```

y abre `http://localhost:8765`. Más opciones en la [guía del servidor](services/api/README.md).

## Documentación

- [Modelos integrados](docs/modelos.md)
- [Pruebas de diálogo](docs/evaluacion-dialogo-usuarios.md)
- [Guía de diseño accesible](docs/guia-diseno-accesible.md)
- [Módulos y desarrollo](docs/desarrollo.md)

## Equipo · Frente Samsung

| Persona | Aportación principal |
|---|---|
| **Héctor Sáez Montero** | Clasificador inicial, localización de páginas web, voz (reconocimiento y síntesis) en la web móvil, gestión temporal de datos personales |
| **Alberto Revert Martín** | BETO y E5-small, gestión del diálogo, formularios, experimentos de extracción y ajuste fino |
| **Rodrigo Vera Suárez** | App Android, intérprete local, búsqueda por proximidad, plazos y verificación del dictado |
