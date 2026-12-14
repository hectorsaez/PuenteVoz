#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

dependencias=(--with-requirements datasets/voz/requirements_stt.txt
              --with-requirements datasets/recomendacion/requirements.txt)
opciones=(--checkpoint-beto models/BETO
          --resumen-benchmark data/resumen_benchmark.json
          --modelo-e5-local models/E5-small
          --host 127.0.0.1 --port 8765 --sin-token --sin-web)

if [[ ${1:-} == --con-voz ]]; then
  shift
  dependencias+=(--with "piper-tts>=1.3")
else
  opciones+=(--sin-voz)
fi

argumentos=("$@")
modelo_stt=
dispositivo=auto
stt_cpu=0
usar_nuextract3=1
nuextract3_mlx=0
haces=1
for ((i = 0; i < $#; i++)); do
  case ${argumentos[i]} in
    --stt) modelo_stt=${argumentos[i + 1]:-}; i=$((i + 1)) ;;
    --stt=*) modelo_stt=${argumentos[i]#--stt=} ;;
    --dispositivo) dispositivo=${argumentos[i + 1]:-}; i=$((i + 1)) ;;
    --dispositivo=*) dispositivo=${argumentos[i]#--dispositivo=} ;;
    --haces) haces=${argumentos[i + 1]:-}; i=$((i + 1)) ;;
    --haces=*) haces=${argumentos[i]#--haces=} ;;
    --stt-cpu) stt_cpu=1 ;;
    --sin-nuextract3) usar_nuextract3=0 ;;
    --nuextract3-mlx) nuextract3_mlx=1 ;;
    --) break ;;
  esac
done

if [[ $nuextract3_mlx == 1 ]]; then
  if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
    echo "ERROR: --nuextract3-mlx requiere un Mac con Apple Silicon." >&2
    exit 1
  fi
  dependencias+=(--with 'mlx-vlm==0.6.1')
fi

if [[ -z $modelo_stt ]]; then
  modelo_stt=auto
  if [[ $dispositivo == auto && $stt_cpu == 0 && $haces == 1 && $(uname -s) == Darwin && $(uname -m) == arm64 ]]; then
    modelo_stt=turbo-mlx
  fi
  opciones+=(--stt "$modelo_stt")
fi
if [[ $modelo_stt == turbo-mlx ]]; then
  dependencias+=(--with 'mlx-whisper==0.4.3; sys_platform == "darwin" and platform_machine == "arm64"')
elif [[ $dispositivo != cpu ]] && command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
  dependencias+=(--index https://download.pytorch.org/whl/cu128)
  if [[ $usar_nuextract3 == 1 && $nuextract3_mlx == 0 && -f "${PUENTEVOZ_ADAPTADOR_NUEXTRACT3:-models/NuExtract3/adaptador}/adapter_model.safetensors" ]]; then
    dependencias+=(--with-requirements datasets/extraccion/requirements_nuextract3.txt)
  fi
fi

export PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared
exec uv run "${dependencias[@]}" python -m api "${opciones[@]}" "$@"
