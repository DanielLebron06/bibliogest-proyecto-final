# BiblioGest · Sistema de Gestión de Biblioteca

Proyecto final de Programación III. BiblioGest evoluciona el CRUD de libros de las Tareas 3 y 4 hacia un sistema de gestión de biblioteca con catálogo, socios, préstamos y devoluciones, desarrollado con Scrum.

**Release 1.0** incluye las historias HU01 a HU11:

| Épica | Historias |
| --- | --- |
| EP1 · Acceso y seguridad | HU01 Iniciar sesión · HU02 Cerrar sesión |
| EP2 · Gestión del catálogo | HU03 Registrar libro · HU04 Consultar y buscar · HU05 Editar · HU06 Eliminar |
| EP3 · Gestión de socios | HU07 Registrar socio · HU08 Consultar socios |
| EP4 · Préstamos y devoluciones | HU09 Registrar préstamo · HU10 Registrar devolución · HU11 Préstamos activos y vencidos |

HU12 (exportar CSV) y HU13 (notificaciones de vencidos) quedan en el backlog del Release 2. El archivo [docs/historias-jira.csv](docs/historias-jira.csv) contiene las épicas e historias con criterios de aceptación y puntos para importarlas en Jira.

## Tecnologías

Python 3.12+, Flask 3.1, SQLite, HTML/CSS con plantillas Jinja2, `unittest`, Selenium WebDriver 4 y GitHub Actions.

## Ejecutar la aplicación

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe semilla.py      # opcional: datos de demostración
.\.venv\Scripts\python.exe app.py
```

Abre **http://127.0.0.1:5000** con el usuario `bibliotecario` y la contraseña `Libro123`. La consola de la Tarea 3 sigue disponible: `python biblioteca.py --help`.

## Pruebas automatizadas

| Nivel | Archivo | Qué verifica |
| --- | --- | --- |
| Unitarias | `tests/test_datos.py` | 18 pruebas de reglas de negocio (validaciones, disponibilidad, límite de préstamos, vencidos). |
| Funcionales E2E | `tests/pruebas_selenium.py` | 30 escenarios en Chrome: camino feliz, negativo y de límites por historia. |

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\.venv\Scripts\python.exe tests\pruebas_selenium.py
```

La suite Selenium levanta la aplicación en un puerto libre con una base SQLite temporal, guarda una captura por escenario y genera `evidencias/reporte.html`. Opciones útiles: `--visible --pausa 0.8` para la demostración, `-k HU09` para filtrar escenarios, `--navegador edge`, y `--controlador ruta\chromedriver.exe` si Selenium Manager no puede descargar el controlador.

Cada `push` a `main` ejecuta ambas suites en GitHub Actions ([.github/workflows/pruebas.yml](.github/workflows/pruebas.yml)) y publica el reporte y las capturas como artefacto `evidencias-selenium`.

## Estructura

```
app.py              Rutas Flask (login, catálogo, socios, préstamos)
datos.py            Capa de datos SQLite y reglas de negocio
biblioteca.py       Interfaz de consola (Tarea 3)
semilla.py          Datos de demostración
templates/, static/ Vistas Jinja2 y estilos
tests/              Pruebas unitarias, Selenium y generador del reporte
evidencias/         Último reporte HTML y capturas de Selenium
docs/               Historias de usuario para Jira (CSV)
```
