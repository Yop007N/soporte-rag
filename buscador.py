"""Trocea los documentos y encuentra los pasajes que sirven para una pregunta.

Combina dos búsquedas: por palabras (BM25) y por significado (embeddings).
Si el modelo de embeddings no está en modelo/, funciona solo por palabras.
"""
import hashlib
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from config import BASE, DOCUMENTOS

# Calibrados solo con evaluacion/desarrollo.json (ver README).
MIN_PALABRAS = 3.5
MIN_SIGNIFICADO = 0.82
VACIAS = set(
    "a al algo ante cada como con cual cuando cuanto cuanta cuantos de del desde donde el ella en es esa ese "
    "esta este hace hacen hago hasta hay la las le les lo los me mi mis muy no o para pero por puedo pueden que quien "
    "quiero se ser si sin sobre son su sus te tengo tiene tienen tu un una uno y ya yo".split()
)


@dataclass(frozen=True)
class Pasaje:
    id: str         # archivo#sección
    documento: str
    seccion: str
    texto: str


def cargar(carpeta=DOCUMENTOS):
    """Un pasaje por sección: así cada cita apunta a un lugar concreto."""
    pasajes = []
    for archivo in sorted(Path(carpeta).glob("*.md")):
        crudo = archivo.read_text(encoding="utf-8")
        titulo = re.search(r"^# (.+)$", crudo, re.M)
        titulo = titulo.group(1).strip() if titulo else archivo.stem
        for bloque in re.split(r"^## ", crudo, flags=re.M)[1:]:
            seccion, _, texto = bloque.partition("\n")
            pasajes.append(Pasaje(f"{archivo.stem}#{seccion.strip()}", titulo, seccion.strip(), texto.strip()))
    return pasajes


def palabras(texto):
    """Minúsculas, sin tildes, sin palabras vacías y recortadas a su raíz aproximada."""
    plano = unicodedata.normalize("NFD", texto.lower())
    plano = "".join(c for c in plano if unicodedata.category(c) != "Mn")
    return [p[:5] for p in re.findall(r"[a-z0-9]+", plano) if p not in VACIAS]


class PorPalabras:
    """BM25: pesa más las palabras raras y no premia los textos largos."""

    def __init__(self, textos, k1=1.5, b=0.75):
        self.docs = [Counter(palabras(t)) for t in textos]
        self.largos = [sum(d.values()) for d in self.docs]
        self.medio = sum(self.largos) / len(self.largos)
        self.k1, self.b = k1, b
        n = len(self.docs)
        apariciones = Counter(p for d in self.docs for p in d)
        self.idf = {p: math.log(1 + (n - c + 0.5) / (c + 0.5)) for p, c in apariciones.items()}

    def puntajes(self, pregunta):
        terminos = set(palabras(pregunta))
        salida = []
        for doc, largo in zip(self.docs, self.largos):
            norma = self.k1 * (1 - self.b + self.b * largo / self.medio)
            salida.append(sum(self.idf[t] * doc[t] * (self.k1 + 1) / (doc[t] + norma) for t in terminos if t in doc))
        return salida


class PorSignificado:
    """multilingual-e5-small en ONNX, corriendo en la propia máquina."""

    def __init__(self, textos, carpeta=BASE / "modelo"):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.tok = Tokenizer.from_file(str(carpeta / "tokenizer.json"))
        self.tok.enable_truncation(512)
        self.tok.enable_padding(pad_id=1, pad_token="<pad>")
        self.red = ort.InferenceSession(str(carpeta / "model_quantized.onnx"), providers=["CPUExecutionProvider"])
        self.entradas = {e.name for e in self.red.get_inputs()}
        self.matriz = self._vectores(["passage: " + t for t in textos])

    def _vectores(self, textos):
        np = self.np
        cod = self.tok.encode_batch(textos)
        ids = np.array([c.ids for c in cod], dtype=np.int64)
        mascara = np.array([c.attention_mask for c in cod], dtype=np.int64)
        datos = {"input_ids": ids, "attention_mask": mascara, "token_type_ids": np.zeros_like(ids)}
        salida = self.red.run(None, {k: v for k, v in datos.items() if k in self.entradas})[0]
        peso = mascara[..., None]
        v = (salida * peso).sum(1) / peso.sum(1)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def puntajes(self, pregunta):
        return (self.matriz @ self._vectores(["query: " + pregunta])[0]).tolist()


class Buscador:
    def __init__(self, modo="auto"):
        self.pasajes = cargar()
        if not self.pasajes:
            raise ValueError("No hay documentos con secciones (## título).")
        textos = [f"{p.documento}. {p.seccion}. {p.texto}" for p in self.pasajes]
        # Cambia cuando cambia cualquier documento: así no se reutilizan respuestas viejas.
        self.version = hashlib.sha256("\0".join(textos).encode()).hexdigest()[:16]
        hay_modelo = all((BASE / "modelo" / f).exists() for f in ("model_quantized.onnx", "tokenizer.json"))
        if modo == "auto":
            modo = "combinado" if hay_modelo else "palabras"
        self.modo = modo
        self.palabras = PorPalabras(textos) if modo in ("palabras", "combinado") else None
        self.significado = PorSignificado(textos) if modo in ("significado", "combinado") else None

    def puntajes(self, pregunta):
        return [(m.puntajes(pregunta) if m else None) for m in (self.palabras, self.significado)]

    def buscar(self, pregunta, k=4, filtrar=False):
        """Fusión por posición (RRF): suma 1/(60+puesto) de cada búsqueda.

        Con filtrar=True devuelve [] si nada se parece lo suficiente: esa pregunta no gasta tokens.
        """
        listas = self.puntajes(pregunta)
        if filtrar:
            alcanza = [max(p) >= m for p, m in zip(listas, (MIN_PALABRAS, MIN_SIGNIFICADO)) if p]
            if not any(alcanza):
                return []
        total = Counter()
        for pts in filter(None, listas):
            orden = sorted((i for i in range(len(pts)) if pts[i] > 0), key=lambda i: -pts[i])
            for puesto, i in enumerate(orden, 1):
                total[i] += 1 / (60 + puesto)
        return [self.pasajes[i] for i, _ in total.most_common(k)]
