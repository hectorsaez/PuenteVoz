// Clon de pruebas: compra de entradas en cuatro pasos (Museo de la Semana Santa Marinera y eventos de prueba).
(function () {
  "use strict";
  const M = window.MUSEO;
  const $ = (id) => document.getElementById(id);
  const TITULOS = {
    1: "Paso 1: Elija el número de entradas",
    2: "Paso 2: Elija el horario de visita",
    3: "Paso 3: Introduzca sus datos personales",
    4: "Paso 4: Versión para imprimir",
  };
  const estado = { paso: 1, cantidades: {}, hora: null };
  const euros = (n) => n.toFixed(2);

  function hoy() {
    const d = new Date();
    return [d.getDate(), d.getMonth() + 1, d.getFullYear()].map((n, i) => String(n).padStart(i < 2 ? 2 : 4, "0")).join("/");
  }

  function fechaValida(texto) {
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(texto.trim());
    if (!m) return false;
    const d = new Date(+m[3], +m[2] - 1, +m[1]);
    const cero = new Date(); cero.setHours(0, 0, 0, 0);
    const enSesion = !M.fechas || M.fechas.includes(texto.trim());  // eventos con días fijos
    return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 && d >= cero && enSesion;
  }

  function opciones(select, valores) {
    select.innerHTML = valores.map((v) => `<option>${v}</option>`).join("");
  }

  function totalEntradas() {
    return Object.values(estado.cantidades).reduce((a, b) => a + b, 0);
  }

  function pintarResumen() {
    const filas = [];
    let n = 0, importe = 0;
    for (const t of M.tipos) {
      const c = estado.cantidades[t.id] || 0;
      if (!c) continue;
      n += c; importe += c * t.precio;
      filas.push(`<tr><td>${c}</td><td>${t.nombre}</td><td>${euros(c * t.precio)}€</td></tr>`);
    }
    $("resumen-filas").innerHTML = filas.join("");
    $("resumen-n").textContent = n;
    $("resumen-total").textContent = euros(importe);
    $("total-cantidad").textContent = n || "";
    $("total-importe").textContent = `${euros(importe)} €`;
    const conFecha = estado.paso >= 3;
    $("resumen-fecha").hidden = !conFecha;
    $("resumen-fecha-valor").textContent = conFecha ? `${$("fecha").value}${estado.hora ? " " + estado.hora : ""}` : "";
  }

  function pasoCompleto() {
    if (estado.paso === 1) {
      return fechaValida($("fecha").value) && totalEntradas() > 0 && M.tipos.every((t) => {
        const c = estado.cantidades[t.id] || 0;
        return c === 0 || (c >= t.minimo && c <= t.maximo);
      });
    }
    if (estado.paso === 2) return estado.hora !== null;
    if (estado.paso === 3) return true; // se valida al pulsar «Siguiente», como en la web
    return false;
  }

  function pintarBarra() {
    $("titulo-paso").textContent = TITULOS[estado.paso];
    $("anterior").hidden = estado.paso === 1 || estado.paso === 4;
    $("siguiente").hidden = estado.paso === 4 || !pasoCompleto();
    for (let p = 1; p <= 4; p++) $(`paso-${p}`).hidden = p !== estado.paso;
    pintarResumen();
  }

  function pintarTipos() {
    $("cabecera-tipos").textContent = M.cabecera_tipos;
    $("tipos").innerHTML = M.tipos.map((t) => {
      const valores = [0];
      for (let c = t.minimo; c <= t.maximo; c++) valores.push(c);
      return `<tr>
        <td><label for="cantidad-${t.id}">${t.nombre}<br>${t.detalle}</label>${t.nota ? `<div class="nota">${t.nota}</div>` : ""}</td>
        <td>${euros(t.precio)}</td>
        <td><select id="cantidad-${t.id}" data-tipo="${t.id}">${valores.map((v) => `<option value="${v}">${v}</option>`).join("")}</select></td>
        <td id="total-${t.id}">0.00 €</td>
      </tr>`;
    }).join("");
    for (const sel of document.querySelectorAll("#tipos select")) {
      sel.addEventListener("change", () => {
        const t = M.tipos.find((x) => x.id === sel.dataset.tipo);
        estado.cantidades[t.id] = +sel.value;
        $(`total-${t.id}`).textContent = `${euros(+sel.value * t.precio)} €`;
        pintarBarra();
      });
    }
  }

  async function pintarFranjas() {
    $("fecha-fija").value = $("fecha").value;
    $("franjas").innerHTML = '<p class="cargando">Cargando resultados, espere unos instantes por favor...</p>';
    const r = await fetch(`api/franjas.php?c=${M.c}&fecha=${encodeURIComponent($("fecha").value)}`);
    const { franjas } = await r.json();
    const necesarias = totalEntradas();
    $("franjas").innerHTML = franjas.map((f) => {
      const libre = f.libres >= necesarias;
      const elegida = estado.hora === f.hora;
      const clase = elegida ? "elegida" : libre ? "libre" : "completa";
      return `<button type="button" role="radio" aria-checked="${elegida}" class="franja ${clase}"
        data-hora="${f.hora}" ${libre ? "" : "disabled"} aria-label="${f.hora}, ${f.libres} plazas libres">
        <span class="hora">${f.hora}</span><span class="plazas">${f.libres}</span></button>`;
    }).join("");
    for (const b of document.querySelectorAll(".franja:not([disabled])")) {
      b.addEventListener("click", () => { estado.hora = b.dataset.hora; pintarFranjas(); pintarBarra(); });
    }
  }

  function datosFormulario() {
    const v = (id) => $(id).value.trim();
    return {
      email: v("email"), nombre: v("nombre"), apellidos: v("apellidos"),
      tipo_documento: v("tipo-documento"), documento: v("documento"),
      tipo_via: v("tipo-via"), direccion: v("direccion"), codigo_postal: v("codigo-postal"),
      localidad: v("localidad"), provincia: v("provincia"), movil: v("movil"), pais: v("pais"),
    };
  }

  async function comprar() {
    const error = $("error-datos");
    error.hidden = true;
    const r = await fetch("api/comprar.php", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        c: M.c, fecha: $("fecha").value, hora: estado.hora, entradas: estado.cantidades,
        datos: datosFormulario(), proteccion_datos: $("proteccion").checked,
      }),
    });
    const respuesta = await r.json();
    if (!r.ok) {
      error.textContent = respuesta.error;
      error.hidden = false;
      return;
    }
    if (respuesta.pago) {
      location.assign(respuesta.pago);  // con importe: a la pasarela de pago
      return;
    }
    $("localizador").textContent = respuesta.localizador;
    $("visor").src = respuesta.pdf;
    $("descargar").href = respuesta.descarga;
    estado.paso = 4;
    pintarBarra();
  }

  // Eventos de prueba con entrada nominativa: sus datos obligatorios se marcan como el email («*» y required).
  const CAMPO = { nombre: "nombre", apellidos: "apellidos", documento: "documento", direccion: "direccion",
    codigo_postal: "codigo-postal", localidad: "localidad", provincia: "provincia", movil: "movil" };
  for (const clave of M.obligatorios || []) {
    const campo = $(CAMPO[clave]);
    const etiqueta = document.querySelector(`label[for="${CAMPO[clave]}"]`);
    if (!campo || !etiqueta) continue;
    campo.required = true;
    if (!etiqueta.textContent.startsWith("*")) etiqueta.textContent = "*" + etiqueta.textContent;
  }

  $("aviso").textContent = M.aviso + (M.fechas ? ` Días con sesión: ${M.fechas.join(", ")}.` : "");
  $("fecha").value = M.fechas ? M.fechas[0] : hoy();
  opciones($("tipo-documento"), M.tipos_documento);
  opciones($("tipo-via"), M.tipos_via);
  opciones($("pais"), M.paises);
  pintarTipos();
  $("fecha").addEventListener("input", () => {
    $("error-fecha").hidden = fechaValida($("fecha").value);
    $("error-fecha").textContent = M.fechas ? `Elija uno de los días con sesión: ${M.fechas.join(", ")}.`
      : "Escriba una fecha válida a partir de hoy (dd/mm/aaaa).";
    pintarBarra();
  });
  $("vaciar").addEventListener("click", () => {
    estado.cantidades = {};
    for (const sel of document.querySelectorAll("#tipos select")) sel.value = "0";
    for (const t of M.tipos) $(`total-${t.id}`).textContent = "0.00 €";
    pintarBarra();
  });
  $("siguiente").addEventListener("click", () => {
    if (!pasoCompleto()) return;
    if (estado.paso === 3) return void comprar();
    estado.paso += 1;
    if (estado.paso === 2) pintarFranjas();
    pintarBarra();
  });
  $("anterior").addEventListener("click", () => {
    estado.paso -= 1;
    if (estado.paso === 1) estado.hora = null;
    if (estado.paso === 2) pintarFranjas();
    pintarBarra();
  });
  pintarBarra();
})();
