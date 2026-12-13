#!/usr/bin/env bash
# Fija la IP del portátil en la red Wi-Fi actual para que la app PuenteVoz (WebView)
# siempre lo encuentre en la misma dirección.
#
#   ./scripts/ip_fija.sh            # fija la IP actual (si aún es automática)
#   ./scripts/ip_fija.sh --estado   # muestra la configuración
#   ./scripts/ip_fija.sh --deshacer # vuelve a la IP automática (DHCP)
#
# Solo cambia el perfil de NetworkManager de ESTA red: en otras redes el portátil sigue
# usando DHCP. Lo más robusto es además reservar esta IP en el router (DHCP estático),
# para que el router no se la dé a otro dispositivo.
set -euo pipefail

if ! command -v nmcli >/dev/null; then
  echo "Aviso: no hay NetworkManager (nmcli); no puedo fijar la IP. Resérvala en el router." >&2
  exit 0
fi

dispositivo="$(ip route get 1.1.1.1 2>/dev/null | grep -oP 'dev \K\S+' || true)"
conexion="$(nmcli -t -f NAME,DEVICE con show --active | awk -F: -v d="$dispositivo" '$2==d{print $1; exit}')"
if [[ -z "$dispositivo" || -z "$conexion" ]]; then
  echo "Error: no encuentro la conexión de red activa." >&2
  exit 1
fi

metodo="$(nmcli -g ipv4.method connection show "$conexion")"
actual="$(nmcli -g IP4.ADDRESS device show "$dispositivo" | head -1)"
puerta="$(nmcli -g IP4.GATEWAY device show "$dispositivo")"
dns="$(nmcli -g IP4.DNS device show "$dispositivo" | sed 's/ | /,/g')"
[[ -z "$dns" ]] && dns="$puerta"

case "${1:-}" in
  --estado)
    echo "Red: $conexion ($dispositivo) · método: $metodo · IP: $actual · puerta de enlace: $puerta"
    exit 0
    ;;
  --deshacer)
    nmcli connection modify "$conexion" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns ""
    nmcli device reapply "$dispositivo" >/dev/null
    echo "IP automática (DHCP) restablecida en «$conexion»."
    exit 0
    ;;
esac

if [[ "$metodo" == "manual" ]]; then
  echo "IP fija ya configurada en «$conexion»: $actual."
  exit 0
fi

nmcli connection modify "$conexion" ipv4.method manual ipv4.addresses "$actual" \
  ipv4.gateway "$puerta" ipv4.dns "$dns"
nmcli device reapply "$dispositivo" >/dev/null
echo "IP fijada en «$conexion»: $actual (puerta de enlace $puerta). Deshacer: ./scripts/ip_fija.sh --deshacer"
