# Using the application

## Installation

The application requires Python 3.11 or later, with Tkinter available in the
interpreter. On Debian and Ubuntu, Tkinter ships in a separate system package
(`python3-tk`); on Windows and macOS it is included in the official Python
installers.

From the repository root:

    pip install -e .

This installs the package in editable mode and creates the `gestionale`
command.

## Starting the application

    gestionale

| Option | Effect |
|---|---|
| `--db PATH` | Use a specific database file. `:memory:` runs a volatile session that leaves nothing on disk. |
| `--seed-demo` | Populate demo ingredients, dishes and orders, but only if the database is empty. |
| `--version` | Print the version and exit. |

With no options, the database is `~/.gestionale/gestionale.db`, created on
first run. The `GESTIONALE_DB` environment variable overrides that default,
and `--db` overrides both.

The window opens on three tabs (**Magazzino**, **Menu** and **Ordini**) with
a status bar that always shows which database is in use, the version, and how
many ingredients have reached their minimum threshold.

## Magazzino: ingredients and stock

This tab is both the ingredient registry and the stock ledger. An ingredient
carries a name, a base unit (`PZ` for countable items, `G` for grams, `ML` for
millitres), a count type, the current stock, a minimum threshold, and an
optional purchase price.

**All quantities are expressed in the ingredient's base unit**, as integers.
There are no conversions: an ingredient measured in grams is always counted in
grams.

The count type is the most important field, and it cannot be changed casually:

- **Exact** (`ESATTO`): items with deterministic units, such as kegs,
  bottles or pre-portioned products. Stock can never go below zero, so an
  order that would require more than what is available is refused.
- **Estimated** (`STIMATO`): hand-portioned preparations and bulk goods,
  where the stock figure is a declared estimate rather than a measurement.
  Negative values are allowed, because the real quantity is only
  approximately known and the kitchen must not be blocked by an estimate.

Ingredients at or below their threshold are highlighted, and the **Solo sotto
soglia** filter narrows the table down to those. **Solo attivi** hides
ingredients that have been retired.

Stock is never edited silently: every change, so a delivery, a correction, or a
discarded item, is written to the movement ledger with its reason, so the
current figure can always be traced back to the operations that produced it.

## Menu: dishes and recipes

A dish has a name, a category, a price, and two flags: whether it is on the
menu at all, and whether it is today's special.

The recipe is the list of ingredients a single portion consumes, each with its
quantity in the ingredient's base unit. Recipe lines are what connect the menu
to the warehouse: from them the application computes, for every dish, how many
portions the current stock allows and which ingredients are missing. A dish
whose recipe cannot be satisfied is shown as unavailable, with the missing
ingredients listed, so the floor knows before a customer orders it.

A dish with no recipe is legitimate: is the case of a bottled drink, for 
example, and simply has no effect on stock.

## Ordini: taking and sending orders

**Nuovo ordine** opens an order for a table. **Piatti ordinabili** lists the
dishes that current stock allows, and **Aggiungi al conto** adds a line;
**Rimuovi riga** removes one. Each line stores the dish's price as it was when
the line was added, so changing a price on the menu never rewrites orders
already taken.

An order moves through four states:

- **APERTO**: being composed; lines can be added and removed.
- **INVIATO**: sent to the kitchen with **Invia in cucina**. This is the
  moment stock is deducted: not when a line is added, and not when the bill is
  settled.
- **CHIUSO**: the bill has been settled with **Chiudi conto**, and the total
  is frozen.
- **ANNULLATO**: cancelled with **Annulla ordine**. An order cancelled after
  being sent returns every deducted quantity to stock.

Sending an order is the operation that can fail, and it fails as a whole: if
any exact-count ingredient is insufficient, nothing is deducted, the order
stays open, and the shortages are shown with the quantity required and the
quantity available. If only estimated ingredients are involved, the order goes
through and the estimates concerned are reported, so the operator knows which
figures are now less reliable.
