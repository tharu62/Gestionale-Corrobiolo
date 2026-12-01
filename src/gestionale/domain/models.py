

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Unita(str, Enum):

    PZ = "PZ"
    G = "G"
    ML = "ML"


class TipoConteggio(str, Enum):

    ESATTO = "ESATTO"
    STIMATO = "STIMATO"


class StatoOrdine(str, Enum):

    APERTO = "APERTO"
    INVIATO = "INVIATO"
    CHIUSO = "CHIUSO"
    ANNULLATO = "ANNULLATO"


class TipoMovimento(str, Enum):

    CARICO = "CARICO"
    SCARICO_ORDINE = "SCARICO_ORDINE"
    STORNO_ORDINE = "STORNO_ORDINE"
    RETTIFICA = "RETTIFICA"
    SCARTO = "SCARTO"


class Azione(str, Enum):

    INVIA = "INVIA"
    CHIUDI = "CHIUDI"
    ANNULLA = "ANNULLA"


@dataclass(frozen=True)
class Ingrediente:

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

        return self.soglia_minima > 0 and self.giacenza <= self.soglia_minima

    @property
    def e_stima(self) -> bool:
        return self.conteggio is TipoConteggio.STIMATO


@dataclass(frozen=True)
class Piatto:

    id: int
    nome: str
    categoria: str
    prezzo_cent: int
    attivo: bool
    del_giorno: bool
    creato_il: datetime


@dataclass(frozen=True)
class RigaRicetta:

    piatto_id: int
    ingrediente_id: int
    quantita: int


@dataclass(frozen=True)
class Ordine:

    id: int
    tavolo: str
    stato: StatoOrdine
    creato_il: datetime
    inviato_il: datetime | None
    chiuso_il: datetime | None
    totale_cent: int | None


@dataclass(frozen=True)
class RigaOrdine:

    id: int
    ordine_id: int
    piatto_id: int
    quantita: int
    prezzo_unitario_cent: int
    note: str | None

    @property
    def subtotale_cent(self) -> int:
        return self.quantita * self.prezzo_unitario_cent


@dataclass(frozen=True)
class Movimento:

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

    ingrediente_id: int
    nome: str
    richiesto: int
    disponibile: int


@dataclass(frozen=True)
class AvvisoSoglia:

    ingrediente_id: int
    nome: str
    giacenza: int
    soglia: int


@dataclass(frozen=True)
class PiattoDisponibilita:

    piatto: Piatto
    porzioni_disponibili: int | None
    disponibile: bool
    ingredienti_mancanti: tuple[str, ...]


@dataclass(frozen=True)
class EsitoInvio:

    ordine_id: int
    movimenti_creati: int
    avvisi_sotto_soglia: tuple[AvvisoSoglia, ...]
    stime_coinvolte: tuple[str, ...]


@dataclass(frozen=True)
class RigaOrdineDettaglio:

    riga: RigaOrdine
    nome_piatto: str

    @property
    def subtotale_cent(self) -> int:
        return self.riga.subtotale_cent


@dataclass(frozen=True)
class OrdineDettaglio:

    ordine: Ordine
    righe: tuple[RigaOrdineDettaglio, ...]
    totale_cent: int


@dataclass(frozen=True)
class RiepilogoOrdine:

    ordine: Ordine
    numero_righe: int
    totale_cent: int
