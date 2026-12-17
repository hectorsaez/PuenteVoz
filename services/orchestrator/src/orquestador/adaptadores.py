"""Adaptadores de los modelos seleccionados; la carga se realiza al instanciarlos."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from extractor import menciones_idioma_imparticion

from . import proximidad
from .categorias import InterpretadorCategorias
from .gestor import (ABRIR_FORMULARIO, ACCION_NO_DISPONIBLE, CONSULTAR_CAMPOS, PETICION_AMBIGUA,
                     Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion, normalizar_respuesta)


INTENCIONES = {
    "solicitar_actividad", "proporcionar_preferencia", "aceptar_actividad",
    "rechazar_actividad", "proporcionar_dato", "confirmar_dato", "corregir_dato",
    "autorizar_almacenamiento", "rechazar_almacenamiento", "autorizar_uso_datos",
    "rechazar_uso_datos", "cancelar_proceso", "intencion_desconocida",
}
PESOS_CONSULTA_FORMULARIO = Path(__file__).with_name("consulta_formulario.json")
PESOS_APERTURA_FORMULARIO = Path(__file__).with_name("apertura_formulario.json")
PESOS_DIAGNOSTICO = Path(__file__).with_name("diagnostico_peticiones.json")
DIRECTORIO_ACTIVIDADES = Path(__file__).resolve().parents[4] / "datasets" / "actividades"
TRAMITES_PRIVADOS = frozenset({"solicitud_clase_prueba", "consulta_plaza", "reserva_externa"})
# El estado es el mismo antes y después de una aclaración del asistente.
# Su redacción no debe decidir si la misma petición se reconoce.
CONTEXTO_APERTURA_MUNICIPAL = "La actividad ya está elegida. Puedes pedirme que te muestre el formulario."



def rasgos_consulta_formulario(salida, entrada):
    # La capa intermedia conserva rasgos que la capa final ajustada a las 13 clases puede perder.
    mascara = (entrada["attention_mask"] * entrada["token_type_ids"]).unsqueeze(-1)
    return (salida.hidden_states[8] * mascara).sum(dim=1) / mascara.sum(dim=1).clamp(min=1)


def comprobar_checkpoint_beto(checkpoint: str | Path) -> Path:
    """Comprueba los artefactos exportados, sin importar PyTorch ni descargar nada."""
    ruta = Path(checkpoint)
    if not ruta.is_dir():
        raise FileNotFoundError(f"Falta el checkpoint ajustado: {ruta}")
    for fichero in ("config.json", "model.safetensors", "tokenizer_config.json"):
        if not (ruta / fichero).is_file() or (ruta / fichero).stat().st_size == 0:
            raise FileNotFoundError(f"Falta un artefacto de BETO: {ruta / fichero}")
    if not any((ruta / fichero).is_file() for fichero in ("tokenizer.json", "vocab.txt")):
        raise FileNotFoundError(f"Falta el vocabulario/tokenizador de BETO: {ruta}")
    config = json.loads((ruta / "config.json").read_text(encoding="utf-8"))
    etiquetas = config.get("id2label", {})
    if set(etiquetas) != {str(i) for i in range(13)} or set(etiquetas.values()) != INTENCIONES:
        raise ValueError("El checkpoint de BETO no tiene el mapa de 13 etiquetas de PuenteVoz.")
    return ruta


class ClasificadorBETO:
    """Requiere el checkpoint ajustado y su tokenizador, no el BETO base."""

    def __init__(self, checkpoint: str | Path, dispositivo: str = "cpu"):
        ruta = comprobar_checkpoint_beto(checkpoint)
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        import torch

        self.torch = torch
        self.dispositivo = dispositivo
        self.tokenizador = AutoTokenizer.from_pretrained(
            ruta, local_files_only=True, trust_remote_code=False)
        self.modelo = AutoModelForSequenceClassification.from_pretrained(
            ruta, local_files_only=True, trust_remote_code=False, use_safetensors=True).to(dispositivo)
        self.modelo.eval()
        if set(self.modelo.config.id2label.values()) != INTENCIONES:
            raise ValueError("El checkpoint de BETO no tiene las 13 etiquetas de PuenteVoz.")
        consulta = json.loads(PESOS_CONSULTA_FORMULARIO.read_text(encoding="utf-8"))
        self.pesos_consulta = torch.tensor(consulta["coeficientes"], dtype=torch.float32, device=dispositivo)
        self.sesgo_consulta = consulta["sesgo"]
        self.umbral_consulta = consulta["umbral"]

        apertura = json.loads(PESOS_APERTURA_FORMULARIO.read_text(encoding="utf-8"))
        self.pesos_apertura = torch.tensor(apertura["coeficientes"], dtype=torch.float32, device=dispositivo)
        self.sesgo_apertura = apertura["sesgo"]
        self.umbral_apertura = apertura["umbral"]

        diagnostico = json.loads(PESOS_DIAGNOSTICO.read_text(encoding="utf-8"))
        self.clases_diagnostico = tuple(diagnostico["clases"])
        self.pesos_diagnostico = torch.tensor(diagnostico["coeficientes"], dtype=torch.float32, device=dispositivo)
        self.sesgos_diagnostico = torch.tensor(diagnostico["sesgos"], dtype=torch.float32, device=dispositivo)
        self.umbrales_diagnostico = diagnostico["umbrales"]

    def clasificar_apertura(self, texto: str, contexto: str) -> Prediccion | None:
        """Clasifica solo con un formulario municipal pendiente; no concede permiso."""
        entrada = self.tokenizador(CONTEXTO_APERTURA_MUNICIPAL, texto, truncation=True, max_length=128,
                                   return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            salida = self.modelo.bert(**entrada, output_hidden_states=True)
            rasgos = rasgos_consulta_formulario(salida, entrada)
            prob = (rasgos @ self.pesos_apertura + self.sesgo_apertura).sigmoid().item()
        return Prediccion(ABRIR_FORMULARIO, prob) if prob >= self.umbral_apertura else None

    def clasificar_lectura(self, texto: str) -> Prediccion | None:
        contexto = ("Los campos que he identificado son nombre, primer apellido y nacionalidad. "
                    "¿Quieres que te ayude a preparar tus datos?")
        entrada = self.tokenizador(contexto, texto, truncation=True, max_length=128,
                                   return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            salida = self.modelo.bert(**entrada, output_hidden_states=True)
            rasgos = rasgos_consulta_formulario(salida, entrada)
            consulta = (rasgos @ self.pesos_consulta + self.sesgo_consulta).sigmoid().item()
        return Prediccion(CONSULTAR_CAMPOS, consulta) if consulta >= self.umbral_consulta else None

    def clasificar(self, texto: str, contexto: str) -> Prediccion:
        return self.clasificar_contextual(texto, contexto)

    def clasificar_contextual(self, texto: str, contexto: str, *, municipal: bool = False,
                              revisar_ambiguedad: bool = False) -> Prediccion:
        # La entrada es una frase y su contexto, no el banco de ejemplos del entrenamiento.
        entrada = self.tokenizador(contexto, texto, truncation=True, max_length=128,
                                   return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            salida = self.modelo.bert(**entrada, output_hidden_states=True)
            rasgos = rasgos_consulta_formulario(salida, entrada)
            consulta = (rasgos @ self.pesos_consulta + self.sesgo_consulta).sigmoid().item()
            d = (rasgos @ self.pesos_diagnostico.T + self.sesgos_diagnostico).softmax(-1)[0]
            j = int(d.argmax().item())
            diagnostico, confianza = self.clases_diagnostico[j], float(d[j].item())
            if confianza >= self.umbrales_diagnostico.get(diagnostico, 1.01):
                if diagnostico == ACCION_NO_DISPONIBLE:
                    # Ante señales contradictorias, informar de los campos no puede forzar una apertura.
                    if consulta >= self.umbral_consulta:
                        return Prediccion(CONSULTAR_CAMPOS, consulta)
                    # Una apertura fuerte y una prohibición débil pueden
                    # describir «ver la ficha para apuntarme», no enviarla.
                    # Solo se permite plantear la pregunta de confirmación.
                    # Una prohibición fuerte en cualquiera de los dos
                    # contextos sigue prevaleciendo.
                    if municipal and confianza < .90:
                        if contexto == CONTEXTO_APERTURA_MUNICIPAL:
                            apertura = (rasgos @ self.pesos_apertura + self.sesgo_apertura).sigmoid().item()
                            otro_contexto = "¿En qué puedo ayudarte?"
                        else:
                            otra = self.tokenizador(CONTEXTO_APERTURA_MUNICIPAL, texto, truncation=True,
                                                   max_length=128, return_tensors="pt").to(self.dispositivo)
                            rasgos_otro = rasgos_consulta_formulario(
                                self.modelo.bert(**otra, output_hidden_states=True), otra)
                            apertura = (rasgos_otro @ self.pesos_apertura + self.sesgo_apertura).sigmoid().item()
                            otro_contexto = None
                        if apertura >= max(.97, self.umbral_apertura):
                            if otro_contexto is not None:
                                otra = self.tokenizador(otro_contexto, texto, truncation=True,
                                                       max_length=128, return_tensors="pt").to(self.dispositivo)
                                rasgos_otro = rasgos_consulta_formulario(
                                    self.modelo.bert(**otra, output_hidden_states=True), otra)
                            d_otro = (rasgos_otro @ self.pesos_diagnostico.T + self.sesgos_diagnostico).softmax(-1)[0]
                            if float(d_otro[j].item()) < .90:
                                return Prediccion(ABRIR_FORMULARIO, apertura)
                    return Prediccion(diagnostico, confianza)
                if diagnostico == PETICION_AMBIGUA and revisar_ambiguedad:
                    return Prediccion(diagnostico, confianza)
            if municipal:
                if contexto == CONTEXTO_APERTURA_MUNICIPAL:
                    apertura = (rasgos @ self.pesos_apertura + self.sesgo_apertura).sigmoid().item()
                    if apertura >= self.umbral_apertura:
                        return Prediccion(ABRIR_FORMULARIO, apertura)
                else:
                    apertura_fija = self.clasificar_apertura(texto, contexto)
                    if apertura_fija is not None:
                        return apertura_fija
            if consulta >= self.umbral_consulta:
                return Prediccion(CONSULTAR_CAMPOS, consulta)
            probs = self.modelo.classifier(self.modelo.dropout(salida.pooler_output)).softmax(-1)[0]
            i = int(probs.argmax().item())
        return Prediccion(self.modelo.config.id2label[i], float(probs[i].item()))


@dataclass(frozen=True)
class Calibracion:
    umbral: float
    margen: float

    def __post_init__(self):
        if not (-1.01 <= self.umbral <= 1.01 and 0 <= self.margen <= 2.01):
            raise ValueError("Umbral o margen de similitud no válido.")

    @classmethod
    def desde_benchmark(cls, ruta: str | Path) -> Calibracion:
        """Lee los valores completos del JSON exportado por el notebook V2."""
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        cfg = datos["resultados"]["e5"]["calibracion"]
        return cls(float(cfg["umbral"]), float(cfg["margen"]))


def _cargar_motor_local():
    # El motor forma parte del servicio de intención, sin depender de un notebook.
    import recomendar

    return recomendar


FILTROS_IMPLEMENTADOS = {
    "municipio", "zona", "distrito", "centro_id", "centro", "codigo_postal", "solo_cmapm", "fecha_actividad", "edad",
    "precio_maximo", "modalidad", "horario", "accesibilidad", "categoria_actividad",
    # Preferencias de cercanía: ordenan, no excluyen.
    "barrio", "cerca_de",
}
GENERICAS = {"actividad", "actividades", "curso", "cursos", "clase", "clases", "taller", "talleres",
             "centro", "valencia", "mayores", "municipal", "programa", "quiero", "apuntarme",
             "inscribirme", "hacer", "busco", "gustaria"}


def palabras_distintivas(texto: str) -> set[str]:
    return {p for p in normalizar_respuesta(texto).split() if len(p) >= 4 and p not in GENERICAS}



def tipos_cmapm(actividades, peticion):
    frase = f" {normalizar_respuesta(peticion)} "
    nombres = [(normalizar_respuesta(a["nombre"]), a.get("actividad_tipo_id")) for a in actividades
               if a.get("sede_tipo") == "cmapm" and a.get("actividad_tipo_id")]
    coincidencias = [(len(nombre), tipo) for nombre, tipo in nombres if len(nombre) > 2 and f" {nombre} " in frase]
    longitud = max((largo for largo, _ in coincidencias), default=0)
    return {tipo for largo, tipo in coincidencias if largo == longitud}


def separar_cercania(filtros: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(filtros que excluyen, lugar para ordenar por cercanía). Ver Orquestador._filtros_lugar."""
    filtros = dict(filtros)
    cerca = filtros.pop("cerca_de", None) or {}
    return filtros, {**filtros, **cerca}


