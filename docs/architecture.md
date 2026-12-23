# Architecture and design decisions

## Four layers, one direction

The `gestionale` package is divided into four layers, and dependencies only
ever point downwards:

| Layer | Contents | Knows about |
|---|---|---|
| `ui` | window, three tabs, reusable widgets | the services |
| `services` | the use cases: one service per functional area | domain and persistence |
| `persistence` | connection, transactions, repositories | the domain |
| `domain` | entities, closed value sets, pure rules | nothing |

The rule that matters is the last row: the domain layer imports neither the
database nor Tkinter. Validation, the order state machine and the
availability calculations are plain functions over plain data, which is why
most of the test suite runs without a display and without a database, and
why an architectural test enforces the direction of these imports.

## Integers everywhere

Money is stored and computed as integer cents, and quantities as integers in
the ingredient's base unit. No floating-point number appears anywhere in the
domain. A till that adds up a bill must not inherit the rounding behaviour of
binary floating point, and a stock figure that is conceptually a count should
not be representable as 0.30000000000000004.

## Exact and estimated stock

The single most characteristic decision of this domain is that stock counts
come in two kinds. Items with deterministic units are counted exactly and can
never go negative, so an order requiring more than what exists is refused.
Hand-portioned preparations are tracked as declared estimates, may go
negative, and never block an order.

This came out of the requirements elicitation: a real kitchen knows exactly
how many bottles are in the cellar and only approximately how much sauce is
in the pot, and software that pretends otherwise either blocks service or
lies about its figures. Collapsing the two into one behaviour would have made
the domain trivial and wrong.

## Stock is deducted when the order is sent

Of the three plausible moments, so adding a line, sending the order and settling
the bill, only sending corresponds to something physically happening: the
kitchen starts cooking and the ingredients leave the shelf. Deducting earlier
would reserve goods for an order still being composed; deducting later would
leave the warehouse wrong for the whole service.

Sending is atomic: either every ingredient is deducted and the order moves to
`INVIATO`, or nothing changes and the shortages are reported. The same holds
for every failing operation in the application: a rejected operation leaves
the database exactly as it was.

## The movement ledger is append-only

Stock is not a field that gets overwritten; it is the result of a sequence of
movements, each with a reason code: delivery, order deduction, order
reversal, correction, waste. Mistakes are fixed by appending a corrective
movement, never by editing or deleting an existing one. The current figure is
therefore always explainable, which is wat a warehouse argument actually
needs.

## Entities are immutable

Every entity is a frozen dataclass: it represents a fact read from the
database or just written to it, not an object to be mutated in place. State
changes go through a service, which writes to the database and returns the
new fact. This removes a whole class of bugs where a screen shows an object
modified in memory but never persisted.

## Deliberately out of scope

One workstation, one user, no authentication, no roles, no network, no
suppliers, no table reservations, no printed receipts. The requirements
document contains far more than this; the subset was frozen on purpose, and
the application does not contain defensive code for cases the scope excludes.

## What this means for the pipeline

Because the application has no runtime dependencies outside the standard
library, every CI job can reinstall what it needs in seconds. Because the
domain and service layers are independent of Tkinter, the test suite runs
headless in a container built without Tk, and only the few tests that build a
window are marked `gui` and excluded from the pipeline.