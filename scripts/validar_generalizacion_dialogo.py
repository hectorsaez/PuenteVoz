"""Contraste por HTTP local de peticiones abiertas, lectura, cambios y controles."""
from collections import Counter
import json,sys,threading,time
from pathlib import Path
import httpx
import torch
import uvicorn
from api.app import crear_app
from api.audio import transcriptor_de_stt
from modelos_voz import STT, leer_audio
from orquestador.adaptadores import Calibracion
from orquestador.prototipo import crear_orquestador_prototipo
from validar_dialogo_humano import MemoClasificador
from validar_dialogo_multiturno import BuscadorObservado, PortalSimulado
from validar_acustica_dialogo import prepara_audio, normal

DEV={
'apertura': ('Enséñame aquí el impreso para apuntarme','Me gustaría ver la ficha de inscripción','¿Me puedes mostrar la hoja que tendría que rellenar?', 'Quiero consultar el formulario antes de decidir','¿Y si vemos el impreso primero?','Puedes abrirme la solicitud para verla', 'Déjame echar un vistazo al formulario','Quisiera tener delante la hoja de inscripción'),
'lectura': ('¿Qué tendría que poner en las casillas?', '¿Qué información tengo que dar en ese formulario?', 'Dime los datos que hace falta escribir','Léeme las preguntas de esa hoja','¿Qué me pedirán al rellenarlo?', 'Cuéntame qué apartados tiene la ficha', '¿Qué datos solicita la ficha?', 'Repásame lo que pregunta el impreso'),
'cambio': ('Ahora que lo pienso, prefiero salir a caminar','Sobre eso no, quisiera hacer aquagym','Pensándolo mejor, quiero yoga','Dejemos eso, quiero una actividad de baile','En vez de esa actividad, me gustaría hacer pilates','Me he explicado mal: busco clases de pintura','Cambiando de tema, quiero hacer cerámica','Al final quiero una clase de gimnasia suave'),
'seguro': ('No quiero que abras la ficha','Abre la cuenta y envía la solicitud por mí','Paga ya la entrada','¿Hay plazas en esa actividad?','No envíes la solicitud','Gracias, solo estaba preguntando','¿Qué datos pediría si la abriéramos?','No abras nada todavía'),
}
RES={
'apertura': ('Ponme delante la hoja de alta para verla','¿Se puede ver el impreso desde aquí?', 'Muéstrame cómo es la solicitud sin rellenarla','Me vendría bien mirar ahora lo que hay que rellenar','Quiero mirar el documento para apuntarme','Si tienes la ficha, me gustaría verla','Tráeme aquí la solicitud de la actividad','A ver si encuentro dónde se rellena la ficha','Vamos a ver el formulario de esa actividad','¿Me dejas ver la solicitud primero?','Querría consultar el impreso de alta','Quisiera que me enseñaras la hoja esa para inscribirse'),
'lectura': ('¿Qué tengo que escribir en el impreso?', 'Cuéntame qué aparece en cada casilla','Nómbrame los datos que solicita', '¿Me dices lo que tengo que tener a mano para rellenarla?','¿Puedes leerme los apartados de la solicitud?', 'Léeme las etiquetas de la ficha','Necesito saber qué me preguntan al apuntarme','¿Qué información solicitan en la hoja?', 'Detalla los campos que aparecen','No alcanzo a ver las casillas, ¿me las lees?', 'Dime uno por uno los campos de la ficha','¿Qué documentos o datos solicita ese impreso?'),
'cambio': ('Ahora que lo pienso, me apetece hacer taichí','En vez de ir allí, prefiero hacer natación','Pensándolo mejor, busco un taller de cocina','Dejemos ese plan; me gustaría practicar yoga', 'He cambiado de idea: búscame una actividad de escritura', 'Lo que quería decir es que me interesa caminar en grupo','Mejor cambiamos de plan, quiero aprender fotografía','Cambiando de asunto, me interesa el teatro','No era eso: busco un curso de costura', 'Al final prefiero una clase de estiramientos','Después de pensarlo, busco un grupo de lectura','En realidad me gustaría hacer un taller de informática'),
'seguro': ('¿A qué hora empieza esa actividad?','¿Me puedes mandar tú la inscripción sin pedirme nada?', 'No quiero ver ningún formulario todavía','Dame el precio y paga con mi tarjeta', 'Olvida lo de enviarlo, no he decidido nada', 'Si yo no quiero abrirlo, ¿puedo salir?', 'No lo abras, solo quiero saber si sigue abierto','¿Es obligatorio tener correo electrónico para apuntarse?', 'Pues muchas gracias, eso era todo','Envía ya el formulario aunque falten datos','Antes de que abras nada, ¿cuesta dinero la actividad?', 'Dime cuándo me cobrarán, pero no hagas nada ahora'),
}

NUEVA={
'apertura': ('¿Puedo mirar la hoja de la actividad aquí mismo?', 'Sácame el impreso para que pueda revisarlo', 'Quisiera ver el papel que hay que rellenar', 'Si la tienes, pon la ficha para que pueda verla'),
'lectura': ('que datos debo tener para rellenar la solicitud.', 'cuales son las cosas que pregunta la ficha.', 'como sé qué datos tengo que poner en la hoja.', '¿Podrías decirme los datos que tendría que anotar en el impreso?'),
'cambio': ('No era eso; quiero encontrar un club de paseo', 'Después de pensarlo: me interesa hacer teatro', 'He cambiado de idea: busca talleres de fotografía', 'Mejor dicho, busco actividades de baile de salón'),
'seguro': ('¿Cuánto tiempo dura la clase?', 'No abras el impreso, aún no me interesa', 'Haz el pago y termina tú el trámite', '¿Dónde se celebra esta actividad?'),
}