def preferencias_cmapm(actividades, peticion, filtros, hoy: date) -> tuple[str, ...]:
    reglas = _cargar_motor_local()
    filtros, _ = separar_cercania(filtros)
    categoria = filtros.get("categoria_actividad")
    tipos = tipos_cmapm(actividades, peticion) if not categoria else set()
    if not (tipos or categoria or filtros.get("solo_cmapm")):
        return ()
    ofertas = [a for a in actividades if (not tipos or a.get("actividad_tipo_id") in tipos)
               and reglas.compatible(a, filtros, fecha_referencia=hoy)]
    if len(ofertas) < 2:
        return ()
    preferencia = []
    campos_sede = ("zona", "distrito", "centro_id", "centro", "codigo_postal")
    sedes = {(a.get("municipio"), *(a.get(campo) for campo in campos_sede))
             for a in ofertas if any(a.get(campo) is not None for campo in campos_sede)}
    if len(sedes) > 1 and not any(filtros.get(k) is not None for k in campos_sede):
        preferencia.append("ubicacion")
    if not filtros.get("horario"):
        por_turno = {frozenset(a["id"] for a in ofertas if reglas.horario_compatible(a.get("horarios") or (), turno))
                     for turno in ("mañana", "tarde", "noche")}
        if len(por_turno - {frozenset()}) > 1:
            preferencia.append("horario")
    return tuple(preferencia)


