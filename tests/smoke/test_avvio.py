"""Smoke test: l'applicazione si costruisce davvero.

Richiedono un display: dove non c'e', vengono saltati con un motivo esplicito
invece di fallire. Non simulano clic: sarebbe fragile e non aggiungerebbe nulla.
"""

from __future__ import annotations

import pytest

from gestionale import __version__
from gestionale.persistence.db import connetti, inizializza_schema
from gestionale.services.seed import popola_demo

pytestmark = pytest.mark.gui


@pytest.fixture
def finestra():
    """Costruisce l'applicazione completa su un database in memoria con il seed."""
    tkinter = pytest.importorskip("tkinter", reason="Tkinter non e' installato")
    try:
        prova = tkinter.Tk()
    except tkinter.TclError as errore:  # pragma: no cover - dipende dall'ambiente
        pytest.skip(f"Nessun display disponibile per Tkinter: {errore}")
    prova.destroy()

    from gestionale.__main__ import costruisci_servizi
    from gestionale.ui.app import App

    conn = connetti(":memory:")
    inizializza_schema(conn)
    servizi = costruisci_servizi(conn)
    popola_demo(servizi.magazzino, servizi.menu, servizi.ordini)
    app = App(
        magazzino=servizi.magazzino,
        menu=servizi.menu,
        ordini=servizi.ordini,
        percorso_db=":memory:",
    )
    yield app
    app.destroy()
    conn.close()


def test_la_finestra_si_costruisce_con_i_tre_tab(finestra) -> None:
    schede = [finestra._notebook.tab(indice, "text") for indice in finestra._notebook.tabs()]
    assert schede == ["Magazzino", "Menu", "Ordini"]
    assert __version__ in finestra._stato.cget("text")


def test_il_tab_ordini_si_popola(finestra) -> None:
    finestra.tab_ordini.aggiorna()
    righe = finestra.tab_ordini._tabella_ordini.albero.get_children()
    assert len(righe) >= 1
