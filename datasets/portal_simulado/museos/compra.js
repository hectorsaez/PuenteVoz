// Clon de pruebas: compra de entradas con la misma estructura que la web real (vista el 18/12/2026).
// Paso 1: fecha en un calendario emergente y cantidades con una lista propia (.dropdown-ticket) → «Siguiente».
// Paso 2: horas en una tabla (#tcontenido); al tocar una, se aparta la plaza (prerreserva) → «Siguiente».
// Paso 3: datos personales y casilla de protección de datos (tapada, como la de iCheck) → «Siguiente» compra.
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
  const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
    "Noviembre", "Diciembre"];
  const INSTALACION = `CLON${String(M.c).padStart(2, "0")}`;
  const TOKEN = Math.random().toString(36).slice(2) + Date.now().toString(36);  // como la sesión de la web
  const estado = { paso: 1, cantidades: {}, hora: null };
  const euros = (n) => n.toFixed(2);
  const dosCifras = (n) => String(n).padStart(2, "0");
  const texto = (d) => `${dosCifras(d.getDate())}/${dosCifras(d.getMonth() + 1)}/${d.getFullYear()}`;
  const visible = (el, si) => { el.style.visibility = si ? "visible" : "hidden"; };

  function hoy() { const d = new Date(); d.setHours(0, 0, 0, 0); return d; }

  function leerFecha(t) {
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec((t || "").trim());
    if (!m) return null;
    const d = new Date(+m[3], +m[2] - 1, +m[1]);
    return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? d : null;
  }

  function diaValido(d) {
    return d && d >= hoy() && (!M.fechas || M.fechas.includes(texto(d)));  // eventos con días fijos
  }

  function opciones(select, valores) {
    select.innerHTML = valores.map((v) => `<option>${v}</option>`).join("");
  }

  function notificacion(mensaje) {
    const n = $("notificacion");
    n.textContent = mensaje;
    n.hidden = false;
    clearTimeout(notificacion.t);
    notificacion.t = setTimeout(() => { n.hidden = true; }, 4000);
  }

  // --- Cookies ---------------------------------------------------------------------------------------
  if (!/(^|;\s*)cookieControl=/.test(document.cookie)) $("gdpr-cookie-message").hidden = false;
  for (const id of ["gdpr-cookie-accept", "gdpr-cookie-advanced", "gdpr-cookie-reject"]) {
    $(id).addEventListener("click", () => {
      document.cookie = `cookieControl=${id === "gdpr-cookie-accept" ? "si" : "no"}; path=/`;
      $("gdpr-cookie-message").hidden = true;
    });
  }

  // --- Resumen y barra --------------------------------------------------------------------------------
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
    const conFecha = estado.paso >= 2;
    $("resumen-fecha").hidden = !conFecha;
    $("resumen-fecha-valor").textContent = conFecha ? `${$("desfecha").value}${estado.hora ? " " + estado.hora : ""}` : "";
  }

  function pasoCompleto() {
    if (estado.paso === 1) {
      return diaValido(leerFecha($("desfecha").value)) && totalEntradas() > 0 && M.tipos.every((t) => {
        const c = estado.cantidades[t.id] || 0;
        return c === 0 || (c >= t.minimo && c <= t.maximo);
      });
    }
    if (estado.paso === 2) return estado.hora !== null;
    return estado.paso === 3;  // se valida al pulsar «Siguiente», como en la web
  }

  function pintarBarra() {
    $("icen").textContent = TITULOS[estado.paso];
    visible($("iant"), estado.paso === 2 || estado.paso === 3);
    visible($("isig"), estado.paso !== 4 && pasoCompleto());
    for (let p = 1; p <= 4; p++) $(`c${p}`).hidden = p !== estado.paso;
    pintarResumen();
  }

  // --- Paso 1: tabla de entradas con su lista de cantidades -------------------------------------------
  function valoresDe(t) {
    const valores = [0];
    for (let c = Math.max(1, t.minimo); c <= t.maximo; c++) valores.push(c);
    return valores;
  }

  function pintarTabla() {
    estado.cantidades = {};
    estado.hora = null;
    $("formuprecio").innerHTML = `<table id="tablaprecios" class="tablenoresponsive tabla-tipos">
      <thead><tr><th>${M.cabecera_tipos}</th><th>Precio</th><th>Cantidad</th><th>Total</th></tr></thead>
      <tbody>${M.tipos.map((t, i) => `<tr class="GRUPOSUBGRUPO trtickets" id="key${M.c}W${i}">
        <td class="principal">${t.nombre}<br><input type="hidden" id="sg${i + 1}" value="1">${t.detalle}
          ${t.nota ? `<div class="nota">${t.nota}</div>` : ""}</td>
        <td class="secundario">${euros(t.precio)}</td>
        <td class="rayita relative"><input type="text" id="s${i + 1}" min="${t.minimo > 1 ? t.minimo : 0}"
          max="${t.maximo}" class="form-control numero" value="0" inputmode="numeric" aria-label="Cantidad ${t.nombre}">
          <div class="dropdown-ticket" style="display:none">${valoresDe(t).map((v) => `<div>${v}</div>`).join("")}</div></td>
        <td id="t${i + 1}">0.00 €</td></tr>`).join("")}</tbody>
      <tfoot><tr><th>Total</th><th></th><th id="st">0</th><th id="tt">0.00 €</th></tr></tfoot></table>`;
    const tabla = $("tablaprecios");
    tabla.addEventListener("focusin", (e) => {
      if (!e.target.classList.contains("numero")) return;
      e.target.closest("td").querySelector(".dropdown-ticket").style.display = "block";
      e.target.select();
    });
    tabla.addEventListener("mousedown", (e) => {
      const opcion = e.target.closest(".dropdown-ticket div");
      if (!opcion) return;
      e.preventDefault();
      const entrada = opcion.closest("td").querySelector(".numero");
      entrada.value = opcion.textContent;
      entrada.dispatchEvent(new Event("change", { bubbles: true }));
      opcion.parentElement.style.display = "none";
    });
    tabla.addEventListener("focusout", (e) => {
      if (!e.target.classList.contains("numero")) return;
      const entrada = e.target;
      setTimeout(() => {
        entrada.closest("td").querySelector(".dropdown-ticket").style.display = "none";
        let v = parseInt(entrada.value, 10);
        if (isNaN(v) || v < 0) v = 0;
        if (v !== 0) v = Math.min(Math.max(v, +entrada.min || 0), +entrada.max);
        entrada.value = v;
        calcula();
      }, 150);
    });
    tabla.addEventListener("change", (e) => { if (e.target.classList.contains("numero")) calcula(); });
    calcula();
  }

  function calcula() {
    let n = 0, importe = 0;
    M.tipos.forEach((t, i) => {
      const c = parseInt($(`s${i + 1}`).value, 10) || 0;
      estado.cantidades[t.id] = c;
      n += c; importe += c * t.precio;
      $(`t${i + 1}`).textContent = `${euros(c * t.precio)} €`;
    });
    $("st").textContent = n;
    $("tt").textContent = `${euros(importe)} €`;
    pintarBarra();
  }

  // Al cambiar el día, la web vuelve a pedir la tabla y deja las cantidades a cero.
  function cambiaTickets() {
    $("formuprecio").innerHTML = '<p class="cargando">Cargando resultados, espere unos instantes por favor...</p>';
    visible($("isig"), false);
    setTimeout(pintarTabla, 300);
  }

  // --- Calendario (como el daterangepicker de la web: dos meses, «Cancelar» y «Ok») --------------------
  let calendario = null, mesVisto = null, elegido = null;

  function tablaMes(anio, mes, lado) {
    const primero = new Date(anio, mes, 1);
    const inicio = new Date(primero);
    inicio.setDate(1 - ((primero.getDay() + 6) % 7));  // lunes
    let filas = "";
    for (let semana = 0; semana < 6; semana++) {
      filas += "<tr>";
      for (let d = 0; d < 7; d++) {
        const dia = new Date(inicio);
        dia.setDate(inicio.getDate() + semana * 7 + d);
        const clases = [];
        if (dia.getMonth() !== mes) clases.push("off", "ends");
        if (d >= 5) clases.push("weekend");
        if (+dia === +hoy()) clases.push("today");
        if (elegido && +dia === +elegido) clases.push("active");
        clases.push(diaValido(dia) ? "available" : "disabled");
        filas += `<td class="${clases.join(" ")}" data-fecha="${texto(dia)}">${dia.getDate()}</td>`;
      }
      filas += "</tr>";
    }
    return `<div class="drp-calendar ${lado}"><table class="table-condensed"><thead><tr>
      <th class="${lado === "left" ? "prev available" : ""}">${lado === "left" ? "‹" : ""}</th>
      <th colspan="5" class="month">${MESES[mes]} ${anio}</th>
      <th class="${lado === "right" ? "next available" : ""}">${lado === "right" ? "›" : ""}</th></tr>
      <tr>${["Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do"].map((d) => `<th>${d}</th>`).join("")}</tr></thead>
      <tbody>${filas}</tbody></table></div>`;
  }

  function pintarCalendario() {
    const sig = new Date(mesVisto.getFullYear(), mesVisto.getMonth() + 1, 1);
    calendario.innerHTML = tablaMes(mesVisto.getFullYear(), mesVisto.getMonth(), "left")
      + tablaMes(sig.getFullYear(), sig.getMonth(), "right")
      + '<div class="drp-buttons"><button type="button" class="cancelBtn btn">Cancelar</button>'
      + '<button type="button" class="applyBtn btn">Ok</button></div>';
  }

  function abrirCalendario() {
    if (calendario) return;
    elegido = leerFecha($("desfecha").value) || hoy();
    mesVisto = new Date(elegido.getFullYear(), elegido.getMonth(), 1);
    calendario = document.createElement("div");
    calendario.className = "daterangepicker single opensright show-calendar";
    calendario.addEventListener("mousedown", (e) => e.preventDefault());
    calendario.addEventListener("click", (e) => {
      const td = e.target.closest("td.available");
      if (td) { elegido = leerFecha(td.dataset.fecha); pintarCalendario(); return; }
      if (e.target.closest("th.prev")) mesVisto.setMonth(mesVisto.getMonth() - 1);
      else if (e.target.closest("th.next")) mesVisto.setMonth(mesVisto.getMonth() + 1);
      else if (e.target.closest(".cancelBtn")) return cerrarCalendario();
      else if (e.target.closest(".applyBtn")) {
        const nuevo = texto(elegido);
        cerrarCalendario();
        if (nuevo !== $("desfecha").value) { $("desfecha").value = nuevo; cambiaTickets(); }
        return;
      } else return;
      pintarCalendario();
    });
    $("desfecha").closest(".form-group").append(calendario);
    pintarCalendario();
  }

  function cerrarCalendario() {
    if (calendario) calendario.remove();
    calendario = null;
  }

  $("desfecha").addEventListener("click", abrirCalendario);
  $("desfecha").addEventListener("focus", abrirCalendario);
  document.addEventListener("mousedown", (e) => {
    if (calendario && !calendario.contains(e.target) && e.target !== $("desfecha")) cerrarCalendario();
  });
  $("desfecha").addEventListener("change", () => {  // escrita a mano
    const d = leerFecha($("desfecha").value);
    if (!diaValido(d)) { $("desfecha").value = texto(elegido || hoy()); return; }
    cerrarCalendario();
    cambiaTickets();
  });

  // --- Paso 2: horas ---------------------------------------------------------------------------------
  async function pintarFranjas() {
    $("tablero").innerHTML = '<p class="cargando">Cargando resultados, espere unos instantes por favor...</p>';
    const r = await fetch(`api/franjas.php?c=${M.c}&fecha=${encodeURIComponent($("desfecha").value)}&token=${TOKEN}`);
    const { franjas } = await r.json();
    const necesarias = totalEntradas();
    $("tablero").innerHTML = `<table class="tablenoresponsive" id="tcontenido"><tbody>${franjas.map((f) => {
      const id = `${INSTALACION}${f.hora}-${f.hora}`;
      if (f.libres < necesarias) return `<tr><th class="textoCentrado">${f.hora}</th><td class="rojo" id="${id}">${f.libres}</td></tr>`;
      const clase = estado.hora === f.hora ? "amarillo" : "verde cursor";
      return `<tr><th class="textoCentrado">${f.hora}</th><td class="${clase}" id="${id}"
        onclick="elijehora('${f.hora}-${f.hora}', '${INSTALACION}')">${f.libres}</td></tr>`;
    }).join("")}</tbody></table>`;
  }

  window.elijehora = async function (hora, instalacion) {
    const celda = $(instalacion + hora);
    if (!celda || celda.className === "amarillo") return;
    const r = await fetch("api/prerreserva.php", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ c: M.c, fecha: $("desfecha").value, hora: hora.split("-")[0], total: totalEntradas(), token: TOKEN }),
    });
    const { ok } = await r.json();
    if (!ok) { notificacion("Tope Alcanzado, elija otra hora"); return; }
    for (const td of document.querySelectorAll("#tcontenido td.amarillo")) td.className = "verde cursor";
    celda.className = "amarillo";
    estado.hora = hora.split("-")[0];
    pintarBarra();
  };

  // --- Paso 3: datos ---------------------------------------------------------------------------------
  const cuadro = $("cuadro-condiciones");
  cuadro.querySelector("ins").addEventListener("click", () => {
    $("condiciones").checked = !$("condiciones").checked;
    $("condiciones").dispatchEvent(new Event("change", { bubbles: true }));
  });
  $("condiciones").addEventListener("change", () => cuadro.classList.toggle("checked", $("condiciones").checked));

  // Datos que un evento de prueba exige además del email: «*» en la etiqueta, como el email.
  const CAMPO = { nombre: "nombre", apellidos: "apellidos", documento: "dni", direccion: "direccion",
    codigo_postal: "cp", localidad: "textolocalidad", provincia: "textoprovincia", movil: "movil" };
  for (const clave of M.obligatorios || []) {
    const etiqueta = document.querySelector(`label[for="${CAMPO[clave]}"]`);
    if (etiqueta && !etiqueta.textContent.startsWith("*")) etiqueta.textContent = "*" + etiqueta.textContent;
  }

  function datosFormulario() {
    const v = (id) => $(id).value.trim();
    return {
      email: v("email"), nombre: v("nombre"), apellidos: v("apellidos"),
      tipo_documento: v("tipdoc"), documento: v("dni"),
      tipo_via: v("codvia"), direccion: v("direccion"), codigo_postal: v("cp"),
      localidad: v("textolocalidad"), provincia: v("textoprovincia"), movil: v("movil"), pais: v("codpais"),
    };
  }

  async function validaFormulario() {
    for (const id of ["usuyaexiste", "textoalerta", "textogenerico", "error-datos"]) $(id).style.display = "none";
    const faltan = ["email", ...(M.obligatorios || []).map((k) => CAMPO[k])].filter((id) => !$(id).value.trim()
      || (id === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test($(id).value.trim())));
    document.querySelectorAll(".input2").forEach((el) => el.classList.remove("input2"));
    if (faltan.length) {
      faltan.forEach((id) => $(id).classList.add("input2"));
      $("textoalerta").style.display = "block";
      return;
    }
    if (!$("condiciones").checked) { $("textogenerico").style.display = "block"; return; }
    const r = await fetch("api/comprar.php", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        c: M.c, fecha: $("desfecha").value, hora: estado.hora, entradas: estado.cantidades, token: TOKEN,
        datos: datosFormulario(), proteccion_datos: $("condiciones").checked,
      }),
    });
    const respuesta = await r.json();
    if (!r.ok) {
      $("error-datos").textContent = respuesta.error;
      $("error-datos").style.display = "block";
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

  // --- Navegación ------------------------------------------------------------------------------------
  $("isig").querySelector("button").addEventListener("click", () => {
    if (!pasoCompleto()) return;
    if (estado.paso === 3) return void validaFormulario();
    estado.paso += 1;
    if (estado.paso === 2) pintarFranjas();
    pintarBarra();
  });
  $("iant").querySelector("button").addEventListener("click", () => {
    estado.paso -= 1;
    if (estado.paso === 1) estado.hora = null;
    if (estado.paso === 2) pintarFranjas();
    pintarBarra();
  });
  $("vaciar").addEventListener("click", () => {
    M.tipos.forEach((_, i) => { $(`s${i + 1}`).value = 0; });
    calcula();
  });

  $("aviso").textContent = M.aviso + (M.fechas ? ` Días con sesión: ${M.fechas.join(", ")}.` : "");
  $("desfecha").value = M.fechas ? M.fechas[0] : texto(hoy());
  opciones($("tipdoc"), M.tipos_documento);
  opciones($("codvia"), M.tipos_via);
  opciones($("codpais"), M.paises);
  pintarTabla();
})();