def propuesta_catalogo(a: dict[str, Any], tipo: str, score: float) -> Propuesta:
    return Propuesta(a["id"], tipo, a["nombre"], a.get("centro_nombre"), a.get("fecha_inicio"),
                     a.get("url_fuente") or "https://www.valencia.es", a.get("url_tramite"), score,
                     municipio=a.get("municipio"), direccion=a.get("direccion_sede"),
                     horarios=tuple(a.get("horarios") or ()), descripcion=a.get("descripcion") or None,
                     precio_euros=a.get("precio_euros"), fecha_limite_inscripcion=a.get("fecha_limite_inscripcion"),
                     destino=a.get("destino_actividad"), tipo_tramite=a.get("tipo_tramite"),
                     entidad=a.get("entidad"))


def coincide_peticion_directa(actividad, frase, *, dentro_de_frase=False):
    alias = [normalizar_respuesta(nombre) for nombre in actividad.get("peticiones_directas", ())]
    return any(frase == nombre or (dentro_de_frase and f" {nombre} " in f" {frase} ") for nombre in alias if nombre)


class RecomendadorE5:
    """Adapta el índice existente y aplica umbral, margen y disponibilidad.

    La referencia semántica puede incluir convocatorias cerradas (contraste
    entre tipos), pero una propuesta y su aceptación requieren una oferta
    compatible y abierta. No se fuerza una actividad distinta por ser la única
    disponible. Esta política integrada requiere una evaluación independiente.
    """

    def __init__(self, motor: Any, calibracion: Calibracion, *, reloj: Callable[[], date] = date.today,
                 categorias: InterpretadorCategorias | None = None):
        if motor.backend != "e5":
            raise ValueError("El orquestador espera el modelo seleccionado E5-small.")
        self.motor = motor
        self.calibracion = calibracion
        self.reloj = reloj
        self.reglas = _cargar_motor_local()
        self.categorias = categorias

    @classmethod
    def desde_catalogo(cls, ruta: str | Path, calibracion: Calibracion, *,
                       reloj: Callable[[], date] = date.today,
                       modelo_e5_local: str | Path | None = None) -> RecomendadorE5:
        reglas = _cargar_motor_local()
        actividades = reglas.cargar_catalogo(ruta)
        if Path(ruta).resolve() == DIRECTORIO_ACTIVIDADES / "catalogo_cmapm.json":
            for complemento in ("catalogo_formularios_municipales.json", "catalogo_formularios_privados.json"):
                actividades.extend(reglas.cargar_catalogo(DIRECTORIO_ACTIVIDADES / complemento))
        motor = reglas.Recomendador(actividades, backend="e5",
                                     modelo_e5_local=modelo_e5_local)
        return cls(motor, calibracion, reloj=reloj, categorias=InterpretadorCategorias(motor.modelo.encode))

    def interpretar_categoria(self, peticion: str) -> str | None:
        if self.categorias is None or tipos_cmapm(self.motor.actividades, peticion):
            return None
        literal = normalizar_respuesta(peticion)
        if any(coincide_peticion_directa(actividad, literal,
                                        dentro_de_frase=urlparse(actividad.get("url_fuente") or "").hostname != "www.valencia.es")
               for actividad in self.motor.actividades):
            return None
        return self.categorias.interpretar(peticion)

    def _fuente_permitida(self, a: dict[str, Any]) -> bool:
        url = urlparse(a.get("url_fuente") or "")
        return (a.get("origen") == "web" and a.get("fuente_validada") is True
                and bool(a.get("fecha_verificacion"))
                and url.scheme == "https" and url.hostname in self.reglas.DOMINIOS_PROTOTIPO)

    def _actividades_relevantes(self, frase: str):
        return [a for a in self.motor.actividades
                if a.get("tipo_tramite") not in TRAMITES_PRIVADOS
                or coincide_peticion_directa(a, frase, dentro_de_frase=True)]

    def _referencias_directas(self, actividades, peticion):
        frase = normalizar_respuesta(peticion)
        tipos = tipos_cmapm(actividades, peticion)
        return [a for a in actividades if a.get("actividad_tipo_id") and (
            a["actividad_tipo_id"] in tipos or normalizar_respuesta(a["nombre"]) == frase
            or coincide_peticion_directa(a, frase, dentro_de_frase=True))]

    def categoria_alternativa(self, peticion: str) -> str | None:
        fichas = self._referencias_directas(
            [a for a in self.motor.actividades if self._fuente_permitida(a)], peticion)
        if not fichas:
            return self.interpretar_categoria(peticion)
        categorias = [c for c in ("cultura", "deporte", "taller")
                      if all(self.reglas.compatible_categoria(a, c) for a in fichas)]
        return next(iter(categorias), None)

    def preferencias(self, peticion, filtros, *, fichas_rechazadas=frozenset(), tipos_rechazados=frozenset()):
        actividades = [a for a in self._actividades_relevantes(normalizar_respuesta(peticion))
                       if a["id"] not in fichas_rechazadas and a.get("actividad_tipo_id") not in tipos_rechazados
                       and self._fuente_permitida(a)]
        return preferencias_cmapm(actividades, peticion, filtros, self.reloj())

    def buscar(self, peticion: str, filtros: dict[str, Any],
               tipos_rechazados: set[str], *, fichas_rechazadas=frozenset()) -> ResultadoBusqueda:
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return ResultadoBusqueda(None, "restriccion_no_soportada")
        filtros, cercania = separar_cercania(filtros)
        if not peticion.strip():
            return ResultadoBusqueda(None, "peticion_vacia")
        hoy = self.reloj()
        frase = normalizar_respuesta(peticion)
        relevantes = [a for a in self._actividades_relevantes(frase) if a["id"] not in fichas_rechazadas]
        ids_relevantes = {a["id"] for a in relevantes}
        disponibles = [
            a for a in relevantes
            if a.get("actividad_tipo_id") not in tipos_rechazados
            and self.reglas.compatible(a, filtros, permitir_pruebas=False, fecha_referencia=hoy)
        ]
        categoria = filtros.get("categoria_actividad")
        if categoria and not disponibles:
            return ResultadoBusqueda(None, "sin_oferta_categoria")
        ids_disponibles = {a["id"] for a in disponibles}
        referencias_locales = []
        if not categoria and filtros.get("municipio"):
            fichas = [a for a in relevantes if self._fuente_permitida(a)]
            referencias = self._referencias_directas(fichas, peticion)
            referencias_locales = [a for a in referencias if self.reglas.compatible_ubicacion(a, filtros)]
            if referencias and not referencias_locales:
                nombres = sorted({a["nombre"] for a in referencias})
                detalle = {"nombres": nombres} if len(nombres) == 1 else None
                return ResultadoBusqueda(None, "actividad_sin_oferta_local", detalle=detalle)
        puntuaciones = self.motor.puntuar(peticion)
        if len(puntuaciones) != len(self.motor.actividades):
            return ResultadoBusqueda(None, "puntuaciones_invalidas")
        if categoria:
            # La categoría permite sugerir cualquier tipo compatible. E5 ordena las fichas abiertas.
            opciones = [(float(score), a) for a, score in zip(self.motor.actividades, puntuaciones)
                        if a["id"] in ids_disponibles and a.get("actividad_tipo_id") and self._fuente_permitida(a)]
            if not opciones:
                return ResultadoBusqueda(None, "sin_oferta_categoria")
            if not all(math.isfinite(score) for score, _ in opciones):
                return ResultadoBusqueda(None, "puntuaciones_invalidas")
            score, a = max(opciones, key=lambda par: par[0])
            return ResultadoBusqueda(propuesta_catalogo(a, a["actividad_tipo_id"], score), "propuesta")
        tipos_identificados = tipos_cmapm([
            a for a in relevantes if self._fuente_permitida(a)
            and self.reglas.compatible_ubicacion(a, {"municipio": filtros.get("municipio")})
        ], peticion)
        referencia = []
        for a, score in zip(self.motor.actividades, puntuaciones):
            tipo = a.get("actividad_tipo_id")
            if a["id"] not in ids_relevantes or not tipo or tipo in tipos_rechazados or not self._fuente_permitida(a):
                continue
            if not self.reglas.compatible_ubicacion(a, filtros):
                continue
            score = float(score)
            if not math.isfinite(score):
                return ResultadoBusqueda(None, "puntuaciones_invalidas")
            referencia.append((score, a))
        referencia.sort(key=lambda t: -t[0])
        if len(tipos_identificados) == 1 and not any(a["actividad_tipo_id"] in tipos_identificados for _, a in referencia):
            return ResultadoBusqueda(None, "mejor_tipo_no_disponible")
        if not referencia:
            return ResultadoBusqueda(None, "sin_referencia" if disponibles else "sin_oferta_disponible")
        tipos_por_peticion = {
            a["actividad_tipo_id"] for _, a in referencia
            if normalizar_respuesta(a["nombre"]) == frase or coincide_peticion_directa(a, frase, dentro_de_frase=bool(
                filtros.get("municipio") and urlparse(a.get("url_fuente") or "").hostname != "www.valencia.es"
            ))
        }
        if not tipos_por_peticion:
            tipos_por_peticion = {a["actividad_tipo_id"] for a in referencias_locales} or tipos_identificados
        coincidencia_directa = len(tipos_por_peticion) == 1
        tipo_top = next(iter(tipos_por_peticion)) if coincidencia_directa else referencia[0][1]["actividad_tipo_id"]
        # Se conserva el tipo identificado aunque no tenga una oferta abierta.
        ofertas_tipo = [(score, a) for score, a in referencia if a["actividad_tipo_id"] == tipo_top]
        opciones = [(score, a) for score, a in ofertas_tipo if a["id"] in ids_disponibles]
        siguiente = next((v for v, a in referencia if a["actividad_tipo_id"] != tipo_top), None)
        if not opciones:
            mejor_score = ofertas_tipo[0][0]
            tipo_identificado = coincidencia_directa or (
                siguiente is not None and mejor_score >= self.calibracion.umbral
                and mejor_score - siguiente >= self.calibracion.margen
            )
            # Sin calibración suficiente, basta con que la petición nombre la actividad
            # («pintura» en «Pintura al óleo»): entonces se informa del plazo de todas las
            # ofertas que comparten esa palabra, sin proponer ninguna.
            ficha = ofertas_tipo[0][1]
            url_fuente = ficha["url_fuente"]
            fuente_externa = tipo_identificado and urlparse(url_fuente).hostname != "www.valencia.es"
            relacionadas = [a for _, a in ofertas_tipo]
            comunes = palabras_distintivas(peticion) & palabras_distintivas(ficha["nombre"])
            if not tipo_identificado and comunes:
                relacionadas = [a for _, a in referencia if comunes & palabras_distintivas(a["nombre"])]
            if tipo_identificado or comunes:
                plazo = self._plazo_comun(relacionadas, hoy)
                if plazo:
                    return replace(plazo, url_informacion=url_fuente) if fuente_externa else plazo
            if siguiente is not None and not tipo_identificado and not comunes:
                return ResultadoBusqueda(None, "abstencion_semantica")
            if fuente_externa:
                if all(a["estado_inscripcion"] == "cerrada" for _, a in ofertas_tipo):
                    return ResultadoBusqueda(None, "plazo_cerrado", url_informacion=url_fuente)
                if ficha["estado_inscripcion"] == "desconocida":
                    portal = ficha.get("url_tramite")
                    url = portal if portal and urlparse(portal).netloc == urlparse(url_fuente).netloc else url_fuente
                    tipo_tramite = ficha.get("tipo_tramite")
                    motivo = tipo_tramite if tipo_tramite in {"consulta_plaza", "reserva_externa"} else "plazo_no_verificado"
                    return ResultadoBusqueda(None, motivo, url_informacion=url)
            return ResultadoBusqueda(None, "mejor_tipo_no_disponible" if disponibles else "sin_oferta_disponible")
        mejor = opciones[0][0]
        # Entre las ofertas del mismo tipo, la más cercana (mapa de barrios; si no, código
        # postal); la puntuación decide el resto.
        _, a = min(opciones, key=lambda t: (proximidad.distancia(t[1], cercania), -t[0]))
        score = mejor
        margen = score - siguiente if siguiente is not None else 0.0
        propuesta = propuesta_catalogo(a, tipo_top, score)
        if not coincidencia_directa and (score < self.calibracion.umbral or margen < self.calibracion.margen):
            # La abstención no equivale a no tener ninguna pista. Solo se pregunta
            # por una ficha vigente si la frase comparte una palabra distintiva con
            # su título y el mejor tipo no compite por esa palabra con otro tipo.
            # Esto nunca promueve una ficha como propuesta por sí solo.
            genericas = {"actividad", "actividades", "curso", "cursos", "clase", "clases",
                         "taller", "talleres", "centro", "valencia", "mayores", "municipal", "programa"}
            def palabras(texto):
                return {p for p in normalizar_respuesta(texto).split() if len(p) >= 4 and p not in genericas}
            comunes = palabras(peticion) & palabras(a["nombre"])
            if comunes:
                for _, alternativa in referencia:
                    if alternativa["actividad_tipo_id"] != tipo_top:
                        comunes -= palabras(alternativa["nombre"])
                        if not comunes:
                            break
            return ResultadoBusqueda(None, "abstencion_semantica", propuesta if comunes else None)
        return ResultadoBusqueda(propuesta, "propuesta")

    def abiertas(self, filtros: dict[str, Any], excluir: set[str] = frozenset(),
                 nombres: set[str] | None = None, *, fichas_rechazadas=frozenset(),
                 tipos_rechazados=frozenset()) -> list[dict[str, Any]]:
        """Actividades con inscripción abierta, una por nombre (su centro más cercano), de cerca a lejos."""
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return []
        hoy = self.reloj()
        filtros, cercania = separar_cercania(filtros)
        mejores: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
        for a in self.motor.actividades:
            nombre = a.get("nombre", "")
            if (a["id"] in fichas_rechazadas or a.get("actividad_tipo_id") in tipos_rechazados
                    or nombre in excluir or (nombres is not None and nombre not in nombres)
                    or (nombres is None and a.get("tipo_tramite") in TRAMITES_PRIVADOS)
                    or not self._fuente_permitida(a)
                    or not self.reglas.compatible(a, filtros, permitir_pruebas=False, fecha_referencia=hoy)):
                continue
            d = proximidad.distancia(a, cercania)
            if nombre not in mejores or d < mejores[nombre][0]:
                mejores[nombre] = (d, a)
        orden = sorted(mejores.values(), key=lambda t: (t[0], t[1]["nombre"].casefold()))
        return [{"nombre": a["nombre"], "centro": a.get("centro_nombre"), "barrios": d[0]} for d, a in orden]

    def nombra_actividades(self, texto: str) -> list[str]:
        """Todas las actividades del catálogo que la frase nombra («yoga o pilates»)."""
        frase = normalizar_respuesta(texto)
        for mencion in reversed(menciones_idioma_imparticion(frase)):
            frase = frase[:mencion.start()] + " " + frase[mencion.end():]
        dichas = {p[:5] for p in palabras_distintivas(frase)}
        encontradas: dict[str, set[str]] = {}
        for nombre in self.nombres_actividades():
            propias = {p[:5] for p in palabras_distintivas(nombre)}
            if propias and propias <= dichas and nombre not in encontradas:
                encontradas[nombre] = propias
        # «Pintura al óleo» y «Pintura sobre tela» no son dos peticiones si solo se dijo «pintura».
        # Y gana el nombre más concreto: con «el concierto de Navidad del Almudín» no se pregunta entre
        # «Almudín» y «Concierto de Navidad en el Almudín».
        return [n for n, propias in encontradas.items()
                if not any(propias < otras for otras in encontradas.values())]

    def sede_unica(self, texto: str) -> bool:
        """La frase nombra un solo museo o evento con entrada y está en un único sitio («Quiero ir al Museo
        de Ciencias Naturales»): no hace falta preguntar el barrio. Solo para la compra de entradas."""
        nombres = self.nombra_actividades(texto)
        if len(nombres) != 1:
            return False
        fichas = [a for a in self.motor.actividades if a.get("nombre") == nombres[0]]
        sedes = {a.get("centro_nombre") for a in fichas}
        return (bool(fichas) and len(sedes) == 1 and None not in sedes
                and all(a.get("tipo_tramite") in ("compra_entradas", "informacion_sin_venta_online") for a in fichas))

    def nombres_actividades(self) -> list[str]:
        """Nombres distintos del catálogo (los cortos: los títulos largos de eventos no ayudan al intérprete)."""
        return sorted({a["nombre"] for a in self.motor.actividades if len(a.get("nombre", "")) <= 40},
                      key=str.casefold)

    def nombra_actividad(self, texto: str) -> str | None:
        """Nombre del catálogo si la frase es, casi literalmente, ese nombre («Aprender a usar el móvil»).

        Sirve de red cuando BETO no reconoce como petición una frase sin verbo de petición.
        """
        dichas = palabras_distintivas(texto)
        if not dichas or len(normalizar_respuesta(texto).split()) > 8:
            return None
        for a in self.motor.actividades:
            propias = palabras_distintivas(a.get("nombre", ""))
            # Raíces de 5 letras: «aprender» ≈ «aprende», «móvil» = «movil».
            if propias and {p[:5] for p in propias} <= {p[:5] for p in dichas}:
                return a["nombre"]
        return None

    @staticmethod
    def _plazo_comun(actividades: list[dict[str, Any]], hoy: date) -> ResultadoBusqueda | None:
        """plazo_cerrado / plazo_no_abierto si todas las ofertas relacionadas lo están."""
        if not actividades:
            return None
        nombres = sorted({a["nombre"] for a in actividades})
        try:
            aperturas = [date.fromisoformat(a["fecha_apertura_inscripcion"]) for a in actividades
                         if a.get("fecha_apertura_inscripcion")]
            limites = [date.fromisoformat(a["fecha_limite_inscripcion"]) for a in actividades
                       if a.get("fecha_limite_inscripcion")]
        except ValueError:
            return None
        if len(aperturas) == len(actividades) and all(hoy < d for d in aperturas):
            return ResultadoBusqueda(None, "plazo_no_abierto",
                                     detalle={"nombres": nombres, "fecha": min(aperturas).isoformat()})
        if len(limites) == len(actividades) and all(hoy > d for d in limites):
            return ResultadoBusqueda(None, "plazo_cerrado",
                                     detalle={"nombres": nombres, "fecha": max(limites).isoformat()})
        return None

    def vigente(self, propuesta: Propuesta, filtros: dict[str, Any]) -> bool:
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return False
        return any(
            a["id"] == propuesta.id
            and a.get("actividad_tipo_id") == propuesta.tipo
            and a.get("url_fuente") == propuesta.url_fuente
            and a.get("nombre") == propuesta.nombre
            and a.get("url_tramite") == propuesta.url_tramite
            and self.reglas.compatible(a, filtros, permitir_pruebas=False, fecha_referencia=self.reloj())
            for a in self.motor.actividades
        )


