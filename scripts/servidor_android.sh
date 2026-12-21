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
#
# PUENTEVOZ_RED=lan (opción 1 de red en iniciar_servidor.sh) abre el puerto en la red local por HTTPS
# (PUENTEVOZ_PUERTO_LAN, por defecto 8000) con el certificado de scripts/certificado_lan.sh
# y solo acepta conexiones de la propia subred y de este equipo.
# Cualquier argumento extra se pasa a `python -m api` (p. ej. --sin-web, --stt turbo).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Si quien llama ya eligió el modo (p. ej. iniciar_servidor.sh), prevalece sobre .env.
# Lo que se fija al lanzar (p. ej. scripts/probar_clon_museos.sh o museos_web_real.sh) manda sobre el .env.
PRIORITARIAS=(PUENTEVOZ_MODO_PRIVADO PUENTEVOZ_CLON_MUSEOS PUENTEVOZ_MUSEOS_REAL PUENTEVOZ_INSCRIPCION PUENTEVOZ_RED
              PUENTEVOZ_HOST PUENTEVOZ_INTERPRETE PUENTEVOZ_GUARDAR_AUDIO PUENTEVOZ_CINES_ABC)
declare -A elegidas=()
for v in "${PRIORITARIAS[@]}"; do
  [[ -n "${!v+x}" ]] && elegidas[$v]="${!v}"
done
if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
for v in "${!elegidas[@]}"; do
  export "$v=${elegidas[$v]}"
done

if [[ -z "${PUENTEVOZ_TOKEN:-}" ]]; then
  echo "Configura PUENTEVOZ_TOKEN en .env o en el entorno para conectar Android." >&2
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
red=()
if [[ "${PUENTEVOZ_RED:-}" == "lan" ]]; then
  ./scripts/certificado_lan.sh
  HOST=0.0.0.0
  PUERTO="${PUENTEVOZ_PUERTO_LAN:-8000}"
  ip_lan="$(ip route get 1.1.1.1 | grep -oP 'src \K\S+')"
  subred="$(ip -4 -o addr show | awk -v ip="$ip_lan" '{split($4, a, "/"); if (a[1] == ip) print $4}' | head -1)"
  subred="$(python3 -c 'import ipaddress,sys; print(ipaddress.ip_interface(sys.argv[1]).network)' "$subred")"
  red=(--ssl-certfile data/certs/lan.crt --ssl-keyfile data/certs/lan.key
       --redes-permitidas "$subred,127.0.0.0/8"
       --url-movil "https://$ip_lan:$PUERTO" --ip-movil "$ip_lan (red local $subred)")
  echo "Red local: puerto $PUERTO abierto solo para $subred y este equipo."
fi

fuser -k "$PUERTO/tcp" 2>/dev/null || true

# La app PuenteVoz encuentra el servidor por mDNS aunque cambie la IP (scripts/anunciar_lan.py).
anunciador=
if [[ "${PUENTEVOZ_RED:-}" == "lan" ]]; then
  uv run --no-project --quiet --with "zeroconf>=0.132" python scripts/anunciar_lan.py \
    --ip "$ip_lan" --puerto "$PUERTO" &
  anunciador=$!
fi

