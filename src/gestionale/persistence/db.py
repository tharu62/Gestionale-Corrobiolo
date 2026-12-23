"""
Database connection, schema creation, and transaction boundary.
"""


from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from importlib import resources
from pathlib import Path

VERSIONE_SCHEMA = 1

_PERCORSO_MEMORIA = ":memory:"


def connetti(percorso: str | Path) -> sqlite3.Connection:
    """
    Opens a database connection, applying the required pragmas.

    Args:
        percorso: path to the database file, or ``":memory:"``.

    Returns:
        The connection, in autocommit mode: transactions are opened
        explicitly with :func:`transazione`.
    """

    conn = sqlite3.connect(str(percorso), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(percorso) != _PERCORSO_MEMORIA:
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def inizializza_schema(conn: sqlite3.Connection) -> None:
    """
    Creates the schema if it does not exist. Safe to run more than once.

    Args:
        conn: connection to create the schema on.
    """

    ddl = resources.files("gestionale.persistence").joinpath("schema.sql").read_text(
        encoding="utf-8"
    )
    conn.executescript(ddl)
    presente = conn.execute(
        "SELECT 1 FROM schema_version WHERE versione = ?", (VERSIONE_SCHEMA,)
    ).fetchone()
    if presente is None:
        conn.execute(
            "INSERT INTO schema_version (versione, applicata) VALUES (?, ?)",
            (VERSIONE_SCHEMA, datetime.now().isoformat(timespec="seconds")),
        )


@contextmanager
def transazione(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """
    Runs the block inside a single transaction.

    Issues ``COMMIT`` on normal exit and ``ROLLBACK`` on any exception,
    re-raising it.

    Args:
        conn: connection to open the transaction on.

    Yields:
        The same connection, inside the transaction.
    """

    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def a_testo(momento: datetime) -> str:
    """
    Converts a timestamp into the form saved in the database.

    Args:
        momento: timestamp to convert.

    Returns:
        The ISO 8601 representation, to the second.
    """
    return momento.isoformat(timespec="seconds")


def da_testo(valore: str | None) -> datetime | None:
    """
    Converts a value read from the database into a timestamp.

    Args:
        valore: ISO 8601 text, or ``None``.

    Returns:
        The corresponding timestamp, or ``None`` if the value was null.
    """
    return datetime.fromisoformat(valore) if valore else None
