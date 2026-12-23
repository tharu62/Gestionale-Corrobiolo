"""Test dei repository: round-trip, vincoli e aggiornamento della giacenza."""

from __future__ import annotations

from datetime import datetime

import pytest

from gestionale.domain.errors import ConflittoError, NonTrovatoError
from gestionale.domain.models import StatoOrdine, TipoConteggio, TipoMovimento, Unita
from gestionale.persistence.repositories import (
    IngredienteRepository,
    MovimentoRepository,
    OrdineRepository,
    PiattoRepository,
)

QUANDO = datetime(2026, 11, 28, 19, 30)


def test_round_trip_ingrediente(ingredienti_repo: IngredienteRepository) -> None:
    creato = ingredienti_repo.inserisci(
        nome="Fusto IPA",
        unita=Unita.ML,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=1000,
        prezzo_acquisto_cent=1,
        creato_il=QUANDO,
    )
    letto = ingredienti_repo.per_id(creato.id)
    assert letto.nome == "Fusto IPA"
    assert letto.unita is Unita.ML
    assert letto.conteggio is TipoConteggio.ESATTO
    assert letto.giacenza == 0
    assert letto.attivo is True
    assert letto.creato_il == QUANDO


def test_nome_ingrediente_duplicato(ingredienti_repo: IngredienteRepository) -> None:
    ingredienti_repo.inserisci(
        nome="Farina",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    with pytest.raises(ConflittoError):
        ingredienti_repo.inserisci(
            nome="Farina",
            unita=Unita.G,
            conteggio=TipoConteggio.ESATTO,
            soglia_minima=0,
            prezzo_acquisto_cent=None,
            creato_il=QUANDO,
        )


def test_ricerca_per_nome_ignora_maiuscole_e_spazi(
    ingredienti_repo: IngredienteRepository,
) -> None:
    ingredienti_repo.inserisci(
        nome="Pane carasau",
        unita=Unita.PZ,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    assert ingredienti_repo.per_nome("  PANE CARASAU ") is not None
    assert ingredienti_repo.per_nome("pane") is None


def test_ingrediente_inesistente(ingredienti_repo: IngredienteRepository) -> None:
    with pytest.raises(NonTrovatoError):
        ingredienti_repo.per_id(999)


def test_registra_aggiorna_la_giacenza_e_salva_il_risultante(
    ingredienti_repo: IngredienteRepository, movimenti_repo: MovimentoRepository
) -> None:
    ingrediente = ingredienti_repo.inserisci(
        nome="Farina",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    movimenti_repo.registra(
        ingrediente_id=ingrediente.id,
        delta=1000,
        tipo=TipoMovimento.CARICO,
        creato_il=QUANDO,
    )
    movimento = movimenti_repo.registra(
        ingrediente_id=ingrediente.id,
        delta=-250,
        tipo=TipoMovimento.SCARTO,
        creato_il=QUANDO,
        motivo="scaduto",
    )
    assert movimento.giacenza_risultante == 750
    assert ingredienti_repo.per_id(ingrediente.id).giacenza == 750
    assert movimenti_repo.somma_delta(ingrediente.id) == 750


def test_registra_rifiuta_un_movimento_non_giustificato(
    ingredienti_repo: IngredienteRepository, movimenti_repo: MovimentoRepository
) -> None:
    ingrediente = ingredienti_repo.inserisci(
        nome="Farina",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    with pytest.raises(ConflittoError):
        movimenti_repo.registra(
            ingrediente_id=ingrediente.id,
            delta=-10,
            tipo=TipoMovimento.RETTIFICA,
            creato_il=QUANDO,
        )


def test_ricetta_e_ricette_di_molti(
    piatti_repo: PiattoRepository, ingredienti_repo: IngredienteRepository
) -> None:
    farina = ingredienti_repo.inserisci(
        nome="Farina",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    pizza = piatti_repo.inserisci(
        nome="Pizza", categoria="Pizze", prezzo_cent=800, creato_il=QUANDO
    )
    coperto = piatti_repo.inserisci(
        nome="Coperto", categoria="Servizio", prezzo_cent=200, creato_il=QUANDO
    )
    piatti_repo.sostituisci_ricetta(pizza.id, {farina.id: 250})

    assert piatti_repo.ricetta_di(pizza.id) == {farina.id: 250}
    assert piatti_repo.ricetta_di(coperto.id) == {}
    assert piatti_repo.ricette_di_molti([pizza.id, coperto.id]) == {
        pizza.id: {farina.id: 250},
        coperto.id: {},
    }


def test_sostituisci_ricetta_rimuove_le_righe_assenti(
    piatti_repo: PiattoRepository, ingredienti_repo: IngredienteRepository
) -> None:
    primo = ingredienti_repo.inserisci(
        nome="Farina",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    secondo = ingredienti_repo.inserisci(
        nome="Lievito",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=0,
        prezzo_acquisto_cent=None,
        creato_il=QUANDO,
    )
    pizza = piatti_repo.inserisci(
        nome="Pizza", categoria="Pizze", prezzo_cent=800, creato_il=QUANDO
    )
    piatti_repo.sostituisci_ricetta(pizza.id, {primo.id: 250, secondo.id: 5})
    piatti_repo.sostituisci_ricetta(pizza.id, {primo.id: 300})
    assert piatti_repo.ricetta_di(pizza.id) == {primo.id: 300}


def test_round_trip_ordine_e_righe(
    ordini_repo: OrdineRepository, piatti_repo: PiattoRepository
) -> None:
    piatto = piatti_repo.inserisci(
        nome="Pizza", categoria="Pizze", prezzo_cent=800, creato_il=QUANDO
    )
    ordine = ordini_repo.apri(tavolo="7", creato_il=QUANDO)
    assert ordine.stato is StatoOrdine.APERTO

    riga = ordini_repo.inserisci_riga(
        ordine_id=ordine.id,
        piatto_id=piatto.id,
        quantita=2,
        prezzo_unitario_cent=800,
        note="ben cotta",
    )
    assert riga.subtotale_cent == 1600
    assert [voce.id for voce in ordini_repo.righe_di(ordine.id)] == [riga.id]
    assert ordini_repo.conta_righe_per_ordini([ordine.id]) == {ordine.id: 1}
    assert ordini_repo.piatti_usati(ordine.id) == {piatto.id}

    ordini_repo.aggiorna_quantita_riga(riga.id, 3)
    assert ordini_repo.riga_per_id(riga.id).quantita == 3

    ordini_repo.elimina_riga(riga.id)
    assert ordini_repo.righe_di(ordine.id) == []


def test_ordini_con_piatto_filtra_per_stato(
    ordini_repo: OrdineRepository, piatti_repo: PiattoRepository
) -> None:
    piatto = piatti_repo.inserisci(
        nome="Pizza", categoria="Pizze", prezzo_cent=800, creato_il=QUANDO
    )
    ordine = ordini_repo.apri(tavolo="7", creato_il=QUANDO)
    ordini_repo.inserisci_riga(
        ordine_id=ordine.id,
        piatto_id=piatto.id,
        quantita=1,
        prezzo_unitario_cent=800,
        note=None,
    )
    assert piatti_repo.ordini_con_piatto(piatto.id, (StatoOrdine.APERTO,)) == [ordine.id]
    assert piatti_repo.ordini_con_piatto(piatto.id, (StatoOrdine.CHIUSO,)) == []


def test_elenco_piatti_mette_in_testa_quelli_del_giorno(
    piatti_repo: PiattoRepository,
) -> None:
    piatti_repo.inserisci(nome="Acqua", categoria="Bevande", prezzo_cent=200, creato_il=QUANDO)
    speciale = piatti_repo.inserisci(
        nome="Zuppa", categoria="Primi", prezzo_cent=900, creato_il=QUANDO
    )
    piatti_repo.imposta_del_giorno(speciale.id, True)
    assert piatti_repo.elenca()[0].id == speciale.id
