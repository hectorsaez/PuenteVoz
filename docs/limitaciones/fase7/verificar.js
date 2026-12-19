// Prueba de la lógica del HTML sin servidor ni dependencias externas.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html = fs.readFileSync(__dirname + '/simulador.html','utf8');
const item = () => ({
  children: [], replaceChildren(){this.children=[]}, append(x){this.children.push(x)},
  focus(){}, setAttribute(k,v){this[k]=v}
});
const ids = Object.fromEntries([...html.matchAll(/ id="(\w+)"/g)].map(m=>[m[1],item()]));
const document = {getElementById:id=>ids[id],createElement:item};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document});
assert.match(ids.note.innerHTML,/392/);
let count=0;
for(const mode of [0,1]){
  ids.mode.children[mode].onclick();
  for(const u of ids.users.children){
    u.onclick();
    for(const f of mode?ids.freq.children:[null]){
      if(f)f.onclick();
      assert.equal(ids.freq.hidden,!mode);
      assert.equal(ids.rows.innerHTML.match(/class="row"/g).length,3);
      assert.doesNotMatch(ids.rows.innerHTML+ids.note.innerHTML,/NaN|undefined|Infinity/);
      count++;
    }
  }
}
assert.equal(count,18);
ids.mode.children[0].onclick();
assert.match(ids.note.innerHTML,/392/);
console.log(count,'vistas verificadas');
ids.mode.children[2].onclick();
assert.equal(ids.load.hidden,true);
assert.equal(ids.power.hidden,false);
assert.match(ids.note.innerHTML,/4,83/);
assert.match(ids.rows.innerHTML,/46,56 Wh/);
for(const [i,expected] of ['34,70 J','35,03 J','37,79 J','Memoria insuficiente'].entries()){
  ids.caps.children[i].onclick();
  assert.ok(ids.rows.innerHTML.includes(expected));
  assert.doesNotMatch(ids.rows.innerHTML+ids.note.innerHTML,/NaN|undefined|Infinity/);
  assert.ok(fs.existsSync(__dirname+'/'+ids.raw.href));
  count++;
}
assert.doesNotMatch(ids.rows.innerHTML,/Wh por/);
assert.match(ids.note.innerHTML,/4 GiB/);
ids.mode.children[0].onclick();
assert.equal(ids.power.hidden,true);
assert.equal(ids.load.hidden,false);
assert.match(ids.note.innerHTML,/392/);
console.log(count,'vistas verificadas en total');
