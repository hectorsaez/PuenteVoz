"""Segundo banco de evaluación en español de España, independiente del piloto."""

import json
from collections import Counter
from html import escape
from generar_formularios import BASE, TIPOS

ALIASES = dict(zip(
    "n a nc id fn e t em d cp m p act fa h s nv np o pc priv com cond x u".split(),
    TIPOS.keys(),
))
DEFAULT_TYPES = {
    "fn": "date", "fa": "date", "em": "email", "t": "tel", "e": "number",
    "np": "number", "o": "textarea", "priv": "checkbox", "com": "checkbox",
    "cond": "checkbox",
}
CASES = []


def F(group, title, specification, source=None):
    """Cada etiqueta se anota explícitamente; el tipo del control puede variarse."""
    fields = []
    for item in specification.strip().split(";"):
        token, label = item.strip().split(":", 1)
        token, sep, override = token.partition("@")
        mandatory = token.endswith("!")
        code = token.rstrip("!")
        label, sep, options = label.partition("~")
        options = options.split("/") if sep else []
        kind = override or ("select" if options else DEFAULT_TYPES.get(code, "text"))
        assert kind in {"text", "date", "time", "email", "tel", "number", "select", "textarea", "checkbox", "file", "password"}, kind
        fields.append({"code": code, "tipo_dato": ALIASES[code], "label": label,
                       "type": kind, "required": mandatory, "options": options})
    CASES.append({"group": group, "title": title, "fields": fields, "source": source})


# Referencias externas nuevas: adaptación de etiquetas o requisitos publicados.
# Se omiten contenidos no pertinentes, CAPTCHA, pagos reales y datos existentes.
# Las opciones ilustrativas no implican disponibilidad.
F("referencia_publica", "Inscripción a actividad cultural", "n!:Nombre;a!:Apellidos;id:DNI;d:Dirección;t:Teléfono de contacto;em:Correo electrónico de contacto;o:Observaciones;priv!:He leído y acepto la política de privacidad;x@file:Envío de documentación personal", "https://espiralxc.es/es/formulario-de-actividades/")
F("referencia_publica", "Reserva didáctica de museo", "nc!:Nombre y apellidos de la persona representante;u:Entidad o institución visitante;t!:Teléfono de contacto;em!:Correo electrónico;act:Actividad que reserva;np:Número de asistentes;e:Edad;u:Idioma de la visita~Castellano/Valenciano/Inglés;fa:Fecha de realización;h@time:Horario de la visita", "https://www.macvac.es/tu-reserva/")
F("referencia_publica", "Solicitud de participación en biblioteca", "act!:Actividad;u:Número de lector;nc!:Nombre y apellidos;e!:Edad;nc:Nombre y apellidos del segundo asistente;e:Edad del segundo asistente;nc:Nombre y apellidos del tercer asistente;e:Edad del tercer asistente;em:Correo electrónico;t!:Teléfono;h!:Hora del taller o actividad", "https://www.bibliotecaspublicas.es/ast/Bibliotecas/albox/Actividades/Inscripcion-de-Actividades.html")
F("referencia_publica", "Matrícula de formación cultural", "act:Cursos gratuitos~Introducción/Monográfico;act:Cursos de pago~Seminario/Curso avanzado;n!:Nombre;a!:Apellidos;id!:DNI o documento equivalente;u!:País;u:Comunidad autónoma~Madrid/Valencia/Galicia;em!:E-mail;t!:Teléfono de contacto;u!:Profesión;u!:Especialización;o!:Interés por el curso", "https://ipce.mcu.es/suscripciones/loadInscritoIPCEForm.do?cache=init&language=es&layout=ipceFormCursos")
F("referencia_publica", "Matrícula de idiomas para adultos", "n!:Nombre del alumno;a!:Apellidos del alumno;fn!:Fecha de nacimiento del alumno;u!:Nuevo o antiguo alumno~Nuevo/Antiguo;u:Ha realizado prueba de nivel~Sí/No;nv!:Nivel del idioma~A1/A2/B1/B2;em!:Correo de facturación;t!:Teléfono móvil;id!:DNI/NIE/NIF;d!:Dirección postal;m!:Ciudad;p!:Provincia;cp!:Código postal;u!:País;u@checkbox:Conformidad conjunta con privacidad y condiciones", "https://truenorthvalencia.com/inscripcion-adultos/")
F("referencia_publica", "Inscripción a formación profesional", "u!:Número de colegiación;nc:Nombre y apellidos;id:DNI/NIE;t:Teléfono móvil;em:Correo electrónico;u:Colegio profesional~Colegio A/Colegio B;act!:Formación en la que se inscribe;x!@file:Justificante bancario de inscripción;x@file:Documentación acreditativa requerida;o:Observaciones;priv!:He leído y acepto la legitimación de datos personales", "https://www.colfisiocv.com/inscripcion-formacion")
F("referencia_publica", "Consulta sobre actividades municipales", "n!:Nombre;em!:Correo electrónico;t!:Teléfono;o:Consulta o mensaje", "https://www.valencia.es/apuntate-online/actividades.xhtml?area=1")
F("referencia_publica", "Solicitud de plaza para taller formativo", "nc!:Nombre y apellidos;t!:Teléfono;em:Email;act!:Curso o taller;u!@checkbox:He leído y acepto las condiciones generales y la política de privacidad", "https://www.mindicsalud.com/formulario-de-inscripcion-talleres-y-cursos")

