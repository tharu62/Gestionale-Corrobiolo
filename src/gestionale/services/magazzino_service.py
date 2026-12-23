"""Use cases for the warehouse area."""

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
    """Manages the ingredient registry and warehouse stock movements."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        ingredienti: IngredienteRepository,
        movimenti: MovimentoRepository,
        piatti: PiattoRepository,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        """
        Initializes the service.

        Args:
            conn: Connection used to open transactions.
            ingredienti: Ingredient repository.
            movimenti: Movement repository.
            piatti: Dish repository, used to find where an ingredient is used.
            clock: Function returning the current instant; injectable to make
                tests deterministic.
        """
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
        """
        Creates an ingredient.

        If the initial stock is greater than zero, a stock-in movement is
        recorded with the reason "giacenza iniziale": even the first value
        goes through the ledger.

        Args:
            nome: Ingredient name.
            unita: Base unit.
            conteggio: Counting type.
            giacenza_iniziale: Quantity on hand at creation time.
            soglia_minima: Warning threshold, zero to disable it.
            prezzo_acquisto_cent: Price per base unit, if known.

        Returns:
            The created ingredient, with the initial stock already applied.

        Raises:
            ValidazioneError: If a value is invalid.
            ConflittoError: If the name is already in use.
        """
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
        """
        Updates an ingredient.

        The base unit can only be changed as long as the ingredient has no
        movements and does not appear in any recipe: otherwise already
        recorded figures would be reinterpreted.

        Args:
            ingrediente_id: Ingredient id.
            nome: New name.
            unita: New base unit.
            conteggio: New counting type.
            soglia_minima: New threshold.
            prezzo_acquisto_cent: New purchase price.

        Returns:
            The updated ingredient.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
            ValidazioneError: If a value is invalid.
            ConflittoError: If the name is already in use or the unit cannot
                be changed.
        """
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
        """
        Deactivates an ingredient.

        No physical deletion: historical movements and recipes remain
        readable.

        Args:
            ingrediente_id: Ingredient id.

        Returns:
            The active dishes that use the ingredient, which from now on will
            no longer be produceable. The UI shows them as a warning.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
        """
        self._ingredienti.per_id(ingrediente_id)
        piatti_ids = self._ingredienti.usato_in_ricette(ingrediente_id, solo_piatti_attivi=True)
        with transazione(self._conn):
            self._ingredienti.imposta_attivo(ingrediente_id, False)
        return [self._piatti.per_id(piatto_id) for piatto_id in piatti_ids]

    def carico(self, ingrediente_id: int, quantita: int, motivo: str | None = None) -> Movimento:
        """
        Records a warehouse stock-in.

        Args:
            ingrediente_id: Ingredient id.
            quantita: Quantity received, greater than zero.
            motivo: Free-text note, e.g. the supplier.

        Returns:
            The recorded movement.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
            ValidazioneError: If the quantity is invalid.
            ConflittoError: If the ingredient is not active.
        """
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
        """
        Aligns the stock level with the counted value.

        The operator enters what they counted: the system computes the delta.

        Args:
            ingrediente_id: Ingredient id.
            nuova_giacenza: Stock level actually counted.
            motivo: Justification, required.

        Returns:
            The adjustment movement, or ``None`` if the counted value matches
            the recorded one.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
            ValidazioneError: If the reason is empty, the value is not an
                integer, or the adjustment would push an exact-count
                ingredient below zero.
        """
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
        """
        Records a waste/write-off movement.

        Args:
            ingrediente_id: Ingredient id.
            quantita: Quantity discarded, greater than zero.
            motivo: Justification, required.

        Returns:
            The recorded movement.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
            ValidazioneError: If the quantity or reason is invalid.
            MagazzinoInsufficienteError: If the ingredient has exact counting
                and the write-off would push it below zero.
        """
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
        """
        Lists the ingredients.

        Args:
            solo_sotto_soglia: If true, returns only those at or below threshold.
            solo_attivi: If true, excludes deactivated ingredients.

        Returns:
            The ingredients ordered by name.
        """
        ingredienti = self._ingredienti.elenca(solo_attivi=solo_attivi)
        if not solo_sotto_soglia:
            return ingredienti
        return [ingrediente for ingrediente in ingredienti if ingrediente.sotto_soglia]

    def storico(self, ingrediente_id: int, limite: int = 100) -> list[Movimento]:
        """
        Returns the movement history for an ingredient.

        Args:
            ingrediente_id: Ingredient id.
            limite: Maximum number of movements.

        Returns:
            The movements, most recent first.

        Raises:
            NonTrovatoError: If the ingredient does not exist.
        """
        self._ingredienti.per_id(ingrediente_id)
        return self._movimenti.elenca_per_ingrediente(ingrediente_id, limite=limite)

    def ingredienti_sotto_soglia(self) -> list[Ingrediente]:
        """
        Lists the active ingredients that have reached the minimum threshold.

        Returns:
            The ingredients to reorder, ordered by name.
        """
        attivi = self._ingredienti.elenca(solo_attivi=True)
        ids = rules.ingredienti_sotto_soglia(
            giacenze={ingrediente.id: ingrediente.giacenza for ingrediente in attivi},
            soglie={ingrediente.id: ingrediente.soglia_minima for ingrediente in attivi},
        )
        da_riordinare = set(ids)
        return [ingrediente for ingrediente in attivi if ingrediente.id in da_riordinare]
