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
    const centro = typeof msg.centro === "string" ? msg.centro.trim().slice(0, 150) : "";
    const trabajo = {origen: emisor.tab.id, nombre: msg.nombre.slice(0, 250), centro,
      apertura: msg.apertura, enviada: false};
    try {
      await trabajos.set({[tab.id]: trabajo});
      await extensionMunicipal.tabs.update(tab.id, {url: destino.href});
    } catch (error) {
      await retirar(tab.id);
      throw error;
    }
    return true;
  }
  if (["enfocar", "cerrar", "autorizar-aviso"].includes(msg.tipo) && origen.protocol === "http:" && origen.pathname === "/" &&
      ["localhost", "127.0.0.1"].includes(origen.hostname)) {
    const entradas = Object.entries(await trabajos.get(null));
    const propia = entradas.find(([, t]) => t.origen === emisor.tab.id && t.apertura === msg.apertura);
    if (propia && msg.tipo === "enfocar" && propia[1].bloqueo) {
      const destino = propia[1].hija ?? Number(propia[0]);
      const pestaña = await extensionMunicipal.tabs.get(destino);
      const url = new URL(pestaña.url);
      if (url.origin !== listado.origin || !url.pathname.startsWith("/apuntate-online/")) return null;
      await extensionMunicipal.tabs.update(destino, {active: true});
      return true;
    }
    if (propia && msg.tipo === "autorizar-aviso") {
      const [id, trabajo] = propia;
      if (!trabajo.aviso || trabajo.aviso.id !== msg.avisoId || trabajo.avisoAplicado) return null;
      const destino = trabajo.hija ?? Number(id);
      const pestaña = await extensionMunicipal.tabs.get(destino);
      const url = new URL(pestaña.url);
      if (url.origin !== listado.origin || !url.pathname.startsWith("/apuntate-online/")) return null;
      trabajo.avisoAplicado = true; // consumir antes de enviar el clic
      trabajo.aviso = null;
      await trabajos.set({[id]: trabajo});
      try {
        if (await extensionMunicipal.tabs.sendMessage(destino, {tipo: "aplicar-aviso", avisoId: msg.avisoId})) return true;
      } catch (_) { /* la página puede haber cambiado después del permiso */ }
      await extensionMunicipal.tabs.sendMessage(trabajo.origen, {
        tipo: "bloqueo", apertura: trabajo.apertura, bloqueo: trabajo.bloqueo, aviso: null
      }).catch(() => {});
      return null;
    }
    if (propia && msg.tipo === "cerrar") await retirar(Number(propia[0]));
    return null;
  }
  if (origen.origin !== listado.origin || !origen.pathname.startsWith("/apuntate-online/")) return null;
  const coincidencia = await trabajoMunicipal(emisor, msg.tipo);
  if (!coincidencia) return null;
  const {id, trabajo} = coincidencia;
  if (msg.tipo === "actividad") return {nombre: trabajo.nombre, centro: trabajo.centro,
    enviada: trabajo.enviada, continuada: trabajo.continuada};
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
  if (msg.tipo === "bloqueo" && trabajo.enviada &&
      (trabajo.hija == null || trabajo.hija === emisor.tab.id) &&
      ["identificacion", "verificacion", "condicion", "aviso"].includes(msg.bloqueo)) {
    const v = msg.aviso;
    const aviso = !trabajo.avisoAplicado && ["aviso", "condicion"].includes(msg.bloqueo) && v &&
      typeof v.id === "string" && /^[a-f0-9-]{36}$/.test(v.id) &&
      typeof v.texto === "string" && v.texto.length > 0 && v.texto.length <= 420 &&
      typeof v.boton === "string" && /^(?:aceptar|acceptar|continuar|confirmar|cerrar aviso)$/i.test(v.boton)
      ? {id: v.id, texto: v.texto, boton: v.boton} : null;
    if (trabajo.bloqueo === msg.bloqueo && trabajo.aviso?.id === aviso?.id) return true;
    trabajo.bloqueo = msg.bloqueo;
    trabajo.aviso = aviso;
    await trabajos.set({[id]: trabajo});
    await extensionMunicipal.tabs.sendMessage(trabajo.origen, {
      tipo: "bloqueo", apertura: trabajo.apertura, bloqueo: msg.bloqueo, aviso
    }).catch(() => {});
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
