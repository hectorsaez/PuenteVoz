"""Compara los cuatro modelos con formularios vacíos, sin navegar ni enviar datos."""

import argparse
import gc
import importlib.util
import json
import os
import resource
import statistics
import subprocess
import sys
import time
from collections import Counter
from html import escape
from pathlib import Path

from generar_formularios import BASE, TIPOS, output_schema

MODELOS = {
    "schematron-3b": "inference-net/Schematron-3B",
    "nuextract3": "numind/NuExtract3",
    "nuextract-2b": "numind/NuExtract-2.0-2B",
    "nuextract-tiny": "numind/NuExtract-1.5-tiny",
}
SCHEMA = output_schema()
NATIVE_TEMPLATE = {"campos": [{"id_campo": "verbatim-string", "tipo_dato": list(TIPOS)}]}
TINY_TEMPLATE = {"campos": [{"id_campo": "", "tipo_dato": ""}]}
INSTRUCTIONS = (
    "Interpreta los controles del formulario, sin inventar ninguno. Por cada control, "
    "devuelve su id_campo exacto y exactamente uno de los tipos_dato definidos abajo. "
    "Si el significado es ambiguo, usa desconocido. No devuelvas valores de los usuarios, "
    "datos personales, decisiones de consentimiento ni texto adicional. "
    "El campo de aceptación de condiciones no equivale a consentimiento de privacidad; "
    "la autorización comercial es distinta de ambas.\n"
    + "\n".join(f"{key}: {value}" for key, value in TIPOS.items())
)


