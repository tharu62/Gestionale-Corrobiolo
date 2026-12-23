"""Menu tab: dish records, availability, and the recipe editor."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from gestionale.domain.errors import GestionaleError
from gestionale.domain.models import Ingrediente, Piatto, PiattoDisponibilita
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.ui.formatting import (
    formatta_porzioni,
    formatta_prezzo,
    formatta_quantita,
    leggi_intero,
    leggi_prezzo,
)
from gestionale.ui.widgets import (
    Campo,
    Colonna,
    RigaTabella,
    Tabella,
    chiedi_campi,
    chiedi_conferma,
    mostra_errore,
    mostra_info,
)

COLONNE = (
    Colonna("nome", "Piatto", 220),
    Colonna("categoria", "Categoria", 120),
    Colonna("prezzo", "Prezzo", 100, "e"),
    Colonna("porzioni", "Porzioni", 90, "e"),
    Colonna("giorno", "Del giorno", 90, "center"),
    Colonna("stato", "Stato", 260),
)


class EditorRicetta(tk.Toplevel):
    """Modal window for composing a dish's recipe."""

    def __init__(
        self,
        master: tk.Misc,
        menu: MenuService,
        magazzino: MagazzinoService,
        piatto: Piatto,
    ) -> None:
        """
        Builds and shows the editor.

        Args:
            master: calling window.
            menu: service for the menu area.
            magazzino: service for the warehouse area, used to list ingredients.
            piatto: dish whose recipe is being edited.
        """
        super().__init__(master)
        self._menu = menu
        self._piatto = piatto
        self.salvato = False

        self.title(f"Ricetta di «{piatto.nome}»")
        self.transient(master.winfo_toplevel())
        self._righe: dict[int, int] = dict(menu.ricetta(piatto.id))
        tutti = magazzino.elenca()
        self._per_id: dict[int, Ingrediente] = {
            ingrediente.id: ingrediente for ingrediente in tutti
        }
        self._selezionabili = {
            f"{ingrediente.nome} ({ingrediente.unita.value})": ingrediente.id
            for ingrediente in tutti
            if ingrediente.attivo
        }

        contenitore = ttk.Frame(self, padding=12)
        contenitore.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        contenitore.columnconfigure(0, weight=1)
        contenitore.rowconfigure(0, weight=1)

        self._tabella = Tabella(
            contenitore,
            (
                Colonna("ingrediente", "Ingrediente", 240),
                Colonna("quantita", "Per porzione", 140, "e"),
                Colonna("stato", "Stato", 120),
            ),
            altezza=8,
        )
        self._tabella.grid(row=0, column=0, sticky="nsew")

        aggiunta = ttk.Frame(contenitore)
        aggiunta.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        aggiunta.columnconfigure(0, weight=1)
        self._scelta = tk.StringVar()
        ttk.Combobox(
            aggiunta,
            textvariable=self._scelta,
            values=sorted(self._selezionabili),
            state="readonly",
        ).grid(row=0, column=0, sticky="ew")
        self._quantita = tk.StringVar()
        ttk.Entry(aggiunta, textvariable=self._quantita, width=10).grid(
            row=0, column=1, padx=6
        )
        ttk.Button(aggiunta, text="Aggiungi", command=self._aggiungi).grid(row=0, column=2)
        ttk.Button(aggiunta, text="Rimuovi", command=self._rimuovi).grid(
            row=0, column=3, padx=(6, 0)
        )

        ttk.Label(
            contenitore,
            text="Le quantita sono espresse nell'unita base dell'ingrediente. "
            "Una ricetta vuota significa «non consuma magazzino».",
            wraplength=520,
            foreground="#555555",
        ).grid(row=2, column=0, sticky="w", pady=(8, 0))

        pulsanti = ttk.Frame(contenitore)
        pulsanti.grid(row=3, column=0, sticky="e", pady=(10, 0))
        ttk.Button(pulsanti, text="Annulla", command=self.destroy).grid(row=0, column=0, padx=4)
        ttk.Button(pulsanti, text="Salva ricetta", command=self._salva).grid(row=0, column=1)

        self.bind("<Escape>", lambda _evento: self.destroy())
        self._ridisegna()
        self.grab_set()
        self.wait_window(self)

    def _ridisegna(self) -> None:
        """Reloads the table of rows being composed."""

        righe = []
        for ingrediente_id, quantita in sorted(
            self._righe.items(), key=lambda voce: self._nome(voce[0]).casefold()
        ):
            ingrediente = self._per_id.get(ingrediente_id)
            righe.append(
                RigaTabella(
                    iid=str(ingrediente_id),
                    valori=(
                        self._nome(ingrediente_id),
                        formatta_quantita(quantita, ingrediente.unita)
                        if ingrediente is not None
                        else str(quantita),
                        "" if ingrediente is None or ingrediente.attivo else "disattivato",
                    ),
                    tags=() if ingrediente is None or ingrediente.attivo else ("spento",),
                )
            )
        self._tabella.popola(righe)

    def _nome(self, ingrediente_id: int) -> str:
        """Returns an ingredient's name, even if deactivated."""

        ingrediente = self._per_id.get(ingrediente_id)
        return ingrediente.nome if ingrediente is not None else str(ingrediente_id)

    def _aggiungi(self) -> None:
        """Adds or updates a row of the recipe being composed."""

        etichetta = self._scelta.get()
        if etichetta not in self._selezionabili:
            return
        try:
            quantita = leggi_intero(self._quantita.get(), "La quantita")
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        if quantita <= 0:
            mostra_errore(self, GestionaleError("La quantita deve essere maggiore di zero."))
            return
        self._righe[self._selezionabili[etichetta]] = quantita
        self._quantita.set("")
        self._ridisegna()

    def _rimuovi(self) -> None:
        """Removes the selected row from the recipe being composed."""

        ingrediente_id = self._tabella.selezione_id()
        if ingrediente_id is None:
            return
        self._righe.pop(ingrediente_id, None)
        self._ridisegna()

    def _salva(self) -> None:
        """Saves the recipe with a single call to the service."""

        try:
            self._menu.imposta_ricetta(self._piatto.id, dict(self._righe))
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self.salvato = True
        self.destroy()


