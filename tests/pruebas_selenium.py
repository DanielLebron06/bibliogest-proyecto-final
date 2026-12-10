"""Pruebas funcionales end-to-end de BiblioGest con Selenium WebDriver.

Cada método corresponde a un escenario de una historia de usuario:
test_HUxx_yy_descripcion  ->  caso HUxx-yy del plan de pruebas.
"""

import argparse
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selenium import webdriver  # noqa: E402
from selenium.common.exceptions import StaleElementReferenceException, WebDriverException  # noqa: E402
from selenium.webdriver.chrome.service import Service as ChromeService  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.edge.service import Service as EdgeService  # noqa: E402
from selenium.webdriver.support import expected_conditions as esperado  # noqa: E402
from selenium.webdriver.support.ui import Select, WebDriverWait  # noqa: E402
from werkzeug.serving import WSGIRequestHandler, make_server  # noqa: E402

import datos  # noqa: E402
from app import crear_app  # noqa: E402
from reporte import escribir_reporte  # noqa: E402

USUARIO = "bibliotecario"
CLAVE = "Libro123"
MAÑOSA = ("La mañosa", "Juan Bosch")
VEINTE = ("Veinte poemas de amor", "Pablo Neruda")
ANA = ("Ana Pérez", "ana@correo.com")
LUIS = ("Luis Gómez", "luis@correo.com")


class ServidorSilencioso(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


@contextmanager
def servidor(ruta_db):
    app = crear_app(ruta_db)
    http = make_server("127.0.0.1", 0, app, threaded=True, request_handler=ServidorSilencioso)
    hilo = Thread(target=http.serve_forever, daemon=True)
    hilo.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}"
    finally:
        http.shutdown()
        hilo.join()
        http.server_close()


def abrir_navegador(args):
    if args.navegador == "edge":
        opciones, servicio, navegador = webdriver.EdgeOptions(), EdgeService, webdriver.Edge
    else:
        opciones, servicio, navegador = webdriver.ChromeOptions(), ChromeService, webdriver.Chrome
    if not args.visible:
        opciones.add_argument("--headless=new")
    for argumento in ("--window-size=1280,900", "--no-first-run", "--no-sandbox", "--disable-dev-shm-usage"):
        opciones.add_argument(argumento)
    opciones.add_experimental_option("prefs", {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
        "profile.password_manager_leak_detection": False,
    })
    if args.binario:
        opciones.binary_location = args.binario
    if args.controlador:
        return navegador(options=opciones, service=servicio(executable_path=args.controlador))
    return navegador(options=opciones)


