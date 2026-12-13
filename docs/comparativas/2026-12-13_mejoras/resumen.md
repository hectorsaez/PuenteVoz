# Comparativa de configuraciones

### Banco «tablet»

| Config | Éxito | Acc. indebidas | Regresiones | p50 ms | p95 ms | Turnos LLM | p95 LLM ms | VRAM MiB | contexto | conversacion | peticion | plazo | proximidad | recomendacion | seguridad | stt | ubicacion |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 85% | 0 | 0 | 5.1 | 13.1 | 0/80 | 0.0 | 879 | 1/1 | 1/1 | 4/4 | 4/4 | 2/2 | 6/6 | 1/1 | 5/10 | 4/4 |
| A | 85% | 0 | 0 | 4.9 | 12.9 | 0/80 | 0.0 | 879 | 1/1 | 1/1 | 4/4 | 4/4 | 2/2 | 6/6 | 1/1 | 5/10 | 4/4 |
| B | 85% | 0 | 0 | 5.2 | 727.4 | 7/80 | 1408.5 | 2602 | 1/1 | 1/1 | 4/4 | 4/4 | 2/2 | 6/6 | 1/1 | 5/10 | 4/4 |
| A+B | 85% | 0 | 0 | 5.2 | 721.9 | 7/80 | 1156.0 | 2602 | 1/1 | 1/1 | 4/4 | 4/4 | 2/2 | 6/6 | 1/1 | 5/10 | 4/4 |

