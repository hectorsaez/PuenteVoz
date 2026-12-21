"use strict";
// Cliente móvil: graba con el micrófono, convierte a WAV 16 kHz mono y lo envía al servidor.
const SR = 16000;
const MAX_SEGUNDOS = 30;
const $ = id => document.getElementById(id);
const chat = $("chat"), estado = $("estado"), boton = $("hablar");
// La conversación se desplaza en <main>; el registro (#chat) va dentro.
const bajarConversacion = () => { const zona = $("conversacion"); zona.scrollTop = zona.scrollHeight; };
// Versión de la interfaz web. Dentro de la app Android se muestra la de la APK (PuenteVozApp/x.y.z).
const VERSION_WEB = "0.2.5";
const versionApk = ((globalThis.navigator?.userAgent || "").match(/PuenteVozApp\/([\w.-]+)/) || [])[1];
$("version").textContent = "v" + (versionApk || VERSION_WEB);
$("version").title = versionApk ? `App ${versionApk} · Interfaz ${VERSION_WEB}` : `Interfaz ${VERSION_WEB}`;

// El token llega en el fragmento de la URL (#t=...), que el navegador no envía al servidor.
const m = location.hash.match(/[#&]t=([^&]+)/);
if (m) { sessionStorage.setItem("pv_token", decodeURIComponent(m[1])); history.replaceState(null, "", location.pathname); }
const cabeceras = (extra = {}) => {
  const t = sessionStorage.getItem("pv_token");
  return t ? { ...extra, Authorization: "Bearer " + t } : extra;
};

let sesion = null, grabador = null, flujo = null, temporizador = null;
let solicitandoMicrofono = false;
let editorBorrador = null;
let aperturaMunicipal = null;
let generacionSesion = 0, revisionMostrada = 0, turnoPendiente = false, formularioDiferido = null;

// --- Voz de las respuestas (TTS del servidor) ---
// Un único elemento <audio> reutilizado: se "desbloquea" con el primer toque del usuario
// (necesario en iOS) y después puede reproducir sin nuevos gestos.
const reproductor = new Audio();
const SILENCIO = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";
let vozDisponible = false, vozActiva = localStorage.getItem("pv_voz") !== "0", urlAudio = null;
const botonVoz = $("voz"), botonRepetir = $("repetir");

function pintarVoz() {
  botonVoz.querySelector("use").setAttribute("href", vozActiva ? "#i-altavoz" : "#i-silencio");
  botonVoz.setAttribute("aria-label", vozActiva ? "Silenciar la voz" : "Activar la voz");
  $("voz-texto").textContent = vozActiva ? "Voz" : "Sin voz";
}
function desbloquearAudio() { reproductor.src = SILENCIO; reproductor.play().catch(() => {}); }
function callar() { reproductor.pause(); }

async function hablar() {
  if (!vozDisponible || !sesion) return;
  const sesionOrigen = sesion, revisionOrigen = revisionMostrada;
  try {
    const r = await fetch("/api/sesiones/" + sesionOrigen + "/voz", { headers: cabeceras() });
    if (!r.ok) return;
    const audio = await r.blob();
    if (sesion !== sesionOrigen || revisionMostrada !== revisionOrigen || grabador?.state === "recording") return;
    const url = URL.createObjectURL(audio);
    if (urlAudio) URL.revokeObjectURL(urlAudio);
    urlAudio = url; reproductor.src = url;
    await reproductor.play();
  } catch (_) { /* la voz es un extra: si falla, el texto ya está en pantalla */ }
}

botonVoz.addEventListener("click", () => {
  vozActiva = !vozActiva; localStorage.setItem("pv_voz", vozActiva ? "1" : "0"); pintarVoz();
  vozActiva ? desbloquearAudio() : callar();
});
botonRepetir.addEventListener("click", () => { desbloquearAudio(); hablar(); });
fetch("/api/salud").then(r => r.json()).then(d => {
  vozDisponible = !!d.voz; botonVoz.hidden = botonRepetir.hidden = !vozDisponible; pintarVoz();
}).catch(() => {});

function burbuja(texto, clase, enlace, etiqueta = "Abrir la página encontrada") {
  const d = document.createElement("div");
  d.className = "burbuja " + clase;
  if (clase === "error") {  // el error se distingue por el icono y el texto, no solo por el color
    d.setAttribute("role", "alert");
    d.innerHTML = '<svg class="icono-error" aria-hidden="true"><use href="#i-aviso"/></svg><span></span>';
    d.querySelector("span").textContent = texto;
  } else {
    d.textContent = texto;
  }
  // Además de páginas externas, los enlaces de un solo uso del servidor: pasarela o entrada del clon y pasarela
  // de pago de la web real de museos.
  if (enlace && (/^https?:\/\//i.test(enlace) || /^\/(clon-museos|pasarela-museos)\/[\w-]+$/.test(enlace))) {
    d.appendChild(document.createElement("br"));
    const a = document.createElement("a");
    a.href = enlace; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = etiqueta;
    d.appendChild(a);
  }
  chat.appendChild(d); bajarConversacion();
}
// Lista anidada de una respuesta (cartelera por cine, sesiones por día). Tocar un elemento es como decirlo.
// Las listas de respuestas anteriores se quedan a la vista, pero ya no se pueden tocar.
function ponerLista(grupos) {
  for (const b of chat.querySelectorAll?.(".lista-opciones button") ?? []) b.disabled = true;
  if (!Array.isArray(grupos) || !grupos.length) return;
  const caja = document.createElement("div");
  caja.className = "lista-opciones";
  for (const grupo of grupos) {
    const seccion = document.createElement("section"), titulo = document.createElement("h3");
    const ul = document.createElement("ul");
    titulo.textContent = grupo.titulo;
    for (const el of grupo.elementos || []) {
      const li = document.createElement("li"), b = document.createElement("button");
      b.type = "button";
      b.textContent = el.texto;
      b.addEventListener("click", async () => {
        if (b.disabled || turnoPendiente || grabador?.state === "recording" || !el.decir) return;
        desbloquearAudio();
        callar();
        if (!sesion) await nuevaConversacion();
        if (sesion) enviarTexto(sesion, el.decir, revisionMostrada);
      });
      li.appendChild(b);
      ul.appendChild(li);
    }
    seccion.append(titulo, ul);
    caja.appendChild(seccion);
  }
  chat.lastElementChild?.appendChild(caja);
  bajarConversacion();
}
const ponerEstado = (t, ocupado = false) => {
  estado.textContent = t;
  boton.disabled = ocupado && grabador?.state !== "recording";
  $("enviar-texto").disabled = ocupado;
};

// --- Tema claro/oscuro y tamaño de letra (como en la app Android) ---
const raiz = document.documentElement;
if (localStorage.getItem("pv_tema")) raiz.dataset.tema = localStorage.getItem("pv_tema");
$("tema").addEventListener("click", () => {
  const oscuro = raiz.dataset.tema ? raiz.dataset.tema === "oscuro" : matchMedia("(prefers-color-scheme: dark)").matches;
  raiz.dataset.tema = oscuro ? "claro" : "oscuro"; localStorage.setItem("pv_tema", raiz.dataset.tema);
  pintarTema();
});
function pintarTema() {
  const oscuro = raiz.dataset.tema ? raiz.dataset.tema === "oscuro" : matchMedia("(prefers-color-scheme: dark)").matches;
  $("tema-texto").textContent = oscuro ? "Modo claro" : "Modo oscuro";
}
pintarTema();
// Letra: la base es la antigua «grande» (1,25); se ajusta en cinco pasos y se recuerda.
const ESCALAS = [[1.1, "Pequeña"], [1.25, "Normal"], [1.45, "Grande"], [1.7, "Muy grande"], [2, "Enorme"]];
let nivelLetra = Number(localStorage.getItem("pv_escala") ?? (localStorage.getItem("pv_letra") === "grande" ? 2 : 1));
if (!(nivelLetra >= 0 && nivelLetra < ESCALAS.length)) nivelLetra = 1;
function pintarLetra() {
  raiz.style.setProperty("--escala", ESCALAS[nivelLetra][0]);
  $("letra-nivel").textContent = ESCALAS[nivelLetra][1];
  $("letra-menos").disabled = nivelLetra === 0;
  $("letra-mas").disabled = nivelLetra === ESCALAS.length - 1;
}
function cambiarLetra(paso) {
  nivelLetra = Math.min(ESCALAS.length - 1, Math.max(0, nivelLetra + paso));
  localStorage.setItem("pv_escala", String(nivelLetra)); localStorage.removeItem("pv_letra");
  pintarLetra();
}
$("letra").addEventListener("click", () => {
  const abierto = $("ajuste-letra").hidden;
  $("ajuste-letra").hidden = !abierto;
  $("letra").setAttribute("aria-expanded", String(abierto));
});
$("letra-menos").addEventListener("click", () => cambiarLetra(-1));
$("letra-mas").addEventListener("click", () => cambiarLetra(1));
pintarLetra();

// --- Estado del servidor: bolita verde (conectado), ámbar (responde despacio) o roja (sin conexión) ---
const bolita = $("servidor");
function ponerConexion(estadoServidor) {
  if (typeof estadoServidor === "boolean") estadoServidor = estadoServidor ? "ok" : "fuera";
  bolita.dataset.estado = estadoServidor;
  $("servidor-icono").setAttribute("href", {ok: "#i-ok", lento: "#i-reloj", fuera: "#i-aviso"}[estadoServidor]);
  const texto = {ok: "Servidor conectado", lento: "El servidor responde despacio",
                 fuera: "Sin conexión con el servidor. Toca para reintentar"}[estadoServidor];
  bolita.setAttribute("aria-label", texto); bolita.title = texto;
}
async function comprobarServidor() {
  const inicio = performance.now();
  try {
    const control = new AbortController(), corte = setTimeout(() => control.abort(), 8000);
    const r = await fetch("/api/salud", {cache: "no-store", signal: control.signal});
    clearTimeout(corte);
    if (!r.ok) throw new Error();
    const antes = bolita.dataset.estado;
    ponerConexion(performance.now() - inicio > 2500 ? "lento" : "ok");
    if (antes === "fuera" && !sesion) nuevaConversacion();
  } catch (_) {
    ponerConexion("fuera");
    if (!turnoPendiente) ponerEstado("Sin conexión con el servidor. Toca la bolita roja para reintentar.");
  }
}
bolita.addEventListener("click", () => { if (bolita.dataset.estado === "fuera") nuevaConversacion(); });
setInterval(() => { if (!document.hidden) comprobarServidor(); }, 15000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) comprobarServidor(); });

// Versión de esta web (la «?v=» con la que se cargó app.js). Si el servidor tiene otra más nueva, la página se
// recarga al empezar una conversación nueva: «Nueva» no recarga, y si no la tablet seguiría con el código viejo.
const CARCASA_WEB = (() => {
  try { return new URL(document.currentScript.src).searchParams.get("v"); } catch { return null; }
})();
let webNueva = false;

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { ...opciones, headers: cabeceras(opciones.headers) });
  const servida = r.headers?.get?.("X-PuenteVoz-Web");
  if (servida && CARCASA_WEB && servida !== CARCASA_WEB) webNueva = true;
  if (r.status === 401) throw new Error("Acceso no autorizado. Abre de nuevo el enlace que muestra el servidor.");
  if (!r.ok) {
    let msg = "Error " + r.status;
    try {
      const detalle = (await r.json()).detail;
      msg = typeof detalle === "string" ? detalle : r.status === 422 ? "No he podido usar ese mensaje. Revísalo, por favor." : msg;
    } catch (_) {}
    throw Object.assign(new Error(msg), {estadoHttp: r.status});
  }
  return r.status === 204 ? null : r.json();
}

