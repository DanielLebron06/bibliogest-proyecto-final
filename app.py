"""BiblioGest: interfaz web para gestionar catálogo, socios y préstamos."""

from datetime import date
from secrets import compare_digest, token_hex

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

import datos
from datos import ReglaNegocio


USUARIO_DEMO = "bibliotecario"
CLAVE_DEMO = "Libro123"
MIN_CLAVE = 8


def crear_app(ruta_db=datos.DB_PREDETERMINADA):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_hex(32), SESSION_COOKIE_SAMESITE="Lax")
    with datos.abrir(ruta_db):
        pass

    def bd():
        return datos.abrir(ruta_db)

    @app.context_processor
    def contexto():
        if "csrf" not in session:
            session["csrf"] = token_hex(32)
        return {"csrf": session["csrf"], "max_texto": datos.MAX_TEXTO,
                "max_ejemplares": datos.MAX_EJEMPLARES, "hoy": date.today().isoformat()}

    @app.before_request
    def verificar_sesion():
        if request.endpoint not in {"login", "static"} and not session.get("usuario"):
            return redirect(url_for("login"))
        if request.method == "POST":
            token = session.get("csrf")
            recibido = request.form.get("csrf", "")
            if not token or not compare_digest(token.encode(), recibido.encode()):
                abort(400)

    @app.after_request
    def limitar_cache(respuesta):
        if request.endpoint != "static":
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    # ------------------------------------------------------------- acceso

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("usuario"):
            return redirect(url_for("inicio"))
        usuario = request.form.get("usuario", "").strip()
        error = ""
        if request.method == "POST":
            clave = request.form.get("clave", "")
            if not usuario or len(clave) < MIN_CLAVE:
                error = "Escribe el usuario y una contraseña de al menos 8 caracteres."
            elif usuario != USUARIO_DEMO or not compare_digest(clave.encode(), CLAVE_DEMO.encode()):
                error = "Usuario o contraseña incorrectos."
            else:
                session.clear()
                session["usuario"] = USUARIO_DEMO
                return redirect(url_for("inicio"), code=303)
        return render_template("login.html", usuario=usuario, error=error)

    @app.post("/salir")
    def salir():
        session.clear()
        flash("Sesión cerrada.")
        return redirect(url_for("login"), code=303)

    # ------------------------------------------------------------ catálogo

    @app.get("/")
    def inicio():
        busqueda = request.args.get("q")
        consulta = busqueda.strip() if busqueda is not None else ""
        error = ""
        with bd() as db:
            if busqueda is None:
                libros = datos.listar(db)
            elif not 1 <= len(consulta) <= datos.MAX_TEXTO:
                error = f"La búsqueda debe tener entre 1 y {datos.MAX_TEXTO} caracteres."
                libros = []
            else:
                libros = datos.buscar(db, consulta)
        return render_template("catalogo.html", libros=libros, busqueda=busqueda, error=error)

    def formulario_libro(identificador=None):
        with bd() as db:
            libro = datos.consultar(db, identificador) if identificador is not None else None
            if identificador is not None and libro is None:
                abort(404)
            valores = {"titulo": libro[1], "autor": libro[2], "ejemplares": libro[3]} if libro \
                else {"titulo": "", "autor": "", "ejemplares": 1}
            error = ""
            if request.method == "POST":
                valores = {campo: request.form.get(campo, "").strip()
                           for campo in ("titulo", "autor", "ejemplares")}
                try:
                    if libro:
                        datos.editar(db, identificador, **valores)
                        flash("Libro actualizado.")
                    else:
                        datos.crear(db, **valores)
                        flash("Libro registrado.")
                    return redirect(url_for("inicio"), code=303)
                except ReglaNegocio as regla:
                    error = str(regla)
        return render_template("libro.html", identificador=identificador, error=error, **valores)

    @app.route("/libros/nuevo", methods=["GET", "POST"])
    def nuevo():
        return formulario_libro()

    @app.route("/libros/<int:identificador>/editar", methods=["GET", "POST"])
    def editar(identificador):
        return formulario_libro(identificador)

    @app.route("/libros/<int:identificador>/eliminar", methods=["GET", "POST"])
    def eliminar(identificador):
        error = ""
        with bd() as db:
            libro = datos.consultar(db, identificador)
            if libro is None:
                abort(404)
            if request.method == "POST":
                try:
                    datos.eliminar(db, identificador)
                    flash(f"Libro «{libro[1]}» eliminado.")
                    return redirect(url_for("inicio"), code=303)
                except ReglaNegocio as regla:
                    error = str(regla)
        return render_template("eliminar.html", libro=libro, error=error)

    # -------------------------------------------------------------- socios

    @app.get("/socios")
    def socios():
        with bd() as db:
            return render_template("socios.html", socios=datos.listar_socios(db))

    @app.route("/socios/nuevo", methods=["GET", "POST"])
    def nuevo_socio():
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip()
        error = ""
        if request.method == "POST":
            try:
                with bd() as db:
                    datos.crear_socio(db, nombre, correo)
                flash("Socio registrado.")
                return redirect(url_for("socios"), code=303)
            except ReglaNegocio as regla:
                error = str(regla)
        return render_template("socio.html", nombre=nombre, correo=correo, error=error)

    # ----------------------------------------------------------- préstamos

    @app.get("/prestamos")
    def prestamos():
        estado = "vencidos" if request.args.get("estado") == "vencidos" else "activos"
        with bd() as db:
            filas = datos.listar_prestamos(db, estado)
        return render_template("prestamos.html", prestamos=filas, estado=estado)

    @app.route("/prestamos/nuevo", methods=["GET", "POST"])
    def nuevo_prestamo():
        error = ""
        elegido = {"libro": request.values.get("libro", ""), "socio": request.form.get("socio", "")}
        with bd() as db:
            if request.method == "POST":
                try:
                    libro_id = int(elegido["libro"] or 0)
                    socio_id = int(elegido["socio"] or 0)
                    datos.prestar(db, libro_id, socio_id)
                    flash("Préstamo registrado.")
                    return redirect(url_for("prestamos"), code=303)
                except (ReglaNegocio, ValueError) as regla:
                    error = str(regla) if isinstance(regla, ReglaNegocio) else "Selecciona un libro y un socio."
            libros, socios_ = datos.listar(db), datos.listar_socios(db)
        return render_template("prestamo.html", libros=libros, socios=socios_, elegido=elegido, error=error)

    @app.route("/prestamos/<int:identificador>/devolver", methods=["GET", "POST"])
    def devolver(identificador):
        error = ""
        with bd() as db:
            prestamo = datos.consultar_prestamo(db, identificador)
            if prestamo is None:
                abort(404)
            if request.method == "POST":
                try:
                    datos.devolver(db, identificador)
                    flash(f"Devolución de «{prestamo[1]}» registrada.")
                    return redirect(url_for("prestamos"), code=303)
                except ReglaNegocio as regla:
                    error = str(regla)
        return render_template("devolver.html", prestamo=prestamo, error=error)

    @app.errorhandler(404)
    def no_encontrado(_):
        return render_template("404.html"), 404

    return app


if __name__ == "__main__":
    crear_app().run(host="127.0.0.1", port=5000)
