"""Clon de pruebas de la venta de entradas de los museos municipales (museosvalencia.omesa.es).

Sirve para probar y entrenar a PuenteVoz sin tocar la web real ni gastar aforo de verdad:

- Si la entrada cuesta dinero (`--precio`), tras los datos personales se llega a una pasarela de pago
  simulada: ahí se detiene PuenteVoz. La tarjeta viene puesta con datos de prueba, de solo lectura y sin
  nombre: «Pagar» (que pulsa la persona) solo manda la orden de pagar esa compra y da el PDF. Ninguna ruta
  recibe datos de tarjeta. El pago, en la web real, lo hace siempre la persona.
- Las mismas rutas que la web real (`/apps/tickets/index.php`, `tickets.php?c=N`, `static.php?c=N`), con los
  25 museos del listado. La compra del Museo de la Semana Santa Marinera (`tickets.php?c=12`) copia la real:
  número de entradas → horario → datos personales → PDF «Versión para imprimir». Desde el 18/12/2026 la página
  copia también la estructura de la real (aviso de cookies, calendario, lista de cantidades, tabla de horas,
  mismos identificadores), para que el adaptador de PuenteVoz sea el mismo para las dos. Como en la real, tocar
  una hora aparta las plazas un rato (prerreserva) y caducan solas si no se compra. Los demás museos con venta
  en línea usan esa misma compra con su nombre; los de `static.php` no venden en línea.
- Tres eventos INVENTADOS con entradas de pago (`tickets.php?c=90..92`, «evento de prueba»), que no existen
  en la web real: con importe, la compra acaba en la pasarela simulada, donde PuenteVoz deja a la persona.
  Si todas las entradas elegidas son gratuitas, no hay pasarela y sale el PDF.
- Todo queda en memoria del proceso: no hay base de datos, no se escribe nada en disco y no sale ninguna
  petición a internet.
- El PDF copia la estructura del justificante real, pero sin el escudo del Ayuntamiento, con la marca
  «SIMULACIÓN - NO VÁLIDO COMO ENTRADA» y con un código de barras y un QR de prueba que no dan acceso a nada.
"""
from __future__ import annotations

import hashlib
import html
import itertools
import json
import re
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

RAIZ = Path(__file__).resolve().parents[4]
CARPETA = RAIZ / "datasets/portal_simulado/museos"
NOMBRE_PDF = "Versión para imprimir.pdf"
MARCA = "SIMULACIÓN - NO VÁLIDO COMO ENTRADA"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PRERRESERVA = timedelta(minutes=15)  # lo que dura una hora apartada sin comprar
# Rótulos de compra.html para los datos que un evento de prueba puede exigir («obligatorios» en datos.json).
ETIQUETAS_DATOS = {"nombre": "Nombre", "apellidos": "Apellidos", "documento": "DNI", "direccion": "Dirección",
                   "codigo_postal": "Cod.Postal", "localidad": "Localidad", "provincia": "Provincia", "movil": "Móvil"}


def cargar_datos(carpeta: Path = CARPETA) -> dict:
    return json.loads((carpeta / "datos.json").read_text(encoding="utf-8"))


def fichas_eventos_prueba(hoy: date | None = None) -> list[dict]:
    """Los eventos inventados del clon como fichas de catálogo de prueba (solo pruebas: nunca en modo privado)."""
    hoy = hoy or date.today()
    fichas = []
    for e in cargar_datos()["eventos"]:
        fichas.append({
            "_comentario": "#evento de prueba del clon de museos: inventado, no existe en la web real",
            "prueba": True, "origen": "web", "entidad": "Ajuntament de València", "municipio": "València",
            "zona": None, "modalidad": "presencial", "horarios": e["franjas"], "edad_minima": None,
            "edad_maxima": None, "precio_euros": min(t["precio"] for t in e["tipos"]), "accesibilidad": [],
            "fuente_validada": True, "tipo_tramite": "compra_entradas",
            "url_fuente": "https://museosvalencia.omesa.es/apps/tickets/index.php",
            "url_tramite": f"https://museosvalencia.omesa.es/apps/tickets/tickets.php?c={e['c']}",
            "fecha_verificacion": f"{hoy:%Y-%m-%d}", "estado_inscripcion": "abierta",
            "requisitos": ["Correo electrónico", *(ETIQUETAS_DATOS[k] for k in e.get("obligatorios", ()))],
            "observaciones": e["aviso"], "id": f"evento_prueba_museos_{e['c']}", "actividad_tipo_id": "evento_museo",
            "nombre": e["nombre"].replace(" (evento de prueba)", ""), "categoria": "Museos y monumentos",
            "descripcion": e["nombre"], "tipo_oferta": "entrada_evento", "direccion_sede": e["direccion"][0],
            "centro_nombre": e["sede"],  # el sitio: «el concierto del Almudín» lo encuentra
        })
    return fichas


