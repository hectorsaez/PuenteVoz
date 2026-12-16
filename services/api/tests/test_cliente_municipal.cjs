const {readFileSync} = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const test = require("node:test");
const codigo = readFileSync(path.join(__dirname, "../src/api/web/app.js"), "utf8");

test("la app pinta un borrador real desde los campos recibidos y no repite la apertura", async () => {
  function nodo() {
    const clases = new Set();
    const listeners = new Map();
    return {children: [], atributos: {}, listeners, append(...args) { this.children.push(...args); },
      appendChild(arg) { this.children.push(arg); }, replaceChildren() { this.children = []; },
      classList: {
        toggle(nombre, activada = !clases.has(nombre)) {
          if (activada) clases.add(nombre);
          else clases.delete(nombre);
          return activada;
        },
        contains(nombre) { return clases.has(nombre); }
      }, addEventListener(tipo, fn) { listeners.set(tipo, fn); }, focus() {}, dataset: {}, style: {setProperty() {}},
      setAttribute(nombre, valor) { this.atributos[nombre] = valor; },
      querySelector() { return nodo(); }};
  }
  const nodos = new Map(), escuchas = new Map(), eventos = [], posts = [], ediciones = [];
  const temporizadores = new Map();
  const memoriaSesion = new Map();
  let secuencia = 0;
  const doc = {
    documentElement: {dataset: {puentevozMunicipal: "8"}, style: {setProperty() {}}},
    createElement: nodo,
    createElementNS(namespaceURI, etiqueta) { return Object.assign(nodo(), {namespaceURI, etiqueta}); },
    getElementById(id) { if (!nodos.has(id)) nodos.set(id, nodo()); return nodos.get(id); },
    addEventListener(nombre, fn) { escuchas.set(nombre, fn); },
    dispatchEvent(e) { eventos.push(e); escuchas.get(e.type)?.(e); }
  };
  const ctx = vm.createContext({
    document: doc, location: {hash: ""}, localStorage: {getItem: () => "0"},
    sessionStorage: {getItem: k => memoriaSesion.get(k), setItem: (k, v) => memoriaSesion.set(k, v),
      removeItem: k => memoriaSesion.delete(k)}, navigator: {},
    Audio: class {pause() {}}, CustomEvent: class {constructor(type, x) {this.type = type; this.detail = x.detail;}},
    setTimeout: fn => { temporizadores.set(++secuencia, fn); return secuencia; },
    clearTimeout: id => temporizadores.delete(id),
    setInterval: () => 1, matchMedia: () => ({matches: false}),
    performance: {now: () => 0}, AbortController: class {abort() {}},
    fetch: async (url, opts) => ({ok: true, json: async () => {
      if (url === "/api/salud") return {voz: false};
      if (url === "/api/sesiones") return {sesion_id: "sesion-test", pregunta: "¿En qué puedo ayudarte?"};
      if (url === "/api/sesiones/sesion-test/borrador/campo") {
        assert.equal(opts.method, "PUT");
        const edicion = JSON.parse(opts.body);
        ediciones.push(edicion);
        return {revision: edicion.revision + 1, texto: "Borrador guardado.",
          campos_formulario: ["Domicilio*"], campos_editables: ["Domicilio*"],
          campos_confirmados: ["Domicilio*"], valores_confirmados: {"Domicilio*": edicion.valor}};
      }
      if (url === "/api/sesiones/sesion-test/reanudar-formulario") {
        assert.deepEqual(JSON.parse(opts.body), {extension_disponible: true});
        return {revision: 10, motivo: "listado_municipal", texto: "Ya puedes usar la extensión."};
      }
      if (url === "/api/sesiones/sesion-test/bloqueo-municipal") {
        const {apertura, bloqueo} = JSON.parse(opts.body);
        return {revision: 2, motivo: "bloqueo_municipal", texto: "Revisa la condición.",
          bloqueo_municipal: bloqueo, apertura_municipal: apertura};
      }
      assert.equal(url, "/api/sesiones/sesion-test/formulario-municipal");
      posts.push(JSON.parse(opts.body));
      if (!posts.at(-1).campos.length) {
        const motivo = posts.at(-1).fallo;
        return {motivo, texto: motivo === "extension_no_disponible" ? "Revisa su permiso en el navegador." : "El portal no ha respondido."};
      }
      return {motivo: "formulario_verificado", texto: "Ya tienes el formulario del circo.",
        campos_formulario: posts.at(-1).campos, campos_confirmados: [], apertura_municipal: null};
    }})
  });
  await vm.runInContext(codigo, ctx);
  const r = {texto: "Buscando", siguiente_modulo: "abrir_formulario_municipal", motivo: "listado_municipal",
    url_portal: "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
    propuesta: {nombre: "Circo"}, apertura_municipal: "solicitud-uno", campos_formulario: []};
  Object.assign(ctx, {r, pendiente: {...r, texto: "¿Confirmas que abra el formulario?",
    motivo: "confirmar_apertura", siguiente_modulo: null, apertura_municipal: null}});
  vm.runInContext("mostrarRespuesta(pendiente)", ctx);
  assert.equal(eventos.length, 0);
  assert.equal(nodos.get("chat").children.at(-1).children.length, 0);
  vm.runInContext("mostrarRespuesta(r); mostrarRespuesta(r)", ctx);
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 1);
  // Un mensaje de una solicitud anterior nunca llega al servidor.
  doc.dispatchEvent({type:"puentevoz-formulario",detail:{apertura:"otra",campos:["Dato ajeno"]}});
  assert.equal(posts.length, 0);
  doc.dispatchEvent({type:"puentevoz-bloqueo",detail:{apertura:"solicitud-uno",bloqueo:"condicion"}});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(nodos.get("revisar-portal").hidden, false);
  assert.equal(eventos.filter(e => e.type === "puentevoz-enfocar").length, 0);
  vm.runInContext('enfocarPortal("solicitud-uno")', ctx);
  assert.equal(eventos.filter(e => e.type === "puentevoz-enfocar").length, 1);
  await vm.runInContext('recibirFormulario("solicitud-uno", ["Nombre*", "Correo electrónico"])', ctx);
  assert.equal(nodos.get("revisar-portal").hidden, true);
  assert.deepEqual(posts, [{apertura: "solicitud-uno", campos: ["Nombre*", "Correo electrónico"]}]);
  assert.equal(nodos.get("borrador").hidden, false);
  assert.deepEqual(nodos.get("campos").children.map(f => f.children[0].textContent), ["Nombre*"]);
  assert.deepEqual(nodos.get("campos").children.map(f => f.children[1].textContent), ["Sin preparar"]);
  assert.equal(nodos.get("chat").children.some(f => f.children.length), false);
  vm.runInContext(`mostrarVigente({revision: 3, texto: "Ya está guardado.",
    campos_formulario: ["Nombre*", "DNI*", "Correo opcional"], campos_confirmados: ["Nombre*", "DNI*"],
    valores_confirmados: {"Nombre*": "Ana María", "DNI*": "12345678Z"}})`, ctx);
  const valores = nodos.get("campos").children.map(fila => fila.children[1]);
  assert.deepEqual(valores.map(valor => valor.children[0].textContent), ["Ana María", "12345678Z"]);
  assert.deepEqual(valores.map(valor => valor.children[1].children[0].atributos.href), ["#i-ok", "#i-ok"]);
  assert.ok(valores.every(valor => valor.children[1].atributos["aria-label"] === "Confirmado"));
  vm.runInContext(`mostrarVigente({revision: 4, texto: "He borrado tus datos.",
    campos_formulario: ["Nombre*", "DNI*"], campos_confirmados: [], valores_confirmados: {}})`, ctx);
  assert.deepEqual(nodos.get("campos").children.map(fila => fila.children[1].textContent), ["Sin preparar", "Sin preparar"]);

  vm.runInContext('mostrarVigente({revision: 5, texto: "Borrador", ' +
    'campos_formulario: ["Domicilio*"], campos_editables: ["Domicilio*"]})', ctx);
  let fila = nodos.get("campos").children[0];
  assert.equal(fila.children[2].children[0].textContent, "Escribir");
  fila.children[2].children[0].listeners.get("click")();
  let editor = fila.children[2].children[1];
  assert.equal(editor.children[0].value, "");
  editor.children[0].value = "Calle de la Pau";
  await editor.listeners.get("submit")({preventDefault() {}});
  fila = nodos.get("campos").children[0];
  assert.equal(fila.children[2].children[0].textContent, "Editar");
  fila.children[2].children[0].listeners.get("click")();
  editor = fila.children[2].children[1];
  assert.equal(editor.children[0].value, "Calle de la Pau");
  editor.children[0].value = "Avenida del Port";
  await editor.listeners.get("submit")({preventDefault() {}});
  assert.deepEqual(ediciones, [
    {etiqueta: "Domicilio*", valor: "Calle de la Pau", revision: 5},
    {etiqueta: "Domicilio*", valor: "Avenida del Port", revision: 6}
  ]);
  assert.equal(nodos.get("campos").children[0].children[1].children[0].textContent, "Avenida del Port");

  // Una revisión de formulario anterior al cambio de tema no vuelve al chat.
  vm.runInContext('mostrarVigente({revision: 9, motivo: "sin_oferta_disponible", texto: "Otra búsqueda"})', ctx);
  const mensajes = nodos.get("chat").children.length;
  assert.equal(vm.runInContext('mostrarVigente({revision: 8, texto: "Error tardío del portal", campos_formulario: ["DNI"]})', ctx), false);
  assert.equal(nodos.get("chat").children.length, mensajes);
  assert.equal(nodos.get("borrador").hidden, true);

  // El circo carece de centro asociado y sigue siendo compatible con la extensión 0.7.
  doc.documentElement.dataset.puentevozMunicipal = "7";
  vm.runInContext('mostrarRespuesta({...r, apertura_municipal: "circo-version-anterior"})', ctx);
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 2);

  // Con centro, una versión anterior no debe abrir una ficha sin poder distinguir su sede.
  vm.runInContext(`mostrarRespuesta({...r, propuesta: {nombre: "Yoga", centro: "Benimaclet"},
    apertura_municipal: "oferta-con-centro"})`, ctx);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 2);
  assert.equal(posts.at(-1).fallo, "extension_no_disponible");

  delete doc.documentElement.dataset.puentevozMunicipal;
  vm.runInContext('mostrarRespuesta({...r, apertura_municipal: "pestana-sin-extension"})', ctx);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 2);
  assert.match(nodos.get("chat").children.at(-1).textContent, /permiso en el navegador/);
  assert.equal(nodos.get("chat").children.at(-1).children.length, 0);
  assert.equal(memoriaSesion.get("pv_permiso_formulario"), "sesion-test");

  doc.documentElement.dataset.puentevozMunicipal = "11";
  await vm.runInContext('sesion = null; revisionMostrada = 0; iniciarConversacion()', ctx);
  assert.match(nodos.get("chat").children.at(-1).textContent, /puedes usar la extensión/);
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 2);
  assert.equal(memoriaSesion.get("pv_permiso_formulario"), undefined);
  vm.runInContext('mostrarRespuesta({...r, apertura_municipal: "portal-lento"})', ctx);
  await temporizadores.get(vm.runInContext("aperturaMunicipal.limite", ctx))();
  assert.equal(posts.at(-1).fallo, "portal_sin_respuesta");
  vm.runInContext('mostrarRespuesta({...r, apertura_municipal: "ficha-ilegible"})', ctx);
  doc.dispatchEvent({type: "puentevoz-formulario", detail: {
    apertura: "ficha-ilegible", campos: [], fallo: "campos_no_verificados"
  }});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(posts.at(-1).fallo, "campos_no_verificados");
  assert.equal(eventos.filter(e => e.type === "puentevoz-abrir").length, 4);
});
