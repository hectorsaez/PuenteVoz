"""¿Sale de lo dicho el valor que propone el modelo? Control de cifras y letras para el respaldo del dictado.

El modelo (Qwen + LoRA) solo actúa cuando las reglas no han podido leer el dato. Puede acertar con
formas de decirlo difíciles («el seiscientos doce, treinta y cuatro…»), pero también puede completar,
quitar o cambiar cifras y letras: con «maria punto garcia, Arrobajemail.com» devolvió
«maria.garci@arrobajmail.com». Este módulo no corrige nada: solo deja pasar un valor si cada cifra y
cada letra se pueden señalar en lo que la persona dijo. Si no, el diálogo vuelve a preguntar.
"""

from __future__ import annotations

import re
from functools import lru_cache

import dictado as reglas
from dictado import normalizar

CAMPOS_CIFRAS = {"telefono", "codigo_postal", "edad", "numero_plazas"}
CAMPOS_DOCUMENTO = {"dni", "documento"}
CAMPOS_PALABRAS = {"email", "nombre", "apellidos", "primer_apellido", "segundo_apellido", "nombre_completo",
                   "localidad", "provincia"}
CAMPOS_CONTROLADOS = CAMPOS_CIFRAS | CAMPOS_DOCUMENTO | CAMPOS_PALABRAS

# Letras dichas por su nombre de dos palabras, antes de partir el texto en fichas.
LETRAS_COMPUESTAS = ((r"\bi griega\b", " ye "), (r"\buve doble\b", " uvedoble "), (r"\bdoble uve\b", " uvedoble "))
NOMBRES_LETRA = reglas.NOMBRES_LETRA | {"uvedoble": "w"}
# Letras que también son palabras («y», «e», «o», «a», «u»): solo cuentan al final o tras «letra».
LETRAS_AMBIGUAS = {"a", "e", "i", "o", "u", "y"}
PREFIJOS_TELEFONO = ("34", "0034")
ARTICULOS_UNO = {"un", "una"}
# «.com» tal como lo escribe Whisper (las reglas lo corrigen igual en dictado._corregir_dominio).
COM_OIDO = {"com", "con", "cm", "co", "comm", "cmo", "om", "vom", "xom"}


def _fichas(texto: str) -> list[str]:
    """Texto en minúsculas sin tildes, partido en palabras y números.

    «Arroba» pegada a otra palabra se separa («Arrobajemail» → «arroba jemail») y los dominios mal
    oídos que ya conocen las reglas se escriben bien («jemail» → «gmail»).
    """
    texto = normalizar(texto)
    texto = re.sub(r"arroba", " arroba ", texto)
    for patron, sustituto in LETRAS_COMPUESTAS:
        texto = re.sub(patron, sustituto, texto)
    for patron, dominio in reglas.DOMINIOS_DICTADOS:
        texto = re.sub(patron, f" {dominio} ", texto)
    return re.findall(r"[a-zñ]+|\d+", texto)


def _numero(fichas: list[str], i: int) -> tuple[str | None, int]:
    """Un número dicho desde la ficha i, con «mil» («cuarenta y seis mil uno» → «46001»)."""
    if fichas[i].isdigit():
        return fichas[i], i + 1
    if fichas[i] in ARTICULOS_UNO and fichas[i + 1:i + 2] != ["mil"]:
        return None, i  # «un momento», «una cosa»: no es la cifra 1
    if fichas[i] == "mil":
        miles, j = 1, i + 1
    else:
        cifras, j = reglas.numero_en_cifras(fichas, i)
        if cifras is None:
            return None, i
        if fichas[j:j + 1] != ["mil"]:
            return cifras, j
        miles, j = int(cifras), j + 1
    resto = 0
    if j < len(fichas) and not fichas[j].isdigit():
        cifras, k = reglas.numero_en_cifras(fichas, j)
        if cifras is not None:
            resto, j = int(cifras), k
    return str(miles * 1000 + resto), j


def cifras_dichas(texto: str) -> str:
    """Todas las cifras de lo dicho, en orden; las palabras que no son números no cuentan."""
    fichas, salida, i = _fichas(texto), [], 0
    while i < len(fichas):
        cifras, j = _numero(fichas, i)
        if cifras is None:
            i += 1
        else:
            salida.append(cifras)
            i = j
    return "".join(salida)


