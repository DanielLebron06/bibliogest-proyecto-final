"""Carga datos de demostración en BiblioGest (útil para la presentación del Release 1)."""

import argparse
from datetime import date, timedelta

import datos

LIBROS = [
    ("La mañosa", "Juan Bosch", 3),
    ("Over", "Ramón Marrero Aristy", 2),
    ("Enriquillo", "Manuel de Jesús Galván", 2),
    ("Cien años de soledad", "Gabriel García Márquez", 4),
    ("Veinte poemas de amor", "Pablo Neruda", 1),
    ("Clean Code", "Robert C. Martin", 2),
]
SOCIOS = [
    ("Ana Pérez", "ana.perez@correo.com"),
    ("Luis Gómez", "luis.gomez@correo.com"),
    ("María Rodríguez", "maria.rodriguez@correo.com"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=datos.DB_PREDETERMINADA)
    args = parser.parse_args()
    hoy = date.today()
    with datos.abrir(args.db) as db:
        if datos.listar(db):
            print("La base ya tiene libros; no se cargó nada.")
            return
        libros = [datos.crear(db, *libro) for libro in LIBROS]
        socios = [datos.crear_socio(db, *socio) for socio in SOCIOS]
        datos.prestar(db, libros[0], socios[0], hoy - timedelta(days=20))
        datos.prestar(db, libros[4], socios[1], hoy - timedelta(days=3))
        datos.prestar(db, libros[3], socios[2], hoy)
    print(f"Datos de demostración cargados en {args.db}.")


if __name__ == "__main__":
    main()
