#!/usr/bin/env bash
# Certificado HTTPS propio para servir PuenteVoz en la red local.
#
#   ./scripts/certificado_lan.sh                 # crea o reutiliza el certificado para la IP actual
#   ./scripts/certificado_lan.sh --nuevo         # fuerza un certificado nuevo (con la misma clave)
#   ./scripts/certificado_lan.sh --clave-nueva   # cambia también la clave: hay que recompilar la app
#
# Sin HTTPS, ni el navegador ni el WebView del móvil permiten usar el micrófono.
# El certificado es autofirmado. La app PuenteVoz (android-webview) confía solo en su CLAVE pública
# (huella SHA-256 de la clave), no en el certificado ni en la IP: la clave se crea una vez y se
# conserva, así que la app sigue funcionando aunque cambie la red y se renueve el certificado.
# La huella, la URL inicial y el token se escriben en android-webview/puentevoz.properties.
# Todo se guarda en data/certs/ (no se versiona).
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
if [[ "${1:-}" == "--clave-nueva" || ! -f "$KEY" ]]; then
  mkdir -p "$DIR"
  [[ -f "$KEY" ]] && cp "$KEY" "$DIR/lan.key.$(date +%Y%m%d-%H%M%S).anterior"
  (umask 077; openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out "$KEY")
  echo "Clave nueva en $KEY: hay que recompilar la app PuenteVoz."
  nuevo=1
fi
[[ -f "$CRT" ]] || nuevo=1
if [[ $nuevo == 0 ]]; then
  if ! openssl x509 -in "$CRT" -noout -ext subjectAltName 2>/dev/null | grep -q "IP Address:$ip\b"; then
    echo "La IP ha cambiado ($ip): renuevo el certificado (misma clave; la app sigue valiendo)."
    nuevo=1
  elif ! openssl x509 -in "$CRT" -noout -checkend $((30*24*3600)) >/dev/null; then
    echo "El certificado caduca en menos de 30 días: genero uno nuevo."
    nuevo=1
  fi
fi

if [[ $nuevo == 1 ]]; then
  mkdir -p "$DIR"
  umask 077
  openssl req -x509 -key "$KEY" -days 825 -out "$CRT" -subj "/CN=PuenteVoz red local" \
    -addext "subjectAltName=IP:$ip,DNS:$(hostname).local,DNS:localhost,IP:127.0.0.1" \
    -addext "basicConstraints=critical,CA:FALSE" \
    -addext "extendedKeyUsage=serverAuth" 2>/dev/null
  chmod 600 "$KEY"
  echo "Certificado creado para $ip en $CRT."
fi

# Huella de la clave pública (SubjectPublicKeyInfo en DER), la que comprueba la app.
huella="$(openssl pkey -in "$KEY" -pubout -outform DER | openssl dgst -sha256 -r | cut -d' ' -f1 | tr a-f A-F)"
if [[ -d android-webview ]]; then
  {
    echo "# Generado por scripts/certificado_lan.sh. No se versiona: contiene el token."
    echo "# URL inicial: la app guarda la última que funcionó y, si cambia la red, busca el servidor."
    echo "puentevoz.url=https://$ip:$PUERTO/"
    echo "puentevoz.token=${PUENTEVOZ_TOKEN:-}"
    echo "puentevoz.clave_sha256=$huella"
  } > "$PROPS"
  chmod 600 "$PROPS"
fi

echo "IP: $ip  ·  puerto: $PUERTO  ·  huella de la clave: ${huella:0:16}…"