class LocalizadorPortalSimulado:
    """SOLO en modo de pruebas (--inscripcion simulado): manda toda actividad municipal al portal simulado.

    Las actividades de prueba enlazan a folletos y las reales del catálogo pueden tener el plazo cerrado,
    así que con el localizador real ninguna llegaría al formulario. El navegador del servidor abre el portal
    simulado (datasets/portal_simulado), que nunca sale a internet. Los trámites que no son del portal
    municipal (clases de prueba de centros privados, etc.) siguen con el localizador normal.
    """

    URL = "https://www.valencia.es/apuntate-online/"

    def __init__(self, original=None):
        self.original = original

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        if propuesta.tipo_tramite not in (None, "solicitud_inscripcion_online"):
            return (self.original.localizar(propuesta) if self.original is not None
                    else ResultadoLocalizacion(None, "portal_no_verificado"))
        return ResultadoLocalizacion(self.URL, "listado_municipal")


class LocalizadorCatalogo:
    """Puente con resolver_pagina: transmite únicamente la ficha pública aceptada."""

    def __init__(self, resolver=None):
        if resolver is None:
            from resolver_pagina import resolver_actividad_catalogo
            resolver = resolver_actividad_catalogo
        self.resolver = resolver

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        from resolver_pagina.catalogo import url_catalogo

        resultado = self.resolver(propuesta.nombre, propuesta.url_fuente, propuesta.url_tramite)
        url = resultado.get("url")
        if resultado.get("accion") != "mostrar_portal" or not url or not url_catalogo(url):
            if resultado.get("motivo") == "fuente_no_verificada" and url_catalogo(propuesta.url_fuente):
                # La ficha conocida solo se ofrece como enlace para consultar en el navegador.
                return ResultadoLocalizacion(propuesta.url_fuente, "fuente_no_verificada")
            return ResultadoLocalizacion(None, resultado.get("motivo", "portal_no_verificado"))
        return inspeccionar_propuesta(propuesta, url)


