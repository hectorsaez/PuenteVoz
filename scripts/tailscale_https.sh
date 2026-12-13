#!/usr/bin/env bash
# Publica el servidor de PuenteVoz por HTTPS dentro de la tailnet con `tailscale serve`.
#
#   ./scripts/tailscale_https.sh          # activa https://<equipo>.<tailnet>.ts.net → 127.0.0.1:PUERTO
#   ./scripts/tailscale_https.sh estado   # muestra la configuración actual
#   ./scripts/tailscale_https.sh apagar   # deja de publicar el puerto
#
# Solo es accesible desde dispositivos de la misma tailnet (no usa `funnel`).
# Requisitos previos (una vez):
#   1. Instalar Tailscale:     curl -fsSL https://tailscale.com/install.sh | sh
#   2. Iniciar sesión:         sudo tailscale up
#   3. Permitir usarlo sin sudo (opcional): sudo tailscale set --operator="$USER"
#   4. En el panel de Tailscale (DNS): activar MagicDNS y HTTPS Certificates.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
PUERTO="${PUENTEVOZ_PUERTO:-8000}"

if ! command -v tailscale >/dev/null; then
  echo "Error: Tailscale no está instalado." >&2
  echo "Instálalo con: curl -fsSL https://tailscale.com/install.sh | sh" >&2
  exit 1
fi

json="$(tailscale status --json 2>/dev/null || echo '{}')"
estado="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("BackendState",""))' <<<"$json" 2>/dev/null || true)"
if [[ "$estado" != "Running" ]]; then
  echo "Error: Tailscale no está conectado (estado: ${estado:-desconocido}). Ejecuta: sudo tailscale up" >&2
  exit 1
fi
dominio="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' <<<"$json")"

case "${1:-activar}" in
  estado)
    tailscale serve status
    exit 0
    ;;
  apagar)
    tailscale serve --https=443 off
    echo "Publicación HTTPS desactivada."
    exit 0
    ;;
  activar) ;;
  *)
    echo "Uso: $0 [activar|estado|apagar]" >&2
    exit 2
    ;;
esac

if ! tailscale serve --bg "$PUERTO"; then
  echo >&2
  echo "No se pudo activar 'tailscale serve'. Revisa:" >&2
  echo "  - Permisos: ejecuta 'sudo tailscale set --operator=\$USER' o usa sudo." >&2
  echo "  - Que MagicDNS y HTTPS Certificates estén activados en el panel de Tailscale." >&2
  exit 1
fi

echo
echo "PuenteVoz publicado en la tailnet: https://$dominio/ → http://127.0.0.1:$PUERTO"
if [[ -n "${PUENTEVOZ_TOKEN:-}" ]]; then
  echo "Web en el móvil:       https://$dominio/#t=$PUENTEVOZ_TOKEN"
fi
echo "Android (ConfigServidor.HOST): https://$dominio"
echo
echo "Consejo: pon PUENTEVOZ_HOST=127.0.0.1 en .env para que el servidor solo sea accesible por Tailscale."