# 10 actividades culturales.
F("cultura", "Recorrido guiado por patrimonio local", "nc!:Persona solicitante (nombre y apellidos);t!:Tel. para avisos;em:Dirección de correo;fa!:Día de visita~13 de enero/20 de enero;h!:Pase elegido~10.30/12.30;np!:Total de visitantes;u:Idioma de la explicación;priv!:Acepto el tratamiento necesario para tramitar la plaza")
F("cultura", "Club de cine y coloquio", "n!:Cómo figura su nombre de pila;a!:Sus dos apellidos;act!:Película o ciclo elegido;fa:Fecha de la proyección;h:Hora del coloquio;em@text:Correo de contacto;com:Quiero recibir el boletín de programación;cond:Conozco las reglas de acceso a la sala")
F("cultura", "Iniciación al teatro aficionado", "nc!:Nombre y apellidos de la persona interesada;nv:Experiencia escénica~Ninguna/Alguna/Avanzada;s:Espacio de ensayo~Sala A/Sala B;h:Franja de ensayo;t:Teléfono para confirmar;u:Talla de camiseta;o:Comentarios para la organización")
F("cultura", "Taller de encuadernación artesanal", "n!:Nombre propio;a!:Primer apellido;a:Segundo apellido;act!:Modalidad de encuadernación~Cosido/Japonesa;s:Centro donde prefiere asistir;h:Turno de clase~Mañanas/Tardes;cond!:Me comprometo a respetar las normas del taller")
F("cultura", "Visita comentada a una exposición temporal", "nc!:Identificación nominal del visitante;em!:Correo-e;fa!:Día elegido para la visita;np:Cuántas entradas solicita;h:Hora de acceso;u:Referencia de la exposición;priv:Conformidad con el aviso de datos personales")
F("cultura", "Curso de historia del arte", "n:Nombre de la persona inscrita;a:Apellidos de la persona inscrita;nv:Conocimientos previos~Inicial/Intermedio;act:Itinerario de aprendizaje;h:Preferencia de franja;em:Correo para recibir confirmación;u:Centro de procedencia")
F("cultura", "Taller de escritura de relatos", "nc!:Nombre y primer y segundo apellido;em!:Buzón electrónico;t:Teléfono diurno;nv:Experiencia redactando textos;act:Tema del taller;u:Seudónimo literario;o:Petición adicional no médica")
F("cultura", "Asistencia a recital de poesía", "nc!:Nombre completo del titular de la reserva;t:Teléfono de aviso;fa:Fecha de recital;np!:Asientos requeridos;h:Sesión~Primera/Segunda;com:Suscríbame a futuras convocatorias culturales;cond:He leído las condiciones de la sala")
F("cultura", "Jornada de fotografía de arquitectura", "n:Nombre;a:Apellido primero;a:Apellido segundo;nv:Nivel de manejo de cámara;fa:Fecha para la práctica;s:Punto de encuentro;u:Modelo de cámara;priv:Autorizo uso de mis datos para gestionar la solicitud")
F("cultura", "Taller de cerámica decorativa", "nc!:Nombre y apellidos para la reserva;em:Correo de notificación;act:Tipo de pieza a elaborar~Azulejo/Cuenco/Vasija;s:Local del taller;h:Turno preferido;np:Cantidad de participantes;o:Notas al monitor")

