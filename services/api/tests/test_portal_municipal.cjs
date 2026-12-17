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
async function abrir(botones, {enviada = false, titulo = "", campos = [], actividad = "", enlace = "", contextoFormulario = "",
  contextoPanel = "", modales = [], nombre = "Celebración intergeneracional de Navidad: circo Wonderland", centro,
  respuestaAjax, scriptInicial = ""} = {}) {
  const mensajes = [];
  const visible = {getClientRects: () => [1]};
  const panel = contextoPanel ? {...visible, innerText: contextoPanel, contains: form => form.enPanel === true} : null;
  const temporizadores = new Map();
  let revisar, respuesta;

  const entorno = {
    URL, location: {origin: "https://www.valencia.es", href: "https://www.valencia.es/apuntate-online/actividades.xhtml?programa=4",
      assign: url => mensajes.push({tipo: "navegacion", url})},
    chrome: {runtime: {sendMessage: async msg => {
      mensajes.push(msg);
      return msg.tipo === "actividad" ? {nombre, centro, enviada} : true;
    }}},
    document: {
      body: {},
      getElementById: id => {
        if (id === "scriptUrlCurso") return {textContent: respuesta?.script ?? scriptInicial};
        if (id === respuesta?.errorId) return {...visible, innerText: respuesta.error};
        return null;
      },
      querySelectorAll: selector => {
        if (selector.includes("#carruseles")) return botones;
        if (selector.startsWith("[role=dialog]")) return modales;
        if (selector.startsWith("h1")) return titulo ? [{...visible, innerText: titulo, closest: selector => selector === "form" ? null : panel}] : [];
        if (selector === "tr") return actividad ? [{...visible, innerText: actividad}] : [];
        if (selector === "a[href]") return enlace ? [{...visible, innerText: "Formulario de inscripción", href: enlace,
          closest: () => ({innerText: actividad})}] : [];
        if (selector === "form") return [{...visible, enPanel: !!panel, innerText: contextoFormulario, querySelectorAll: () => campos.map(([etiqueta, type, columna]) => ({
          ...visible, type, labels: columna ? [] : [{innerText: etiqueta}], getAttribute: () => null,
          closest: s => s === "td" ? {previousElementSibling: {querySelector: () => ({innerText: etiqueta})}} : null
        }))}];
        return [];
      }
    },
    getComputedStyle: () => ({visibility: "visible"}),
    setTimeout(fn, espera) { temporizadores.set(espera, fn); return espera; },
    clearTimeout(espera) { temporizadores.delete(espera); },
    MutationObserver: class {
      constructor(callback) { revisar = callback; }
      observe() {}
      disconnect() {}
    }
  };
  await vm.runInNewContext(codigo, entorno);
  if (respuestaAjax) {
    respuesta = respuestaAjax;
    await revisar();
    await temporizadores.get(1200)?.();
  }
  return mensajes;
}
test("abre solo la ficha del circo entre varias actividades", async () => {
  const botones = [boton(0, "Celebración de San Donís"), boton(1, "Celebración Intergeneracional Navidad - Circo")];
  await abrir(botones);
  assert.deepEqual(botones.map(b => b.pulsaciones), [0, 1]);
});

test("continúa en la misma pestaña con el destino nuevo de la ficha seleccionada", async () => {
  const ficha = boton(0, "Celebración Intergeneracional Navidad - Circo");
  const destino = "/apuntate-online/solicitud.xhtml?curso=12";
  const eventos = await abrir([ficha], {
    scriptInicial: "function openURLCurso() { openURL('', '_parent'); }",
    respuestaAjax: {script: `function openURLCurso() { openURL('${destino}', '_parent'); }`}
  });
  assert.equal(ficha.pulsaciones, 1);
  assert.deepEqual(eventos.map(m => m.tipo), ["actividad", "entrada", "continuar", "navegacion"]);
  assert.equal(eventos.at(-1).url, "https://www.valencia.es" + destino);
});

