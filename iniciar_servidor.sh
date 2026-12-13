#!/usr/bin/env bash
# Arranca PuenteVoz con un solo comando:  ./iniciar_servidor.sh
#
# 1. Pregunta el modo: 0 = pruebas, 1 = privado. Sin respuesta en 15 s, entra en pruebas.
# 2. Pregunta la red: 0 = Tailscale, 1 = red local. Sin respuesta en 15 s, usa Tailscale.
#    - Tailscale: HTTPS dentro de la tailnet (navegador, app nativa).
#    - Red local: fija la IP del portátil y abre el puerto por HTTPS solo a la misma red
#      (app PuenteVoz de android-webview).
# 3. Si faltan las claves de búsqueda en internet en .env, arranca sin ella.
#    El intérprete LLM local (Qwen) va activado si hay GPU; PUENTEVOZ_INTERPRETE=ninguno lo apaga.
# 4. Lanza el servidor (Ctrl+C para pararlo).
#
# Sin preguntar:  PUENTEVOZ_MODO=0|1  PUENTEVOZ_RED_OPCION=0|1  ./iniciar_servidor.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

ESPERA=15

# Pregunta con espera: elegir <variable> <pregunta> <texto 0> <texto 1>
elegir() {
  local -n respuesta=$1
  if [[ -z "$respuesta" ]]; then
    echo "$2"
    echo "  0 = $3  (por defecto)"
    echo "  1 = $4"
    read -r -t "$ESPERA" -p "Elige 0 o 1 [en $ESPERA s se usa 0]: " respuesta || true
    echo
  fi
  if [[ -n "$respuesta" && "$respuesta" != "0" && "$respuesta" != "1" ]]; then
    echo "Opción «$respuesta» no válida: uso 0."
    respuesta=0
  fi
  [[ -z "$respuesta" ]] && respuesta=0
  return 0
}

modo="${PUENTEVOZ_MODO:-}"
elegir modo "¿En qué modo arranco PuenteVoz?" \
  "pruebas" "privado  (no guarda datos sensibles de los usuarios)"
if [[ "$modo" == "1" ]]; then
  export PUENTEVOZ_MODO_PRIVADO=1
  echo "Modo elegido: PRIVADO."
else
  export PUENTEVOZ_MODO_PRIVADO=0
  echo "Modo elegido: PRUEBAS."
fi
echo

red="${PUENTEVOZ_RED_OPCION:-}"
elegir red "¿Por qué red se conectan los móviles?" \
  "Tailscale  (HTTPS en la tailnet; navegador o app nativa)" \
  "red local  (misma Wi-Fi; IP fija y app PuenteVoz)"
if [[ "$red" == "1" ]]; then
  export PUENTEVOZ_RED=lan
  echo "Red elegida: LOCAL (puerto abierto solo a la misma red)."
  ./scripts/ip_fija.sh || echo "Aviso: no se pudo fijar la IP; si cambia, habrá que recompilar la app."
else
  export PUENTEVOZ_RED=tailscale
  echo "Red elegida: TAILSCALE."
  if command -v tailscale >/dev/null; then
    ./scripts/tailscale_https.sh >/dev/null && echo "Tailscale: HTTPS activo." \
      || echo "Aviso: no se pudo activar HTTPS con Tailscale; sigo sin él."
  else
    echo "Aviso: Tailscale no está instalado; solo habrá acceso local."
  fi
fi

opciones=()
if ! grep -qE '^ANTHROPIC_API_KEY=.+' .env 2>/dev/null || ! grep -qE '^TAVILY_API_KEY=.+' .env 2>/dev/null; then
  echo "Aviso: faltan ANTHROPIC_API_KEY o TAVILY_API_KEY en .env; solo se usará el catálogo municipal."
  opciones+=(--sin-web)
fi

exec ./scripts/servidor_android.sh "${opciones[@]}" "$@"