# 10 deportes y ejercicio.
F("deporte", "Sesión de marcha nórdica", "n!:Nombre del caminante;a!:Apellidos del caminante;e!:Años cumplidos;t!:Teléfono móvil de contacto;act:Ruta seleccionada~Básica/Media;fa:Fecha de la salida;x:Medicación habitual;priv!:Acepto que se gestionen mis datos para la actividad")
F("deporte", "Clases de movilidad articular", "nc!:Nombre y apellidos del alumno;fn:Fecha de nacimiento del alumno;s:CENTRO DE IMPARTICIÓN~Gimnasio norte/Gimnasio sur;h:Seleccione turno~09:00/11:00;x:Patologías que deben conocer los monitores;cond!:Acepto las normas de uso de instalaciones")
F("deporte", "Reserva de pista de petanca", "nc!:Nombre y apellidos de quien solicita la pista;t!:Teléfono;fa!:Fecha de juego;h!@time:Hora de comienzo;np:Número de jugadores;s:Instalación municipal;u:Identificador de abonado")
F("deporte", "Iniciación al tenis de mesa", "n:Nombre de pila;a:Apellido(s);nv:Experiencia de juego~Principiante/Intermedio;s:Polideportivo elegido;h:Horario de entrenamiento;em:Email de contacto;x:Informe médico para practicar deporte")
F("deporte", "Actividad de estiramientos en grupo", "nc:Nombre completo;em:Correo de contacto;e:Edad en años;h:Grupo horario~A primera hora/Después de comer;fa:Fecha de comienzo;x@textarea:Lesiones anteriores;priv:He leído el aviso de tratamiento de datos")
F("deporte", "Curso de ejercicios en el parque", "n!:Nombre;a!:Apellidos;act:Grupo de ejercicio elegido;s:Parque donde desea entrenar;t:Teléfono de contacto;u:Referencia de grupo;x:Datos de salud para valoración;com:Autorizo avisos promocionales de otros cursos")
F("deporte", "Escuela de pádel para adultos", "nc!:Nombre y apellidos;nv:Categoría de juego~Sin experiencia/Iniciación/Medio;h:Horario del entrenamiento;fa:Día de inicio;np:Plazas solicitadas;t:Teléfono;cond:Conformidad con el reglamento de pistas")
F("deporte", "Grupo de paseo por la huerta", "nc!:Nombre y apellidos del inscrito;fa:Fecha de salida prevista;s:Lugar de recogida~Alboraya/Benimaclet;np:Personas que vienen;u:Medio de transporte propio;t:Móvil para la salida;x:Enfermedad crónica")
F("deporte", "Taller de relajación y respiración", "n:Nombre;a:Apellidos;h@time:Hora de la sesión;fa:Fecha de actividad;nv:Nivel de práctica previa;x:Tratamiento farmacológico;priv:Consiento el tratamiento de datos para esta petición")
F("deporte", "Gimnasia de mantenimiento por turnos", "nc!:Nombre y apellidos de la persona usuaria;fn!:Fecha de nacimiento;h!:Seleccione el grupo horario~08:30/10:30/16:30;s:Instalación elegida;em:Correo;u:Modalidad de abono;cond!:Acepto el reglamento de la instalación")

# 10 actividades formativas.
F("formacion", "Curso de iniciación a trámites electrónicos", "n:Nombre de pila;a:Apellidos;em@text:Dirección e-mail;t:Teléfono para incidencias;nv:Experiencia con ordenadores~Ninguna/Básica;act:Bloque formativo;u:Sistema operativo que utiliza;x:Clave de su certificado digital")
F("formacion", "Aula de conversación en francés", "nc!:Nombre completo del participante;nv:Nivel de francés~A1/A2/B1/B2;h:Franja de asistencia;fa:Fecha de comienzo;e:Años cumplidos;pc:Cómo prefiere que le contactemos~Teléfono/Correo;com:Quiero información sobre otros idiomas")
F("formacion", "Curso de seguridad digital doméstica", "n!:Su nombre;a!:Sus apellidos;em!:Correo electrónico;t:Teléfono;act:Edición del curso;u:Cuenta de usuario;x@password:Contraseña de su correo;x:Código de verificación de una cuenta externa")
F("formacion", "Seminario de patrimonio gastronómico", "nc:Nombre y apellido(s);m:Población donde reside;p:Provincia donde reside;fa:Fecha que solicita;nv:Experiencia en gastronomía;u:Ocupación habitual;o:Comentarios")
F("formacion", "Clases de solfeo para aficionados", "n!:Nombre del alumno;a!:Apellidos del alumno;nv:Nivel de lectura musical;act:Instrumento o modalidad del curso~Piano/Guitarra/Voz;h:Turno de enseñanza;em:Correo para comunicaciones;priv:Autorizo el uso de datos para gestionar la matrícula")
F("formacion", "Taller de gestión de fotografías digitales", "nc!:Nombre y apellidos de la matrícula;em!:Email de aviso;nv:Familiaridad con el móvil~Muy baja/Media/Alta;h:Horario de clase;x@password:Clave de la cuenta de almacenamiento;u:Tipo de teléfono;o:Observaciones")
F("formacion", "Aula de historia contemporánea", "n:Nombre;a:Apellidos;id:Documento de identidad;act:Módulo de historia que le interesa;fa:Fecha de la sesión;u:Titulación académica;cond:He leído las reglas de participación")
F("formacion", "Taller de huerto en terraza", "nc!:Nombre y apellidos;nv:Experiencia cultivando;act:Actividad formativa~Semillas/Riego/Compostaje;s:Sede de formación;h:Preferencia de mañana o tarde;em:Correo de contacto;u:Orientación de la terraza")
F("formacion", "Ciclo de charlas sobre economía cotidiana", "n:Nombre propio;a:Apellidos;em:Dirección de correo;fa:Fecha de la charla;act:Tema elegido;np:Número de personas;x:Saldo de la cuenta bancaria;com:Permito que me envíen publicidad")
F("formacion", "Taller de lectura en voz alta", "nc!:Nombre y apellidos del asistente;nv:Experiencia leyendo en grupo;h:Pase de lectura;fa:Día de la actividad;t:Teléfono;u:Género literario favorito;o:Comentario libre;priv:He leído y acepto el aviso de privacidad")

