"""
Pure domain rules.

No function in this module touches the database, the clock, or the UI: they
take data, return data, or raise a domain error. This is where all the logic
worth testing lives.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from gestionale.domain.errors import TransizioneNonValidaError, ValidazioneError
from gestionale.domain.models import Azione, Carenza, StatoOrdine, TipoConteggio


# Order state machine: (current state, action) -> resulting state.
# Any combination not listed here is forbidden.
TRANSIZIONI: dict[tuple[StatoOrdine, Azione], StatoOrdine] = {
    (StatoOrdine.APERTO, Azione.INVIA): StatoOrdine.INVIATO,
    (StatoOrdine.APERTO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
    (StatoOrdine.INVIATO, Azione.CHIUDI): StatoOrdine.CHIUSO,
    (StatoOrdine.INVIATO, Azione.ANNULLA): StatoOrdine.ANNULLATO,
}


def pulisci_nome(nome: str) -> str:
    """Returns the name in the form to be saved.

    Args:
        nome: name as entered by the operator.

    Returns:
        The name with leading and trailing spaces removed.

    Raises:
        ValidazioneError: if the name is empty or made up only of spaces.
    """
    pulito = nome.strip()
    if not pulito:
        raise ValidazioneError("Il nome non puo' essere vuoto.")
    return pulito


def normalizza_nome(nome: str) -> str:
    """
    Returns the form used to compare two names.

    Two names that differ only in surrounding spaces or letter case are
    treated as the same name.

    Args:
        nome: name to normalize.

    Returns:
        The name with surrounding spaces removed, in case-insensitive form.

    Raises:
        ValidazioneError: if the name is empty or made up only of spaces.
    """

    return pulisci_nome(nome).casefold()


def valida_prezzo_cent(valore: int) -> int:
    """
    Validates a selling price.

    Args:
        valore: price in cents.

    Returns:
        The value itself, if valid.

    Raises:
        ValidazioneError: if the price is not an integer greater than zero.
    """

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError("Il prezzo deve essere un numero intero di centesimi.")
    if valore <= 0:
        raise ValidazioneError("Il prezzo deve essere maggiore di zero.")
    return valore


def valida_quantita(valore: int) -> int:
    """
    Validates a strictly positive quantity.

    Args:
        valore: quantity in the ingredient's base unit.

    Returns:
        The value itself, if valid.

    Raises:
        ValidazioneError: if the quantity is not an integer greater than zero.
    """

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError("La quantita deve essere un numero intero.")
    if valore <= 0:
        raise ValidazioneError("La quantita deve essere maggiore di zero.")
    return valore


def valida_non_negativo(valore: int, campo: str) -> int:
    """
    Validates an integer greater than or equal to zero.

    Args:
        valore: value to validate.
        campo: field name, used in the error message.

    Returns:
        The value itself, if valid.

    Raises:
        ValidazioneError: if the value is not a non-negative integer.
    """

    if not isinstance(valore, int) or isinstance(valore, bool):
        raise ValidazioneError(f"{campo} deve essere un numero intero.")
    if valore < 0:
        raise ValidazioneError(f"{campo} non puo' essere negativo.")
    return valore


def consumo_richiesto(
    righe: Sequence[tuple[int, int]],
    ricette: Mapping[int, Mapping[int, int]],
) -> dict[int, int]:
    """
    Computes an order's total ingredient consumption.

    Consumption is aggregated per ingredient: two line items with different
    dishes that use the same ingredient add up.

    Args:
        righe: pairs of ``(dish id, ordered quantity)``.
        ricette: for each dish id, the map ``ingredient id -> quantity per
            portion``. A missing dish or an empty recipe consumes nothing.

    Returns:
        Map ``ingredient id -> total quantity required``.
    """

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
    """
    Checks whether the required consumption can be covered by stock.

    Estimated-count ingredients never block the operation: their stock is an
    estimate and can go negative. Exact-count ingredients cannot drop below
    zero.

    Args:
        consumo: quantities required per ingredient.
        giacenze: current stock per ingredient.
        conteggi: counting type per ingredient.
        nomi: ingredient names, used to build readable shortages.

    Returns:
        One shortage per insufficient exact-count ingredient; an empty tuple
        if the operation is feasible.
    """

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
    """
    Computes how many portions of a dish current stock allows.

    Args:
        ricetta: map ``ingredient id -> quantity per portion``.
        giacenze: current stock per ingredient.

    Returns:
        The number of producible portions, rounded down, or ``None`` if the
        recipe is empty: in that case the dish does not consume stock and is
        always available. Negative stock counts as zero.
    """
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
    """
    Lists the ingredients that fall short even for a single portion.

    Args:
        ricetta: map ``ingredient id -> quantity per portion``.
        giacenze: current stock per ingredient.

    Returns:
        The ids of ingredients whose stock is below the quantity required for
        one portion, in ascending order.
    """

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
    """
    Lists the ingredients that have reached their minimum threshold.

    Args:
        giacenze: current stock per ingredient.
        soglie: minimum threshold per ingredient; zero disables the warning.

    Returns:
        The ids of ingredients with a threshold greater than zero and stock
        less than or equal to it, in ascending order.
    """

    return tuple(
        sorted(
            ingrediente_id
            for ingrediente_id, soglia in soglie.items()
            if soglia > 0 and giacenze.get(ingrediente_id, 0) <= soglia
        )
    )


def totale_ordine(righe: Sequence[tuple[int, int]]) -> int:
    """
    Sums the amounts of an order's line items.

    Args:
        righe: pairs of ``(quantity, unit price in cents)``.

    Returns:
        The total in cents.
    """
    return sum(quantita * prezzo for quantita, prezzo in righe)


def costo_materia_prima(
    ricetta: Mapping[int, int],
    prezzi: Mapping[int, int | None],
) -> int | None:
    """
    Computes the ingredient cost of one portion.

    Args:
        ricetta: map ``ingredient id -> quantity per portion``.
        prezzi: purchase price per base unit of each ingredient; ``None`` when
            the price is unknown.

    Returns:
        The cost in cents, or ``None`` if at least one ingredient in the
        recipe has no price: a partial cost presented as a cost would be
        worse than no cost at all.
    """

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
    """
    Applies the order's state machine.

    Args:
        corrente: order's current state.
        azione: requested action.

    Returns:
        The resulting state.

    Raises:
        TransizioneNonValidaError: if the action is not allowed in this state.
    """
    
    try:
        return TRANSIZIONI[(corrente, azione)]
    except KeyError:
        raise TransizioneNonValidaError(
            f"Non e' possibile applicare l'azione {azione.value} "
            f"a un ordine in stato {corrente.value}."
        ) from None
