"""Conversions between domain data and the text shown on screen.

These are pure functions: the only part of the UI layer covered by unit
tests. Data stays in integer form (cents and base units); this module only
decides how it is displayed.
"""

from __future__ import annotations

from datetime import datetime

from gestionale.domain.errors import ValidazioneError
from gestionale.domain.models import Unita

SUFFISSO_STIMA = " ~"


def _decimale(valore: float) -> str:
    """
    Formats a number with a decimal comma and no trailing zeros.

    Args:
        valore: number to format.

    Returns:
        The number in Italian notation, e.g. ``"1,25"`` or ``"3"``.
    """
    testo = f"{valore:.3f}".rstrip("0").rstrip(".")
    return testo.replace(".", ",")


def formatta_prezzo(centesimi: int) -> str:
    """
    Formats an amount in euros.

    Args:
        centesimi: amount in cents.

    Returns:
        The amount with two decimals and the euro symbol, e.g.
        ``"12,50 €"``.
    """
    segno = "-" if centesimi < 0 else ""
    assoluto = abs(centesimi)
    return f"{segno}{assoluto // 100},{assoluto % 100:02d} €"


def formatta_quantita(valore: int, unita: Unita, stima: bool = False) -> str:
    """
    Formats a quantity in its unit, scaling grams and milliliters.

    Args:
        valore: quantity in the base unit.
        unita: base unit of the ingredient.
        stima: if true, appends the marker that flags the value as an estimate.

    Returns:
        The human-readable quantity, e.g. ``"350 g"``, ``"1,2 kg"``, or
        ``"2000 g ~"``.
    """
    if unita is Unita.PZ:
        testo = f"{valore} pz"
    elif unita is Unita.G:
        testo = f"{valore} g" if abs(valore) < 1000 else f"{_decimale(valore / 1000)} kg"
    else:
        testo = f"{valore} ml" if abs(valore) < 1000 else f"{_decimale(valore / 1000)} l"
    return testo + SUFFISSO_STIMA if stima else testo


def formatta_data(momento: datetime | None) -> str:
    """
    Formats a timestamp in short Italian notation.

    Args:
        momento: timestamp to format, may be absent.

    Returns:
        The date and time to the minute, or an empty string if the timestamp
        is absent.
    """
    return momento.strftime("%d/%m/%Y %H:%M") if momento else ""


def formatta_porzioni(porzioni: int | None) -> str:
    """
    Formats the number of servings that can be produced.

    Args:
        porzioni: servings available, ``None`` if the dish does not draw
            from the warehouse.

    Returns:
        The number, or a dash for unlimited servings.
    """
    return "—" if porzioni is None else str(porzioni)


def leggi_intero(testo: str, campo: str = "Il valore") -> int:
    """
    Parses an integer typed by the operator.

    Args:
        testo: entered text, possibly containing spaces.
        campo: field name, used in the error message.

    Returns:
        The integer value, possibly negative.

    Raises:
        ValidazioneError: if the text is not an integer.
    """
    pulito = (testo or "").strip().replace(" ", "")
    try:
        return int(pulito)
    except ValueError:
        raise ValidazioneError(f"{campo} deve essere un numero intero.") from None


def leggi_prezzo(testo: str, campo: str = "Il prezzo") -> int:
    """
    Parses an amount in euros and converts it to cents.

    Accepts both comma and dot as the decimal separator, with at most two
    decimal digits.

    Args:
        testo: entered text, e.g. ``"12,50"``.
        campo: field name, used in the error message.

    Returns:
        The amount in cents.

    Raises:
        ValidazioneError: if the text is not a valid amount.
    """
    pulito = (testo or "").strip().replace(" ", "").replace("€", "").replace(".", ",")
    if not pulito:
        raise ValidazioneError(f"{campo} e' obbligatorio.")
    negativo = pulito.startswith("-")
    pulito = pulito.lstrip("-")
    parti = pulito.split(",")
    if len(parti) > 2 or not all(parte.isdigit() or parte == "" for parte in parti):
        raise ValidazioneError(f"{campo} non e' un importo valido (esempio: 12,50).")
    interi = parti[0] or "0"
    decimali = (parti[1] if len(parti) == 2 else "").ljust(2, "0")
    if len(decimali) > 2:
        raise ValidazioneError(f"{campo} puo' avere al massimo due decimali.")
    centesimi = int(interi) * 100 + int(decimali)
    return -centesimi if negativo else centesimi