# --- Compras ------------------------------------------------------------------------------------

@dataclass
class Compra:
    localizador: str
    creada: datetime
    fecha: date
    hora: str
    entradas: list[tuple[str, int, float]]  # (tipo, cantidad, precio unitario)
    datos: dict[str, str] = field(default_factory=dict)
    c: int = 12  # página de compra (tickets.php?c=N)
    pagada: bool = False  # solo la persona, pulsando «Pagar» en la pasarela simulada

    @property
    def importe(self) -> float:
        return sum(c * p for _, c, p in self.entradas)


class Taquilla:
    """Aforo por franja y compras de una página de compra, solo en memoria."""

    def __init__(self, museo: dict, reloj: Callable[[], datetime] = datetime.now, precio: float | None = None,
                 numeros: Iterator[int] | None = None):
        self.museo = museo
        if precio is not None:  # para probar la pasarela: la entrada real es gratuita
            self.museo = {**self.museo, "tipos": [{**t, "precio": precio} for t in self.museo["tipos"]]}
        self.reloj = reloj
        # Eventos con sesión solo ciertos días («dias» desde hoy). La página los recibe como «fechas».
        hoy = reloj().date()
        self.dias = {hoy + timedelta(days=n) for n in museo["dias"]} if "dias" in museo else None
        if self.dias is not None:
            self.museo = {**self.museo, "fechas": [f"{d:%d/%m/%Y}" for d in sorted(self.dias)]}
        self.vendidas: dict[tuple[date, str], int] = {}
        self.apartadas: dict[str, tuple[date, str, int, datetime]] = {}  # token → (día, hora, plazas, caduca)
        self.compras: dict[str, Compra] = {}
        self._numeros = numeros or itertools.count(1)  # compartido: localizadores únicos entre páginas
        self._cerrojo = threading.Lock()

    def hay_sesion(self, dia: date) -> bool:
        return self.dias is None or dia in self.dias

    def _apartadas(self, dia: date, hora: str, salvo: str | None) -> int:
        ahora = self.reloj()
        for token in [t for t, (*_, caduca) in self.apartadas.items() if caduca <= ahora]:
            del self.apartadas[token]
        return sum(n for t, (d, h, n, _) in self.apartadas.items() if (d, h) == (dia, hora) and t != salvo)

    def franjas(self, dia: date, token: str | None = None) -> list[dict]:
        """Plazas libres de cada franja (sin contar las que aparta esta misma página). Las ya pasadas de hoy
        salen a 0, como en la web real."""
        ahora = self.reloj()
        libres = []
        for hora in self.museo["franjas"]:
            pasada = (dia < ahora.date() or (dia == ahora.date() and hora <= ahora.strftime("%H:%M"))
                      or not self.hay_sesion(dia))
            quedan = 0 if pasada else (self.museo["aforo_franja"] - self.vendidas.get((dia, hora), 0)
                                       - self._apartadas(dia, hora, token))
            libres.append({"hora": hora, "libres": max(quedan, 0)})
        return libres

    def prerreservar(self, token: str, dia: date, hora: str, total: int) -> bool:
        """Como la web real al tocar una hora: aparta las plazas para esta página (la hora anterior se suelta)."""
        if not token or total <= 0:
            return False
        with self._cerrojo:
            franja = next((f for f in self.franjas(dia, token) if f["hora"] == hora), None)
            if franja is None or franja["libres"] < total:
                return False
            self.apartadas[token] = (dia, hora, total, self.reloj() + PRERRESERVA)
            return True

    def comprar(self, pedido: dict) -> tuple[Compra | None, str | None]:
        """Valida el pedido como la web (email obligatorio, protección de datos) y reserva el aforo."""
        try:
            dia = datetime.strptime(pedido.get("fecha", ""), "%d/%m/%Y").date()
        except ValueError:
            return None, "La fecha no es válida."
        if not self.hay_sesion(dia):
            return None, "Ese día no hay sesión."
        tipos = {t["id"]: t for t in self.museo["tipos"]}
        entradas = []
        for clave, cantidad in (pedido.get("entradas") or {}).items():
            tipo = tipos.get(clave)
            if tipo is None or not isinstance(cantidad, int) or cantidad < 0:
                return None, "Tipo de entrada no válido."
            if cantidad and not tipo["minimo"] <= cantidad <= tipo["maximo"]:
                return None, f"{tipo['nombre']}: entre {tipo['minimo']} y {tipo['maximo']} entradas."
            if cantidad:
                entradas.append((tipo["nombre"], cantidad, float(tipo["precio"])))
        total = sum(c for _, c, _ in entradas)
        if not total:
            return None, "Elija el número de entradas."
        datos = {k: str(v).strip()[:120] for k, v in (pedido.get("datos") or {}).items()}
        if not EMAIL.fullmatch(datos.get("email", "")):
            return None, "El campo Email es obligatorio."
        for clave in self.museo.get("obligatorios", ()):  # eventos de prueba con entrada nominativa
            if not datos.get(clave):
                return None, f"El campo {ETIQUETAS_DATOS.get(clave, clave)} es obligatorio."
        if not pedido.get("proteccion_datos"):
            return None, "Debe aceptar la información sobre protección de datos."
        hora = pedido.get("hora", "")
        token = pedido.get("token") if isinstance(pedido.get("token"), str) else None
        with self._cerrojo:
            franja = next((f for f in self.franjas(dia, token) if f["hora"] == hora), None)
            if franja is None:
                return None, "Elija el horario de visita."
            if franja["libres"] < total:
                return None, "No quedan plazas suficientes en ese horario."
            self.vendidas[(dia, hora)] = self.vendidas.get((dia, hora), 0) + total
            self.apartadas.pop(token, None)
            compra = Compra(f"SIM{next(self._numeros):09d}", self.reloj(), dia, hora, entradas, datos,
                            self.museo["c"])
            self.compras[compra.localizador] = compra
        return compra, None


