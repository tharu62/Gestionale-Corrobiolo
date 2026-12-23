"""Repositories: all of the application's SQL, and only that.

Each repository receives its connection through the constructor, never opens
transactions itself (that is the orchestrating service's job), and returns
domain dataclasses: no raw SQLite row ever leaves this layer.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection, Iterable, Mapping
from datetime import datetime

from gestionale.domain.errors import ConflittoError, NonTrovatoError
from gestionale.domain.models import (
    Ingrediente,
    Movimento,
    Ordine,
    Piatto,
    RigaOrdine,
    StatoOrdine,
    TipoConteggio,
    TipoMovimento,
    Unita,
)
from gestionale.domain.rules import normalizza_nome
from gestionale.persistence.db import a_testo, da_testo


def _momento(valore: str) -> datetime:
    """Converts a non-null timestamp read from the database."""
    convertito = da_testo(valore)
    if convertito is None:
        raise ValueError("timestamp nullo nel database")
    return convertito


def _ingrediente(riga: sqlite3.Row) -> Ingrediente:
    """Builds an Ingrediente from a database row."""
    return Ingrediente(
        id=riga["id"],
        nome=riga["nome"],
        unita=Unita(riga["unita"]),
        conteggio=TipoConteggio(riga["conteggio"]),
        giacenza=riga["giacenza"],
        soglia_minima=riga["soglia_minima"],
        prezzo_acquisto_cent=riga["prezzo_acquisto_cent"],
        attivo=bool(riga["attivo"]),
        creato_il=_momento(riga["creato_il"]),
    )


def _piatto(riga: sqlite3.Row) -> Piatto:
    """Builds a Piatto from a database row."""
    return Piatto(
        id=riga["id"],
        nome=riga["nome"],
        categoria=riga["categoria"],
        prezzo_cent=riga["prezzo_cent"],
        attivo=bool(riga["attivo"]),
        del_giorno=bool(riga["del_giorno"]),
        creato_il=_momento(riga["creato_il"]),
    )


def _ordine(riga: sqlite3.Row) -> Ordine:
    """Builds an Ordine from a database row."""
    return Ordine(
        id=riga["id"],
        tavolo=riga["tavolo"],
        stato=StatoOrdine(riga["stato"]),
        creato_il=_momento(riga["creato_il"]),
        inviato_il=da_testo(riga["inviato_il"]),
        chiuso_il=da_testo(riga["chiuso_il"]),
        totale_cent=riga["totale_cent"],
    )


def _riga_ordine(riga: sqlite3.Row) -> RigaOrdine:
    """Builds a RigaOrdine from a database row."""
    return RigaOrdine(
        id=riga["id"],
        ordine_id=riga["ordine_id"],
        piatto_id=riga["piatto_id"],
        quantita=riga["quantita"],
        prezzo_unitario_cent=riga["prezzo_unitario_cent"],
        note=riga["note"],
    )


def _movimento(riga: sqlite3.Row) -> Movimento:
    """Builds a Movimento from a database row."""
    return Movimento(
        id=riga["id"],
        ingrediente_id=riga["ingrediente_id"],
        delta=riga["delta"],
        tipo=TipoMovimento(riga["tipo"]),
        ordine_id=riga["ordine_id"],
        motivo=riga["motivo"],
        giacenza_risultante=riga["giacenza_risultante"],
        creato_il=_momento(riga["creato_il"]),
    )


def _elenco_json(valori: Iterable[object]) -> str:
    """Serializes values as a JSON array, to be bound to a single ``?``.

    Used with ``IN (SELECT value FROM json_each(?))`` so that the SQL text
    stays constant whatever the number of values.
    """
    return json.dumps(list(valori))


class IngredienteRepository:
    """
    Access to the ingredient catalog.
    """
    def __init__(self, conn: sqlite3.Connection) -> None:
        """
        Initializes the repository.

        Args:
            conn: database connection.
        """
        self._conn = conn

    def inserisci(
        self,
        *,
        nome: str,
        unita: Unita,
        conteggio: TipoConteggio,
        soglia_minima: int,
        prezzo_acquisto_cent: int | None,
        creato_il: datetime,
    ) -> Ingrediente:
        """
        Inserts an ingredient with zero stock.

        Args:
            nome: already-cleaned name.
            unita: base unit.
            conteggio: counting type.
            soglia_minima: warning threshold, zero to disable it.
            prezzo_acquisto_cent: price per base unit, if known.
            creato_il: creation timestamp.

        Returns:
            The newly created ingredient.

        Raises:
            ConflittoError: if an ingredient with the same name already exists.
        """

        try:
            cursore = self._conn.execute(
                "INSERT INTO ingrediente "
                "(nome, unita, conteggio, giacenza, soglia_minima, prezzo_acquisto_cent, "
                " attivo, creato_il) "
                "VALUES (?, ?, ?, 0, ?, ?, 1, ?)",
                (
                    nome,
                    unita.value,
                    conteggio.value,
                    soglia_minima,
                    prezzo_acquisto_cent,
                    a_testo(creato_il),
                ),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Esiste gia' un ingrediente chiamato '{nome}'.") from errore
        return self.per_id(int(cursore.lastrowid or 0))

    def aggiorna(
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
        Updates the editable fields of an ingredient.

        Stock level is not one of them: it only changes through a movement.

        Args:
            ingrediente_id: ingredient id.
            nome: new name, already cleaned.
            unita: new base unit.
            conteggio: new counting type.
            soglia_minima: new threshold.
            prezzo_acquisto_cent: new purchase price.

        Returns:
            The updated ingredient.

        Raises:
            NonTrovatoError: if the ingredient does not exist.
            ConflittoError: if the new name is already in use.
        """

        self.per_id(ingrediente_id)
        try:
            self._conn.execute(
                "UPDATE ingrediente SET nome = ?, unita = ?, conteggio = ?, "
                "soglia_minima = ?, prezzo_acquisto_cent = ? WHERE id = ?",
                (
                    nome,
                    unita.value,
                    conteggio.value,
                    soglia_minima,
                    prezzo_acquisto_cent,
                    ingrediente_id,
                ),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Esiste gia' un ingrediente chiamato '{nome}'.") from errore
        return self.per_id(ingrediente_id)

    def imposta_attivo(self, ingrediente_id: int, attivo: bool) -> None:
        """
        Activates or deactivates an ingredient.

        Args:
            ingrediente_id: ingredient id.
            attivo: new state.

        Raises:
            NonTrovatoError: if the ingredient does not exist.
        """

        self.per_id(ingrediente_id)
        self._conn.execute(
            "UPDATE ingrediente SET attivo = ? WHERE id = ?",
            (1 if attivo else 0, ingrediente_id),
        )

    def per_id(self, ingrediente_id: int) -> Ingrediente:
        """
        Reads an ingredient by id.

        Args:
            ingrediente_id: ingredient id.

        Returns:
            The ingredient.

        Raises:
            NonTrovatoError: if the ingredient does not exist.
        """
        riga = self._conn.execute(
            "SELECT * FROM ingrediente WHERE id = ?", (ingrediente_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Ingrediente {ingrediente_id} non trovato.")
        return _ingrediente(riga)

    def per_nome(self, nome: str) -> Ingrediente | None:
        """
        Looks up an ingredient by name, ignoring case and surrounding spaces.

        The comparison happens in Python, not SQL: SQLite's ``lower()`` does
        not fold accented letters, so it would fail to recognize names that
        the operator considers duplicates.

        Args:
            nome: name to search for.

        Returns:
            The matching ingredient, or ``None``.
        """

        cercato = normalizza_nome(nome)
        for riga in self._conn.execute("SELECT * FROM ingrediente"):
            if normalizza_nome(riga["nome"]) == cercato:
                return _ingrediente(riga)
        return None

    def elenca(self, solo_attivi: bool = False) -> list[Ingrediente]:
        """
        Lists ingredients in alphabetical order.

        Args:
            solo_attivi: if true, excludes deactivated ones.

        Returns:
            The ingredients ordered by name.
        """

        sql = "SELECT * FROM ingrediente"
        if solo_attivi:
            sql += " WHERE attivo = 1"
        sql += " ORDER BY nome COLLATE NOCASE"
        return [_ingrediente(riga) for riga in self._conn.execute(sql)]

    def mappa_per_ids(self, ids: Collection[int]) -> dict[int, Ingrediente]:
        """
        Reads multiple ingredients in a single query.

        Args:
            ids: ids of the ingredients to read.

        Returns:
            Map ``id -> ingredient``, omitting nonexistent keys.
        """

        if not ids:
            return {}
        elenco = list(ids)
        righe = self._conn.execute(
            "SELECT * FROM ingrediente WHERE id IN (SELECT value FROM json_each(?))",
            (_elenco_json(elenco),),
        )
        return {riga["id"]: _ingrediente(riga) for riga in righe}

    def ha_movimenti(self, ingrediente_id: int) -> bool:
        """
        Indicates whether the ingredient already has recorded movements.

        Args:
            ingrediente_id: ingredient id.

        Returns:
            ``True`` if at least one movement exists.
        """

        riga = self._conn.execute(
            "SELECT 1 FROM movimento_magazzino WHERE ingrediente_id = ? LIMIT 1",
            (ingrediente_id,),
        ).fetchone()
        return riga is not None

    def usato_in_ricette(self, ingrediente_id: int, solo_piatti_attivi: bool = False) -> list[int]:
        """
        Lists the dishes that use the ingredient.

        Args:
            ingrediente_id: ingredient id.
            solo_piatti_attivi: if true, only considers active dishes.

        Returns:
            The dish ids, in ascending order.
        """

        sql = (
            "SELECT r.piatto_id FROM ricetta_riga r "
            "JOIN piatto p ON p.id = r.piatto_id "
            "WHERE r.ingrediente_id = ?"
        )
        if solo_piatti_attivi:
            sql += " AND p.attivo = 1"
        sql += " ORDER BY r.piatto_id"
        return [riga["piatto_id"] for riga in self._conn.execute(sql, (ingrediente_id,))]


class MovimentoRepository:
    """
    Access to the warehouse movement ledger.
    """
    def __init__(self, conn: sqlite3.Connection) -> None:
        """
        Initializes the repository.

        Args:
            conn: database connection.
        """
        self._conn = conn

    def registra(
        self,
        *,
        ingrediente_id: int,
        delta: int,
        tipo: TipoMovimento,
        creato_il: datetime,
        ordine_id: int | None = None,
        motivo: str | None = None,
    ) -> Movimento:
        """
        Records a movement and updates the ingredient's stock level.

        This is the only place in the application that writes
        ``ingrediente.giacenza``: that keeps the invariant "stock equals the
        sum of all deltas" from being violated by any other code path.

        Args:
            ingrediente_id: id of the moved ingredient.
            delta: signed change, nonzero.
            tipo: movement reason code.
            creato_il: movement timestamp.
            ordine_id: related order, for order deductions and reversals.
            motivo: justification, required for adjustments and write-offs.

        Returns:
            The recorded movement.

        Raises:
            NonTrovatoError: if the ingredient does not exist.
            ConflittoError: if the movement violates a schema constraint.
        """

        riga = self._conn.execute(
            "SELECT giacenza FROM ingrediente WHERE id = ?", (ingrediente_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Ingrediente {ingrediente_id} non trovato.")
        risultante = riga["giacenza"] + delta
        try:
            cursore = self._conn.execute(
                "INSERT INTO movimento_magazzino "
                "(ingrediente_id, delta, tipo, ordine_id, motivo, giacenza_risultante, creato_il) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    ingrediente_id,
                    delta,
                    tipo.value,
                    ordine_id,
                    motivo,
                    risultante,
                    a_testo(creato_il),
                ),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Movimento non valido: {errore}") from errore
        self._conn.execute(
            "UPDATE ingrediente SET giacenza = ? WHERE id = ?", (risultante, ingrediente_id)
        )
        return self.per_id(int(cursore.lastrowid or 0))

    def per_id(self, movimento_id: int) -> Movimento:
        """
        Reads a movement by id.

        Args:
            movimento_id: movement id.

        Returns:
            The movement.

        Raises:
            NonTrovatoError: if the movement does not exist.
        """

        riga = self._conn.execute(
            "SELECT * FROM movimento_magazzino WHERE id = ?", (movimento_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Movimento {movimento_id} non trovato.")
        return _movimento(riga)

    def elenca_per_ingrediente(self, ingrediente_id: int, limite: int = 100) -> list[Movimento]:
        """
        Lists an ingredient's movements, most recent first.

        Args:
            ingrediente_id: ingredient id.
            limite: maximum number of movements to return.

        Returns:
            The movements in reverse chronological order.
        """

        righe = self._conn.execute(
            "SELECT * FROM movimento_magazzino WHERE ingrediente_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (ingrediente_id, limite),
        )
        return [_movimento(riga) for riga in righe]

    def elenca_per_ordine(
        self, ordine_id: int, tipo: TipoMovimento | None = None
    ) -> list[Movimento]:
        """
        Lists the movements linked to an order.

        Args:
            ordine_id: order id.
            tipo: if given, filters by reason code.

        Returns:
            The movements in insertion order.
        """

        sql = "SELECT * FROM movimento_magazzino WHERE ordine_id = ?"
        parametri: list[object] = [ordine_id]
        if tipo is not None:
            sql += " AND tipo = ?"
            parametri.append(tipo.value)
        sql += " ORDER BY id"
        return [_movimento(riga) for riga in self._conn.execute(sql, parametri)]

    def somma_delta(self, ingrediente_id: int) -> int:
        """
        Sums the deltas of all movements for an ingredient.

        Used to verify the stock-level invariant.

        Args:
            ingrediente_id: ingredient id.

        Returns:
            The sum of the deltas, zero if there are no movements.
        """

        riga = self._conn.execute(
            "SELECT COALESCE(SUM(delta), 0) AS totale FROM movimento_magazzino "
            "WHERE ingrediente_id = ?",
            (ingrediente_id,),
        ).fetchone()
        return int(riga["totale"])


class PiattoRepository:
    """
    Access to the dish catalog and recipes.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        """
        Initializes the repository.

        Args:
            conn: database connection.
        """
        self._conn = conn

    def inserisci(
        self, *, nome: str, categoria: str, prezzo_cent: int, creato_il: datetime
    ) -> Piatto:
        """
        Inserts an active dish with no recipe.

        Args:
            nome: already-cleaned name.
            categoria: category, possibly empty.
            prezzo_cent: selling price in cents.
            creato_il: creation timestamp.

        Returns:
            The newly created dish.

        Raises:
            ConflittoError: if a dish with the same name already exists.
        """

        try:
            cursore = self._conn.execute(
                "INSERT INTO piatto (nome, categoria, prezzo_cent, attivo, del_giorno, creato_il) "
                "VALUES (?, ?, ?, 1, 0, ?)",
                (nome, categoria, prezzo_cent, a_testo(creato_il)),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Esiste gia' un piatto chiamato '{nome}'.") from errore
        return self.per_id(int(cursore.lastrowid or 0))

    def aggiorna(
        self, piatto_id: int, *, nome: str, categoria: str, prezzo_cent: int
    ) -> Piatto:
        """
        Updates a dish's name, category, and price.

        Args:
            piatto_id: dish id.
            nome: new name, already cleaned.
            categoria: new category.
            prezzo_cent: new price in cents.

        Returns:
            The updated dish.

        Raises:
            NonTrovatoError: if the dish does not exist.
            ConflittoError: if the new name is already in use.
        """

        self.per_id(piatto_id)
        try:
            self._conn.execute(
                "UPDATE piatto SET nome = ?, categoria = ?, prezzo_cent = ? WHERE id = ?",
                (nome, categoria, prezzo_cent, piatto_id),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Esiste gia' un piatto chiamato '{nome}'.") from errore
        return self.per_id(piatto_id)

    def imposta_attivo(self, piatto_id: int, attivo: bool) -> None:
        """
        Activates or deactivates a dish.

        Args:
            piatto_id: dish id.
            attivo: new state.

        Raises:
            NonTrovatoError: if the dish does not exist.
        """

        self.per_id(piatto_id)
        self._conn.execute(
            "UPDATE piatto SET attivo = ? WHERE id = ?", (1 if attivo else 0, piatto_id)
        )

    def imposta_del_giorno(self, piatto_id: int, valore: bool) -> None:
        """
        Sets or clears the dish-of-the-day flag.

        Args:
            piatto_id: dish id.
            valore: new state.

        Raises:
            NonTrovatoError: if the dish does not exist.
        """

        self.per_id(piatto_id)
        self._conn.execute(
            "UPDATE piatto SET del_giorno = ? WHERE id = ?", (1 if valore else 0, piatto_id)
        )

    def per_id(self, piatto_id: int) -> Piatto:
        """
        Reads a dish by id.

        Args:
            piatto_id: dish id.

        Returns:
            The dish.

        Raises:
            NonTrovatoError: if the dish does not exist.
        """
        riga = self._conn.execute("SELECT * FROM piatto WHERE id = ?", (piatto_id,)).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Piatto {piatto_id} non trovato.")
        return _piatto(riga)

    def per_nome(self, nome: str) -> Piatto | None:
        """
        Looks up a dish by name, ignoring case and surrounding spaces.

        Args:
            nome: name to search for.

        Returns:
            The matching dish, or ``None``.
        """
        cercato = normalizza_nome(nome)
        for riga in self._conn.execute("SELECT * FROM piatto"):
            if normalizza_nome(riga["nome"]) == cercato:
                return _piatto(riga)
        return None

    def elenca(self, solo_attivi: bool = False) -> list[Piatto]:
        """
        Lists dishes with the dish of the day first.

        Args:
            solo_attivi: if true, excludes deactivated ones.

        Returns:
            The dishes ordered by "dish of the day", category, and name.
        """
        sql = "SELECT * FROM piatto"
        if solo_attivi:
            sql += " WHERE attivo = 1"
        sql += " ORDER BY del_giorno DESC, categoria COLLATE NOCASE, nome COLLATE NOCASE"
        return [_piatto(riga) for riga in self._conn.execute(sql)]

    def ricetta_di(self, piatto_id: int) -> dict[int, int]:
        """
        Reads a dish's recipe.

        Args:
            piatto_id: dish id.

        Returns:
            Map ``ingredient id -> quantity per portion``; empty if the dish
            does not consume stock.
        """
        righe = self._conn.execute(
            "SELECT ingrediente_id, quantita FROM ricetta_riga WHERE piatto_id = ?",
            (piatto_id,),
        )
        return {riga["ingrediente_id"]: riga["quantita"] for riga in righe}

    def ricette_di_molti(self, piatto_ids: Collection[int]) -> dict[int, dict[int, int]]:
        """
        Reads the recipes of multiple dishes in a single query.

        Args:
            piatto_ids: dish ids.

        Returns:
            Map ``dish id -> recipe``; dishes without a recipe appear with an
            empty map.
        """
        if not piatto_ids:
            return {}
        elenco = list(piatto_ids)
        ricette: dict[int, dict[int, int]] = {piatto_id: {} for piatto_id in elenco}
        righe = self._conn.execute(
            "SELECT piatto_id, ingrediente_id, quantita FROM ricetta_riga "
            "WHERE piatto_id IN (SELECT value FROM json_each(?))",
            (_elenco_json(elenco),),
        )
        for riga in righe:
            ricette[riga["piatto_id"]][riga["ingrediente_id"]] = riga["quantita"]
        return ricette

    def sostituisci_ricetta(self, piatto_id: int, righe: Mapping[int, int]) -> None:
        """
        Replaces a dish's recipe with the one given.

        Args:
            piatto_id: dish id.
            righe: map ``ingredient id -> quantity per portion``; empty to
                clear the recipe.

        Raises:
            NonTrovatoError: if the dish does not exist.
            ConflittoError: if a given ingredient does not exist.
        """
        self.per_id(piatto_id)
        self._conn.execute("DELETE FROM ricetta_riga WHERE piatto_id = ?", (piatto_id,))
        try:
            self._conn.executemany(
                "INSERT INTO ricetta_riga (piatto_id, ingrediente_id, quantita) VALUES (?, ?, ?)",
                [
                    (piatto_id, ingrediente_id, quantita)
                    for ingrediente_id, quantita in righe.items()
                ],
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Ricetta non valida: {errore}") from errore

    def ordini_con_piatto(self, piatto_id: int, stati: Collection[StatoOrdine]) -> list[int]:
        """
        Lists orders in given states that contain the dish.

        Args:
            piatto_id: dish id.
            stati: states to consider.

        Returns:
            The order ids, in ascending order.
        """
        if not stati:
            return []
        valori = [stato.value for stato in stati]
        righe = self._conn.execute(
            "SELECT DISTINCT o.id FROM ordine o "
            "JOIN riga_ordine r ON r.ordine_id = o.id "
            "WHERE r.piatto_id = ? "
            "AND o.stato IN (SELECT value FROM json_each(?)) "
            "ORDER BY o.id",
            (piatto_id, _elenco_json(valori)),
        )
        return [riga["id"] for riga in righe]

    def nomi_per_ids(self, piatto_ids: Collection[int]) -> dict[int, str]:
        """
        Reads the names of multiple dishes.

        Args:
            piatto_ids: dish ids.

        Returns:
            Map ``dish id -> name``.
        """
        if not piatto_ids:
            return {}
        elenco = list(piatto_ids)
        righe = self._conn.execute(
            "SELECT id, nome FROM piatto WHERE id IN (SELECT value FROM json_each(?))",
            (_elenco_json(elenco),),
        )
        return {riga["id"]: riga["nome"] for riga in righe}


class OrdineRepository:
    """Access to orders and their line items."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """
        Initializes the repository.

        Args:
            conn: database connection.
        """
        self._conn = conn

    def apri(self, *, tavolo: str, creato_il: datetime) -> Ordine:
        """
        Creates an order in the open state.

        Args:
            tavolo: table label, already cleaned.
            creato_il: opening timestamp.

        Returns:
            The newly created order.
        """
        cursore = self._conn.execute(
            "INSERT INTO ordine (tavolo, stato, creato_il) VALUES (?, ?, ?)",
            (tavolo, StatoOrdine.APERTO.value, a_testo(creato_il)),
        )
        return self.per_id(int(cursore.lastrowid or 0))

    def per_id(self, ordine_id: int) -> Ordine:
        """
        Reads an order by id.

        Args:
            ordine_id: order id.

        Returns:
            The order.

        Raises:
            NonTrovatoError: if the order does not exist.
        """
        riga = self._conn.execute("SELECT * FROM ordine WHERE id = ?", (ordine_id,)).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Ordine {ordine_id} non trovato.")
        return _ordine(riga)

    def elenca(self, stati: Collection[StatoOrdine] | None = None) -> list[Ordine]:
        """
        Lists orders, most recent first.

        Args:
            stati: if given, filters by state.

        Returns:
            The orders in reverse chronological order.
        """
        sql = "SELECT * FROM ordine"
        parametri: list[object] = []
        if stati:
            valori = [stato.value for stato in stati]
            sql += " WHERE stato IN (SELECT value FROM json_each(?))"
            parametri.append(_elenco_json(valori))
        sql += " ORDER BY id DESC"
        return [_ordine(riga) for riga in self._conn.execute(sql, parametri)]

    def inserisci_riga(
        self,
        *,
        ordine_id: int,
        piatto_id: int,
        quantita: int,
        prezzo_unitario_cent: int,
        note: str | None,
    ) -> RigaOrdine:
        """
        Inserts a line item into an order.

        Args:
            ordine_id: order id.
            piatto_id: dish id.
            quantita: ordered quantity.
            prezzo_unitario_cent: price copied from the dish.
            note: optional preparation notes.

        Returns:
            The newly created line item.

        Raises:
            ConflittoError: if the order or dish does not exist.
        """
        try:
            cursore = self._conn.execute(
                "INSERT INTO riga_ordine "
                "(ordine_id, piatto_id, quantita, prezzo_unitario_cent, note) "
                "VALUES (?, ?, ?, ?, ?)",
                (ordine_id, piatto_id, quantita, prezzo_unitario_cent, note),
            )
        except sqlite3.IntegrityError as errore:
            raise ConflittoError(f"Riga d'ordine non valida: {errore}") from errore
        return self.riga_per_id(int(cursore.lastrowid or 0))

    def riga_per_id(self, riga_id: int) -> RigaOrdine:
        """
        Reads an order line item by id.

        Args:
            riga_id: line item id.

        Returns:
            The line item.

        Raises:
            NonTrovatoError: if the line item does not exist.
        """
        riga = self._conn.execute(
            "SELECT * FROM riga_ordine WHERE id = ?", (riga_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Riga d'ordine {riga_id} non trovata.")
        return _riga_ordine(riga)

    def aggiorna_quantita_riga(self, riga_id: int, quantita: int) -> RigaOrdine:
        """
        Changes a line item's quantity, leaving the price unchanged.

        Args:
            riga_id: line item id.
            quantita: new quantity.

        Returns:
            The updated line item.

        Raises:
            NonTrovatoError: if the line item does not exist.
        """
        self.riga_per_id(riga_id)
        self._conn.execute(
            "UPDATE riga_ordine SET quantita = ? WHERE id = ?", (quantita, riga_id)
        )
        return self.riga_per_id(riga_id)

    def elimina_riga(self, riga_id: int) -> None:
        """
        Deletes an order line item.

        Args:
            riga_id: line item id.

        Raises:
            NonTrovatoError: if the line item does not exist.
        """
        self.riga_per_id(riga_id)
        self._conn.execute("DELETE FROM riga_ordine WHERE id = ?", (riga_id,))

    def righe_di(self, ordine_id: int) -> list[RigaOrdine]:
        """
        Reads an order's line items.

        Args:
            ordine_id: order id.

        Returns:
            The line items in insertion order.
        """
        righe = self._conn.execute(
            "SELECT * FROM riga_ordine WHERE ordine_id = ? ORDER BY id", (ordine_id,)
        )
        return [_riga_ordine(riga) for riga in righe]

    def conta_righe_per_ordini(self, ordine_ids: Collection[int]) -> dict[int, int]:
        """
        Counts the line items of multiple orders in a single query.

        Args:
            ordine_ids: order ids.

        Returns:
            Map ``order id -> number of line items``.
        """
        if not ordine_ids:
            return {}
        elenco = list(ordine_ids)
        conteggi = {ordine_id: 0 for ordine_id in elenco}
        righe = self._conn.execute(
            "SELECT ordine_id, COUNT(*) AS quante FROM riga_ordine "
            "WHERE ordine_id IN (SELECT value FROM json_each(?)) GROUP BY ordine_id",
            (_elenco_json(elenco),),
        )
        for riga in righe:
            conteggi[riga["ordine_id"]] = riga["quante"]
        return conteggi

    def segna_inviato(self, ordine_id: int, quando: datetime) -> Ordine:
        """
        Moves the order to the sent state.

        Args:
            ordine_id: order id.
            quando: send timestamp.

        Returns:
            The updated order.
        """
        self._conn.execute(
            "UPDATE ordine SET stato = ?, inviato_il = ? WHERE id = ?",
            (StatoOrdine.INVIATO.value, a_testo(quando), ordine_id),
        )
        return self.per_id(ordine_id)

    def segna_chiuso(self, ordine_id: int, quando: datetime, totale_cent: int) -> Ordine:
        """
        Moves the order to the closed state, saving its total.

        Args:
            ordine_id: order id.
            quando: closing timestamp.
            totale_cent: total in cents, frozen.

        Returns:
            The updated order.
        """
        self._conn.execute(
            "UPDATE ordine SET stato = ?, chiuso_il = ?, totale_cent = ? WHERE id = ?",
            (StatoOrdine.CHIUSO.value, a_testo(quando), totale_cent, ordine_id),
        )
        return self.per_id(ordine_id)

    def segna_annullato(self, ordine_id: int) -> Ordine:
        """
        Moves the order to the cancelled state.

        Args:
            ordine_id: order id.

        Returns:
            The updated order.
        """
        self._conn.execute(
            "UPDATE ordine SET stato = ? WHERE id = ?",
            (StatoOrdine.ANNULLATO.value, ordine_id),
        )
        return self.per_id(ordine_id)

    def piatti_usati(self, ordine_id: int) -> set[int]:
        """
        Lists the ids of the dishes present in an order.

        Args:
            ordine_id: order id.

        Returns:
            The dish ids, without duplicates.
        """
        righe: Iterable[sqlite3.Row] = self._conn.execute(
            "SELECT DISTINCT piatto_id FROM riga_ordine WHERE ordine_id = ?", (ordine_id,)
        )
        return {riga["piatto_id"] for riga in righe}