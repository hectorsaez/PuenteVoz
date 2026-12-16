"""Inspección de formularios públicos en una sesión de navegador sin datos personales."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .catalogo import DOMINIO_VALENCIA, _palabras, es_formulario_directo
from extractor import clave
from .web import PLATAFORMAS, SUFIJOS_ADMIN, url_autorizada

GENERICAS = {"para", "mayores", "actividad", "actividades", "celebracion", "intergeneracional",
             "valencia", "inscripcion", "entradas", "programa", "ayuntamiento", "formulario"}
ABRIR = re.compile(r"^(?:inscribirme|inscribirse|apuntarme|abrir formulario|inscripción online|ver detalle)$", re.I)


def relacionado(nombre, texto):
    claves = _palabras(nombre) - GENERICAS
    return bool(claves) and len(claves & _palabras(texto)) >= min(len(claves), 2)


def permitido(url):
    host = urlparse(url).hostname or ""
    conocidos = (*DOMINIO_VALENCIA, *PLATAFORMAS, *SUFIJOS_ADMIN)
    return (any(host == d or host.endswith("." + d) for d in conocidos)
            and url_autorizada(url, frozenset({host})))


def coincide_sede(centro, texto):
    if not centro:
        return True
    sede = clave(centro)
    partes = (clave(parte) for parte in re.split(r"[\r\n|–—]|\s+-\s+", texto))
    return any(parte == sede or re.sub(r"^(?:centro(?: municipal)?(?: de mayores)?|sede|lugar) ", "", parte) == sede
               for parte in partes)


def campos_visibles(pagina, nombre, centro=None):
    candidatos = []
    for form in pagina.locator("form:visible").all():
        if form.locator("input[type=password]:visible").count():
            continue
        texto = form.inner_text()
        if not re.search(r"inscripci[oó]n|inscribirme|solicitud de inscripci[oó]n", texto, re.I):
            continue
        if re.search(r"comprobar estado|iniciar sesi[oó]n|recuperar contrase[ñn]a", texto, re.I):
            continue
        if not relacionado(nombre, texto) or not coincide_sede(centro, texto):
            continue
        etiquetas = form.locator("input:visible:not([type=hidden]), select:visible, textarea:visible").evaluate_all(
            r"""els => els.filter(e => !e.disabled && !e.readOnly &&
                !['submit','button','reset','image','search','password'].includes(e.type))
                .map(e => {
                  const referencias = (e.getAttribute('aria-labelledby') || '').split(/\s+/);
                  const etiqueta = (e.labels?.[0]?.innerText || e.getAttribute('aria-label') ||
                      referencias.map(id => document.getElementById(id)?.innerText || '').join(' ').trim() ||
                      e.getAttribute('placeholder') || ({email:'Correo electrónico',tel:'Teléfono'})[e.type] || '')
                      .replace(/\s+/g,' ').trim().slice(0,98);
                  const marca = /^\s*\*|\*\s*$/.test(etiqueta);
                  const rotulo = !/\b(?:no (?:obligatori[oa]|requerid[oa])|opcional)\s*\)?$/i.test(etiqueta) &&
                    /\b(?:obligatori[oa]|requerid[oa]|required)\s*\)?$/i.test(etiqueta);
                  const obligatorio = marca || rotulo || e.required || e.getAttribute('aria-required') === 'true' ||
                    e.labels?.[0]?.classList?.contains('required') || e.labels?.[0]?.classList?.contains('ui-state-required');
                  if (['checkbox','radio','file'].includes(e.type) && !obligatorio) return null;
                  const tipo = e.tagName === 'SELECT' ? 'select' : e.tagName === 'TEXTAREA' ? 'textarea' :
                    (['email','tel','number','date','checkbox','radio','file'].includes(e.type) ? e.type : 'text');
                  return etiqueta ? [obligatorio && !marca ? etiqueta + ' *' : etiqueta, tipo] : null;
                })
                .filter(Boolean)""")
        if etiquetas:
            candidatos.append(tuple(dict.fromkeys(tuple(c) for c in etiquetas)))
    return candidatos[0] if len(candidatos) == 1 else ()


def inspeccionar(nombre, url, *, centro=None):
    """Devuelve el destino, el nivel alcanzado y las etiquetas visibles de la inscripción."""
    destino = urlparse(url)
    if (es_formulario_directo(url) or
            (url_autorizada(url, DOMINIO_VALENCIA) and destino.path == "/apuntate-online/actividades.xhtml")):
        return url, "listado_municipal", ()
    if not permitido(url):
        return url, "solo_pagina", ()
    try:
        from playwright.sync_api import TimeoutError as TiempoAgotado, sync_playwright
    except ImportError:
        return url, "navegador_no_disponible", ()
    estado_error = "navegador_no_disponible"
    try:
        with sync_playwright() as pw:
            navegador = pw.chromium.launch()
            pagina = navegador.new_page(service_workers="block")
            pagina.set_default_timeout(4500)
            origen = urlparse(url).hostname

            def filtrar(ruta):
                req = ruta.request
                if url_autorizada(req.url, frozenset({origen})):
                    if req.method in {"GET", "HEAD"}:
                        return ruta.continue_()
                return ruta.abort()

            pagina.context.route("**/*", filtrar)
            estado_error = "portal_sin_respuesta"
            pagina.goto(url, wait_until="domcontentloaded", timeout=10000)
            estado_error = "formulario_no_verificado"
            for paso in range(2):
                if not url_autorizada(pagina.url, frozenset({origen})):
                    return url, "solo_pagina", ()
                campos = campos_visibles(pagina, nombre, centro)
                if campos:
                    return pagina.url, "formulario_verificado", campos
                if pagina.locator("input[type=password]:visible").count():
                    return url, "requiere_identificacion", ()
                enlaces = pagina.get_by_role("link", name=ABRIR)
                texto = pagina.locator("body").inner_text()
                if paso or enlaces.count() != 1 or not relacionado(nombre, texto) or not coincide_sede(centro, texto):
                    break
                href = enlaces.evaluate("a => a.href")
                if not url_autorizada(href, frozenset({origen})) or href == pagina.url:
                    break
                estado_error = "portal_sin_respuesta"
                pagina.goto(href, wait_until="domcontentloaded", timeout=10000)
                estado_error = "formulario_no_verificado"
            return url, "formulario_no_verificado", ()
    except TiempoAgotado:
        return url, "portal_sin_respuesta", ()
    except Exception:
        return url, estado_error, ()