# --- PDF «Versión para imprimir» ----------------------------------------------------------------

def _texto_pdf(texto: str) -> str:
    """Cadena PDF en WinAnsi (Helvetica estándar): tildes y ñ sin incrustar fuentes."""
    crudo = texto.encode("cp1252", "replace").decode("latin-1")
    return "(" + crudo.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


class _Lienzo:
    """Lo justo para dibujar el justificante: texto, rectángulos y líneas en una página A4."""

    ALTO = 842

    def __init__(self):
        self.ops: list[str] = []

    def texto(self, x, y, cadena, tam=9, negrita=False, gris=0.0):
        fuente = "/F2" if negrita else "/F1"
        self.ops.append(f"{gris:.2f} g BT {fuente} {tam} Tf {x:.1f} {self.ALTO - y:.1f} Td {_texto_pdf(cadena)} Tj ET 0 g")

    def rect(self, x, y, ancho, alto, relleno=True):
        self.ops.append(f"{x:.1f} {self.ALTO - y - alto:.1f} {ancho:.1f} {alto:.1f} re {'f' if relleno else 'S'}")

    def linea(self, x1, y1, x2, y2):
        self.ops.append(f"0.5 w {x1:.1f} {self.ALTO - y1:.1f} m {x2:.1f} {self.ALTO - y2:.1f} l S")

    def marca_agua(self, cadena):
        self.ops.append(f"0.85 g BT /F2 28 Tf 0.766 0.643 -0.643 0.766 75 160 Tm {_texto_pdf(cadena)} Tj ET 0 g")

    def documento(self) -> bytes:
        contenido = "\n".join(self.ops).encode("latin-1")
        objetos = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            "<< /Title {} /Producer (PuenteVoz - clon de pruebas) >>".format(_texto_pdf(NOMBRE_PDF)).encode("latin-1"),
        ]
        salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        posiciones = []
        for n, cuerpo in enumerate(objetos, 1):
            posiciones.append(len(salida))
            salida += b"%d 0 obj\n" % n + cuerpo + b"\nendobj\n"
        xref = len(salida)
        salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
        salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
        salida += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objetos) + 1, len(objetos), xref)
        return bytes(salida)


