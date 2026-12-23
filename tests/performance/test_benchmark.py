"""Test di performance delle operazioni piu' pesanti dell'applicazione.

Usano il plugin pytest-benchmark: ogni operazione viene eseguita piu' volte e
il plugin raccoglie min, media, mediana e deviazione standard dei tempi.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable

import pytest

from gestionale.domain.models import Ingrediente, Piatto, TipoConteggio, Unita
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService

# Dimensioni di un menu.
NUM_INGREDIENTI = 60
NUM_PIATTI = 120
INGREDIENTI_PER_PIATTO = 6

# Giacenza abbondante: nessun invio deve fallire per magazzino insufficiente,
# altrimenti si misurerebbe il percorso d'errore invece di quello normale.
GIACENZA_ABBONDANTE = 10_000_000


def _verifica_soglia(benchmark, soglia_secondi: float) -> None:
    """Fa fallire il test se la mediana dei tempi supera la soglia.

    Con ``--benchmark-disable`` l'operazione viene eseguita una sola volta come
    un test normale e non ci sono tempi da confrontare.
    """
    if benchmark.disabled:
        return
    assert benchmark.stats.stats.median < soglia_secondi


@pytest.fixture
def menu_grande(
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> list[Piatto]:
    """Magazzino e menu di grandi dimensioni, con ricette che si sovrappongono."""
    ingredienti = [
        crea_ingrediente(
            nome=f"Ingrediente {i}",
            unita=Unita.G,
            conteggio=TipoConteggio.ESATTO,
            giacenza=GIACENZA_ABBONDANTE,
        )
        for i in range(NUM_INGREDIENTI)
    ]
    piatti = []
    for p in range(NUM_PIATTI):
        ricetta = {
            ingredienti[(p + k) % NUM_INGREDIENTI].id: 10 + k
            for k in range(INGREDIENTI_PER_PIATTO)
        }
        piatti.append(crea_piatto(nome=f"Piatto {p}", prezzo_cent=1000, ricetta=ricetta))
    return piatti


def test_disponibilita_del_menu(benchmark, menu: MenuService, menu_grande: list[Piatto]) -> None:
    """Calcolo delle porzioni disponibili per tutto il menu."""
    risultato = benchmark(menu.elenca_con_disponibilita)

    assert len(risultato) == NUM_PIATTI
    _verifica_soglia(benchmark, 0.025)


def test_invio_ordine_con_scarico_del_magazzino(
    benchmark, ordini: OrdiniService, menu_grande: list[Piatto]
) -> None:
    """Invio in cucina di un ordine da 10 piatti diversi, con scarico del magazzino.
    """
    tavoli = itertools.count(1)

    def prepara_ordine():
        ordine = ordini.apri_ordine(f"T{next(tavoli)}")
        for piatto in menu_grande[:10]:
            ordini.aggiungi_riga(ordine.id, piatto.id, 2)
        return (ordine.id,), {}

    esito = benchmark.pedantic(ordini.invia_ordine, setup=prepara_ordine, rounds=30)

    assert esito is not None
    _verifica_soglia(benchmark, 0.01)


def test_inserimento_ingredienti(benchmark, magazzino: MagazzinoService) -> None:
    """Inserimento di 100 ingredienti, ciascuno con il proprio carico iniziale."""
    lotti = itertools.count(1)

    def inserisci_cento() -> None:
        lotto = next(lotti)
        for i in range(100):
            magazzino.crea_ingrediente(
                nome=f"Lotto {lotto} articolo {i}",
                unita=Unita.PZ,
                conteggio=TipoConteggio.ESATTO,
                giacenza_iniziale=50,
            )

    benchmark.pedantic(inserisci_cento, rounds=10)

    assert len(magazzino.elenca()) >= 100
    _verifica_soglia(benchmark, 1.0)