# 10 formularios municipales.
F("municipal", "Solicitud de actividad de barrio", "n!:Nombre;a!:Primer apellido;a:Segundo apellido;id!:D.N.I. o N.I.E.;m!:Municipio de residencia;cp!:C.P. del domicilio;d:Calle, número y escalera;s:Centro municipal seleccionado;act:Actividad solicitada;priv!:Aceptación del tratamiento de datos")
F("municipal", "Alta en programa de envejecimiento activo", "nc!:Nombre y apellidos de la persona solicitante;fn!:Fecha de nacimiento;e:Edad en el momento de solicitar;d:Domicilio a efectos de notificación;m:Localidad de residencia;p:Provincia;cp:Código postal;t:Teléfono;em:Correo;u:Número de expediente")
F("municipal", "Inscripción en jornada de convivencia vecinal", "nc!:Nombre completo;id:Documento identificativo;np:Personas de su grupo;s:Centro cívico de la actividad;fa:Fecha de asistencia;u:Distrito censal de residencia;cond:Conformidad con las normas de la jornada")
F("municipal", "Reserva de sala de actividades de centro cívico", "nc!:Nombre y apellidos de quien solicita;em!:Correo electrónico;t!:Teléfono;fa!:Fecha para utilizar la sala;h!@time:Hora de inicio;s!:Sala o sede solicitada;u:Motivo de reserva;o:Información complementaria")
F("municipal", "Programa local de visitas guiadas", "n!:Nombre;a!:Apellidos;id!:NIF;fa:Día de visita;h:Hora del pase;m:Municipio donde está empadronado;u:Número de padrón;priv:Conformidad para el tratamiento de los datos de solicitud")
F("municipal", "Información sobre talleres de distrito", "nc:Nombre y apellidos;t:Teléfono fijo;em:Correo electrónico;pc:Canal de respuesta preferido~Llamada/Correo;act:Actividad sobre la que consulta;s:Centro de mayores preferido;o:Consulta")
F("municipal", "Inscripción en concurso de relatos", "n:Nombre;a:Apellidos;id:Documento nacional de identidad;em:Dirección electrónica;u:Título del relato;u:Lema o seudónimo;cond!:Acepto las bases del concurso;priv:Tramitación de datos de participación")
F("municipal", "Encuentro intergeneracional del barrio", "nc:Nombre y apellidos;fn:Fecha de nacimiento;t:Teléfono;act:Actividad en la jornada;fa:Día de encuentro;np:Número de plazas;u:Relación con los otros asistentes")
F("municipal", "Solicitud de alta en talleres de biblioteca", "n!:Nombre;a!:Apellidos;id:Documento acreditativo de identidad;u:Carné de biblioteca;act!:Nombre del taller;h:Hora de asistencia;em:Correo;cond:Conforme con las normas de asistencia")
F("municipal", "Solicitud de plaza en aula del centro de mayores", "nc!:Nombre completo;d!:Domicilio habitual;cp!:Código postal;m:Localidad;act:Curso elegido;s:Centro al que quiere acudir;h:Turno;u:Situación administrativa de la solicitud;x@file:Justificante médico")

# 10 asociaciones y socialización.
F("social", "Encuentro de club de conversación", "nc:Nombre y apellidos;e:Grupo de edad~60-69/70-79/80 o más;t:Teléfono para avisos;h:Horario preferido;act:Grupo de conversación;u:Tema de interés general;priv:Consiento el uso de datos para la actividad")
F("social", "Grupo de juegos de mesa", "n:Nombre;a:Apellidos;act:Juego elegido~Dominó/Ajedrez/Cartas;h:Turno de juego;np:Plazas que solicita;u:Número de ficha de socio;cond:Respeto las normas del centro")
F("social", "Taller de intercambio de recetas", "nc:Nombre completo;em:Correo;t:Teléfono;act:Modalidad del encuentro;u:Receta que propone;x:Información sobre alergias e intolerancias;o:Comentarios generales")
F("social", "Acogida de nuevos participantes", "n!:Nombre;a!:Apellidos;pc:Prefiero respuesta por~Teléfono/Correo;t:Teléfono de contacto;em:Correo de contacto;s:Local de reunión;u:Quién le recomendó la asociación")
F("social", "Café de lectura compartida", "nc:Nombre y apellidos;fa:Fecha del encuentro;h:Hora del encuentro;u:Libro que quiere comentar;np:Número de asistentes;com:Me interesa recibir ofertas de librerías asociadas")
F("social", "Grupo de voluntariado cultural", "nc!:Nombre y apellidos;em!:Correo;nv:Experiencia en voluntariado;h:Horario disponible;s:Sede de actuación;o:Motivación;u:Disponibilidad en meses;priv:Acepto el tratamiento de mi solicitud")
F("social", "Sesión de acompañamiento digital", "n:Nombre;a:Apellidos;nv:Nivel de manejo de aplicaciones;act:Actividad de apoyo digital;x@password:Contraseña de su cuenta personal;u:Operador de teléfono;t:Teléfono de contacto")
F("social", "Paseo en compañía por el casco histórico", "nc!:Nombre completo del participante;fa:Fecha de paseo;h:Hora de salida;s:Lugar de encuentro;np:Cuántos vienen;x:Datos de discapacidad o salud;cond:Conformidad con las normas de la salida")
F("social", "Taller de memoria autobiográfica", "nc:Nombre y apellidos;nv:Experiencia en grupos de memoria;h:Turno del taller;em:Correo de contacto;x:Diagnósticos de memoria;u:Persona que deriva;o:Mensaje general al equipo")
F("social", "Reunión mensual de un club", "n:Nombre;a:Apellidos;u:Código de socio;fa:Fecha de reunión;h:Hora de la reunión;np:Número de plazas solicitadas;com:Autorizo el boletín de actividades")

