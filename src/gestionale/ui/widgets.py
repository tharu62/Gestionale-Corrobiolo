"""
Reusable UI building blocks: tables, dialogs, messages.

None of these widgets know about the domain: they receive text and display
it, or collect text and return it. Any validation they do is format-only.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from tkinter import messagebox, ttk

from gestionale.domain.errors import ValidazioneError
from gestionale.ui.formatting import leggi_intero, leggi_prezzo

COLORE_ALLERTA = "#ffe2e2"
COLORE_SPENTO = "#8a8a8a"
COLORE_ERRORE = "#b00020"


@dataclass(frozen=True)
class Colonna:
    """Description of a :class:`Tabella` column."""

    chiave: str
    intestazione: str
    larghezza: int = 120
    allineamento: str = "w"


@dataclass(frozen=True)
class RigaTabella:
    """Row to display in a :class:`Tabella`."""

    iid: str
    valori: tuple[str, ...]
    tags: tuple[str, ...] = field(default=())


class Tabella(ttk.Frame):

    def __init__(
        self,
        master: tk.Misc,
        colonne: Sequence[Colonna],
        altezza: int = 14,
        al_doppio_click: Callable[[str], None] | None = None,
    ) -> None:
        """
        Builds the table.

        Args:
            master: container widget.
            colonne: columns to display, in order.
            altezza: number of visible rows.
            al_doppio_click: callback invoked with the row identifier on
                double-click.
        """
        super().__init__(master)
        self._colonne = tuple(colonne)
        chiavi = [colonna.chiave for colonna in self._colonne]
        self.albero = ttk.Treeview(
            self, columns=chiavi, show="headings", height=altezza, selectmode="browse"
        )
        for colonna in self._colonne:
            self.albero.heading(colonna.chiave, text=colonna.intestazione)
            self.albero.column(
                colonna.chiave, width=colonna.larghezza, anchor=colonna.allineamento
            )
        barra = ttk.Scrollbar(self, orient="vertical", command=self.albero.yview)
        self.albero.configure(yscrollcommand=barra.set)
        self.albero.grid(row=0, column=0, sticky="nsew")
        barra.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.albero.tag_configure("allerta", background=COLORE_ALLERTA)
        self.albero.tag_configure("spento", foreground=COLORE_SPENTO)

        if al_doppio_click is not None:
            self.albero.bind(
                "<Double-1>",
                lambda _evento: self._inoltra_doppio_click(al_doppio_click),
            )

    def _inoltra_doppio_click(self, callback: Callable[[str], None]) -> None:
        """Invokes the double-click callback if a row is selected."""

        iid = self.selezione()
        if iid is not None:
            callback(iid)

    def popola(self, righe: Sequence[RigaTabella]) -> None:
        """
        Replaces the table's content.

        Args:
            righe: rows to display; the previous selection is restored if
                that row is still present.
        """
        selezionata = self.selezione()
        self.albero.delete(*self.albero.get_children())
        for riga in righe:
            self.albero.insert("", "end", iid=riga.iid, values=riga.valori, tags=riga.tags)
        if selezionata is not None and self.albero.exists(selezionata):
            self.albero.selection_set(selezionata)

    def selezione(self) -> str | None:
        """
        Returns the identifier of the selected row.

        Returns:
            The identifier, or ``None`` if nothing is selected.
        """
        selezione = self.albero.selection()
        return selezione[0] if selezione else None

    def selezione_id(self) -> int | None:
        """
        Returns the selection parsed as a numeric id.

        Returns:
            The id, or ``None`` if nothing is selected.
        """
        iid = self.selezione()
        return int(iid) if iid is not None else None


@dataclass(frozen=True)
class Campo:
    """
    Field of a :class:`DialogoCampi`.

    The type only determines format validation: ``testo`` checks nothing,
    ``intero`` accepts an integer (including negative), ``prezzo`` accepts an
    amount in euros and converts it to cents, ``scelta`` offers a closed list
    of options.
    """
    chiave: str
    etichetta: str
    tipo: str = "testo"
    valore: str = ""
    opzioni: tuple[str, ...] = field(default=())
    obbligatorio: bool = False


class DialogoCampi(tk.Toplevel):
    """Modal dialog with a list of fields and confirm/cancel buttons."""

    def __init__(self, master: tk.Misc, titolo: str, campi: Sequence[Campo]) -> None:
        """
        Builds and shows the dialog, blocking until the response arrives.

        Args:
            master: calling window.
            titolo: dialog title.
            campi: fields to collect.
        """
        super().__init__(master)
        self.title(titolo)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self._campi = tuple(campi)
        self._variabili: dict[str, tk.StringVar] = {}
        self.risultato: dict[str, str] | None = None

        contenitore = ttk.Frame(self, padding=12)
        contenitore.grid(row=0, column=0, sticky="nsew")

        primo: tk.Widget | None = None
        for indice, campo in enumerate(self._campi):
            etichetta = campo.etichetta + (" *" if campo.obbligatorio else "")
            ttk.Label(contenitore, text=etichetta).grid(
                row=indice, column=0, sticky="w", pady=3, padx=(0, 8)
            )
            variabile = tk.StringVar(value=campo.valore)
            self._variabili[campo.chiave] = variabile
            if campo.tipo == "scelta":
                widget: tk.Widget = ttk.Combobox(
                    contenitore,
                    textvariable=variabile,
                    values=list(campo.opzioni),
                    state="readonly",
                    width=28,
                )
            else:
                widget = ttk.Entry(contenitore, textvariable=variabile, width=30)
            widget.grid(row=indice, column=1, sticky="ew", pady=3)
            if primo is None:
                primo = widget

        self._errore = ttk.Label(contenitore, text="", foreground=COLORE_ERRORE, wraplength=320)
        self._errore.grid(row=len(self._campi), column=0, columnspan=2, sticky="w", pady=(8, 0))

        pulsanti = ttk.Frame(contenitore)
        pulsanti.grid(row=len(self._campi) + 1, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(pulsanti, text="Annulla", command=self._annulla).grid(row=0, column=0, padx=4)
        ttk.Button(pulsanti, text="Conferma", command=self._conferma).grid(row=0, column=1)

        self.bind("<Return>", lambda _evento: self._conferma())
        self.bind("<Escape>", lambda _evento: self._annulla())
        self.protocol("WM_DELETE_WINDOW", self._annulla)

        if primo is not None:
            primo.focus_set()
        self.grab_set()
        self.wait_window(self)

    def _conferma(self) -> None:
        """Validates the fields' format and closes the dialog if all checks pass."""

        valori: dict[str, str] = {}
        for campo in self._campi:
            testo = self._variabili[campo.chiave].get().strip()
            if campo.obbligatorio and not testo:
                self._errore.configure(text=f"{campo.etichetta} e' obbligatorio.")
                return
            if testo:
                try:
                    if campo.tipo == "intero":
                        leggi_intero(testo, campo.etichetta)
                    elif campo.tipo == "prezzo":
                        leggi_prezzo(testo, campo.etichetta)
                except ValidazioneError as errore:
                    self._errore.configure(text=str(errore))
                    return
            valori[campo.chiave] = testo
        self.risultato = valori
        self.destroy()

    def _annulla(self) -> None:
        """Closes the dialog without returning any values."""

        self.risultato = None
        self.destroy()


