
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING: 
    from gestionale.domain.models import Carenza


class GestionaleError(Exception):
    pass

class ValidazioneError(GestionaleError):
    pass


class NonTrovatoError(GestionaleError):
    pass


class ConflittoError(GestionaleError):


    def __init__(self, messaggio: str, dettagli: tuple[object, ...] = ()) -> None:

        super().__init__(messaggio)
        self.dettagli = dettagli


class TransizioneNonValidaError(GestionaleError):
    pass


class MagazzinoInsufficienteError(GestionaleError):

    def __init__(self, carenze: tuple[Carenza, ...]) -> None:

        dettaglio = "; ".join(
            f"{c.nome}: richiesti {c.richiesto}, disponibili {c.disponibile}" for c in carenze
        )
        super().__init__(f"Scorte insufficienti - {dettaglio}" if dettaglio else "Scorte insufficienti")
        self.carenze = carenze
