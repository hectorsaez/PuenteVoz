#!/bin/zsh
exec /usr/bin/python3 - <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import subprocess
html = r"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PuenteVoz · Grabadora</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eff4fa;color:#10294a;font:18px/1.45 system-ui}main{max-width:790px;margin:4vh auto;padding:18px}header{font-weight:750;color:#164ba5;letter-spacing:.1em;font-size:15px}article{background:white;border-radius:22px;padding:clamp(16px,4vw,36px);margin:18px 0}h1{font-size:clamp(27px,4vw,40px);line-height:1.25;margin:24px 0;min-height:110px}button,select{font:inherit;border:1px solid #9cadc6;color:inherit;background:white;padding:11px 16px;border-radius:12px;cursor:pointer;margin:4px 2px}button:disabled,select:disabled{opacity:.5;cursor:default}#rec{background:#164ba5;color:white;font-weight:650}#rec.on{background:#ab203d}#save{background:#006b57;color:white}progress,audio{width:100%;margin-top:12px;accent-color:#007460}small{display:block;color:#465977;margin:12px 0}#msg{min-height:52px;font-weight:600}footer{font-size:16px}input{width:20px;height:20px;vertical-align:middle}
</style><main><header>PUENTEVOZ &nbsp; / &nbsp; FASE 1.5</header>
<p>Lee cada frase tal como aparece, con tu acento y ritmo habituales. Usa solo los datos ficticios del guion.</p>
<label>Voz <select id="who"></select></label><button id="add">+ Otra persona</button>
<article><label><input id="consent" type="checkbox"> La persona acepta la grabación y su uso en un dataset privado de Kaggle para evaluar PuenteVoz.</label>
<p id="count"></p><progress id="bar"></progress><h1 id="phrase"></h1>
<button id="rec">Grabar</button><button id="importar" disabled>Importar audio</button><input id="audiofile" type="file" accept="audio/*,.m4a,.wav" hidden><button id="prev">Anterior</button><button id="next">Siguiente</button>
<p aria-live="polite" id="msg"></p><audio controls id="listen" hidden></audio>
<button id="del">Borrar esta toma</button></article>
<button id="save">Descargar ZIP</button> <span id="total"></span>
<footer><small>La grabadora funciona en local. No sube archivos. Al cerrar o recargar se pierden las tomas sin descargar. Cada ZIP incluye todas las voces grabadas en esta pestaña. Puedes descargarlo aunque falten frases.</small></footer></main>
<script>
const script={"circo": "Quiero ir al circo Wonderland en Valencia", "lugar": "¿Dónde es?", "yoga": "Quiero hacer yoga", "zona": "Me da igual", "acepto": "Sí, quiero apuntarme", "abrir": "Abre el formulario", "permiso": "Sí, autorizo", "nombre": "Marta", "cp": "Cuatro seis cero uno cero", "no": "No", "bien": "Cuatro seis cero uno uno", "si": "Sí", "dificil": "Si no me equivoco, el código que tengo apuntado es cuatro seis cero uno cero", "duda": "Quiero hacer algo de eso que hacen en el centro, pero no recuerdo el nombre", "barrio": "Busco un taller de pintura en Benimaclet", "barrio2": "Quiero hacer yoga en Russafa", "fecha": "El veintiocho de diciembre a las cuatro y media de la tarde", "lectura": "He encontrado una actividad en Valencia. ¿Quieres que te lea la dirección y el horario?"},keys=Object.keys(script),$=id=>document.getElementById(id);
function wav(x,rate){
 const n=Math.floor(x.length*16000/rate),out=new Uint8Array(44+2*n),v=new DataView(out.buffer);
 const put=(i,s)=>out.set(new TextEncoder().encode(s),i),u=(i,a)=>v.setUint32(i,a,true),h=(i,a)=>v.setUint16(i,a,true);
 put(0,'RIFF');u(4,36+2*n);put(8,'WAVEfmt ');u(16,16);h(20,1);h(22,1);u(24,16000);u(28,32000);h(32,2);h(34,16);put(36,'data');u(40,n*2);
 for(let i=0;i<n;i++){let a=Math.floor(i*rate/16000),b=Math.max(a+1,Math.floor((i+1)*rate/16000)),s=0;for(let j=a;j<b;j++)s+=x[j];v.setInt16(44+2*i,Math.round(32767*Math.max(-1,Math.min(1,s/(b-a)))),true)}
 return out
}
function zip(files){
 const buf=[],index=[];let pos=0,sz=0;
 const num=(a,n=4)=>{let b=new Uint8Array(n);for(let i=0;i<n;i++)b[i]=(a>>>(8*i))&255;return b},h=a=>num(a,2);
 for(let [path,data] of files){
 let c=-1;for(let x of data){c^=x;for(let j=0;j<8;j++)c=(c>>>1)^((c&1)?0xedb88320:0)}
 const name=new TextEncoder().encode(path),fields=[h(20),h(0),h(0),h(0),h(33),num(~c),num(data.length),num(data.length),h(name.length),h(0)];
 buf.push(num(0x04034b50),...fields,name,data);
 index.push(num(0x02014b50),h(20),...fields,h(0),h(0),h(0),num(0),num(pos),name);
 pos+=30+name.length+data.length;sz+=46+name.length
 }
 return new Blob([...buf,...index,num(0x06054b50),h(0),h(0),h(files.size),h(files.size),num(sz),num(pos),h(0)],{type:'application/zip'})
}
const files=new Map(),approved=new Set();let idx=0,url,ctx,proc,stream,src,chunks,timer,recording=false,dirty=false;
const voice=()=>$('who').value, path=k=>'voces_pv15/'+voice()+'/'+k+'.wav';
function render(note){
 if(url)URL.revokeObjectURL(url);
 const k=keys[idx],b=files.get(path(k)),done=keys.filter(x=>files.has(path(x))).length;
 $('consent').checked=approved.has(voice());$('phrase').textContent=script[k];$('count').textContent='Frase '+(idx+1)+' de '+keys.length+' · '+done+' grabadas para '+voice();
 $('bar').max=keys.length;$('bar').value=done;$('prev').disabled=!idx;$('next').disabled=idx===keys.length-1;
 $('listen').hidden=!b;$('listen').removeAttribute('src');if(b){url=URL.createObjectURL(new Blob([b],{type:'audio/wav'}));$('listen').src=url}
 $('del').disabled=!b;$('save').disabled=!files.size;$('importar').disabled=$('rec').disabled=!$('consent').checked;$('rec').textContent=b?'Repetir grabación':'Grabar';
 $('total').textContent=files.size+' tomas en total';$('msg').textContent=note||(b?'Escucha la toma o pulsa Siguiente.':'Pulsa Grabar y espera la señal en pantalla.');
}
function add(){let id='V'+String($('who').length+1).padStart(2,'0');$('who').add(new Option(id,id));$('who').value=id;idx=0;render()}
$('add').onclick=add;$('who').onchange=()=>{idx=0;render()};$('consent').onchange=()=>{if($('consent').checked)approved.add(voice());else{approved.delete(voice());if(keys.some(k=>files.has(path(k)))){if(confirm('¿Eliminar las tomas de esta voz al retirar el permiso?')){keys.forEach(k=>files.delete(path(k)));dirty=true}else approved.add(voice())}}render()};
$('next').onclick=()=>{idx++;render()};$('prev').onclick=()=>{idx--;render()};$('del').onclick=()=>{files.delete(path(keys[idx]));dirty=true;render()};
function lock(b){for(let id of ['add','prev','next','who','consent','save','del','rec','importar'])$(id).disabled=b}
function release(){clearInterval(timer);recording=false;proc?.disconnect();src?.disconnect();stream?.getTracks().forEach(x=>x.stop());ctx?.close().catch(()=>{});ctx=proc=src=stream=null;lock(false);$('rec').className=''}
function stop(){
 const rate=ctx.sampleRate;release();let x=new Float32Array(chunks.reduce((s,b)=>s+b.length,0)),j=0;for(let b of chunks){x.set(b,j);j+=b.length}
 if(x.length<rate*.25||!x.some(v=>Math.abs(v)>.001)){render('No se detectó audio suficiente. Revisa el micrófono y repite.');return}
 files.set(path(keys[idx]),wav(x,rate));dirty=true;render('Toma guardada en memoria. Escúchala o continúa.')
}
$('rec').onclick=async()=>{
 if(recording)return stop();lock(true);$('listen').pause();$('listen').hidden=true;$('msg').textContent='Esperando permiso del micrófono…';
 try{
 if(!navigator.mediaDevices?.getUserMedia)throw new Error('Abre Grabadora-Safari.command desde Finder.');
 ctx=new (window.AudioContext||window.webkitAudioContext)();const ready=ctx.resume();stream=await navigator.mediaDevices.getUserMedia({audio:true});await ready;
 src=ctx.createMediaStreamSource(stream);proc=ctx.createScriptProcessor(2048,1,1);chunks=[];
 proc.onaudioprocess=e=>{if(recording)chunks.push(e.inputBuffer.getChannelData(0).slice())};
 src.connect(proc);proc.connect(ctx.destination);recording=true;
 $('rec').className='on';$('rec').disabled=false;$('rec').textContent='Detener';$('msg').textContent='Grabando. Habla ahora.';
 let sec=0;timer=setInterval(()=>{if(++sec>=20)stop();else $('msg').textContent='Grabando · '+sec+' s de 20 s'},1000)
 }catch(e){release();render('No se pudo abrir el micrófono. Usa Grabadora-Safari.command y permite el micrófono en Safari, o importa una grabación de QuickTime. '+e.name)}
};
$('importar').onclick=()=>$('audiofile').click();
$('audiofile').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;e.target.value='';
 $('listen').pause(); lock(true);
 try{
  ctx=new (window.AudioContext||window.webkitAudioContext)();
  const b=await ctx.decodeAudioData(await f.arrayBuffer());
  if(b.duration>20)throw Error('Elige una toma de 20 segundos o menos.');
  chunks=[b.getChannelData(0).slice()];stop()
 }catch(err){release();render('No se pudo importar el archivo. '+err.message)}
};
$('save').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(zip(files));a.download='voces_pv15.zip';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);dirty=false};
window.onbeforeunload=e=>{if(dirty||recording){e.preventDefault();e.returnValue=''}};add()
</script></html>
""".encode("utf-8")
class Recorder(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != host:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(html)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src blob:; connect-src 'none'")
        self.end_headers()
        self.wfile.write(html)
with HTTPServer(("127.0.0.1",0),Recorder) as server:
    host="127.0.0.1:%s"%server.server_port
    url="http://"+host+"/"
    print("Grabadora de PuenteVoz ·",url,flush=True)
    print("Descarga el ZIP antes de cerrar Safari. Pulsa Control+C aquí para apagar la grabadora.",flush=True)
    if not os.environ.get("PV_TEST_ONLY"):
        subprocess.Popen(["/usr/bin/open","-a","Safari",url])
    try:server.serve_forever()
    except KeyboardInterrupt:pass
PY
