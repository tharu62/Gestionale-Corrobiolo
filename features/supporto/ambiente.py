"""Costruzione e smontaggio dell'ambiente di uno scenario.

Un solo punto in cui si decide con quale database e con quali servizi gira
uno scenario. La composizione dei servizi non è duplicata qui: si riusa
``costruisci_servizi`` del punto di ingresso dell'applicazione, così gli
scenari esercitano lo stesso cablaggio che usa il programma vero.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

from gestionale.__main__ import Servizi, costruisci_servizi
from gestionale.persistence.db import connetti, inizializza_schema

from supporto.orologio import OrologioFisso

#: Variabile d'ambiente per far scrivere gli scenari su un file invece che
#: in memoria, utile solo per ispezionare il database dopo un fallimento:
#: ``GESTIONALE_BDD_DB=file behave``.
VARIABILE_DB = "GESTIONALE_BDD_DB"


def _percorso_database() -> tuple[str, Path | None]:
    """Decide dove vive il database dello scenario."""
    if os.environ.get(VARIABILE_DB, "").strip().lower() == "file":
        cartella = Path(tempfile.mkdtemp(prefix="gestionale-bdd-"))
        percorso = cartella / "scenario.db"
        return str(percorso), cartella
    return ":memory:", None


def nuovo_ambiente(
    orologio: OrologioFisso | None = None,
) -> tuple[sqlite3.Connection, Servizi, OrologioFisso, Path | None]:
    """Crea un database vuoto con schema applicato e i servizi sopra."""
    percorso, cartella_temporanea = _percorso_database()
    conn = connetti(percorso)
    inizializza_schema(conn)
    orologio = orologio or OrologioFisso()
    servizi = costruisci_servizi(conn, orologio)
    return conn, servizi, orologio, cartella_temporanea


def apri_ambiente(context) -> None:
    """Popola il ``context`` di behave con tutto ciò che serve a uno scenario.

    Attributi disponibili negli step dopo questa chiamata:

    ``context.conn``
        connessione SQLite dello scenario.
    ``context.servizi``
        contenitore con i tre servizi.
    ``context.magazzino``, ``context.menu``, ``context.ordini``
        scorciatoie sui singoli servizi.
    ``context.orologio``
        orologio deterministico (:class:`OrologioFisso`).
    ``context.ids_ingredienti``, ``context.ids_piatti``, ``context.ids_ordini``
        nome o etichetta usata nello scenario -> id nel database.
    ``context.risultato``
        valore restituito dall'ultima operazione eseguita con ``esegui``.
    ``context.errore``
        eccezione di dominio sollevata dall'ultima operazione, oppure ``None``.
    """
    conn, servizi, orologio, cartella = nuovo_ambiente()

    context.conn = conn
    context.servizi = servizi
    context.magazzino = servizi.magazzino
    context.menu = servizi.menu
    context.ordini = servizi.ordini
    context.orologio = orologio
    context._cartella_db = cartella

    context.ids_ingredienti = {}
    context.ids_piatti = {}
    context.ids_ordini = {}
    context.risultato = None
    context.errore = None


def chiudi_ambiente(context) -> None:
    """Chiude la connessione e rimuove l'eventuale file temporaneo."""
    conn = getattr(context, "conn", None)
    if conn is not None:
        conn.close()
        context.conn = None

    cartella = getattr(context, "_cartella_db", None)
    if cartella is not None:
        for file in cartella.glob("scenario.db*"):
            file.unlink(missing_ok=True)
        cartella.rmdir()
        context._cartella_db = None
