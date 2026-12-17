"""Reglas de dictado y respaldo para el campo personal esperado por el diálogo."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import date

from extractor import (DATOS_ADMITIDOS, EXPRESION_EXCLUIDA, INCIERTO, INTENCIONES_DATOS, NUMEROS,
                       Extractor, Resultado, _digitos, _quitar_prefijo,
                       aclaracion, documento_dictado)
from geografia_valencia import clave, normalizar

from .datos import AUTORIZO, BORRAR_DATOS, ES_CORRECTO, NO_CORRECTO, OFERTA_NO, OMITIR
from .procedencia import cifras_dichas, sale_de_lo_dicho

logger = logging.getLogger(__name__)
CONTROLES = AUTORIZO | ES_CORRECTO | NO_CORRECTO | OFERTA_NO | OMITIR | BORRAR_DATOS | {
    "gracias", "repite por favor", "hola", "buenos dias", "buenas tardes", "buenas noches",
}
ABSTENCION = re.compile(
    r"\b(?:no uses?|no (?:lo|la) (?:uses?|pongas?|anotes?)|"
    r"no quiero (?:que (?:lo|la) (?:uses|pongas|anotes)|(?:dar|dictar)(?:lo|la)?)|"
    r"me faltan? (?:una parte|un trozo|cifras|digitos)|prefiero (?:saltarlo|omitirlo|dejarlo)|"
    r"(?:era|es) (?:solo |unicamente )?(?:un ejemplo|de prueba)|estoy entre|dudo entre|"
    r"puede ser.* o |no lo recuerdo|deja (?:la casilla|el campo) (?:vacia|vacio|en blanco)|"
    r"se me ha cortado|el suyo|la suya|(?:el|la) de mi (?:hij[oa]|niet[oa]|pareja|herman[oa])|"
    r"no es mi[oa]|el ejemplo que salia|ya no lo uso|aun falta el resto|lo compruebo luego)\b"
)
ALTERNATIVA_NUMERICA = re.compile(r"\d\s*[a-z]?\s+o\s+[a-z]?\s*\d", re.IGNORECASE)
CORRECCION = re.compile(
    r"\b(?:me corrijo|me rectifico|me he equivocado|(?:perd[oó]n\s+)?me equivoqu[eé]|mejor dicho)\b[\s,.:;]*"
    r"(?:(?:tiene que ser|(?:el|la) (?:correct[oa]|nuev[oa]|buen[oa]) es|es)\s+)?", re.IGNORECASE,
)
INTRODUCCION = re.compile(
    r"^(?:(?:para (?:el formulario|la ficha)\s*[,.:]?\s*)?"
    r"(?:el dato que quiero poner es|(?:puedes |me puedes )?(?:anotar|apuntar|poner)|"
    r"en esa casilla pon|aqu[ií] lo tienes|(?:anota|apunta|pon)))[\s,.:]+", re.IGNORECASE,
)
ROTULOS = {
    "numero de telefono": "telefono", "telefono": "telefono", "movil": "telefono",
    "dni": "dni", "nie": "documento", "numero de documento": "documento", "documento": "documento",
    "codigo postal": "codigo_postal", "correo electronico": "email", "correo": "email", "email": "email",
    "nombre completo": "nombre", "nombre": "nombre", "apellidos": "apellidos", "direccion": "direccion",
    "fecha de nacimiento": "fecha_nacimiento", "edad": "edad",
    "primer apellido": "primer_apellido", "segundo apellido": "segundo_apellido", "localidad": "localidad",
    "provincia": "provincia", "numero de plazas": "numero_plazas", "preferencia de contacto": "preferencia_contacto",
}
ROTULO = re.compile(r"\b(?:mi|mis) (" + "|".join(ROTULOS) + r")\b")
UNIDADES = tuple(NUMEROS)
HASTA_VEINTE = "diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve".split()
DECENAS = "cero diez veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
CENTENAS = "cero ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()


def _cardinal(numero: int) -> str:
    if numero < 10:
        return UNIDADES[numero]
    if numero < 20:
        return HASTA_VEINTE[numero - 10]
    if numero < 100:
        decena, unidad = divmod(numero, 10)
        if not unidad:
            return DECENAS[decena]
        return ("veinti" if decena == 2 else DECENAS[decena] + " y ") + UNIDADES[unidad]
    if numero == 100:
        return "cien"
    centena, resto = divmod(numero, 100)
    return CENTENAS[centena] + (" " + _cardinal(resto) if resto else "")


BLOQUES = {_cardinal(n): str(n) for n in range(10, 1000)}
PALABRAS_NUMERICAS = NUMEROS.keys() | set(HASTA_VEINTE + DECENAS + CENTENAS) | {"cien"}
CAMPOS_NUMERICOS = {"telefono", "dni", "documento", "codigo_postal", "edad", "numero_plazas", "fecha_nacimiento"}


def _valor_json(bruto: str | None, campo: str) -> str | None:
    if not isinstance(bruto, str):
        return None
    try:
        pares = json.loads(bruto, object_pairs_hook=tuple)
    except ValueError:
        return None
    if not isinstance(pares, tuple) or len(pares) != 1:
        return None
    clave_salida, valor = pares[0]
    return valor if clave_salida == campo and isinstance(valor, str) else None


def _limpiar_dictado(texto: str) -> str:
    limpio = texto.strip(" \t\r\n.¡!¿?")
    cortes = tuple(CORRECCION.finditer(limpio))
    if len(cortes) == 1:
        limpio = limpio[cortes[0].end():]
    limpio = INTRODUCCION.sub("", limpio, count=1)
    return re.sub(r"(?:,\s*|\s+)(?:por favor|gracias)$", "", limpio, flags=re.I).strip(" ,;:.")


def _normalizar_bloques(texto: str) -> str:
    partes = re.split(r"[,;]", _quitar_prefijo(normalizar(texto)))
    if len(partes) == 1:
        return texto
    return " ".join(BLOQUES.get(clave(parte), parte.strip()) for parte in partes)


class ExtractorDictado:
    """Compone el extractor actual con las reglas de dictado y un modelo opcional."""

    def __init__(self, respaldo: Callable[[str, str], str | None] | None = None):
        self.reglas = Extractor()
        self.respaldo = respaldo

    def clasificar_campos(self, etiquetas: list[str], codigos: tuple[str, ...]) -> dict[str, str]:
        clasificar = getattr(self.respaldo, "clasificar_campos", None)
        if not clasificar or not etiquetas:
            return {}
        try:
            return clasificar(etiquetas, codigos)
        except Exception as error:
            logger.warning("Falló el respaldo del dictado (%s).", type(error).__name__)
            return {}

    def extraer_campo_formulario(self, texto: str, etiqueta: str, tipo: str) -> str | None:
        literal = clave(texto)
        if (not literal or literal in CONTROLES or ABSTENCION.search(literal) or INCIERTO.search(literal)
                or EXPRESION_EXCLUIDA.search(literal) or re.search(r"\b(?:cancelar|saltar|omitir|o bien)\b", literal)):
            return None
        limpio = _limpiar_dictado(texto)
        if any(m[1] not in clave(etiqueta) for m in ROTULO.finditer(clave(limpio))):
            return None
        if _valor_control(limpio, tipo):
            return limpio
        inferir = getattr(self.respaldo, "extraer_campo", None)
        if not inferir:
            return None
        try:
            valor = _valor_json(inferir(texto, etiqueta, tipo), "valor")
        except Exception as error:
            logger.warning("Falló el respaldo del dictado (%s).", type(error).__name__)
            return None
        if not valor or not _valor_control(valor, tipo):
            return None
        # Un número del modelo debe tener las mismas cifras que lo dicho (procedencia.py).
        if tipo == "number" and re.sub(r"\D", "", valor) != cifras_dichas(limpio):
            return None
        return valor

    def extraer(self, texto: str, intencion: str, *, campo_esperado: str | None = None,
                contexto: str = "", confianza: float | None = None,
                fecha_referencia: date | None = None) -> Resultado:
        opciones = dict(campo_esperado=campo_esperado, contexto=contexto, confianza=confianza,
                        fecha_referencia=fecha_referencia)
        r = self.reglas.extraer(texto, intencion, **opciones)
        if campo_esperado not in DATOS_ADMITIDOS or intencion not in INTENCIONES_DATOS:
            return r
        if r.estado != "extraido" and r.motivos[:1] not in {("valor_no_validado",), ("valor_ambiguo",)}:
            return r
        literal = clave(texto)
        if literal in CONTROLES or ABSTENCION.search(literal):
            return aclaracion("abstencion_dictado")

        dictado = _limpiar_dictado(texto)
        rotulos = {ROTULOS[m[1]] for m in ROTULO.finditer(normalizar(dictado))}
        compatibles = {campo_esperado}
        if campo_esperado == "direccion_via":
            compatibles.add("direccion")
        if campo_esperado in {"dni", "documento"}:
            compatibles.update({"dni", "documento"})
        if campo_esperado == "nombre_completo":
            compatibles.update({"nombre", "apellidos"})
        if campo_esperado in {"primer_apellido", "segundo_apellido"}:
            compatibles.add("apellidos")
        if rotulos and not (rotulos & compatibles):
            return aclaracion("otro_campo_dictado")
        if ALTERNATIVA_NUMERICA.search(dictado):
            return aclaracion("valor_ambiguo")
        if rotulos - compatibles:
            r = aclaracion("varios_campos_dictados")
        else:
            if r.estado == "extraido":
                return r
            if campo_esperado in CAMPOS_NUMERICOS:
                dictado = _normalizar_bloques(dictado)
            if dictado != texto:
                r = self.reglas.extraer(dictado, intencion, **opciones)
                if r.estado == "extraido":
                    return r
            if r.motivos[:1] != ("valor_no_validado",):
                return r
            # Un dictado literal rechazado requiere otro intento, no completar cifras o letras.
            sin_rotulo = _quitar_prefijo(normalizar(dictado))
            if campo_esperado in {"telefono", "codigo_postal", "dni", "documento"} and (_digitos(sin_rotulo) is not None or (
                    campo_esperado in {"dni", "documento"} and documento_dictado(sin_rotulo))):
                return r
        if self.respaldo is None:
            return r
        if campo_esperado in {"direccion_via", "numero_via"}:
            return r
        if campo_esperado == "email":
            if "@" not in texto and not re.search(r"\b(?:a\s?r+o[bv]a|punto)\b", literal):
                return r
        elif campo_esperado in CAMPOS_NUMERICOS and not any(
                p.isdecimal() or p in PALABRAS_NUMERICAS or p.startswith("veinti")
                for p in re.findall(r"\d+|[a-z]+", literal)):
            return r
        try:
            valor = _valor_json(self.respaldo(texto, campo_esperado), campo_esperado)
        except Exception as error:
            logger.warning("Falló el respaldo del dictado (%s).", type(error).__name__)
            return r
        if valor is None:
            return r
        # El modelo no completa ni cambia cifras o letras: cada una tiene que estar en lo dicho.
        if not sale_de_lo_dicho(valor, dictado, campo_esperado):
            logger.info("Respaldo del dictado descartado: el valor no sale de lo dicho (%s).", campo_esperado)
            return r
        if campo_esperado in {"dni", "documento"}:
            formato = r"[0-9]{8}[A-Z]" if campo_esperado == "dni" else r"(?:[0-9]{8}|[XYZ][0-9]{7})[A-Z]"
            if not re.fullmatch(formato, valor):
                return r
        validado = self.reglas.extraer(valor, intencion, **opciones)
        if validado.estado != "extraido" or str(validado.datos.get(campo_esperado)) != valor:
            return r
        return validado


def _valor_control(valor: str, tipo: str) -> bool:
    literal = clave(valor)
    if (not literal or len(valor) > 160 or literal in CONTROLES or INCIERTO.search(literal)
            or ABSTENCION.search(literal) or EXPRESION_EXCLUIDA.search(literal)):
        return False
    if tipo == "number":
        return bool(re.fullmatch(r"-?\d+(?:[.,]\d+)?", valor))
    if tipo == "date":
        try:
            return date.fromisoformat(valor).isoformat() == valor
        except ValueError:
            return False
    return (tipo in {"text", "textarea", "select"} and "?" not in valor and "\n" not in valor
            and not re.search(r"\b(?:quiero|puedes|necesito|prefiero no|cancelar|o)\b", literal))
