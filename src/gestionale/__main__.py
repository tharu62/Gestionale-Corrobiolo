"""Entry point: argument parsing, database path, wiring, and startup.

This is the only module that builds the connection, repositories, and
services: no singletons, no global variables. That choice is what lets tests
spin up the whole application on an in-memory database.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from gestionale import __version__
from gestionale.persistence.db import connetti, inizializza_schema
from gestionale.persistence.repositories import (
    IngredienteRepository,
    MovimentoRepository,
    OrdineRepository,
    PiattoRepository,
)
from gestionale.services.seed import popola_demo
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService


PERCORSO_PREDEFINITO = Path.home() / ".gestionale" / "gestionale.db"
VARIABILE_AMBIENTE = "GESTIONALE_DB"

logger = logging.getLogger("gestionale")


@dataclass(frozen=True)
class Servizi:
    """The application's three services, already wired to the database."""

    magazzino: MagazzinoService
    menu: MenuService
    ordini: OrdiniService


def risolvi_percorso_db(indicato: str | None) -> str:
    """
    Decides which database to use.

    Precedence: the command-line argument, then the ``GESTIONALE_DB``
    environment variable, then the default path in the user's home directory.

    Args:
        indicato: value of the ``--db`` option, if given.

    Returns:
        The database path, as a string. For an on-disk path, the containing
        directory is created if missing.
    """

    percorso = indicato or os.environ.get(VARIABILE_AMBIENTE) or str(PERCORSO_PREDEFINITO)
    if percorso != ":memory:":
        Path(percorso).expanduser().parent.mkdir(parents=True, exist_ok=True)
        percorso = str(Path(percorso).expanduser())
    return percorso


def costruisci_servizi(
    conn: sqlite3.Connection, clock: Callable[[], datetime] = datetime.now
) -> Servizi:
    """
    Builds repositories and services on the given connection.

    Args:
        conn: database connection, with the schema already created.
        clock: function returning the current timestamp.

    Returns:
        The three services, ready to use.
    """

    ingredienti = IngredienteRepository(conn)
    movimenti = MovimentoRepository(conn)
    piatti = PiattoRepository(conn)
    ordini_repo = OrdineRepository(conn)
    return Servizi(
        magazzino=MagazzinoService(conn, ingredienti, movimenti, piatti, clock),
        menu=MenuService(conn, piatti, ingredienti, clock),
        ordini=OrdiniService(conn, ordini_repo, piatti, ingredienti, movimenti, clock),
    )


def _costruisci_parser() -> argparse.ArgumentParser:
    """Builds the command-line argument parser."""

    parser = argparse.ArgumentParser(
        prog="gestionale",
        description="Gestionale di magazzino, menu e ordini per la postazione cassa.",
    )
    parser.add_argument(
        "--db",
        metavar="PERCORSO",
        help="percorso del database da usare; ':memory:' per una sessione volatile",
    )
    parser.add_argument(
        "--seed-demo",
        action="store_true",
        help="popola dati dimostrativi se il database e' vuoto",
    )
    parser.add_argument("--version", action="version", version=f"gestionale {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """
    Starts the application.

    Args:
        argv: command-line arguments; defaults to the process arguments.

    Returns:
        The process exit code.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    argomenti = _costruisci_parser().parse_args(argv)

    percorso = risolvi_percorso_db(argomenti.db)
    conn = connetti(percorso)
    inizializza_schema(conn)
    servizi = costruisci_servizi(conn)

    if argomenti.seed_demo:
        if popola_demo(servizi.magazzino, servizi.menu, servizi.ordini):
            logger.info("Dati dimostrativi inseriti.")
        else:
            logger.info("Il database contiene gia' dei dati: nessun inserimento.")

    # Deferred import so `--version` and `--seed-demo` still work where
    # Tkinter is not installed.
    from gestionale.ui.app import App  # pylint: disable=import-outside-toplevel

    app = App(
        magazzino=servizi.magazzino,
        menu=servizi.menu,
        ordini=servizi.ordini,
        percorso_db=percorso,
    )
    app.mainloop()
    conn.close()
    return 0


if __name__ == "__main__": 
    raise SystemExit(main())
