#!/usr/bin/env bash
# Lanzador (icono del escritorio): compra de entradas de museos en la WEB REAL (museosvalencia.omesa.es).
# El registro del servidor se guarda en data/registros/ (fuera de git) con los pasos de la compra.
#   1) Comprobar la web real sin tocar nada: llega hasta ver las horas y se para (no aparta ni compra).
#   2) Arrancar el servidor para la tablet con la web real (PUENTEVOZ_MUSEOS_REAL=1): ahí al elegir hora ya se
#      aparta una plaza de verdad y el «sí» final compra de verdad. Solo con los datos de quien va a ir.
#   3) Como 2, en modo pruebas (--depurar y PUENTEVOZ_GUARDAR_AUDIO=1): guarda también lo dicho y el audio.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

pausa() { echo; read -r -p "Pulsa Intro para cerrar esta ventana." _; }

echo "PuenteVoz · entradas de museos en la WEB REAL (museosvalencia.omesa.es)"
echo
echo "  1) Comprobar la web real sin tocar nada (hasta ver las horas)"
echo "  2) Arrancar el servidor para la tablet con la web real"
echo "  3) Igual que 2, en modo pruebas: el registro guarda también lo que se dice y el audio de cada turno"
echo "  4) Salir"
echo
read -r -p "Elige 1, 2, 3 o 4: " opcion

case "$opcion" in
  1)
    read -r -p "Día a comprobar (dd/mm/aaaa, Intro = mañana): " dia
    PLAYWRIGHT_BROWSERS_PATH=models/playwright uv run --offline --no-sync --group inscripcion \
      python scripts/probar_museos_real.py ${dia:+--dia "$dia"} 2>&1 | grep -v -i "warn"
    pausa
    ;;
  2|3)
    extras=()
    if [[ "$opcion" == "3" ]]; then
      echo
      echo "Modo pruebas: el registro y data/audio_pruebas/ guardarán lo que se diga, también los datos dictados."
      echo "Solo con permiso de quien habla. Bórralos al terminar las pruebas."
      extras=(--depurar)
      export PUENTEVOZ_GUARDAR_AUDIO=1
    fi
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
    mkdir -p data/registros
    registro="data/registros/museos-web-real-$(date +%Y-%m-%d_%H%M%S).log"  # fuera de git; sin --depurar no lleva lo dicho
    PUENTEVOZ_MUSEOS_REAL=1 PUENTEVOZ_CLON_MUSEOS=0 PUENTEVOZ_INSCRIPCION=simulado PUENTEVOZ_RED=lan \
      PUENTEVOZ_MODO_PRIVADO=0 ./scripts/servidor_android.sh "${extras[@]}" 2>&1 | tee "$registro"
    echo "Registro guardado en $registro"
    pausa
    ;;
  *)
    exit 0
    ;;
esac
