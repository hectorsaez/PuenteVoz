"use strict";
// Cliente móvil: graba con el micrófono, convierte a WAV 16 kHz mono y lo envía al servidor.
const SR = 16000;
const MAX_SEGUNDOS = 30;
const $ = id => document.getElementById(id);
const chat = $("chat"), estado = $("estado"), boton = $("hablar");

// El token llega en el fragmento de la URL (#t=...), que el navegador no envía al servidor.
const m = location.hash.match(/[#&]t=([^&]+)/);
if (m) { sessionStorage.setItem("pv_token", decodeURIComponent(m[1])); history.replaceState(null, "", location.pathname); }
const cabeceras = (extra = {}) => {
  const t = sessionStorage.getItem("pv_token");
  return t ? { ...extra, Authorization: "Bearer " + t } : extra;
};

let sesion = null, grabador = null, flujo = null, trozos = [], temporizador = null;
let aperturaMunicipal = null;

// --- Voz de las respuestas (TTS del servidor) ---
// Un único elemento <audio> reutilizado: se "desbloquea" con el primer toque del usuario
// (necesario en iOS) y después puede reproducir sin nuevos gestos.
const reproductor = new Audio();
const SILENCIO = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";
let vozDisponible = false, vozActiva = localStorage.getItem("pv_voz") !== "0", urlAudio = null;
const botonVoz = $("voz"), botonRepetir = $("repetir");

function pintarVoz() { botonVoz.textContent = vozActiva ? "🔊" : "🔇"; }
function desbloquearAudio() { reproductor.src = SILENCIO; reproductor.play().catch(() => {}); }
function callar() { reproductor.pause(); }

async function hablar() {
  if (!vozDisponible || !sesion) return;
  try {
    const r = await fetch("/api/sesiones/" + sesion + "/voz", { headers: cabeceras() });
    if (!r.ok) return;
    const url = URL.createObjectURL(await r.blob());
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
  d.textContent = texto;
  if (enlace && /^https?:\/\//i.test(enlace)) {
    d.appendChild(document.createElement("br"));
    const a = document.createElement("a");
    a.href = enlace; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = etiqueta;
    d.appendChild(a);
  }
  chat.appendChild(d); chat.scrollTop = chat.scrollHeight;
}
const ponerEstado = (t, ocupado = false) => { estado.textContent = t; boton.disabled = ocupado; };

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { ...opciones, headers: cabeceras(opciones.headers) });
  if (r.status === 401) throw new Error("Acceso no autorizado. Abre de nuevo el enlace que muestra el servidor.");
  if (!r.ok) {
    let msg = "Error " + r.status;
    try { msg = (await r.json()).detail || msg; } catch (_) {}
    throw new Error(msg);
  }
  return r.status === 204 ? null : r.json();
}

async function nuevaConversacion() {
  cerrarApertura();
  $("borrador").hidden = true;
  $("campos").replaceChildren();
  if (sesion) api("/api/sesiones/" + sesion, { method: "DELETE" }).catch(() => {});
  callar(); chat.textContent = ""; sesion = null;
  try {
    const d = await api("/api/sesiones", { method: "POST" });
    sesion = d.sesion_id; burbuja(d.pregunta, "sistema"); ponerEstado("");
  } catch (e) { burbuja(e.message, "error"); ponerEstado("Sin conexión con el servidor", true); }
}

function cerrarApertura() {
  if (!aperturaMunicipal) return;
  const {apertura, limite} = aperturaMunicipal;
  aperturaMunicipal = null;
  clearTimeout(limite);
  document.dispatchEvent(new CustomEvent("puentevoz-cerrar", {detail: {apertura}}));
}

async function recibirFormulario(apertura, campos) {
  if (aperturaMunicipal?.apertura !== apertura) return;
  const sesionOrigen = sesion;
  cerrarApertura();
  try {
    const r = await api("/api/sesiones/" + sesionOrigen + "/formulario-municipal", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({apertura, campos})
    });
    if (sesion === sesionOrigen) {
      mostrarRespuesta(r);
      if (vozActiva) hablar();
    }
  } catch (e) { if (sesion === sesionOrigen) burbuja(e.message, "error"); }
}