def chiedi_campi(
    master: tk.Misc, titolo: str, campi: Sequence[Campo]
) -> dict[str, str] | None:
    """
    Shows a modal dialog and returns the entered values.

    Args:
        master: calling window.
        titolo: dialog title.
        campi: fields to collect.

    Returns:
        The values keyed by field, or ``None`` if the operator cancelled.
    """
    return DialogoCampi(master, titolo, campi).risultato


def chiedi_conferma(master: tk.Misc, titolo: str, messaggio: str) -> bool:
    """
    Asks for explicit confirmation.

    Args:
        master: calling window.
        titolo: title of the request.
        messaggio: text of the request.

    Returns:
        ``True`` if the operator confirmed.
    """
    return bool(messagebox.askyesno(titolo, messaggio, parent=master))


def mostra_errore(master: tk.Misc, errore: Exception) -> None:
    """
    Shows an expected error, without technical details.

    Args:
        master: calling window.
        errore: error to display.
    """
    messagebox.showerror("Operazione non eseguita", str(errore), parent=master)


def mostra_info(master: tk.Misc, titolo: str, messaggio: str) -> None:
    """
    Shows an informational message.

    Args:
        master: calling window.
        titolo: message title.
        messaggio: message text.
    """
    messagebox.showinfo(titolo, messaggio, parent=master)


class FinestraTabella(tk.Toplevel):
    """Read-only window showing a table and a close button."""

    def __init__(
        self,
        master: tk.Misc,
        titolo: str,
        colonne: Sequence[Colonna],
        righe: Sequence[RigaTabella],
        nota: str = "",
    ) -> None:
        """
        Builds and shows the window modally.

        Args:
            master: calling window.
            titolo: window title.
            colonne: table columns.
            righe: rows to display.
            nota: optional text shown below the table.
        """
        super().__init__(master)
        self.title(titolo)
        self.transient(master.winfo_toplevel())
        contenitore = ttk.Frame(self, padding=10)
        contenitore.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        contenitore.columnconfigure(0, weight=1)
        contenitore.rowconfigure(0, weight=1)

        tabella = Tabella(contenitore, colonne, altezza=14)
        tabella.grid(row=0, column=0, sticky="nsew")
        tabella.popola(righe)

        riga_successiva = 1
        if nota:
            ttk.Label(contenitore, text=nota, wraplength=520).grid(
                row=1, column=0, sticky="w", pady=(8, 0)
            )
            riga_successiva = 2
        ttk.Button(contenitore, text="Chiudi", command=self.destroy).grid(
            row=riga_successiva, column=0, sticky="e", pady=(10, 0)
        )
        self.bind("<Escape>", lambda _evento: self.destroy())
        self.grab_set()
        self.wait_window(self)
