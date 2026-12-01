
-- Convenzioni:
--   * tutte le quantita sono INTEGER nell'unita base dell'ingrediente (PZ, G, ML)
--   * tutti i prezzi sono INTEGER in centesimi di euro
--   * tutti i timestamp sono TEXT in ISO 8601 (datetime.isoformat())
--   * i booleani sono INTEGER 0/1 con CHECK esplicito

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- Versione dello schema: una sola riga, usata per le migrazioni future.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_version (
    versione   INTEGER NOT NULL,
    applicata  TEXT    NOT NULL
);

-- ---------------------------------------------------------------------------
-- Magazzino: anagrafica degli ingredienti.
-- giacenza NON ha un CHECK >= 0: per gli ingredienti STIMATO il valore negativo
-- e' ammesso (stima da correggere). Il divieto per gli ingredienti ESATTO e'
-- una regola di dominio, applicata nei services.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ingrediente (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    nome                  TEXT    NOT NULL UNIQUE,
    unita                 TEXT    NOT NULL CHECK (unita IN ('PZ', 'G', 'ML')),
    conteggio             TEXT    NOT NULL CHECK (conteggio IN ('ESATTO', 'STIMATO')),
    giacenza              INTEGER NOT NULL DEFAULT 0,
    soglia_minima         INTEGER NOT NULL DEFAULT 0 CHECK (soglia_minima >= 0),
    prezzo_acquisto_cent  INTEGER CHECK (prezzo_acquisto_cent IS NULL OR prezzo_acquisto_cent >= 0),
    attivo                INTEGER NOT NULL DEFAULT 1 CHECK (attivo IN (0, 1)),
    creato_il             TEXT    NOT NULL,
    CHECK (length(trim(nome)) > 0)
);

-- ---------------------------------------------------------------------------
-- Menu: anagrafica dei piatti.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS piatto (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         TEXT    NOT NULL UNIQUE,
    categoria    TEXT    NOT NULL DEFAULT '',
    prezzo_cent  INTEGER NOT NULL CHECK (prezzo_cent > 0),
    attivo       INTEGER NOT NULL DEFAULT 1 CHECK (attivo IN (0, 1)),
    del_giorno   INTEGER NOT NULL DEFAULT 0 CHECK (del_giorno IN (0, 1)),
    creato_il    TEXT    NOT NULL,
    CHECK (length(trim(nome)) > 0)
);

-- ---------------------------------------------------------------------------
-- Ricetta: composizione di un piatto in ingredienti.
-- Un piatto senza righe e' lecito e significa "non consuma magazzino".
-- ON DELETE RESTRICT sull'ingrediente: un ingrediente usato in una ricetta non
-- si cancella, si disattiva.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ricetta_riga (
    piatto_id       INTEGER NOT NULL REFERENCES piatto(id)      ON DELETE CASCADE,
    ingrediente_id  INTEGER NOT NULL REFERENCES ingrediente(id) ON DELETE RESTRICT,
    quantita        INTEGER NOT NULL CHECK (quantita > 0),
    PRIMARY KEY (piatto_id, ingrediente_id)
);

-- ---------------------------------------------------------------------------
-- Ordini.
-- totale_cent viene scritto solo alla chiusura: e' uno snapshot, non un campo
-- mantenuto aggiornato.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ordine (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tavolo       TEXT    NOT NULL,
    stato        TEXT    NOT NULL CHECK (stato IN ('APERTO', 'INVIATO', 'CHIUSO', 'ANNULLATO')),
    creato_il    TEXT    NOT NULL,
    inviato_il   TEXT,
    chiuso_il    TEXT,
    totale_cent  INTEGER CHECK (totale_cent IS NULL OR totale_cent >= 0),
    CHECK (length(trim(tavolo)) > 0),
    CHECK (stato <> 'APERTO'  OR (inviato_il IS NULL AND chiuso_il IS NULL)),
    CHECK (stato <> 'INVIATO' OR (inviato_il IS NOT NULL AND chiuso_il IS NULL)),
    CHECK (stato <> 'CHIUSO'  OR (inviato_il IS NOT NULL AND chiuso_il IS NOT NULL AND totale_cent IS NOT NULL))
);

-- ---------------------------------------------------------------------------
-- Righe d'ordine.
-- prezzo_unitario_cent e' una copia del prezzo del piatto al momento
-- dell'inserimento: variare il menu non riscrive gli ordini passati.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS riga_ordine (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    ordine_id             INTEGER NOT NULL REFERENCES ordine(id) ON DELETE CASCADE,
    piatto_id             INTEGER NOT NULL REFERENCES piatto(id) ON DELETE RESTRICT,
    quantita              INTEGER NOT NULL CHECK (quantita > 0),
    prezzo_unitario_cent  INTEGER NOT NULL CHECK (prezzo_unitario_cent > 0),
    note                  TEXT
);

-- ---------------------------------------------------------------------------
-- Registro dei movimenti di magazzino.
-- Ogni variazione di giacenza passa da qui: ingrediente.giacenza e' la somma
-- dei delta (invariante I1 in ARCHITECTURE.md).
-- I due CHECK finali impediscono al database di contenere un movimento non
-- giustificato o uno scarico non collegato a un ordine.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS movimento_magazzino (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    ingrediente_id       INTEGER NOT NULL REFERENCES ingrediente(id) ON DELETE RESTRICT,
    delta                INTEGER NOT NULL CHECK (delta <> 0),
    tipo                 TEXT    NOT NULL CHECK (tipo IN ('CARICO', 'SCARICO_ORDINE', 'STORNO_ORDINE', 'RETTIFICA', 'SCARTO')),
    ordine_id            INTEGER REFERENCES ordine(id) ON DELETE RESTRICT,
    motivo               TEXT,
    giacenza_risultante  INTEGER NOT NULL,
    creato_il            TEXT    NOT NULL,
    CHECK (tipo NOT IN ('RETTIFICA', 'SCARTO') OR (motivo IS NOT NULL AND length(trim(motivo)) > 0)),
    CHECK (tipo NOT IN ('SCARICO_ORDINE', 'STORNO_ORDINE') OR ordine_id IS NOT NULL)
);

-- ---------------------------------------------------------------------------
-- Indici: solo quelli che servono alle query previste.
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_movimento_ingrediente ON movimento_magazzino(ingrediente_id);
CREATE INDEX IF NOT EXISTS idx_movimento_ordine      ON movimento_magazzino(ordine_id);
CREATE INDEX IF NOT EXISTS idx_riga_ordine_ordine    ON riga_ordine(ordine_id);
CREATE INDEX IF NOT EXISTS idx_ricetta_ingrediente   ON ricetta_riga(ingrediente_id);
CREATE INDEX IF NOT EXISTS idx_ordine_stato          ON ordine(stato);
