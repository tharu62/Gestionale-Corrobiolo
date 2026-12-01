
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

    magazzino: MagazzinoService
    menu: MenuService
    ordini: OrdiniService


def risolvi_percorso_db(indicato: str | None) -> str:

    percorso = indicato or os.environ.get(VARIABILE_AMBIENTE) or str(PERCORSO_PREDEFINITO)
    if percorso != ":memory:":
        Path(percorso).expanduser().parent.mkdir(parents=True, exist_ok=True)
        percorso = str(Path(percorso).expanduser())
    return percorso


def costruisci_servizi(
    conn: sqlite3.Connection, clock: Callable[[], datetime] = datetime.now
) -> Servizi:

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

    from gestionale.ui.app import App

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