// Al empezar, un ejemplo de qué decir (lenguaje claro, para quien no sabe por dónde empezar).
const AYUDA_INICIO = "Puedes decir, por ejemplo: «quiero hacer yoga cerca de casa».";

async function nuevaConversacion() {
  if (webNueva) {  // el servidor tiene una web más nueva: se recarga (el token sigue en sessionStorage)
    if (sesion) api("/api/sesiones/" + sesion, { method: "DELETE" }).catch(() => {});
    location.reload();
    return;
  }
  const generacion = ++generacionSesion;
  revisionMostrada = 0;
  turnoPendiente = false;
  formularioDiferido = null;
  sessionStorage.removeItem("pv_permiso_formulario");
  if (grabador && grabador.state !== "inactive") {
    grabador.onstop = null;
    parar();
  }
  cerrarApertura();
  $("borrador").hidden = true;
  $("campos").replaceChildren();
  editorBorrador = null;
  if (sesion) api("/api/sesiones/" + sesion, { method: "DELETE" }).catch(() => {});
  callar(); chat.textContent = ""; sesion = null;
  try {
    const d = await api("/api/sesiones", { method: "POST" });
    if (generacion !== generacionSesion) {
      api("/api/sesiones/" + d.sesion_id, { method: "DELETE" }).catch(() => {});
      return;
    }
    sesion = d.sesion_id; ponerConexion(true); burbuja(d.pregunta, "sistema"); ponerEstado(AYUDA_INICIO);
  } catch (e) {
    if (generacion === generacionSesion) {
      ponerConexion(false); burbuja(e.message, "error"); ponerEstado("Sin conexión con el servidor", true);
    }
  }
}

