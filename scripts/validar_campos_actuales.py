"""Comparación emparejada de la asignación de códigos. Sin valores de usuario."""

import csv
import json
import re
import sys
from pathlib import Path
from orquestador.gestor import Orquestador, Sesion, CODIGOS
from orquestador.dictado import ExtractorDictado
from orquestador.formularios import CampoPortal, clave


def propuesta(c):
    """Solo rótulos explícitos. Nunca inferir titularidad ni transferir un valor."""
    t = clave(c.etiqueta)
    if not c.obligatorio or not c.admite_dictado:
        return None
    if re.search(
        r"\b(representante|tutor|acompanante|emergencia|familiar|autorizado|responsable|menor|contacto alternativo)\b",
        t,
    ):
        return None
    if c.tipo == "text":
        persona = r"(?: del (?:alumno|participante|inscrito|solicitante|asistente|viajero|caminante|visitante)| de la persona (?:interesada|solicitante|usuaria))?"
        for patron, codigo in [
            (r"(?:nombre y apellidos|nombre completo)", "nombre_completo"),
            (r"(?:su )?nombre(?: de pila| propio)?", "nombre"),
            (r"(?:sus )?(?:dos )?apellidos", "apellidos"),
        ]:
            if re.fullmatch(patron + persona, t):
                return codigo
        return {
            "ciudad": "localidad",
            "domicilio habitual": "direccion",
            "c p del domicilio": "codigo_postal",
        }.get(t)
    if c.tipo == "number" and t == "anos cumplidos":
        return "edad"
    if c.tipo == "date" and t in (
        "fecha en que nacio",
        "fecha de nacimiento del alumno",
    ):
        return "fecha_nacimiento"
    return None


def evaluar(path, out, modelo=None):
    class Registrar:
        llamadas = 0
        completadas = 0

        def clasificar_campos(self, etiquetas, codigos):
            self.llamadas += 1
            r = modelo.clasificar_campos(etiquetas, codigos)
            self.completadas += 1
            return r

    respaldo = Registrar() if modelo else None
    g = Orquestador(None, None, extractor=ExtractorDictado(respaldo))
    resultados = []
    for linea in Path(path).read_text().splitlines():
        f = json.loads(linea)
        campos = f["estructura_esperada"]
        verdad = {x["id_campo"]: x["tipo_dato"] for x in f["esperado"]["campos"]}
        entradas = tuple(
            (x["etiqueta_web"] + ("*" if x["obligatorio"] else ""), x["tipo_html"])
            for x in campos
        )
        ses = Sesion()
        g._registrar_campos(ses, entradas)
        for x, e in zip(campos, entradas):
            if not x["obligatorio"]:
                continue
            c = CampoPortal.leer(e)
            v = verdad[x["id_campo"]]
            previo = g._codigo_campo(ses, c.rotulo)
            previo = previo if previo in CODIGOS else None
            nuevo = previo or propuesta(c)
            resultados.append(
                dict(
                    id=f["id"],
                    campo=x["id_campo"],
                    rotulo=c.etiqueta,
                    esperado=v,
                    admitido=v in CODIGOS,
                    actual=previo,
                    propuesta=nuevo,
                )
            )
    if respaldo and not (respaldo.llamadas == respaldo.completadas > 0):
        raise RuntimeError("Comprueba las llamadas al respaldo Qwen")
    out = Path(out)
    with out.with_suffix(".csv").open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=resultados[0], lineterminator="\n")
        w.writeheader()
        w.writerows(resultados)
    resumen = dict(
        formularios=len(Path(path).read_text().splitlines()),
        obligatorios=len(resultados),
        admitidos=sum(x["admitido"] for x in resultados),
        lotes_respaldo=respaldo.llamadas if respaldo else 0,
    )
    for k in ["actual", "propuesta"]:
        resumen[k] = dict(
            aciertos=sum(x[k] == x["esperado"] for x in resultados),
            asignaciones_incorrectas=sum(
                x[k] is not None and x[k] != x["esperado"] for x in resultados
            ),
            sin_codigo=sum(x[k] is None for x in resultados),
        )
    out.with_suffix(".json").write_text(json.dumps(resumen, indent=2))
    print(out.name, resumen)


if __name__ == "__main__":
    modelo = None
    if "--qwen" in sys.argv:
        from orquestador.qwen import ModeloQwen, RespaldoQwen

        modelo = RespaldoQwen(ModeloQwen(dispositivo="cuda", dictado=True))
    for suf, nombre in [("_ampliada", "ampliado"), ("", "piloto")]:
        evaluar(
            "datasets/formularios/formularios_evaluacion" + suf + ".jsonl",
            Path(sys.argv[1]) / (nombre + ("_qwen" if modelo else "_reglas")),
            modelo,
        )
