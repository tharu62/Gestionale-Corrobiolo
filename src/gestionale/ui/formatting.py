
from __future__ import annotations

from datetime import datetime

from gestionale.domain.errors import ValidazioneError
from gestionale.domain.models import Unita

SUFFISSO_STIMA = " ~"


def _decimale(valore: float) -> str:

    testo = f"{valore:.3f}".rstrip("0").rstrip(".")
    return testo.replace(".", ",")


def formatta_prezzo(centesimi: int) -> str:

    segno = "-" if centesimi < 0 else ""
    assoluto = abs(centesimi)
    return f"{segno}{assoluto // 100},{assoluto % 100:02d} €"


def formatta_quantita(valore: int, unita: Unita, stima: bool = False) -> str:

    if unita is Unita.PZ:
        testo = f"{valore} pz"
    elif unita is Unita.G:
        testo = f"{valore} g" if abs(valore) < 1000 else f"{_decimale(valore / 1000)} kg"
    else:
        testo = f"{valore} ml" if abs(valore) < 1000 else f"{_decimale(valore / 1000)} l"
    return testo + SUFFISSO_STIMA if stima else testo


def formatta_data(momento: datetime | None) -> str:

    return momento.strftime("%d/%m/%Y %H:%M") if momento else ""


def formatta_porzioni(porzioni: int | None) -> str:

    return "—" if porzioni is None else str(porzioni)


def leggi_intero(testo: str, campo: str = "Il valore") -> int:

    pulito = (testo or "").strip().replace(" ", "")
    try:
        return int(pulito)
    except ValueError:
        raise ValidazioneError(f"{campo} deve essere un numero intero.") from None


def leggi_prezzo(testo: str, campo: str = "Il prezzo") -> int:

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
