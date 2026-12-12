#!/usr/bin/env bash
# Arranca PuenteVoz con un solo comando:  ./iniciar_servidor.sh
#
# 1. Si Tailscale está conectado, publica el servidor por HTTPS en la tailnet.
# 2. Si faltan las claves de búsqueda en internet en .env, arranca sin ella.
# 3. Lanza el servidor de la app Android y la web (Ctrl+C para pararlo).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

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
