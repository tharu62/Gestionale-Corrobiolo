"""Test della formattazione e della lettura dei campi dell'interfaccia."""

from __future__ import annotations

from datetime import datetime

import pytest

from gestionale.domain.errors import ValidazioneError
from gestionale.domain.models import Unita
from gestionale.ui import formatting


@pytest.mark.parametrize(
    ("centesimi", "atteso"),
    [(1250, "12,50 €"), (200, "2,00 €"), (5, "0,05 €"), (0, "0,00 €"), (-150, "-1,50 €")],
)
def test_formatta_prezzo(centesimi: int, atteso: str) -> None:
    assert formatting.formatta_prezzo(centesimi) == atteso


@pytest.mark.parametrize(
    ("valore", "unita", "atteso"),
    [
        (3, Unita.PZ, "3 pz"),
        (350, Unita.G, "350 g"),
        (999, Unita.G, "999 g"),
        (1000, Unita.G, "1 kg"),
        (1200, Unita.G, "1,2 kg"),
        (1250, Unita.G, "1,25 kg"),
        (500, Unita.ML, "500 ml"),
        (1500, Unita.ML, "1,5 l"),
    ],
)
def test_formatta_quantita(valore: int, unita: Unita, atteso: str) -> None:
    assert formatting.formatta_quantita(valore, unita) == atteso


def test_le_stime_sono_marcate() -> None:
    assert formatting.formatta_quantita(2000, Unita.G, stima=True) == "2 kg ~"


def test_formatta_data() -> None:
    assert formatting.formatta_data(datetime(2026, 11, 28, 19, 5)) == "28/11/2026 19:05"
    assert formatting.formatta_data(None) == ""


@pytest.mark.parametrize(("porzioni", "atteso"), [(None, "—"), (0, "0"), (7, "7")])
def test_formatta_porzioni(porzioni: int | None, atteso: str) -> None:
    assert formatting.formatta_porzioni(porzioni) == atteso


@pytest.mark.parametrize(("testo", "atteso"), [("12", 12), (" -5 ", -5), ("0", 0)])
def test_leggi_intero(testo: str, atteso: int) -> None:
    assert formatting.leggi_intero(testo) == atteso


@pytest.mark.parametrize("testo", ["", "abc", "1,5", "12."])
def test_leggi_intero_rifiuta_i_valori_non_interi(testo: str) -> None:
    with pytest.raises(ValidazioneError):
        formatting.leggi_intero(testo)


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("12,50", 1250),
        ("12.50", 1250),
        ("12", 1200),
        ("0,05", 5),
        ("1,5", 150),
        (" 8,00 € ", 800),
    ],
)
def test_leggi_prezzo(testo: str, atteso: int) -> None:
    assert formatting.leggi_prezzo(testo) == atteso


@pytest.mark.parametrize("testo", ["", "abc", "12,345", "1,2,3"])
def test_leggi_prezzo_rifiuta_gli_importi_non_validi(testo: str) -> None:
    with pytest.raises(ValidazioneError):
        formatting.leggi_prezzo(testo)
