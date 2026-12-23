"""Test dei dati dimostrativi."""

from __future__ import annotations

from gestionale.domain.models import StatoOrdine, TipoConteggio
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService
from gestionale.services.seed import popola_demo


def test_il_seed_popola_uno_scenario_completo(
    magazzino: MagazzinoService, menu: MenuService, ordini: OrdiniService
) -> None:
    assert popola_demo(magazzino, menu, ordini) is True

    ingredienti = magazzino.elenca()
    assert len(ingredienti) >= 5
    assert any(i.conteggio is TipoConteggio.STIMATO for i in ingredienti)
    assert any(i.conteggio is TipoConteggio.ESATTO for i in ingredienti)
    assert any(i.prezzo_acquisto_cent is None for i in ingredienti)
    assert magazzino.ingredienti_sotto_soglia(), "Serve un ingrediente sotto soglia"

    piatti = menu.elenca_con_disponibilita(solo_attivi=False)
    assert any(voce.porzioni_disponibili is None for voce in piatti), "Serve un piatto senza ricetta"
    assert any(not voce.disponibile for voce in piatti), "Serve un piatto non producibile"
    assert any(voce.piatto.del_giorno for voce in piatti), "Serve un piatto del giorno"

    chiusi = ordini.riepiloghi((StatoOrdine.CHIUSO,))
    assert len(chiusi) == 1
    assert chiusi[0].ordine.totale_cent is not None
    assert chiusi[0].totale_cent > 0

    aperti = ordini.riepiloghi((StatoOrdine.APERTO,))
    assert len(aperti) == 1
    assert aperti[0].numero_righe == 2


def test_il_seed_e_idempotente(
    magazzino: MagazzinoService, menu: MenuService, ordini: OrdiniService
) -> None:
    popola_demo(magazzino, menu, ordini)
    quanti_ingredienti = len(magazzino.elenca())
    quanti_piatti = len(menu.elenca_con_disponibilita(solo_attivi=False))

    assert popola_demo(magazzino, menu, ordini) is False
    assert len(magazzino.elenca()) == quanti_ingredienti
    assert len(menu.elenca_con_disponibilita(solo_attivi=False)) == quanti_piatti


def test_dopo_il_seed_l_invio_scarica_il_magazzino(
    magazzino: MagazzinoService, menu: MenuService, ordini: OrdiniService
) -> None:
    popola_demo(magazzino, menu, ordini)
    aperto = ordini.riepiloghi((StatoOrdine.APERTO,))[0].ordine

    prima = {i.nome: i.giacenza for i in magazzino.elenca()}
    ordini.invia_ordine(aperto.id)
    dopo = {i.nome: i.giacenza for i in magazzino.elenca()}

    assert any(dopo[nome] < prima[nome] for nome in prima)