def _bits_de_prueba(semilla: str, n: int) -> list[int]:
    """Bits deterministas a partir de un texto de prueba: el dibujo no codifica ningún acceso real."""
    bits, bloque = [], hashlib.sha256(semilla.encode()).digest()
    while len(bits) < n:
        bits += [(b >> i) & 1 for b in bloque for i in range(8)]
        bloque = hashlib.sha256(bloque).digest()
    return bits[:n]


def _codigo_barras(lienzo: _Lienzo, x, y, semilla):
    for i, bit in enumerate(_bits_de_prueba("barras-" + semilla, 70)):
        lienzo.rect(x + i * 1.6, y, 1.6 if bit else 0.6, 34)


def _qr_de_prueba(lienzo: _Lienzo, x, y, semilla, lado=21, modulo=3.2):
    bits = _bits_de_prueba("qr-" + semilla, lado * lado)
    for fila in range(lado):
        for col in range(lado):
            en_esquina = any(fila - f0 in range(7) and col - c0 in range(7)
                             for f0, c0 in ((0, 0), (0, lado - 7), (lado - 7, 0)))
            if en_esquina:
                f, c = (fila % 7 if fila < 7 else (fila - lado + 7)), (col % 7 if col < 7 else (col - lado + 7))
                negro = f in (0, 6) or c in (0, 6) or (2 <= f <= 4 and 2 <= c <= 4)
            else:
                negro = bits[fila * lado + col]
            if negro:
                lienzo.rect(x + col * modulo, y + fila * modulo, modulo, modulo)


def enmascarar_documento(documento: str) -> str:
    """Como el justificante real: «*****003*» (solo tres cifras centrales a la vista)."""
    limpio = re.sub(r"[\s.-]", "", documento.upper())
    if len(limpio) < 9:
        return "*" * len(limpio)
    return "*" * 5 + limpio[5:8] + "*" * (len(limpio) - 8)


