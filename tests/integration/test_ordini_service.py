"""Test dei casi d'uso dell'area ordini, invio con scarico automatico compreso."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gestionale.domain.errors import (
    ConflittoError,
    MagazzinoInsufficienteError,
    TransizioneNonValidaError,
    ValidazioneError,
)
from gestionale.domain.models import (
    Ingrediente,
    Piatto,
    StatoOrdine,
    TipoConteggio,
    TipoMovimento,
    Unita,
)
from gestionale.persistence.repositories import IngredienteRepository, MovimentoRepository
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService


# ------------------------------------------------------------------ apertura e righe


def test_apertura_ordine(ordini: OrdiniService) -> None:
    ordine = ordini.apri_ordine(" 12 ")
    assert ordine.tavolo == "12"
    assert ordine.stato is StatoOrdine.APERTO
    assert ordini.dettaglio(ordine.id).righe == ()


def test_tavolo_vuoto_rifiutato(ordini: OrdiniService) -> None:
    with pytest.raises(ValidazioneError):
        ordini.apri_ordine("   ")


def test_due_ordini_aperti_sullo_stesso_tavolo_sono_ammessi(ordini: OrdiniService) -> None:
    primo = ordini.apri_ordine("5")
    secondo = ordini.apri_ordine("5")
    assert primo.id != secondo.id


def test_la_riga_copia_il_prezzo_e_non_tocca_il_magazzino(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=5000)
    piatto = crea_piatto(nome="Pizza", prezzo_cent=800, ricetta={farina.id: 250})
    ordine = ordini.apri_ordine("1")

    riga = ordini.aggiungi_riga(ordine.id, piatto.id, 3, note="senza basilico")

    assert riga.prezzo_unitario_cent == 800
    assert riga.subtotale_cent == 2400
    assert riga.note == "senza basilico"
    assert magazzino.elenca()[0].giacenza == 5000


def test_quantita_non_positiva_rifiutata(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("1")
    with pytest.raises(ValidazioneError):
        ordini.aggiungi_riga(ordine.id, piatto.id, 0)


def test_piatto_fuori_menu_non_ordinabile(
    ordini: OrdiniService, menu: MenuService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    menu.disattiva_piatto(piatto.id)
    ordine = ordini.apri_ordine("1")
    with pytest.raises(ConflittoError):
        ordini.aggiungi_riga(ordine.id, piatto.id, 1)


def test_le_righe_si_modificano_solo_a_ordine_aperto(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Coperto", prezzo_cent=200)
    ordine = ordini.apri_ordine("1")
    riga = ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    ordini.invia_ordine(ordine.id)

    with pytest.raises(TransizioneNonValidaError):
        ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    with pytest.raises(TransizioneNonValidaError):
        ordini.modifica_quantita_riga(riga.id, 2)
    with pytest.raises(TransizioneNonValidaError):
        ordini.rimuovi_riga(riga.id)


def test_modifica_quantita_conserva_il_prezzo(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza", prezzo_cent=800)
    ordine = ordini.apri_ordine("1")
    riga = ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    aggiornata = ordini.modifica_quantita_riga(riga.id, 4)
    assert aggiornata.quantita == 4
    assert aggiornata.prezzo_unitario_cent == 800


def test_rimozione_riga(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("1")
    riga = ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    ordini.rimuovi_riga(riga.id)
    assert ordini.dettaglio(ordine.id).righe == ()


# ------------------------------------------------------------------------- invio


def test_invio_scarica_il_magazzino(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    movimenti_repo: MovimentoRepository,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=5000)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 250})
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 2)

    esito = ordini.invia_ordine(ordine.id)

    assert esito.movimenti_creati == 1
    assert magazzino.elenca()[0].giacenza == 4500
    assert ordini.dettaglio(ordine.id).ordine.stato is StatoOrdine.INVIATO
    assert ordini.dettaglio(ordine.id).ordine.inviato_il is not None
    movimenti = movimenti_repo.elenca_per_ordine(ordine.id)
    assert len(movimenti) == 1
    assert movimenti[0].tipo is TipoMovimento.SCARICO_ORDINE
    assert movimenti[0].delta == -500
    assert movimenti[0].ordine_id == ordine.id


def test_invio_aggrega_il_consumo_fra_righe_diverse(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    ragu = crea_ingrediente(nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=2000)
    tagliatelle = crea_ingrediente(nome="Tagliatelle", giacenza=3000)
    primo = crea_piatto(nome="Tagliatelle", ricetta={tagliatelle.id: 120, ragu.id: 150})
    secondo = crea_piatto(nome="Lasagne", ricetta={ragu.id: 200})
    ordine = ordini.apri_ordine("8")
    ordini.aggiungi_riga(ordine.id, primo.id, 2)
    ordini.aggiungi_riga(ordine.id, secondo.id, 3)

    esito = ordini.invia_ordine(ordine.id)

    giacenze = {ingrediente.nome: ingrediente.giacenza for ingrediente in magazzino.elenca()}
    assert giacenze["Ragu"] == 2000 - (150 * 2 + 200 * 3)
    assert giacenze["Tagliatelle"] == 3000 - 240
    assert esito.movimenti_creati == 2


def test_invio_bloccato_lascia_tutto_intatto(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    movimenti_repo: MovimentoRepository,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    fusto = crea_ingrediente(
        nome="Fusto IPA", unita=Unita.ML, giacenza=500, conteggio=TipoConteggio.ESATTO
    )
    birra = crea_piatto(nome="Birra IPA", ricetta={fusto.id: 400})
    ordine = ordini.apri_ordine("2")
    ordini.aggiungi_riga(ordine.id, birra.id, 2)

    with pytest.raises(MagazzinoInsufficienteError) as errore:
        ordini.invia_ordine(ordine.id)

    carenza = errore.value.carenze[0]
    assert carenza.nome == "Fusto IPA"
    assert carenza.richiesto == 800
    assert carenza.disponibile == 500
    # Il database deve essere rimasto come prima.
    assert magazzino.elenca()[0].giacenza == 500
    assert ordini.dettaglio(ordine.id).ordine.stato is StatoOrdine.APERTO
    assert movimenti_repo.elenca_per_ordine(ordine.id) == []


def test_gli_ingredienti_stimati_non_bloccano_l_invio(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    ragu = crea_ingrediente(nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=100)
    piatto = crea_piatto(nome="Lasagne", ricetta={ragu.id: 200})
    ordine = ordini.apri_ordine("9")
    ordini.aggiungi_riga(ordine.id, piatto.id, 2)

    esito = ordini.invia_ordine(ordine.id)

    assert magazzino.elenca()[0].giacenza == -300
    assert esito.stime_coinvolte == ("Ragu",)


def test_un_ordine_di_soli_piatti_senza_ricetta_si_invia_senza_movimenti(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    coperto = crea_piatto(nome="Coperto", prezzo_cent=200)
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, coperto.id, 4)

    esito = ordini.invia_ordine(ordine.id)

    assert esito.movimenti_creati == 0
    assert ordini.dettaglio(ordine.id).ordine.stato is StatoOrdine.INVIATO


def test_un_ordine_vuoto_non_si_invia(ordini: OrdiniService) -> None:
    ordine = ordini.apri_ordine("1")
    with pytest.raises(ValidazioneError):
        ordini.invia_ordine(ordine.id)


def test_lo_stesso_ordine_non_si_invia_due_volte(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Coperto", prezzo_cent=200)
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    ordini.invia_ordine(ordine.id)
    with pytest.raises(TransizioneNonValidaError):
        ordini.invia_ordine(ordine.id)


@pytest.mark.parametrize(
    ("giacenza", "soglia", "atteso"),
    [(1000, 500, False), (700, 500, True), (600, 0, False)],
)
def test_avviso_di_soglia_dopo_l_invio(
    ordini: OrdiniService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
    giacenza: int,
    soglia: int,
    atteso: bool,
) -> None:
    """L'avviso scatta quando la giacenza scende a soglia o sotto, e solo con soglia > 0."""
    farina = crea_ingrediente(nome="Farina", giacenza=giacenza, soglia=soglia)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 300})
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)

    esito = ordini.invia_ordine(ordine.id)

    assert bool(esito.avvisi_sotto_soglia) is atteso


