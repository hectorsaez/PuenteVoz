"""Amplía el banco de intenciones con peticiones libres de eventos (v2).

Genera `intenciones_puentevoz_v2.csv` a partir de `intenciones_puentevoz.csv`
sin modificarlo, para que las métricas del v1 sigan siendo reproducibles.

Motivo: en el v1 todas las `solicitar_actividad` son genéricas (cursos, talleres,
"¿qué eventos hay?"). Peticiones con un evento concreto ("quiero ir al concierto
de X", "inscríbeme en la carrera de Y") se clasificaban mal. Se añaden:
  - solicitar_actividad: peticiones libres con eventos concretos de muchos tipos,
    ciudades y formas de pedirlo (también estilo transcripción de voz).
  - intencion_desconocida: negativos duros con las mismas construcciones
    ("quiero ir a...", "apúntame...") pero sin ser eventos.

Los ejemplos de evaluación manual (circo Wonderland, celebración intergeneracional
de Navidad) NO se incluyen a propósito: sirven de prueba fuera de entrenamiento.

Uso, desde la raíz:
    python datasets/intenciones/ampliar_peticiones_libres.py
"""

import csv
import random
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).parent
ORIGEN, DESTINO = AQUI / "intenciones_puentevoz.csv", AQUI / "intenciones_puentevoz_v2.csv"
FUENTE = "PuenteVoz_sintetico_libre"
INICIO = ["¿En qué puedo ayudarte?", "Dime, ¿qué te gustaría hacer?", ""]

SOLICITAR = """
Quiero ir al concierto de Joan Manuel Serrat en Valencia
quiero apuntarme a la media maratón de Valencia
Inscríbeme en la carrera popular 10K de Madrid
necesito entradas para el festival de jazz de Vitoria
quiero ir a las Fallas este año
Me gustaría asistir a la mascletà de mañana
quiero participar en la Volta a Peu de València
dónde me apunto para el torneo de petanca del barrio
cómo me inscribo en la marcha cicloturista de Gandia
quisiera ir al teatro a ver La Celestina
quiero entradas para el musical del Rey León
apúntame a la ruta senderista por la Sierra Calderona
Busco entradas para el partido del Valencia el domingo
quiero ir a la feria del libro de Madrid
me gustaría visitar la exposición de Sorolla
quiero apuntarme a la San Silvestre vallecana
Necesito inscribirme en el congreso de geriatría de Barcelona
quiero ir al cine de verano en el parque
quiero asistir a la cabalgata de Reyes
Apuntadme a la excursión del Imserso a Peñíscola
quiero ir a la ópera en el Palau de les Arts
quiero apuntarme a la carrera solidaria contra el cáncer
Me gustaría ir al mercadillo medieval de este fin de semana
inscríbeme en el campeonato de ajedrez de mayores
quiero ver el espectáculo de flamenco de esta noche
dónde puedo comprar entradas para el concierto de la banda municipal
quiero ir a la procesión del Corpus
me apetece ir al festival de cine de Sevilla
Quisiera apuntarme al curso de verano de la universidad
quiero ir a la fiesta de la vendimia
apúntame a la clase de zumba del polideportivo
Quiero ir a la charla sobre estafas por internet de la biblioteca
cómo me apunto al viaje cultural a Toledo
quiero inscribirme en la maratón de Sevilla
quiero reservar para la visita guiada al Museo del Prado
me gustaría participar en el taller de cerámica del centro cívico
quiero ir a ver el correfocs
Busco inscripción para la travesía a nado del puerto
Necesito entradas para el concierto de Navidad del coro
quiero ir a la Feria de Abril
inscribe a mi marido y a mí en el baile de salón del jueves
quiero ir a la exposición de belenes
quisiera apuntarme a la gimnasia para mayores del ayuntamiento
Quiero ir a ver los fuegos artificiales de las fiestas
dónde se hace la inscripción para el campeonato de dominó
quiero ir al concierto de la Orquesta de València en el Palau
quiero participar en la plantà de la falla
me gustaría ir a una tarde de teatro leído en la biblioteca
Quiero apuntarme a la ruta de las ermitas
cómo puedo asistir a la gala benéfica de la Cruz Roja
quiero apuntarme al torneo de pádel de mayores
quiero entradas para el festival de Benicàssim
Estoy buscando inscribirme en el curso de memoria del centro de mayores
quiero ir al desfile de moros y cristianos de Alcoy
me gustaría apuntarme a la jornada de puertas abiertas del observatorio
inscríbeme en la carrera de la mujer
quiero ir al concierto de Rosalía
Me interesa el taller de cocina saludable del centro social
quiero ir a la tomatina de Buñol
quiero ver el partido de balonmano del sábado
apúntame al coro de la parroquia
quiero ir a la noche de los museos
cómo me apunto al campamento urbano de abuelos y nietos
Quiero asistir al pregón de las fiestas del barrio
quiero apuntarme a la excursión a las Cuevas de San José
quisiera inscribirme en la carrera de orientación del parque
necesito saber cómo participar en el certamen de paellas de Sueca
quiero ir al festival de música antigua
Me gustaría ir a la fiesta de la Candelera
quiero entradas para el ballet del Lago de los Cisnes
quiero ir a la feria de muestras
quiero apuntarme a la ruta en bici por el río Turia
cómo me inscribo en la cena de fin de curso del aula de mayores
me apetece ir al mercado navideño de la plaza
quiero inscribirme en el taller de teléfono móvil para mayores de la biblioteca
Me gustaría ir a la verbena de San Juan
quiero ir a la obra de teatro que ponen en el auditorio
quiero ir a la feria del vino de este sábado
apúntame a la excursión de la asociación de vecinos
quiero asistir al concierto de los Amigos de la Música
inscríbeme en la liga de tenis de mesa
quiero ir al festival de títeres
quisiera ir al cine fórum del jueves
quiero apuntarme a la caminata popular de esta mañana
quiero ir al torneo de ajedrez de la plaza
Estoy interesado en el viaje al Camino de Santiago
quiero apuntarme a la competición de bolos de Alicante
""".strip().splitlines()