test("solo admite un destino nuevo, interno y sin avisos de error de esa ficha", async () => {
  const script = "openURL('/apuntate-online/solicitud.xhtml?curso=12', '_parent');";
  const supuestos = [
    {scriptInicial: script, respuestaAjax: {script}},
    {respuestaAjax: {script: "openURL('https://otro.example/apuntate-online/solicitud.xhtml', '_parent');"}},
    {respuestaAjax: {script: "openURL('http://[inválido]', '_parent');"}},
    {respuestaAjax: {script: script + script}},
    {respuestaAjax: {script, errorId: "dataGridDestacados:0:errorReserva", error: "No se puede reservar"}},
  ];
  for (const supuesto of supuestos) {
    const ficha = boton(0, "Celebración Intergeneracional Navidad - Circo");
    const eventos = await abrir([ficha], supuesto);
    assert.equal(ficha.pulsaciones, 1);
    assert.equal(eventos.some(m => m.tipo === "continuar" || m.tipo === "navegacion"), false);
    if (supuesto.respuestaAjax.error) assert.equal(eventos.at(-1).fallo, "campos_no_verificados");
  }
});

test("lee la ficha pública de Torrent y conserva las marcas de los campos", async () => {
  const mensajes = [];
  const opcion = etiqueta => ({getClientRects: () => [1], innerText: etiqueta,
    getAttribute: () => null, click() { assert.fail("La lectura no pulsa controles"); }});
  const campo = (etiqueta, type = "text", obligatorio = false, aria = false) => ({
    type, required: obligatorio, labels: [opcion(etiqueta)], closest: () => null,
    getAttribute: atributo => aria && atributo === "aria-required" ? "true" : null
  });
  const formulario = {innerText: "Formulario de registro", closest: () => null,
    querySelector: () => null, querySelectorAll: () => [
      campo("Nombre *"), campo("DNI", "text", true), campo("Código postal", "text", false, true),
      campo("Consentimiento (no obligatorio)", "checkbox"), campo("* Términos", "checkbox")
    ]};
  const documento = {
    "h1,h2,h3,h4": [opcion("DONA. Comunicación y gestión de conflictos")],
    "a[href],button": [opcion("Reservar ahora")],
    "form": [formulario]
  };
  const contexto = {
    location: {origin: "https://inscripciones.torrent.es"},
    document: {querySelectorAll: selector => documento[selector] || []},
    getComputedStyle: () => ({visibility: "visible"}),
    chrome: {runtime: {sendMessage: async msg => {
      mensajes.push(msg);
      if (msg.tipo === "actividad") return {directo: true, nombre: "Comunicación y gestión de conflictos"};
    }}}
  };
  await vm.runInNewContext(codigo, contexto);
  assert.deepEqual(Array.from(mensajes.at(-1).campos, c => c.etiqueta), ["Nombre *", "DNI *", "Código postal *", "* Términos"]);
  assert.equal(mensajes.at(-1).campos.at(-1).tipo, "checkbox");
  documento["a[href],button"] = [];
  await vm.runInNewContext(codigo, {...contexto});
  assert.deepEqual(Array.from(mensajes.at(-1).campos, c => c.etiqueta ?? c), []);
});

