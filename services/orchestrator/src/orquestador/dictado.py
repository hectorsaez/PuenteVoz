"""Reglas de dictado y respaldo para el campo personal esperado por el diálogo."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import date

from extractor import (INTENCIONES_DATOS, NUMEROS, Extractor, Resultado, _digitos, _quitar_prefijo,
                       aclaracion, documento_dictado)
from geografia_valencia import clave, normalizar
from nuextract3 import CAMPOS

from .datos import AUTORIZO, BORRAR_DATOS, ES_CORRECTO, NO_CORRECTO, OMITIR

logger = logging.getLogger(__name__)
CONTROLES = AUTORIZO | ES_CORRECTO | NO_CORRECTO | OMITIR | BORRAR_DATOS | {
    "gracias", "repite por favor", "hola", "buenos dias", "buenas tardes", "buenas noches",
}
ABSTENCION = re.compile(
    r"\b(?:no uses?|no (?:lo|la) (?:uses?|pongas?|anotes?)|"
    r"no quiero (?:que (?:lo|la) (?:uses|pongas|anotes)|(?:dar|dictar)(?:lo|la)?)|"
    r"me faltan? (?:una parte|un trozo|cifras|digitos)|prefiero (?:saltarlo|omitirlo|dejarlo)|"
    r"(?:era|es) (?:solo |unicamente )?(?:un ejemplo|de prueba)|estoy entre|dudo entre|"
    r"puede ser.* o |no lo recuerdo|deja (?:la casilla|el campo) (?:vacia|vacio|en blanco)|"
    r"se me ha cortado|el suyo|la suya)\b"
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

    def extraer(self, texto: str, intencion: str, *, campo_esperado: str | None = None,
                contexto: str = "", confianza: float | None = None,
                fecha_referencia: date | None = None) -> Resultado:
        opciones = dict(campo_esperado=campo_esperado, contexto=contexto, confianza=confianza,
                        fecha_referencia=fecha_referencia)
        r = self.reglas.extraer(texto, intencion, **opciones)
        if campo_esperado not in CAMPOS or intencion not in INTENCIONES_DATOS:
            return r
        if r.estado != "extraido" and r.motivos not in {("valor_no_validado",), ("valor_ambiguo",)}:
            return r
        literal = clave(texto)
        if literal in CONTROLES or ABSTENCION.search(literal):
            return aclaracion("abstencion_dictado")

        dictado = _limpiar_dictado(texto)
        rotulos = {ROTULOS[m[1]] for m in ROTULO.finditer(normalizar(dictado))}
        compatibles = {"dni", "documento"} if campo_esperado in {"dni", "documento"} else {campo_esperado}
        if rotulos and not (rotulos & compatibles):
            return aclaracion("otro_campo_dictado")
        if ALTERNATIVA_NUMERICA.search(dictado):
            return aclaracion("valor_ambiguo")
        if rotulos - compatibles:
            r = aclaracion("varios_campos_dictados")
        else:
            if r.estado == "extraido":
                return r
            if campo_esperado != "email":
                dictado = _normalizar_bloques(dictado)
            if dictado != texto:
                r = self.reglas.extraer(dictado, intencion, **opciones)
                if r.estado == "extraido":
                    return r
            if r.motivos != ("valor_no_validado",):
                return r
            # Un dictado literal rechazado requiere otro intento, no completar cifras o letras.
            sin_rotulo = _quitar_prefijo(normalizar(dictado))
            if campo_esperado != "email" and (_digitos(sin_rotulo) is not None or (
                    campo_esperado in {"dni", "documento"} and documento_dictado(sin_rotulo))):
                return r
        if self.respaldo is None:
            return r
        if campo_esperado == "email":
            if "@" not in texto and not re.search(r"\b(?:a\s?r+o[bv]a|punto)\b", literal):
                return r
        elif not any(p.isdecimal() or p in PALABRAS_NUMERICAS or p.startswith("veinti")
                     for p in re.findall(r"\d+|[a-z]+", literal)):
            return r
        try:
            bruto = self.respaldo(texto, campo_esperado)
        except Exception as error:
            logger.warning("Falló el respaldo NuExtract3 (%s).", type(error).__name__)
            return r
        if not isinstance(bruto, str):
            return r
        try:
            pares = json.loads(bruto, object_pairs_hook=tuple)
        except ValueError:
            return r
        if not isinstance(pares, tuple) or len(pares) != 1:
            return r
        clave_salida, valor = pares[0]
        if clave_salida != campo_esperado or not isinstance(valor, str):
            return r
        if campo_esperado in {"dni", "documento"}:
            formato = r"[0-9]{8}[A-Z]" if campo_esperado == "dni" else r"(?:[0-9]{8}|[XYZ][0-9]{7})[A-Z]"
            if not re.fullmatch(formato, valor):
                return r
        validado = self.reglas.extraer(valor, intencion, **opciones)
        if validado.datos.get(campo_esperado) != valor:
            return r
        return validado