DESCONOCIDA = """
quiero ir al médico mañana por la mañana
quiero ir a casa de mi hija el domingo
apúntame en la lista de la compra que necesito leche
quiero ir a la farmacia de guardia
necesito un taxi para ir al aeropuerto
quiero ir al banco a las diez
dime cómo llego al hospital La Fe en autobús
quiero apuntar una cita con el dentista
llama a mi hijo por favor
apunta en mi agenda que mañana vienen los fontaneros
quiero ir al mercado a comprar fruta
cuánto tarda el tren de Valencia a Madrid
quiero ir al baño
pon una alarma para ir al mercado a las nueve
quiero inscribirme en la lista de espera del médico de cabecera
necesito entradas de autobús para el jueves
quiero ir a la peluquería esta tarde
quiero comprar una entrada de metro para dos zonas
reserva mesa en un restaurante para el sábado
quiero ir a la oficina de correos a recoger un paquete
qué tiempo hará el día de la maratón de Valencia
cuánto mide el estadio de Mestalla
quién ganó la liga el año pasado
quiero apuntar el cumpleaños de mi nieta en el calendario
dime a qué hora sale el último autobús a casa
cuéntame un chiste
pon música de Serrat
quiero ir a visitar a mi hermana a Alicante
dónde está la comisaría más cercana
quiero ir a ver a mi nieto jugar en el patio
""".strip().splitlines()


def main():
    filas = list(csv.DictReader(ORIGEN.open(encoding="utf-8")))
    campos = list(filas[0].keys())
    vistos = {(f["texto"].casefold().strip(), f["contexto"].casefold().strip()) for f in filas}
    rng = random.Random(42)
    nuevos = []
    for intencion, label, textos in (("solicitar_actividad", "1", SOLICITAR),
                                     ("intencion_desconocida", "13", DESCONOCIDA)):
        for texto in textos:
            texto = texto.strip()
            for _ in range(3):
                ctx = rng.choice(INICIO)
                if (texto.casefold(), ctx.casefold()) not in vistos:
                    break
            else:
                raise ValueError(f"Duplicado: {texto}")
            vistos.add((texto.casefold(), ctx.casefold()))
            nuevos.append(dict(texto=texto, contexto=ctx, intencion=intencion, label=label,
                               fuente=FUENTE, id_fuente="", tipo_fuente="sintetico", texto_original=""))
    for i, f in enumerate(nuevos, len(filas) + 1):
        f["id"] = f"PV{i:04d}"
    with DESTINO.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(filas + nuevos)
    print(DESTINO, len(filas) + len(nuevos), Counter(f["intencion"] for f in nuevos))


if __name__ == "__main__":
    main()
