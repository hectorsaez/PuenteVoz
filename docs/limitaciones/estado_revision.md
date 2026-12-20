# Cierre de alcance · 19 de diciembre de 2026

1. [Consumo y memoria](fase1/energia/README.md). Prueba en T4 completada hasta el fallo a 3 GiB. El mínimo físico sigue abierto.
2. Concurrencia cerrada para las condiciones descritas en [2.5 v2](fase25/kaggle_v2/README.md).
3. [Arquitectura híbrida](fase3/kaggle/README.md) con [prueba de voz en Apple](fase3/safari/README.md). Sin acceso a Galaxy. No atribuir una ventaja específica a Samsung.
4. [Cronología](fase4/Linea_temporal.html). Los precedentes justifican el diseño. No está medido el aumento de autonomía de personas mayores. Auditoría 4.3 aplazada.
5. [Validación de reglas](fase5/validacion/README.md). Qwen no cambió las asignaciones en los dos bancos de desarrollo.
6. [Escenarios económicos](fase6/README.md). Presentar umbrales de viabilidad. No hay validación de demanda, contratación ni disposición a pagar.

Se completaron la [prueba de carga 3.5](fase35/kaggle/README.md) y la [estimación económica 6.5](fase65/README.md). Ningún escenario alcanzó el objetivo del 95 % de turnos correctos en dos segundos. El [simulador de la fase 7](fase7/simulador.html) separa las mediciones de las proyecciones económicas.

**[Fase 7.5 · Ráfagas extremas](fase75/kaggle/README.md)**. El 20 de diciembre se midieron hasta 256 solicitudes en el mismo instante. Con dos T4, delegar toda la voz redujo el P95 un 73,6 % en consultas sencillas y un 10,0 % cuando todas requerían Qwen. Son ráfagas de un turno con cola previa. La fase 3.5 distribuye los inicios a lo largo de cada minuto.
