#!/usr/bin/env bash
# Probar la compra de entradas de PuenteVoz contra el CLON de museos, en tu propio portátil.
#
#   ./scripts/probar_clon_museos.sh             PuenteVoz + clon; se usa en el navegador de este equipo
#   ./scripts/probar_clon_museos.sh --tienda    solo el clon, para ver la «web de museos» como una persona
#   ./scripts/probar_clon_museos.sh --tablet    PuenteVoz + clon para la app de la tablet (red local)
#
# El clon imita museosvalencia.omesa.es pero es local: no sale nada a internet, nada se compra de verdad y las
# compras se pierden al cerrar. Personas, correos y eventos de prueba son inventados. Guía: docs/probar-clon-museos.md
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

modo="navegador"
case "${1:-}" in
  --tienda) modo="tienda" ;;
  --tablet) modo="tablet" ;;
  "") ;;
  -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
  *) echo "Opción desconocida: $1 (usa --tienda, --tablet o nada)." >&2; exit 1 ;;
esac

if [[ "$modo" == "tienda" ]]; then
  echo "Abre en el navegador: http://127.0.0.1:8765/apps/tickets/index.php  (Ctrl+C para parar)"
  exec uv run --no-sync python scripts/clon_museos.py --puerto 8765
fi

# 1. Lo que hace falta y no está en git (docs/artefactos_colab.md).
falta=0
for requisito in models/BETO data/resumen_benchmark.json; do
  if [[ ! -e "$requisito" ]]; then
    echo "Falta $requisito: descárgalo como explica docs/artefactos_colab.md." >&2
    falta=1
  fi
done
[[ "$falta" == 1 ]] && exit 1

# 2. El navegador del servidor (Chromium de Playwright, dentro del proyecto). Solo la primera vez, con internet.
export PLAYWRIGHT_BROWSERS_PATH="$ROOT_DIR/models/playwright"
if ! ls "$PLAYWRIGHT_BROWSERS_PATH"/chromium* >/dev/null 2>&1; then
  echo "Instalando el Chromium de Playwright en models/playwright (solo esta vez)..."
  uv run --group inscripcion playwright install chromium
fi

# 3. Qwen es opcional: sin sus pesos, PuenteVoz funciona solo con sus reglas y BETO.
if [[ ! -d models/llm/qwen2.5-1.5b-instruct ]]; then
  echo "Sin los pesos de Qwen (models/llm/qwen2.5-1.5b-instruct): se prueba sin intérprete ni ayuda de dictado."
  export PUENTEVOZ_INTERPRETE=ninguno
  extras=(--sin-qwen-dictado)
else
  extras=()
fi

# 4. Un token solo para esta sesión si no tienes uno en .env.
if [[ -z "${PUENTEVOZ_TOKEN:-}" ]] && ! grep -qs '^PUENTEVOZ_TOKEN=' .env; then
  PUENTEVOZ_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
  export PUENTEVOZ_TOKEN
fi

export PUENTEVOZ_CLON_MUSEOS=1 PUENTEVOZ_MUSEOS_REAL=0 PUENTEVOZ_INSCRIPCION=simulado PUENTEVOZ_MODO_PRIVADO=0
if [[ "$modo" == "tablet" ]]; then
  export PUENTEVOZ_RED=lan
else
  export PUENTEVOZ_RED= PUENTEVOZ_HOST=127.0.0.1
fi

cat <<'EOF'

PuenteVoz contra el CLON de museos (nada es real). Cuando ponga «PuenteVoz listo», abre la dirección que
aparece con «#t=» y prueba, por ejemplo:
  «Quiero entradas para el museo de la Semana Santa Marinera» → «Sí» → «Sí» → «Dos» → «Mañana» →
  «A las once» → «Sí» → «maria punto garcia arroba gmail punto com» → «Sí» → «Sí» → «Sí»
  De pago (se para en la pasarela): «Quiero la visita nocturna a las Torres de Serranos».
La tienda del clon, como la vería una persona: http://127.0.0.1:8765/apps/tickets/index.php

EOF
exec ./scripts/servidor_android.sh "${extras[@]}"