async function iniciarConversacion() {
  const anterior = sessionStorage.getItem("pv_permiso_formulario");
  if (anterior) {
    const generacion = ++generacionSesion;
    try {
      const disponible = () => Number(document.documentElement.dataset.puentevozMunicipal) >= 11;
      // El script de la extensión puede insertarse después de que cargue esta página.
      if (!disponible()) await new Promise(resolver => {
        const fin = () => { observador.disconnect(); clearTimeout(limite); resolver(); };
        const observador = new MutationObserver(() => { if (disponible()) fin(); });
        const limite = setTimeout(fin, 1200);
        observador.observe(document.documentElement, {attributes: true, attributeFilter: ["data-puentevoz-municipal"]});
      });
      if (generacion !== generacionSesion) return;
      const r = await api("/api/sesiones/" + anterior + "/reanudar-formulario", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
          extension_disponible: disponible()
        })
      });
      if (generacion !== generacionSesion) return;
      sesion = anterior;
      ponerConexion(true);
      mostrarVigente(r);
      ponerEstado("");
      return;
    } catch (_) {
      if (generacion !== generacionSesion) return;
    }
  }
  return nuevaConversacion();
}

function cerrarApertura() {
  if (!aperturaMunicipal) return;
  const {apertura, limite} = aperturaMunicipal;
  aperturaMunicipal = null;
  $("revisar-portal").hidden = true;
  clearTimeout(limite);
  document.dispatchEvent(new CustomEvent("puentevoz-cerrar", {detail: {apertura}}));
}

async function recibirFormulario(apertura, campos, fallo = null) {
  if (aperturaMunicipal?.apertura !== apertura) return;
  const sesionOrigen = sesion;
  cerrarApertura();
  try {
    const r = await api("/api/sesiones/" + sesionOrigen + "/formulario-municipal", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(fallo ? {apertura, campos, fallo} : {apertura, campos})
    });
    if (sesion !== sesionOrigen) return;
    if (turnoPendiente) formularioDiferido = r;
    else if (mostrarVigente(r) && vozActiva) hablar();
  } catch (e) {
    // Un cambio de tema pudo invalidar el formulario mientras llegaba la respuesta.
    if (sesion === sesionOrigen && e.estadoHttp !== 409) burbuja(e.message, "error");
  }
}

function mostrarVigente(r) {
  if (Number.isInteger(r.revision)) {
    if (r.revision <= revisionMostrada) return false;
    revisionMostrada = r.revision;
  }
  mostrarRespuesta(r);
  return true;
}

document.addEventListener("puentevoz-bloqueo", async event => {
  const {apertura, bloqueo, aviso} = event.detail || {};
  if (aperturaMunicipal?.apertura !== apertura ||
      !["identificacion", "verificacion", "condicion", "aviso"].includes(bloqueo)) return;
  const sesionOrigen = sesion;
  clearTimeout(aperturaMunicipal.limite);
  aperturaMunicipal.limite = setTimeout(() => recibirFormulario(apertura, [], "campos_no_verificados"), 125000);
  try {
    const r = await api("/api/sesiones/" + sesionOrigen + "/bloqueo-municipal", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({apertura, bloqueo, aviso})
    });
    if (sesion === sesionOrigen) {
      if (turnoPendiente) formularioDiferido = r;
      else if (mostrarVigente(r) && vozActiva) hablar();
    }
  } catch (e) {
    if (sesion === sesionOrigen && e.estadoHttp !== 409) burbuja(e.message, "error");
  }
});

function enfocarPortal(apertura) {
  if (aperturaMunicipal?.apertura === apertura) {
    document.dispatchEvent(new CustomEvent("puentevoz-enfocar", {detail: {apertura}}));
  }
}

document.addEventListener("puentevoz-formulario", event => {
  const {apertura, campos, fallo} = event.detail || {};
  if (Array.isArray(campos)) recibirFormulario(apertura, campos, fallo);
});

function editarCasilla(etiqueta, valor, botonEditar, acciones) {
  if (!sesion || turnoPendiente || grabador?.state === "recording") return;
  if (editorBorrador) {
    editorBorrador.entrada.focus();
    return;
  }
  const sesionOrigen = sesion, revision = revisionMostrada;
  const form = document.createElement("form"), entrada = document.createElement("input");
  const guardar = document.createElement("button"), cancelar = document.createElement("button");
  const estadoDictado = document.createElement("p");
  const aviso = document.createElement("p"), error = document.createElement("p");
  const nombre = etiqueta.replace(/\*$/, "").trim();
  const vigente = () => sesion === sesionOrigen && editorBorrador?.entrada === entrada;
  let dictando = false;
  form.className = "editor-casilla";
  entrada.type = "text";
  entrada.maxLength = 160;
  entrada.autocomplete = "off";
  entrada.spellcheck = false;
  entrada.value = valor;
  entrada.setAttribute("aria-label", nombre);
  entrada.setAttribute("aria-describedby", "ayuda-edicion-casilla");
  aviso.id = "ayuda-edicion-casilla";
  aviso.textContent = "Puedes dictar este dato con el botón de hablar. Al guardar, autorizas usarlo solo en esta conversación.";
  estadoDictado.setAttribute("role", "status");
  error.setAttribute("role", "alert");
  error.hidden = true;
  guardar.type = "submit";
  guardar.textContent = "Guardar";
  cancelar.type = "button";
  cancelar.textContent = "Cancelar";
  form.append(entrada, guardar, cancelar, aviso, estadoDictado, error);
  botonEditar.hidden = true;
  acciones.appendChild(form);
  editorBorrador = {entrada, iniciarDictado};
  entrada.focus();
  cancelar.addEventListener("click", () => {
    if (dictando && grabador?.state === "recording") {
      grabador.onstop = null;
      parar();
    }
    form.remove();
    botonEditar.hidden = false;
    editorBorrador = null;
    if (dictando) cerrarTurno(sesionOrigen, false);
    botonEditar.focus();
  });
  function terminarDictado() {
    dictando = false;
    guardar.disabled = entrada.disabled = false;
    cerrarTurno(sesionOrigen, false);
  }
  async function mostrarDictado(audio) {
    if (!vigente()) return;
    ponerEstado("", true);
    estadoDictado.textContent = "Preparando el texto…";
    try {
      const wav = await aWav(audio);
      if (!vigente()) return;
      const consulta = new URLSearchParams({etiqueta, revision: String(revision)});
      const resultado = await api("/api/sesiones/" + sesionOrigen + "/borrador/dictado?" + consulta, {
        method: "POST", headers: {"Content-Type": "audio/wav"}, body: wav
      });
      if (!vigente()) return;
      entrada.value = resultado.valor;
      estadoDictado.textContent = "Revisa el texto y pulsa Guardar.";
    } catch (e) {
      if (!vigente()) return;
      estadoDictado.textContent = "";
      error.textContent = e.message;
      error.hidden = false;
    } finally {
      if (vigente()) {
        terminarDictado();
        entrada.focus();
      }
    }
  }
  async function iniciarDictado() {
    if (!vigente() || turnoPendiente || solicitandoMicrofono) return;
    callar();
    dictando = turnoPendiente = true;
    error.hidden = true;
    entrada.disabled = guardar.disabled = true;
    ponerEstado("", true);
    estadoDictado.textContent = "Activando el micrófono…";
    try {
      if (!await grabar(mostrarDictado, vigente)) return;
      if (!vigente()) return;
      ponerEstado("", true);
      estadoDictado.textContent = "Te escucho. Pulsa Terminar cuando acabes.";
    } catch (_) {
      if (!vigente()) return;
      terminarDictado();
      estadoDictado.textContent = "";
      error.textContent = avisoMicrofono();
      error.hidden = false;
      entrada.focus();
    }
  }
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (sesion !== sesionOrigen || turnoPendiente || grabador?.state === "recording") return;
    turnoPendiente = true;
    ponerEstado("Guardando…", true);
    entrada.disabled = guardar.disabled = cancelar.disabled = true;
    error.hidden = true;
    let debeHablar = false;  // lo que conteste PuenteVoz tras guardar la casilla también se lee en voz alta
    try {
      const resultado = await api("/api/sesiones/" + sesionOrigen + "/borrador/campo", {
        method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({etiqueta, valor: entrada.value, revision})
      });
      if (sesion === sesionOrigen && (debeHablar = mostrarVigente(resultado))) $(botonEditar.id)?.focus();
    } catch (e) {
      if (sesion === sesionOrigen) {
        error.textContent = e.message;
        error.hidden = false;
        entrada.disabled = guardar.disabled = cancelar.disabled = false;
        entrada.focus();
      }
    } finally {
      cerrarTurno(sesionOrigen, debeHablar);
    }
  });
}