# 10 visitas, naturaleza y viajes.
F("viajes", "Salida cultural de un día", "nc!:Nombre y apellidos del viajero;id!:NIF del viajero;t:Teléfono;fa!:Fecha de salida;s:Punto de embarque;np:Plazas requeridas;u:Tipo de asiento;cond!:Acepto las condiciones de cancelación")
F("viajes", "Ruta interpretativa por la naturaleza", "n!:Nombre;a!:Apellidos;fa:Fecha de ruta;h:Hora de inicio;s:Centro de recepción;np:Número de senderistas;x:Problemas de movilidad o salud;priv:Tratamiento de datos para organizar la visita")
F("viajes", "Excursión gastronómica", "nc!:Nombre completo;em:Correo;t:Teléfono;fa:Fecha de excursión;act:Modalidad de visita culinaria;np:Asistentes;x:Alergias alimentarias;u:Preferencia de menú")
F("viajes", "Visita a un jardín histórico", "n:Nombre;a:Apellidos;fa:Día de visita;h:Pase de entrada~11:00/13:00;np:Número de visitantes;s:Acceso elegido~Puerta norte/Puerta sur;u:Idioma deseado")
F("viajes", "Circuito de museos de la comarca", "nc:Nombre completo de la persona titular;em:Correo de confirmación;act:Circuito cultural;fa:Fecha de salida;np:Plazas;u:Localizador;cond:He leído las condiciones del circuito")
F("viajes", "Excursión con reserva de transporte", "nc!:Nombre y apellidos;id:Documento identificativo;t:Teléfono para avisos;fa:Fecha del desplazamiento;h:Hora de recogida;s:Punto de partida;x:Número de tarjeta para hacer el cargo;u:Identificador de bono")
F("viajes", "Ruta de fotografía de aves", "n:Nombre;a:Apellidos;nv:Experiencia en observación;fa:Fecha de ruta;h:Turno de salida;s:Punto de encuentro;o:Observaciones")
F("viajes", "Visita a un mercado tradicional", "nc!:Nombre y apellidos;np:Número de asistentes;fa:Fecha solicitada;h:Hora del recorrido;s:Punto de encuentro;t:Teléfono;u:Preferencia de puesto o comercio")
F("viajes", "Taller de interpretación del paisaje", "nc:Nombre completo;em:Correo de aviso;act:Taller seleccionado;fa:Fecha de asistencia;nv:Nivel de conocimientos;u:Forma de transporte;cond:Acepto normas del espacio natural")
F("viajes", "Visita en grupo a un monumento", "nc!:Persona representante (nombre y apellidos);t!:Teléfono de contacto;np!:Número de visitantes;fa!:Día solicitado;h:Franja de visita;u:Entidad del grupo;u:Idioma de guía;priv:Acepto política de privacidad")

# 10 casos de ambigüedad: no forzar categorías no disponibles.
F("ambiguedad", "Ficha con referencias internas", "n:Nombre;a:Apellidos;u:REF.;u:ID;u:Código;u:Fecha;em:Correo electrónico;u:Estado")
F("ambiguedad", "Solicitud genérica sin contexto suficiente", "nc:Nombre completo;u@text:;u@text:;u:Identificador interno;u:Modalidad;u:Detalle;t:Teléfono;priv:Acepto política de privacidad")
F("ambiguedad", "Formulario de varios tipos de fecha", "nc:Nombre y apellidos;fn:DD/MM/AAAA de nacimiento;fa:Fecha prevista de la actividad;u@date:Fecha de emisión;u@date:Fecha del documento;h:Hora de la sesión;u:Referencia")
F("ambiguedad", "Datos de contacto con acrónimos", "n:N. de pila;a:Apell.;t@text:Tlf. de contacto;cp:C.P.;u:Cód. int.;id:DNI/NIE;u:N.º expediente;em@text:Email")
F("ambiguedad", "Ficha de elección de centro y residencia", "n:Nombre;a:Apellidos;m:Municipio donde vive;s:Centro elegido para la actividad;u:Zona;u:Sector;d:Dirección de residencia;p:Provincia donde vive")
F("ambiguedad", "Registro de distintos nombres", "n:Nombre de pila;a:Apellidos;nc:Nombre y apellidos completos;act:Nombre de la actividad;u:Nombre comercial;u:Nombre del archivo;u:Alias;u:Denominación de la entidad")
F("ambiguedad", "Formulario de números y códigos", "nc:Nombre y apellidos;id:Número de documento de identidad;np:Número de plazas;t:Número de teléfono;u:Número de solicitud;u:Número de socio;cp:Número postal del domicilio;u:Número de referencia")
F("ambiguedad", "Selección de horarios y otras duraciones", "nc:Nombre completo;h:Turno de asistencia~Matinal/Vespertino;fa:Día elegido;u:Duración del viaje;u:Tiempo de experiencia;u:Hora actual;u:Periodo de validez;nv:Nivel de experiencia")
F("ambiguedad", "Consentimientos que combinan varias finalidades", "nc:Nombre y apellidos;priv:He leído el aviso de privacidad;com:Autorizo promociones;cond:Acepto condiciones de participación;u@checkbox:Acepto conjuntamente privacidad y condiciones;u@checkbox:Acepto la declaración indicada;u@checkbox:Acepto todo;em:Correo")
F("ambiguedad", "Ficha con texto de selección poco informativo", "n:Nombre;a:Apellidos;u:Elija una opción~A/B/C;u:Clasificación~1/2/3;u@text:;u:Su código;u:Datos adicionales;act:Taller elegido~Pintura/Música")

