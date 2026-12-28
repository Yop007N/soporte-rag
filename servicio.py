"""El recorrido de una consulta, sin nada de web: por eso se prueba fácil."""
import hashlib
import logging
import os
import re
import secrets
import threading

import config
from almacen import Almacen, SinSaldo
from buscador import Buscador
from guardia import limpiar, ocultar_datos
from redactor import Redactor, SinRedaccion

log = logging.getLogger("soporte")
MAX_DOCUMENTO = 100_000


class Servicio:
    def __init__(self, almacen=None, cliente=None, modo="auto"):
        self.modo = modo
        self.almacen = almacen or Almacen()
        self.redactor = Redactor(self.almacen, cliente)
        self.buscador = Buscador(modo)
        self.traba = threading.Lock()

    def preguntar(self, cruda):
        """estado: respondida | sin_dato | no_disponible"""
        pregunta = ocultar_datos(cruda)
        buscador = self.buscador
        id = secrets.token_urlsafe(12)
        pasajes = buscador.buscar(pregunta, filtrar=True)
        partes, estado = None, "sin_dato"
        if pasajes:
            clave = hashlib.sha256("\0".join([buscador.version, config.MODELO, pregunta.lower().strip(" ¿?¡!.")]).encode()).hexdigest()
            partes = self.almacen.guardada(clave)
            if partes is None:
                try:
                    partes = self.redactor.redactar(pregunta, pasajes)
                    if partes:
                        self.almacen.guardar(clave, partes)
                except SinSaldo:
                    log.warning("tope de gasto alcanzado")
                    estado = "no_disponible"
                except SinRedaccion as e:
                    log.warning("sin redacción: %s", e)
                    estado = "no_disponible"
        if partes:
            estado = "respondida"
        self.almacen.anotar(id, pregunta, estado)
        citados = {c["pasaje"] for p in partes or [] for c in p["citas"]}
        fuentes = [vars(p) for p in pasajes if p.id in citados]
        if estado == "no_disponible":  # sin Claude, igual se muestran los textos encontrados
            fuentes = [vars(p) for p in pasajes[:2]]
        return {"id": id, "estado": estado, "partes": partes or [], "fuentes": fuentes}

    def pedir_persona(self, pregunta, contacto):
        return self.almacen.pedir_persona(ocultar_datos(pregunta), contacto)

    # --- documentos, desde el panel ---
    def _ruta(self, nombre):
        if not isinstance(nombre, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", nombre):
            raise ValueError("El nombre lleva solo minúsculas, números y guiones.")
        return config.DOCUMENTOS / f"{nombre}.md"

    def documentos(self):
        return {a.stem: a.read_text(encoding="utf-8") for a in sorted(config.DOCUMENTOS.glob("*.md"))}

    def guardar_documento(self, nombre, texto):
        """Escribe, reindexa y, si el resultado no sirve, vuelve a la versión anterior."""
        ruta = self._ruta(nombre)
        if not isinstance(texto, str) or len(texto) > MAX_DOCUMENTO or not re.search(r"^# \S", texto, re.M) or not re.search(r"^## \S", texto, re.M):
            raise ValueError("El documento necesita un título (# …) y al menos una sección (## …).")
        with self.traba:
            anterior = ruta.read_bytes() if ruta.exists() else None
            if anterior is not None:
                copias = config.DATOS / "versiones"
                copias.mkdir(mode=0o700, parents=True, exist_ok=True)
                (copias / f"{nombre}-{hashlib.sha256(anterior).hexdigest()[:12]}.md").write_bytes(anterior)
            temporal = ruta.with_suffix(".tmp")
            temporal.write_text(texto, encoding="utf-8")
            os.replace(temporal, ruta)
            try:
                self.buscador = Buscador(self.modo)
            except Exception:
                ruta.write_bytes(anterior) if anterior is not None else ruta.unlink()
                raise


__all__ = ["Servicio", "limpiar"]
