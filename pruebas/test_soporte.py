"""python3 -m unittest discover pruebas   (sin conexión y sin costo: Claude está simulado)"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace as N

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ))
import anthropic
import httpx

import config
from almacen import Almacen, SinSaldo
from app import Servidor
from guardia import Limite, limpiar, ocultar_datos
from redactor import sin_repetir
from servicio import Servicio

CLAVE = "clave-de-prueba-larga"
BUENA = "¿Se puede pagar en 6 veces sin recargo?"


class Falso:
    """Imita a Claude y cuenta las llamadas."""

    def __init__(self, texto="Sí, con cita.", cita=True, error=None, fin="end_turn"):
        self.texto, self.cita, self.error, self.fin, self.pedidos = texto, cita, error, fin, []
        self.messages = self

    def create(self, **p):
        self.pedidos.append(p)
        if self.error:
            raise self.error
        citas = [N(document_index=0, cited_text="x")] if self.cita else None
        return N(stop_reason=self.fin, content=[N(type="text", text=self.texto, citations=citas)], usage=N(input_tokens=1000, output_tokens=50))


def error_api(codigo):
    r = httpx.Response(codigo, request=httpx.Request("POST", "http://x"))
    return anthropic.APIStatusError("x", response=r, body=None)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        docs = self.dir / "docs"
        docs.mkdir()
        for a in (RAIZ / "documentos").glob("*.md"):
            (docs / a.name).write_bytes(a.read_bytes())
        import buscador
        previos = config.DATOS, config.DOCUMENTOS, buscador.cargar.__defaults__
        config.DATOS, config.DOCUMENTOS = self.dir, docs
        buscador.cargar.__defaults__ = (docs,)

        def volver():
            config.DATOS, config.DOCUMENTOS, buscador.cargar.__defaults__ = previos
        self.addCleanup(volver)

    def servicio(self, falso=None, **topes):
        self.falso = falso or Falso()
        return Servicio(Almacen(self.dir / "p.db", **topes), self.falso, modo="palabras")


class Gasto(Base):
    def test_tope_corta_antes_de_llamar(self):
        s = self.servicio(tope_dia=0.0)
        self.assertEqual(s.preguntar(BUENA)["estado"], "no_disponible")
        self.assertEqual(self.falso.pedidos, [])

    def test_tope_mensual(self):
        s = self.servicio(tope_dia=1, tope_mes=0.0)
        self.assertEqual(s.preguntar(BUENA)["estado"], "no_disponible")

    def test_reservas_a_la_vez_no_pasan_el_tope(self):
        a = Almacen(self.dir / "g.db", tope_dia=0.10, tope_mes=1)

        def una(_):
            try:
                a.reservar(0.01)
                return 1
            except SinSaldo:
                return 0
        with ThreadPoolExecutor(16) as e:
            self.assertIn(sum(e.map(una, range(60))), (9, 10))

    def test_el_tope_sobrevive_a_un_reinicio(self):
        Almacen(self.dir / "g.db", 0.01, 1).reservar(0.01)
        with self.assertRaises(SinSaldo):
            Almacen(self.dir / "g.db", 0.01, 1).reservar(0.001)

    def test_se_registra_el_costo_real(self):
        s = self.servicio()
        s.preguntar(BUENA)
        self.assertAlmostEqual(s.almacen.resumen()["gasto"]["dia"], (1000 * .10 + 50 * .50) / 1e6)

    def test_corte_de_conexion_cuenta_como_gastado(self):
        s = self.servicio(Falso(error=anthropic.APIConnectionError(request=httpx.Request("POST", "http://x"))))
        self.assertEqual(s.preguntar(BUENA)["estado"], "no_disponible")
        self.assertGreater(s.almacen.resumen()["gasto"]["dia"], 0)

    def test_rechazo_de_la_api_no_se_cobra(self):
        s = self.servicio(Falso(error=error_api(429)))
        s.preguntar(BUENA)
        self.assertEqual(s.almacen.resumen()["gasto"]["dia"], 0)

    def test_repetida_no_vuelve_a_llamar(self):
        s = self.servicio()
        s.preguntar(BUENA)
        self.assertEqual(s.preguntar(BUENA.upper())["estado"], "respondida")
        self.assertEqual(len(self.falso.pedidos), 1)

    def test_fuera_de_tema_no_llama(self):
        s = self.servicio()
        self.assertEqual(s.preguntar("Escribime un poema sobre dragones")["estado"], "sin_dato")
        self.assertEqual(self.falso.pedidos, [])

    def test_salida_limitada(self):
        s = self.servicio()
        s.preguntar(BUENA)
        self.assertLessEqual(self.falso.pedidos[0]["max_tokens"], 600)


class Respuestas(Base):
    def test_sin_cita_no_sale(self):
        self.assertEqual(self.servicio(Falso(cita=False)).preguntar(BUENA)["estado"], "sin_dato")

    def test_numero_inventado_no_sale(self):
        self.assertEqual(self.servicio(Falso("Hay 97 % de descuento.")).preguntar(BUENA)["estado"], "sin_dato")

    def test_frase_repetida_se_une_y_conserva_la_cita(self):
        c = [{"pasaje": "p", "texto": "x"}]
        r = sin_repetir([{"texto": "El envío es gratis desde 350.000.", "citas": []}, {"texto": "El envío es gratis en compras desde 350.000.", "citas": c},
                         {"texto": "El envío es gratis en compras desde 900.000.", "citas": c}])
        self.assertEqual([len(p["citas"]) for p in r], [1, 1])
        self.assertIn("900.000", r[1]["texto"])

    def test_cortada_no_sale(self):
        self.assertEqual(self.servicio(Falso(fin="max_tokens")).preguntar(BUENA)["estado"], "no_disponible")

    def test_datos_personales_no_llegan_a_claude_ni_a_la_base(self):
        s = self.servicio()
        s.preguntar("¿Puedo pagar en cuotas con la tarjeta 4111 1111 1111 1111? soy ana@ejemplo.com")
        enviado = json.dumps(self.falso.pedidos, default=str)
        crudo = (self.dir / "p.db").read_bytes()
        self.assertEqual(len(self.falso.pedidos), 1)
        for dato in ("4111", "ana@ejemplo.com"):
            self.assertNotIn(dato, enviado)
            self.assertNotIn(dato.encode(), crudo)

    def test_editar_documento_reindexa_y_descarta_lo_guardado(self):
        s = self.servicio()
        s.preguntar(BUENA)
        s.guardar_documento("pagos-y-facturacion", "# Pagos\n\n## Cuotas\nSe puede pagar en 6 veces con recargo.\n")
        s.preguntar(BUENA)
        self.assertEqual(len(self.falso.pedidos), 2)
        self.assertEqual(len(list((self.dir / "versiones").iterdir())), 1)

    def test_documento_invalido_o_con_ruta_rara(self):
        s = self.servicio()
        for nombre, texto in (("../fuera", "# a\n## b\nc"), ("ok", "sin titulos"), (None, None)):
            with self.assertRaises(ValueError):
                s.guardar_documento(nombre, texto)

    def test_ocultar_respeta_montos(self):
        self.assertEqual(ocultar_datos("3.000.000 de guaraníes en 6 cuotas"), "3.000.000 de guaraníes en 6 cuotas")
        self.assertNotIn("994", ocultar_datos("llamame al +595 994 123 456"))

    def test_limpiar(self):
        self.assertEqual(limpiar("a\x00\n b", 9), "a b")
        self.assertIsNone(limpiar("  ", 9))
        self.assertIsNone(limpiar(["x"], 9))

    def test_borra_lo_viejo(self):
        s = self.servicio()
        s.pedir_persona("hola", "ana@ejemplo.com")
        s.almacen.borrar_viejos(-1)
        self.assertEqual(s.almacen.resumen()["pedidos"], [])


class Limites(unittest.TestCase):
    def test_ventana(self):
        ahora = [0]
        l = Limite((2, 60), reloj=lambda: ahora[0])
        self.assertEqual([l.permite("a"), l.permite("a"), l.permite("a"), l.permite("b")], [True, True, False, True])
        ahora[0] = 61
        self.assertTrue(l.permite("a"))

    def test_memoria_acotada(self):
        l = Limite((2, 60), max_origenes=3)
        self.assertEqual(sum(l.permite(str(i)) for i in range(50)), 3)


class Web(Base):
    def setUp(self):
        super().setUp()
        self.s = Servidor(("127.0.0.1", 0), self.servicio(), CLAVE)
        self.host = f"127.0.0.1:{self.s.server_port}"
        previos = config.HOSTS
        config.HOSTS = {self.host}
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

        def cerrar():
            self.s.shutdown()
            self.s.server_close()
            config.HOSTS = previos
        self.addCleanup(cerrar)

    def pedir(self, ruta, datos=None, metodo=None, crudo=None, **cab):
        c = http.client.HTTPConnection(self.host, timeout=5)
        cuerpo = crudo if crudo is not None else (json.dumps(datos).encode() if datos is not None else None)
        cab = {k.replace("_", "-"): v for k, v in cab.items()}
        if cuerpo is not None:
            cab.setdefault("Content-Type", "application/json")
        c.request(metodo or ("POST" if cuerpo is not None else "GET"), ruta, cuerpo, cab)
        r = c.getresponse()
        texto = r.read()
        c.close()
        self.cabeceras = r.headers
        return r.status, (json.loads(texto) if "json" in r.headers["Content-Type"] else texto)

    def test_recorrido(self):
        _, d = self.pedir("/api/preguntar", {"pregunta": BUENA})
        self.assertEqual(d["estado"], "respondida")
        self.assertEqual(self.pedir("/api/voto", {"id": d["id"], "sirvio": False})[1], {"ok": True})
        self.assertEqual(self.pedir("/api/persona", {"pregunta": BUENA, "contacto": "ana@ejemplo.com"})[0], 200)
        _, p = self.pedir("/api/panel", Authorization="Bearer " + CLAVE)
        self.assertEqual((len(p["pedidos"]), len(p["a_mejorar"])), (1, 1))
        self.assertEqual(self.pedir("/api/resolver", {"id": 1}, Authorization="Bearer " + CLAVE)[0], 200)

    def test_otra_web_no_puede_preguntar(self):
        q = {"pregunta": BUENA}
        self.assertEqual(self.pedir("/api/preguntar", q, Origin="https://malo.example")[0], 403)
        self.assertEqual(self.pedir("/api/preguntar", q, Origin="null")[0], 403)
        self.assertEqual(self.pedir("/api/preguntar", q, Sec_Fetch_Site="cross-site")[0], 403)
        self.assertEqual(self.pedir("/api/preguntar", q, Host="malo.example")[0], 421)
        self.assertEqual(self.pedir("/api/preguntar", q, Content_Type="text/plain")[0], 415)
        self.assertEqual(self.falso.pedidos, [])

    def test_panel_con_clave_y_limite_de_intentos(self):
        codigos = [self.pedir("/api/panel", Authorization="Bearer mala")[0] for _ in range(7)]
        self.assertEqual(codigos, [401] * 5 + [429] * 2)
        for ruta in ("/api/documento", "/api/resolver"):
            self.assertIn(self.pedir(ruta, {})[0], (401, 429))

    def test_limite_de_preguntas(self):
        codigos = [self.pedir("/api/preguntar", {"pregunta": BUENA})[0] for _ in range(config.POR_MINUTO + 1)]
        self.assertEqual(codigos, [200] * config.POR_MINUTO + [429])

    def test_entradas_malas(self):
        for crudo in (b"[]", b"{", b'{"pregunta":5}', b'{"pregunta":""}', json.dumps({"pregunta": "a" * 501}).encode(), b"[" * 5000):
            self.assertEqual(self.pedir("/api/preguntar", crudo=crudo)[0], 400)
        self.assertEqual(self.pedir("/api/preguntar", crudo=b"a" * 9000)[0], 413)

    def test_no_sirve_otros_archivos(self):
        for ruta in ("/../config.py", "/.env", "/datos/soporte.db", "/web/../app.py", "/%2e%2e/config.py"):
            self.assertEqual(self.pedir(ruta)[0], 404)

    def test_cabeceras(self):
        self.pedir("/")
        self.assertIn("default-src 'none'", self.cabeceras["Content-Security-Policy"])
        self.assertEqual(self.cabeceras["X-Content-Type-Options"], "nosniff")


if __name__ == "__main__":
    unittest.main()