class TabMenu(ttk.Frame):
    """UI for the menu area."""

    def __init__(
        self,
        master: tk.Misc,
        menu: MenuService,
        magazzino: MagazzinoService,
        al_cambio: Callable[[], None] | None = None,
    ) -> None:
        """
        Builds the tab.

        Args:
            master: container widget.
            menu: service for the menu area.
            magazzino: service for the warehouse area, used by the recipe editor.
            al_cambio: callback invoked after every successful operation.
        """
        super().__init__(master, padding=10)
        self._menu = menu
        self._magazzino = magazzino
        self._al_cambio = al_cambio
        self._per_id: dict[int, PiattoDisponibilita] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        barra = ttk.Frame(self)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._solo_attivi = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            barra, text="Solo piatti in menu", variable=self._solo_attivi, command=self.aggiorna
        ).grid(row=0, column=0, sticky="w")

        self._tabella = Tabella(self, COLONNE, al_doppio_click=lambda _iid: self._ricetta())
        self._tabella.grid(row=1, column=0, sticky="nsew")

        pulsanti = ttk.Frame(self)
        pulsanti.grid(row=2, column=0, sticky="w", pady=(10, 0))
        for indice, (testo, comando) in enumerate(
            (
                ("Nuovo", self._nuovo),
                ("Modifica", self._modifica),
                ("Ricetta…", self._ricetta),
                ("Piatto del giorno", self._del_giorno),
                ("Costo materia prima", self._costo),
                ("Disattiva", self._disattiva),
            )
        ):
            ttk.Button(pulsanti, text=testo, command=comando).grid(
                row=0, column=indice, padx=(0, 6)
            )

    def aggiorna(self) -> None:
        """Reloads the table with current availability."""

        elenco = self._menu.elenca_con_disponibilita(solo_attivi=self._solo_attivi.get())
        self._per_id = {voce.piatto.id: voce for voce in elenco}
        righe = []
        for voce in elenco:
            stato = []
            if not voce.piatto.attivo:
                stato.append("fuori menu")
            if not voce.disponibile:
                mancanti = ", ".join(voce.ingredienti_mancanti)
                stato.append(f"finito — manca: {mancanti}" if mancanti else "finito")
            tags: tuple[str, ...] = ()
            if not voce.piatto.attivo or not voce.disponibile:
                tags = ("spento",)
            righe.append(
                RigaTabella(
                    iid=str(voce.piatto.id),
                    valori=(
                        voce.piatto.nome,
                        voce.piatto.categoria,
                        formatta_prezzo(voce.piatto.prezzo_cent),
                        formatta_porzioni(voce.porzioni_disponibili),
                        "sì" if voce.piatto.del_giorno else "",
                        ", ".join(stato),
                    ),
                    tags=tags,
                )
            )
        self._tabella.popola(righe)

    def _selezionato(self) -> PiattoDisponibilita | None:
        """Returns the selected menu entry, if any."""

        piatto_id = self._tabella.selezione_id()
        if piatto_id is None:
            return None
        return self._per_id.get(piatto_id)

    def _notifica(self) -> None:
        """Reloads the tab and notifies the main window."""

        self.aggiorna()
        if self._al_cambio is not None:
            self._al_cambio()

    def _nuovo(self) -> None:
        """Creates a new dish."""

        valori = chiedi_campi(
            self,
            "Nuovo piatto",
            (
                Campo("nome", "Nome", obbligatorio=True),
                Campo("categoria", "Categoria"),
                Campo("prezzo", "Prezzo di vendita (euro)", tipo="prezzo", obbligatorio=True),
            ),
        )
        if valori is None:
            return
        try:
            self._menu.crea_piatto(
                nome=valori["nome"],
                categoria=valori["categoria"],
                prezzo_cent=leggi_prezzo(valori["prezzo"], "Il prezzo"),
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _modifica(self) -> None:
        """Edits the selected dish."""

        voce = self._selezionato()
        if voce is None:
            return
        piatto = voce.piatto
        valori = chiedi_campi(
            self,
            f"Modifica «{piatto.nome}»",
            (
                Campo("nome", "Nome", valore=piatto.nome, obbligatorio=True),
                Campo("categoria", "Categoria", valore=piatto.categoria),
                Campo(
                    "prezzo",
                    "Prezzo di vendita (euro)",
                    tipo="prezzo",
                    valore=f"{piatto.prezzo_cent // 100},{piatto.prezzo_cent % 100:02d}",
                    obbligatorio=True,
                ),
            ),
        )
        if valori is None:
            return
        try:
            self._menu.aggiorna_piatto(
                piatto.id,
                nome=valori["nome"],
                categoria=valori["categoria"],
                prezzo_cent=leggi_prezzo(valori["prezzo"], "Il prezzo"),
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _ricetta(self) -> None:
        """Opens the recipe editor for the selected dish."""

        voce = self._selezionato()
        if voce is None:
            return
        editor = EditorRicetta(self, self._menu, self._magazzino, voce.piatto)
        if editor.salvato:
            self._notifica()

    def _del_giorno(self) -> None:
        """Toggles the "dish of the day" flag."""

        voce = self._selezionato()
        if voce is None:
            return
        try:
            self._menu.imposta_del_giorno(voce.piatto.id, not voce.piatto.del_giorno)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _costo(self) -> None:
        """Shows the raw-ingredient cost of one serving."""

        voce = self._selezionato()
        if voce is None:
            return
        try:
            costo = self._menu.costo_materia_prima(voce.piatto.id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        if costo is None:
            mostra_info(
                self,
                "Costo non calcolabile",
                "Manca il prezzo d'acquisto di almeno un ingrediente della ricetta.",
            )
            return
        margine = voce.piatto.prezzo_cent - costo
        mostra_info(
            self,
            f"Costo di «{voce.piatto.nome}»",
            f"Materia prima: {formatta_prezzo(costo)}\n"
            f"Prezzo di vendita: {formatta_prezzo(voce.piatto.prezzo_cent)}\n"
            f"Differenza: {formatta_prezzo(margine)}",
        )

    def _disattiva(self) -> None:
        """Removes the selected dish from the menu, after confirmation."""

        voce = self._selezionato()
        if voce is None:
            return
        if not chiedi_conferma(
            self,
            "Togliere il piatto dal menu?",
            f"«{voce.piatto.nome}» non sara' piu' ordinabile.",
        ):
            return
        try:
            self._menu.disattiva_piatto(voce.piatto.id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()
