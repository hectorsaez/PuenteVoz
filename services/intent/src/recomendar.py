"""Primera versión del recomendador basado en contenido de PuenteVoz."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import numpy as np
from extractor import ALIAS_CENTROS, clave
from geografia_valencia import CIUDADES, DISTRITOS_POR_BARRIO, barrio_oficial, distrito_oficial


MODELO_E5 = "intfloat/multilingual-e5-small"
DOMINIOS_PROTOTIPO = {
    "www.valencia.es", "inscripciones.torrent.es", "auca.es",
    "andanesdart.es", "www.quartesport.com", "www.manises.es", "www.burjassot.org",
    "saludaalsol.com", "www.aliarte-ceramica.com", "www.padelalborayaindoor.com", "vestpadelclub.com",
    "museosvalencia.omesa.es",  # venta de entradas de los museos municipales (catalogo_museos.json)
}
ZONAS_CANONICAS = {clave(alias): clave(nombre)
                  for nombre, aliases in ALIAS_CENTROS.items() for alias in aliases}


def clave_zona(zona: str) -> str:
    nombre = clave(barrio_oficial(zona) or zona)
    return re.sub(r"^(?:el|la|los|las|els|les) ", "", ZONAS_CANONICAS.get(nombre, nombre))


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in texto if not unicodedata.combining(c)).strip()


def texto_actividad(actividad: dict[str, Any]) -> str:
    """Representación textual: solo atributos públicos relevantes."""
    partes = [
        actividad["nombre"],
        f"Categoría: {actividad['categoria']}",
        actividad["descripcion"],
        f"Modalidad: {actividad['modalidad']}",
        f"Municipio: {actividad['municipio']}",
    ]
    if actividad.get("zona"):
        partes.append(f"Zona: {actividad['zona']}")
    if actividad.get("centro_nombre"):
        partes.append(f"Centro: {actividad['centro_nombre']}")
    if actividad.get("direccion_sede"):
        partes.append(f"Dirección de la sede: {actividad['direccion_sede']}")
    if actividad.get("destino_actividad"):
        partes.append(f"Destino: {actividad['destino_actividad']}")
    if actividad.get("fecha_inicio"):
        partes.append(f"Fecha: {actividad['fecha_inicio']}")
    if actividad.get("horarios"):
        partes.append("Horario: " + ", ".join(actividad["horarios"]))
    if actividad.get("accesibilidad"):
        partes.append("Accesibilidad: " + ", ".join(actividad["accesibilidad"]))
    if actividad.get("precio_euros") is not None:
        precio = actividad["precio_euros"]
        partes.append("Gratuita" if precio == 0 else f"Precio: {precio} euros")
    return ". ".join(partes)


def compatible_ubicacion(actividad: dict[str, Any], filtros: dict[str, Any]) -> bool:
    if filtros.get("solo_cmapm") and actividad.get("sede_tipo") != "cmapm":
        return False
    municipio = filtros.get("municipio")
    if municipio:
        publicado, pedido = clave(actividad["municipio"]), clave(municipio)
        if CIUDADES.get(publicado, publicado) != CIUDADES.get(pedido, pedido):
            return False
    zona = filtros.get("zona")
    distrito = filtros.get("distrito")
    publicada = actividad.get("zona") or actividad.get("centro_nombre") or ""
    if zona:
        if clave_zona(publicada) != clave_zona(zona):
            return False
    if distrito:
        publicado = (actividad.get("distrito") or DISTRITOS_POR_BARRIO.get(barrio_oficial(publicada))
                    or distrito_oficial(publicada))
        if not publicado or (distrito_oficial(publicado) or publicado) != (distrito_oficial(distrito) or distrito):
            return False
    centro_id = filtros.get("centro_id")
    if centro_id is not None and actividad.get("centro_id") != centro_id:
        return False
    centro = filtros.get("centro")
    if centro and normalizar(centro) != normalizar(actividad.get("centro_nombre") or ""):
        return False
    codigo_postal = filtros.get("codigo_postal")
    if codigo_postal and str(actividad.get("codigo_postal") or "") != str(codigo_postal):
        return False
    fecha = filtros.get("fecha_actividad")
    # Un museo no tiene fecha propia: se visita cualquier día con sesión, y eso lo dice su página de entradas.
    # Sin esta excepción, «quiero ir mañana al museo X» descartaba el museo y la búsqueda salía a internet.
    museo_sin_fecha = actividad.get("tipo_oferta") == "entrada_museo" and not actividad.get("fecha_inicio")
    if fecha and actividad.get("fecha_inicio") != fecha and not museo_sin_fecha:
        return False
    return True


def compatible_categoria(actividad: dict[str, Any], categoria: str | None) -> bool:
    if categoria is None:
        return True
    oferta = actividad.get("tipo_oferta")
    etiquetas = set(re.findall(r"[a-z]+", normalizar(actividad.get("categoria") or "")))
    if categoria == "cultura":
        return bool(etiquetas & {"cultura", "cultural", "arte", "artesania", "musica"})
    if categoria == "deporte":
        return oferta == "actividad_fisica" or bool(etiquetas & {"deporte", "deportes", "fisica"})
    if categoria == "taller":
        return oferta == "taller_curso" or bool(etiquetas & {"taller", "talleres"})
    return False


def horario_compatible(horarios: list[str], turno: str) -> bool:
    for horario in horarios:
        if normalizar(turno) in normalizar(horario):
            return True
        if h := re.search(r"\b([01]?\d|2[0-3]):[0-5]\d\b", horario):
            hora = int(h[1])
            turno_publicado = "mañana" if 6 <= hora < 14 else "tarde" if 14 <= hora < 21 else "noche"
            if turno == turno_publicado:
                return True
    return False


def compatible(
    actividad: dict[str, Any],
    filtros: dict[str, Any],
    permitir_pruebas: bool = False,
    *, fecha_referencia: date | None = None,
) -> bool:
    """Excluye actividades no verificadas y restricciones explícitas."""
    origen = actividad.get("origen")
    if origen != "web" and not (origen == "prueba_sintetica" and permitir_pruebas):
        return False
    if origen == "web":
        url = urlparse(actividad.get("url_fuente") or "")
        if url.scheme != "https" or url.hostname not in DOMINIOS_PROTOTIPO:
            return False
    if actividad.get("fuente_validada") is not True or not actividad.get("fecha_verificacion"):
        return False
    if actividad.get("estado_inscripcion") != "abierta":
        return False
    # Una convocatoria futura nunca pasa a abierta solo por el calendario.
    # Una que estaba abierta tampoco puede sobrevivir a su fecha de cierre.
    hoy = fecha_referencia or date.today()
    for campo, condicion in (
        ("fecha_apertura_inscripcion", lambda d: hoy < d),
        ("fecha_limite_inscripcion", lambda d: hoy > d),
    ):
        valor = actividad.get(campo)
        if valor and condicion(date.fromisoformat(valor)):
            return False

    if not compatible_ubicacion(actividad, filtros) or not compatible_categoria(actividad, filtros.get("categoria_actividad")):
        return False
    edad = filtros.get("edad")
    if edad is not None:
        if actividad.get("edad_minima") is not None and edad < actividad["edad_minima"]:
            return False
        if actividad.get("edad_maxima") is not None and edad > actividad["edad_maxima"]:
            return False
    maximo = filtros.get("precio_maximo")
    if maximo is not None:
        precio = actividad.get("precio_euros")
        if precio is None or precio > maximo:
            return False
    modalidad = filtros.get("modalidad")
    if modalidad and actividad.get("modalidad") != modalidad:
        return False
    horario = filtros.get("horario")
    if horario and not horario_compatible(actividad.get("horarios", []), horario):
        return False
    acceso = filtros.get("accesibilidad")
    if acceso and normalizar(acceso) not in [normalizar(a) for a in actividad.get("accesibilidad", [])]:
        return False
    return True


class Recomendador:
    """Precalcula las representaciones del catálogo y ordena por similitud."""

    def __init__(self, actividades: list[dict[str, Any]], backend: str = "e5", *,
                 modelo_e5_local: str | Path | None = None):
        if not actividades:
            raise ValueError("El catálogo está vacío.")
        if len({a['id'] for a in actividades}) != len(actividades):
            raise ValueError("Hay identificadores de actividad duplicados.")
        self.actividades = actividades
        self.backend = backend
        textos = [texto_actividad(a) for a in actividades]
        if backend == "e5":
            from sentence_transformers import SentenceTransformer

            if modelo_e5_local is not None:
                ruta = Path(modelo_e5_local)
                if not ruta.is_dir():
                    raise FileNotFoundError(f"No se encuentra E5-small local: {ruta}")
                self.modelo = SentenceTransformer(str(ruta), local_files_only=True,
                                                  trust_remote_code=False)
            else:
                self.modelo = SentenceTransformer(MODELO_E5, trust_remote_code=False)
            self.embeddings = self.modelo.encode(
                [f"passage: {t}" for t in textos], normalize_embeddings=True
            )
        elif backend == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.pipeline import FeatureUnion

            self.modelo = FeatureUnion([
                ("palabras", TfidfVectorizer(ngram_range=(1, 2), strip_accents="unicode")),
                ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), strip_accents="unicode")),
            ])
            self.embeddings = self.modelo.fit_transform(textos)
        else:
            raise ValueError(f"Backend no admitido: {backend}")

    def puntuar(self, peticion: str) -> np.ndarray:
        if self.backend == "e5":
            vector = self.modelo.encode(
                [f"query: {peticion}"], normalize_embeddings=True
            )[0]
            return self.embeddings @ vector
        from sklearn.metrics.pairwise import cosine_similarity

        vector = self.modelo.transform([peticion])
        return cosine_similarity(vector, self.embeddings)[0]

    def recomendar(
        self,
        peticion: str,
        filtros: dict[str, Any] | None = None,
        top_k: int = 3,
        umbral: float | None = None,
        permitir_pruebas: bool = False,
        excluidas: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        if not peticion.strip():
            return []
        if top_k <= 0:
            return []
        filtros = filtros or {}
        excluidas = excluidas or set()
        puntuaciones = self.puntuar(peticion)

        # La similitud nunca convierte una actividad no válida en recomendable.
        orden = np.argsort(-puntuaciones, kind="stable")
        candidatos = []
        for i in orden:
            actividad = self.actividades[int(i)]
            puntuacion = float(puntuaciones[i])
            if actividad['id'] in excluidas or not compatible(actividad, filtros, permitir_pruebas):
                continue
            if umbral is not None and puntuacion < umbral:
                continue
            candidatos.append({"actividad": actividad, "similitud": puntuacion})
            if len(candidatos) >= top_k:
                break
        return candidatos


def cargar_catalogo(ruta: str | Path) -> list[dict[str, Any]]:
    with open(ruta, encoding="utf-8") as archivo:
        actividades = json.load(archivo)
    if not isinstance(actividades, list):
        raise ValueError("El catálogo debe ser una lista de actividades.")
    return actividades


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogo", required=True)
    parser.add_argument("--peticion", required=True)
    parser.add_argument("--backend", choices=["e5", "tfidf"], default="e5")
    parser.add_argument("--municipio")
    parser.add_argument("--zona")
    parser.add_argument("--distrito")
    parser.add_argument("--centro-id", type=int)
    parser.add_argument("--centro")
    parser.add_argument("--fecha-actividad")
    parser.add_argument("--edad", type=int)
    parser.add_argument("--precio-maximo", type=float)
    parser.add_argument("--modalidad", choices=["presencial", "online", "mixta"])
    parser.add_argument("--horario")
    parser.add_argument("--accesibilidad")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--umbral", type=float, default=None)
    parser.add_argument("--permitir-pruebas", action="store_true")
    args = parser.parse_args()
    filtros = {
        campo: getattr(args, campo) for campo in
        ("municipio", "zona", "distrito", "centro_id", "centro", "fecha_actividad", "edad", "precio_maximo",
         "modalidad", "horario", "accesibilidad")
        if getattr(args, campo) is not None
    }
    recomendador = Recomendador(cargar_catalogo(args.catalogo), args.backend)
    resultado = recomendador.recomendar(
        args.peticion, filtros, args.top_k, args.umbral, args.permitir_pruebas
    )
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