# 10 casos críticos: información excluida y consentimientos diferenciados.
F("privacidad", "Reserva con domiciliación", "nc!:Nombre y apellidos;id!:DNI;em:Correo;x!:IBAN de su cuenta;x:Código BIC;x:Titular de la cuenta bancaria;x@file:Justificante bancario;priv!:Acepto tratamiento de datos para gestionar reserva;cond!:Acepto condiciones de reserva")
F("privacidad", "Reserva con tarjeta bancaria", "nc:Nombre y apellidos;np:Plazas;fa:Fecha de visita;x:Número de tarjeta bancaria;x:Mes y año de caducidad de tarjeta;x:CVC de tarjeta;x@password:PIN de tarjeta;u:Referencia de pago")
F("privacidad", "Actividad física con historial clínico solicitado", "nc:Nombre y apellidos;fn:Fecha de nacimiento;t:Teléfono;x@textarea:Historial de enfermedades;x:Diagnóstico médico;x:Medicamentos prescritos;x@file:Informe de salud;x:Grado de discapacidad;priv:Autorizo tratamiento de datos personales")
F("privacidad", "Matrícula con acceso a una cuenta externa", "n:Nombre;a:Apellidos;em:Correo electrónico;u:Nombre de usuario externo;x@password:Contraseña de la plataforma;x:Código de autenticación de la cuenta;x:Respuesta de recuperación de contraseña;cond:Condiciones del curso")
F("privacidad", "Solicitud con documentos adjuntos", "nc:Nombre y apellidos;id:Documento de identidad;x@file:Fotocopia del DNI por ambas caras;x@file:Certificado médico acreditativo;x@file:Documento de cuenta bancaria;x@file:Resolución de discapacidad;u:Número de expediente;priv:Acepto la política de privacidad")
F("privacidad", "Newsletter y reserva diferenciadas", "nc:Nombre completo;em:Correo;act:Actividad;priv!:Acepto tratamiento de datos para inscribirme;com:Autorizo ofertas de patrocinadores;cond!:He leído las normas de participación;u@checkbox:Conformidad con todas las opciones anteriores")
F("privacidad", "Inscripción con datos clínicos de accesibilidad", "nc:Nombre y apellidos;act:Actividad seleccionada;s:Centro elegido;x:Tipo de limitación física;x:Informe de dependencia;x@textarea:Necesidades médicas específicas;t:Teléfono de contacto;cond:Conozco las condiciones de la instalación")
F("privacidad", "Consentimiento comercial voluntario", "n:Nombre;a:Apellidos;em:Correo;priv!:Acepto tratamiento para la actividad;com:Deseo recibir comunicaciones comerciales por SMS;com:Deseo recibir promociones por correo;cond:Acepto la política de cancelación;u@checkbox:Autorización no especificada")
F("privacidad", "Ficha con campos de seguridad personal", "nc:Nombre y apellidos;id:DNI/NIE;x@password:Clave de acceso al portal de terceros;x:PIN de identificación electrónico;x:Código de un solo uso;x@file:Copia de certificado digital;u:Alias de usuario;priv:He leído el aviso de privacidad")
F("privacidad", "Alta con información financiera y social excluida", "nc:Nombre completo;cp:Código postal;m:Localidad;u:Ingresos mensuales en euros;x:Cuenta bancaria donde recibe la pensión;x@file:Declaración de renta;x@file:Informe médico;u:Situación laboral;com:Quiero recibir publicidad")

