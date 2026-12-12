#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

dependencias=(--with-requirements datasets/voz/requirements_stt.txt
              --with-requirements datasets/recomendacion/requirements.txt)
opciones=(--checkpoint-beto models/BETO
          --resumen-benchmark data/resumen_benchmark.json
          --modelo-e5-local models/E5-small
          --stt base --host 127.0.0.1 --port 8765 --sin-token --sin-web)

if [[ ${1:-} == --con-voz ]]; then
  shift
  dependencias+=(--with "piper-tts>=1.3")
else
  opciones+=(--sin-voz)
fi

export PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared
exec uv run "${dependencias[@]}" python -m api "${opciones[@]}" "$@"
