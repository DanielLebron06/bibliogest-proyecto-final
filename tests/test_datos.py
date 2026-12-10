"""Pruebas unitarias de las reglas de negocio de BiblioGest (capa datos.py)."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import datos  # noqa: E402
from datos import ReglaNegocio  # noqa: E402

HOY = date(2026, 12, 1)


class BaseDatos(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "unitarias.sqlite3"
        contexto = datos.abrir(self.ruta)
        self.db = contexto.__enter__()
        self.addCleanup(contexto.__exit__, None, None, None)


class LibrosTest(BaseDatos):
    def test_HU03_crear_libro_valido(self):
        identificador = datos.crear(self.db, "  La mañosa ", "Juan Bosch", "3")
        self.assertEqual(datos.consultar(self.db, identificador), (identificador, "La mañosa", "Juan Bosch", 3, 3))

    def test_HU03_rechaza_titulo_vacio_y_largo(self):
        for titulo in ("", "   ", "T" * 81):
            with self.subTest(titulo=titulo), self.assertRaisesRegex(ReglaNegocio, "título"):
                datos.crear(self.db, titulo, "Autor")
        self.assertEqual(datos.listar(self.db), [])

    def test_HU03_limites_de_ejemplares(self):
        for valor in (0, 21, "dos", ""):
            with self.subTest(valor=valor), self.assertRaisesRegex(ReglaNegocio, "ejemplares"):
                datos.crear(self.db, "Libro", "Autor", valor)
        self.assertTrue(datos.crear(self.db, "Uno", "Autor", 1))
        self.assertTrue(datos.crear(self.db, "Veinte", "Autor", 20))

    def test_HU04_busqueda_parcial_sin_mayusculas(self):
        datos.crear(self.db, "La mañosa", "Juan Bosch")
        datos.crear(self.db, "Veinte poemas de amor", "Pablo Neruda")
        self.assertEqual([fila[1] for fila in datos.buscar(self.db, "bOsCh")], ["La mañosa"])
        self.assertEqual(datos.buscar(self.db, "inexistente"), [])

    def test_HU05_editar_conserva_campos_no_indicados(self):
        identificador = datos.crear(self.db, "Titulo", "Autor", 2)
        self.assertTrue(datos.editar(self.db, identificador, titulo="Nuevo"))
        self.assertEqual(datos.consultar(self.db, identificador)[1:4], ("Nuevo", "Autor", 2))
        self.assertFalse(datos.editar(self.db, 999, titulo="X"))

    def test_HU05_no_reduce_ejemplares_bajo_prestados(self):
        libro = datos.crear(self.db, "Titulo", "Autor", 2)
        socio = datos.crear_socio(self.db, "Ana", "ana@correo.com")
        datos.prestar(self.db, libro, socio, HOY)
        datos.prestar(self.db, libro, socio, HOY)
        with self.assertRaisesRegex(ReglaNegocio, "menos ejemplares"):
            datos.editar(self.db, libro, ejemplares=1)

    def test_HU06_eliminar_libro(self):
        identificador = datos.crear(self.db, "Titulo", "Autor")
        self.assertTrue(datos.eliminar(self.db, identificador))
        self.assertIsNone(datos.consultar(self.db, identificador))
        self.assertFalse(datos.eliminar(self.db, identificador))

    def test_HU06_bloquea_eliminar_con_prestamo_activo(self):
        libro = datos.crear(self.db, "Titulo", "Autor")
        socio = datos.crear_socio(self.db, "Ana", "ana@correo.com")
        prestamo = datos.prestar(self.db, libro, socio, HOY)
        with self.assertRaisesRegex(ReglaNegocio, "préstamos activos"):
            datos.eliminar(self.db, libro)
        datos.devolver(self.db, prestamo, HOY)
        self.assertTrue(datos.eliminar(self.db, libro))


class SociosTest(BaseDatos):
    def test_HU07_registrar_socio(self):
        identificador = datos.crear_socio(self.db, "Ana Pérez", "ana@correo.com")
        self.assertEqual(datos.listar_socios(self.db), [(identificador, "Ana Pérez", "ana@correo.com", 0)])

    def test_HU07_correo_invalido_o_duplicado(self):
        for correo in ("", "ana", "ana@correo", "ana @correo.com"):
            with self.subTest(correo=correo), self.assertRaisesRegex(ReglaNegocio, "correo válido"):
                datos.crear_socio(self.db, "Ana", correo)
        datos.crear_socio(self.db, "Ana", "ana@correo.com")
        with self.assertRaisesRegex(ReglaNegocio, "Ya existe"):
            datos.crear_socio(self.db, "Otra Ana", "ANA@correo.com")

    def test_HU08_socios_ordenados_por_nombre(self):
        datos.crear_socio(self.db, "Zoe", "z@correo.com")
        datos.crear_socio(self.db, "ana", "a@correo.com")
        self.assertEqual([fila[1] for fila in datos.listar_socios(self.db)], ["ana", "Zoe"])


class PrestamosTest(BaseDatos):
    def setUp(self):
        super().setUp()
        self.libro = datos.crear(self.db, "La mañosa", "Juan Bosch", 1)
        self.socio = datos.crear_socio(self.db, "Ana", "ana@correo.com")

    def test_HU09_prestamo_calcula_fecha_limite_y_disponibilidad(self):
        prestamo = datos.prestar(self.db, self.libro, self.socio, HOY)
        self.assertEqual(datos.consultar_prestamo(self.db, prestamo)[3:5], ("2026-12-01", "2026-12-15"))
        self.assertEqual(datos.consultar(self.db, self.libro)[4], 0)

    def test_HU09_sin_ejemplares_disponibles(self):
        datos.prestar(self.db, self.libro, self.socio, HOY)
        otro = datos.crear_socio(self.db, "Luis", "luis@correo.com")
        with self.assertRaisesRegex(ReglaNegocio, "No hay ejemplares"):
            datos.prestar(self.db, self.libro, otro, HOY)

    def test_HU09_maximo_tres_prestamos_por_socio(self):
        libros = [datos.crear(self.db, f"Libro {n}", "Autor") for n in range(4)]
        for libro in libros[:3]:
            datos.prestar(self.db, libro, self.socio, HOY)
        with self.assertRaisesRegex(ReglaNegocio, "3 préstamos activos"):
            datos.prestar(self.db, libros[3], self.socio, HOY)

    def test_HU09_libro_o_socio_inexistente(self):
        with self.assertRaisesRegex(ReglaNegocio, "libro"):
            datos.prestar(self.db, 999, self.socio, HOY)
        with self.assertRaisesRegex(ReglaNegocio, "socio"):
            datos.prestar(self.db, self.libro, 999, HOY)

    def test_HU10_devolver_libera_ejemplar(self):
        prestamo = datos.prestar(self.db, self.libro, self.socio, HOY)
        self.assertTrue(datos.devolver(self.db, prestamo, HOY))
        self.assertEqual(datos.consultar(self.db, self.libro)[4], 1)
        self.assertEqual(datos.listar_prestamos(self.db, hoy=HOY), [])

    def test_HU10_no_devuelve_dos_veces(self):
        prestamo = datos.prestar(self.db, self.libro, self.socio, HOY)
        datos.devolver(self.db, prestamo, HOY)
        with self.assertRaisesRegex(ReglaNegocio, "ya fue devuelto"):
            datos.devolver(self.db, prestamo, HOY)
        self.assertFalse(datos.devolver(self.db, 999, HOY))

    def test_HU11_filtra_vencidos_por_fecha_limite(self):
        prestamo = datos.prestar(self.db, self.libro, self.socio, date(2026, 11, 1))
        limite = date(2026, 11, 15)
        self.assertEqual(datos.listar_prestamos(self.db, "vencidos", hoy=limite), [])
        vencidos = datos.listar_prestamos(self.db, "vencidos", hoy=date(2026, 11, 16))
        self.assertEqual([fila[0] for fila in vencidos], [prestamo])
        self.assertEqual(len(datos.listar_prestamos(self.db, "activos", hoy=HOY)), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