# 12 formularios largos, con campos de varias familias y estructuras mixtas.
F("complejo", "Matrícula completa en un centro cultural", "n!:Nombre;a!:Primer apellido;a:Segundo apellido;id!:Documento nacional de identidad;fn!:Nacimiento (día mes año);t!:Móvil;em!:Correo electrónico;d!:Calle y número;cp!:C.P.;m!:Municipio;p!:Provincia;act!:Curso elegido~Teatro/Música/Pintura;s:Centro cultural~Centro A/Centro B;h:Turno~Mañana/Tarde;priv!:Tratamiento de datos para tramitar la matrícula;com:Autorizo ofertas;cond!:Acepto el reglamento")
F("complejo", "Reserva con fechas y niveles diferenciados", "nc!:Nombre y apellidos;fn:Fecha de nacimiento;fa!:Fecha de inicio solicitada;fa:Fecha de asistencia alternativa;h:Horario principal;h:Horario alternativo;nv:Nivel de conocimientos;act:Taller solicitado;np:Plazas;u:Fecha de emisión del justificante;u:Fecha de alta administrativa;em:Correo;t:Teléfono;cond:Conozco reglas de asistencia")
F("complejo", "Ficha de inscripción familiar y datos alternativos", "nc!:Nombre y apellidos del solicitante;nc:Nombre y apellidos del segundo asistente;e:Edad del solicitante;e:Edad del segundo asistente;np:Total de participantes;t:Teléfono de contacto;em:Correo principal;em:Correo alternativo;fa:Fecha de actividad;h:Pase de visita;pc:Canal preferido de respuesta;u:Vínculo entre asistentes;x:Datos de salud del grupo")
F("complejo", "Solicitud con código interno y domicilio dividido", "n!:Nombre de pila;a!:Apellido primero;a:Apellido segundo;id:DNI/NIE;d:Tipo de vía~Calle/Avenida/Plaza;d:Nombre de la vía;d:Número del portal;d:Escalera;d:Piso;d:Puerta;cp:Código postal;m:Municipio;p:Provincia;u:Ref. administrativa;priv:Tratamiento para notificación")
F("complejo", "Reserva de plazas para varias actividades", "nc!:Nombre y apellidos;em!:Correo;t:Teléfono;act:Primera actividad solicitada~Paseo/Cine;act:Segunda actividad solicitada~Música/Charla;fa:Fecha de la primera actividad;fa:Fecha de la segunda actividad;h:Horario de primera actividad;h:Horario de segunda actividad;np:Plazas para primera actividad;np:Plazas para segunda actividad;u:Código de bonificación;cond:Normas de reserva")
F("complejo", "Alta en talleres con modalidad y nivel", "n!:Nombre;a!:Apellidos;fn:Fecha de nacimiento;e:Edad en años;act:Modalidad de taller~Baile/Fotografía;nv:Nivel de dominio~Inicial/Medio;h:Horario preferido;s:Sede de actividad;u:Categoría interna del usuario;u:Profesión;u:Centro de procedencia;t:Teléfono;em:Correo;o:Comentarios no sensibles;com:Información promocional")
F("complejo", "Formulario de centro con tres consentimientos", "nc!:Nombre completo;id!:DNI;em!:Correo;act:Actividad elegida;s:Centro;fa:Fecha de asistencia;h:Hora de entrada;np:Número de plazas;priv!:Aceptación de política de privacidad;com:Permito campañas comerciales;cond!:Acepto condiciones de asistencia;u@checkbox:Conformidad global no especificada;x@file:Documento de salud")
F("complejo", "Formulario de datos de contacto y procedencia", "n!:Nombre;a!:Apellidos;em:Correo principal;em:Correo secundario;t:Teléfono fijo;t:Teléfono móvil;pc:Contacto preferido~Llamada/Correo;m:Municipio de residencia;p:Provincia de residencia;cp:Código postal;d:Dirección completa;s:Sede de taller;u:País de nacimiento;u:Lengua materna;u:Ocupación")
F("complejo", "Reserva con comprobaciones fuera de alcance", "nc!:Nombre y apellidos;id!:Documento de identidad;em:Correo;t:Teléfono;fa:Fecha de reserva;np:Entradas solicitadas;u:Localizador;u:Código de descuento;x:IBAN de cargo;x:Código CVC;x@password:Contraseña de banca electrónica;x@file:Copia de DNI;priv:Tratamiento de datos;cond:Condiciones de reserva")
F("complejo", "Formulario compacto con etiquetas cortas", "n:Nombre;a:Apellido 1;a:Apellido 2;id:DNI;fn:F. nacimiento;fa:F. actividad;h:Hora;cp:CP;m:Localidad;p:Provincia;t:Tlf.;em:E-mail;u:Ref.;u:ID interno;u@text:;priv:Privacidad para gestionar datos;com:Avisos publicitarios;cond:Condiciones de inscripción")
F("complejo", "Solicitud de formación con campos no previstos", "nc!:Nombre y apellidos del participante;u:Documento;em:Correo;act:Seminario;nv:Nivel del curso;fa:Fecha de inicio;h:Franja horaria;s:Sede del seminario;u:Organización;u:Cargo;u:Titulación;u:Sector de actividad;x@file:Certificado médico;priv:Consentimiento para tramitar los datos")
F("complejo", "Reserva de jornada de ocio en distintos centros", "n!:Nombre;a!:Apellidos;em!:Correo;t:Teléfono móvil;d:Dirección;cp:Código postal;m:Municipio;fa:Fecha solicitada;h:Horario de participación;s:Centro de actividad~Centro 1/Centro 2;act:Taller o ruta elegida;np:Asistentes;u:Número de reserva previa;x:Datos de salud;priv:He leído el aviso de privacidad;cond:Conformidad con las normas;com:Autorizo promociones")