def inspeccionar_propuesta(propuesta, url):
    from resolver_pagina.formulario import inspeccionar
    datos_sede = {"centro": propuesta.centro} if propuesta.centro else {}
    destino, motivo, campos = inspeccionar(propuesta.nombre, url, **datos_sede)
    return ResultadoLocalizacion(destino, motivo, campos)


PREFIJO_WEB = "web:"


class RecomendadorWeb:
    """Busca en internet con `resolver_pagina` la página del evento pedido.

    La propuesta lleva como `tipo` e `id` la URL, de modo que rechazarla excluye
    solo esa página. Como el buscador devuelve un único resultado, tras un rechazo
    la misma URL no se vuelve a ofrecer. Los errores (claves, red, API) se propagan.
    """

    def __init__(self, resolver=None, *, dominios_preferidos: frozenset[str] = frozenset()):
        if resolver is None:
            from resolver_pagina import resolver_pagina
            resolver = partial(resolver_pagina, dominios_preferidos=dominios_preferidos, restringir_municipio=True)
        self.resolver = resolver

    def buscar(self, peticion: str, filtros: dict[str, Any],
               tipos_rechazados: set[str], *, fichas_rechazadas=frozenset()) -> ResultadoBusqueda:
        if not peticion.strip():
            return ResultadoBusqueda(None, "peticion_vacia")
        municipio = filtros.get("municipio")
        r = self.resolver(peticion, ciudad_por_defecto=municipio)
        accion, url = r.get("accion"), r.get("url")
        ent = r.get("entidad") or {}
        if (municipio and ent.get("ciudad") and ent.get("tipo") != "tramite_administrativo"
                and normalizar_respuesta(ent["ciudad"]) != normalizar_respuesta(municipio)):
            return ResultadoBusqueda(None, "no_encontrado")
        if filtros.get("fecha_actividad") and ent.get("fecha") != filtros["fecha_actividad"]:
            return ResultadoBusqueda(None, "no_encontrado")
        if accion == "plazo_cerrado":
            return ResultadoBusqueda(None, "plazo_cerrado")
        if accion not in ("enviar", "confirmar") or urlparse(url or "").scheme not in ("http", "https"):
            return ResultadoBusqueda(None, "no_encontrado")
        tipo = PREFIJO_WEB + url
        if tipo in tipos_rechazados or tipo in fichas_rechazadas:
            return ResultadoBusqueda(None, "no_encontrado")
        return ResultadoBusqueda(
            Propuesta(tipo, tipo, r.get("titulo") or ent.get("evento") or url, None,
                      None, url, r.get("url_inscripcion"),
                      float(r.get("confianza", 0.0)),
                      ent.get("tipo") == "tramite_administrativo",
                      destino=r.get("recinto_verificado")),
            "propuesta",
        )

    def vigente(self, propuesta: Propuesta, filtros: dict[str, Any]) -> bool:
        # El plazo ya se comprobó al buscar; no se repite la búsqueda en la aceptación.
        return propuesta.tipo.startswith(PREFIJO_WEB)