document.addEventListener("puentevoz-formulario", event => {
  const {apertura, campos} = event.detail || {};
  if (Array.isArray(campos)) recibirFormulario(apertura, campos);
});

function mostrarRespuesta(r) {
  const municipal = ["listado_municipal", "confirmar_apertura"].includes(r.motivo) || r.apertura_municipal;
  burbuja(r.texto, "sistema", municipal || r.motivo === "formulario_no_verificado" ? null : r.url_portal,
          r.motivo === "formulario_verificado" ? "Consultar la fuente" : undefined);
  if (aperturaMunicipal && !r.apertura_municipal) cerrarApertura();
  const campos = r.campos_formulario || [];
  const confirmados = new Set(r.campos_confirmados);
  $("borrador").hidden = !campos.length;
  $("campos").replaceChildren();
  for (const etiqueta of campos) {
    const fila = document.createElement("div"), nombre = document.createElement("dt"), valor = document.createElement("dd");
    nombre.textContent = etiqueta;
    valor.textContent = confirmados.has(etiqueta) ? "Confirmado" : "Sin preparar";
    fila.append(nombre, valor);
    $("campos").appendChild(fila);
  }
  if (r.siguiente_modulo !== "abrir_formulario_municipal") return;
  const apertura = r.apertura_municipal;
  if (!apertura || aperturaMunicipal?.apertura === apertura) return;
  cerrarApertura();
  aperturaMunicipal = {apertura, limite: setTimeout(() => recibirFormulario(apertura, []), 22000)};
  if (document.documentElement.dataset.puentevozMunicipal !== "3") {
    burbuja("Para ver el formulario aquí, activa o actualiza la extensión municipal de PuenteVoz.", "sistema");
    recibirFormulario(apertura, []);
    return;
  }
  document.dispatchEvent(new CustomEvent("puentevoz-abrir", {detail: {apertura, nombre: r.propuesta.nombre, url: r.url_portal}}));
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

async function empezar() {
  desbloquearAudio();  // gesto del usuario: permite reproducir la respuesta después
  callar();            // la voz del asistente no debe entrar en la grabación
  if (!sesion) return nuevaConversacion();
  try {
    flujo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    const seguro = window.isSecureContext;
    burbuja(seguro ? "No tengo permiso para usar el micrófono. Actívalo en los ajustes del navegador."
                   : "El navegador solo permite el micrófono en páginas HTTPS. Abre la dirección https:// del servidor.", "error");
    return;
  }
  trozos = [];
  grabador = new MediaRecorder(flujo);
  grabador.ondataavailable = ev => ev.data.size && trozos.push(ev.data);
  grabador.onstop = enviar;
  grabador.start();
  boton.classList.add("grabando"); boton.textContent = "⏹ Pulsa para terminar";
  ponerEstado("Escuchando…");
  temporizador = setTimeout(parar, MAX_SEGUNDOS * 1000);
}

function parar() {
  clearTimeout(temporizador);
  if (grabador && grabador.state !== "inactive") grabador.stop();
  flujo && flujo.getTracks().forEach(t => t.stop());
  boton.classList.remove("grabando"); boton.textContent = "🎤 Pulsa para hablar";
}

async function enviar() {
  ponerEstado("Enviando…", true);
  try {
    const wav = await aWav(new Blob(trozos, { type: grabador.mimeType }));
    const d = await api("/api/sesiones/" + sesion + "/audio", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
    burbuja(d.transcripcion || "(no se ha entendido nada)", "usuario");
    mostrarRespuesta(d.respuesta);
    ponerEstado("");
    if (vozActiva) hablar();
  } catch (e) { burbuja(e.message, "error"); ponerEstado(""); }
  boton.disabled = false;
}

boton.addEventListener("click", () => (grabador && grabador.state === "recording") ? parar() : empezar());
$("nueva").addEventListener("click", nuevaConversacion);
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});
nuevaConversacion();
