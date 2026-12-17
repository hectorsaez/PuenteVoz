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
function coincideFicha(nombre, centro, texto) {
  const clave = valor => normalizar(valor).replace(/[^a-z0-9]+/g, " ").trim();
  if (!coincide(nombre, texto)) return false;
  if (!centro) return true;
  const sede = clave(centro);
  return texto.split(/[\r\n|–—]|\s+-\s+/).map(clave).some(parte =>
    parte === sede || parte.replace(/^(?:centro(?: municipal)?(?: de mayores)?|sede|lugar) /, "") === sede);
}
function esVisible(el) {
  return el.getClientRects().length > 0 && getComputedStyle(el).visibility === "visible";
}

function obligatorio(el, etiqueta = etiquetaDeCampo(el)) {
  return el.required || el.hasAttribute?.("required") || el.getAttribute("aria-required") === "true" ||
    el.labels?.[0]?.classList?.contains("required") || el.labels?.[0]?.classList?.contains("ui-state-required") ||
    /^\s*\*|\*\s*$/.test(etiqueta) ||
    (!/\b(?:no (?:obligatori[oa]|requerid[oa])|opcional)\s*\)?$/i.test(etiqueta) &&
      /\b(?:obligatori[oa]|requerid[oa]|required)\s*\)?$/i.test(etiqueta));
}

function describirCampo(el, etiqueta = etiquetaDeCampo(el)) {
  if (!etiqueta) return null;
  const tipo = el.tagName === "SELECT" ? "select" : el.tagName === "TEXTAREA" ? "textarea" : el.type;
  return {etiqueta: obligatorio(el, etiqueta) && !/^\s*\*|\*\s*$/.test(etiqueta) ? etiqueta.slice(0, 98) + " *" : etiqueta,
    tipo: ["email", "tel", "number", "date", "textarea", "select", "checkbox", "radio", "file"].includes(tipo) ? tipo : "text"};
}

function controlAdmitido(el) {
  return !["hidden", "password", "submit", "button", "reset", "image", "search"].includes(el.type) &&
    (!["radio", "checkbox", "file"].includes(el.type) || obligatorio(el));
}

function camposUnicos(candidatos) {
  return candidatos.length === 1 ? [...new Map(candidatos[0].map(c => [c.etiqueta, c])).values()].slice(0, 40) : [];
}