# --------------------------------------------------------------- chiusura e annullo


def test_chiusura_congela_il_totale(
    ordini: OrdiniService, menu: MenuService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza", prezzo_cent=800)
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 2)
    ordini.invia_ordine(ordine.id)

    chiuso = ordini.chiudi_ordine(ordine.id)
    assert chiuso.stato is StatoOrdine.CHIUSO
    assert chiuso.totale_cent == 1600
    assert chiuso.chiuso_il is not None

    menu.aggiorna_piatto(piatto.id, nome="Pizza", categoria="", prezzo_cent=2000)
    assert ordini.dettaglio(ordine.id).totale_cent == 1600


def test_un_ordine_aperto_non_si_chiude(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    with pytest.raises(TransizioneNonValidaError):
        ordini.chiudi_ordine(ordine.id)


def test_annullo_di_un_ordine_aperto_non_genera_movimenti(
    ordini: OrdiniService,
    movimenti_repo: MovimentoRepository,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=1000)
    piatto = crea_piatto(nome="Pizza", ricetta={farina.id: 250})
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)

    annullato = ordini.annulla_ordine(ordine.id, "cliente andato via")

    assert annullato.stato is StatoOrdine.ANNULLATO
    assert movimenti_repo.elenca_per_ordine(ordine.id) == []


