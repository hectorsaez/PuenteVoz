#!/usr/bin/env bash
# Arranca PuenteVoz con un solo comando:  ./iniciar_servidor.sh
#
# 1. Pregunta el modo: 0 = pruebas, 1 = privado. Sin respuesta en 15 s, entra en pruebas.
#    También se puede indicar sin preguntar: PUENTEVOZ_MODO=1 ./iniciar_servidor.sh
# 2. Si Tailscale está conectado, publica el servidor por HTTPS en la tailnet.
# 3. Si faltan las claves de búsqueda en internet en .env, arranca sin ella.
# 4. Lanza el servidor de la app Android y la web (Ctrl+C para pararlo).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

ESPERA=15
modo="${PUENTEVOZ_MODO:-}"
if [[ -z "$modo" ]]; then
  echo "¿En qué modo arranco PuenteVoz?"
  echo "  0 = pruebas  (por defecto)"
  echo "  1 = privado  (no guarda datos sensibles de los usuarios)"
  read -r -t "$ESPERA" -p "Elige 0 o 1 [en $ESPERA s entra en pruebas]: " modo || true
  echo
fi

if [[ "$modo" == "1" ]]; then
  export PUENTEVOZ_MODO_PRIVADO=1
  echo "Modo elegido: PRIVADO."
else
  [[ -n "$modo" && "$modo" != "0" ]] && echo "Opción «$modo» no válida."
  export PUENTEVOZ_MODO_PRIVADO=0
  echo "Modo elegido: PRUEBAS."
fi

if command -v tailscale >/dev/null; then
  ./scripts/tailscale_https.sh >/dev/null && echo "Tailscale: HTTPS activo." \
    || echo "Aviso: no se pudo activar HTTPS con Tailscale; sigo sin él."
else
  echo "Aviso: Tailscale no está instalado; solo habrá acceso local."
fi

opciones=()
if ! grep -qE '^ANTHROPIC_API_KEY=.+' .env 2>/dev/null || ! grep -qE '^TAVILY_API_KEY=.+' .env 2>/dev/null; then
  echo "Aviso: faltan ANTHROPIC_API_KEY o TAVILY_API_KEY en .env; solo se usará el catálogo municipal."
  opciones+=(--sin-web)
fi

exec ./scripts/servidor_android.sh "${opciones[@]}" "$@"
