const extensionMunicipal = globalThis.browser ?? globalThis.chrome;
const normalizar = texto => texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

function palabras(texto) {
  const genericas = new Set(["celebracion", "intergeneracional", "mayores", "actividad", "actividades", "inscripcion", "valencia", "para"]);
  return new Set((normalizar(texto).match(/[a-z0-9]{4,}/g) || []).filter(p => !genericas.has(p)));
}
function coincide(nombre, texto) {
  const claves = palabras(nombre), presentes = palabras(texto);
  return claves.size > 0 && [...claves].filter(p => presentes.has(p)).length >= Math.min(2, claves.size);
}
function esVisible(el) {
  return el.getClientRects().length > 0 && getComputedStyle(el).visibility === "visible";
}
function textoFicha(boton) {
  const fila = boton.closest("tr");
  if (fila) return fila.innerText;
  const item = boton.id.match(/^(dataGrid(?:Destacados|Proximos):\d+:)/);
  if (!item) return "";
  let ficha = boton;
  for (let el = boton.parentElement; el && el.id !== "carruseles"; el = el.parentElement) {
    if (el.id.startsWith(item[1])) ficha = el;
  }
  return ficha.innerText;
}
function camposDeSolicitud(nombre) {
  const titulo = [...document.querySelectorAll("h1,h2,h3,h4,legend,.ui-panel-title,.ui-fieldset-legend,.ui-dialog-title,[role=heading]")]
    .find(el => esVisible(el) && /^solicitud avanzada de inscripcion\b/.test(normalizar(el.innerText.trim())));
  const actividad = [...document.querySelectorAll("tr")].some(el => esVisible(el) && coincide(nombre, el.innerText));
  if (!titulo || !actividad) return [];
  // El portal también incluye formularios de acceso y de consulta de inscripciones.
  const candidatos = [...document.querySelectorAll("form")].filter(esVisible).map(form =>
    [...form.querySelectorAll("input,select,textarea")].filter(el =>
      esVisible(el) && !el.disabled && !el.readOnly &&
      !["hidden", "password", "file", "submit", "button", "reset", "image", "search", "radio", "checkbox"].includes(el.type)
    ).map(el => {
      const referencias = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
      const etiqueta = el.labels?.[0]?.innerText || el.getAttribute("aria-label") ||
        referencias.map(id => document.getElementById(id)?.innerText || "").join(" ") ||
        el.closest("table")?.querySelector(".label")?.innerText || "";
      return etiqueta.replace(/\s+/g, " ").trim().slice(0, 100);
    }).filter(e => e && !/contrasena|captcha|localizador|usuario|solicitante$/.test(normalizar(e.replace(/\*$/, "").trim())))
  ).filter(campos => campos.some(e => /^nombre\b/.test(normalizar(e))) &&
    campos.some(e => /\b(?:nif|dni|telefono|correo)\b/.test(normalizar(e))));
  return candidatos.length === 1 ? [...new Set(candidatos[0])].slice(0, 40) : [];
}

function enlaceDeSolicitud(nombre) {
  const opciones = [...document.querySelectorAll("a[href]")].filter(enlace => {
    if (!esVisible(enlace) || !/^(?:abrir (?:el )?formulario|(?:ir al )?formulario de inscripcion|solicitud avanzada de inscripcion)$/.test(normalizar(enlace.innerText.trim()))) return false;
    const url = new URL(enlace.href);
    const ficha = enlace.closest("tr,article,.ui-panel-content");
    return url.origin === location.origin && url.pathname.startsWith("/apuntate-online/") &&
      !url.hash && url.href !== location.href && ficha && coincide(nombre, ficha.innerText);
  });
  return opciones.length === 1 ? opciones[0].href : null;
}

async function abrirActividad() {
  const trabajo = await extensionMunicipal.runtime.sendMessage({tipo: "actividad"});
  if (!trabajo) return;
  const {nombre} = trabajo;
  let enviada = trabajo.enviada, continuada = trabajo.continuada, categoriaPulsada = false;
  let terminada = false;
  function terminar(campos) {
    if (terminada) return;
    terminada = true;
    observador.disconnect();
    clearTimeout(temporizador);
    return extensionMunicipal.runtime.sendMessage({tipo: "resultado", campos});
  }
  async function revisar() {
    if (terminada) return;
    if (enviada) {
      const campos = camposDeSolicitud(nombre);
      if (campos.length) {
        await terminar(campos);
      } else if (!continuada) {
        const enlace = enlaceDeSolicitud(nombre);
        if (enlace) {
          continuada = true;
          if (await extensionMunicipal.runtime.sendMessage({tipo: "continuar"}) && !terminada) location.assign(enlace);
        }
      }
      return;
    }
    const fichas = [...document.querySelectorAll("#carruseles button,#listaCursos button,#carruseles a,#listaCursos a")].filter(b =>
      esVisible(b) && !b.disabled && /^(?:inscribirse|inscriure's)$/.test(normalizar(b.textContent.trim())) &&
      coincide(nombre, textoFicha(b)) &&
      (!b.href || b.getAttribute("href") === "#" || new URL(b.href).origin === location.origin));
    if (fichas.length === 1) {
      enviada = true;
      if (await extensionMunicipal.runtime.sendMessage({tipo: "entrada"}) && !terminada) fichas[0].click();
      else await terminar([]);
    } else if (!categoriaPulsada && fichas.length === 0) {
      const categorias = [...document.querySelectorAll("#zonaActividades .ui-selectbooleanbutton")]
        .filter(el => esVisible(el) && coincide(nombre, el.innerText));
      if (categorias.length === 1) {
        categoriaPulsada = true;
        if (!categorias[0].classList.contains("ui-state-active")) categorias[0].click();
      }
    }
  }
  const observador = new MutationObserver(revisar);
  const temporizador = setTimeout(() => terminar([]), 16000);
  observador.observe(document.body, {subtree: true, childList: true, attributes: true});
  await revisar();
}
abrirActividad();