test("lee la solicitud de yoga y omite controles de contacto ajenos", async () => {
  const visible = {getClientRects: () => [1]};
  const campo = (tagName, type, placeholder, required = false) => ({
    ...visible, tagName, type, required, closest: () => null,
    getAttribute: nombre => nombre === "placeholder" ? placeholder : null,
    get value() { assert.fail("La lectura solo usa etiquetas"); }
  });
  const formulario = campos => ({
    ...visible, closest: () => null, querySelector: () => null, querySelectorAll: () => campos
  });
  const formularios = [
    formulario([campo("INPUT", "text", "Nombre"), campo("INPUT", "email", "Email")]),
    formulario([
      campo("INPUT", "text", "Nombre", true), campo("INPUT", "tel", "Móvil", true),
      campo("TEXTAREA", "textarea", "¡Hola! Quiero probar una clase de yoga."),
      campo("INPUT", "checkbox", "Publicidad"),
    ])
  ];
  const mensajes = [];
  await vm.runInNewContext(codigo, {
    location: {origin: "https://saludaalsol.com"},
    document: {querySelectorAll: selector => selector === "form" ? formularios :
      [{...visible, innerText: "¿QUIERES PROBAR UNA CLASE?"}]},
    getComputedStyle: () => ({visibility: "visible"}),
    chrome: {runtime: {sendMessage: async msg => {
      mensajes.push(msg);
      if (msg.tipo === "actividad") return {directo: true, nombre: "Clase de prueba de yoga"};
    }}}
  });
  assert.deepEqual(Array.from(mensajes.at(-1).campos, c => c.etiqueta ?? c), ["Nombre *", "Móvil *", "Mensaje"]);
});
test("dos fichas coincidentes requieren intervención", async () => {
  const botones = [boton(0, "Navidad - Circo"), boton(1, "Circo Wonderland")];
  await abrir(botones);
  assert.deepEqual(botones.map(b => b.pulsaciones), [0, 0]);
});
test("distingue entre fichas de yoga de Benicalap y Nou Benicalap", async () => {
  const botones = [boton(0, "Yoga\nCentro: Nou Benicalap"), boton(1, "Yoga\nCentro: Benicalap")];
  await abrir(botones, {nombre: "Yoga", centro: "Benicalap"});
  assert.deepEqual(botones.map(b => b.pulsaciones), [0, 1]);
});
test("solo devuelve un formulario con el centro elegido", async () => {
  const ficha = {enviada: true, nombre: "Yoga", centro: "Benicalap", titulo: "Solicitud avanzada de inscripción",
    campos: [["Nombre*", "text"], ["Teléfono*", "text"]]};
  const incorrecto = await abrir([], {...ficha, actividad: "Yoga\nCentro: Nou Benicalap"});
  const correcto = await abrir([], {...ficha, actividad: "Yoga\nCentro: Benicalap"});
  assert.equal(incorrecto.some(m => m.tipo === "resultado"), false);
  assert.deepEqual(Array.from(correcto.find(m => m.tipo === "resultado").campos, c => c.etiqueta ?? c), ["Nombre*", "Teléfono*"]);
});
test("devuelve etiquetas de la solicitud confirmada y omite contraseñas", async () => {
  const mensajes = await abrir([], {enviada: true, actividad: "Navidad - Circo", titulo: "Solicitud avanzada de inscripción",
    campos: [["Nombre*", "text"], ["Teléfono*", "text"], ["Contraseña", "password"]]});
  const resultado = mensajes.find(m => m.tipo === "resultado");
  assert.deepEqual(Array.from(resultado.campos, c => c.etiqueta ?? c), ["Nombre*", "Teléfono*"]);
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
      get: async () => ({url: "https://www.valencia.es/apuntate-online/solicitud.xhtml"}),
      onRemoved: {addListener() {}}
    }
  };
  vm.runInNewContext(codigoSesion, {chrome, URL});
  const llamada = (msg, id, url, openerTabId) => new Promise(resolve => gestionar(msg, {tab: {id, openerTabId}, url, frameId: 0}, resolve));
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
  assert.deepEqual(Array.from(resultados[0][1].campos, c => c.etiqueta ?? c), ["Nombre"]);

  const destino = "https://www.valencia.es/apuntate-online/solicitud.xhtml";
  assert.equal(await llamada({tipo: "abrir", apertura, nombre: "Circo", url: portal}, 10, app), true);
  assert.equal(await llamada({tipo: "actividad"}, 30, destino, 20), null); // antes de confirmar la entrada
  assert.equal(await llamada({tipo: "entrada"}, 20, portal), true);
  assert.equal(await llamada({tipo: "actividad"}, 32, destino), null); // pestaña sin relación
  assert.equal(await llamada({tipo: "actividad"}, 30, destino, 20).then(x => x.enviada), true);
  assert.equal(await llamada({tipo: "actividad"}, 31, destino, 20), null); // segunda pestaña no adoptada
  await llamada({tipo: "resultado", campos: []}, 20, portal); // el listado agota su espera
  assert.equal(resultados.length, 1);
  await llamada({tipo: "bloqueo", bloqueo: "condicion"}, 20, portal);
  assert.equal(resultados.length, 1); // el listado padre no presenta avisos de la hija
  await llamada({tipo: "bloqueo", bloqueo: "condicion"}, 30, destino, 20);
  assert.equal(resultados[1][1].tipo, "bloqueo");
  assert.equal(almacen[20].bloqueo, "condicion");
  assert.equal(await llamada({tipo: "enfocar", apertura}, 11, app), null);
  assert.equal(await llamada({tipo: "enfocar", apertura}, 10, "https://otro.example/"), null);
  assert.equal(await llamada({tipo: "enfocar", apertura}, 10, app), true);
  await llamada({tipo: "resultado", campos: ["Nombre", "Correo electrónico"]}, 30, destino, 20);
  assert.deepEqual(Array.from(resultados[2][1].campos, c => c.etiqueta ?? c), ["Nombre", "Correo electrónico"]);
  assert.deepEqual(pestañas.slice(-2), [20, 30]);

  const torrent = "https://inscripciones.torrent.es/events/dona-comunicacion-y-gestion-de-conflictos/";
  assert.equal(await llamada({tipo: "abrir", apertura, nombre: "Charla de Torrent", url: torrent}, 10, app), true);
  assert.equal((await llamada({tipo: "actividad"}, 20, torrent)).directo, true);
  assert.equal(await llamada({tipo: "continuar"}, 20, torrent), null);
  assert.equal(await llamada({tipo: "actividad"}, 20, "https://inscripciones.torrent.es/events/otra-ficha/"), null);
  await llamada({tipo: "resultado", campos: ["Nombre *"]}, 20, torrent);
  assert.deepEqual(Array.from(resultados[3][1].campos, c => c.etiqueta ?? c), ["Nombre *"]);
});

