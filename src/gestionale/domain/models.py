"""
Domain entities and closed value sets.

All entities are immutable dataclasses: each represents a fact read from or
just written to the database, not an object to mutate. Quantities are
integers in the ingredient's base unit; prices are integer cents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Unita(str, Enum):
    """Base unit an ingredient is measured in."""
    PZ = "PZ"
    G = "G"
    ML = "ML"


class TipoConteggio(str, Enum):
    """
    Reliability of an ingredient's stock count.

    ``ESATTO`` (exact) for items with deterministic units (kegs, bottles,
    pre-portioned items): stock can never go below zero. ``STIMATO``
    (estimated) for hand-portioned preparations or bulk goods: stock is a
    declared estimate and negative values are allowed.
    """

    ESATTO = "ESATTO"
    STIMATO = "STIMATO"


class StatoOrdine(str, Enum):
    """State of an order."""
    APERTO = "APERTO"
    INVIATO = "INVIATO"
    CHIUSO = "CHIUSO"
    ANNULLATO = "ANNULLATO"


class TipoMovimento(str, Enum):
    """Reason code for a warehouse movement."""
    CARICO = "CARICO"
    SCARICO_ORDINE = "SCARICO_ORDINE"
    STORNO_ORDINE = "STORNO_ORDINE"
    RETTIFICA = "RETTIFICA"
    SCARTO = "SCARTO"


class Azione(str, Enum):
    """Action applicable to an order, used by the state machine."""
    INVIA = "INVIA"
    CHIUDI = "CHIUDI"
    ANNULLA = "ANNULLA"


@dataclass(frozen=True)
class Ingrediente:
    """Warehouse stock item."""
    id: int
    nome: str
    unita: Unita
    conteggio: TipoConteggio
    giacenza: int
    soglia_minima: int
    prezzo_acquisto_cent: int | None
    attivo: bool
    creato_il: datetime

    @property
    def sotto_soglia(self) -> bool:
        """Indicates whether stock has dropped to or below the threshold.

        Returns:
            ``True`` if a threshold greater than zero is set and stock is
            less than or equal to it.
        """
        return self.soglia_minima > 0 and self.giacenza <= self.soglia_minima

    @property
    def e_stima(self) -> bool:
        """Indicates whether stock should be shown as an estimate, not a measurement."""

        return self.conteggio is TipoConteggio.STIMATO


@dataclass(frozen=True)
class Piatto:
    """Menu entry."""
    id: int
    nome: str
    categoria: str
    prezzo_cent: int
    attivo: bool
    del_giorno: bool
    creato_il: datetime


@dataclass(frozen=True)
class RigaRicetta:
    """Quantity of an ingredient needed for one portion of a dish."""
    piatto_id: int
    ingrediente_id: int
    quantita: int


@dataclass(frozen=True)
class Ordine:
    """A table's order."""
    id: int
    tavolo: str
    stato: StatoOrdine
    creato_il: datetime
    inviato_il: datetime | None
    chiuso_il: datetime | None
    totale_cent: int | None


@dataclass(frozen=True)
class RigaOrdine:
    """A line item of an order.

    ``prezzo_unitario_cent`` is a copy of the dish's price at the time it was
    added: changing the menu does not rewrite orders already taken.
    """

    id: int
    ordine_id: int
    piatto_id: int
    quantita: int
    prezzo_unitario_cent: int
    note: str | None

    @property
    def subtotale_cent(self) -> int:
        """Line item amount in cents."""

        return self.quantita * self.prezzo_unitario_cent


@dataclass(frozen=True)
class Movimento:
    """Line of the warehouse movement ledger."""

    id: int
    ingrediente_id: int
    delta: int
    tipo: TipoMovimento
    ordine_id: int | None
    motivo: str | None
    giacenza_risultante: int
    creato_il: datetime


@dataclass(frozen=True)
class Carenza:
    """An ingredient insufficient for an operation, with the numbers involved."""

    ingrediente_id: int
    nome: str
    richiesto: int
    disponibile: int


@dataclass(frozen=True)
class AvvisoSoglia:
    """An ingredient that has reached its minimum threshold."""

    ingrediente_id: int
    nome: str
    giacenza: int
    soglia: int


@dataclass(frozen=True)
class PiattoDisponibilita:
    """A dish with its availability computed from current stock."""

    piatto: Piatto
    porzioni_disponibili: int | None
    disponibile: bool
    ingredienti_mancanti: tuple[str, ...]


@dataclass(frozen=True)
class EsitoInvio:
    """Result of a successful kitchen submission."""

    ordine_id: int
    movimenti_creati: int
    avvisi_sotto_soglia: tuple[AvvisoSoglia, ...]
    stime_coinvolte: tuple[str, ...]


@dataclass(frozen=True)
class RigaOrdineDettaglio:
    """An order line item enriched with the dish name, for display."""

    riga: RigaOrdine
    nome_piatto: str

    @property
    def subtotale_cent(self) -> int:
        return self.riga.subtotale_cent


@dataclass(frozen=True)
class OrdineDettaglio:
    """An order with its line items and current total."""

    ordine: Ordine
    righe: tuple[RigaOrdineDettaglio, ...]
    totale_cent: int


@dataclass(frozen=True)
class RiepilogoOrdine:
    """An order in summary form, for the floor listing.

    ``totale_cent`` is the frozen snapshot for closed orders, and the total
    computed from the line items for all others.
    """

    ordine: Ordine
    numero_righe: int
    totale_cent: int
