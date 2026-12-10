"""Capa de datos de BiblioGest: libros, socios y préstamos en SQLite.

Las reglas de negocio viven aquí para que la interfaz web, la consola y las
pruebas unitarias compartan el mismo comportamiento.
"""

import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path


DB_PREDETERMINADA = Path(__file__).with_name("bibliogest.sqlite3")
MAX_TEXTO = 80
MAX_CORREO = 120
MAX_EJEMPLARES = 20
MAX_PRESTAMOS_SOCIO = 3
DIAS_PRESTAMO = 14
PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ReglaNegocio(ValueError):
    """Operación rechazada por una regla del sistema."""


@contextmanager
def abrir(ruta):
    with closing(sqlite3.connect(ruta)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS libros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL CHECK(length(trim(titulo)) > 0),
                autor TEXT NOT NULL CHECK(length(trim(autor)) > 0),
                ejemplares INTEGER NOT NULL DEFAULT 1 CHECK(ejemplares BETWEEN 1 AND 20)
            );
            CREATE TABLE IF NOT EXISTS socios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL CHECK(length(trim(nombre)) > 0),
                correo TEXT NOT NULL UNIQUE COLLATE NOCASE
            );
            CREATE TABLE IF NOT EXISTS prestamos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                libro_id INTEGER NOT NULL REFERENCES libros(id),
                socio_id INTEGER NOT NULL REFERENCES socios(id),
                fecha_prestamo TEXT NOT NULL,
                fecha_limite TEXT NOT NULL,
                fecha_devolucion TEXT
            );
        """)
        yield db


# ---------------------------------------------------------------- validación

def validar_texto(valor, etiqueta, maximo=MAX_TEXTO):
    limpio = (valor or "").strip()
    if not 1 <= len(limpio) <= maximo:
        raise ReglaNegocio(f"{etiqueta} debe tener entre 1 y {maximo} caracteres.")
    return limpio


def validar_ejemplares(valor):
    try:
        numero = int(str(valor).strip())
    except ValueError:
        numero = 0
    if not 1 <= numero <= MAX_EJEMPLARES:
        raise ReglaNegocio(f"Los ejemplares deben ser un número entre 1 y {MAX_EJEMPLARES}.")
    return numero


def validar_correo(valor):
    correo = (valor or "").strip()
    if len(correo) > MAX_CORREO or not PATRON_CORREO.match(correo):
        raise ReglaNegocio("Escribe un correo válido, por ejemplo nombre@dominio.com.")
    return correo


# ------------------------------------------------------------------- libros

def crear(db, titulo, autor, ejemplares=1):
    titulo = validar_texto(titulo, "El título")
    autor = validar_texto(autor, "El autor")
    ejemplares = validar_ejemplares(ejemplares)
    fila = db.execute(
        "INSERT INTO libros (titulo, autor, ejemplares) VALUES (?, ?, ?)", (titulo, autor, ejemplares)
    )
    return fila.lastrowid


_CONSULTA_LIBROS = """
    SELECT l.id, l.titulo, l.autor, l.ejemplares,
           l.ejemplares - (SELECT count(*) FROM prestamos p
                           WHERE p.libro_id = l.id AND p.fecha_devolucion IS NULL) AS disponibles
    FROM libros l
