

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime

from gestionale.domain import rules
from gestionale.domain.errors import ConflittoError, MagazzinoInsufficienteError, ValidazioneError
from gestionale.domain.models import (
    Carenza,
    Ingrediente,
    Movimento,
    Piatto,
    TipoConteggio,
    TipoMovimento,
    Unita,
)
from gestionale.persistence.db import transazione
from gestionale.persistence.repositories import (
    IngredienteRepository,
    MovimentoRepository,
    PiattoRepository,
)

MOTIVO_GIACENZA_INIZIALE = "giacenza iniziale"


class MagazzinoService:

    def __init__(
        self,
        conn: sqlite3.Connection,
        ingredienti: IngredienteRepository,
        movimenti: MovimentoRepository,
        piatti: PiattoRepository,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:

        self._conn = conn
        self._ingredienti = ingredienti
        self._movimenti = movimenti
        self._piatti = piatti
        self._clock = clock

    def crea_ingrediente(
        self,
        *,
        nome: str,
        unita: Unita,
        conteggio: TipoConteggio,
        giacenza_iniziale: int = 0,
        soglia_minima: int = 0,
        prezzo_acquisto_cent: int | None = None,
    ) -> Ingrediente:

        pulito = rules.pulisci_nome(nome)
        rules.valida_non_negativo(giacenza_iniziale, "La giacenza iniziale")
        rules.valida_non_negativo(soglia_minima, "La soglia minima")
        if prezzo_acquisto_cent is not None:
            rules.valida_non_negativo(prezzo_acquisto_cent, "Il prezzo d'acquisto")
        if self._ingredienti.per_nome(pulito) is not None:
            raise ConflittoError(f"Esiste gia' un ingrediente chiamato '{pulito}'.")

        with transazione(self._conn):
            creato = self._ingredienti.inserisci(
                nome=pulito,
                unita=unita,
                conteggio=conteggio,
                soglia_minima=soglia_minima,
                prezzo_acquisto_cent=prezzo_acquisto_cent,
                creato_il=self._clock(),
            )
            if giacenza_iniziale > 0:
                self._movimenti.registra(
                    ingrediente_id=creato.id,
                    delta=giacenza_iniziale,
                    tipo=TipoMovimento.CARICO,
                    creato_il=self._clock(),
                    motivo=MOTIVO_GIACENZA_INIZIALE,
                )
        return self._ingredienti.per_id(creato.id)

    def aggiorna_ingrediente(
        self,
        ingrediente_id: int,
        *,
        nome: str,
        unita: Unita,
        conteggio: TipoConteggio,
        soglia_minima: int,
        prezzo_acquisto_cent: int | None,
    ) -> Ingrediente:

        attuale = self._ingredienti.per_id(ingrediente_id)
        pulito = rules.pulisci_nome(nome)
        rules.valida_non_negativo(soglia_minima, "La soglia minima")
        if prezzo_acquisto_cent is not None:
            rules.valida_non_negativo(prezzo_acquisto_cent, "Il prezzo d'acquisto")

        omonimo = self._ingredienti.per_nome(pulito)
        if omonimo is not None and omonimo.id != ingrediente_id:
            raise ConflittoError(f"Esiste gia' un ingrediente chiamato '{pulito}'.")

        if unita is not attuale.unita:
            if self._ingredienti.ha_movimenti(ingrediente_id) or self._ingredienti.usato_in_ricette(
                ingrediente_id
            ):
                raise ConflittoError(
                    "L'unita di misura non e' modificabile: l'ingrediente ha gia' "
                    "movimenti o compare in una ricetta."
                )

        with transazione(self._conn):
            aggiornato = self._ingredienti.aggiorna(
                ingrediente_id,
                nome=pulito,
                unita=unita,
                conteggio=conteggio,
                soglia_minima=soglia_minima,
                prezzo_acquisto_cent=prezzo_acquisto_cent,
            )
        return aggiornato

    def disattiva_ingrediente(self, ingrediente_id: int) -> list[Piatto]:

        self._ingredienti.per_id(ingrediente_id)
        piatti_ids = self._ingredienti.usato_in_ricette(ingrediente_id, solo_piatti_attivi=True)
        with transazione(self._conn):
            self._ingredienti.imposta_attivo(ingrediente_id, False)
        return [self._piatti.per_id(piatto_id) for piatto_id in piatti_ids]

    def carico(self, ingrediente_id: int, quantita: int, motivo: str | None = None) -> Movimento:

        rules.valida_quantita(quantita)
        ingrediente = self._ingredienti.per_id(ingrediente_id)
        if not ingrediente.attivo:
            raise ConflittoError(f"L'ingrediente '{ingrediente.nome}' non e' attivo.")
        with transazione(self._conn):
            movimento = self._movimenti.registra(
                ingrediente_id=ingrediente_id,
                delta=quantita,
                tipo=TipoMovimento.CARICO,
                creato_il=self._clock(),
                motivo=motivo.strip() if motivo and motivo.strip() else None,
            )
        return movimento

    def rettifica(self, ingrediente_id: int, nuova_giacenza: int, motivo: str) -> Movimento | None:

        if not isinstance(nuova_giacenza, int) or isinstance(nuova_giacenza, bool):
            raise ValidazioneError("La giacenza contata deve essere un numero intero.")
        motivo_pulito = motivo.strip() if motivo else ""
        if not motivo_pulito:
            raise ValidazioneError("La rettifica richiede un motivo.")
        ingrediente = self._ingredienti.per_id(ingrediente_id)
        if ingrediente.conteggio is TipoConteggio.ESATTO and nuova_giacenza < 0:
            raise ValidazioneError(
                f"'{ingrediente.nome}' ha conteggio esatto: la giacenza non puo' essere negativa."
            )
        delta = nuova_giacenza - ingrediente.giacenza
        if delta == 0:
            return None
        with transazione(self._conn):
            movimento = self._movimenti.registra(
                ingrediente_id=ingrediente_id,
                delta=delta,
                tipo=TipoMovimento.RETTIFICA,
                creato_il=self._clock(),
                motivo=motivo_pulito,
            )
        return movimento

    def scarto(self, ingrediente_id: int, quantita: int, motivo: str) -> Movimento:

        rules.valida_quantita(quantita)
        motivo_pulito = motivo.strip() if motivo else ""
        if not motivo_pulito:
            raise ValidazioneError("Lo scarto richiede un motivo.")
        ingrediente = self._ingredienti.per_id(ingrediente_id)
        if (
            ingrediente.conteggio is TipoConteggio.ESATTO
            and ingrediente.giacenza - quantita < 0
        ):
            raise MagazzinoInsufficienteError(
                (
                    Carenza(
                        ingrediente_id=ingrediente.id,
                        nome=ingrediente.nome,
                        richiesto=quantita,
                        disponibile=ingrediente.giacenza,
                    ),
                )
            )
        with transazione(self._conn):
            movimento = self._movimenti.registra(
                ingrediente_id=ingrediente_id,
                delta=-quantita,
                tipo=TipoMovimento.SCARTO,
                creato_il=self._clock(),
                motivo=motivo_pulito,
            )
        return movimento

    def elenca(
        self, solo_sotto_soglia: bool = False, solo_attivi: bool = False
    ) -> list[Ingrediente]:

        ingredienti = self._ingredienti.elenca(solo_attivi=solo_attivi)
        if not solo_sotto_soglia:
            return ingredienti
        return [ingrediente for ingrediente in ingredienti if ingrediente.sotto_soglia]

    def storico(self, ingrediente_id: int, limite: int = 100) -> list[Movimento]:

        self._ingredienti.per_id(ingrediente_id)
        return self._movimenti.elenca_per_ingrediente(ingrediente_id, limite=limite)

    def ingredienti_sotto_soglia(self) -> list[Ingrediente]:

        attivi = self._ingredienti.elenca(solo_attivi=True)
        ids = rules.ingredienti_sotto_soglia(
            giacenze={ingrediente.id: ingrediente.giacenza for ingrediente in attivi},
            soglie={ingrediente.id: ingrediente.soglia_minima for ingrediente in attivi},
        )
        da_riordinare = set(ids)
        return [ingrediente for ingrediente in attivi if ingrediente.id in da_riordinare]