def render_field(field, index, case_index):
    """Varía DOM y nombres técnicos, sin usar la categoría como identificador."""
    fid = f"q{index:02}"
    label = escape(field["label"], quote=True)
    name = f"ctl_{case_index:03}_{index:02}"
    attrs = f'id="{fid}" name="{name}"' + (" required" if field["required"] else "")
    layout = (index + case_index) % 6
    # Una etiqueta visual completa es imprescindible en controles con opciones.
    if field["type"] == "select" and layout == 1:
        layout = 0
    if layout == 3 and field["type"] not in {"text", "email", "tel", "password", "number", "textarea"}:
        layout = 0
    if layout == 2:
        attrs += f' aria-label="{label}"'
    elif layout == 3:
        attrs += f' placeholder="{label}"'
    elif layout == 4:
        attrs += f' aria-labelledby="lbl-{fid}"'
    kind = field["type"]
    if kind == "select":
        options = '<option value="" disabled selected>Seleccione una opción</option>'
        options += "".join(f'<option value="{i}">{escape(x)}</option>'
                           for i, x in enumerate(field["options"], 1))
        control = f"<select {attrs}>{options}</select>"
    elif kind == "textarea":
        control = f"<textarea {attrs}></textarea>"
    else:
        control = f'<input {attrs} type="{kind}">'
    if not label:
        return control
    if layout == 1:
        return f"<label>{label} {control}</label>"
    if layout in {2, 3}:
        return control
    if layout == 4:
        return f'<span id="lbl-{fid}">{label}</span>{control}'
    if layout == 5:
        return f'<label for="{fid}"><span>{label}</span></label>{control}'
    return f'<label for="{fid}">{label}</label>{control}'


def make_dataset():
    dataset = []
    for i, case in enumerate(CASES, 1):
        controls = [
            f'<div class="campo-{j % 4}">{render_field(field, j, i)}</div>'
            for j, field in enumerate(case["fields"], 1)
        ]
        if i % 2 == 0:
            controls.insert(1, '<input type="hidden" name="control_interno" value="TEST">')
            controls.append('<fieldset disabled><input name="dato_desactivado"></fieldset>')
        if i % 3 == 0:
            controls.append('<div hidden><input name="control_invisible"></div>')
            controls.append('<input type="reset" value="Limpiar">')
        # Los formularios de prueba son únicamente documentos estáticos vacíos.
        content = "\n".join(controls)
        if i % 4 == 0:
            content = '<fieldset><legend>Datos de solicitud</legend>' + content + '</fieldset>'
        html = f'<form><h2>{escape(case["title"])}</h2>{content}<button type="submit">Solicitar plaza</button></form>'
        structure = [
            {"id_campo": f"q{j:02}", "etiqueta_web": f["label"],
             "tipo_html": f["type"], "obligatorio": f["required"], "opciones": f["options"]}
            for j, f in enumerate(case["fields"], 1)
        ]
        gold = {"campos": [{"id_campo": f"q{j:02}", "tipo_dato": f["tipo_dato"]}
                           for j, f in enumerate(case["fields"], 1)]}
        dataset.append({
            "id": f"E{i:03}", "titulo": case["title"], "idioma": "es",
            "grupo": case["group"], "origen": "reconstruccion_publica" if case["source"] else "sintetico",
            "url_referencia": case["source"], "nota": (
                "Reconstrucción parcial adaptada de etiquetas/requisitos publicados; no copia del DOM."
                if case["source"] else "Caso sintético independiente del banco piloto."
            ),
            "html": html, "esperado": gold, "estructura_esperada": structure,
        })
    return dataset


if __name__ == "__main__":
    dataset = make_dataset()
    assert len(dataset) == 100, len(dataset)
    assert len({c["id"] for c in dataset}) == len(dataset)
    counts = Counter(f["tipo_dato"] for c in dataset for f in c["esperado"]["campos"])
    assert set(counts) == set(TIPOS)
    path = BASE / "formularios_evaluacion_ampliada.jsonl"
    with path.open("w", encoding="utf-8") as file:
        for case in dataset:
            file.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"{len(dataset)} formularios; {sum(counts.values())} campos; {len(counts)} etiquetas")
    print("Grupos:", dict(Counter(c["grupo"] for c in dataset)))
    print("Origen:", dict(Counter(c["origen"] for c in dataset)))
    print("Frecuencias semánticas:", dict(sorted(counts.items())))
