
from __future__ import annotations

from collections.abc import Mapping, Sequence

from gestionale.domain.errors import TransizioneNonValidaError, ValidazioneError
from gestionale.domain.models import Azione, Carenza, StatoOrdine, TipoConteggio


TRANSIZIONI: dict[tuple[StatoOrdine, Azione], StatoOrdine] = {
    (StatoOrdine.APERTO, Azione.INVIA): StatoOrdine.INVIATO,
    (StatoOrdine.APERTO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
    (StatoOrdine.INVIATO, Azione.CHIUDI): StatoOrdine.CHIUSO,
    (StatoOrdine.INVIATO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
}


def pulisci_nome(nome: str) -> str:

    pulito = nome.strip()
    if not pulito:
        raise ValidazioneError("Il nome non puo' essere vuoto.")
    return pulito


def normalizza_nome(nome: str) -> str:

    return pulisci_nome(nome).casefold()


def valida_prezzo_cent(valore: int) -> int:

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError("Il prezzo deve essere un numero intero di centesimi.")
    if valore <= 0:
        raise ValidazioneError("Il prezzo deve essere maggiore di zero.")
    return valore


def valida_quantita(valore: int) -> int:

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError("La quantita deve essere un numero intero.")
    if valore <= 0:
        raise ValidazioneError("La quantita deve essere maggiore di zero.")
    return valore


def valida_non_negativo(valore: int, campo: str) -> int:

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError(f"{campo} deve essere un numero intero.")
    if valore < 0:
        raise ValidazioneError(f"{campo} non puo' essere negativo.")
    return valore


def consumo_richiesto(
    righe: Sequence[tuple[int, int]],
    ricette: Mapping[int, Mapping[int, int]],
) -> dict[int, int]:

    consumo: dict[int, int] = {}
    for piatto_id, quantita_ordinata in righe:
        for ingrediente_id, quantita_ricetta in ricette.get(piatto_id, {}).items():
            consumo[ingrediente_id] = (
                consumo.get(ingrediente_id, 0) + quantita_ricetta * quantita_ordinata
            )
    return consumo


def verifica_fattibilita(
    consumo: Mapping[int, int],
    giacenze: Mapping[int, int],
    conteggi: Mapping[int, TipoConteggio],
    nomi: Mapping[int, str] | None = None,
) -> tuple[Carenza, ...]:

    nomi = nomi or {}
    carenze: list[Carenza] = []
    for ingrediente_id, richiesto in sorted(consumo.items()):
        if conteggi.get(ingrediente_id) is not TipoConteggio.ESATTO:
            continue
        disponibile = giacenze.get(ingrediente_id, 0)
        if disponibile < richiesto:
            carenze.append(
                Carenza(
                    ingrediente_id=ingrediente_id,
                    nome=nomi.get(ingrediente_id, str(ingrediente_id)),
                    richiesto=richiesto,
                    disponibile=disponibile,
                )
            )
    return tuple(carenze)


def porzioni_producibili(
    ricetta: Mapping[int, int],
    giacenze: Mapping[int, int],
) -> int | None:

    if not ricetta:
        return None
    return min(
        max(giacenze.get(ingrediente_id, 0), 0) // quantita
        for ingrediente_id, quantita in ricetta.items()
    )


def ingredienti_mancanti(
    ricetta: Mapping[int, int],
    giacenze: Mapping[int, int],
) -> tuple[int, ...]:

    return tuple(
        sorted(
            ingrediente_id
            for ingrediente_id, quantita in ricetta.items()
            if giacenze.get(ingrediente_id, 0) < quantita
        )
    )


def ingredienti_sotto_soglia(
    giacenze: Mapping[int, int],
    soglie: Mapping[int, int],
) -> tuple[int, ...]:

    return tuple(
        sorted(
            ingrediente_id
            for ingrediente_id, soglia in soglie.items()
            if soglia > 0 and giacenze.get(ingrediente_id, 0) <= soglia
        )
    )


def totale_ordine(righe: Sequence[tuple[int, int]]) -> int:

    return sum(quantita * prezzo for quantita, prezzo in righe)


def costo_materia_prima(
    ricetta: Mapping[int, int],
    prezzi: Mapping[int, int | None],
) -> int | None:

    if not ricetta:
        return 0
    totale = 0
    for ingrediente_id, quantita in ricetta.items():
        prezzo = prezzi.get(ingrediente_id)
        if prezzo is None:
            return None
        totale += prezzo * quantita
    return totale


def prossimo_stato(corrente: StatoOrdine, azione: Azione) -> StatoOrdine:

    try:
        return TRANSIZIONI[(corrente, azione)]
    except KeyError:
        raise TransizioneNonValidaError(
            f"Non e' possibile applicare l'azione {azione.value} "
            f"a un ordine in stato {corrente.value}."
        ) from None