cleanup() {
  echo -e "\nDeteniendo servidor PuenteVoz y liberando recursos..."
  [[ -n "$anunciador" ]] && kill "$anunciador" 2>/dev/null || true
  [[ -n "${clon_museos:-}" ]] && kill "$clon_museos" 2>/dev/null || true
  fuser -k "$PUERTO/tcp" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Todos los pesos de voz se guardan dentro del proyecto (models/ no se versiona).
export HF_HOME="$ROOT_DIR/models/huggingface"
export PUENTEVOZ_MODELOS_WHISPER="$ROOT_DIR/models/whisper"
# Si la voz de Piper ya está descargada, no se consulta Hugging Face al arrancar.
if [[ -d "$HF_HOME/hub/models--rhasspy--piper-voices/snapshots" ]]; then
  export HF_HUB_OFFLINE=1
fi

# Dirección con la que el móvil llega al servidor: Tailscale (HTTPS) o la red local (HTTP).
movil=()
if [[ ${#red[@]} -gt 0 ]]; then
  movil=("${red[@]}")
elif command -v tailscale >/dev/null && tailscale serve status 2>/dev/null | grep -q "127.0.0.1:$PUERTO"; then
  dominio="$(tailscale status --json 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
  ip="$(tailscale ip -4 2>/dev/null | head -1 || true)"
  [[ -n "$dominio" ]] && movil+=(--url-movil "https://$dominio")
  [[ -n "$ip" ]] && movil+=(--ip-movil "$ip (Tailscale)")
elif [[ "$HOST" == "0.0.0.0" ]]; then
  ip="$(ip route get 1.1.1.1 2>/dev/null | grep -oP 'src \K\S+' || true)"
  [[ -n "$ip" ]] && movil+=(--url-movil "http://$ip:$PUERTO" --ip-movil "$ip (red local)")
fi

# #evento de prueba: en modo pruebas se añaden al catálogo los eventos inventados de
# datasets/actividades/eventos_prueba.json (nunca en modo privado). Eliminar al terminar las pruebas.
catalogo=(--catalogo datasets/actividades/catalogo_cmapm.json)
if [[ "${PUENTEVOZ_MODO_PRIVADO:-0}" != "1" && -f datasets/actividades/eventos_prueba.json ]]; then
  mkdir -p data
  python3 -c 'import json,sys; json.dump(json.load(open(sys.argv[1]))+json.load(open(sys.argv[2])), open(sys.argv[3],"w"), ensure_ascii=False)' \
    datasets/actividades/catalogo_cmapm.json datasets/actividades/eventos_prueba.json data/catalogo_con_pruebas.json
  catalogo=(--catalogo data/catalogo_con_pruebas.json)
  echo "Modo pruebas: catálogo con $(python3 -c 'import json; print(len(json.load(open("datasets/actividades/eventos_prueba.json"))))') eventos de prueba."
fi

# Compra de entradas contra el clon local de museos: PUENTEVOZ_CLON_MUSEOS=1 (nunca en modo privado).
# Arranca scripts/clon_museos.py en 127.0.0.1:8765 y añade al catálogo los museos y los eventos de prueba.
extras_museos=()
if [[ "${PUENTEVOZ_CLON_MUSEOS:-0}" == "1" && "${PUENTEVOZ_MODO_PRIVADO:-0}" != "1" ]]; then
  uv run --offline --no-sync python scripts/clon_museos.py --puerto 8765 &
  clon_museos=$!
  mkdir -p data
  PYTHONPATH=services/intent/src uv run --offline --no-sync python scripts/catalogo_eventos_museos.py "${catalogo[1]}" data/catalogo_con_museos.json
  catalogo=(--catalogo data/catalogo_con_museos.json)
  extras_museos=(--clon-museos http://127.0.0.1:8765)
  echo "Modo pruebas: compra de entradas contra el clon de museos (http://127.0.0.1:8765)."
fi

# Compra de entradas en la web REAL de museos: PUENTEVOZ_MUSEOS_REAL=1 (nunca con el clon a la vez). Solo para una
# persona que quiere esas entradas y da sus propios datos: al elegir hora ya se apartan plazas de verdad.
if [[ "${PUENTEVOZ_MUSEOS_REAL:-0}" == "1" ]]; then
  if [[ "${PUENTEVOZ_CLON_MUSEOS:-0}" == "1" ]]; then
    echo "PUENTEVOZ_MUSEOS_REAL y PUENTEVOZ_CLON_MUSEOS no se pueden usar a la vez." >&2
    exit 1
  fi
  mkdir -p data
  PYTHONPATH=services/intent/src uv run --offline --no-sync python scripts/catalogo_eventos_museos.py "${catalogo[1]}" data/catalogo_con_museos_reales.json --sin-eventos
  catalogo=(--catalogo data/catalogo_con_museos_reales.json)
  extras_museos=(--museos-real)
  echo "ATENCIÓN: compra de entradas en la WEB REAL de museos (museosvalencia.omesa.es)."
fi

# Cines ABC (PUENTEVOZ_CINES_ABC=1, por defecto): «quiero ir al cine» lee la cartelera y las sesiones de su web
# y enseña la página de butacas de la sesión elegida. Solo lee: la persona elige butacas y paga ella misma.
extras_cine=()
if [[ "${PUENTEVOZ_CINES_ABC:-1}" == "1" ]]; then
  extras_cine=(--cines-abc)
  echo "Cines ABC: cartelera y sesiones de cinesabc.com (la persona elige butacas y paga en la web del cine)."
fi

# Audio de las pruebas (con permiso de quien habla): PUENTEVOZ_GUARDAR_AUDIO=1. Nunca en modo privado.
extras_audio=()
if [[ "${PUENTEVOZ_GUARDAR_AUDIO:-0}" == "1" ]]; then
  if [[ "${PUENTEVOZ_MODO_PRIVADO:-0}" == "1" ]]; then
    echo "Error: PUENTEVOZ_GUARDAR_AUDIO no se permite en modo privado." >&2
    exit 1
  fi
  extras_audio=(--guardar-audio)
fi

# Qwen comparte pesos para la interpretación y el dictado. CUDA usa cuantización NF4.
INTERPRETE="${PUENTEVOZ_INTERPRETE:-local}"
extras_llm=(--with-requirements datasets/extraccion/requirements_qwen.txt)
if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
  extras_llm+=(--with 'bitsandbytes>=0.51.0')
fi

# Inscripción desde el servidor (docs/plan-inscripcion-servidor.md): PuenteVoz abre la ficha, rellena
# y envía tras el «sí» final. no (por defecto) | simulado (portal de pruebas) | real (Ayuntamiento).
INSCRIPCION="${PUENTEVOZ_INSCRIPCION:-no}"
extras_inscripcion=()
# La compra de entradas (web real o clon de museos) también usa el navegador del servidor, aunque la
# inscripción municipal siga en «no».
if [[ "$INSCRIPCION" != "no" || "${PUENTEVOZ_MUSEOS_REAL:-0}" == "1" || "${PUENTEVOZ_CLON_MUSEOS:-0}" == "1" ]]; then
  extras_inscripcion=(--group inscripcion)
  export PLAYWRIGHT_BROWSERS_PATH="$PWD/models/playwright"
fi

PYTHONPATH=services/api/src:services/asr/src:services/intent/src:services/orchestrator/src:services/tts/src:shared \
uv run "${extras_inscripcion[@]}" --with-requirements datasets/voz/requirements_stt.txt \
       --with-requirements datasets/recomendacion/requirements.txt \
       --with "piper-tts>=1.3" --with huggingface_hub "${extras_llm[@]}" \
python -m api \
  --checkpoint-beto "$CHECKPOINT_BETO" \
  --resumen-benchmark "$RESUMEN_BENCHMARK" \
  "${catalogo[@]}" \
  --host "$HOST" \
  --port "$PUERTO" \
  "${movil[@]}" \
  "${extras_audio[@]}" \
  "${extras_museos[@]}" \
  "${extras_cine[@]}" \
  --interprete "$INTERPRETE" \
  --inscripcion "$INSCRIPCION" \
  "$@"
