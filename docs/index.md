# Gestionale Carrobiolo

API documentation for the management system used at the checkout station of
a restaurant. The application covers three areas: ingredient
warehouse, menu with dish recipes, and orders with automatic deduction of
ingredients when an order is sent.

Tkinter interface, SQLite storage, no external runtime dependencies. It runs
on a single station: one user, no network, no authentication.

## Code structure

The `gestionale` package is split into four layers, and the pages of this
documentation follow the same division:

- **Domain**: entities, validation rules and the order state machine. Pure
  Python: it touches neither the database nor the interface.
- **Use cases**: the three services that orchestrate complete operations,
  plus the generation of demo data.
- **Persistence**: SQLite connection and transactions, along with the
  repositories, which expose one function per operation.
- **Interface**: main window, the three tabs and the reusable widgets.

## Running the application

    pip install -e .
    gestionale --seed-demo

The `--seed-demo` option fills the database with sample ingredients and dishes.

## How to read these pages

The API pages are generated from the docstrings in the source files on every
pipeline run, so they always reflect the code on the main branch.