"""Límite de pedidos y limpieza de datos personales."""
import re
import threading
import time

CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
NUMERO_LARGO = re.compile(r"\+?\d(?:[ ()-]{0,2}\d){7,18}")  # tarjetas, teléfonos, documentos


def ocultar_datos(texto):
    """Se aplica antes de guardar la pregunta y antes de mandarla a Claude."""
    return NUMERO_LARGO.sub("[número oculto]", CORREO.sub("[correo oculto]", texto))


def limpiar(texto, maximo):
    """Devuelve el texto sin caracteres de control, o None si no sirve."""
    if not isinstance(texto, str):
        return None
    texto = "".join(c if c.isprintable() else " " for c in texto)
    texto = " ".join(texto.split())
    return texto if 1 <= len(texto) <= maximo else None


class Limite:
    """Máximo de pedidos por origen en cada ventana de tiempo. Vive en memoria."""

    def __init__(self, *ventanas, reloj=time.monotonic, max_origenes=10_000):
        self.ventanas = ventanas  # (cantidad, segundos)
        self.reloj, self.max_origenes = reloj, max_origenes
        self.vistos, self.traba = {}, threading.Lock()

    def permite(self, origen):
        ahora, mayor = self.reloj(), max(s for _, s in self.ventanas)
        with self.traba:
            if origen not in self.vistos and len(self.vistos) >= self.max_origenes:
                self.vistos = {o: t for o, t in self.vistos.items() if t and ahora - t[-1] < mayor}
                if len(self.vistos) >= self.max_origenes:
                    return False
            tiempos = [t for t in self.vistos.get(origen, []) if ahora - t < mayor]
            self.vistos[origen] = tiempos
            if any(sum(ahora - t < s for t in tiempos) >= n for n, s in self.ventanas):
                return False
            tiempos.append(ahora)
            return True
