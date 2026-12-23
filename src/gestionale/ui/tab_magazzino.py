"""Warehouse tab: ingredient records, stock-ins, adjustments, write-offs, history."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from gestionale.domain.errors import GestionaleError
from gestionale.domain.models import Ingrediente, TipoConteggio, Unita
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.ui.formatting import (
    SUFFISSO_STIMA,
    formatta_data,
    formatta_prezzo,
    formatta_quantita,
    leggi_intero,
    leggi_prezzo,
)
from gestionale.ui.widgets import (
    Campo,
    Colonna,
    FinestraTabella,
    RigaTabella,
    Tabella,
    chiedi_campi,
    chiedi_conferma,
    mostra_errore,
    mostra_info,
)

COLONNE = (
    Colonna("nome", "Ingrediente", 220),
    Colonna("unita", "Unita", 70, "center"),
    Colonna("conteggio", "Conteggio", 100, "center"),
    Colonna("giacenza", "Giacenza", 120, "e"),
    Colonna("soglia", "Soglia", 100, "e"),
    Colonna("prezzo", "Acquisto", 110, "e"),
    Colonna("stato", "Stato", 140),
)

LEGENDA = (
    f"Le giacenze marcate con «{SUFFISSO_STIMA.strip()}» sono stime dichiarate "
    "(ingredienti porzionati a mano), non misurazioni."
)


class TabMagazzino(ttk.Frame):
    """UI for the warehouse area."""

    def __init__(
        self,
        master: tk.Misc,
        magazzino: MagazzinoService,
        al_cambio: Callable[[], None] | None = None,
    ) -> None:
        """
        Builds the tab.

        Args:
            master: container widget.
            magazzino: service for the warehouse area.
            al_cambio: callback invoked after every successful operation,
                used by the main window to refresh the other tabs.
        """
        super().__init__(master, padding=10)
        self._magazzino = magazzino
        self._al_cambio = al_cambio
        self._per_id: dict[int, Ingrediente] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        barra = ttk.Frame(self)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._solo_sotto_soglia = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            barra,
            text="Solo sotto soglia",
            variable=self._solo_sotto_soglia,
            command=self.aggiorna,
        ).grid(row=0, column=0, sticky="w")
        self._solo_attivi = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            barra,
            text="Solo attivi",
            variable=self._solo_attivi,
            command=self.aggiorna,
        ).grid(row=0, column=1, sticky="w", padx=(12, 0))

        self._tabella = Tabella(self, COLONNE, al_doppio_click=lambda _iid: self._modifica())
        self._tabella.grid(row=1, column=0, sticky="nsew")

        ttk.Label(self, text=LEGENDA, wraplength=900, foreground="#555555").grid(
            row=2, column=0, sticky="w", pady=(6, 0)
        )

        pulsanti = ttk.Frame(self)
        pulsanti.grid(row=3, column=0, sticky="w", pady=(10, 0))
        for indice, (testo, comando) in enumerate(
            (
                ("Nuovo", self._nuovo),
                ("Modifica", self._modifica),
                ("Carico", self._carico),
                ("Rettifica", self._rettifica),
                ("Scarto", self._scarto),
                ("Storico", self._storico),
                ("Disattiva", self._disattiva),
            )
        ):
            ttk.Button(pulsanti, text=testo, command=comando).grid(
                row=0, column=indice, padx=(0, 6)
            )

    def aggiorna(self) -> None:
        """Reloads the table from current data."""

        ingredienti = self._magazzino.elenca(
            solo_sotto_soglia=self._solo_sotto_soglia.get(),
            solo_attivi=self._solo_attivi.get(),
        )
        self._per_id = {ingrediente.id: ingrediente for ingrediente in ingredienti}
        righe = []
        for ingrediente in ingredienti:
            stato = []
            if ingrediente.sotto_soglia:
                stato.append("sotto soglia")
            if not ingrediente.attivo:
                stato.append("disattivato")
            tags: tuple[str, ...] = ()
            if not ingrediente.attivo:
                tags = ("spento",)
            elif ingrediente.sotto_soglia:
                tags = ("allerta",)
            righe.append(
                RigaTabella(
                    iid=str(ingrediente.id),
                    valori=(
                        ingrediente.nome,
                        ingrediente.unita.value,
                        "esatto" if ingrediente.conteggio is TipoConteggio.ESATTO else "stimato",
                        formatta_quantita(
                            ingrediente.giacenza, ingrediente.unita, ingrediente.e_stima
                        ),
                        formatta_quantita(ingrediente.soglia_minima, ingrediente.unita)
                        if ingrediente.soglia_minima
                        else "—",
                        formatta_prezzo(ingrediente.prezzo_acquisto_cent)
                        if ingrediente.prezzo_acquisto_cent is not None
                        else "—",
                        ", ".join(stato),
                    ),
                    tags=tags,
                )
            )
        self._tabella.popola(righe)

    def _selezionato(self) -> Ingrediente | None:
        """Returns the selected ingredient, if any."""

        ingrediente_id = self._tabella.selezione_id()
        if ingrediente_id is None:
            return None
        return self._per_id.get(ingrediente_id)

    def _notifica(self) -> None:
        """Reloads the tab and notifies the main window."""

        self.aggiorna()
        if self._al_cambio is not None:
            self._al_cambio()

    def _nuovo(self) -> None:
        """Collects the data and creates a new ingredient."""

        valori = chiedi_campi(
            self,
            "Nuovo ingrediente",
            (
                Campo("nome", "Nome", obbligatorio=True),
                Campo(
                    "unita",
                    "Unita base",
                    tipo="scelta",
                    valore=Unita.G.value,
                    opzioni=tuple(unita.value for unita in Unita),
                ),
                Campo(
                    "conteggio",
                    "Conteggio",
                    tipo="scelta",
                    valore=TipoConteggio.ESATTO.value,
                    opzioni=tuple(tipo.value for tipo in TipoConteggio),
                ),
                Campo("giacenza", "Giacenza iniziale", tipo="intero", valore="0"),
                Campo("soglia", "Soglia minima", tipo="intero", valore="0"),
                Campo("prezzo", "Prezzo d'acquisto per unita (euro)", tipo="prezzo"),
            ),
        )
        if valori is None:
            return
        try:
            self._magazzino.crea_ingrediente(
                nome=valori["nome"],
                unita=Unita(valori["unita"]),
                conteggio=TipoConteggio(valori["conteggio"]),
                giacenza_iniziale=leggi_intero(valori["giacenza"] or "0", "La giacenza iniziale"),
                soglia_minima=leggi_intero(valori["soglia"] or "0", "La soglia minima"),
                prezzo_acquisto_cent=(
                    leggi_prezzo(valori["prezzo"], "Il prezzo d'acquisto")
                    if valori["prezzo"]
                    else None
                ),
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _modifica(self) -> None:
        """Edits the selected ingredient."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        valori = chiedi_campi(
            self,
            f"Modifica «{ingrediente.nome}»",
            (
                Campo("nome", "Nome", valore=ingrediente.nome, obbligatorio=True),
                Campo(
                    "unita",
                    "Unita base",
                    tipo="scelta",
                    valore=ingrediente.unita.value,
                    opzioni=tuple(unita.value for unita in Unita),
                ),
                Campo(
                    "conteggio",
                    "Conteggio",
                    tipo="scelta",
                    valore=ingrediente.conteggio.value,
                    opzioni=tuple(tipo.value for tipo in TipoConteggio),
                ),
                Campo(
                    "soglia",
                    "Soglia minima",
                    tipo="intero",
                    valore=str(ingrediente.soglia_minima),
                ),
                Campo(
                    "prezzo",
                    "Prezzo d'acquisto per unita (euro)",
                    tipo="prezzo",
                    valore=(
                        f"{ingrediente.prezzo_acquisto_cent // 100},"
                        f"{ingrediente.prezzo_acquisto_cent % 100:02d}"
                        if ingrediente.prezzo_acquisto_cent is not None
                        else ""
                    ),
                ),
            ),
        )
        if valori is None:
            return
        try:
            self._magazzino.aggiorna_ingrediente(
                ingrediente.id,
                nome=valori["nome"],
                unita=Unita(valori["unita"]),
                conteggio=TipoConteggio(valori["conteggio"]),
                soglia_minima=leggi_intero(valori["soglia"] or "0", "La soglia minima"),
                prezzo_acquisto_cent=(
                    leggi_prezzo(valori["prezzo"], "Il prezzo d'acquisto")
                    if valori["prezzo"]
                    else None
                ),
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _carico(self) -> None:
        """Records a stock-in for the selected ingredient."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        valori = chiedi_campi(
            self,
            f"Carico di «{ingrediente.nome}» ({ingrediente.unita.value})",
            (
                Campo("quantita", "Quantita caricata", tipo="intero", obbligatorio=True),
                Campo("motivo", "Motivo o fornitore"),
            ),
        )
        if valori is None:
            return
        try:
            self._magazzino.carico(
                ingrediente.id,
                leggi_intero(valori["quantita"], "La quantita"),
                valori["motivo"] or None,
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _rettifica(self) -> None:
        """Aligns the stock level with the counted value."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        valori = chiedi_campi(
            self,
            f"Rettifica di «{ingrediente.nome}» ({ingrediente.unita.value})",
            (
                Campo(
                    "giacenza",
                    "Giacenza contata",
                    tipo="intero",
                    valore=str(ingrediente.giacenza),
                    obbligatorio=True,
                ),
                Campo("motivo", "Motivo", obbligatorio=True),
            ),
        )
        if valori is None:
            return
        try:
            self._magazzino.rettifica(
                ingrediente.id,
                leggi_intero(valori["giacenza"], "La giacenza contata"),
                valori["motivo"],
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _scarto(self) -> None:
        """Records a write-off for the selected ingredient."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        valori = chiedi_campi(
            self,
            f"Scarto di «{ingrediente.nome}» ({ingrediente.unita.value})",
            (
                Campo("quantita", "Quantita scartata", tipo="intero", obbligatorio=True),
                Campo("motivo", "Motivo", obbligatorio=True),
            ),
        )
        if valori is None:
            return
        try:
            self._magazzino.scarto(
                ingrediente.id,
                leggi_intero(valori["quantita"], "La quantita"),
                valori["motivo"],
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica()

    def _storico(self) -> None:
        """Shows the movement history of the selected ingredient."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        try:
            movimenti = self._magazzino.storico(ingrediente.id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        righe = [
            RigaTabella(
                iid=str(movimento.id),
                valori=(
                    formatta_data(movimento.creato_il),
                    movimento.tipo.value.replace("_", " ").lower(),
                    ("+" if movimento.delta > 0 else "")
                    + formatta_quantita(movimento.delta, ingrediente.unita),
                    formatta_quantita(movimento.giacenza_risultante, ingrediente.unita),
                    str(movimento.ordine_id) if movimento.ordine_id is not None else "",
                    movimento.motivo or "",
                ),
            )
            for movimento in movimenti
        ]
        FinestraTabella(
            self,
            f"Movimenti di «{ingrediente.nome}»",
            (
                Colonna("data", "Data", 130),
                Colonna("tipo", "Tipo", 130),
                Colonna("delta", "Variazione", 110, "e"),
                Colonna("risultante", "Giacenza", 110, "e"),
                Colonna("ordine", "Ordine", 70, "center"),
                Colonna("motivo", "Motivo", 260),
            ),
            righe,
            nota="Il registro non si modifica: le correzioni aggiungono movimenti.",
        )

    def _disattiva(self) -> None:
        """Deactivates the selected ingredient, after confirmation."""

        ingrediente = self._selezionato()
        if ingrediente is None:
            return
        if not chiedi_conferma(
            self,
            "Disattivare l'ingrediente?",
            f"«{ingrediente.nome}» non sara' piu' selezionabile per ricette e carichi.\n"
            "Movimenti e ricette storiche restano consultabili.",
        ):
            return
        try:
            coinvolti = self._magazzino.disattiva_ingrediente(ingrediente.id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        if coinvolti:
            nomi = ", ".join(piatto.nome for piatto in coinvolti)
            mostra_info(
                self,
                "Ingrediente disattivato",
                f"Questi piatti risultano ora non producibili: {nomi}.",
            )
        self._notifica()
