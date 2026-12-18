#!/usr/bin/env bash
# Lanzador (icono del escritorio): compra de entradas de museos en la WEB REAL (museosvalencia.omesa.es).
#   1) Comprobar la web real sin tocar nada: llega hasta ver las horas y se para (no aparta ni compra).
#   2) Arrancar el servidor para la tablet con la web real (PUENTEVOZ_MUSEOS_REAL=1): ahí al elegir hora ya se
#      aparta una plaza de verdad y el «sí» final compra de verdad. Solo con los datos de quien va a ir.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

pausa() { echo; read -r -p "Pulsa Intro para cerrar esta ventana." _; }

echo "PuenteVoz · entradas de museos en la WEB REAL (museosvalencia.omesa.es)"
echo
echo "  1) Comprobar la web real sin tocar nada (hasta ver las horas)"
echo "  2) Arrancar el servidor para la tablet con la web real"
echo "  3) Salir"
echo
read -r -p "Elige 1, 2 o 3: " opcion

case "$opcion" in
  1)
    read -r -p "Día a comprobar (dd/mm/aaaa, Intro = mañana): " dia
    PLAYWRIGHT_BROWSERS_PATH=models/playwright uv run --offline --no-sync --group inscripcion \
      python scripts/probar_museos_real.py ${dia:+--dia "$dia"} 2>&1 | grep -v -i "warn"
    pausa
    ;;
  2)
    echo
    echo "ATENCIÓN: con esto PuenteVoz compra en la web real."
    echo " - Al elegir la hora ya se aparta una plaza de verdad (dura más de media hora)."
    echo " - El «sí» final compra de verdad: solo con los datos de la persona que va a ir."
    echo " - En la pasarela de pago se para: la tarjeta la pone siempre la persona."
    echo " - Si PuenteVoz no puede confirmar la compra, mira el correo antes de repetirla."
    echo
    read -r -p "Escribe SÍ para arrancar: " confirmacion
    if [[ "$confirmacion" != "SÍ" && "$confirmacion" != "SI" && "$confirmacion" != "sí" && "$confirmacion" != "si" ]]; then
      echo "No se arranca nada."
      pausa
      exit 0
    fi
    PUENTEVOZ_MUSEOS_REAL=1 PUENTEVOZ_CLON_MUSEOS=0 PUENTEVOZ_INSCRIPCION=simulado PUENTEVOZ_RED=lan \
      ./scripts/servidor_android.sh
    pausa
    ;;
  *)
    exit 0
    ;;
esac
