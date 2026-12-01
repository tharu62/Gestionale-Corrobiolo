
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from gestionale.domain import rules
from gestionale.domain.errors import ConflittoError, ValidazioneError
from gestionale.domain.models import Piatto, PiattoDisponibilita, StatoOrdine
from gestionale.persistence.db import transazione
from gestionale.persistence.repositories import IngredienteRepository, PiattoRepository

STATI_CHE_BLOCCANO = (StatoOrdine.APERTO, StatoOrdine.INVIATO)


class MenuService:

    def __init__(
        self,
        conn: sqlite3.Connection,
        piatti: PiattoRepository,
        ingredienti: IngredienteRepository,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:

        self._conn = conn
        self._piatti = piatti
        self._ingredienti = ingredienti
        self._clock = clock

    def crea_piatto(self, *, nome: str, categoria: str = "", prezzo_cent: int) -> Piatto:

        pulito = rules.pulisci_nome(nome)
        rules.valida_prezzo_cent(prezzo_cent)
        if self._piatti.per_nome(pulito) is not None:
            raise ConflittoError(f"Esiste gia' un piatto chiamato '{pulito}'.")
        with transazione(self._conn):
            creato = self._piatti.inserisci(
                nome=pulito,
                categoria=categoria.strip(),
                prezzo_cent=prezzo_cent,
                creato_il=self._clock(),
            )
        return creato

    def aggiorna_piatto(
        self, piatto_id: int, *, nome: str, categoria: str, prezzo_cent: int
    ) -> Piatto:

        self._piatti.per_id(piatto_id)
        pulito = rules.pulisci_nome(nome)
        rules.valida_prezzo_cent(prezzo_cent)
        omonimo = self._piatti.per_nome(pulito)
        if omonimo is not None and omonimo.id != piatto_id:
            raise ConflittoError(f"Esiste gia' un piatto chiamato '{pulito}'.")
        with transazione(self._conn):
            aggiornato = self._piatti.aggiorna(
                piatto_id, nome=pulito, categoria=categoria.strip(), prezzo_cent=prezzo_cent
            )
        return aggiornato

    def imposta_ricetta(
        self, piatto_id: int, righe: Mapping[int, int] | Sequence[tuple[int, int]]
    ) -> None:

        self._piatti.per_id(piatto_id)
        coppie = list(righe.items()) if isinstance(righe, Mapping) else list(righe)
        if len({ingrediente_id for ingrediente_id, _ in coppie}) != len(coppie):
            raise ValidazioneError("Un ingrediente compare piu' di una volta nella ricetta.")

        normalizzate: dict[int, int] = {}
        for ingrediente_id, quantita in coppie:
            rules.valida_quantita(quantita)
            ingrediente = self._ingredienti.per_id(ingrediente_id)
            if not ingrediente.attivo:
                raise ConflittoError(
                    f"L'ingrediente '{ingrediente.nome}' non e' attivo e non puo' "
                    "essere usato in una ricetta."
                )
            normalizzate[ingrediente_id] = quantita

        with transazione(self._conn):
            self._piatti.sostituisci_ricetta(piatto_id, normalizzate)

    def ricetta(self, piatto_id: int) -> dict[int, int]:

        self._piatti.per_id(piatto_id)
        return self._piatti.ricetta_di(piatto_id)

    def elenca_con_disponibilita(self, solo_attivi: bool = True) -> list[PiattoDisponibilita]:

        piatti = self._piatti.elenca(solo_attivi=solo_attivi)
        ricette = self._piatti.ricette_di_molti([piatto.id for piatto in piatti])
        ingredienti = self._ingredienti.elenca()
        giacenze = {
            ingrediente.id: (ingrediente.giacenza if ingrediente.attivo else 0)
            for ingrediente in ingredienti
        }
        nomi = {ingrediente.id: ingrediente.nome for ingrediente in ingredienti}

        risultato: list[PiattoDisponibilita] = []
        for piatto in piatti:
            ricetta = ricette.get(piatto.id, {})
            porzioni = rules.porzioni_producibili(ricetta, giacenze)
            mancanti = rules.ingredienti_mancanti(ricetta, giacenze)
            risultato.append(
                PiattoDisponibilita(
                    piatto=piatto,
                    porzioni_disponibili=porzioni,
                    disponibile=porzioni is None or porzioni > 0,
                    ingredienti_mancanti=tuple(
                        nomi.get(ingrediente_id, str(ingrediente_id))
                        for ingrediente_id in mancanti
                    ),
                )
            )
        return risultato

    def imposta_del_giorno(self, piatto_id: int, valore: bool) -> None:

        self._piatti.per_id(piatto_id)
        with transazione(self._conn):
            self._piatti.imposta_del_giorno(piatto_id, valore)

    def disattiva_piatto(self, piatto_id: int) -> None:

        piatto = self._piatti.per_id(piatto_id)
        bloccanti = self._piatti.ordini_con_piatto(piatto_id, STATI_CHE_BLOCCANO)
        if bloccanti:
            elenco = ", ".join(str(ordine_id) for ordine_id in bloccanti)
            raise ConflittoError(
                f"'{piatto.nome}' compare negli ordini ancora da chiudere: {elenco}.",
                dettagli=tuple(bloccanti),
            )
        with transazione(self._conn):
            self._piatti.imposta_attivo(piatto_id, False)

    def costo_materia_prima(self, piatto_id: int) -> int | None:

        self._piatti.per_id(piatto_id)
        ricetta = self._piatti.ricetta_di(piatto_id)
        ingredienti = self._ingredienti.mappa_per_ids(ricetta.keys())
        prezzi = {
            ingrediente_id: ingrediente.prezzo_acquisto_cent
            for ingrediente_id, ingrediente in ingredienti.items()
        }
        return rules.costo_materia_prima(ricetta, prezzi)
