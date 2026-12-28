"""Todo lo ajustable, por variables de entorno. Los valores de fábrica son los prudentes."""
import os
from pathlib import Path

BASE = Path(__file__).parent


def _n(nombre, defecto, tipo=float):
    return tipo(os.environ.get(nombre) or defecto)


DATOS = Path(os.environ.get("DATOS") or BASE / "datos")
DOCUMENTOS = Path(os.environ.get("DOCUMENTOS") or BASE / "documentos")
ESCUCHA = os.environ.get("ESCUCHA") or "127.0.0.1"
PUERTO = _n("PUERTO", 8100, int)
HOSTS = {h.strip() for h in (os.environ.get("HOSTS") or f"127.0.0.1:{PUERTO},localhost:{PUERTO}").split(",") if h.strip()}
DETRAS_DE_PROXY = os.environ.get("DETRAS_DE_PROXY") == "1"

# USD por millón de tokens (entrada, salida). Un modelo que no está acá no arranca: sin precio no hay tope.
PRECIOS = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0)}
MODELO = os.environ.get("MODELO_CLAUDE") or "claude-haiku-5-5"
MAX_TOKENS = _n("MAX_TOKENS", 600, int)
RAZONAR = os.environ.get("RAZONAR") == "1"  # solo Haiku: los otros modelos siempre razonan
TOPE_DIA = _n("TOPE_DIA_USD", 0.25)
TOPE_MES = _n("TOPE_MES_USD", 3)

POR_MINUTO = _n("PREGUNTAS_POR_MINUTO", 8, int)
POR_DIA = _n("PREGUNTAS_POR_DIA", 60, int)
A_LA_VEZ = _n("LLAMADAS_A_LA_VEZ", 3, int)
DIAS_GUARDADO = _n("DIAS_GUARDADO", 90, int)

if MODELO not in PRECIOS:
    raise SystemExit(f"Falta el precio de {MODELO} en config.py: sin precio no se puede aplicar el tope de gasto.")