test("recupera un formulario con identidad en su propio contenedor y etiquetas junto al campo", async () => {
  const mensajes = await abrir([], {enviada: true, actividad: "", titulo: "Solicitud avanzada de inscripción",
    contextoFormulario: "Celebración de Navidad - circo Wonderland",
    campos: [["Nombre*", "text"], ["Teléfono*", "text", "columna"]]});
  assert.deepEqual(Array.from(mensajes.find(m => m.tipo === "resultado").campos, c => c.etiqueta ?? c), ["Nombre*", "Teléfono*"]);
});

test("lee la solicitud cuando la actividad está en el panel pero fuera del formulario", async () => {
  const configuracion = {enviada: true, actividad: "", titulo: "Solicitud avanzada de inscripción",
    contextoPanel: "Celebración de Navidad - circo Wonderland", campos: [["Nombre*", "text"], ["Teléfono*", "text", "columna"]]};
  const resultado = (await abrir([], configuracion)).find(m => m.tipo === "resultado");
  assert.deepEqual(Array.from(resultado.campos, c => c.etiqueta ?? c), ["Nombre*", "Teléfono*"]);
  const ajeno = await abrir([], {...configuracion, contextoPanel:"Celebración de San Donís"});
  assert.equal(ajeno.some(m => m.tipo === "resultado"), false);
});

test("un modal de condiciones se informa sin pulsar Aceptar ni leer detrás del aviso", async () => {
  const boton = {innerText: "Aceptar", getClientRects: () => [1], click() { throw Error("No pulsar"); }};
  const modal = {innerText: "Condiciones de uso y política de privacidad", getClientRects: () => [1],
    getAttribute: () => null, querySelectorAll: selector => selector === "input[type=password]" ? [] : [boton]};
  const resultado = await abrir([], {enviada: true, actividad: "Navidad - Circo",
    titulo: "Solicitud avanzada de inscripción", campos: [["Nombre", "text"], ["Correo", "text"]],
    modales: [modal]});
  assert.equal(resultado.find(x => x.tipo === "bloqueo")?.bloqueo, "condicion");
  assert.equal(resultado.some(x => x.tipo === "resultado" || x.tipo === "continuar"), false);
});

test("distingue inicio de sesión y no confunde un diálogo oculto con una condición", async () => {
  const oculto = {innerText: "Acepto la política de privacidad", getClientRects: () => [1],
    getAttribute: k => k === "aria-hidden" ? "true" : null};
  const login = {innerText: "Acceso usuarios", getClientRects: () => [1], getAttribute: () => null,
    querySelectorAll: selector => selector === "input[type=password]" ? [{getClientRects: () => [1]}] : []};
  const mensajes = await abrir([], {enviada: true, modales: [oculto, login]});
  assert.equal(mensajes.find(m => m.tipo === "bloqueo")?.bloqueo, "identificacion");
});
