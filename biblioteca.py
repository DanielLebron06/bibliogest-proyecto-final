"""Consola de BiblioGest (evolución del CRUD de la Tarea 3)."""

import argparse
import sqlite3
import sys

import datos


def mostrar_libros(filas, mensaje_vacio):
    if not filas:
        print(mensaje_vacio)
    for identificador, titulo, autor, ejemplares, disponibles in filas:
        print(f"{identificador} | {titulo} | {autor} | {disponibles}/{ejemplares} disponibles")


def registrar(db, args):
    print(f"Libro registrado con ID {datos.crear(db, args.titulo, args.autor, args.ejemplares)}.")


def consultar(db, args):
    if args.id is None:
        mostrar_libros(datos.listar(db), "El catálogo está vacío.")
        return
    libro = datos.consultar(db, args.id)
    if libro is None:
        raise ValueError(f"No existe un libro con ID {args.id}.")
    mostrar_libros([libro], "")


def editar(db, args):
    if args.titulo is None and args.autor is None and args.ejemplares is None:
        raise ValueError("Indica --titulo, --autor, --ejemplares o una combinación.")
    if not datos.editar(db, args.id, args.titulo, args.autor, args.ejemplares):
        raise ValueError(f"No existe un libro con ID {args.id}.")
    print(f"Libro {args.id} actualizado.")


def eliminar(db, args):
    if not datos.eliminar(db, args.id):
        raise ValueError(f"No existe un libro con ID {args.id}.")
    print(f"Libro {args.id} eliminado.")


def buscar(db, args):
    mostrar_libros(datos.buscar(db, args.termino), "No se encontraron coincidencias.")


def crear_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=datos.DB_PREDETERMINADA, help="Ruta del archivo SQLite.")
    comandos = parser.add_subparsers(dest="comando", required=True)
    crear = comandos.add_parser("crear", help="Registrar un libro.")
    crear.add_argument("titulo")
    crear.add_argument("autor")
    crear.add_argument("--ejemplares", type=int, default=1)
    crear.set_defaults(ejecutar=registrar)
    listar = comandos.add_parser("listar", help="Ver el catálogo o consultar un ID.")
    listar.add_argument("id", nargs="?", type=int)
    listar.set_defaults(ejecutar=consultar)
    modificar = comandos.add_parser("editar", help="Cambiar título, autor o ejemplares.")
    modificar.add_argument("id", type=int)
    modificar.add_argument("--titulo")
    modificar.add_argument("--autor")
    modificar.add_argument("--ejemplares", type=int)
    modificar.set_defaults(ejecutar=editar)
    borrar = comandos.add_parser("eliminar", help="Eliminar el libro indicado.")
    borrar.add_argument("id", type=int)
    borrar.set_defaults(ejecutar=eliminar)
    busqueda = comandos.add_parser("buscar", help="Buscar texto en el título o el autor.")
    busqueda.add_argument("termino")
    busqueda.set_defaults(ejecutar=buscar)
    return parser


def main():
    args = crear_parser().parse_args()
    try:
        with datos.abrir(args.db) as db:
            args.ejecutar(db, args)
    except (sqlite3.Error, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
