const extensionMunicipal = globalThis.browser ?? globalThis.chrome;
document.documentElement.dataset.puentevozMunicipal = "11";

document.addEventListener("puentevoz-abrir", async event => {
  const {apertura, nombre, centro, url} = event.detail;
  try {
    if (await extensionMunicipal.runtime.sendMessage({tipo: "abrir", apertura, nombre, centro, url})) return;
  } catch (_) { /* la extensión puede perder el permiso de abrir pestañas */ }
  document.dispatchEvent(new CustomEvent("puentevoz-formulario", {
    detail: {apertura, campos: [], fallo: "extension_no_disponible"}
  }));
});

document.addEventListener("puentevoz-cerrar", event => {
  extensionMunicipal.runtime.sendMessage({tipo: "cerrar", apertura: event.detail.apertura}).catch(() => {});
});

document.addEventListener("puentevoz-enfocar", event => {
  extensionMunicipal.runtime.sendMessage({tipo: "enfocar", apertura: event.detail.apertura}).catch(() => {});
});

document.addEventListener("puentevoz-autorizar-aviso", event => {
  const {apertura, avisoId} = event.detail || {};
  extensionMunicipal.runtime.sendMessage({tipo: "autorizar-aviso", apertura, avisoId}).catch(() => {});
});

extensionMunicipal.runtime.onMessage.addListener(msg => {
  if (msg.tipo === "bloqueo") {
    document.dispatchEvent(new CustomEvent("puentevoz-bloqueo", {detail: msg}));
  }
  if (msg.tipo === "formulario") {
    document.dispatchEvent(new CustomEvent("puentevoz-formulario", {detail: msg}));
  }
});