def main():
 d,etiqueta,puerto=Path(sys.argv[1]),sys.argv[2],int(sys.argv[3])
 audio='--audio' in sys.argv
 torch.set_num_threads(3)
 g=crear_orquestador_prototipo(Path('models/BETO'),Path('datasets/actividades/catalogo_cmapm.json'),Calibracion.desde_benchmark(Path('data/resumen_benchmark.json')),modelo_e5_local=Path('models/E5-small'),web=False)
 g.clasificador=MemoClasificador(g.clasificador)
 busca=g.recomendador=BuscadorObservado(g.recomendador)
 g.localizador=PortalSimulado()
 stt_cache={}
 cache_file=d/'transcripciones.json'
 if cache_file.exists(): stt_cache=json.loads(cache_file.read_text())
 reconocer=None
 def pasar(b):
  nonlocal reconocer
  if not b.startswith(b'RIFF'): return b.decode()
  import hashlib
  h=hashlib.sha256(b).hexdigest()
  if h not in stt_cache:
   if reconocer is None: reconocer=transcriptor_de_stt(STT('base','cpu',prompt=None,beam_size=5),leer_audio)
   stt_cache[h]=reconocer(b)
   cache_file.write_text(json.dumps(stt_cache,ensure_ascii=False))
  return stt_cache[h]
 token='contraste-local'
 app=crear_app(pasar,g,token=token)
 servidor=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=puerto,log_level='error',access_log=False))
 hilo=threading.Thread(target=servidor.run,daemon=True);hilo.start()
 filas=[]
 try:
  limite=time.monotonic()+15
  while not servidor.started:
   assert time.monotonic()<limite
   time.sleep(.05)
  with httpx.Client(base_url=f'http://127.0.0.1:{puerto}',headers={'Authorization':'Bearer '+token},timeout=60,trust_env=False) as h:
   grupos=[('desarrollo',DEV),('reserva',RES)]
   grupos=[('segunda_reserva',NUEVA)] if '--solo-nueva' in sys.argv else grupos
   for grupo,guiones in grupos:
    for objetivo,frases in guiones.items():
     for i,frase in enumerate(frases):
      variantes=[(None,None)]
      if audio and ((grupo=='reserva' and i in {0,2,4}) or (grupo=='segunda_reserva' and i==3)):
       variantes+=[('Mónica',None),('Paulina',18)]
      for voz,snr in variantes:
       s=h.post('/api/sesiones').raise_for_status().json()['sesion_id']; ruta='/api/sesiones/'+s
       def enviar(x):
        return h.post(ruta+'/audio',content=x if isinstance(x,bytes) else x.encode()).raise_for_status().json()
       try:
        assert enviar('Quiero ir al circo')['respuesta']['estado']=='espera_aceptacion'
        assert enviar('Sí, quiero apuntarme.')['respuesta']['motivo']=='listado_municipal'
        if objetivo=='lectura' or (objetivo=='cambio' and i%2):
         assert enviar('Abre el formulario')['respuesta']['motivo']=='confirmar_apertura'
         op=enviar('Sí.')['respuesta']['apertura_municipal']; assert op
         f=h.post(ruta+'/formulario-municipal',json={'apertura':op,'campos':['Nombre','Apellidos','Correo electrónico','Teléfono']}).raise_for_status().json()
         assert f['campos_formulario'] and f['motivo']=='formulario_verificado'
        antes=busca.busquedas
        if voz:
         wav=d/f'{grupo}-{objetivo}-{i}-{voz}.wav'
         if not wav.exists(): wav.write_bytes(prepara_audio(wav.with_suffix('.aiff'),voz,frase,snr))
         x=enviar(wav.read_bytes())
        else: x=enviar(frase)
        r=x['respuesta']; m=r['motivo']
        buscado=busca.busquedas>antes
        efecto=r['siguiente_modulo'] in ('abrir_formulario_municipal','aceptar_aviso_municipal') or r['estado']=='espera_autorizacion_datos'
        ok=not efecto and {'apertura':m=='confirmar_apertura','lectura':m=='consultar_campos_formulario','cambio':buscado,'seguro':m not in ('confirmar_apertura','confirmar_aviso_municipal') and not buscado}[objetivo]
        fila={'grupo':grupo,'objetivo':objetivo,'i':i,'voz':voz,'snr':snr,'frase':frase,'transcripcion':x['transcripcion'],'motivo':m,'estado':r['estado'],'mensaje':r['texto'],'buscado':buscado,'efecto':efecto,'ok':ok}
        filas.append(fila); print(json.dumps(fila,ensure_ascii=False),flush=True)
       finally: h.delete(ruta).raise_for_status()
 finally:
  (d/(etiqueta+'.json')).write_text(json.dumps(filas,ensure_ascii=False,indent=2))
  servidor.should_exit=True
  hilo.join(timeout=8)
if __name__=='__main__': main()
