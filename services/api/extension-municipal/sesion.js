const extensionMunicipal = globalThis.browser ?? globalThis.chrome;
const portal = "https://www.valencia.es/apuntate-online/";
const listado = new URL("actividades.xhtml", portal);
const trabajos = extensionMunicipal.storage.session;

async function retirar(id) {
  const clave = String(id);
  const trabajo = (await trabajos.get(clave))[clave];
  await trabajos.remove(clave);
  const ids = [id, trabajo?.hija].filter(Number.isInteger);
  await Promise.all(ids.map(tab => extensionMunicipal.tabs.remove(tab).catch(() => {})));
}

// Una solicitud puede continuar en la misma pestaña o en una hija abierta por el portal.
async function trabajoMunicipal(emisor, tipo) {
  const id = String(emisor.tab.id);
  const directo = (await trabajos.get(id))[id];
  if (directo) return {id, trabajo: directo};
  if (!Number.isInteger(emisor.tab.openerTabId)) return null;
  const padre = String(emisor.tab.openerTabId);
  const trabajo = (await trabajos.get(padre))[padre];
  if (!trabajo?.enviada || (trabajo.hija != null && trabajo.hija !== emisor.tab.id)) return null;
  if (trabajo.hija == null) {
    if (tipo !== "actividad") return null;
    trabajo.hija = emisor.tab.id;
    await trabajos.set({[padre]: trabajo});
  }
  return {id: padre, trabajo};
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
  const coincidencia = await trabajoMunicipal(emisor, msg.tipo);
  if (!coincidencia) return null;
  const {id, trabajo} = coincidencia;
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
    // Un temporizador del listado no debe cancelar una solicitud ya abierta en su hija.
    if (!campos.length && trabajo.hija != null && trabajo.hija !== emisor.tab.id) return null;
    await retirar(Number(id));
    await extensionMunicipal.tabs.sendMessage(trabajo.origen, {tipo: "formulario", apertura: trabajo.apertura, campos}).catch(() => {});
  }
  return null;
}

let pendiente = Promise.resolve();
extensionMunicipal.runtime.onMessage.addListener((msg, emisor, respuesta) => {
  const turno = pendiente.then(() => mensaje(msg, emisor));
  pendiente = turno.catch(() => {});
  turno.then(respuesta, () => respuesta(null));
  return true;
});
extensionMunicipal.tabs.onRemoved.addListener(async id => {
  const entradas = Object.entries(await trabajos.get(null));
  await trabajos.remove(String(id));
  await Promise.all(entradas.filter(([, t]) => t.origen === id).map(([tab]) => retirar(Number(tab))));
});
