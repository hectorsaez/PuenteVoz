// Lectura del portal municipal desde el navegador del SERVIDOR (Playwright).
// Reutiliza tal cual las funciones de la extensión del equipo (extension-municipal/portal.js),
// que Python inserta en el marcador de abajo, para que la extensión y el servidor reconozcan igual
// la ficha, los avisos y el formulario. Este fichero solo añade lo que la extensión no hacía:
// las casillas de declaración, el marcado de controles para rellenarlos, el botón de envío
// y la lectura del resultado.
(args) => {
  // Sin canal de extensión: abrirActividad() de portal.js termina sin hacer nada.
  const globalThis = {browser: {runtime: {sendMessage: async () => null}}};
  /*PORTAL_JS*/

  const limpio = t => (t || "").replace(/\s+/g, " ").trim();
  const MARCA = "data-pv-control";

  function fichasCoincidentes(nombre, centro) {
    // Mismo criterio que abrirActividad() de portal.js.
    return [...document.querySelectorAll("#carruseles button,#listaCursos button,#carruseles a,#listaCursos a")].filter(b =>
      esVisible(b) && !b.disabled && /^(?:inscribirse|inscriure's)$/.test(normalizar(b.textContent.trim())) &&
      coincideFicha(nombre, centro, textoFicha(b)) &&
      (!b.href || b.getAttribute("href") === "#" || new URL(b.href).origin === location.origin));
  }

  function etiquetasDe(form) {
    return [...form.querySelectorAll("input,select,textarea")].filter(el => {
      if (el.disabled || el.readOnly ||
          ["hidden", "password", "file", "submit", "button", "reset", "image", "search", "radio", "checkbox"].includes(el.type)) return false;
      const menu = el.tagName === "SELECT" && el.closest?.(".ui-selectonemenu");
      return esVisible(el) || (menu && esVisible(menu));
    }).map(el => [el, etiquetaDeCampo(el)]).filter(([, e]) => e);
  }

  // Los campos de un <form> descritos con el mismo criterio que camposDeSolicitud().
  function descritosDe(form) {
    return camposUnicos([[...form.querySelectorAll("input,select,textarea")].filter(el => {
      if (el.disabled || el.readOnly || !controlAdmitido(el)) return false;
      const menu = el.tagName === "SELECT" && el.closest?.(".ui-selectonemenu");
      return esVisible(el) || (menu && esVisible(menu));
    }).map(el => describirCampo(el)).filter(Boolean)]);
  }

  // El <form> cuyos campos son exactamente los que reconoce camposDeSolicitud().
  function formularioDeSolicitud(nombre, centro) {
    const campos = camposDeSolicitud(nombre, centro);
    if (!campos.length) return null;
    const clave = JSON.stringify(campos);
    const forms = [...document.querySelectorAll("form")].filter(f => esVisible(f) &&
      JSON.stringify(descritosDe(f)) === clave);
    return forms.length === 1 ? forms[0] : null;
  }

  function controles(form) {
    const lista = [];
    etiquetasDe(form).forEach(([el, etiqueta]) => {
      const opciones = el.tagName === "SELECT" ? [...el.options].map(o => limpio(o.text)).filter(Boolean) : [];
      lista.push({el, etiqueta, tipo: el.tagName === "SELECT" ? "lista" : "texto",
        obligatorio: el.required || el.getAttribute("aria-required") === "true" || /\*\s*$/.test(etiqueta), opciones});
    });
    // Casillas: declaraciones, condiciones y suscripciones. Se leen para preguntarlas una a una.
    [...form.querySelectorAll("input[type=checkbox]")].filter(el => !el.disabled && esVisible(el)).forEach(el => {
      const etiqueta = limpio(el.labels?.[0]?.innerText || el.getAttribute("aria-label") || el.closest("label")?.innerText);
      if (etiqueta) lista.push({el, etiqueta: etiqueta.slice(0, 300), tipo: "casilla",
        obligatorio: el.required || el.getAttribute("aria-required") === "true" || /\*\s*$/.test(etiqueta), opciones: []});
    });
    // Radios u otros controles sin etiqueta clara: el formulario no se puede completar con seguridad.
    const raros = [...form.querySelectorAll("input[type=radio],input[type=file]")].filter(esVisible).length;
    return {lista, raros};
  }

  function botonEnvio(form) {
    const botones = [...form.querySelectorAll("button,input[type=submit]")].filter(b =>
      esVisible(b) && !b.disabled && (b.type === "submit" || b.tagName === "BUTTON") &&
      /^(?:enviar(?: (?:la )?solicitud)?|presentar(?: (?:la )?solicitud)?|confirmar(?: (?:la )?inscripcion)?|inscribirme|enviar inscripcion)$/
        .test(normalizar(limpio(b.innerText || b.value))));
    return botones.length === 1 ? botones[0] : null;
  }

  function resultado() {
    const texto = limpio(document.body.innerText);
    const n = normalizar(texto);
    const exito = /\b(?:solicitud|inscripcion) (?:registrada|presentada|enviada|realizada|completada)\b/.test(n);
    const loc = texto.match(/localizador\s*:?\s*([A-Z0-9][A-Z0-9-]{3,30})/i);
    const errores = [...document.querySelectorAll(".ui-messages-error,.ui-message-error,[role=alert]")]
      .filter(esVisible).map(el => limpio(el.innerText)).filter(Boolean);
    return {exito, localizador: loc ? loc[1] : null, errores: errores.map(e => e.slice(0, 300))};
  }

  const {accion, nombre, centro} = args;
  if (accion === "estado") {
    const b = bloqueoVisible();
    const sinPlazas = /\bno quedan plazas\b|\bplazas agotadas\b|\bsin plazas\b/.test(normalizar(document.body.innerText));
    return {
      fichas: fichasCoincidentes(nombre, centro).length,
      bloqueo: b ? {bloqueo: b.bloqueo, texto: b.texto || null, boton: b.boton || null, informativo: !!b.informativo} : null,
      campos: camposDeSolicitud(nombre, centro),
      enlace: enlaceDeSolicitud(nombre, centro),
      sinPlazas,
      resultado: resultado(),
    };
  }
  if (accion === "pulsar_ficha") {
    const fichas = fichasCoincidentes(nombre, centro);
    if (fichas.length !== 1) return false;
    fichas[0].click();
    return true;
  }
  if (accion === "cerrar_aviso") {
    // Solo el control que bloqueoVisible() autoriza y solo si el aviso es el que se leyó al usuario.
    const b = bloqueoVisible();
    if (!b?.elemento || b.texto !== args.texto || b.boton !== args.boton) return false;
    b.elemento.click();
    return true;
  }
  if (accion === "marcar") {
    const form = formularioDeSolicitud(nombre, centro);
    if (!form) return null;
    form.querySelectorAll(`[${MARCA}]`).forEach(el => el.removeAttribute(MARCA));
    const {lista, raros} = controles(form);
    form.setAttribute(MARCA, "form");
    const envio = botonEnvio(form);
    if (envio) envio.setAttribute(MARCA, "enviar");
    return {
      raros,
      envio: !!envio,
      controles: lista.map(({el, ...c}, i) => { el.setAttribute(MARCA, String(i)); return c; }),
    };
  }
  if (accion === "resultado") return resultado();
  throw new Error("Acción desconocida: " + accion);
}