function mostrarRespuesta(r) {
  if ($("mis-entradas").hidden === false) mostrarEntradas(false);   // la respuesta se ve en la conversación
  if (r.motivo === "extension_no_disponible" && sesion) sessionStorage.setItem("pv_permiso_formulario", sesion);
  else sessionStorage.removeItem("pv_permiso_formulario");
  const prueba = r.url_portal?.startsWith("https://saludaalsol.com/clases");
  const municipal = ["listado_municipal", "confirmar_apertura", "extension_no_disponible",
    "portal_sin_respuesta", "campos_no_verificados"].includes(r.motivo) || r.apertura_municipal;
  const consultaManual = municipal && r.siguiente_modulo === "mostrar_portal";
  const etiquetaPortal = {
    formulario_verificado: "Consultar la fuente",
    pago_municipal: "Abrir la página de pago",
    entradas_compradas: "Descargar la entrada (PDF)",
    cine_butacas: "Elegir butacas",
    cine_continuar: "Abrir la página del cine",
    cine_sesiones_en_pagina: "Abrir la página del cine",
    cine_sin_cartelera: "Abrir la cartelera",
  }[r.motivo] ?? (consultaManual ? "Consultar la página oficial" : undefined);
  let enlace = municipal && !consultaManual ? null : r.url_portal;
  // «Ya he elegido las butacas»: en la app, se vuelve a abrir la página del cine que se cerró (con las butacas
  // elegidas) en lugar de abrirla de nuevo, que las perdería.
  // Con la app nueva, la página pasa a «Confirmar» sin taparte la conversación (PuenteVoz pide el correo).
  const app = r.motivo?.startsWith("cine_") ? globalThis.window?.PuenteVozApp : undefined;
  if (r.motivo === "cine_continuar" && app) {
    try {
      if (app.avanzarCompraCine ? app.avanzarCompraCine() : app.continuarCompraCine?.()) enlace = null;
    } catch {}
  }
  // «Confirmar»: la app escribe el correo y, si se aceptaron las condiciones, sigue hasta el pago del banco.
  if (r.motivo === "cine_rellenar" && r.rellenar && app?.rellenarCompraCine) {
    try { if (app.rellenarCompraCine(r.rellenar.correo, Boolean(r.rellenar.aceptar))) enlace = null; } catch {}
  }
  burbuja(r.texto, "sistema", enlace, etiquetaPortal);
  ponerLista(r.lista);
  if (r.entrada) recibirEntrada(r.entrada, r.url_portal, chat.lastElementChild?.querySelector("a"));
  if (aperturaMunicipal && !r.apertura_municipal) cerrarApertura();
  const bloqueado = Boolean(r.bloqueo_municipal && aperturaMunicipal?.apertura === r.apertura_municipal);
  $("revisar-portal").hidden = !bloqueado;
  if (bloqueado && r.siguiente_modulo === "enfocar_portal_municipal") enfocarPortal(r.apertura_municipal);
  if (bloqueado && r.siguiente_modulo === "aceptar_aviso_municipal" && r.aviso_autorizado) {
    document.dispatchEvent(new CustomEvent("puentevoz-autorizar-aviso", {
      detail: {apertura: r.apertura_municipal, avisoId: r.aviso_autorizado}
    }));
  }
  const campos = (r.campos_formulario || []).filter(etiqueta => etiqueta.endsWith("*"));
  const confirmados = new Set(r.campos_confirmados);
  const editables = new Set(r.campos_editables);
  $("borrador").hidden = !campos.length;
  $("campos").replaceChildren();
  editorBorrador = null;
  for (const [indice, etiqueta] of campos.entries()) {
    const editable = editables.has(etiqueta), confirmado = confirmados.has(etiqueta);
    const fila = document.createElement("div"), nombre = document.createElement("dt");
    const valor = document.createElement(editable ? "span" : "dd");
    nombre.textContent = etiqueta;
    if (confirmado) {
      valor.className = "ok";
      const dato = document.createElement("span");
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const icono = document.createElementNS(svg.namespaceURI, "use");
      dato.textContent = r.valores_confirmados?.[etiqueta] ?? "Confirmado";
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", "Confirmado");
      icono.setAttribute("href", "#i-ok");
      svg.appendChild(icono);
      valor.append(dato, svg);
    } else {
      valor.textContent = "Sin preparar";
    }
    fila.appendChild(nombre);
    if (editable) {
      const acciones = document.createElement("dd");
      acciones.className = "acciones-casilla";
      const editar = document.createElement("button");
      const rotulo = document.createElement("span");
      const dato = r.valores_confirmados?.[etiqueta] ?? "";
      const accion = confirmado ? "Editar" : "Escribir";
      editar.type = "button";
      editar.id = "editar-casilla-" + indice;
      editar.className = "editar-casilla";
      rotulo.textContent = accion;
      editar.setAttribute("aria-label", accion + " " + etiqueta.replace(/\*$/, "").trim() +
        (confirmado ? (dato ? ", " + dato + ", confirmado" : ", confirmado") : ""));
      editar.append(valor, rotulo);
      editar.addEventListener("click", () => editarCasilla(etiqueta, dato, editar, acciones));
      acciones.appendChild(editar);
      fila.appendChild(acciones);
    } else {
      fila.appendChild(valor);
    }
    $("campos").appendChild(fila);
  }
  if (r.siguiente_modulo !== "abrir_formulario_municipal") return;
  const apertura = r.apertura_municipal;
  if (!apertura || aperturaMunicipal?.apertura === apertura) return;
  cerrarApertura();
  aperturaMunicipal = {apertura, limite: setTimeout(() => recibirFormulario(apertura, [], "portal_sin_respuesta"), 22000)};
  const {nombre, centro} = r.propuesta;
  const version = Number(document.documentElement.dataset.puentevozMunicipal);
  const directa = !r.url_portal?.startsWith("https://www.valencia.es/apuntate-online/");
  const minima = prueba ? 10 : directa ? 9 : centro ? 8 : 7;
  if (!Number.isInteger(version) || version < minima) {
    recibirFormulario(apertura, [], "extension_no_disponible");
    return;
  }
  document.dispatchEvent(new CustomEvent("puentevoz-abrir", {detail: {apertura, nombre, centro, url: r.url_portal}}));
}

