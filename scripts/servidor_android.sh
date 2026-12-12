#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

if [[ -z "${PUENTEVOZ_TOKEN:-}" ]]; then
  echo "Configura PUENTEVOZ_TOKEN en .env o en el entorno para conectar Android." >&2
  exit 1
fi

export PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared
exec uv run --with-requirements datasets/voz/requirements_stt.txt \
  --with-requirements datasets/recomendacion/requirements.txt \
  --with "piper-tts>=1.3" --with huggingface_hub \
  python -m api --checkpoint-beto models/BETO --resumen-benchmark data/resumen_benchmark.json \
  --host 0.0.0.0 --port 8000 "$@"