def load_dataset(path=None):
    with Path(path or BASE / "formularios_evaluacion.jsonl").open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def normalize_structure(html):
    """Obtiene hechos observables del HTML, no predice el significado del campo."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("script, style, template, noscript"):
        tag.decompose()
    fields = []
    seen = set()
    for control in soup.select("form input, form select, form textarea"):
        kind = control.get("type", "text").lower() if control.name == "input" else control.name
        if kind in {"hidden", "submit", "reset", "button", "image"}:
            continue
        if control.has_attr("disabled") or control.has_attr("hidden") or control.find_parent(attrs={"hidden": True}):
            continue
        if control.get("aria-hidden") == "true" or control.find_parent("fieldset", disabled=True):
            continue
        cid = control.get("id") or f"control_{len(fields) + 1:02}"
        if cid in seen:
            raise ValueError(f"Identificador duplicado: {cid}")
        seen.add(cid)
        name = control.get("name", "")
        explicit = soup.find("label", attrs={"for": cid}) if control.get("id") else None
        nested = control.find_parent("label")
        referred = [soup.find(id=x) for x in control.get("aria-labelledby", "").split()]
        referred_text = " ".join(x.get_text(" ", strip=True) for x in referred if x)
        label = (control.get("aria-label") or referred_text or
                 (explicit.get_text(" ", strip=True) if explicit else "") or
                 (nested.get_text(" ", strip=True) if nested else "") or
                 control.get("placeholder", ""))
        options = [opt.get_text(" ", strip=True) for opt in control.select("option")
                   if not opt.has_attr("disabled") and opt.get("value", opt.get_text(" ", strip=True)) != ""]
        fields.append({"id_campo": cid, "nombre_html": name, "etiqueta_web": label,
                       "tipo_html": kind, "obligatorio": control.has_attr("required"),
                       "opciones": options})
    return fields


def input_html(case):
    """Misma representación de controles para los cuatro candidatos."""
    markup = ["<form>", "<h2>" + escape(case["titulo"]) + "</h2>"]
    for f in normalize_structure(case["html"]):
        cid = escape(f["id_campo"], quote=True)
        name = escape(f["nombre_html"], quote=True)
        attrs = f'id="{cid}" name="{name}"' + (" required" if f["obligatorio"] else "")
        markup.append(f'<label for="{cid}">{escape(f["etiqueta_web"])}</label>')
        if f["tipo_html"] == "select":
            opts = "".join(f"<option>{escape(x)}</option>" for x in f["opciones"])
            markup.append(f"<select {attrs}>{opts}</select>")
        elif f["tipo_html"] == "textarea":
            markup.append(f"<textarea {attrs}></textarea>")
        else:
            markup.append(f'<input {attrs} type="{escape(f["tipo_html"], quote=True)}">')
    return "\n".join(markup + ["</form>"])


def normalized_output(case, predicted):
    """Enriquece la salida semántica con hechos extraídos determinísticamente."""
    lookup = {x["id_campo"]: x["tipo_dato"] for x in predicted["campos"]}
    return {"campos": [dict(f, tipo_dato=lookup.get(f["id_campo"], "desconocido"))
                        for f in normalize_structure(case["html"])]}


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Clave JSON duplicada: {key}")
        result[key] = value
    return result


def validate(raw):
    """Valida formato JSON estricto (sin reparación ni eliminación de Markdown)."""
    try:
        obj = json.loads(raw, object_pairs_hook=reject_duplicate_keys)
    except (ValueError, TypeError) as exc:
        return None, False, str(exc)
    if not isinstance(obj, dict) or set(obj) != {"campos"} or not isinstance(obj["campos"], list):
        return None, True, "Estructura raíz incorrecta"
    for item in obj["campos"]:
        if not isinstance(item, dict) or set(item) != {"id_campo", "tipo_dato"}:
            return None, True, "Objeto de campo incorrecto"
        if not isinstance(item["id_campo"], str) or not item["id_campo"]:
            return None, True, "ID incorrecto"
        if not isinstance(item["tipo_dato"], str) or item["tipo_dato"] not in TIPOS:
            return None, True, "Tipo no admitido"
    return obj, True, None


def score(case, raw):
    gold = {x["id_campo"]: x["tipo_dato"] for x in case["esperado"]["campos"]}
    pred, json_valid, error = validate(raw)
    predictions = pred["campos"] if pred is not None else []
    found = Counter(x["id_campo"] for x in predictions)
    grouped = {x["id_campo"]: x["tipo_dato"] for x in predictions}
    correct = {fid for fid, kind in gold.items() if found[fid] == 1 and grouped[fid] == kind}
    missing = set(gold) - set(found)
    extra = sum(n for fid, n in found.items() if fid not in gold)
    duplicates = sum(n - 1 for n in found.values() if n > 1)
    critical = {"dato_no_permitido", "consentimiento_privacidad", "consentimiento_comercial", "aceptar_condiciones"}
    critical_ids = {fid for fid, kind in gold.items() if kind in critical}
    return {
        "id": case["id"], "idioma": case["idioma"], "origen": case["origen"],
        "grupo": case.get("grupo", "piloto"),
        "json_valido": json_valid, "schema_valido": pred is not None,
        "error": error, "campos_esperados": len(gold), "campos_predichos": len(predictions),
        "campos_detectados": len(gold) - len(missing), "campos_correctos": len(correct),
        "campos_omitidos": len(missing), "campos_inventados": extra, "duplicados": duplicates,
        "formulario_exacto": pred is not None and len(correct) == len(gold) and not extra and not duplicates,
        "campos_criticos": len(critical_ids), "errores_criticos": len(critical_ids - correct),
        "por_etiqueta": {kind: {"total": sum(v == kind for v in gold.values()),
                              "correctos": sum(gold[fid] == kind for fid in correct)}
                        for kind in set(gold.values())},
        "salida_bruta": raw,
        "salida_normalizada": normalized_output(case, pred) if pred is not None and not extra and not duplicates else None,
    }


def aggregate(rows):
    def total(key):
        return sum(row[key] for row in rows)

    def ratio(a, b):
        return round(a / b, 5) if b else None

    labels = Counter()
    correct = Counter()
    for row in rows:
        for label, metrics in row["por_etiqueta"].items():
            labels[label] += metrics["total"]
            correct[label] += metrics["correctos"]
    return {
        "formularios": len(rows),
        "json_valido": ratio(total("json_valido"), len(rows)),
        "schema_valido": ratio(total("schema_valido"), len(rows)),
        "formularios_exactos": ratio(total("formulario_exacto"), len(rows)),
        "exactitud_semantica_global": ratio(total("campos_correctos"), total("campos_esperados")),
        "exactitud_semantica_detectados": ratio(total("campos_correctos"), total("campos_detectados")),
        "cobertura_campos": ratio(total("campos_detectados"), total("campos_esperados")),
        "campos_inventados": total("campos_inventados"),
        "tasa_campos_inventados": ratio(total("campos_inventados"), total("campos_predichos")),
        "campos_omitidos": total("campos_omitidos"),
        "duplicados": total("duplicados"),
        "errores_criticos": total("errores_criticos"),
        "campos_criticos": total("campos_criticos"),
        "exactitud_macro_etiquetas": round(statistics.mean(correct[k] / labels[k] for k in labels), 5) if labels else None,
        "por_etiqueta": {k: {"total": labels[k], "correctos": correct[k],
                             "exactitud": ratio(correct[k], labels[k])} for k in sorted(labels)},
    }


def self_test(dataset):
    assert dataset, "Dataset vacío"
    assert len({c["id"] for c in dataset}) == len(dataset), "IDs de formularios duplicados"
    for case in dataset:
        actual = [{k: v for k, v in field.items() if k != "nombre_html"}
                  for field in normalize_structure(case["html"])]
        assert actual == case["estructura_esperada"], (case["id"], actual)
        reference = score(case, json.dumps(case["esperado"], ensure_ascii=False))
        assert reference["formulario_exacto"]
    example = dataset[0]
    invalid = score(example, "no es JSON")
    assert not invalid["json_valido"] and invalid["campos_correctos"] == 0
    modified = json.loads(json.dumps(example["esperado"]))
    modified["campos"].pop()
    modified["campos"][0]["tipo_dato"] = "desconocido"
    modified["campos"].append({"id_campo": "f99", "tipo_dato": "email"})
    modified["campos"].append(dict(modified["campos"][1]))
    tested = score(example, json.dumps(modified))
    assert tested["campos_inventados"] == 1 and tested["duplicados"] == 1
    assert tested["campos_omitidos"] == 1 and not tested["formulario_exacto"]
    assert not score(example, '{"campos": [], "campos": []}')["json_valido"]
    return {"estado": "ok", "formularios_verificados": len(dataset),
            "campos_verificados": sum(len(x["esperado"]["campos"]) for x in dataset),
            "pruebas_negativas": "ok", "nota": "Verificación del evaluador con el gold, no evaluación de un modelo."}


class HFModel:
    def __init__(self, key, args):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, AutoModelForImageTextToText, AutoProcessor

        self.torch = torch
        self.key = key
        self.device = args.device
        if self.device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else (
                "mps" if torch.backends.mps.is_available() else "cpu")
        self.max_new_tokens = args.max_new_tokens
        repo = MODELOS[key]
        options = {"local_files_only": not args.descargar, "trust_remote_code": args.permitir_codigo_remoto}
        if args.cache_dir:
            options["cache_dir"] = args.cache_dir
        # No se ejecuta código Python remoto sin consentimiento explícito.
        use_image_model = key in {"nuextract3", "nuextract-2b"}
        loader = AutoModelForImageTextToText if use_image_model else AutoModelForCausalLM
        self.processor = (AutoProcessor if use_image_model else AutoTokenizer).from_pretrained(repo, **options)
        dtype = torch.float32 if self.device == "cpu" else torch.float16
        self.model = loader.from_pretrained(repo, dtype=dtype, **options).to(self.device).eval()

    def predict(self, case):
        rendered = input_html(case)
        doc = INSTRUCTIONS + "\n\nFormulario HTML:\n" + rendered
        processor = self.processor
        if self.key == "schematron-3b":
            messages = [
                {"role": "system", "content": "Extrae información en JSON válido."},
                {"role": "user", "content": INSTRUCTIONS + "\nJSON Schema:\n"
                 + json.dumps(SCHEMA, ensure_ascii=False) + "\nHTML:\n" + rendered},
            ]
            inputs = processor.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                                   return_dict=True, return_tensors="pt")
        elif self.key == "nuextract3":
            messages = [{"role": "user", "content": [{"type": "text", "text": doc}]}]
            inputs = processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=True,
                                                   return_dict=True, return_tensors="pt",
                                                   template=json.dumps(NATIVE_TEMPLATE, ensure_ascii=False),
                                                   enable_thinking=False)
        elif self.key == "nuextract-2b":
            messages = [{"role": "user", "content": doc}]
            prompt = processor.tokenizer.apply_chat_template(messages, tokenize=False,
                        template=json.dumps(NATIVE_TEMPLATE, ensure_ascii=False), add_generation_prompt=True)
            inputs = processor(text=[prompt], padding=True, return_tensors="pt")
        else:
            prompt = ("<|input|>\n### Template:\n" + json.dumps(TINY_TEMPLATE, indent=2)
                      + "\n### Text:\n" + doc + "\n\n<|output|>")
            inputs = processor(prompt, return_tensors="pt")
        inputs = inputs.to(self.device)
        with self.torch.inference_mode():
            ids = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False)
        generated = ids[:, inputs.input_ids.shape[1]:]
        return processor.batch_decode(generated, skip_special_tokens=True,
                                      clean_up_tokenization_spaces=False)[0].strip()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rss_mib():
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return usage / (1024 ** 2 if sys.platform == "darwin" else 1024)


def run_one(key, args, dataset):
    result = {"modelo": MODELOS[key], "estado": "pendiente", "evaluados": 0,
              "dataset": str(args.dataset)}
    output = Path(args.resultados) / f"{key}.json"
    write_json(output, result)
    missing = [p for p in ("torch", "transformers", "accelerate", "huggingface_hub", "PIL")
               if importlib.util.find_spec(p) is None]
    if missing:
        result.update(estado="bloqueado", motivo="Dependencias no instaladas: " + ", ".join(missing))
        write_json(output, result)
        return result
    try:
        started = time.perf_counter()
        model = HFModel(key, args)
        result["carga_segundos"] = round(time.perf_counter() - started, 3)
        result["device"] = model.device
    except Exception as exc:
        result.update(estado="bloqueado", motivo=f"{type(exc).__name__}: {exc}")
        write_json(output, result)
        return result
    rows = []
    for case in dataset:
        started = time.perf_counter()
        try:
            raw = model.predict(case)
            row = score(case, raw)
        except Exception as exc:
            row = score(case, "")
            row["error_inferencia"] = f"{type(exc).__name__}: {exc}"
        row["segundos"] = round(time.perf_counter() - started, 6)
        rows.append(row)
        result["evaluados"] = len(rows)
        result["estado"] = "en_curso"
        result["casos"] = rows
        write_json(output, result)
        print(f"{key} {len(rows)}/{len(dataset)} {row['segundos']:.2f}s", flush=True)
    errors = sum("error_inferencia" in row for row in rows)
    result.update(estado="completado" if not errors else ("fallido" if errors == len(rows) else "parcial"),
                  errores_inferencia=errors,
                  metricas=aggregate(rows),
                  metricas_por_idioma={lang: aggregate([r for r in rows if r["idioma"] == lang])
                                       for lang in sorted({r["idioma"] for r in rows})},
                  metricas_por_origen={source: aggregate([r for r in rows if r["origen"] == source])
                                      for source in sorted({r["origen"] for r in rows})},
                  metricas_por_grupo={group: aggregate([r for r in rows if r["grupo"] == group])
                                     for group in sorted({r["grupo"] for r in rows})},
                  latencia_mediana_segundos=round(statistics.median(r["segundos"] for r in rows), 4),
                  memoria_pico_rss_mib=round(rss_mib(), 2))
    # RSS excludes some GPU memory. Record actual CUDA allocated memory separately.
    if model.device == "cuda":
        result["memoria_gpu_pico_mib"] = round(model.torch.cuda.max_memory_allocated() / 1024 ** 2, 2)
    write_json(output, result)
    del model
    gc.collect()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", choices=["todos"] + list(MODELOS), default="todos")
    parser.add_argument("--verificar", action="store_true", help="Solo audita dataset y evaluador sin modelos.")
    parser.add_argument("--descargar", action="store_true", help="Permite descargar los modelos de HF.")
    parser.add_argument("--permitir-codigo-remoto", action="store_true",
                        help="Solo si el código del repositorio se revisó previamente.")
    parser.add_argument("--device", choices=["auto", "cpu", "mps", "cuda"], default="auto")
    parser.add_argument("--cache-dir", help="Ruta de la caché de modelos (opcional).")
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    parser.add_argument("--dataset", type=Path, default=BASE / "formularios_evaluacion.jsonl",
                        help="Archivo JSONL de evaluación.")
    parser.add_argument("--limite", type=int, default=None, help="Permite una prueba corta antes del benchmark.")
    parser.add_argument("--resultados", default=None)
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    if args.limite is None:
        args.limite = len(dataset)
    if not 1 <= args.limite <= len(dataset):
        parser.error(f"--limite debe estar entre 1 y {len(dataset)}")
    if args.resultados is None:
        default_pilot = (BASE / "formularios_evaluacion.jsonl").resolve()
        args.resultados = str(BASE / ("resultados" if args.dataset.resolve() == default_pilot
                                       else "resultados_" + args.dataset.stem))
    audit = self_test(dataset)
    if args.verificar:
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 0
    if args.modelo != "todos":
        result = run_one(args.modelo, args, dataset[:args.limite])
        print(json.dumps({k: v for k, v in result.items() if k != "casos"}, ensure_ascii=False, indent=2))
        return 0 if result["estado"] == "completado" else 2
    summary = {"auditoria": audit, "modelos": [], "limite": args.limite, "dataset": str(args.dataset)}
    # Cada modelo se carga en un proceso separado para liberar memoria al terminar.
    for key in MODELOS:
        command = [sys.executable, __file__, "--modelo", key, "--device", args.device,
                   "--limite", str(args.limite), "--max-new-tokens", str(args.max_new_tokens),
                   "--resultados", args.resultados, "--dataset", str(args.dataset)]
        if args.descargar:
            command.append("--descargar")
        if args.permitir_codigo_remoto:
            command.append("--permitir-codigo-remoto")
        if args.cache_dir:
            command.extend(["--cache-dir", args.cache_dir])
        completed = subprocess.run(command, check=False)
        output = Path(args.resultados) / f"{key}.json"
        if output.exists():
            report = json.loads(output.read_text(encoding="utf-8"))
            if completed.returncode and report["estado"] in {"pendiente", "en_curso"}:
                report.update(estado="interrumpido", motivo=f"Proceso terminado con código {completed.returncode}")
                write_json(output, report)
        else:
            report = {"modelo": MODELOS[key], "estado": "fallido", "evaluados": 0,
                      "motivo": f"Proceso terminado con código {completed.returncode}"}
        summary["modelos"].append({k: v for k, v in report.items() if k != "casos"})
        write_json(Path(args.resultados) / "resumen.json", summary)
    return 0 if all(x["estado"] == "completado" for x in summary["modelos"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
