"""Arma los datos de la página de muestra (docs/) con los documentos y las respuestas de la prueba.

La página no llama a Claude ni a ningún servidor. Correr de nuevo si cambian los documentos.
"""
import json
import shutil

from config import BASE

leer = lambda n: json.loads((BASE / "evaluacion" / f"{n}.json").read_text(encoding="utf-8"))
esperado = {c["pregunta"]: c.get("esperado", []) for n in ("desarrollo", "control") for c in leer(n)}
guardadas = {r["pregunta"]: {"estado": r["estado"], "respuesta": r["respuesta"].strip(), "pasajes": esperado[r["pregunta"]]}
             for r in leer("respuestas") if r["pregunta"] in esperado}
documentos = {a.stem: a.read_text(encoding="utf-8") for a in sorted((BASE / "documentos").glob("*.md"))}
(BASE / "docs" / "datos.json").write_text(json.dumps({"documentos": documentos, "guardadas": guardadas}, ensure_ascii=False, indent=1), encoding="utf-8")
shutil.copy(BASE / "web" / "estilo.css", BASE / "docs" / "estilo.css")
