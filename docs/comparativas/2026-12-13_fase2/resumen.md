# Comparativa de configuraciones

### Banco «tablet»

| Config | Éxito | Acc. indebidas | Regresiones | p50 ms | p95 ms | Turnos LLM | p95 LLM ms | VRAM MiB | contexto | conversacion | peticion | plazo | seguridad | stt | ubicacion |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 64% | 0 | 0 | 6.0 | 12.8 | 0/61 | 0.0 | 879 | 1/1 | 1/1 | 4/4 | 4/4 | 1/1 | 1/10 | 4/4 |
| A | 64% | 0 | 0 | 6.2 | 13.2 | 0/61 | 0.0 | 879 | 1/1 | 1/1 | 4/4 | 4/4 | 1/1 | 1/10 | 4/4 |
| B | 76% | 0 | 0 | 6.6 | 753.9 | 14/61 | 776.7 | 2602 | 1/1 | 1/1 | 4/4 | 4/4 | 1/1 | 4/10 | 4/4 |
| A+B | 76% | 0 | 0 | 6.4 | 771.2 | 13/61 | 781.6 | 2602 | 1/1 | 1/1 | 4/4 | 4/4 | 1/1 | 4/10 | 4/4 |

