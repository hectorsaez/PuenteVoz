"""Adaptadores de los modelos seleccionados; la carga se realiza al instanciarlos."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .gestor import Prediccion, Propuesta, ResultadoBusqueda, ResultadoLocalizacion


INTENCIONES = {
    "solicitar_actividad", "proporcionar_preferencia", "aceptar_actividad",
    "rechazar_actividad", "proporcionar_dato", "confirmar_dato", "corregir_dato",
    "autorizar_almacenamiento", "rechazar_almacenamiento", "autorizar_uso_datos",
    "rechazar_uso_datos", "cancelar_proceso", "intencion_desconocida",
}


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

    def clasificar(self, texto: str, contexto: str) -> Prediccion:
        # Misma entrada por pares y longitud máxima del benchmark de BETO.
        entrada = self.tokenizador(contexto, texto, truncation=True, max_length=128,
                                   return_tensors="pt").to(self.dispositivo)
        with self.torch.inference_mode():
            probs = self.modelo(**entrada).logits.softmax(-1)[0]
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
    "municipio", "centro_id", "centro", "fecha_actividad", "edad",
    "precio_maximo", "modalidad", "horario", "accesibilidad",
}


class RecomendadorE5:
    """Adapta el índice existente y aplica umbral, margen y disponibilidad.

    La referencia semántica puede incluir convocatorias cerradas (contraste
    entre tipos), pero una propuesta y su aceptación requieren una oferta
    compatible y abierta. No se fuerza una actividad distinta por ser la única
    disponible. Esta política integrada requiere una evaluación independiente.
    """

    def __init__(self, motor: Any, calibracion: Calibracion, *, reloj: Callable[[], date] = date.today):
        if motor.backend != "e5":
            raise ValueError("El orquestador espera el modelo seleccionado E5-small.")
        self.motor = motor
        self.calibracion = calibracion
        self.reloj = reloj
        self.reglas = _cargar_motor_local()

    @classmethod
    def desde_catalogo(cls, ruta: str | Path, calibracion: Calibracion, *,
                       reloj: Callable[[], date] = date.today,
                       modelo_e5_local: str | Path | None = None) -> RecomendadorE5:
        reglas = _cargar_motor_local()
        motor = reglas.Recomendador(reglas.cargar_catalogo(ruta), backend="e5",
                                     modelo_e5_local=modelo_e5_local)
        return cls(motor, calibracion, reloj=reloj)

    def _fuente_permitida(self, a: dict[str, Any]) -> bool:
        url = urlparse(a.get("url_fuente") or "")
        return (a.get("origen") == "web" and a.get("fuente_validada") is True
                and bool(a.get("fecha_verificacion"))
                and url.scheme == "https" and url.hostname in self.reglas.DOMINIOS_PROTOTIPO)

    def buscar(self, peticion: str, filtros: dict[str, Any],
               tipos_rechazados: set[str]) -> ResultadoBusqueda:
        if set(filtros) - FILTROS_IMPLEMENTADOS:
            return ResultadoBusqueda(None, "restriccion_no_soportada")
        if not peticion.strip():
            return ResultadoBusqueda(None, "peticion_vacia")
        hoy = self.reloj()
        disponibles = [
            a for a in self.motor.actividades
            if a.get("actividad_tipo_id") not in tipos_rechazados
            and self.reglas.compatible(a, filtros, permitir_pruebas=False, fecha_referencia=hoy)
        ]
        ids_disponibles = {a["id"] for a in disponibles}
        puntuaciones = self.motor.puntuar(peticion)
        if len(puntuaciones) != len(self.motor.actividades):
            return ResultadoBusqueda(None, "puntuaciones_invalidas")
        referencia = []
        for a, score in zip(self.motor.actividades, puntuaciones):
            tipo = a.get("actividad_tipo_id")
            if not tipo or tipo in tipos_rechazados or not self._fuente_permitida(a):
                continue
            if not self.reglas.compatible_ubicacion(a, filtros):
                continue
            score = float(score)
            if not math.isfinite(score):
                return ResultadoBusqueda(None, "puntuaciones_invalidas")
            referencia.append((score, a))
        referencia.sort(key=lambda t: -t[0])
        if not referencia:
            return ResultadoBusqueda(None, "sin_referencia" if disponibles else "sin_oferta_disponible")
        tipo_top = referencia[0][1]["actividad_tipo_id"]
        # No se ofrece una actividad alternativa simplemente porque la
        # actividad solicitada esté cerrada. Se respeta el tipo mejor puntuado.
        opciones = [(score, a) for score, a in referencia
                    if a["actividad_tipo_id"] == tipo_top and a["id"] in ids_disponibles]
        if not opciones:
            mejor_score, mejor = referencia[0]
            siguiente = next((v for v, a in referencia if a["actividad_tipo_id"] != tipo_top), None)
            # Solo informar de un plazo concreto cuando la identificación semántica
            # del tipo de actividad supera los controles de confianza.
            if siguiente is not None and mejor_score >= self.calibracion.umbral and mejor_score - siguiente >= self.calibracion.margen:
                ofertas_tipo = [a for _, a in referencia if a["actividad_tipo_id"] == tipo_top]
                try:
                    if all(a.get("fecha_apertura_inscripcion") and hoy < date.fromisoformat(a["fecha_apertura_inscripcion"]) for a in ofertas_tipo):
                        return ResultadoBusqueda(None, "plazo_no_abierto")
                    if all(a.get("fecha_limite_inscripcion") and hoy > date.fromisoformat(a["fecha_limite_inscripcion"]) for a in ofertas_tipo):
                        return ResultadoBusqueda(None, "plazo_cerrado")
                except ValueError:
                    pass
            return ResultadoBusqueda(None, "mejor_tipo_no_disponible" if disponibles else "sin_oferta_disponible")
        score, a = opciones[0]
        siguiente = next((v for v, otro in referencia
                          if otro["actividad_tipo_id"] != tipo_top), None)
        margen = score - siguiente if siguiente is not None else 0.0
        if score < self.calibracion.umbral or margen < self.calibracion.margen:
            return ResultadoBusqueda(None, "abstencion_semantica")
        return ResultadoBusqueda(
            Propuesta(a["id"], tipo_top, a["nombre"], a.get("centro_nombre"),
                      a.get("fecha_inicio"), a["url_fuente"], a.get("url_tramite"), score),
            "propuesta",
        )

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


class LocalizadorCatalogo:
    """Puente con resolver_pagina: transmite únicamente la ficha pública aceptada."""

    def __init__(self, resolver=None):
        if resolver is None:
            from resolver_pagina import resolver_actividad_catalogo
            resolver = resolver_actividad_catalogo
        self.resolver = resolver

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        from resolver_pagina.catalogo import DOMINIOS
        from resolver_pagina.web import url_autorizada

        resultado = self.resolver(propuesta.nombre, propuesta.url_fuente, propuesta.url_tramite)
        url = resultado.get("url")
        if resultado.get("accion") != "mostrar_portal" or not url or not url_autorizada(url, DOMINIOS):
            return ResultadoLocalizacion(None, resultado.get("motivo", "portal_no_verificado"))
        return ResultadoLocalizacion(url, "portal_localizado")


PREFIJO_WEB = "web:"


class RecomendadorWeb:
    """Vía principal: busca en internet con `resolver_pagina` la página del evento pedido.

    La propuesta lleva como `tipo` e `id` la URL, de modo que rechazarla excluye
    solo esa página. Como el buscador devuelve un único resultado, tras un rechazo
    la misma URL no se vuelve a ofrecer. Los errores (claves, red, API) se propagan.
    """

    def __init__(self, resolver=None):
        if resolver is None:
            from resolver_pagina import resolver_pagina
            resolver = resolver_pagina
        self.resolver = resolver

    def buscar(self, peticion: str, filtros: dict[str, Any],
               tipos_rechazados: set[str]) -> ResultadoBusqueda:
        if not peticion.strip():
            return ResultadoBusqueda(None, "peticion_vacia")
        r = self.resolver(peticion, ciudad_por_defecto=filtros.get("municipio"))
        accion, url = r.get("accion"), r.get("url")
        if accion == "plazo_cerrado":
            return ResultadoBusqueda(None, "plazo_cerrado")
        if accion not in ("enviar", "confirmar") or urlparse(url or "").scheme not in ("http", "https"):
            return ResultadoBusqueda(None, "no_encontrado")
        tipo = PREFIJO_WEB + url
        if tipo in tipos_rechazados:
            return ResultadoBusqueda(None, "no_encontrado")
        ent = r.get("entidad") or {}
        return ResultadoBusqueda(
            Propuesta(tipo, tipo, r.get("titulo") or ent.get("evento") or url, None,
                      ent.get("fecha"), url, r.get("url_inscripcion") or url,
                      float(r.get("confianza", 0.0)),
                      ent.get("tipo") == "tramite_administrativo"),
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
        return ResultadoLocalizacion(url, "portal_localizado")


class RecomendadorCompuesto:
    """Prueba primero la web y, solo si no encuentra nada, el catálogo de respaldo."""

    def __init__(self, principal, respaldo):
        self.principal, self.respaldo = principal, respaldo

    def buscar(self, peticion, filtros, tipos_rechazados):
        r = self.principal.buscar(peticion, filtros, tipos_rechazados)
        if r.propuesta is not None or r.motivo == "plazo_cerrado":
            return r
        return self.respaldo.buscar(peticion, filtros, tipos_rechazados)

    def vigente(self, propuesta, filtros):
        origen = self.principal if propuesta.tipo.startswith(PREFIJO_WEB) else self.respaldo
        return origen.vigente(propuesta, filtros)


class LocalizadorCompuesto:
    def __init__(self, web, catalogo):
        self.web, self.catalogo = web, catalogo

    def localizar(self, propuesta: Propuesta) -> ResultadoLocalizacion:
        origen = self.web if propuesta.tipo.startswith(PREFIJO_WEB) else self.catalogo
        return origen.localizar(propuesta)