class BiblioGestSelenium(unittest.TestCase):
    # ------------------------------------------------------------ utilidades

    def setUp(self):
        self.capturas = []
        self.addCleanup(self.capturar, "resultado")
        self.browser.get(self.url + "/login")
        self.browser.delete_all_cookies()
        with datos.abrir(self.db) as db:
            db.executescript("DELETE FROM prestamos; DELETE FROM libros; DELETE FROM socios;")
        self.browser.get(self.url + "/login")

    def capturar(self, etapa):
        if self.pausa:
            time.sleep(self.pausa)
        nombre = f"{self._testMethodName[5:12].replace('_', '-')}-{etapa}.png"
        ruta = self.salida / "capturas" / nombre
        if not self.browser.save_screenshot(str(ruta)):
            self.fail(f"No se pudo guardar la captura {nombre}.")
        self.capturas.append(f"capturas/{nombre}")

    def ver(self, selector):
        return WebDriverWait(self.browser, 8, ignored_exceptions=(StaleElementReferenceException,)).until(
            esperado.visibility_of_element_located((By.CSS_SELECTOR, selector))
        )

    def navegar(self, accion):
        documento = self.browser.find_element(By.TAG_NAME, "html")
        accion()

        def pagina_reemplazada(_):
            try:
                documento.is_enabled()
                return False
            except StaleElementReferenceException:
                return True
            except WebDriverException as error:
                # ChromeDriver a veces informa así un elemento obsoleto si se consulta durante el cambio de página.
                if "does not belong to the document" in str(error):
                    return True
                raise

        WebDriverWait(self.browser, 8).until(pagina_reemplazada)

    def pulsar(self, selector):
        self.navegar(self.ver(selector).click)

    def pulsar_enlace(self, texto, dentro="main"):
        enlace = self.ver(dentro).find_element(By.LINK_TEXT, texto)
        self.navegar(enlace.click)

    def rellenar(self, selector, texto):
        campo = self.ver(selector)
        campo.clear()
        if texto != "":
            campo.send_keys(str(texto))

    def elegir(self, selector, texto_parcial):
        lista = Select(self.ver(selector))
        for opcion in lista.options:
            if texto_parcial in opcion.text:
                lista.select_by_visible_text(opcion.text)
                return
        self.fail(f"No existe la opción «{texto_parcial}» en {selector}.")

    def comprobar(self, selector, texto):
        self.assertEqual(self.ver(selector).text, texto)

    def celdas(self, selector):
        fila = self.ver(selector)
        return [celda.text for celda in fila.find_elements(By.TAG_NAME, "td")]

    def iniciar_sesion(self, clave=CLAVE):
        self.rellenar("#usuario", USUARIO)
        self.rellenar("#clave", clave)
        self.pulsar("#login button")

    def preparar(self, libros=(), socios=(), prestamos=()):
        """Crea datos directamente en la base e inicia sesión. prestamos: (libro_idx, socio_idx, fecha)."""
        with datos.abrir(self.db) as db:
            ids_libros = [datos.crear(db, *libro) for libro in libros]
            ids_socios = [datos.crear_socio(db, *socio) for socio in socios]
            ids_prestamos = [datos.prestar(db, ids_libros[l], ids_socios[s], fecha)
                             for l, s, fecha in prestamos]
        self.iniciar_sesion()
        self.comprobar("h1", "Catálogo de libros")
        return ids_libros, ids_socios, ids_prestamos

    def ir(self, ruta):
        self.navegar(lambda: self.browser.get(self.url + ruta))

    def comprobar_catalogo(self, *libros):
        filas = self.ver("#libros").find_elements(By.TAG_NAME, "tr")
        pares = [tuple(celda.text for celda in fila.find_elements(By.TAG_NAME, "td")[1:3]) for fila in filas]
        self.assertEqual(pares, list(libros))

    def guardar_libro(self, titulo, autor, ejemplares=1):
        self.rellenar("#titulo", titulo)
        self.rellenar("#autor", autor)
        self.rellenar("#ejemplares", ejemplares)
        self.pulsar("#form-libro button")

    def buscar(self, texto):
        self.rellenar("#q", texto)
        self.pulsar("#busqueda button")

    def accion(self, fila, texto):
        self.navegar(self.ver(fila).find_element(By.LINK_TEXT, texto).click)

    def guardar_socio(self, nombre, correo):
        self.rellenar("#nombre", nombre)
        self.rellenar("#correo", correo)
        self.pulsar("#form-socio button")

    def registrar_prestamo(self, libro, socio):
        self.ir("/prestamos/nuevo")
        self.elegir("#libro", libro)
        self.elegir("#socio", socio)
        self.pulsar("#form-prestamo button")

    # ---------------------------------------------- EP1 · Acceso y seguridad

    def test_HU01_01_login_correcto(self):
        """Camino feliz | Credenciales correctas abren el catálogo y la sesión persiste al recargar."""
        self.iniciar_sesion()
        self.comprobar("h1", "Catálogo de libros")
        self.navegar(self.browser.refresh)
        self.comprobar("#vacio", "El catálogo está vacío.")

    def test_HU01_02_login_incorrecto(self):
        """Negativa | Clave errónea se rechaza y el catálogo no es accesible sin sesión."""
        self.iniciar_sesion("Incorrecta123")
        self.comprobar("#error", "Usuario o contraseña incorrectos.")
        self.capturar("rechazo")
        self.browser.get(self.url + "/")
        WebDriverWait(self.browser, 5).until(esperado.url_to_be(self.url + "/login"))
        self.assertFalse(self.browser.find_elements(By.ID, "menu"))

    def test_HU01_03_login_limite(self):
        """Límites | Una clave de 7 caracteres se rechaza y la clave válida de 8 ingresa."""
        self.iniciar_sesion(CLAVE[:-1])
        self.comprobar("#error", "Escribe el usuario y una contraseña de al menos 8 caracteres.")
        self.capturar("7-caracteres")
        self.iniciar_sesion(CLAVE)
        self.comprobar("h1", "Catálogo de libros")

    def test_HU02_01_cerrar_sesion(self):
        """Camino feliz | Cerrar sesión vuelve al login con un aviso de confirmación."""
        self.preparar()
        self.pulsar("#salir button")
        self.comprobar("#aviso", "Sesión cerrada.")
        self.comprobar("h1", "Iniciar sesión")

    def test_HU02_02_sin_acceso_tras_cerrar(self):
        """Negativa | Tras cerrar sesión, las rutas protegidas redirigen al login."""
        self.preparar()
        self.pulsar("#salir button")
        for ruta in ("/socios", "/prestamos", "/libros/nuevo"):
            self.browser.get(self.url + ruta)
            WebDriverWait(self.browser, 5).until(esperado.url_to_be(self.url + "/login"))
        self.comprobar("h1", "Iniciar sesión")

    # ------------------------------------------- EP2 · Gestión del catálogo

    def test_HU03_01_registrar_libro(self):
        """Camino feliz | Guardar título, autor y 3 ejemplares y verlos disponibles."""
        self.preparar()
        self.pulsar("#nuevo")
        self.guardar_libro(*MAÑOSA, 3)
        self.comprobar("#aviso", "Libro registrado.")
        self.navegar(self.browser.refresh)
        self.assertEqual(self.celdas("#libros tr")[1:5], [*MAÑOSA, "3", "3"])

    def test_HU03_02_registrar_sin_titulo(self):
        """Negativa | Título vacío se rechaza y el catálogo sigue vacío."""
        self.preparar()
        self.pulsar("#nuevo")
        self.guardar_libro("", MAÑOSA[1])
        self.comprobar("#error", "El título debe tener entre 1 y 80 caracteres.")
        self.capturar("titulo-vacio")
        self.pulsar_enlace("Cancelar")
        self.comprobar("#vacio", "El catálogo está vacío.")

    def test_HU03_03_limites_de_registro(self):
        """Límites | Rechaza título de 81 y 21 ejemplares; acepta título de 80 con 20 ejemplares."""
        self.preparar()
        self.pulsar("#nuevo")
        self.guardar_libro("T" * 81, "A", 1)
        self.comprobar("#error", "El título debe tener entre 1 y 80 caracteres.")
        self.guardar_libro("T" * 80, "A", 21)
        self.comprobar("#error", "Los ejemplares deben ser un número entre 1 y 20.")
        self.capturar("21-ejemplares")
        self.guardar_libro("T" * 80, "A", 20)
        self.comprobar("#aviso", "Libro registrado.")
        self.comprobar_catalogo(("T" * 80, "A"))

    def test_HU04_01_buscar_por_autor(self):
        """Camino feliz | Búsqueda parcial por autor ignora mayúsculas y filtra filas."""
        self.preparar(libros=(MAÑOSA, VEINTE))
        self.buscar("bOsCh")
        self.comprobar_catalogo(MAÑOSA)

    def test_HU04_02_busqueda_sin_resultados(self):
        """Negativa | Muestra el estado sin coincidencias y permite volver al listado."""
        self.preparar(libros=(MAÑOSA,))
        self.buscar("un título inexistente")
        self.comprobar("#vacio", "No se encontraron coincidencias.")
        self.capturar("sin-resultados")
        self.pulsar_enlace("Ver todos")
        self.comprobar_catalogo(MAÑOSA)

    def test_HU04_03_limites_de_busqueda(self):
        """Límites | Rechaza 81 caracteres y encuentra el título exacto de 80."""
        titulo = "A" * 80
        self.preparar(libros=((titulo, "Autor de prueba"), MAÑOSA))
        self.buscar("A" * 81)
        self.comprobar("#error", "La búsqueda debe tener entre 1 y 80 caracteres.")
        self.capturar("81-caracteres")
        self.buscar(titulo)
        self.comprobar_catalogo((titulo, "Autor de prueba"))

    def test_HU05_01_editar_libro(self):
        """Camino feliz | Cambiar título y ejemplares conservando el ID y el autor."""
        (libro,), _, _ = self.preparar(libros=(MAÑOSA,))
        self.accion(f"#libro-{libro}", "Editar")
        self.assertEqual(self.ver("#titulo").get_attribute("value"), MAÑOSA[0])
        self.guardar_libro("La mañosa (edición revisada)", MAÑOSA[1], 4)
        self.comprobar("#aviso", "Libro actualizado.")
        self.assertEqual(self.celdas(f"#libro-{libro}")[:4], [str(libro), "La mañosa (edición revisada)", MAÑOSA[1], "4"])

    def test_HU05_02_editar_sin_autor(self):
        """Negativa | Autor de solo espacios se rechaza y el libro no cambia."""
        (libro,), _, _ = self.preparar(libros=(MAÑOSA,))
        self.accion(f"#libro-{libro}", "Editar")
        self.guardar_libro("Título no guardado", "   ")
        self.comprobar("#error", "El autor debe tener entre 1 y 80 caracteres.")
        self.capturar("autor-vacio")
        self.pulsar_enlace("Cancelar")
        self.assertEqual(self.celdas(f"#libro-{libro}")[1:3], list(MAÑOSA))

    def test_HU05_03_ejemplares_bajo_prestados(self):
        """Límites | No permite dejar menos ejemplares que los prestados; acepta igual cantidad."""
        hoy = date.today()
        (libro,), _, _ = self.preparar(libros=((*MAÑOSA, 3),), socios=(ANA, LUIS),
                                       prestamos=((0, 0, hoy), (0, 1, hoy)))
        self.accion(f"#libro-{libro}", "Editar")
        self.guardar_libro(*MAÑOSA, 1)
        self.comprobar("#error", "No puedes dejar menos ejemplares que los 2 prestados.")
        self.capturar("menos-ejemplares")
        self.guardar_libro(*MAÑOSA, 2)
        self.assertEqual(self.celdas(f"#libro-{libro}")[3:5], ["2", "0"])

    def test_HU06_01_eliminar_libro(self):
        """Camino feliz | Confirmar la eliminación de un libro y conservar el otro."""
        (borrar, conservar), _, _ = self.preparar(libros=(MAÑOSA, VEINTE))
        self.accion(f"#libro-{borrar}", "Eliminar")
        self.comprobar("h1", "Eliminar libro")
        self.pulsar("#confirmar button")
        self.comprobar("#aviso", "Libro «La mañosa» eliminado.")
        self.assertFalse(self.browser.find_elements(By.ID, f"libro-{borrar}"))
        self.comprobar_catalogo(VEINTE)
        self.assertTrue(conservar)

    def test_HU06_02_cancelar_eliminacion(self):
        """Negativa | Cancelar en la confirmación mantiene el registro."""
        (libro,), _, _ = self.preparar(libros=(MAÑOSA,))
        self.accion(f"#libro-{libro}", "Eliminar")
        self.capturar("confirmacion")
        self.pulsar_enlace("Cancelar")
        self.comprobar_catalogo(MAÑOSA)

    def test_HU06_03_bloquear_con_prestamo_activo(self):
        """Límites | Un libro con préstamo activo no se puede eliminar."""
        (libro,), _, _ = self.preparar(libros=(MAÑOSA,), socios=(ANA,), prestamos=((0, 0, date.today()),))
        self.accion(f"#libro-{libro}", "Eliminar")
        self.pulsar("#confirmar button")
        self.comprobar("#error", "No se puede eliminar un libro con préstamos activos.")
        self.capturar("bloqueado")
        self.pulsar_enlace("Cancelar")
        self.comprobar_catalogo(MAÑOSA)

    # ----------------------------------------------- EP3 · Gestión de socios

    def test_HU07_01_registrar_socio(self):
        """Camino feliz | Registrar un socio con nombre y correo válidos."""
        self.preparar()
        self.ir("/socios")
        self.pulsar("#nuevo-socio")
        self.guardar_socio(*ANA)
        self.comprobar("#aviso", "Socio registrado.")
        self.assertEqual(self.celdas("#socios tr")[1:4], [*ANA, "0"])

    def test_HU07_02_correo_invalido(self):
        """Negativa | Un correo sin dominio se rechaza y conserva lo escrito."""
        self.preparar()
        self.ir("/socios/nuevo")
        self.guardar_socio(ANA[0], "ana@correo")
        self.comprobar("#error", "Escribe un correo válido, por ejemplo nombre@dominio.com.")
        self.assertEqual(self.ver("#nombre").get_attribute("value"), ANA[0])
        self.capturar("correo-invalido")

    def test_HU07_03_correo_duplicado(self):
        """Límites | El correo es único sin distinguir mayúsculas."""
        self.preparar(socios=(ANA,))
        self.ir("/socios/nuevo")
        self.guardar_socio("Ana Duplicada", ANA[1].upper())
        self.comprobar("#error", "Ya existe un socio con ese correo.")
        self.capturar("duplicado")

    def test_HU08_01_listar_socios(self):
        """Camino feliz | La lista muestra los socios por nombre con sus préstamos activos."""
        self.preparar(libros=(MAÑOSA,), socios=(LUIS, ANA), prestamos=((0, 0, date.today()),))
        self.ir("/socios")
        filas = self.ver("#socios").find_elements(By.TAG_NAME, "tr")
        nombres = [(fila.find_elements(By.TAG_NAME, "td")[1].text, fila.find_elements(By.TAG_NAME, "td")[3].text)
                   for fila in filas]
        self.assertEqual(nombres, [(ANA[0], "0"), (LUIS[0], "1")])

    def test_HU08_02_sin_socios(self):
        """Negativa | Sin socios registrados se muestra el estado vacío."""
        self.preparar()
        self.ir("/socios")
        self.comprobar("#vacio", "No hay socios registrados.")

    # ---------------------------------------------------- EP4 · Préstamos

    def test_HU09_01_registrar_prestamo(self):
        """Camino feliz | Prestar un libro reduce sus disponibles y fija la fecha límite a 14 días."""
        (libro,), _, _ = self.preparar(libros=((*MAÑOSA, 2),), socios=(ANA,))
        self.registrar_prestamo(MAÑOSA[0], ANA[0])
        self.comprobar("#aviso", "Préstamo registrado.")
        limite = (date.today() + timedelta(days=14)).isoformat()
        self.assertEqual(self.celdas("#prestamos tr")[1:5], [MAÑOSA[0], ANA[0], date.today().isoformat(), limite])
        self.ir("/")
        self.assertEqual(self.celdas(f"#libro-{libro}")[3:5], ["2", "1"])

    def test_HU09_02_sin_ejemplares(self):
        """Negativa | Un libro sin ejemplares disponibles no se puede prestar."""
        (libro,), _, _ = self.preparar(libros=(MAÑOSA,), socios=(ANA, LUIS), prestamos=((0, 0, date.today()),))
        self.assertFalse(self.ver(f"#libro-{libro}").find_elements(By.LINK_TEXT, "Prestar"))
        self.registrar_prestamo(MAÑOSA[0], LUIS[0])
        self.comprobar("#error", "No hay ejemplares disponibles de este libro.")
        self.capturar("agotado")

    def test_HU09_03_maximo_tres_prestamos(self):
        """Límites | El tercer préstamo se acepta y el cuarto se rechaza para el mismo socio."""
        libros = [(f"Libro {n}", "Autor") for n in range(1, 5)]
        hoy = date.today()
        self.preparar(libros=libros, socios=(ANA,), prestamos=((0, 0, hoy), (1, 0, hoy)))
        self.registrar_prestamo("Libro 3", ANA[0])
        self.comprobar("#aviso", "Préstamo registrado.")
        self.registrar_prestamo("Libro 4", ANA[0])
        self.comprobar("#error", "El socio ya tiene 3 préstamos activos.")
        self.capturar("cuarto-prestamo")

    def test_HU10_01_registrar_devolucion(self):
        """Camino feliz | Devolver un préstamo lo quita de activos y libera el ejemplar."""
        (libro,), _, (prestamo,) = self.preparar(libros=(MAÑOSA,), socios=(ANA,), prestamos=((0, 0, date.today()),))
        self.ir("/prestamos")
        self.accion(f"#prestamo-{prestamo}", "Devolver")
        self.capturar("confirmacion")
        self.pulsar("#confirmar button")
        self.comprobar("#aviso", "Devolución de «La mañosa» registrada.")
        self.comprobar("#vacio", "No hay préstamos activos.")
        self.ir("/")
        self.assertEqual(self.celdas(f"#libro-{libro}")[4], "1")

    def test_HU10_02_cancelar_devolucion(self):
        """Negativa | Cancelar la devolución mantiene el préstamo activo."""
        _, _, (prestamo,) = self.preparar(libros=(MAÑOSA,), socios=(ANA,), prestamos=((0, 0, date.today()),))
        self.ir("/prestamos")
        self.accion(f"#prestamo-{prestamo}", "Devolver")
        self.pulsar_enlace("Cancelar")
        self.ver(f"#prestamo-{prestamo}")

    def test_HU10_03_devolucion_repetida(self):
        """Límites | Un préstamo ya devuelto no se puede devolver otra vez."""
        _, _, (prestamo,) = self.preparar(libros=(MAÑOSA,), socios=(ANA,), prestamos=((0, 0, date.today()),))
        self.ir(f"/prestamos/{prestamo}/devolver")
        with datos.abrir(self.db) as db:
            datos.devolver(db, prestamo)
        self.pulsar("#confirmar button")
        self.comprobar("#error", "Este préstamo ya fue devuelto.")
        self.capturar("repetida")

    def test_HU11_01_filtrar_vencidos(self):
        """Camino feliz | El filtro Vencidos muestra solo préstamos con fecha límite pasada."""
        hace_20 = date.today() - timedelta(days=20)
        _, _, (vencido, vigente) = self.preparar(
            libros=(MAÑOSA, VEINTE), socios=(ANA, LUIS), prestamos=((0, 0, hace_20), (1, 1, date.today())))
        self.ir("/prestamos")
        self.ver(f"#prestamo-{vigente}")
        self.pulsar_enlace("Vencidos", dentro="#filtros")
        self.comprobar("h1", "Préstamos vencidos")
        filas = self.ver("#prestamos").find_elements(By.TAG_NAME, "tr")
        self.assertEqual([fila.get_attribute("id") for fila in filas], [f"prestamo-{vencido}"])
        self.assertIn("Vencido", self.celdas(f"#prestamo-{vencido}")[4])

    def test_HU11_02_sin_vencidos(self):
        """Límites | Un préstamo que vence hoy aún no aparece como vencido."""
        hace_14 = date.today() - timedelta(days=14)
        self.preparar(libros=(MAÑOSA,), socios=(ANA,), prestamos=((0, 0, hace_14),))
        self.ir("/prestamos?estado=vencidos")
        self.comprobar("#vacio", "No hay préstamos vencidos.")


