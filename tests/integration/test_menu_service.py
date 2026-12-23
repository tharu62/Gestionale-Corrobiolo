"""Test dei casi d'uso dell'area menu."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gestionale.domain.errors import ConflittoError, NonTrovatoError, ValidazioneError
from gestionale.domain.models import Ingrediente, Piatto, TipoConteggio, Unita
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService


def test_creazione_piatto(menu: MenuService) -> None:
    piatto = menu.crea_piatto(nome="Pizza margherita", categoria="Pizze", prezzo_cent=800)
    assert piatto.attivo is True
    assert piatto.del_giorno is False
    assert menu.ricetta(piatto.id) == {}


@pytest.mark.parametrize("variante", ["Pizza", "pizza", "  PIZZA "])
def test_nome_piatto_duplicato(menu: MenuService, variante: str) -> None:
    menu.crea_piatto(nome="Pizza", prezzo_cent=800)
    with pytest.raises(ConflittoError):
        menu.crea_piatto(nome=variante, prezzo_cent=900)


@pytest.mark.parametrize("prezzo", [0, -100])
def test_prezzo_non_positivo_rifiutato(menu: MenuService, prezzo: int) -> None:
    with pytest.raises(ValidazioneError):
        menu.crea_piatto(nome="Pizza", prezzo_cent=prezzo)


def test_cambio_prezzo_non_altera_le_righe_gia_inserite(
    menu: MenuService, ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza", prezzo_cent=800)
    ordine = ordini.apri_ordine("3")
    ordini.aggiungi_riga(ordine.id, piatto.id, 2)

    menu.aggiorna_piatto(piatto.id, nome="Pizza", categoria="Pizze", prezzo_cent=1000)

    dettaglio = ordini.dettaglio(ordine.id)
    assert dettaglio.righe[0].riga.prezzo_unitario_cent == 800
    assert dettaglio.totale_cent == 1600


def test_imposta_ricetta_sostituisce_tutto(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=5000)
    lievito = crea_ingrediente(nome="Lievito", giacenza=500)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 250, lievito.id: 5})

    menu.imposta_ricetta(piatto.id, {farina.id: 300})
    assert menu.ricetta(piatto.id) == {farina.id: 300}


def test_ricetta_vuota_riporta_il_piatto_a_sempre_disponibile(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=0)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 250})
    menu.imposta_ricetta(piatto.id, {})

    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.porzioni_disponibili is None
    assert voce.disponibile is True


def test_ricetta_con_ingrediente_ripetuto_rifiutata(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=1000)
    piatto = crea_piatto(nome="Pizza")
    with pytest.raises(ValidazioneError):
        menu.imposta_ricetta(piatto.id, [(farina.id, 100), (farina.id, 200)])


def test_ricetta_con_quantita_non_positiva_rifiutata(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=1000)
    piatto = crea_piatto(nome="Pizza")
    with pytest.raises(ValidazioneError):
        menu.imposta_ricetta(piatto.id, {farina.id: 0})


def test_ricetta_con_ingrediente_disattivato_rifiutata(
    menu: MenuService,
    magazzino: MagazzinoService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=1000)
    magazzino.disattiva_ingrediente(farina.id)
    piatto = crea_piatto(nome="Pizza")
    with pytest.raises(ConflittoError):
        menu.imposta_ricetta(piatto.id, {farina.id: 100})


def test_ricetta_con_ingrediente_inesistente_rifiutata(
    menu: MenuService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    with pytest.raises(NonTrovatoError):
        menu.imposta_ricetta(piatto.id, {999: 100})


def test_disponibilita_calcolata_sul_magazzino(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    tagliatelle = crea_ingrediente(nome="Tagliatelle", giacenza=1000)
    ragu = crea_ingrediente(nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=450)
    piatto = crea_piatto(
        nome="Tagliatelle al ragu", ricetta={tagliatelle.id: 120, ragu.id: 150}
    )

    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.porzioni_disponibili == 3
    assert voce.disponibile is True
    assert voce.ingredienti_mancanti == ()


def test_piatto_non_producibile_elenca_gli_ingredienti_mancanti(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    carasau = crea_ingrediente(nome="Pane carasau", unita=Unita.PZ, giacenza=0)
    piatto = crea_piatto(nome="Tagliere", ricetta={carasau.id: 2})

    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.porzioni_disponibili == 0
    assert voce.disponibile is False
    assert voce.ingredienti_mancanti == ("Pane carasau",)


def test_un_ingrediente_disattivato_vale_come_giacenza_zero(
    menu: MenuService,
    magazzino: MagazzinoService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=5000)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 250})
    magazzino.disattiva_ingrediente(farina.id)

    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.porzioni_disponibili == 0
    assert voce.disponibile is False


def test_piatto_del_giorno_si_attiva_e_si_disattiva(
    menu: MenuService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Zuppa")
    menu.imposta_del_giorno(piatto.id, True)
    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.piatto.del_giorno is True

    menu.imposta_del_giorno(piatto.id, False)
    voce = next(v for v in menu.elenca_con_disponibilita() if v.piatto.id == piatto.id)
    assert voce.piatto.del_giorno is False


def test_disattivazione_bloccata_se_il_piatto_e_in_un_ordine_aperto(
    menu: MenuService, ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("4")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    with pytest.raises(ConflittoError) as errore:
        menu.disattiva_piatto(piatto.id)
    assert errore.value.dettagli == (ordine.id,)


def test_disattivazione_ammessa_dopo_la_chiusura_dell_ordine(
    menu: MenuService, ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("4")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    ordini.invia_ordine(ordine.id)
    ordini.chiudi_ordine(ordine.id)

    menu.disattiva_piatto(piatto.id)
    assert menu.elenca_con_disponibilita(solo_attivi=True) == []


def test_costo_materia_prima(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    tagliatelle = crea_ingrediente(nome="Tagliatelle", giacenza=1000, prezzo=1)
    ragu = crea_ingrediente(nome="Ragu", giacenza=1000, prezzo=2)
    piatto = crea_piatto(nome="Primo", ricetta={tagliatelle.id: 120, ragu.id: 150})
    assert menu.costo_materia_prima(piatto.id) == 120 + 300


def test_costo_materia_prima_ignoto_se_manca_un_prezzo(
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    con_prezzo = crea_ingrediente(nome="Tagliatelle", giacenza=1000, prezzo=1)
    senza_prezzo = crea_ingrediente(nome="Ragu", giacenza=1000)
    piatto = crea_piatto(
        nome="Primo", ricetta={con_prezzo.id: 120, senza_prezzo.id: 150}
    )
    assert menu.costo_materia_prima(piatto.id) is None