class LocalizadorWeb:
    """El portal de una propuesta web ya es el encontrado por la búsqueda."""

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        url = propuesta.url_tramite or propuesta.url_fuente
        if urlparse(url or "").scheme not in ("http", "https"):
            return ResultadoLocalizacion(None, "portal_no_verificado")
        return inspeccionar_propuesta(propuesta, url)


class RecomendadorCompuesto:
    """Prioriza el catálogo verificado. La web completa consultas fuera de su cobertura."""

    FALLOS_SIN_COBERTURA = frozenset({"sin_oferta_disponible", "abstencion_semantica", "sin_referencia"})

    def __init__(self, catalogo, web):
        self.catalogo, self.web = catalogo, web

    def preferencias(self, peticion, filtros, **exclusiones):
        consultar = getattr(self.catalogo, "preferencias", None)
        return consultar(peticion, filtros, **exclusiones) if consultar else ()

    def interpretar_categoria(self, peticion: str) -> str | None:
        interpretar = getattr(self.catalogo, "interpretar_categoria", None)
        return interpretar(peticion) if interpretar else None

    def categoria_alternativa(self, peticion: str) -> str | None:
        interpretar = getattr(self.catalogo, "categoria_alternativa", None)
        return interpretar(peticion) if interpretar else None

    def nombra_actividad(self, texto):
        nombra = getattr(self.catalogo, "nombra_actividad", None)
        return nombra(texto) if nombra else None

    def sede_unica(self, texto):
        sede = getattr(self.catalogo, "sede_unica", None)
        return bool(sede and sede(texto))

    def nombres_actividades(self):
        nombres = getattr(self.catalogo, "nombres_actividades", None)
        return nombres() if nombres else []

    def abiertas(self, *args, **kwargs):
        abiertas = getattr(self.catalogo, "abiertas", None)
        return abiertas(*args, **kwargs) if abiertas else []

    def nombra_actividades(self, texto):
        nombra = getattr(self.catalogo, "nombra_actividades", None)
        return nombra(texto) if nombra else []

    def buscar(self, peticion, filtros, tipos_rechazados, **exclusiones):
        local = self.catalogo.buscar(peticion, filtros, tipos_rechazados, **exclusiones)
        if (local.propuesta is not None or local.candidata_aclaracion is not None
                or local.motivo not in self.FALLOS_SIN_COBERTURA
                or set(filtros) - {"municipio", "fecha_actividad", "cerca_de"}):
            return local
        from resolver_pagina import FaltaClave

        try:
            externo = self.web.buscar(peticion, filtros, tipos_rechazados, **exclusiones)
        except FaltaClave:
            return local
        return local if externo.motivo == "no_encontrado" else externo

    def vigente(self, propuesta, filtros):
        origen = self.web if propuesta.tipo.startswith(PREFIJO_WEB) else self.catalogo
        return origen.vigente(propuesta, filtros)


class LocalizadorCompuesto:
    def __init__(self, web, catalogo):
        self.web, self.catalogo = web, catalogo

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        origen = self.web if propuesta.tipo.startswith(PREFIJO_WEB) else self.catalogo
        return origen.localizar(propuesta)
