const {readFileSync} = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const test = require("node:test");
const codigo = readFileSync(path.join(__dirname, "../extension-municipal/portal.js"), "utf8");

async function modal({texto, tipo = "button", botonesExtra = [], oculto = false, idDialogo = "", cierre = false, detras = false, actividad = "Circo Wonderland"}) {
  const senales = [], visible = () => [1];
  let acciones = 0, onMessage, onCambio, presente = true;
  const boton = {
    tagName: "BUTTON", innerText: "Aceptar", getClientRects: visible,
    getAttribute: name => name === "type" ? tipo : null,
    click() { acciones++; presente = false; }
  };
  let cierres = 0;
  const cruz = {getClientRects: visible, getAttribute: k => k === "href" ? "#" : k === "aria-label" ? "Close" : null,
    click() { cierres++; presente = false; }};
  const dialogo = {
    id: idDialogo, innerText: texto, getClientRects: visible, getAttribute: k => k === "aria-hidden" && oculto ? "true" : null,
    querySelectorAll: q => q.startsWith("button") ? [boton, ...botonesExtra] :
      q.startsWith(".ui-dialog-titlebar") && cierre ? [cruz] : []
  };
  const campo = etiqueta => ({type:"text",labels:[{innerText:etiqueta}],getAttribute:()=>null,getClientRects:visible});
  const ficha = {innerText:actividad, getClientRects:visible, querySelectorAll: q =>
    q === "input[type=password]" ? [] : [campo("Nombre"),campo("Correo electrónico")]};
  const titulo = {innerText:"Solicitud avanzada de inscripción",getClientRects:visible,closest:()=>null};
  const entorno = {
    URL, crypto: require("node:crypto"),
    getComputedStyle: () => ({visibility: "visible"}), setTimeout() {}, clearTimeout() {},
    document: {body:{}, title: detras ? "Solicitud avanzada de inscripción" : "", querySelectorAll: q => {
      if (q.startsWith("[role=dialog]")) return presente ? [dialogo] : [];
      if (q.startsWith("h1")) return presente ? [] : [titulo];
      if (q === "tr" || q === "form") return presente && !detras ? [] : [ficha];
      return [];
    }},
    chrome: {runtime: {onMessage:{addListener:fn => onMessage=fn},
      sendMessage: async msg => {
        senales.push(msg);
        return msg.tipo === "actividad" ? {nombre:"Circo Wonderland",enviada:true} : true;
      }}},
    MutationObserver: class {constructor(cb) {onCambio=cb;} observe() {} disconnect() {}}
  };
  await vm.runInNewContext(codigo, entorno);
  return {senales, acciones: () => acciones, cierres: () => cierres, cambiar: t => dialogo.innerText=t, mutacion: () => onCambio(),
    aprobar: id => new Promise(resolve => onMessage({tipo:"aplicar-aviso",avisoId:id},{},resolve))};
}
const permitir = "Condiciones de acceso: pulsa Aceptar para ver el formulario de inscripción.";
test("un permiso coincide con el aviso exacto, se usa una vez y luego retoma la lectura", async () => {
  const m = await modal({texto:permitir});
  const aviso = m.senales.find(x => x.tipo === "bloqueo").aviso;
  assert.equal(aviso.texto, permitir);
  assert.equal(m.acciones(), 0);
  assert.equal(await m.aprobar("identificador-ajeno"), false);
  assert.equal(await m.aprobar(aviso.id), true);
  assert.equal(await m.aprobar(aviso.id), false);
  assert.equal(m.acciones(), 1);
  await m.mutacion();
  assert.deepEqual(Array.from(m.senales.find(x => x.tipo === "resultado").campos, c => c.etiqueta ?? c), ["Nombre", "Correo electrónico"]);
});
test("no pulsa si el texto cambió después de la confirmación", async () => {
  const m = await modal({texto:permitir});
  const id = m.senales.find(x => x.tipo === "bloqueo").aviso.id;
  m.cambiar(permitir + " Los horarios son distintos.");
  assert.equal(await m.aprobar(id), false);
  assert.equal(m.acciones(), 0);
});
test("envío, privacidad y avisos sin propósito claro quedan en revisión manual", async () => {
  for (const x of [
    {texto: "Acepto la política de privacidad para ver el formulario."},
    {texto: "Pulse Aceptar para ver el formulario y enviar la inscripción."},
    {texto: "¿Está seguro de que quiere continuar?"},
    {texto: permitir, tipo:"submit"}
  ]) {
    const m = await modal(x);
    assert.equal(m.senales.find(s => s.tipo === "bloqueo").aviso, null);
    assert.equal(m.acciones(), 0);
  }
});

const requisitos = "INFORMACIÓN MUY IMPORTANTE A TENER EN CUENTA: Imprescindible para la inscripción: " +
  "una dirección de correo electrónico. Si quiere recibir comunicaciones vía SMS indique también un número de teléfono móvil. " +
  "Requisitos: Persona mayor de 60 años, empadronada en la ciudad de València, y jubilada o pensionista.";
test("el aviso de requisitos se cierra con su cruz; nunca se pulsa Aceptar", async () => {
  const m = await modal({texto: requisitos, idDialogo: "dlgInformacionCurso", cierre: true, tipo: "submit"});
  const aviso = m.senales.find(m => m.tipo === "bloqueo").aviso;
  assert.equal(aviso.boton, "Cerrar aviso");
  assert.equal(m.cierres(), 0);
  assert.equal(await m.aprobar(aviso.id), true);
  assert.equal(m.cierres(), 1);
  assert.equal(m.acciones(), 0);
  await m.mutacion();
  assert.ok(m.senales.some(m => m.tipo === "resultado"));
});
test("el mismo texto en otro modal, sin cruz o con una declaración no autoriza el clic", async () => {
  for (const opt of [
    {texto: requisitos, idDialogo: "cfmGlobal", cierre: true},
    {texto: requisitos, idDialogo: "dlgInformacionCurso", cierre: false},
    {texto: requisitos + " Declaro cumplir los requisitos.", idDialogo: "dlgInformacionCurso", cierre: true},
  ]) {
    const m = await modal(opt);
    assert.equal(m.senales.find(x => x.tipo === "bloqueo").aviso, null);
    assert.equal(m.cierres(), 0);
    assert.equal(m.acciones(), 0);
  }
});

test("si la ficha correcta ya se cargó tras el aviso informativo, lee etiquetas sin pulsar", async () => {
  const m = await modal({texto: requisitos, idDialogo: "modal-del-portal", detras: true, cierre: true});
  assert.deepEqual(Array.from(m.senales.find(x => x.tipo === "resultado").campos, c => c.etiqueta ?? c), ["Nombre", "Correo electrónico"]);
  assert.equal(m.senales.some(x => x.tipo === "bloqueo"), false);
  assert.equal(m.cierres(), 0);
  assert.equal(m.acciones(), 0);
});
test("no lee detrás de un consentimiento ni devuelve la ficha de otra actividad", async () => {
  for (const opt of [
    {texto: "Acepto la política de privacidad", detras: true},
    {texto: requisitos, detras: true, actividad: "Taller de otro evento"}
  ]) {
    const m = await modal(opt);
    assert.equal(m.senales.some(x => x.tipo === "resultado"), false);
    assert.ok(m.senales.some(x => x.tipo === "bloqueo"));
    assert.equal(m.acciones(), 0);
  }
});
