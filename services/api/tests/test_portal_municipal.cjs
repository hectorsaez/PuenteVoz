const {readFileSync} = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const test = require("node:test");
const codigo = readFileSync(path.join(__dirname, "../extension-municipal/portal.js"), "utf8");

function boton(indice, texto) {
  const prefijo = "dataGridDestacados:" + indice + ":";
  return {
    id: prefijo + "j_idt244", innerText: "Inscribirse", textContent: "Inscribirse", pulsaciones: 0,
    parentElement: {id: prefijo + "j_idt218_content", innerText: texto},
    closest: () => null, getClientRects: () => [1], click() { this.pulsaciones++; }
  };
}
async function abrir(botones, {enviada = false, titulo = "", campos = [], actividad = "", enlace = ""} = {}) {
  const nombre = "Celebración intergeneracional de Navidad: circo Wonderland";
  const mensajes = [];
  const visible = {getClientRects: () => [1]};
  const entorno = {
    URL, location: {origin: "https://www.valencia.es", href: "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
      assign: url => mensajes.push({tipo: "navegacion", url})},
    chrome: {runtime: {sendMessage: async msg => {
      mensajes.push(msg);
      return msg.tipo === "actividad" ? {nombre, enviada} : true;
    }}},
    document: {
      body: {},
      querySelectorAll: selector => {
        if (selector.includes("#carruseles")) return botones;
        if (selector.startsWith("h1")) return titulo ? [{...visible, innerText: titulo}] : [];
        if (selector === "tr") return actividad ? [{...visible, innerText: actividad}] : [];
        if (selector === "a[href]") return enlace ? [{...visible, innerText: "Formulario de inscripción", href: enlace,
          closest: () => ({innerText: actividad})}] : [];
        if (selector === "form") return [{...visible, querySelectorAll: () => campos.map(([etiqueta, type]) => ({
          ...visible, type, labels: [{innerText: etiqueta}], getAttribute: () => null
        }))}];
        return [];
      }
    },
    getComputedStyle: () => ({visibility: "visible"}), setTimeout() {}, clearTimeout() {},
    MutationObserver: class {observe() {} disconnect() {}}
  };
  await vm.runInNewContext(codigo, entorno);
  return mensajes;
}
test("abre solo la ficha del circo entre varias actividades", async () => {
  const botones = [boton(0, "Celebración de San Donís"), boton(1, "Celebración Intergeneracional Navidad - Circo")];
  await abrir(botones);
  assert.deepEqual(botones.map(b => b.pulsaciones), [0, 1]);
});
test("dos fichas coincidentes requieren intervención", async () => {
  const botones = [boton(0, "Navidad - Circo"), boton(1, "Circo Wonderland")];
  await abrir(botones);
  assert.deepEqual(botones.map(b => b.pulsaciones), [0, 0]);
});
test("devuelve etiquetas de la solicitud confirmada y omite contraseñas", async () => {
  const mensajes = await abrir([], {enviada: true, actividad: "Navidad - Circo", titulo: "Solicitud avanzada de inscripción",
    campos: [["Nombre*", "text"], ["Teléfono*", "text"], ["Contraseña", "password"]]});
  const resultado = mensajes.find(m => m.tipo === "resultado");
  assert.deepEqual(Array.from(resultado.campos), ["Nombre*", "Teléfono*"]);
});
test("no confunde los campos del listado o de otro evento con la solicitud", async () => {
  const mensajes = await abrir([], {enviada: true, actividad: "Celebración de San Donís", titulo: "Solicitud avanzada de inscripción",
    campos: [["Nombre*", "text"], ["Teléfono*", "text"]]});
  assert.equal(mensajes.some(m => m.tipo === "resultado"), false);
});

test("sigue el enlace al formulario de la actividad en el mismo portal", async () => {
  const enlace = "https://www.valencia.es/apuntate-online/solicitud.xhtml";
  const mensajes = await abrir([], {enviada: true, actividad: "Navidad - Circo", enlace});
  assert.equal(mensajes.find(m => m.tipo === "navegacion")?.url, enlace);
});

test("devuelve la solicitud a la pestaña de PuenteVoz sin activar el portal", async () => {
  const codigoSesion = readFileSync(path.join(__dirname, "../extension-municipal/sesion.js"), "utf8");
  const almacen = {}, pestañas = [], resultados = [];
  let gestionar;
  const chrome = {
    runtime: {onMessage: {addListener: listener => gestionar = listener}},
    storage: {session: {
      get: async id => id === null ? {...almacen} : {[id]: almacen[id]},
      set: async datos => Object.assign(almacen, datos),
      remove: async id => { delete almacen[id]; }
    }},
    tabs: {
      create: async datos => { pestañas.push(datos); return {id: 20}; }, update: async () => {},
      remove: async id => pestañas.push(id), sendMessage: async (id, msg) => resultados.push([id, msg]),
      onRemoved: {addListener() {}}
    }
  };
  vm.runInNewContext(codigoSesion, {chrome, URL});
  const llamada = (msg, id, url) => new Promise(resolve => gestionar(msg, {tab: {id}, url, frameId: 0}, resolve));
  const app = "http://localhost:8000/", portal = "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4";
  const apertura = "12345678-0000-0000-0000-000000000001";
  assert.equal(await llamada({tipo: "abrir", apertura, nombre: "Circo", url: portal}, 10, app), true);
  assert.equal(pestañas[0].active, false);
  assert.equal(await llamada({tipo: "entrada"}, 20, portal), true);
  assert.equal(await llamada({tipo: "entrada"}, 20, portal), null);
  await llamada({tipo: "resultado", campos: ["Nombre"]}, 20, "https://otro.example/apuntate-online/actividades.xhtml");
  assert.equal(resultados.length, 0);
  await llamada({tipo: "resultado", campos: ["Nombre"]}, 20, portal);
  assert.equal(pestañas.at(-1), 20);
  assert.equal(resultados[0][0], 10);
  assert.equal(resultados[0][1].apertura, apertura);
  assert.deepEqual(Array.from(resultados[0][1].campos), ["Nombre"]);
});
