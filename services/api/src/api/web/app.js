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
  // Además de páginas externas, los enlaces de un solo uso del servidor a la pasarela o la entrada del clon.
  if (enlace && (/^https?:\/\//i.test(enlace) || /^\/clon-museos\/[\w-]+$/.test(enlace))) {
    d.appendChild(document.createElement("br"));
    const a = document.createElement("a");
    a.href = enlace; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = etiqueta;
    d.appendChild(a);
  }
  chat.appendChild(d); bajarConversacion();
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

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { ...opciones, headers: cabeceras(opciones.headers) });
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
    try {
      const resultado = await api("/api/sesiones/" + sesionOrigen + "/borrador/campo", {
        method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({etiqueta, valor: entrada.value, revision})
      });
      if (sesion === sesionOrigen && mostrarVigente(resultado)) $(botonEditar.id)?.focus();
    } catch (e) {
      if (sesion === sesionOrigen) {
        error.textContent = e.message;
        error.hidden = false;
        entrada.disabled = guardar.disabled = cancelar.disabled = false;
        entrada.focus();
      }
    } finally {
      cerrarTurno(sesionOrigen, false);
    }
  });
}

function mostrarRespuesta(r) {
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
  }[r.motivo] ?? (consultaManual ? "Consultar la página oficial" : undefined);
  burbuja(r.texto, "sistema", municipal && !consultaManual ? null : r.url_portal, etiquetaPortal);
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
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});
comprobarServidor();
iniciarConversacion();
