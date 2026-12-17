"""Traduce las etiquetas de un formulario verificado al borrador de PuenteVoz."""

from __future__ import annotations

from dataclasses import dataclass
import re

from geografia_valencia import clave

from .datos import CAMPOS_SOLICITUD

ALIASES = {
    "nombre completo": "nombre_completo", "nombre y apellidos": "nombre_completo", "nom i cognoms": "nombre_completo",
    "nombre": "nombre", "nom": "nombre", "apellidos": "apellidos", "cognoms": "apellidos",
    "primer apellido": "primer_apellido", "primer cognom": "primer_apellido",
    "segundo apellido": "segundo_apellido", "segon cognom": "segundo_apellido",
    "dni": "dni", "nif": "dni", "nie": "documento", "dni nie": "documento", "nif nie": "documento", "nif nie cif": "documento",
    "num documento": "documento", "num de documento": "documento", "numero documento": "documento",
    "numero de documento": "documento", "no documento": "documento", "no de documento": "documento",
    "telefono": "telefono", "telefon": "telefono", "telefono de contacto": "telefono",
    "telefono movil": "telefono", "movil": "telefono", "mobil": "telefono",
    "codigo postal": "codigo_postal", "codi postal": "codigo_postal", "cod postal": "codigo_postal",
    "c p": "codigo_postal", "cp": "codigo_postal", "email": "email", "e mail": "email",
    "correo electronico": "email", "correu electronic": "email", "correo de contacto": "email",
    "edad": "edad", "fecha de nacimiento": "fecha_nacimiento", "data de naixement": "fecha_nacimiento",
    "direccion": "direccion", "domicilio": "direccion", "direccion postal": "direccion",
    "calle": "direccion_via", "via": "direccion_via", "nombre de la via": "direccion_via",
    "nombre de via": "direccion_via", "carrer": "direccion_via", "nom de la via": "direccion_via",
    "numero de la via": "numero_via", "numero de via": "numero_via", "numero de calle": "numero_via",
    "numero del portal": "numero_via", "numero de portal": "numero_via",
    "localidad": "localidad", "municipio de residencia": "localidad", "municipio": "localidad",
    "provincia": "provincia", "numero de plazas": "numero_plazas", "plazas solicitadas": "numero_plazas",
    "medio de contacto": "preferencia_contacto", "preferencia de contacto": "preferencia_contacto",
}
ROTULOS_NUMERO = {"numero", "num", "n", "n o"}
MARCA = re.compile(r"\s*\(\s*(?:\*|obligatori[oa]|requerid[oa]|required)\s*\)\s*$|"
                   r"\s*[:–-]?\s*(?:campo )?(?:obligatori[oa]|requerid[oa]|required)\s*$", re.I)
MARCA_OPCIONAL = re.compile(r"\s*\(?\s*(?:opcional|no (?:obligatori[oa]|requerid[oa]))\s*\)?\s*$", re.I)
NO_DICTABLE = re.compile(r"\b(?:contrasena|captcha|iban|pin|tarjeta|cuenta bancaria|cvv2?|cvc2?|caducidad|"
                         r"codigo de seguridad|titular de la tarjeta|"
                         r"diagnostico|medicacion|firma|firmar|consentimiento|acepto|he leido|declaro|autorizo|"
                         r"politica de privacidad|condiciones legales)\b")
TIPOS_DICTABLES = {"text", "email", "tel", "number", "date", "textarea", "select"}
CODIGOS = tuple(c[0] for c in CAMPOS_SOLICITUD)


@dataclass(frozen=True)
class CampoPortal:
    etiqueta: str
    tipo: str
    obligatorio: bool

    @classmethod
    def leer(cls, campo: str | tuple[str, str]) -> CampoPortal:
        etiqueta, tipo = (campo, "") if isinstance(campo, str) else campo
        etiqueta = " ".join(etiqueta.split())
        sin_asteriscos = etiqueta.strip("* :")
        sin_opcional = MARCA_OPCIONAL.sub("", sin_asteriscos)
        nombre = MARCA.sub("", sin_opcional)
        obligatorio = etiqueta.startswith("*") or etiqueta.endswith("*") or nombre != sin_opcional
        return cls(nombre.strip(), tipo, obligatorio)

    @property
    def rotulo(self) -> str:
        return self.etiqueta + ("*" if self.obligatorio else "")

    @property
    def admite_dictado(self) -> bool:
        return self.tipo not in {"checkbox", "radio", "file"} and not NO_DICTABLE.search(clave(self.etiqueta))

    @property
    def codigo(self) -> str | None:
        if not self.admite_dictado:
            return None
        return ALIASES.get(clave(self.etiqueta)) or {"email": "email", "tel": "telefono"}.get(self.tipo)


def codigos_formulario(campos: list[CampoPortal]) -> dict[str, str | None]:
    codigos = {campo.rotulo: campo.codigo for campo in campos}
    valores = set(codigos.values())
    if "numero_via" not in valores and valores & {"direccion", "direccion_via"}:
        for campo in campos:
            if campo.admite_dictado and clave(campo.etiqueta) in ROTULOS_NUMERO:
                codigos[campo.rotulo] = "numero_via"
    if "direccion_via" not in valores and "numero_via" in codigos.values():
        return {rotulo: "direccion_via" if codigo == "direccion" else codigo for rotulo, codigo in codigos.items()}
    return codigos
