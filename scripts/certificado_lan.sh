#!/usr/bin/env bash
# Certificado HTTPS propio para servir PuenteVoz en la red local.
#
#   ./scripts/certificado_lan.sh            # crea o reutiliza el certificado para la IP actual
#   ./scripts/certificado_lan.sh --nuevo    # fuerza uno nuevo
#
# Sin HTTPS, ni el navegador ni el WebView del móvil permiten usar el micrófono.
# El certificado es autofirmado: la app PuenteVoz (android-webview) confía solo en él
# comparando su huella SHA-256, que este script escribe en android-webview/puentevoz.properties
# junto con la URL y el token. Se guarda en data/certs/ (no se versiona).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
PUERTO="${PUENTEVOZ_PUERTO_LAN:-8000}"
DIR=data/certs
CRT="$DIR/lan.crt"
KEY="$DIR/lan.key"
PROPS=android-webview/puentevoz.properties

ip="$(ip route get 1.1.1.1 2>/dev/null | grep -oP 'src \K\S+' || true)"
if [[ -z "$ip" ]]; then
  echo "Error: no se encontró la IP de la red local (¿estás conectado a la Wi-Fi?)." >&2
  exit 1
fi

nuevo=0
[[ "${1:-}" == "--nuevo" ]] && nuevo=1
[[ -f "$CRT" && -f "$KEY" ]] || nuevo=1
if [[ $nuevo == 0 ]]; then
  if ! openssl x509 -in "$CRT" -noout -ext subjectAltName 2>/dev/null | grep -q "IP Address:$ip\b"; then
    echo "La IP ha cambiado ($ip): genero un certificado nuevo."
    nuevo=1
  elif ! openssl x509 -in "$CRT" -noout -checkend $((30*24*3600)) >/dev/null; then
    echo "El certificado caduca en menos de 30 días: genero uno nuevo."
    nuevo=1
  fi
fi

if [[ $nuevo == 1 ]]; then
  mkdir -p "$DIR"
  umask 077
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 825 \
    -keyout "$KEY" -out "$CRT" -subj "/CN=PuenteVoz red local" \
    -addext "subjectAltName=IP:$ip,DNS:$(hostname).local,DNS:localhost,IP:127.0.0.1" \
    -addext "basicConstraints=critical,CA:FALSE" \
    -addext "extendedKeyUsage=serverAuth" 2>/dev/null
  chmod 600 "$KEY"
  echo "Certificado creado para $ip en $CRT."
fi

huella="$(openssl x509 -in "$CRT" -noout -fingerprint -sha256 | cut -d= -f2 | tr -d ':')"
if [[ -d android-webview ]]; then
  {
    echo "# Generado por scripts/certificado_lan.sh. No se versiona: contiene el token."
    echo "puentevoz.url=https://$ip:$PUERTO/"
    echo "puentevoz.token=${PUENTEVOZ_TOKEN:-}"
    echo "puentevoz.cert_sha256=$huella"
  } > "$PROPS"
  chmod 600 "$PROPS"
fi

echo "IP: $ip  ·  puerto: $PUERTO  ·  huella SHA-256: ${huella:0:16}…"
