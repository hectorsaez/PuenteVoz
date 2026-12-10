const extensionMunicipal = globalThis.browser ?? globalThis.chrome;
const portal = "https://www.valencia.es/apuntate-online/";
const listado = new URL("actividades.xhtml", portal);
const trabajos = extensionMunicipal.storage.session;

async function retirar(id) {
  await trabajos.remove(String(id));
  await extensionMunicipal.tabs.remove(id).catch(() => {});
}

async function mensaje(msg, emisor) {
  if (!emisor.tab || emisor.frameId !== 0 || !emisor.url) return null;
  const origen = new URL(emisor.url);
  if (msg.tipo === "abrir" && origen.protocol === "http:" && origen.pathname === "/" &&
      ["localhost", "127.0.0.1"].includes(origen.hostname)) {
    const destino = new URL(msg.url);
    if (destino.origin !== listado.origin || destino.pathname !== listado.pathname ||
        typeof msg.nombre !== "string" || !msg.nombre.trim() ||
        typeof msg.apertura !== "string" || !/^[a-f0-9-]{36}$/.test(msg.apertura)) return null;
    const tab = await extensionMunicipal.tabs.create({url: "about:blank", active: false});
    const trabajo = {origen: emisor.tab.id, nombre: msg.nombre.slice(0, 250), apertura: msg.apertura, enviada: false};
    try {
      await trabajos.set({[tab.id]: trabajo});
      await extensionMunicipal.tabs.update(tab.id, {url: destino.href});
    } catch (error) {
      await retirar(tab.id);
      throw error;
    }
    return true;
  }
  if (msg.tipo === "cerrar") {
    const entradas = Object.entries(await trabajos.get(null));
    const propia = entradas.find(([, t]) => t.origen === emisor.tab.id && t.apertura === msg.apertura);
    if (propia) await retirar(Number(propia[0]));
    return null;
  }
  if (origen.origin !== listado.origin || !origen.pathname.startsWith("/apuntate-online/")) return null;
  const id = String(emisor.tab.id);
  const trabajo = (await trabajos.get(id))[id];
  if (!trabajo) return null;
  if (msg.tipo === "actividad") return {nombre: trabajo.nombre, enviada: trabajo.enviada, continuada: trabajo.continuada};
  if (msg.tipo === "entrada" && !trabajo.enviada && origen.pathname === listado.pathname) {
    trabajo.enviada = true;
    await trabajos.set({[id]: trabajo});
    return true;
  }
  if (msg.tipo === "continuar" && trabajo.enviada && !trabajo.continuada) {
    trabajo.continuada = true;
    await trabajos.set({[id]: trabajo});
    return true;
  }
  if (msg.tipo === "resultado" && Array.isArray(msg.campos)) {
    const campos = trabajo.enviada
      ? msg.campos.filter(c => typeof c === "string" && c.length <= 100).slice(0, 40) : [];
    await retirar(emisor.tab.id);
    await extensionMunicipal.tabs.sendMessage(trabajo.origen, {tipo: "formulario", apertura: trabajo.apertura, campos}).catch(() => {});
  }
  return null;
}

extensionMunicipal.runtime.onMessage.addListener((msg, emisor, respuesta) => {
  mensaje(msg, emisor).then(respuesta, () => respuesta(null));
  return true;
});
extensionMunicipal.tabs.onRemoved.addListener(async id => {
  const entradas = Object.entries(await trabajos.get(null));
  await trabajos.remove(String(id));
  await Promise.all(entradas.filter(([, t]) => t.origen === id).map(([tab]) => retirar(Number(tab))));
});