class ResultadoSelenium(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.escenarios = []

    def startTest(self, prueba):
        super().startTest(prueba)
        self.inicio = time.perf_counter()

    def stopTest(self, prueba):
        detalles = [detalle for caso, detalle in self.failures + self.errors if caso == prueba]
        metodo = prueba.id().rsplit(".", 1)[-1]
        historia, caso, _ = metodo.removeprefix("test_").split("_", 2)
        tipo, nombre = prueba.shortDescription().split(" | ", 1)
        self.escenarios.append({
            "caso": f"{historia}-{caso}",
            "tipo": tipo,
            "nombre": nombre,
            "duracion": time.perf_counter() - self.inicio,
            "detalle": "\n".join(detalles),
            "capturas": prueba.capturas,
        })
        super().stopTest(prueba)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--navegador", choices=["chrome", "edge"], default="chrome")
    parser.add_argument("--visible", action="store_true", help="Muestra el navegador durante la ejecución.")
    parser.add_argument("--pausa", type=float, default=0, help="Segundos de pausa antes de cada captura.")
    parser.add_argument("--binario", help="Ruta al ejecutable del navegador.")
    parser.add_argument("--controlador", help="Ruta a ChromeDriver o Edge WebDriver instalado manualmente.")
    parser.add_argument("--salida", type=Path, default=Path("evidencias"))
    parser.add_argument("-k", dest="filtro", help="Ejecuta solo los escenarios cuyo nombre contenga este texto.")
    args = parser.parse_args()
    if args.pausa < 0:
        parser.error("--pausa debe ser igual o mayor que cero.")

    args.salida = args.salida.resolve()
    (args.salida / "capturas").mkdir(parents=True, exist_ok=True)
    fecha = datetime_actual()
    with tempfile.TemporaryDirectory(prefix="bibliogest-selenium-") as temporal:
        db = Path(temporal) / "pruebas.sqlite3"
        with servidor(db) as url, abrir_navegador(args) as browser:
            browser.set_page_load_timeout(20)
            capacidades = browser.capabilities
            navegador = f"{capacidades['browserName']} {capacidades['browserVersion']}"
            cargador = unittest.TestLoader()
            if args.filtro:
                cargador.testNamePatterns = [f"*{args.filtro}*"]
            suite = cargador.loadTestsFromTestCase(BiblioGestSelenium)
            for prueba in suite:
                prueba.url, prueba.db, prueba.browser = url, db, browser
                prueba.salida, prueba.pausa = args.salida, args.pausa
            runner = unittest.TextTestRunner(verbosity=2, resultclass=ResultadoSelenium)
            resultado = runner.run(suite)
            archivo = escribir_reporte(args.salida, fecha, navegador, resultado.escenarios)
            print(f"Reporte HTML: {archivo}")
            return 0 if resultado.wasSuccessful() else 1


def datetime_actual():
    from datetime import datetime
    return datetime.now().astimezone()


if __name__ == "__main__":
    sys.exit(main())
