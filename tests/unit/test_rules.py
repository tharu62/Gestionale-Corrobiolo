"""Test delle regole pure del dominio."""

from __future__ import annotations

import pytest

from gestionale.domain.errors import TransizioneNonValidaError, ValidazioneError
from gestionale.domain.models import Azione, StatoOrdine, TipoConteggio
from gestionale.domain import rules


# --------------------------------------------------------------------------- nomi


@pytest.mark.parametrize(
    ("ingresso", "atteso"),
    [
        ("Birra IPA", "Birra IPA"),
        ("  Birra IPA  ", "Birra IPA"),
        ("ragu", "ragu"),
    ],
)
def test_pulisci_nome_toglie_gli_spazi(ingresso: str, atteso: str) -> None:
    assert rules.pulisci_nome(ingresso) == atteso


@pytest.mark.parametrize("ingresso", ["", "   ", "\t"])
def test_pulisci_nome_rifiuta_il_vuoto(ingresso: str) -> None:
    with pytest.raises(ValidazioneError):
        rules.pulisci_nome(ingresso)


@pytest.mark.parametrize(
    ("primo", "secondo"),
    [
        ("Birra IPA", "birra ipa "),
        ("  RAGU", "ragu"),
        ("Però", "PERÒ"),
    ],
)
def test_normalizza_nome_rende_uguali_i_nomi_equivalenti(primo: str, secondo: str) -> None:
    assert rules.normalizza_nome(primo) == rules.normalizza_nome(secondo)


# ---------------------------------------------------------------------- validazioni


@pytest.mark.parametrize("valore", [0, -1, -100])
def test_valida_prezzo_rifiuta_i_non_positivi(valore: int) -> None:
    with pytest.raises(ValidazioneError):
        rules.valida_prezzo_cent(valore)