def pdf_version_para_imprimir(compra: Compra, museo: dict) -> bytes:
    d = compra.datos
    nombre, apellidos = d.get("nombre", ""), d.get("apellidos", "")
    documento = enmascarar_documento(d.get("documento", ""))
    sello = compra.creada.strftime("%d/%m/%y %H:%M")
    lienzo = _Lienzo()
    lienzo.marca_agua(MARCA)
    lienzo.texto(40, 50, "CLON DE PRUEBAS - PuenteVoz", 11, negrita=True)
    lienzo.texto(40, 64, "Sin validez: no da acceso al museo", 8, gris=0.3)
    lienzo.texto(40, 112, "COMPRA DE ENTRADAS", 13, negrita=True)
    _codigo_barras(lienzo, 440, 20, compra.localizador)
    lienzo.texto(400, 68, f"{compra.localizador} {sello}", 10)
    lienzo.texto(470, 100, "***QR", 10, negrita=True)
    lienzo.texto(458, 112, "PRUEBA***", 10, negrita=True)
    _qr_de_prueba(lienzo, 460, 122, compra.localizador)
    y = 150
    lienzo.texto(40, y, "Nº", 9, negrita=True)
    lienzo.texto(80, y, "Descripcion", 9, negrita=True)
    lienzo.texto(330, y, "Importe", 9, negrita=True)
    n = 0
    for tipo, cantidad, precio in compra.entradas:
        for _ in range(cantidad):
            n += 1
            y += 24
            lienzo.texto(40, y, str(n))
            lienzo.texto(80, y - 6, tipo)
            lienzo.texto(80, y + 5, f"{museo['nombre_entrada']} - {compra.fecha:%d/%m/%Y} {compra.hora}")
            lienzo.texto(330, y, f"{precio:.2f}")
    y += 26
    lienzo.texto(40, y, "Nº", 9, negrita=True)
    lienzo.texto(80, y, "Nombre", 9, negrita=True)
    lienzo.texto(330, y, "DNI", 9, negrita=True)
    y += 18
    lienzo.texto(40, y, "1")
    lienzo.texto(80, y, f"{apellidos} {nombre}".strip())
    lienzo.texto(330, y, documento)
    y += 30
    total = sum(c * p for _, c, p in compra.entradas)
    for i, linea in enumerate([f"{nombre} {apellidos}".strip(), d.get("direccion", ""), f"Documento {documento}"]):
        lienzo.texto(40, y + i * 16, linea, 11)
    lienzo.rect(370, y - 14, 185, 60, relleno=False)
    lienzo.texto(375, y - 2, "Sin Importe" if not total else "Importe", 9, negrita=True)
    for x, cabecera, valor in ((375, "Base", f"{total:.2f} €"), (420, "Tipo IVA", "0.00 %"),
                               (470, "Cuota IVA", "0.00 €"), (515, "Total", f"{total:.2f} €")):
        lienzo.texto(x, y + 18, cabecera, 8)
        lienzo.texto(x, y + 36, valor, 8)
    y += 80
    for i, linea in enumerate(museo["direccion"]):
        lienzo.texto(40, y + i * 20, linea, 9)
    lienzo.linea(40, 800, 555, 800)
    lienzo.texto(40, 815, f"{MARCA}. Documento generado por el clon local de pruebas de PuenteVoz.", 7, gris=0.3)
    return lienzo.documento()


# --- Páginas ------------------------------------------------------------------------------------

def _pagina(titulo: str, cuerpo: str) -> str:
    return (CARPETA / "plantilla.html").read_text(encoding="utf-8").replace(
        "{{titulo}}", html.escape(titulo)).replace("{{cuerpo}}", cuerpo)


def pagina_listado(datos: dict) -> str:
    tarjetas = []
    for m in datos["museos"]:
        destino = f"{m['pagina']}.php?c={m['c']}"
        tarjetas.append(f'<a class="tarjeta" href="{destino}"><span>{html.escape(m["nombre"])}</span></a>')
    eventos = [f'<a class="tarjeta" href="tickets.php?c={e["c"]}"><span>{html.escape(e["nombre"])}</span></a>'
               for e in datos.get("eventos", [])]
    return _pagina("Museos y monumentos", '<h1 class="seccion">Museos y monumentos</h1>'
                   '<p class="subtitulo">Venta de entradas</p>'
                   f'<div class="rejilla">{"".join(tarjetas)}</div>'
                   '<h2 class="seccion">Eventos de prueba</h2>'
                   '<p class="aviso-clon">Inventados para probar las entradas de pago: no existen en la web real.</p>'
                   f'<div class="rejilla">{"".join(eventos)}</div>'
                   '<section class="tienda"><h2>NUESTRA TIENDA</h2><p>ACCEDA A VER NUESTROS PRODUCTOS</p></section>')


def pagina_no_disponible(datos: dict, pagina: str, c: int) -> str:
    nombres = [m["nombre"] for m in datos["museos"] if m["pagina"] == pagina and m["c"] == c]
    titulo = " / ".join(nombres) or "Página no encontrada"
    return _pagina(titulo, f'<h1 class="seccion">{html.escape(titulo)}</h1>'
                   '<p class="aviso-clon">Este museo no vende entradas en línea: la entrada se saca en la taquilla '
                   'del propio museo.</p><p><a href="index.php">Volver al listado</a></p>')