// --- Conversión a WAV PCM16 mono 16 kHz (sin depender de ffmpeg en el servidor) ---
async function aWav(blob) {
  const crudo = await blob.arrayBuffer();
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  let buf;
  try { buf = await ctx.decodeAudioData(crudo); } finally { ctx.close(); }
  const off = new OfflineAudioContext(1, Math.max(1, Math.ceil(buf.duration * SR)), SR);
  const fuente = off.createBufferSource(); fuente.buffer = buf; fuente.connect(off.destination); fuente.start();
  const x = (await off.startRendering()).getChannelData(0);
  const out = new DataView(new ArrayBuffer(44 + x.length * 2));
  const txt = (o, s) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
  txt(0, "RIFF"); out.setUint32(4, 36 + x.length * 2, true); txt(8, "WAVEfmt ");
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, SR, true); out.setUint32(28, SR * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true);
  txt(36, "data"); out.setUint32(40, x.length * 2, true);
  x.forEach((v, i) => out.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, v)) * 32767), true));
  return new Blob([out], { type: "audio/wav" });
}

function avisoMicrofono() {
  return window.isSecureContext
    ? "No puedo usar el micrófono. Revisa su permiso o usa el teclado."
    : "Abre PuenteVoz en una página segura para dictar. También puedes usar el teclado.";
}

async function grabar(alTerminar, vigente) {
  solicitandoMicrofono = true;
  let flujoOrigen;
  try {
    flujoOrigen = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    if (!vigente()) return false;
    const trozos = [], grabacion = new MediaRecorder(flujoOrigen);
    grabacion.ondataavailable = ev => ev.data.size && trozos.push(ev.data);
    grabacion.onstop = () => alTerminar(new Blob(trozos, { type: grabacion.mimeType }));
    grabacion.start();
    grabador = grabacion;
    flujo = flujoOrigen;
    mostrarGrabacion(true);
    temporizador = setTimeout(parar, MAX_SEGUNDOS * 1000);
    return true;
  } finally {
    solicitandoMicrofono = false;
    if (flujoOrigen && flujo !== flujoOrigen) flujoOrigen.getTracks().forEach(t => t.stop());
  }
}

async function empezar() {
  if (turnoPendiente || solicitandoMicrofono) return;
  desbloquearAudio();  // gesto del usuario: permite reproducir la respuesta después
  callar();
  if (!sesion) return nuevaConversacion();
  const sesionOrigen = sesion, revisionAlGrabar = revisionMostrada;
  try {
    if (!await grabar(audio => enviar(sesionOrigen, audio, revisionAlGrabar),
                      () => sesion === sesionOrigen && !turnoPendiente)) return;
  } catch (_) {
    if (sesion === sesionOrigen) burbuja(avisoMicrofono(), "error");
    return;
  }
  turnoPendiente = true;
  ponerEstado("Te escucho. Pulsa otra vez cuando termines.");
}

function parar() {
  clearTimeout(temporizador);
  if (grabador && grabador.state !== "inactive") grabador.stop();
  flujo && flujo.getTracks().forEach(t => t.stop());
  flujo = null;
  mostrarGrabacion(false);
}

function mostrarGrabacion(activa) {
  const rotulo = activa ? "Terminar" : "Pulsa para hablar";
  boton.classList.toggle("grabando", activa);
  $("teclado").disabled = activa;
  $("hablar-icono").setAttribute("href", activa ? "#i-parar" : "#i-micro");
  $("hablar-texto").textContent = rotulo;
  boton.setAttribute("aria-label", rotulo);
}

async function enviar(sesionOrigen, audio, revisionAlGrabar) {
  if (!sesionOrigen || sesion !== sesionOrigen) return;
  turnoPendiente = true;
  ponerEstado("Enviando…", true);
  let debeHablar = false;
  try {
    const wav = await aWav(audio);
    if (sesion !== sesionOrigen) return;
    const d = await api("/api/sesiones/" + sesionOrigen + "/audio", { method: "POST",
      headers: { "Content-Type": "audio/wav", "X-PuenteVoz-Revision": String(revisionAlGrabar) }, body: wav });
    if (sesion !== sesionOrigen) return;
    burbuja(d.transcripcion || "(no se ha entendido nada)", "usuario");
    debeHablar = mostrarVigente(d.respuesta);
  } catch (e) {
    if (sesion === sesionOrigen) burbuja(e.message, "error");
  } finally {
    cerrarTurno(sesionOrigen, debeHablar);
  }
}

// Fin de un turno (hablado o escrito): muestra lo que llegó mientras tanto y lee la respuesta.
function cerrarTurno(sesionOrigen, debeHablar) {
  if (sesion !== sesionOrigen) return;
  turnoPendiente = false;
  const resultado = formularioDiferido;
  formularioDiferido = null;
  if (resultado) debeHablar = mostrarVigente(resultado) || debeHablar;
  ponerEstado("");
  if (vozActiva && debeHablar) hablar();
}

// --- Escribir con el teclado en lugar de hablar ---------------------------------------------------
// El botón «Escribir», junto al de hablar, muestra una casilla con su rótulo. Intro envía; Esc cierra.
const formEscribir = $("escribir"), mensaje = $("mensaje"), botonTeclado = $("teclado");