"""


def listar(db):
    return db.execute(_CONSULTA_LIBROS + " ORDER BY l.id").fetchall()


def consultar(db, identificador):
    return db.execute(_CONSULTA_LIBROS + " WHERE l.id = ?", (identificador,)).fetchone()


def buscar(db, termino):
    db.create_function("plegar", 1, str.casefold)
    termino = termino.casefold()
    return db.execute(_CONSULTA_LIBROS + """
        WHERE instr(plegar(l.titulo), ?) > 0 OR instr(plegar(l.autor), ?) > 0
        ORDER BY l.id
    """, (termino, termino)).fetchall()


def prestados(db, libro_id):
    return db.execute(
        "SELECT count(*) FROM prestamos WHERE libro_id = ? AND fecha_devolucion IS NULL", (libro_id,)
    ).fetchone()[0]


def editar(db, identificador, titulo=None, autor=None, ejemplares=None):
    """Actualiza los campos indicados. Devuelve False si el libro no existe."""
    if consultar(db, identificador) is None:
        return False
    titulo = validar_texto(titulo, "El título") if titulo is not None else None
    autor = validar_texto(autor, "El autor") if autor is not None else None
    if ejemplares is not None:
        ejemplares = validar_ejemplares(ejemplares)
        activos = prestados(db, identificador)
        if ejemplares < activos:
            raise ReglaNegocio(f"No puedes dejar menos ejemplares que los {activos} prestados.")
    db.execute("""
        UPDATE libros SET titulo = COALESCE(?, titulo), autor = COALESCE(?, autor),
                          ejemplares = COALESCE(?, ejemplares)
        WHERE id = ?
    """, (titulo, autor, ejemplares, identificador))
    return True


def eliminar(db, identificador):
    if prestados(db, identificador):
        raise ReglaNegocio("No se puede eliminar un libro con préstamos activos.")
    db.execute("DELETE FROM prestamos WHERE libro_id = ?", (identificador,))
    return db.execute("DELETE FROM libros WHERE id = ?", (identificador,)).rowcount > 0


# ------------------------------------------------------------------- socios

def crear_socio(db, nombre, correo):
    nombre = validar_texto(nombre, "El nombre")
    correo = validar_correo(correo)
    try:
        return db.execute(
            "INSERT INTO socios (nombre, correo) VALUES (?, ?)", (nombre, correo)
        ).lastrowid
    except sqlite3.IntegrityError:
        raise ReglaNegocio("Ya existe un socio con ese correo.") from None


def listar_socios(db):
    return db.execute("""
        SELECT s.id, s.nombre, s.correo,
               (SELECT count(*) FROM prestamos p
                WHERE p.socio_id = s.id AND p.fecha_devolucion IS NULL) AS activos
        FROM socios s ORDER BY s.nombre COLLATE NOCASE, s.id
    """).fetchall()


def consultar_socio(db, identificador):
    return db.execute("SELECT id, nombre, correo FROM socios WHERE id = ?", (identificador,)).fetchone()


# ---------------------------------------------------------------- préstamos

def prestar(db, libro_id, socio_id, hoy=None):
    hoy = hoy or date.today()
    libro = consultar(db, libro_id)
    if libro is None:
        raise ReglaNegocio("Selecciona un libro del catálogo.")
    if consultar_socio(db, socio_id) is None:
        raise ReglaNegocio("Selecciona un socio registrado.")
    if libro[4] <= 0:
        raise ReglaNegocio("No hay ejemplares disponibles de este libro.")
    activos = db.execute(
        "SELECT count(*) FROM prestamos WHERE socio_id = ? AND fecha_devolucion IS NULL", (socio_id,)
    ).fetchone()[0]
    if activos >= MAX_PRESTAMOS_SOCIO:
        raise ReglaNegocio(f"El socio ya tiene {MAX_PRESTAMOS_SOCIO} préstamos activos.")
    limite = hoy + timedelta(days=DIAS_PRESTAMO)
    return db.execute("""
        INSERT INTO prestamos (libro_id, socio_id, fecha_prestamo, fecha_limite)
        VALUES (?, ?, ?, ?)
    """, (libro_id, socio_id, hoy.isoformat(), limite.isoformat())).lastrowid


_CONSULTA_PRESTAMOS = """
    SELECT p.id, l.titulo, s.nombre, p.fecha_prestamo, p.fecha_limite, p.fecha_devolucion
    FROM prestamos p JOIN libros l ON l.id = p.libro_id JOIN socios s ON s.id = p.socio_id
"""


def listar_prestamos(db, estado="activos", hoy=None):
    """estado: 'activos' (sin devolver) o 'vencidos' (sin devolver y con fecha límite pasada)."""
    hoy = (hoy or date.today()).isoformat()
    if estado == "vencidos":
        filtro, parametros = "WHERE p.fecha_devolucion IS NULL AND p.fecha_limite < ?", (hoy,)
    else:
        filtro, parametros = "WHERE p.fecha_devolucion IS NULL", ()
    return db.execute(_CONSULTA_PRESTAMOS + filtro + " ORDER BY p.fecha_limite, p.id", parametros).fetchall()


def consultar_prestamo(db, identificador):
    return db.execute(_CONSULTA_PRESTAMOS + " WHERE p.id = ?", (identificador,)).fetchone()


def devolver(db, prestamo_id, hoy=None):
    hoy = hoy or date.today()
    prestamo = consultar_prestamo(db, prestamo_id)
    if prestamo is None:
        return False
    if prestamo[5] is not None:
        raise ReglaNegocio("Este préstamo ya fue devuelto.")
    db.execute("UPDATE prestamos SET fecha_devolucion = ? WHERE id = ?", (hoy.isoformat(), prestamo_id))
    return True
