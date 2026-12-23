"""Fixture condivise: database in memoria, repository, service e dati di prova."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime

import pytest

from gestionale.domain.models import Ingrediente, Piatto, TipoConteggio, Unita
from gestionale.persistence.db import connetti, inizializza_schema
from gestionale.persistence.repositories import (
    IngredienteRepository,
    MovimentoRepository,
    OrdineRepository,
    PiattoRepository,
)
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService

ISTANTE = datetime(2026, 11, 28, 19, 30, 0)


@pytest.fixture
def clock() -> Callable[[], datetime]:
    """Orologio fisso: i timestamp nei test sono prevedibili."""
    return lambda: ISTANTE


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    """Connessione a un database in memoria con lo schema creato."""
    connessione = connetti(":memory:")
    inizializza_schema(connessione)
    yield connessione
    connessione.close()


@pytest.fixture
def ingredienti_repo(conn: sqlite3.Connection) -> IngredienteRepository:
    """Repository degli ingredienti."""
    return IngredienteRepository(conn)


@pytest.fixture
def movimenti_repo(conn: sqlite3.Connection) -> MovimentoRepository:
    """Repository dei movimenti."""
    return MovimentoRepository(conn)


@pytest.fixture
def piatti_repo(conn: sqlite3.Connection) -> PiattoRepository:
    """Repository dei piatti."""
    return PiattoRepository(conn)


@pytest.fixture
def ordini_repo(conn: sqlite3.Connection) -> OrdineRepository:
    """Repository degli ordini."""
    return OrdineRepository(conn)


@pytest.fixture
def magazzino(
    conn: sqlite3.Connection,
    ingredienti_repo: IngredienteRepository,
    movimenti_repo: MovimentoRepository,
    piatti_repo: PiattoRepository,
    clock: Callable[[], datetime],
) -> MagazzinoService:
    """Service dell'area magazzino."""
    return MagazzinoService(conn, ingredienti_repo, movimenti_repo, piatti_repo, clock)


@pytest.fixture
def menu(
    conn: sqlite3.Connection,
    piatti_repo: PiattoRepository,
    ingredienti_repo: IngredienteRepository,
    clock: Callable[[], datetime],
) -> MenuService:
    """Service dell'area menu."""
    return MenuService(conn, piatti_repo, ingredienti_repo, clock)


@pytest.fixture
def ordini(
    conn: sqlite3.Connection,
    ordini_repo: OrdineRepository,
    piatti_repo: PiattoRepository,
    ingredienti_repo: IngredienteRepository,
    movimenti_repo: MovimentoRepository,
    clock: Callable[[], datetime],
) -> OrdiniService:
    """Service dell'area ordini."""
    return OrdiniService(
        conn, ordini_repo, piatti_repo, ingredienti_repo, movimenti_repo, clock
    )


@pytest.fixture
def crea_ingrediente(magazzino: MagazzinoService) -> Callable[..., Ingrediente]:
    """Factory di ingredienti di prova."""

    def _crea(
        nome: str = "Farina",
        unita: Unita = Unita.G,
        conteggio: TipoConteggio = TipoConteggio.ESATTO,
        giacenza: int = 1000,
        soglia: int = 0,
        prezzo: int | None = None,
    ) -> Ingrediente:
        return magazzino.crea_ingrediente(
            nome=nome,
            unita=unita,
            conteggio=conteggio,
            giacenza_iniziale=giacenza,
            soglia_minima=soglia,
            prezzo_acquisto_cent=prezzo,
        )

    return _crea


@pytest.fixture
def crea_piatto(menu: MenuService) -> Callable[..., Piatto]:
    """Factory di piatti di prova."""

    def _crea(
        nome: str = "Pizza",
        categoria: str = "Pizze",
        prezzo_cent: int = 800,
        ricetta: dict[int, int] | None = None,
    ) -> Piatto:
        piatto = menu.crea_piatto(nome=nome, categoria=categoria, prezzo_cent=prezzo_cent)
        if ricetta:
            menu.imposta_ricetta(piatto.id, ricetta)
        return piatto

    return _crea