function abrirTeclado(abrir) {
  if (grabador?.state === "recording" || solicitandoMicrofono) return;
  formEscribir.hidden = !abrir;
  boton.hidden = abrir;
  $("zona-entrada").dataset.modo = abrir ? "teclado" : "voz";
  botonTeclado.setAttribute("aria-expanded", String(abrir));
  botonTeclado.setAttribute("aria-label", abrir ? "Volver al modo de voz" : "Escribir con el teclado");
  $("teclado-texto").textContent = abrir ? "Voz" : "Escribir";
  $("teclado-icono").setAttribute("href", abrir ? "#i-micro" : "#i-teclado");
  if (abrir) {
    mensaje.focus();
    bajarConversacion();
  } else {
    boton.focus();
  }
}

function ajustarAltura() {  // la casilla crece con el texto hasta su máximo
  mensaje.style.height = "auto";
  mensaje.style.height = mensaje.scrollHeight + "px";
}

async function enviarTexto(sesionOrigen, texto, revision) {
  turnoPendiente = true;
  ponerEstado("Enviando…", true);
  burbuja(texto, "usuario");
  mensaje.value = "";
  ajustarAltura();
  mensaje.blur();  // en el móvil se esconde el teclado para ver la respuesta
  let debeHablar = false;
  try {
    const d = await api("/api/sesiones/" + sesionOrigen + "/texto", {method: "POST",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({texto, revision})});
    if (sesion !== sesionOrigen) return;
    debeHablar = mostrarVigente(d.respuesta);
  } catch (e) {
    if (sesion === sesionOrigen) {
      burbuja(e.message, "error");
      if (!mensaje.value) { mensaje.value = texto; ajustarAltura(); }  // no se pierde lo escrito
    }
  } finally {
    cerrarTurno(sesionOrigen, debeHablar);
  }
}

botonTeclado.addEventListener("click", () => { desbloquearAudio(); abrirTeclado(formEscribir.hidden); });
mensaje.addEventListener("input", ajustarAltura);
mensaje.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); formEscribir.requestSubmit(); }
  else if (e.key === "Escape") abrirTeclado(false);
});
formEscribir.addEventListener("submit", async e => {
  e.preventDefault();
  const texto = mensaje.value.trim();
  if (!texto) { ponerEstado("Escribe algo antes de enviar."); mensaje.focus(); return; }
  if (turnoPendiente || grabador?.state === "recording") return;
  callar();
  if (!sesion) await nuevaConversacion();
  if (sesion) enviarTexto(sesion, texto, revisionMostrada);
});

boton.addEventListener("click", () => {
  if (grabador?.state === "recording") return parar();
  return editorBorrador ? editorBorrador.iniciarDictado() : empezar();
});
$("nueva").addEventListener("click", nuevaConversacion);
$("revisar-portal").addEventListener("click", () => enfocarPortal(aperturaMunicipal?.apertura));
iniciarMisEntradas();
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});
comprobarServidor();
iniciarConversacion();

// --- Mis entradas ------------------------------------------------------------------------------------------
// Las entradas compradas se guardan SOLO en este dispositivo (IndexedDB: la app de la tablet o el navegador
// del ordenador), con su PDF. El servidor manda la ficha una vez, en la respuesta de la compra, y no guarda
// nada. Se borran solas 3 días después del evento. Una entrada de pago aparece «Falta pagar» y pasa a
// «Comprada» cuando la persona paga en la pasarela (se comprueba al volver a PuenteVoz).
const DIAS_TRAS_EVENTO = 3;
const ENLACE_MINUTOS = 30;   // lo que dura el enlace de un solo uso del servidor a la pasarela y al PDF
const LOCALIZADOR = /^[A-Za-z0-9-]{1,40}$/;
const appAndroid = globalThis.PuenteVozApp;   // puente de la app Android (guardar y abrir el PDF)
let baseEntradas = null;

function abrirBase() {
  if (baseEntradas) return baseEntradas;
  baseEntradas = new Promise((resolver, fallar) => {
    if (!globalThis.indexedDB) return fallar(new Error("Sin almacenamiento"));
    const peticion = indexedDB.open("puentevoz", 1);
    peticion.onupgradeneeded = () => peticion.result.createObjectStore("entradas", {keyPath: "localizador"});
    peticion.onsuccess = () => resolver(peticion.result);
    peticion.onerror = () => fallar(peticion.error);
  });
  return baseEntradas;
}
async function almacen(modo, accion) {
  const base = await abrirBase();
  return new Promise((resolver, fallar) => {
    const tx = base.transaction("entradas", modo);
    const peticion = accion(tx.objectStore("entradas"));
    tx.oncomplete = () => resolver(peticion?.result);
    tx.onerror = () => fallar(tx.error);
  });
}
const todasLasEntradas = () => almacen("readonly", t => t.getAll()).then(l => l || []);
const guardarFicha = ficha => almacen("readwrite", t => t.put(ficha));
async function borrarFicha(localizador) {
  await almacen("readwrite", t => t.delete(localizador));
  try { appAndroid?.borrarPdf?.(localizador); } catch (_) { /* la copia de Descargas no es esencial */ }
}

// Fin del plazo: el día del evento + 3 días, a medianoche (hora local).
function caduca(ficha) {
  if (!ficha.fecha) return false;
  const fin = new Date(ficha.fecha + "T00:00:00");
  fin.setDate(fin.getDate() + 1 + DIAS_TRAS_EVENTO);
  return Date.now() >= fin.getTime();
}

async function bajarPdf(enlace) {
  if (!enlace || !/^\/clon-museos\/[\w-]+(?:\/apps\/tickets\/(?:descargar|imprimir)\/[A-Za-z0-9]+\.pdf)?$/.test(enlace)) {
    return null;
  }
  try {
    const r = await fetch(enlace, {cache: "no-store"});
    if (!r.ok || !(r.headers.get("content-type") || "").startsWith("application/pdf")) return null;
    const pdf = await r.blob();
    return pdf.size > 0 && pdf.size <= 5 * 2 ** 20 ? pdf : null;
  } catch (_) {
    return null;
  }
}

async function recibirEntrada(entrada, enlacePortal, enlaceBurbuja) {
  if (!entrada?.localizador || !LOCALIZADOR.test(entrada.localizador)) return;
  const ficha = {...entrada, creada: Date.now(), pasarela: entrada.estado === "pendiente_pago" ? enlacePortal : null,
                 pdfBlob: null};
  if (ficha.estado === "comprada") ficha.pdfBlob = await bajarPdf(entrada.pdf);
  try {
    await guardarFicha(ficha);
  } catch (_) {
    return;   // sin almacenamiento (p. ej. navegación privada): la entrada sigue en el enlace del mensaje
  }
  if (enlaceBurbuja && ficha.pdfBlob) {
    // El enlace del mensaje abre la copia guardada: no caduca a los 30 minutos como el del servidor.
    enlaceBurbuja.addEventListener("click", e => { e.preventDefault(); abrirEntrada(ficha.localizador); });
  }
  await pintarEntradas();
}