def pagina_compra(museo: dict) -> str:
    cuerpo = (CARPETA / "compra.html").read_text(encoding="utf-8")
    titulo = museo.get("nombre", "Museo de la Semana Santa Marinera - Salvador Caurín")
    return _pagina(titulo, cuerpo).replace(
        "{{datos}}", json.dumps(museo, ensure_ascii=False).replace("</", "<\\/"))


def pagina_pasarela(compra: Compra, plantilla: str = "pasarela.html", titulo: str = "Pasarela de pago") -> str:
    cuerpo = (CARPETA / plantilla).read_text(encoding="utf-8")
    return _pagina(titulo, cuerpo.replace("{{localizador}}", compra.localizador).replace(
        "{{importe}}", f"{compra.importe:.2f}"))


# --- Servidor HTTP ------------------------------------------------------------------------------

def crear_servidor(puerto: int = 8765, *, host: str = "127.0.0.1", reloj: Callable[[], datetime] = datetime.now,
                   precio: float | None = None) -> ThreadingHTTPServer:
    datos = cargar_datos()
    numeros = itertools.count(1)
    comunes = {k: datos["semana_santa"][k] for k in ("tipos_documento", "tipos_via", "paises")}
    taquillas = {datos["semana_santa"]["c"]: Taquilla(datos["semana_santa"], reloj, precio, numeros)}
    # Los demás museos con venta en línea: la misma compra que la Semana Santa (gratis, individual o grupo),
    # con su nombre. En la web real cada uno tiene la suya; así PuenteVoz puede probarlos todos.
    paginas: dict[int, list[str]] = {}
    for m in datos["museos"]:
        if m["pagina"] == "tickets" and m["c"] not in taquillas:
            paginas.setdefault(m["c"], []).append(m["nombre"])
    for c, nombres in paginas.items():
        nombre = " / ".join(nombres)  # c=16: Almudín y Museo de la Mar comparten página en la web real
        museo = {**datos["semana_santa"], "c": c, "nombre": nombre, "nombre_entrada": nombre,
                 "cabecera_tipos": f"***TipoEntrada{c}***", "direccion": [nombre, "València"],
                 "aviso": "Compra de prueba del clon: copia la del Museo de la Semana Santa Marinera."}
        taquillas[c] = Taquilla(museo, reloj, precio, numeros)
    for evento in datos.get("eventos", []):
        taquillas[evento["c"]] = Taquilla({**comunes, **evento}, reloj, None, numeros)

    def buscar_compra(localizador: str) -> tuple[Compra, Taquilla] | tuple[None, None]:
        for t in taquillas.values():
            if localizador in t.compras:
                return t.compras[localizador], t
        return None, None

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *args):  # sin registro: las peticiones llevan datos personales
            pass

        def _responder(self, estado: int, cuerpo: bytes, tipo: str, cabeceras: dict | None = None):
            self.send_response(estado)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (cabeceras or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)

        def _html(self, texto: str, estado: int = 200):
            self._responder(estado, texto.encode("utf-8"), "text/html; charset=utf-8")

        def _json(self, objeto, estado: int = 200):
            self._responder(estado, json.dumps(objeto, ensure_ascii=False).encode("utf-8"),
                            "application/json; charset=utf-8")

        def do_GET(self):
            url = urlparse(self.path)
            ruta = re.sub(r"/+", "/", url.path)
            consulta = parse_qs(url.query)
            c = int(consulta.get("c", ["-1"])[0]) if consulta.get("c", [""])[0].lstrip("-").isdigit() else -1
            if ruta in ("/", "/apps/tickets/", "/apps/tickets/index.php"):
                return self._html(pagina_listado(datos))
            if ruta == "/apps/tickets/tickets.php" and c in taquillas:
                return self._html(pagina_compra(taquillas[c].museo))
            if ruta in ("/apps/tickets/tickets.php", "/apps/tickets/static.php"):
                return self._html(pagina_no_disponible(datos, ruta.rsplit("/", 1)[1][:-4], c))
            if ruta in ("/apps/tickets/estilo.css", "/apps/tickets/compra.js"):
                archivo = CARPETA / ruta.rsplit("/", 1)[1]
                tipo = "text/css" if ruta.endswith(".css") else "text/javascript"
                return self._responder(200, archivo.read_bytes(), f"{tipo}; charset=utf-8")
            if ruta == "/apps/tickets/api/franjas.php":
                try:
                    dia = datetime.strptime(consulta.get("fecha", [""])[0], "%d/%m/%Y").date()
                except ValueError:
                    return self._json({"error": "La fecha no es válida."}, 400)
                taquilla = taquillas.get(c if c >= 0 else datos["semana_santa"]["c"])
                if taquilla is None:
                    return self._json({"error": "No encontrado"}, 404)
                return self._json({"franjas": taquilla.franjas(dia, consulta.get("token", [None])[0])})
            m = re.fullmatch(r"/apps/tickets/pago/(SIM\d{9})", ruta)
            compra, taquilla = buscar_compra(m[1]) if m else (None, None)
            if compra and compra.importe:
                if compra.pagada:
                    return self._html(pagina_pasarela(compra, "pagado.html", "Pago completado"))
                return self._html(pagina_pasarela(compra))
            m = re.fullmatch(r"/apps/tickets/(?:imprimir|descargar)/(SIM\d{9})\.pdf", ruta)
            compra, taquilla = buscar_compra(m[1]) if m else (None, None)
            # Con importe, el justificante solo sale tras el pago simulado (que hace la persona).
            if compra and (not compra.importe or compra.pagada):
                cuerpo = pdf_version_para_imprimir(compra, taquilla.museo)
                modo = "attachment" if "/descargar/" in ruta else "inline"
                disposicion = f"{modo}; filename=\"Version para imprimir.pdf\"; filename*=UTF-8''{quote(NOMBRE_PDF)}"
                return self._responder(200, cuerpo, "application/pdf", {"Content-Disposition": disposicion})
            self._html("<h1>No encontrado</h1>", 404)

        def do_POST(self):
            ruta = re.sub(r"/+", "/", urlparse(self.path).path)
            # Pago simulado: el formulario de la pasarela no envía la tarjeta, solo la orden de pagar.
            if m := re.fullmatch(r"/apps/tickets/pago/(SIM\d{9})/pagar", ruta):
                compra, _ = buscar_compra(m[1])
                if not compra or not compra.importe:
                    return self._html("<h1>No encontrado</h1>", 404)
                compra.pagada = True
                return self._html(pagina_pasarela(compra, "pagado.html", "Pago completado"))
            if ruta not in ("/apps/tickets/api/comprar.php", "/apps/tickets/api/prerreserva.php"):
                return self._json({"error": "No encontrado"}, 404)
            try:
                largo = min(int(self.headers.get("Content-Length", "0")), 20_000)
                pedido = json.loads(self.rfile.read(largo) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._json({"error": "Petición no válida."}, 400)
            pedido = pedido if isinstance(pedido, dict) else {}
            taquilla = taquillas.get(pedido.get("c", datos["semana_santa"]["c"]))
            if taquilla is None:
                return self._json({"error": "No encontrado"}, 404)
            if ruta.endswith("/prerreserva.php"):
                try:
                    dia = datetime.strptime(str(pedido.get("fecha", "")), "%d/%m/%Y").date()
                    total = int(pedido.get("total", 0))
                except (TypeError, ValueError):
                    return self._json({"ok": 0}, 400)
                return self._json({"ok": int(taquilla.prerreservar(str(pedido.get("token") or ""), dia,
                                                                   str(pedido.get("hora", "")), total))})
            compra, error = taquilla.comprar(pedido)
            if error:
                return self._json({"error": error}, 422)
            if compra.importe:
                return self._json({"localizador": compra.localizador, "pago": f"pago/{compra.localizador}"})
            self._json({"localizador": compra.localizador,
                        "pdf": f"imprimir/{compra.localizador}.pdf",
                        "descarga": f"descargar/{compra.localizador}.pdf"})

    servidor = ThreadingHTTPServer((host, puerto), Manejador)
    servidor.taquilla = taquillas[datos["semana_santa"]["c"]]  # la del Museo de la Semana Santa Marinera
    servidor.taquillas = taquillas
    return servidor