function camposDeFormularioDirecto(nombre, centro) {
  const texto = el => normalizar(el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
  const encabezados = [...document.querySelectorAll("h1,h2,h3,h4")].filter(esVisible);
  const rotulos = encabezados.map(texto);
  const prueba = location.origin === "https://saludaalsol.com";
  if (rotulos.some(t => /^(?:fin de plazo|(?:pre)?inscripcion cerrada|inscripcions tancades)$/.test(t))) return [];
  const coincideActividad = prueba
    ? rotulos.some(t => /^¿?quieres probar una clase(?: de yoga)?\??$/.test(t))
    : encabezados.some(el => coincideFicha(nombre, centro, el.innerText || el.textContent));
  if (!coincideActividad) return [];
  if (location.origin === "https://inscripciones.torrent.es" &&
      ![...document.querySelectorAll("a[href],button")].some(el => esVisible(el) && !el.disabled &&
        el.getAttribute("aria-disabled") !== "true" && /^reservar ahora$/.test(texto(el)))) return [];
  const candidatos = [...document.querySelectorAll("form")].flatMap(form => {
    const marco = form.closest(".em-booking-form,.em-booking,[role=dialog],section") || form;
    if (!(prueba ? esVisible(form) : /\b(?:formulario de registro|datos de la persona solicitante)\b/.test(texto(marco))) ||
        form.querySelector("input[type=password]")) return [];
    // Torrent incluye el formulario en la página, dentro del diálogo de reserva.
    // Leer sus etiquetas permite mostrar la ficha sin pulsar el botón del portal.
    const campos = [...form.querySelectorAll("input,select,textarea")].filter(el => {
      const oculto = el.closest("[hidden],[aria-hidden=true]");
      return !el.disabled && !el.readOnly && (!prueba || esVisible(el)) &&
        (!oculto || oculto === form || !form.contains(oculto)) &&
        controlAdmitido(el);
    }).map(el => describirCampo(el, prueba ? etiquetaDeClaseDePrueba(el) : etiquetaDeCampo(el))).filter(Boolean);
    return campos.some(c => /\b(?:nombre|nom|apellidos)\b/.test(normalizar(c.etiqueta))) &&
      campos.some(c => (prueba ? /^(?:movil|telefono)\b/ : /\b(?:nif|dni|telefono|correo|email)\b/).test(normalizar(c.etiqueta)))
      ? [campos] : [];
  });
  return camposUnicos(candidatos);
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
// Datos de tarjeta: PuenteVoz no los lee, no los dicta y no los escribe. El pago lo hace la persona.
const PAGO_CAMPO = /\b(?:tarjeta|numero de (?:la )?tarjeta|titular de la tarjeta|cvv2?|cvc2?|csc|caducidad|vencimiento|codigo de seguridad)\b/;
const PAGO_PAGINA = /\b(?:pasarela de pago|pago con tarjeta|pago seguro|datos de (?:la )?tarjeta|introduzca (?:los datos de )?su tarjeta)\b/;
function campoDePago(el, etiqueta = "") {
  return /^cc-/.test(el.getAttribute?.("autocomplete") || "") || PAGO_CAMPO.test(normalizar(etiqueta));
}
function paginaDePago() {
  if ([...document.querySelectorAll("input,select")].some(el => esVisible(el) &&
      campoDePago(el, el.labels?.[0]?.innerText || el.getAttribute?.("aria-label") || el.getAttribute?.("placeholder") || ""))) return true;
  return [...document.querySelectorAll("h1,h2,h3,legend")].some(el => esVisible(el) &&
    PAGO_PAGINA.test(normalizar(el.innerText || el.textContent || "")));
}

function etiquetaDeCampo(el) {
  const referencias = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
  const local = el.closest?.(".ui-selectonemenu,.ui-selectonebutton,[id$=':panelccInputText'],.ui-field") ??
    el.closest?.("td")?.previousElementSibling;
  const texto = el.labels?.[0]?.innerText || el.getAttribute("aria-label") ||
    referencias.map(id => document.getElementById(id)?.innerText || "").join(" ") ||
    local?.querySelector?.("label,.label")?.innerText || local?.innerText ||
    el.getAttribute("placeholder") || ({email: "Correo electrónico", tel: "Teléfono"})[el.type] || "";
  const etiqueta = texto.replace(/\s+/g, " ").trim().slice(0, 100);
  if (!etiqueta || campoDePago(el, etiqueta) || /\b(?:contrasena|captcha|localizador|usuario|iban)\b|^solicitante$/.test(
    normalizar(etiqueta.replace(/\*$/, "").trim()))) return "";
  return etiqueta;
}

function etiquetaDeClaseDePrueba(el) {
  const etiqueta = el.tagName === "TEXTAREA" ? "Mensaje" : etiquetaDeCampo(el);
  if (!/^(?:nombre(?: y apellidos)?|movil|telefono(?: movil)?|mensaje)\s*\*?$/i.test(normalizar(etiqueta))) return "";
  return etiqueta;
}

function camposDeSolicitud(nombre, centro) {
  const titulos = [...document.querySelectorAll("h1,h2,h3,h4,legend,.ui-panel-title,.ui-fieldset-legend,.ui-dialog-title,[role=heading],[id$='_title'],strong,b")]
    .filter(el => esVisible(el) && /^(?:solicitud avanzada de inscripcion|sollicitud avancada d.inscripcio)\b/.test(
      normalizar(el.innerText.trim())));
  const tituloDocumento = /^(?:solicitud avanzada de inscripcion|sollicitud avancada d.inscripcio)\b/.test(
    normalizar((document.title || "").trim()));
  if (!titulos.length && !tituloDocumento) return [];
  const actividadEnResumen = [...document.querySelectorAll("tr")].some(el => esVisible(el) && coincideFicha(nombre, centro, el.innerText));
  const actividadEnEncabezado = [...document.querySelectorAll("h1,h2,h3,h4,legend,.ui-panel-title,.ui-fieldset-legend,[role=heading]")]
    .some(el => esVisible(el) && coincideFicha(nombre, centro, el.innerText));
  const ligados = new Set(titulos.map(t => t.closest?.("form")).filter(Boolean));
  const paneles = new Set(titulos.map(t => t.closest?.(
    "section,fieldset,[role=dialog],.ui-dialog,.ui-panel,.ui-fieldset")).filter(Boolean));
  const candidatos = [...document.querySelectorAll("form")].filter(form => {
    if (!esVisible(form) || (ligados.size && !ligados.has(form))) return false;
    // Algunos portales dejan el nombre de la actividad junto al título, fuera de <form>.
    const relacionados = [...paneles].filter(panel => panel.contains(form) && esVisible(panel));
    if (paneles.size && !ligados.has(form) && !relacionados.length) return false;
    const actividadEnPanel = relacionados.some(panel => coincideFicha(nombre, centro, panel.innerText || ""));
    if (!actividadEnResumen && !actividadEnEncabezado && !actividadEnPanel &&
        !coincideFicha(nombre, centro, form.innerText || "")) return false;
    if (form.querySelector && [...form.querySelectorAll("input[type=password]")].some(esVisible)) return false;
    return true;
  }).map(form => [...form.querySelectorAll("input,select,textarea")].filter(el => {
    if (el.disabled || el.readOnly || !controlAdmitido(el)) return false;
    const menu = el.tagName === "SELECT" && el.closest?.(".ui-selectonemenu");
    return esVisible(el) || (menu && esVisible(menu));
  }).map(el => describirCampo(el)).filter(Boolean)).filter(campos =>
    campos.some(c => /\b(?:nombre|nom|apellidos)\b/.test(normalizar(c.etiqueta))) &&
    campos.some(c => /\b(?:nif|dni|telefono|correo|email)\b/.test(normalizar(c.etiqueta))));
  return camposUnicos(candidatos);
}

function enlaceDeSolicitud(nombre, centro) {
  const opciones = [...document.querySelectorAll("a[href]")].filter(enlace => {
    if (!esVisible(enlace) || !/^(?:abrir (?:el )?formulario|(?:ir al )?formulario de inscripcion|solicitud avanzada de inscripcion)$/.test(normalizar(enlace.innerText.trim()))) return false;
    const url = new URL(enlace.href);
    const ficha = enlace.closest("tr,article,.ui-panel-content");
    return url.origin === location.origin && url.pathname.startsWith("/apuntate-online/") &&
      !url.hash && url.href !== location.href && ficha && coincideFicha(nombre, centro, ficha.innerText);
  });
  return opciones.length === 1 ? opciones[0].href : null;
}

function destinoDeInscripcion(script) {
  // PrimeFaces publica el destino de la ficha en scriptUrlCurso al responder al clic.
  const llamadas = [...script.matchAll(/\bopenURL\(\s*(['"])([^'"\\\s]+)\1\s*,\s*(['"])_parent\3\s*\)/g)];
  if (llamadas.length !== 1) return null;
  const actual = new URL(location.href);
  if (!URL.canParse(llamadas[0][2], actual)) return null;
  const destino = new URL(llamadas[0][2], actual);
  return destino.origin === actual.origin && !destino.username && !destino.password && !destino.hash &&
    /^\/apuntate-online\/[a-z0-9_-]+\.xhtml$/i.test(destino.pathname) && destino.pathname !== actual.pathname
    ? destino.href : null;
}

const limpiarAviso = texto => (texto || "").replace(/\s+/g, " ").trim();

function avisoInformativoDeRequisitos(texto) {
  return /\binformacion muy importante\b/.test(texto) &&
    /\bimprescindible\b.{0,100}\bcorreo electronico\b/.test(texto) &&
    /\bmayor de 60 anos\b/.test(texto) && /\bempadronad[oa]\b/.test(texto) &&
    /\bjubilad[oa] o pensionista\b/.test(texto) &&
    !/\b(?:declaro|certifico|consiento|acepto|confirmo|enviar|firmar|pagar|pago|registro|declara|politica de privacidad)\b/.test(texto);
}

function cierreAvisoRequisitos(dialogo, original, informativo) {
  // La X se autoriza solo en el diálogo cuya configuración pública se verificó.
  if (!informativo || dialogo.id !== "dlgInformacionCurso" || original.length > 420 ||
      [...dialogo.querySelectorAll("input:not([type=hidden]),textarea,select")].some(esVisible)) return null;
  const cierres = [...dialogo.querySelectorAll(".ui-dialog-titlebar > a.ui-dialog-titlebar-close")].filter(el =>
    esVisible(el) && el.getAttribute("href") === "#" &&
    !el.getAttribute("onclick") && !el.getAttribute("formaction") &&
    /^(?:close|cerrar|tancar)$/i.test(el.getAttribute("aria-label") || ""));
  if (cierres.length !== 1) return null;
  return {bloqueo: "aviso", informativo: true, texto: original, boton: "Cerrar aviso", elemento: cierres[0], dialogo};
}

function bloqueoVisible() {
  const candidatos = [...document.querySelectorAll(
    "[role=dialog],.ui-dialog,.ui-confirm-dialog,[aria-modal=true]"
  )].filter(el => esVisible(el) && el.getAttribute("aria-hidden") !== "true");
  for (const dialogo of candidatos) {
    const original = limpiarAviso(dialogo.querySelector?.(".ui-dialog-content,.ui-confirm-dialog-message,[data-contenido-aviso]")?.innerText
      || dialogo.innerText);
    const texto = normalizar(original);
    if ([...dialogo.querySelectorAll("input[type=password]")].some(esVisible)) return {bloqueo: "identificacion"};
    if (/\b(?:captcha|recaptcha|soy humano|no soy un robot)\b/.test(texto)) return {bloqueo: "verificacion"};
    if (candidatos.length === 1) {
      // Algunos diseños colocan el título fuera del cuerpo; no se pierde al leerlo.
      const marco = normalizar(limpiarAviso(dialogo.innerText));
      const informativo = avisoInformativoDeRequisitos(texto) || avisoInformativoDeRequisitos(marco);
      if (informativo) {
        const cierre = cierreAvisoRequisitos(dialogo, original, informativo);
        if (cierre) return cierre;
        return {bloqueo: "aviso", informativo: true};
      }
    }
    const botones = [...dialogo.querySelectorAll("button,a,input[type=button],input[type=submit],[role=button]")]
      .filter(el => esVisible(el) && !el.disabled);
    const rotulo = el => limpiarAviso(el.innerText || el.value || el.textContent);
    const avanzar = botones.filter(el => /^(?:aceptar|acceptar|continuar|confirmar)$/i.test(rotulo(el)));
    const condicion = /\b(?:condiciones de (?:uso|acceso)|terminos y condiciones|politica de privacidad|consentimiento|acepto|he leido)\b/.test(texto);
    if (!texto || (!condicion && !avanzar.length)) continue;
    const aviso = {bloqueo: condicion ? "condicion" : "aviso"};
    // Solo una continuación explícita de lectura en un diálogo previo al formulario.
    // No se interpreta el texto como instrucciones ni se aprueban pagos, registro,
    // declaraciones, cesiones de datos, verificaciones o envíos.
    const diceQueMuestra = /\b(?:ver|mostrar|visualizar|consultar|acceder (?:al|a l|a el))\b.{0,42}\bformulari[oa]\b/.test(texto);
    const riesgo = /\b(?:enviar|envio|submit|firma[rs]?|paga[rs]?|pago|tasas?|registrarse|crear (?:una )?cuenta|password|contrase[nñ]a|marketing|publicidad|politica de privacidad|tratamiento de datos|autorizo|declaro|acepto recibir|suscripci[oó]n)\b/.test(texto);
    const otrosControles = [...dialogo.querySelectorAll("input:not([type=hidden]):not([type=button]),textarea,select")]
      .some(esVisible);
    const soloSalida = botones.every(el => avanzar.includes(el) || /^(?:cancelar|cerrar|volver|no)$/i.test(rotulo(el)));
    if (candidatos.length === 1 && avanzar.length === 1 && original.length <= 420 &&
        avanzar[0].tagName === "BUTTON" && avanzar[0].getAttribute("type") === "button" &&
        !avanzar[0].getAttribute("formaction") && !avanzar[0].href &&
        diceQueMuestra && !riesgo && !otrosControles && soloSalida) {
      return {...aviso, texto: original, boton: rotulo(avanzar[0]), elemento: avanzar[0], dialogo};
    }
    return aviso;
  }
  return null;
}

async function abrirActividad() {
  const trabajo = await extensionMunicipal.runtime.sendMessage({tipo: "actividad"});
  if (!trabajo) return;
  const {nombre, centro} = trabajo;
  if (trabajo.directo) {
    const campos = camposDeFormularioDirecto(nombre, centro);
    return extensionMunicipal.runtime.sendMessage({tipo: "resultado", campos, fallo: campos.length ? null : "campos_no_verificados"});
  }
  let enviada = trabajo.enviada, continuada = trabajo.continuada, categoriaPulsada = false;
  let terminada = false, avisoEnviado = null, temporizador;
  let ofrecido = null, aplicado = false;
  let entrada, esperaNavegacion, navegacionEsperada = false;
  extensionMunicipal.runtime.onMessage?.addListener((msg, _emisor, responder) => {
    if (msg.tipo !== "aplicar-aviso") return;
    if (terminada || aplicado || !ofrecido || msg.avisoId !== ofrecido.id) {
      responder(false);
      return;
    }
    const ahora = bloqueoVisible();
    if (!ahora || ahora.dialogo !== ofrecido.dialogo || ahora.elemento !== ofrecido.elemento ||
        ahora.texto !== ofrecido.texto || ahora.boton !== ofrecido.boton) {
      responder(false);
      return;
    }
    aplicado = true;
    ofrecido = null;
    ahora.elemento.click();
    responder(true);
  });
  function terminar(campos, fallo = campos.length ? null : "campos_no_verificados") {
    if (terminada) return;
    terminada = true;
    observador.disconnect();
    clearTimeout(temporizador);
    clearTimeout(esperaNavegacion);
    return extensionMunicipal.runtime.sendMessage({tipo: "resultado", campos, fallo});
  }
  async function revisar() {
    if (terminada) return;
    if (enviada) {
      const bloqueo = bloqueoVisible();
      if (bloqueo) {
        // Si el Ayuntamiento ya renderizó la ficha validada, un aviso meramente
        // informativo no obliga a pulsar nada. No leemos valores ni inputs del aviso.
        if (bloqueo.informativo) {
          const campos = camposDeSolicitud(nombre, centro);
          if (campos.length) {
            await terminar(campos);
            return;
          }
        }
        const firma = JSON.stringify([bloqueo.bloqueo, bloqueo.texto, bloqueo.boton]);
        if (firma !== avisoEnviado || (ofrecido && bloqueo.elemento !== ofrecido.elemento)) {
          avisoEnviado = firma;
          ofrecido = bloqueo.elemento && !aplicado ? {...bloqueo, id: crypto.randomUUID()} : null;
          clearTimeout(temporizador);
          temporizador = setTimeout(() => terminar([]), 120000);
          const aviso = ofrecido ? {id: ofrecido.id, texto: ofrecido.texto, boton: ofrecido.boton} : null;
          await extensionMunicipal.runtime.sendMessage({tipo: "bloqueo", bloqueo: bloqueo.bloqueo, aviso});
        }
        return;
      }
      ofrecido = null;
      avisoEnviado = null;
      const error = entrada && document.getElementById(entrada.errorId);
      const errorVisible = error && esVisible(error) && limpiarAviso(error.innerText);
      if (errorVisible && errorVisible !== entrada.errorAnterior) {
        await terminar([]);
        return;
      }
      const campos = camposDeSolicitud(nombre, centro);
      if (campos.length) {
        await terminar(campos);
      } else if (!continuada) {
        const script = entrada && document.getElementById("scriptUrlCurso")?.textContent;
        const destino = script && script !== entrada.scriptAnterior ? destinoDeInscripcion(script) : null;
        const enlace = enlaceDeSolicitud(nombre, centro) || (navegacionEsperada ? destino : null);
        if (enlace) {
          continuada = true;
          if (await extensionMunicipal.runtime.sendMessage({tipo: "continuar"}) && !terminada) location.assign(enlace);
        } else if (destino && !esperaNavegacion) {
          // Deja tiempo a la navegación iniciada por el portal antes de usar el destino.
          esperaNavegacion = setTimeout(() => {
            navegacionEsperada = true;
            return revisar();
          }, 1200);
        }
      }
      return;
    }
    const fichas = [...document.querySelectorAll("#carruseles button,#listaCursos button,#carruseles a,#listaCursos a")].filter(b =>
      esVisible(b) && !b.disabled && /^(?:inscribirse|inscriure's)$/.test(normalizar(b.textContent.trim())) &&
      coincideFicha(nombre, centro, textoFicha(b)) &&
      (!b.href || b.getAttribute("href") === "#" || new URL(b.href).origin === location.origin));
    if (fichas.length === 1) {
      enviada = true;
      if (await extensionMunicipal.runtime.sendMessage({tipo: "entrada"}) && !terminada) {
        const boton = fichas[0];
        const errorId = boton.id.replace(/:[^:]+$/, ":errorReserva");
        entrada = {scriptAnterior: document.getElementById("scriptUrlCurso")?.textContent, errorId,
          errorAnterior: limpiarAviso(document.getElementById(errorId)?.innerText)};
        boton.click();
      } else await terminar([]);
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
  temporizador = setTimeout(() => {
    const sigueEnListado = location.href?.includes("/actividades.xhtml") &&
      !/solicitud avanzada|sollicitud avancada/.test(normalizar(document.title || ""));
    return terminar([], enviada && sigueEnListado ? "portal_sin_respuesta" : "campos_no_verificados");
  }, 16000);
  observador.observe(document.body, {subtree: true, childList: true, attributes: true, characterData: true});
  await revisar();
}
abrirActividad();