def test_valida_prezzo_rifiuta_i_non_interi() -> None:
    with pytest.raises(ValidazioneError):
        rules.valida_prezzo_cent(12.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("valore", [0, -3])
def test_valida_quantita_rifiuta_i_non_positivi(valore: int) -> None:
    with pytest.raises(ValidazioneError):
        rules.valida_quantita(valore)


def test_valida_non_negativo_accetta_lo_zero() -> None:
    assert rules.valida_non_negativo(0, "La soglia") == 0


def test_valida_non_negativo_rifiuta_i_negativi() -> None:
    with pytest.raises(ValidazioneError):
        rules.valida_non_negativo(-1, "La soglia")


# ------------------------------------------------------------------------- consumo


def test_consumo_aggrega_le_righe_che_condividono_un_ingrediente() -> None:
    ricette = {1: {10: 120, 11: 150}, 2: {11: 50}}
    consumo = rules.consumo_richiesto([(1, 2), (2, 3)], ricette)
    assert consumo == {10: 240, 11: 450}


def test_consumo_ignora_i_piatti_senza_ricetta() -> None:
    assert rules.consumo_richiesto([(1, 5)], {1: {}}) == {}
    assert rules.consumo_richiesto([(9, 5)], {}) == {}


def test_consumo_di_un_ordine_vuoto_e_vuoto() -> None:
    assert rules.consumo_richiesto([], {1: {10: 5}}) == {}


# ---------------------------------------------------------------------- fattibilita


def test_fattibilita_segnala_solo_gli_ingredienti_esatti() -> None:
    carenze = rules.verifica_fattibilita(
        consumo={10: 500, 11: 500},
        giacenze={10: 100, 11: 100},
        conteggi={10: TipoConteggio.ESATTO, 11: TipoConteggio.STIMATO},
        nomi={10: "Fusto", 11: "Ragu"},
    )
    assert [carenza.nome for carenza in carenze] == ["Fusto"]
    assert carenze[0].richiesto == 500
    assert carenze[0].disponibile == 100


def test_fattibilita_vuota_quando_le_scorte_bastano() -> None:
    carenze = rules.verifica_fattibilita(
        consumo={10: 100},
        giacenze={10: 100},
        conteggi={10: TipoConteggio.ESATTO},
    )
    assert carenze == ()


def test_fattibilita_tratta_come_zero_un_ingrediente_sconosciuto() -> None:
    carenze = rules.verifica_fattibilita(
        consumo={10: 1}, giacenze={}, conteggi={10: TipoConteggio.ESATTO}
    )
    assert carenze[0].disponibile == 0


# ----------------------------------------------------------------------- porzioni


@pytest.mark.parametrize(
    ("ricetta", "giacenze", "atteso"),
    [
        ({}, {}, None),
        ({10: 100}, {10: 250}, 2),
        ({10: 100}, {10: 100}, 1),
        ({10: 100}, {10: 0}, 0),
        ({10: 100}, {10: -50}, 0),
        ({10: 100, 11: 200}, {10: 1000, 11: 500}, 2),
        ({10: 100, 11: 200}, {10: 150, 11: 1000}, 1),
        ({10: 1}, {}, 0),
    ],
)
def test_porzioni_producibili(
    ricetta: dict[int, int], giacenze: dict[int, int], atteso: int | None
) -> None:
    assert rules.porzioni_producibili(ricetta, giacenze) == atteso


def test_ingredienti_mancanti_elenca_solo_chi_non_basta_per_una_porzione() -> None:
    mancanti = rules.ingredienti_mancanti({10: 100, 11: 200}, {10: 100, 11: 199})
    assert mancanti == (11,)


# -------------------------------------------------------------------------- soglie


@pytest.mark.parametrize(
    ("giacenze", "soglie", "atteso"),
    [
        ({10: 5}, {10: 5}, (10,)),
        ({10: 6}, {10: 5}, ()),
        ({10: 0}, {10: 0}, ()),
        ({10: 1, 11: 0}, {10: 10, 11: 3}, (10, 11)),
    ],
)
def test_ingredienti_sotto_soglia(
    giacenze: dict[int, int], soglie: dict[int, int], atteso: tuple[int, ...]
) -> None:
    assert rules.ingredienti_sotto_soglia(giacenze, soglie) == atteso


# -------------------------------------------------------------------------- totali


def test_totale_ordine_somma_quantita_per_prezzo() -> None:
    assert rules.totale_ordine([(2, 1200), (3, 200)]) == 3000


def test_totale_di_un_ordine_vuoto_e_zero() -> None:
    assert rules.totale_ordine([]) == 0


def test_costo_materia_prima_somma_le_righe() -> None:
    assert rules.costo_materia_prima({10: 120, 11: 150}, {10: 1, 11: 2}) == 420


def test_costo_materia_prima_e_ignoto_se_manca_un_prezzo() -> None:
    assert rules.costo_materia_prima({10: 120, 11: 150}, {10: 1, 11: None}) is None


def test_costo_di_una_ricetta_vuota_e_zero() -> None:
    assert rules.costo_materia_prima({}, {}) == 0


# --------------------------------------------------------------- macchina a stati

TRANSIZIONI_AMMESSE = {
    (StatoOrdine.APERTO, Azione.INVIA): StatoOrdine.INVIATO,
    (StatoOrdine.APERTO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
    (StatoOrdine.INVIATO, Azione.CHIUDI): StatoOrdine.CHIUSO,
    (StatoOrdine.INVIATO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
}


@pytest.mark.parametrize("stato", list(StatoOrdine))
@pytest.mark.parametrize("azione", list(Azione))
def test_tabella_completa_delle_transizioni(stato: StatoOrdine, azione: Azione) -> None:
    """Verifica tutte le combinazioni stato per azione, comprese quelle vietate."""
    atteso = TRANSIZIONI_AMMESSE.get((stato, azione))
    if atteso is None:
        with pytest.raises(TransizioneNonValidaError):
            rules.prossimo_stato(stato, azione)
    else:
        assert rules.prossimo_stato(stato, azione) is atteso
