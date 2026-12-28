"""Servidor web. python3 app.py y abrir http://127.0.0.1:8100 (panel en /panel)."""
import hmac
import json
import logging
import os
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import config
from guardia import Limite, limpiar
from servicio import Servicio

log = logging.getLogger("soporte")
ARCHIVOS = {
    "/": ("cliente.html", "text/html"), "/panel": ("panel.html", "text/html"),
    "/cliente.js": ("cliente.js", "text/javascript"), "/panel.js": ("panel.js", "text/javascript"),
    "/estilo.css": ("estilo.css", "text/css"),
}
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin", "Cache-Control": "no-store",
}


class Rechazo(Exception):
    def __init__(self, codigo, mensaje):
        self.codigo, self.mensaje = codigo, mensaje


def clave_del_panel():
    clave = os.environ.get("CLAVE_PANEL", "")
    if clave:
        if len(clave) < 16:
            raise SystemExit("CLAVE_PANEL necesita al menos 16 caracteres.")
        return clave
    archivo = config.DATOS / "clave-panel.txt"
    if not archivo.exists():
        config.DATOS.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(archivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(24))
    return archivo.read_text().strip()


class Pedido(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "soporte", "", 15

    def _enviar(self, codigo, tipo, cuerpo):
        self.send_response(codigo)
        for k, v in CABECERAS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, codigo, datos):
        self._enviar(codigo, "application/json", json.dumps(datos, ensure_ascii=False).encode())

    def _origen(self):
        if config.DETRAS_DE_PROXY:  # el último valor es el que agrega el proxy propio
            return self.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or self.client_address[0]
        return self.client_address[0]

    def _revisar_host(self):
        # Corta el DNS rebinding: otra web no puede hacerse pasar por este servidor.
        if self.headers.get("Host") not in config.HOSTS:
            raise Rechazo(421, "Dirección no permitida.")

    def _cuerpo(self, maximo):
        origen = self.headers.get("Origin")
        if origen is not None and urlsplit(origen).netloc not in config.HOSTS:
            raise Rechazo(403, "Origen no permitido.")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
            raise Rechazo(403, "Origen no permitido.")
        if self.headers.get_content_type() != "application/json":
            raise Rechazo(415, "Se espera JSON.")
        try:
            largo = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Rechazo(411, "Falta el tamaño.")
        if not 0 < largo <= maximo:
            self.close_connection = True
            raise Rechazo(413, "Pedido demasiado grande.")
        try:
            datos = json.loads(self.rfile.read(largo))
        except (ValueError, RecursionError):
            raise Rechazo(400, "JSON inválido.")
        if not isinstance(datos, dict):
            raise Rechazo(400, "JSON inválido.")
        return datos

    def _exigir_clave(self):
        s = self.server
        dada = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if hmac.compare_digest(dada.encode(), s.clave.encode()):
            return
        if not s.limite_clave.permite(self._origen()):
            raise Rechazo(429, "Demasiados intentos. Esperá unos minutos.")
        raise Rechazo(401, "Clave incorrecta.")

    def _atender(self, accion):
        try:
            self._revisar_host()
            accion(urlsplit(self.path).path)
        except Rechazo as e:
            self._json(e.codigo, {"error": e.mensaje})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception:
            log.exception("error interno")
            self._json(500, {"error": "Hubo un problema. Probá de nuevo."})

    def do_GET(self):
        self._atender(self._get)

    def do_POST(self):
        self._atender(self._post)

    def _get(self, ruta):
        if ruta in ARCHIVOS:
            nombre, tipo = ARCHIVOS[ruta]
            return self._enviar(200, tipo, (config.BASE / "web" / nombre).read_bytes())
        if ruta == "/salud":
            return self._json(200, {"ok": True})
        if ruta == "/api/panel":
            self._exigir_clave()
            s = self.server.servicio
            return self._json(200, s.almacen.resumen() | {"documentos": s.documentos(), "modelo": config.MODELO})
        raise Rechazo(404, "No existe.")

    def _post(self, ruta):
        s = self.server
        if ruta in ("/api/documento", "/api/resolver"):
            self._exigir_clave()
            d = self._cuerpo(500_000)
            if ruta == "/api/resolver":
                if type(d.get("id")) is not int or not s.servicio.almacen.resolver(d["id"]):
                    raise Rechazo(404, "Ese pedido no existe.")
            else:
                try:
                    s.servicio.guardar_documento(d.get("nombre"), d.get("texto"))
                except ValueError as e:
                    raise Rechazo(400, str(e))
            return self._json(200, {"ok": True})
        if ruta not in ("/api/preguntar", "/api/voto", "/api/persona"):
            raise Rechazo(404, "No existe.")
        d = self._cuerpo(8_000)
        limite = s.limite_preguntas if ruta == "/api/preguntar" else s.limite_otros
        if not limite.permite(self._origen()):
            raise Rechazo(429, "Hiciste muchas consultas seguidas. Probá más tarde.")
        if ruta == "/api/voto":
            if not isinstance(d.get("id"), str) or type(d.get("sirvio")) is not bool:
                raise Rechazo(400, "Voto inválido.")
            return self._json(200, {"ok": s.servicio.almacen.votar(d["id"], d["sirvio"])})
        pregunta = limpiar(d.get("pregunta"), 500)
        if not pregunta:
            raise Rechazo(400, "Escribí una pregunta de hasta 500 caracteres.")
        if ruta == "/api/preguntar":
            return self._json(200, s.servicio.preguntar(pregunta))
        contacto = limpiar(d.get("contacto"), 120)
        if not contacto or len(contacto) < 6:
            raise Rechazo(400, "Dejá un correo o teléfono para responderte.")
        self._json(200, {"numero": s.servicio.pedir_persona(pregunta, contacto)})

    def log_message(self, formato, *args):
        # Ruta y código, sin preguntas ni direcciones.
        log.info("%s %s %s", self.command, urlsplit(self.path).path[:80], args[1] if len(args) > 1 else "")


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    MAX_CONEXIONES = 64

    def __init__(self, direccion, servicio, clave):
        super().__init__(direccion, Pedido)
        self.servicio, self.clave = servicio, clave
        self.limite_preguntas = Limite((config.POR_MINUTO, 60), (config.POR_DIA, 86400))
        self.limite_otros = Limite((10, 60), (50, 86400))
        self.limite_clave = Limite((5, 300))
        self.conexiones = threading.BoundedSemaphore(self.MAX_CONEXIONES)

    def process_request(self, pedido, direccion):
        if not self.conexiones.acquire(blocking=False):
            return self.shutdown_request(pedido)
        try:
            super().process_request(pedido, direccion)
        except BaseException:
            self.conexiones.release()
            raise

    def process_request_thread(self, pedido, direccion):
        try:
            super().process_request_thread(pedido, direccion)
        finally:
            self.conexiones.release()


def limpieza(almacen, espera=86400):
    almacen.borrar_viejos(config.DIAS_GUARDADO)
    t = threading.Timer(espera, limpieza, (almacen, espera))
    t.daemon = True
    t.start()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    os.umask(0o077)
    servicio = Servicio()
    limpieza(servicio.almacen)
    servidor = Servidor((config.ESCUCHA, config.PUERTO), servicio, clave_del_panel())
    log.info("modelo %s, tope %.2f USD por día y %.2f por mes, búsqueda %s, puerto %d",
             config.MODELO, config.TOPE_DIA, config.TOPE_MES, servicio.buscador.modo, config.PUERTO)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
