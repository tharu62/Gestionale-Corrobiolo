"""Main window: three-tab notebook and status bar."""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from types import TracebackType

from gestionale import __version__
from gestionale.domain.errors import GestionaleError
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService
from gestionale.ui.tab_magazzino import TabMagazzino
from gestionale.ui.tab_menu import TabMenu
from gestionale.ui.tab_ordini import TabOrdini
from gestionale.ui.widgets import mostra_errore

logger = logging.getLogger("gestionale")

TITOLO = "Gestionale Carrobiolo — postazione cassa"


class App(tk.Tk):

    def __init__(
        self,
        magazzino: MagazzinoService,
        menu: MenuService,
        ordini: OrdiniService,
        percorso_db: str,
    ) -> None:
        """
        Builds the window and its three tabs.

        Args:
            magazzino: service for the warehouse area.
            menu: service for the menu area.
            ordini: service for the orders area.
            percorso_db: path of the database in use, shown in the status bar.
        """
        super().__init__()
        self._magazzino = magazzino
        self._percorso_db = percorso_db

        self.title(TITOLO)
        self.geometry("1100x700")
        self.minsize(940, 580)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # Last-resort handler: an unexpected error must not close the window
        # or show a traceback to the operator.
        self.report_callback_exception = self._eccezione_non_prevista

        self._notebook = ttk.Notebook(self)
        self._notebook.grid(row=0, column=0, sticky="nsew")

        self.tab_magazzino = TabMagazzino(self._notebook, magazzino, al_cambio=self.aggiorna_tutto)
        self.tab_menu = TabMenu(self._notebook, menu, magazzino, al_cambio=self.aggiorna_tutto)
        self.tab_ordini = TabOrdini(self._notebook, ordini, menu, al_cambio=self.aggiorna_tutto)
        self._notebook.add(self.tab_magazzino, text="Magazzino")
        self._notebook.add(self.tab_menu, text="Menu")
        self._notebook.add(self.tab_ordini, text="Ordini")

        self._stato = ttk.Label(self, text="", anchor="w", padding=(8, 4))
        self._stato.grid(row=1, column=0, sticky="ew")

        self._notebook.bind("<<NotebookTabChanged>>", lambda _evento: self.aggiorna_tutto())
        self.aggiorna_tutto()

    def aggiorna_tutto(self) -> None:
        """Reloads the three tabs and the status bar."""

        self.tab_magazzino.aggiorna()
        self.tab_menu.aggiorna()
        self.tab_ordini.aggiorna()
        self._aggiorna_barra_stato()

    def _aggiorna_barra_stato(self) -> None:
        """Updates the database path, version, and number of warnings."""

        try:
            sotto_soglia = len(self._magazzino.ingredienti_sotto_soglia())
        except GestionaleError:
            sotto_soglia = 0
        avviso = (
            "nessun ingrediente sotto soglia"
            if sotto_soglia == 0
            else f"ingredienti sotto soglia: {sotto_soglia}"
        )
        self._stato.configure(
            text=f"Database: {self._percorso_db}  ·  versione {__version__}  ·  {avviso}"
        )

    def _eccezione_non_prevista(
        self,
        tipo: type[BaseException],
        valore: BaseException,
        traccia: TracebackType | None,
    ) -> None:
        """
        Handles an exception that escaped a Tkinter callback.

        Args:
            tipo: exception class.
            valore: exception instance.
            traccia: associated traceback.
        """
        if isinstance(valore, GestionaleError):
            mostra_errore(self, valore)
            return
        logger.error("Errore non previsto", exc_info=(tipo, valore, traccia))
        messagebox.showerror(
            "Errore non previsto",
            "Si e' verificato un errore non previsto. L'operazione non e' stata "
            "completata; i dati sul database non sono stati modificati.",
            parent=self,
        )
