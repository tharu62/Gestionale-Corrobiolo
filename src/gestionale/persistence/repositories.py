

from __future__ import annotations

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
    convertito = da_testo(valore)
    assert convertito is not None  
    return convertito


def _ingrediente(riga: sqlite3.Row) -> Ingrediente:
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
    return RigaOrdine(
        id=riga["id"],
        ordine_id=riga["ordine_id"],
        piatto_id=riga["piatto_id"],
        quantita=riga["quantita"],
        prezzo_unitario_cent=riga["prezzo_unitario_cent"],
        note=riga["note"],
    )


def _movimento(riga: sqlite3.Row) -> Movimento:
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


def _segnaposti(quanti: int) -> str:
    return ", ".join("?" for _ in range(quanti))


class IngredienteRepository:

    def __init__(self, conn: sqlite3.Connection) -> None:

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

        self.per_id(ingrediente_id)
        self._conn.execute(
            "UPDATE ingrediente SET attivo = ? WHERE id = ?",
            (1 if attivo else 0, ingrediente_id),
        )

    def per_id(self, ingrediente_id: int) -> Ingrediente:

        riga = self._conn.execute(
            "SELECT * FROM ingrediente WHERE id = ?", (ingrediente_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Ingrediente {ingrediente_id} non trovato.")
        return _ingrediente(riga)

    def per_nome(self, nome: str) -> Ingrediente | None:

        cercato = normalizza_nome(nome)
        for riga in self._conn.execute("SELECT * FROM ingrediente"):
            if normalizza_nome(riga["nome"]) == cercato:
                return _ingrediente(riga)
        return None

    def elenca(self, solo_attivi: bool = False) -> list[Ingrediente]:

        sql = "SELECT * FROM ingrediente"
        if solo_attivi:
            sql += " WHERE attivo = 1"
        sql += " ORDER BY nome COLLATE NOCASE"
        return [_ingrediente(riga) for riga in self._conn.execute(sql)]

    def mappa_per_ids(self, ids: Collection[int]) -> dict[int, Ingrediente]:

        if not ids:
            return {}
        elenco = list(ids)
        righe = self._conn.execute(
            f"SELECT * FROM ingrediente WHERE id IN ({_segnaposti(len(elenco))})",
            elenco,
        )
        return {riga["id"]: _ingrediente(riga) for riga in righe}

    def ha_movimenti(self, ingrediente_id: int) -> bool:

        riga = self._conn.execute(
            "SELECT 1 FROM movimento_magazzino WHERE ingrediente_id = ? LIMIT 1",
            (ingrediente_id,),
        ).fetchone()
        return riga is not None

    def usato_in_ricette(self, ingrediente_id: int, solo_piatti_attivi: bool = False) -> list[int]:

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

    def __init__(self, conn: sqlite3.Connection) -> None:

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

        riga = self._conn.execute(
            "SELECT * FROM movimento_magazzino WHERE id = ?", (movimento_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Movimento {movimento_id} non trovato.")
        return _movimento(riga)

    def elenca_per_ingrediente(self, ingrediente_id: int, limite: int = 100) -> list[Movimento]:

        righe = self._conn.execute(
            "SELECT * FROM movimento_magazzino WHERE ingrediente_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (ingrediente_id, limite),
        )
        return [_movimento(riga) for riga in righe]

    def elenca_per_ordine(
        self, ordine_id: int, tipo: TipoMovimento | None = None
    ) -> list[Movimento]:

        sql = "SELECT * FROM movimento_magazzino WHERE ordine_id = ?"
        parametri: list[object] = [ordine_id]
        if tipo is not None:
            sql += " AND tipo = ?"
            parametri.append(tipo.value)
        sql += " ORDER BY id"
        return [_movimento(riga) for riga in self._conn.execute(sql, parametri)]

    def somma_delta(self, ingrediente_id: int) -> int:

        riga = self._conn.execute(
            "SELECT COALESCE(SUM(delta), 0) AS totale FROM movimento_magazzino "
            "WHERE ingrediente_id = ?",
            (ingrediente_id,),
        ).fetchone()
        return int(riga["totale"])


class PiattoRepository:

    def __init__(self, conn: sqlite3.Connection) -> None:

        self._conn = conn

    def inserisci(
        self, *, nome: str, categoria: str, prezzo_cent: int, creato_il: datetime
    ) -> Piatto:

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

        self.per_id(piatto_id)
        self._conn.execute(
            "UPDATE piatto SET attivo = ? WHERE id = ?", (1 if attivo else 0, piatto_id)
        )

    def imposta_del_giorno(self, piatto_id: int, valore: bool) -> None:

        self.per_id(piatto_id)
        self._conn.execute(
            "UPDATE piatto SET del_giorno = ? WHERE id = ?", (1 if valore else 0, piatto_id)
        )

    def per_id(self, piatto_id: int) -> Piatto:

        riga = self._conn.execute("SELECT * FROM piatto WHERE id = ?", (piatto_id,)).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Piatto {piatto_id} non trovato.")
        return _piatto(riga)

    def per_nome(self, nome: str) -> Piatto | None:

        cercato = normalizza_nome(nome)
        for riga in self._conn.execute("SELECT * FROM piatto"):
            if normalizza_nome(riga["nome"]) == cercato:
                return _piatto(riga)
        return None

    def elenca(self, solo_attivi: bool = False) -> list[Piatto]:

        sql = "SELECT * FROM piatto"
        if solo_attivi:
            sql += " WHERE attivo = 1"
        sql += " ORDER BY del_giorno DESC, categoria COLLATE NOCASE, nome COLLATE NOCASE"
        return [_piatto(riga) for riga in self._conn.execute(sql)]

    def ricetta_di(self, piatto_id: int) -> dict[int, int]:

        righe = self._conn.execute(
            "SELECT ingrediente_id, quantita FROM ricetta_riga WHERE piatto_id = ?",
            (piatto_id,),
        )
        return {riga["ingrediente_id"]: riga["quantita"] for riga in righe}

    def ricette_di_molti(self, piatto_ids: Collection[int]) -> dict[int, dict[int, int]]:

        if not piatto_ids:
            return {}
        elenco = list(piatto_ids)
        ricette: dict[int, dict[int, int]] = {piatto_id: {} for piatto_id in elenco}
        righe = self._conn.execute(
            "SELECT piatto_id, ingrediente_id, quantita FROM ricetta_riga "
            f"WHERE piatto_id IN ({_segnaposti(len(elenco))})",
            elenco,
        )
        for riga in righe:
            ricette[riga["piatto_id"]][riga["ingrediente_id"]] = riga["quantita"]
        return ricette

    def sostituisci_ricetta(self, piatto_id: int, righe: Mapping[int, int]) -> None:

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

        if not stati:
            return []
        valori = [stato.value for stato in stati]
        righe = self._conn.execute(
            "SELECT DISTINCT o.id FROM ordine o "
            "JOIN riga_ordine r ON r.ordine_id = o.id "
            f"WHERE r.piatto_id = ? AND o.stato IN ({_segnaposti(len(valori))}) "
            "ORDER BY o.id",
            [piatto_id, *valori],
        )
        return [riga["id"] for riga in righe]

    def nomi_per_ids(self, piatto_ids: Collection[int]) -> dict[int, str]:

        if not piatto_ids:
            return {}
        elenco = list(piatto_ids)
        righe = self._conn.execute(
            f"SELECT id, nome FROM piatto WHERE id IN ({_segnaposti(len(elenco))})",
            elenco,
        )
        return {riga["id"]: riga["nome"] for riga in righe}


class OrdineRepository:

    def __init__(self, conn: sqlite3.Connection) -> None:

        self._conn = conn

    def apri(self, *, tavolo: str, creato_il: datetime) -> Ordine:

        cursore = self._conn.execute(
            "INSERT INTO ordine (tavolo, stato, creato_il) VALUES (?, ?, ?)",
            (tavolo, StatoOrdine.APERTO.value, a_testo(creato_il)),
        )
        return self.per_id(int(cursore.lastrowid or 0))

    def per_id(self, ordine_id: int) -> Ordine:

        riga = self._conn.execute("SELECT * FROM ordine WHERE id = ?", (ordine_id,)).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Ordine {ordine_id} non trovato.")
        return _ordine(riga)

    def elenca(self, stati: Collection[StatoOrdine] | None = None) -> list[Ordine]:

        sql = "SELECT * FROM ordine"
        parametri: list[object] = []
        if stati:
            valori = [stato.value for stato in stati]
            sql += f" WHERE stato IN ({_segnaposti(len(valori))})"
            parametri.extend(valori)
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

        riga = self._conn.execute(
            "SELECT * FROM riga_ordine WHERE id = ?", (riga_id,)
        ).fetchone()
        if riga is None:
            raise NonTrovatoError(f"Riga d'ordine {riga_id} non trovata.")
        return _riga_ordine(riga)

    def aggiorna_quantita_riga(self, riga_id: int, quantita: int) -> RigaOrdine:

        self.riga_per_id(riga_id)
        self._conn.execute(
            "UPDATE riga_ordine SET quantita = ? WHERE id = ?", (quantita, riga_id)
        )
        return self.riga_per_id(riga_id)

    def elimina_riga(self, riga_id: int) -> None:

        self.riga_per_id(riga_id)
        self._conn.execute("DELETE FROM riga_ordine WHERE id = ?", (riga_id,))

    def righe_di(self, ordine_id: int) -> list[RigaOrdine]:

        righe = self._conn.execute(
            "SELECT * FROM riga_ordine WHERE ordine_id = ? ORDER BY id", (ordine_id,)
        )
        return [_riga_ordine(riga) for riga in righe]

    def conta_righe_per_ordini(self, ordine_ids: Collection[int]) -> dict[int, int]:

        if not ordine_ids:
            return {}
        elenco = list(ordine_ids)
        conteggi = {ordine_id: 0 for ordine_id in elenco}
        righe = self._conn.execute(
            "SELECT ordine_id, COUNT(*) AS quante FROM riga_ordine "
            f"WHERE ordine_id IN ({_segnaposti(len(elenco))}) GROUP BY ordine_id",
            elenco,
        )
        for riga in righe:
            conteggi[riga["ordine_id"]] = riga["quante"]
        return conteggi

    def segna_inviato(self, ordine_id: int, quando: datetime) -> Ordine:

        self._conn.execute(
            "UPDATE ordine SET stato = ?, inviato_il = ? WHERE id = ?",
            (StatoOrdine.INVIATO.value, a_testo(quando), ordine_id),
        )
        return self.per_id(ordine_id)

    def segna_chiuso(self, ordine_id: int, quando: datetime, totale_cent: int) -> Ordine:

        self._conn.execute(
            "UPDATE ordine SET stato = ?, chiuso_il = ?, totale_cent = ? WHERE id = ?",
            (StatoOrdine.CHIUSO.value, a_testo(quando), totale_cent, ordine_id),
        )
        return self.per_id(ordine_id)

    def segna_annullato(self, ordine_id: int) -> Ordine:

        self._conn.execute(
            "UPDATE ordine SET stato = ? WHERE id = ?",
            (StatoOrdine.ANNULLATO.value, ordine_id),
        )
        return self.per_id(ordine_id)

    def piatti_usati(self, ordine_id: int) -> set[int]:

        righe: Iterable[sqlite3.Row] = self._conn.execute(
            "SELECT DISTINCT piatto_id FROM riga_ordine WHERE ordine_id = ?", (ordine_id,)
        )
        return {riga["piatto_id"] for riga in righe}