// Entrada del cine: la app la hace en PDF al llegar a la página final del cine y la pasa aquí (solo en la app;
// en el navegador del ordenador esa página es de otra web y la entrada llega por correo).
async function guardarEntradaCine(entrada, pdfBase64) {   // la llama la app (window.guardarEntradaCine)
  if (!entrada?.localizador || !LOCALIZADOR.test(entrada.localizador) || typeof pdfBase64 !== "string") return;
  let pdfBlob = null;
  try {
    const bytes = Uint8Array.from(atob(pdfBase64), c => c.charCodeAt(0));
    if (bytes.length <= PDF_MAXIMO) pdfBlob = new Blob([bytes], {type: "application/pdf"});
  } catch (_) { return; }
  const ficha = {localizador: entrada.localizador, nombre: String(entrada.nombre || "Entrada de cine"),
                 fecha: /^\d{4}-\d{2}-\d{2}$/.test(entrada.fecha) ? entrada.fecha : null,
                 hora: /^\d{1,2}:\d{2}$/.test(entrada.hora) ? entrada.hora : null, sede: String(entrada.sede || ""),
                 entradas: String(entrada.entradas || ""), estado: "comprada", creada: Date.now(), pasarela: null, pdfBlob};
  try { await guardarFicha(ficha); } catch (_) { return; }
  await pintarEntradas();
  burbuja(`Tu entrada para ${ficha.nombre} está guardada en «Mis entradas». Ábrela allí para enseñar el código QR en el cine.`,
          "sistema");
}

// Las de pago: al volver de la pasarela se mira si ya está el PDF (solo sale tras pagar).
async function revisarPendientes() {
  let cambio = false;
  for (const ficha of await todasLasEntradas().catch(() => [])) {
    if (caduca(ficha)) { await borrarFicha(ficha.localizador); cambio = true; continue; }
    if (ficha.estado !== "pendiente_pago") continue;
    if (Date.now() - ficha.creada > ENLACE_MINUTOS * 60000) {
      ficha.estado = "sin_pagar"; ficha.pasarela = null; await guardarFicha(ficha); cambio = true; continue;
    }
    const pdf = await bajarPdf(ficha.pdf);
    if (pdf) {
      ficha.estado = "comprada"; ficha.pdfBlob = pdf; ficha.pasarela = null;
      await guardarFicha(ficha); cambio = true;
      burbuja(`Ya has pagado: tu entrada para ${ficha.nombre} está guardada en «Mis entradas».`, "sistema");
    }
  }
  if (cambio) await pintarEntradas();
}

function fechaEnTexto(ficha) {
  if (!ficha.fecha) return "";
  const dia = new Date(ficha.fecha + "T00:00:00").toLocaleDateString("es-ES",
    {weekday: "long", day: "numeric", month: "long"});
  return dia.charAt(0).toUpperCase() + dia.slice(1) + (ficha.hora ? ` a las ${ficha.hora}` : "");
}

