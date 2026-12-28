"""Mide si la búsqueda trae el pasaje correcto. No usa la API ni tiene costo.

python3 evaluar.py [desarrollo|control] [--detalle]
"""
import json
import sys

from buscador import Buscador
from config import BASE


def medir(preguntas, buscador):
    con = [p for p in preguntas if p["esperado"]]
    primero = entre4 = 0
    fallas = []
    for p in con:
        ids = [x.id for x in buscador.buscar(p["pregunta"], k=4)]
        primero += ids[:1] == p["esperado"][:1]
        if set(p["esperado"]) & set(ids):
            entre4 += 1
        else:
            fallas.append((p["pregunta"], ids[:1]))
    return len(con), primero, entre4, fallas


if __name__ == "__main__":
    juegos = [a for a in sys.argv[1:] if not a.startswith("--")] or ["desarrollo", "control"]
    modos = ["palabras"]
    if Buscador().modo == "combinado":
        modos += ["significado", "combinado"]
    for modo in modos:
        b = Buscador(modo)
        for juego in juegos:
            datos = json.loads((BASE / "evaluacion" / f"{juego}.json").read_text(encoding="utf-8"))
            n, uno, cuatro, fallas = medir(datos, b)
            print(f"{modo:12} {juego:11} primero {uno}/{n}   entre los 4 primeros {cuatro}/{n}")
            if "--detalle" in sys.argv:
                for q, trajo in fallas:
                    print("   falla:", q, "-> trajo", trajo)