def test_annullo_di_un_ordine_inviato_riporta_le_giacenze(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    movimenti_repo: MovimentoRepository,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    farina = crea_ingrediente(nome="Farina", giacenza=5000)
    ragu = crea_ingrediente(nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=2000)
    piatto = crea_piatto(nome="Lasagne", ricetta={farina.id: 200, ragu.id: 300})
    ordine = ordini.apri_ordine("6")
    ordini.aggiungi_riga(ordine.id, piatto.id, 3)

    prima = {i.nome: i.giacenza for i in magazzino.elenca()}
    ordini.invia_ordine(ordine.id)
    ordini.annulla_ordine(ordine.id, "errore di comanda")
    dopo = {i.nome: i.giacenza for i in magazzino.elenca()}

    assert dopo == prima
    movimenti = movimenti_repo.elenca_per_ordine(ordine.id)
    tipi = [movimento.tipo for movimento in movimenti]
    assert tipi.count(TipoMovimento.SCARICO_ORDINE) == 2
    assert tipi.count(TipoMovimento.STORNO_ORDINE) == 2
    # I movimenti originali non vengono toccati: il registro e' append-only.
    scarichi = [m for m in movimenti if m.tipo is TipoMovimento.SCARICO_ORDINE]
    assert all(movimento.delta < 0 for movimento in scarichi)


def test_annullo_senza_motivo_rifiutato(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Pizza")
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    with pytest.raises(ValidazioneError):
        ordini.annulla_ordine(ordine.id, "  ")


def test_un_ordine_chiuso_non_si_annulla(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Coperto", prezzo_cent=200)
    ordine = ordini.apri_ordine("1")
    ordini.aggiungi_riga(ordine.id, piatto.id, 1)
    ordini.invia_ordine(ordine.id)
    ordini.chiudi_ordine(ordine.id)
    with pytest.raises(TransizioneNonValidaError):
        ordini.annulla_ordine(ordine.id, "ripensamento")


# ------------------------------------------------------------------------ letture


def test_riepiloghi_e_dettaglio(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    pizza = crea_piatto(nome="Pizza", prezzo_cent=800)
    coperto = crea_piatto(nome="Coperto", prezzo_cent=200)
    ordine = ordini.apri_ordine("3")
    ordini.aggiungi_riga(ordine.id, pizza.id, 2)
    ordini.aggiungi_riga(ordine.id, coperto.id, 2)

    riepilogo = ordini.riepiloghi((StatoOrdine.APERTO,))[0]
    assert riepilogo.numero_righe == 2
    assert riepilogo.totale_cent == 2000

    dettaglio = ordini.dettaglio(ordine.id)
    assert [voce.nome_piatto for voce in dettaglio.righe] == ["Pizza", "Coperto"]
    assert dettaglio.totale_cent == 2000


def test_elenco_filtrato_per_stato(
    ordini: OrdiniService, crea_piatto: Callable[..., Piatto]
) -> None:
    piatto = crea_piatto(nome="Coperto", prezzo_cent=200)
    aperto = ordini.apri_ordine("1")
    inviato = ordini.apri_ordine("2")
    ordini.aggiungi_riga(inviato.id, piatto.id, 1)
    ordini.invia_ordine(inviato.id)

    assert [o.id for o in ordini.elenca((StatoOrdine.APERTO,))] == [aperto.id]
    assert [o.id for o in ordini.elenca((StatoOrdine.INVIATO,))] == [inviato.id]
    assert len(ordini.elenca()) == 2


# ---------------------------------------------------------------------- invariante


def test_la_giacenza_resta_la_somma_dei_movimenti(
    ordini: OrdiniService,
    magazzino: MagazzinoService,
    ingredienti_repo: IngredienteRepository,
    movimenti_repo: MovimentoRepository,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    """Invariante I1 dopo uno scenario misto: carichi, invii, storno, rettifica."""
    farina = crea_ingrediente(nome="Farina", giacenza=5000, soglia=1000)
    ragu = crea_ingrediente(
        nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=2000, soglia=500
    )
    fusto = crea_ingrediente(
        nome="Fusto IPA", unita=Unita.ML, giacenza=10000, soglia=2000
    )
    pizza = crea_piatto(nome="Pizza", prezzo_cent=800, ricetta={farina.id: 250})
    lasagne = crea_piatto(
        nome="Lasagne", prezzo_cent=1100, ricetta={farina.id: 150, ragu.id: 300}
    )
    birra = crea_piatto(nome="Birra", prezzo_cent=600, ricetta={fusto.id: 400})

    magazzino.carico(farina.id, 2000, motivo="consegna")

    primo = ordini.apri_ordine("1")
    ordini.aggiungi_riga(primo.id, pizza.id, 2)
    ordini.aggiungi_riga(primo.id, birra.id, 3)
    ordini.invia_ordine(primo.id)
    ordini.chiudi_ordine(primo.id)

    secondo = ordini.apri_ordine("2")
    ordini.aggiungi_riga(secondo.id, lasagne.id, 4)
    ordini.invia_ordine(secondo.id)
    ordini.annulla_ordine(secondo.id, "errore di comanda")

    magazzino.rettifica(ragu.id, 1500, "conteggio serale")
    magazzino.scarto(farina.id, 100, "sacco bagnato")

    for ingrediente in ingredienti_repo.elenca():
        assert ingrediente.giacenza == movimenti_repo.somma_delta(ingrediente.id), (
            f"Invariante violata su '{ingrediente.nome}'"
        )