def _letras_dichas(fichas: list[str]) -> list[str]:
    """Letras sueltas o por su nombre («zeta», «equis»). Las que también son palabras, solo al final o
    tras «letra»."""
    letras = []
    for i, f in enumerate(fichas):
        letra = NOMBRES_LETRA.get(f) if len(f) > 1 else f if f.isalpha() else None
        if letra is None:
            continue
        if f in LETRAS_AMBIGUAS and not (i == len(fichas) - 1 or fichas[i - 1:i] == ["letra"]):
            continue
        letras.append(letra)
    return letras


def _cifras_coinciden(valor: str, texto: str, campo: str) -> bool:
    dichas = cifras_dichas(texto)
    if campo == "telefono":
        return dichas in {valor, *(prefijo + valor for prefijo in PREFIJOS_TELEFONO)}
    return dichas == valor


def _documento_dicho(valor: str, texto: str) -> bool:
    m = re.fullmatch(r"([XYZ]?)([0-9]{7,8})([A-Z])", valor.upper())
    if not m or cifras_dichas(texto) != m[2]:
        return False
    letras = _letras_dichas(_fichas(texto))
    esperadas = [letra.lower() for letra in (m[1], m[3]) if letra]
    return letras[-len(esperadas):] == esperadas


def _unidades(fichas: list[str]) -> list[list[tuple[str, int]]]:
    """Desde cada ficha, lo que puede aportar al valor y dónde sigue: la palabra, su letra o su número."""
    unidades = []
    for i, f in enumerate(fichas):
        opciones = {(f, i + 1)}
        if f in NOMBRES_LETRA:
            opciones.add((NOMBRES_LETRA[f], i + 1))
        cifras, j = _numero(fichas, i)
        if cifras is not None:
            opciones.add((cifras, j))
            opciones.update((reglas.cifras_habladas(" ".join(fichas[i:k])) or "", k) for k in range(i + 1, j))
        unidades.append(sorted(o for o in opciones if o[0]))
    return unidades


def _trozo_dicho(trozo: str, unidades: list[list[tuple[str, int]]]) -> bool:
    """¿Se forma el trozo con palabras enteras seguidas de lo dicho? «mariagarcia» sí; «garci», no."""
    @lru_cache(maxsize=None)
    def desde(resto: str, i: int) -> bool:
        if not resto:
            return True
        return i < len(unidades) and any(resto.startswith(u) and desde(resto[len(u):], j) for u, j in unidades[i])

    return any(desde(trozo, i) for i in range(len(unidades)))


def _palabras_dichas(valor: str, texto: str, campo: str) -> bool:
    fichas = _fichas(texto)
    unidades = _unidades(fichas)
    trozos = [t for t in re.split(r"[\s@._+'’-]+", normalizar(valor)) if t]
    if campo == "email" and "@" in valor:
        dominio = normalizar(valor.rpartition("@")[2]).split(".")
        # Las reglas completan «.com» en los proveedores conocidos si no se dice otra terminación.
        if len(dominio) == 2 and dominio[0] in reglas.DOMINIOS_COM and dominio[1] == "com" and dominio[0] in fichas:
            detras = fichas[len(fichas) - fichas[::-1].index(dominio[0]):]
            terminacion = detras[detras.index("punto") + 1:][:1] if "punto" in detras else []
            if not terminacion or terminacion[0] in COM_OIDO:
                trozos = trozos[:-1]
    return bool(trozos) and all(_trozo_dicho(t, unidades) for t in trozos)


def sale_de_lo_dicho(valor: str, texto: str, campo: str) -> bool:
    """True si cada cifra y cada letra del valor se puede señalar en lo que la persona dijo."""
    if campo in CAMPOS_CIFRAS:
        return valor.isdigit() and _cifras_coinciden(valor, texto, campo)
    if campo in CAMPOS_DOCUMENTO:
        return _documento_dicho(valor, texto)
    if campo in CAMPOS_PALABRAS:
        return _palabras_dichas(valor, texto, campo)
    return True
