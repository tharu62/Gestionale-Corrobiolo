"""
Hierarchy of domain errors.

Every error defined by the spec is a subclass of :class:`GestionaleError`.
Upper layers catch this base class and show its message to the user; no other
exception type should cross the service boundary.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING: 
    from gestionale.domain.models import Carenza


class GestionaleError(Exception):
    """Error anticipated by the application, safe to show to the user."""

class ValidazioneError(GestionaleError):
    """An input value does not satisfy the validation rules."""


class NonTrovatoError(GestionaleError):
    """The requested entity does not exist."""


class ConflittoError(GestionaleError):
    """
    The operation conflicts with the current state of the data.

    Examples: duplicate name, an inactive ingredient used in a recipe, a dish
    present in orders that are still open.
    """

    def __init__(self, messaggio: str, dettagli: tuple[object, ...] = ()) -> None:
        """
        Initializes the error.

        Args:
            messaggio: human-readable description of the conflict.
            dettagli: supporting data useful to the UI (for example, the ids
                of the orders blocking the operation).
        """

        super().__init__(messaggio)
        self.dettagli = dettagli


class TransizioneNonValidaError(GestionaleError):
    """The requested action is not allowed in the order's current state."""


class MagazzinoInsufficienteError(GestionaleError):
    """
    Stock is insufficient for the requested operation.

    Carries the full list of shortages, because the UI needs to say which
    ingredient is short and by how much, not just that something is missing.
    """

    def __init__(self, carenze: tuple[Carenza, ...]) -> None:
        """Initializes the error from the detected shortages.

        Args:
            carenze: one shortage per insufficient ingredient.
        """
        
        dettaglio = "; ".join(
            f"{c.nome}: richiesti {c.richiesto}, disponibili {c.disponibile}" for c in carenze
        )
        super().__init__(f"Scorte insufficienti - {dettaglio}" if dettaglio else "Scorte insufficienti")
        self.carenze = carenze
