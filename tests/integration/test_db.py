"""Test di connessione, schema e transazioni."""

from __future__ import annotations

import sqlite3

import pytest

from gestionale.persistence.db import connetti, inizializza_schema, transazione


def test_lo_schema_e_idempotente(conn: sqlite3.Connection) -> None:
    inizializza_schema(conn)
    inizializza_schema(conn)
    righe = conn.execute("SELECT COUNT(*) AS quante FROM schema_version").fetchone()
    assert righe["quante"] == 1


def test_le_chiavi_esterne_sono_attive(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO ricetta_riga (piatto_id, ingrediente_id, quantita) VALUES (1, 1, 1)"
        )


def test_il_rollback_annulla_tutto_il_blocco(conn: sqlite3.Connection) -> None:
    with pytest.raises(RuntimeError):
        with transazione(conn):
            conn.execute(
                "INSERT INTO piatto (nome, categoria, prezzo_cent, attivo, del_giorno, creato_il) "
                "VALUES ('Prova', '', 100, 1, 0, '2026-01-01T00:00:00')"
            )
            raise RuntimeError("errore simulato")
    quante = conn.execute("SELECT COUNT(*) AS quante FROM piatto").fetchone()["quante"]
    assert quante == 0


def test_il_commit_rende_persistente_il_blocco(conn: sqlite3.Connection) -> None:
    with transazione(conn):
        conn.execute(
            "INSERT INTO piatto (nome, categoria, prezzo_cent, attivo, del_giorno, creato_il) "
            "VALUES ('Prova', '', 100, 1, 0, '2026-01-01T00:00:00')"
        )
    quante = conn.execute("SELECT COUNT(*) AS quante FROM piatto").fetchone()["quante"]
    assert quante == 1


def test_un_database_su_file_funziona(tmp_path) -> None:
    percorso = tmp_path / "prova.db"
    connessione = connetti(percorso)
    inizializza_schema(connessione)
    assert percorso.exists()
    connessione.close()


def test_i_vincoli_del_registro_bloccano_una_rettifica_senza_motivo(
    conn: sqlite3.Connection,
) -> None:
    conn.execute(
        "INSERT INTO ingrediente (nome, unita, conteggio, giacenza, soglia_minima, attivo, creato_il) "
        "VALUES ('Farina', 'G', 'ESATTO', 100, 0, 1, '2026-01-01T00:00:00')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO movimento_magazzino "
            "(ingrediente_id, delta, tipo, giacenza_risultante, creato_il) "
            "VALUES (1, -10, 'RETTIFICA', 90, '2026-01-01T00:00:00')"
        )


def test_i_vincoli_del_registro_bloccano_uno_scarico_senza_ordine(
    conn: sqlite3.Connection,
) -> None:
    conn.execute(
        "INSERT INTO ingrediente (nome, unita, conteggio, giacenza, soglia_minima, attivo, creato_il) "
        "VALUES ('Farina', 'G', 'ESATTO', 100, 0, 1, '2026-01-01T00:00:00')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO movimento_magazzino "
            "(ingrediente_id, delta, tipo, giacenza_risultante, creato_il) "
            "VALUES (1, -10, 'SCARICO_ORDINE', 90, '2026-01-01T00:00:00')"
        )
