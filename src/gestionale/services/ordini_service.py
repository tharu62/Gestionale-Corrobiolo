
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Collection
from datetime import datetime

from gestionale.domain import rules
from gestionale.domain.errors import (
    ConflittoError,
    MagazzinoInsufficienteError,
    TransizioneNonValidaError,
    ValidazioneError,
)
from gestionale.domain.models import (
    Azione,
    AvvisoSoglia,
    EsitoInvio,
    Ordine,
    OrdineDettaglio,
    RiepilogoOrdine,
    RigaOrdine,
    RigaOrdineDettaglio,
    StatoOrdine,
    TipoConteggio,
    TipoMovimento,
)
from gestionale.persistence.db import transazione
from gestionale.persistence.repositories import (
    IngredienteRepository,
    MovimentoRepository,
    OrdineRepository,
    PiattoRepository,
)


class OrdiniService:

    def __init__(
        self,
        conn: sqlite3.Connection,
        ordini: OrdineRepository,
        piatti: PiattoRepository,
        ingredienti: IngredienteRepository,
        movimenti: MovimentoRepository,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:

        self._conn = conn
        self._ordini = ordini
        self._piatti = piatti
        self._ingredienti = ingredienti
        self._movimenti = movimenti
        self._clock = clock

    def apri_ordine(self, tavolo: str) -> Ordine:

        etichetta = tavolo.strip() if tavolo else ""
        if not etichetta:
            raise ValidazioneError("Indicare il tavolo.")
        with transazione(self._conn):
            ordine = self._ordini.apri(tavolo=etichetta, creato_il=self._clock())
        return ordine

    def aggiungi_riga(
        self, ordine_id: int, piatto_id: int, quantita: int, note: str | None = None
    ) -> RigaOrdine:

        rules.valida_quantita(quantita)
        self._esigi_aperto(ordine_id)
        piatto = self._piatti.per_id(piatto_id)
        if not piatto.attivo:
            raise ConflittoError(f"Il piatto '{piatto.nome}' non e' in menu.")
        with transazione(self._conn):
            riga = self._ordini.inserisci_riga(
                ordine_id=ordine_id,
                piatto_id=piatto_id,
                quantita=quantita,
                prezzo_unitario_cent=piatto.prezzo_cent,
                note=note.strip() if note and note.strip() else None,
            )
        return riga

    def modifica_quantita_riga(self, riga_id: int, quantita: int) -> RigaOrdine:

        rules.valida_quantita(quantita)
        riga = self._ordini.riga_per_id(riga_id)
        self._esigi_aperto(riga.ordine_id)
        with transazione(self._conn):
            aggiornata = self._ordini.aggiorna_quantita_riga(riga_id, quantita)
        return aggiornata

    def rimuovi_riga(self, riga_id: int) -> None:

        riga = self._ordini.riga_per_id(riga_id)
        self._esigi_aperto(riga.ordine_id)
        with transazione(self._conn):
            self._ordini.elimina_riga(riga_id)

    def invia_ordine(self, ordine_id: int) -> EsitoInvio:

        ordine = self._ordini.per_id(ordine_id)
        rules.prossimo_stato(ordine.stato, Azione.INVIA)

        righe = self._ordini.righe_di(ordine_id)
        if not righe:
            raise ValidazioneError("L'ordine non ha righe: non c'e' nulla da inviare.")

        ricette = self._piatti.ricette_di_molti({riga.piatto_id for riga in righe})
        consumo = rules.consumo_richiesto(
            [(riga.piatto_id, riga.quantita) for riga in righe], ricette
        )
        ingredienti = self._ingredienti.mappa_per_ids(consumo.keys())
        carenze = rules.verifica_fattibilita(
            consumo=consumo,
            giacenze={
                ingrediente_id: ingrediente.giacenza
                for ingrediente_id, ingrediente in ingredienti.items()
            },
            conteggi={
                ingrediente_id: ingrediente.conteggio
                for ingrediente_id, ingrediente in ingredienti.items()
            },
            nomi={
                ingrediente_id: ingrediente.nome
                for ingrediente_id, ingrediente in ingredienti.items()
            },
        )
        if carenze:
            raise MagazzinoInsufficienteError(carenze)

        quando = self._clock()
        with transazione(self._conn):
            for ingrediente_id, quantita in sorted(consumo.items()):
                self._movimenti.registra(
                    ingrediente_id=ingrediente_id,
                    delta=-quantita,
                    tipo=TipoMovimento.SCARICO_ORDINE,
                    creato_il=quando,
                    ordine_id=ordine_id,
                )
            self._ordini.segna_inviato(ordine_id, quando)

        aggiornati = self._ingredienti.mappa_per_ids(consumo.keys())
        sotto_soglia = rules.ingredienti_sotto_soglia(
            giacenze={
                ingrediente_id: ingrediente.giacenza
                for ingrediente_id, ingrediente in aggiornati.items()
            },
            soglie={
                ingrediente_id: ingrediente.soglia_minima
                for ingrediente_id, ingrediente in aggiornati.items()
            },
        )
        avvisi = tuple(
            AvvisoSoglia(
                ingrediente_id=ingrediente_id,
                nome=aggiornati[ingrediente_id].nome,
                giacenza=aggiornati[ingrediente_id].giacenza,
                soglia=aggiornati[ingrediente_id].soglia_minima,
            )
            for ingrediente_id in sotto_soglia
        )
        stime = tuple(
            sorted(
                ingrediente.nome
                for ingrediente in aggiornati.values()
                if ingrediente.conteggio is TipoConteggio.STIMATO
            )
        )
        return EsitoInvio(
            ordine_id=ordine_id,
            movimenti_creati=len(consumo),
            avvisi_sotto_soglia=avvisi,
            stime_coinvolte=stime,
        )

    def chiudi_ordine(self, ordine_id: int) -> Ordine:

        ordine = self._ordini.per_id(ordine_id)
        rules.prossimo_stato(ordine.stato, Azione.CHIUDI)
        righe = self._ordini.righe_di(ordine_id)
        totale = rules.totale_ordine(
            [(riga.quantita, riga.prezzo_unitario_cent) for riga in righe]
        )
        with transazione(self._conn):
            chiuso = self._ordini.segna_chiuso(ordine_id, self._clock(), totale)
        return chiuso

    def annulla_ordine(self, ordine_id: int, motivo: str) -> Ordine:

        motivo_pulito = motivo.strip() if motivo else ""
        if not motivo_pulito:
            raise ValidazioneError("L'annullo richiede un motivo.")
        ordine = self._ordini.per_id(ordine_id)
        rules.prossimo_stato(ordine.stato, Azione.ANNULLA)

        da_stornare = (
            self._movimenti.elenca_per_ordine(ordine_id, TipoMovimento.SCARICO_ORDINE)
            if ordine.stato is StatoOrdine.INVIATO
            else []
        )
        quando = self._clock()
        with transazione(self._conn):
            for movimento in da_stornare:
                self._movimenti.registra(
                    ingrediente_id=movimento.ingrediente_id,
                    delta=-movimento.delta,
                    tipo=TipoMovimento.STORNO_ORDINE,
                    creato_il=quando,
                    ordine_id=ordine_id,
                    motivo=f"annullo ordine {ordine_id}: {motivo_pulito}",
                )
            annullato = self._ordini.segna_annullato(ordine_id)
        return annullato

    def elenca(self, stati: Collection[StatoOrdine] | None = None) -> list[Ordine]:

        return self._ordini.elenca(stati)

    def riepiloghi(self, stati: Collection[StatoOrdine] | None = None) -> list[RiepilogoOrdine]:

        ordini = self._ordini.elenca(stati)
        conteggi = self._ordini.conta_righe_per_ordini([ordine.id for ordine in ordini])
        riepiloghi: list[RiepilogoOrdine] = []
        for ordine in ordini:
            if ordine.totale_cent is not None:
                totale = ordine.totale_cent
            else:
                righe = self._ordini.righe_di(ordine.id)
                totale = rules.totale_ordine(
                    [(riga.quantita, riga.prezzo_unitario_cent) for riga in righe]
                )
            riepiloghi.append(
                RiepilogoOrdine(
                    ordine=ordine,
                    numero_righe=conteggi.get(ordine.id, 0),
                    totale_cent=totale,
                )
            )
        return riepiloghi

    def dettaglio(self, ordine_id: int) -> OrdineDettaglio:

        ordine = self._ordini.per_id(ordine_id)
        righe = self._ordini.righe_di(ordine_id)
        nomi = self._piatti.nomi_per_ids({riga.piatto_id for riga in righe})
        dettagli = tuple(
            RigaOrdineDettaglio(
                riga=riga, nome_piatto=nomi.get(riga.piatto_id, str(riga.piatto_id))
            )
            for riga in righe
        )
        totale = (
            ordine.totale_cent
            if ordine.totale_cent is not None
            else rules.totale_ordine(
                [(riga.quantita, riga.prezzo_unitario_cent) for riga in righe]
            )
        )
        return OrdineDettaglio(ordine=ordine, righe=dettagli, totale_cent=totale)

    def _esigi_aperto(self, ordine_id: int) -> None:

        ordine = self._ordini.per_id(ordine_id)
        if ordine.stato is not StatoOrdine.APERTO:
            raise TransizioneNonValidaError(
                f"L'ordine {ordine_id} e' in stato {ordine.stato.value}: "
                "le righe si modificano solo quando e' aperto."
            )
