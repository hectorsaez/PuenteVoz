#!/usr/bin/env bash
# Servidor único de PuenteVoz para la app Android y la web (PWA).
#
# Usa la misma configuración que la versión web (`python -m api`): BETO + E5,
# prompt de Whisper, voz Piper y la web servida en "/". Las dos apps hablan con
# el mismo orquestador, en el mismo puerto y con el mismo token.
#
# Requisitos: .env con PUENTEVOZ_TOKEN, pesos en models/BETO (y models/E5-small)
# y la calibración en data/resumen_benchmark.json (ver docs/artefactos_colab.md).
#
# Variables opcionales en .env: PUENTEVOZ_HOST (por defecto 0.0.0.0, para que el
# móvil llegue por la red local) y PUENTEVOZ_PUERTO (por defecto 8000).
# Cualquier argumento extra se pasa a `python -m api` (p. ej. --sin-web, --stt turbo).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env ]]; then
  echo "Error: falta el archivo .env con PUENTEVOZ_TOKEN." >&2
  exit 1
fi

set -a
source .env
set +a

if [[ -z "${PUENTEVOZ_TOKEN:-}" ]]; then
  echo "Error: PUENTEVOZ_TOKEN está vacío en .env." >&2
  exit 1
fi

CHECKPOINT_BETO="models/BETO"
RESUMEN_BENCHMARK="data/resumen_benchmark.json"
for requisito in "$CHECKPOINT_BETO" "$RESUMEN_BENCHMARK"; do
  if [[ ! -e "$requisito" ]]; then
    echo "Error: falta $requisito (ver docs/artefactos_colab.md)." >&2
    exit 1
  fi
done

HOST="${PUENTEVOZ_HOST:-0.0.0.0}"
PUERTO="${PUENTEVOZ_PUERTO:-8000}"

fuser -k "$PUERTO/tcp" 2>/dev/null || true

cleanup() {
  echo -e "\nDeteniendo servidor PuenteVoz y liberando recursos..."
  fuser -k "$PUERTO/tcp" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Si Tailscale publica este puerto por HTTPS (scripts/tailscale_https.sh), muestra la URL.
if command -v tailscale >/dev/null && tailscale serve status 2>/dev/null | grep -q "127.0.0.1:$PUERTO"; then
  dominio="$(tailscale status --json 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
  if [[ -n "$dominio" ]]; then
    echo
    echo "HTTPS por Tailscale: https://$dominio/#t=$PUENTEVOZ_TOKEN"
    echo "Android (ConfigServidor.HOST): https://$dominio"
  fi
fi

PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared \
uv run --with-requirements datasets/voz/requirements_stt.txt \
       --with-requirements datasets/recomendacion/requirements.txt \
       --with "piper-tts>=1.3" --with huggingface_hub \
python -m api \
  --checkpoint-beto "$CHECKPOINT_BETO" \
  --resumen-benchmark "$RESUMEN_BENCHMARK" \
  --host "$HOST" \
  --port "$PUERTO" \
  "$@"