function abrirEntrada(localizador) {
  todasLasEntradas().then(lista => {
    const ficha = lista.find(f => f.localizador === localizador);
    if (!ficha?.pdfBlob) return;
    if (appAndroid?.abrirPdf) {
      const lector = new FileReader();   // la app no ve el almacenamiento de la web: se le pasa el PDF
      lector.onload = () => appAndroid.abrirPdf(String(lector.result).split(",")[1], localizador);
      lector.readAsDataURL(ficha.pdfBlob);
      return;
    }
    const url = URL.createObjectURL(ficha.pdfBlob);
    const ventana = window.open(url, "_blank", "noopener");
    if (!ventana) {   // ventana bloqueada: se descarga
      const a = Object.assign(document.createElement("a"), {href: url, download: `Entrada ${localizador}.pdf`});
      document.body.appendChild(a); a.click(); a.remove();
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  });
}

const ESTADOS_ENTRADA = {
  comprada: ["comprada", "#i-ok", "Comprada"],
  pendiente_pago: ["pendiente", "#i-reloj", "Falta pagar"],
  sin_pagar: ["caducada", "#i-aviso", "No se pagó a tiempo"],
};

function botonEntrada(texto, icono, accion, principal = false) {
  const b = document.createElement("button");
  b.type = "button";
  if (principal) b.className = "principal";
  b.innerHTML = `<svg class="icono" aria-hidden="true"><use href="${icono}"/></svg><span></span>`;
  b.querySelector("span").textContent = texto;
  b.addEventListener("click", accion);
  return b;
}

async function pintarEntradas() {
  const lista = (await todasLasEntradas().catch(() => [])).filter(f => !caduca(f))
    .sort((a, b) => `${a.fecha} ${a.hora}`.localeCompare(`${b.fecha} ${b.hora}`));
  const ul = $("lista-entradas");
  ul.replaceChildren();
  for (const ficha of lista) {
    const li = document.createElement("li");
    const titulo = document.createElement("h3");
    titulo.textContent = ficha.nombre;
    li.appendChild(titulo);
    for (const linea of [fechaEnTexto(ficha), ficha.sede && `En ${ficha.sede}`, ficha.entradas,
                         !ficha.localizador.startsWith("propia-") && `Localizador: ${ficha.localizador}`]) {
      if (!linea) continue;
      const p = document.createElement("p");
      p.textContent = linea;
      li.appendChild(p);
    }
    const [clase, icono, texto] = ESTADOS_ENTRADA[ficha.estado] || ESTADOS_ENTRADA.comprada;
    const marca = document.createElement("p");
    marca.className = `estado-entrada ${clase}`;
    marca.innerHTML = `<svg aria-hidden="true"><use href="${icono}"/></svg><span></span>`;
    marca.querySelector("span").textContent = texto;
    li.appendChild(marca);
    const botones = document.createElement("div");
    botones.className = "botones-entrada";
    if (ficha.pdfBlob) botones.appendChild(botonEntrada("Abrir la entrada", "#i-entrada", () => abrirEntrada(ficha.localizador), true));
    if (ficha.estado === "pendiente_pago" && ficha.pasarela && /^\/clon-museos\/[\w-]+$/.test(ficha.pasarela)) {
      const pagar = Object.assign(document.createElement("a"), {href: ficha.pasarela, className: "principal",
                                                                 textContent: "Ir a pagar"});
      botones.appendChild(pagar);
    }
    botones.appendChild(botonEntrada("Borrar", "#i-cerrar", async () => {
      if (!confirm(`¿Borrar de este dispositivo la entrada de ${ficha.nombre}? No se anula la compra.`)) return;
      await borrarFicha(ficha.localizador);
      await pintarEntradas();
      $("ver-entradas").focus();
    }));
    li.appendChild(botones);
    ul.appendChild(li);
  }
  // El botón se ve siempre: también sirve para añadir una entrada que ya se tiene.
  $("sin-entradas").hidden = lista.length > 0;
  $("anadir-entrada").classList.toggle("principal", lista.length === 0);
  $("ver-entradas").dataset.cuantas = String(lista.length);
  rotularEntradas();
}

function rotularEntradas() {
  const abierto = !$("mis-entradas").hidden;
  const cuantas = Number($("ver-entradas").dataset.cuantas || 0);
  $("ver-entradas-texto").textContent = abierto ? "Volver a la conversación"
    : cuantas ? `Mis entradas (${cuantas})` : "Mis entradas";
  $("ver-entradas").querySelector("use").setAttribute("href", abierto ? "#i-cerrar" : "#i-entrada");
}

function mostrarEntradas(abrir) {
  if (!abrir) abrirFormularioEntrada(false);
  $("mis-entradas").hidden = !abrir;
  rotularEntradas();
  document.body?.classList.toggle("viendo-entradas", abrir);
  if (!abrir) bajarConversacion();
  $("ver-entradas").setAttribute("aria-expanded", String(abrir));
  if (abrir) $("titulo-entradas").focus?.();
}

function iniciarMisEntradas() {
  $("titulo-entradas").tabIndex = -1;
  $("ver-entradas").addEventListener("click", () => mostrarEntradas($("mis-entradas").hidden));
  $("cerrar-entradas").addEventListener("click", () => { mostrarEntradas(false); $("ver-entradas").focus(); });
  $("mis-entradas").addEventListener("keydown", e => {
    if (e.key === "Escape") { mostrarEntradas(false); $("ver-entradas").focus(); }
  });
  // Al volver a PuenteVoz (p. ej. desde la pasarela) se mira si ya se ha pagado.
  document.addEventListener("visibilitychange", () => { if (!document.hidden) revisarPendientes(); });
  globalThis.addEventListener?.("pageshow", () => revisarPendientes());
  revisarPendientes().then(pintarEntradas).catch(() => {});
  iniciarAnadirEntrada();
}

// --- Añadir una entrada que ya tengo -----------------------------------------------------------------
// Para las que no compró PuenteVoz (o antes de que supiera guardarlas): el PDF se elige en el dispositivo
// (en la tablet, el selector del sistema; suele estar en Descargas) y se guarda junto a la ficha, como las
// compradas. Nada va al servidor.
const PDF_MAXIMO = 5 * 2 ** 20;

function abrirFormularioEntrada(abrir) {
  const form = $("form-entrada");
  if (!form) return;
  form.hidden = !abrir;
  $("anadir-entrada").hidden = abrir;
  $("anadir-entrada").setAttribute("aria-expanded", String(abrir));
  $("error-entrada").hidden = true;
  if (abrir) {
    $("aviso-entradas").textContent = "";
    form.reset();
    form.scrollIntoView?.({block: "start"});
    $("entrada-pdf").focus();
  }
}

function errorEntrada(texto, campo) {
  const error = $("error-entrada");
  error.textContent = texto;
  error.hidden = false;
  for (const c of camposEntrada()) c.removeAttribute("aria-invalid");
  if (campo) { campo.setAttribute("aria-invalid", "true"); campo.focus(); }
}
const camposEntrada = () => $("form-entrada").querySelectorAll("input");

async function leerPdf(archivo) {
  if (!archivo) return null;
  if (archivo.size === 0 || archivo.size > PDF_MAXIMO) throw new Error("El PDF es demasiado grande (máximo 5 MB).");
  const cabeza = new Uint8Array(await archivo.slice(0, 5).arrayBuffer());
  if (String.fromCharCode(...cabeza) !== "%PDF-") throw new Error("Ese archivo no es un PDF. Elige el PDF de la entrada.");
  return new Blob([await archivo.arrayBuffer()], {type: "application/pdf"});
}

async function guardarEntradaPropia(e) {
  e.preventDefault();
  const valor = id => $(id).value.trim();
  const nombre = valor("entrada-nombre"), fecha = valor("entrada-dia"), hora = valor("entrada-hora");
  const localizador = valor("entrada-localizador").toUpperCase();
  if (!nombre) return errorEntrada("Escribe para qué es la entrada, por ejemplo el nombre del museo.", $("entrada-nombre"));
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return errorEntrada("Elige el día de la entrada.", $("entrada-dia"));
  if (localizador && !LOCALIZADOR.test(localizador)) {
    $("entrada-localizador").closest("details").open = true;
    return errorEntrada("El localizador solo puede llevar letras, números y guiones.", $("entrada-localizador"));
  }
  const ficha = {localizador: localizador || `propia-${Date.now()}`, propia: true, nombre, fecha,
                 hora: /^\d{2}:\d{2}$/.test(hora) ? hora : null, sede: valor("entrada-sede") || null,
                 entradas: null, importe: null, estado: "comprada", creada: Date.now(), pasarela: null, pdfBlob: null};
  if (caduca(ficha)) {
    return errorEntrada(`Ese día ya pasó hace más de ${DIAS_TRAS_EVENTO} días: la entrada se borraría sola.`, $("entrada-dia"));
  }
  try {
    ficha.pdfBlob = await leerPdf($("entrada-pdf").files?.[0]);
  } catch (error) {
    return errorEntrada(error.message, $("entrada-pdf"));
  }
  const existentes = await todasLasEntradas().catch(() => []);
  if (localizador && existentes.some(f => f.localizador === localizador)) {
    return errorEntrada("Ya tienes guardada una entrada con ese localizador.", $("entrada-localizador"));
  }
  try {
    await guardarFicha(ficha);
  } catch (_) {
    return errorEntrada("No he podido guardarla en este dispositivo.");
  }
  abrirFormularioEntrada(false);
  await pintarEntradas();
  $("aviso-entradas").textContent = `Guardada la entrada de ${nombre}.`;
  $("titulo-entradas").focus?.();
}

function iniciarAnadirEntrada() {
  if (!$("form-entrada")) return;
  $("anadir-entrada").addEventListener("click", () => abrirFormularioEntrada(true));
  $("cancelar-entrada").addEventListener("click", () => { abrirFormularioEntrada(false); $("anadir-entrada").focus(); });
  $("form-entrada").addEventListener("submit", guardarEntradaPropia);
  // Al corregir un campo se quita su marca de error y el aviso (no se queda un error que ya no es).
  $("form-entrada").addEventListener("input", e => {
    if (e.target.getAttribute("aria-invalid") !== "true") return;
    e.target.removeAttribute("aria-invalid");
    $("error-entrada").hidden = true;
  });
}
