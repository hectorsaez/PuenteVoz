const extensionMunicipal = globalThis.browser ?? globalThis.chrome;
document.documentElement.dataset.puentevozMunicipal = "2";

document.addEventListener("puentevoz-abrir", async event => {
  const {apertura, nombre, url} = event.detail;
  try {
    if (await extensionMunicipal.runtime.sendMessage({tipo: "abrir", apertura, nombre, url})) return;
  } catch (_) { /* la extensión puede perder el permiso de abrir pestañas */ }
  document.dispatchEvent(new CustomEvent("puentevoz-formulario", {detail: {apertura, campos: []}}));
});

document.addEventListener("puentevoz-cerrar", event => {
  extensionMunicipal.runtime.sendMessage({tipo: "cerrar", apertura: event.detail.apertura}).catch(() => {});
});

extensionMunicipal.runtime.onMessage.addListener(msg => {
  if (msg.tipo === "formulario") {
    document.dispatchEvent(new CustomEvent("puentevoz-formulario", {detail: msg}));
  }
});
