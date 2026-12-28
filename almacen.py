"""SQLite: gasto, respuestas guardadas, consultas y pedidos para una persona."""
import json
import sqlite3
import time
from contextlib import contextmanager

import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS gasto(id INTEGER PRIMARY KEY, dia TEXT, usd REAL, entrada INT, salida INT, abierto INT);
CREATE INDEX IF NOT EXISTS gasto_dia ON gasto(dia);
CREATE TABLE IF NOT EXISTS guardadas(clave TEXT PRIMARY KEY, partes TEXT, cuando REAL);
CREATE TABLE IF NOT EXISTS consultas(id TEXT PRIMARY KEY, cuando REAL, pregunta TEXT, estado TEXT, voto INT);
CREATE TABLE IF NOT EXISTS pedidos(id INTEGER PRIMARY KEY, cuando REAL, pregunta TEXT, contacto TEXT, resuelto INT DEFAULT 0);
"""


class SinSaldo(Exception):
    pass


class Almacen:
    def __init__(self, archivo=None, tope_dia=None, tope_mes=None):
        if archivo is None:
            config.DATOS.mkdir(mode=0o700, parents=True, exist_ok=True)
            archivo = config.DATOS / "soporte.db"
        self.archivo = str(archivo)
        self.tope_dia = config.TOPE_DIA if tope_dia is None else tope_dia
        self.tope_mes = config.TOPE_MES if tope_mes is None else tope_mes
        with self._base() as b:
            b.executescript(ESQUEMA)

    @contextmanager
    def _base(self, exclusiva=False):
        b = sqlite3.connect(self.archivo, timeout=10, isolation_level=None)
        b.row_factory = sqlite3.Row
        try:
            b.execute("BEGIN IMMEDIATE" if exclusiva else "BEGIN")
            yield b
            if b.in_transaction:
                b.execute("COMMIT")
        except BaseException:
            if b.in_transaction:
                b.execute("ROLLBACK")
            raise
        finally:
            b.close()

    # --- gasto ---
    def _gastado(self, b, prefijo):
        return b.execute("SELECT COALESCE(SUM(usd),0) FROM gasto WHERE dia LIKE ?", (prefijo + "%",)).fetchone()[0]

    def reservar(self, usd):
        """Aparta el costo máximo ANTES de llamar. Si no entra en el tope, no se llama."""
        dia = time.strftime("%Y-%m-%d")
        with self._base(exclusiva=True) as b:
            if self._gastado(b, dia) + usd > self.tope_dia or self._gastado(b, dia[:7]) + usd > self.tope_mes:
                raise SinSaldo
            return b.execute("INSERT INTO gasto(dia,usd,entrada,salida,abierto) VALUES(?,?,0,0,1)", (dia, usd)).lastrowid

    def cerrar(self, reserva, usd, entrada=0, salida=0):
        """Cambia la reserva por el costo real. Si nunca se cierra, cuenta el máximo."""
        with self._base(exclusiva=True) as b:
            b.execute("UPDATE gasto SET usd=?,entrada=?,salida=?,abierto=0 WHERE id=?", (usd, entrada, salida, reserva))

    # --- respuestas guardadas ---
    def guardada(self, clave):
        with self._base() as b:
            f = b.execute("SELECT partes FROM guardadas WHERE clave=?", (clave,)).fetchone()
        return json.loads(f["partes"]) if f else None

    def guardar(self, clave, partes):
        with self._base(exclusiva=True) as b:
            b.execute("INSERT OR REPLACE INTO guardadas VALUES(?,?,?)", (clave, json.dumps(partes), time.time()))

    # --- consultas y pedidos ---
    def anotar(self, id, pregunta, estado):
        with self._base(exclusiva=True) as b:
            b.execute("INSERT INTO consultas VALUES(?,?,?,?,NULL)", (id, time.time(), pregunta, estado))

    def votar(self, id, sirvio):
        with self._base(exclusiva=True) as b:
            return b.execute("UPDATE consultas SET voto=? WHERE id=?", (int(sirvio), id)).rowcount == 1

    def pedir_persona(self, pregunta, contacto):
        with self._base(exclusiva=True) as b:
            return b.execute("INSERT INTO pedidos(cuando,pregunta,contacto) VALUES(?,?,?)", (time.time(), pregunta, contacto)).lastrowid

    def resolver(self, id):
        with self._base(exclusiva=True) as b:
            return b.execute("UPDATE pedidos SET resuelto=1 WHERE id=?", (id,)).rowcount == 1

    def borrar_viejos(self, dias):
        limite = time.time() - dias * 86400
        with self._base(exclusiva=True) as b:
            for tabla in ("consultas", "pedidos", "guardadas"):
                b.execute(f"DELETE FROM {tabla} WHERE cuando<?", (limite,))

    def resumen(self):
        dia = time.strftime("%Y-%m-%d")
        with self._base() as b:
            filas = lambda q: [dict(f) for f in b.execute(q)]
            return {
                "gasto": {"dia": self._gastado(b, dia), "tope_dia": self.tope_dia,
                          "mes": self._gastado(b, dia[:7]), "tope_mes": self.tope_mes},
                "estados": {f["estado"]: f["n"] for f in b.execute("SELECT estado,COUNT(*) n FROM consultas GROUP BY estado")},
                "pedidos": filas("SELECT * FROM pedidos WHERE resuelto=0 ORDER BY id DESC LIMIT 100"),
                "a_mejorar": filas("SELECT pregunta,COUNT(*) veces,SUM(voto=0) no_sirvio FROM consultas "
                                   "WHERE estado='sin_dato' OR voto=0 GROUP BY lower(pregunta) ORDER BY veces DESC LIMIT 50"),
            }
