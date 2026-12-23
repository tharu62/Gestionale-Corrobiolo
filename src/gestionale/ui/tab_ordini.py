"""Orders tab: tickets, sending to the kitchen with stock draw-down, closing, and cancellation."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from gestionale.domain.errors import GestionaleError, MagazzinoInsufficienteError
from gestionale.domain.models import (
    OrdineDettaglio,
    PiattoDisponibilita,
    RiepilogoOrdine,
    StatoOrdine,
)
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService
from gestionale.ui.formatting import (
    formatta_data,
    formatta_porzioni,
    formatta_prezzo,
    leggi_intero,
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

FILTRI: dict[str, tuple[StatoOrdine, ...] | None] = {
    "Aperti e inviati": (StatoOrdine.APERTO, StatoOrdine.INVIATO),
    "Aperti": (StatoOrdine.APERTO,),
    "Inviati": (StatoOrdine.INVIATO,),
    "Chiusi": (StatoOrdine.CHIUSO,),
    "Annullati": (StatoOrdine.ANNULLATO,),
    "Tutti": None,
}

FILTRO_PREDEFINITO = "Aperti e inviati"


class TabOrdini(ttk.Frame):
    """UI for the orders area."""

    def __init__(
        self,
        master: tk.Misc,
        ordini: OrdiniService,
        menu: MenuService,
        al_cambio: Callable[[], None] | None = None,
    ) -> None:
        """
        Builds the tab.

        Args:
            master: container widget.
            ordini: service for the orders area.
            menu: service for the menu area, used to list orderable dishes.
            al_cambio: callback invoked after every successful operation.
        """
        super().__init__(master, padding=10)
        self._ordini = ordini
        self._menu = menu
        self._al_cambio = al_cambio
        self._dettaglio: OrdineDettaglio | None = None
        self._piatti: dict[int, PiattoDisponibilita] = {}
        self._riepiloghi: dict[int, RiepilogoOrdine] = {}

        self.columnconfigure(0, weight=2)
        self.columnconfigure(1, weight=3)
        self.rowconfigure(1, weight=1)

        intestazione = ttk.Frame(self)
        intestazione.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self._filtro = tk.StringVar(value=FILTRO_PREDEFINITO)
        ttk.Combobox(
            intestazione,
            textvariable=self._filtro,
            values=list(FILTRI),
            state="readonly",
            width=18,
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(intestazione, text="Nuovo ordine", command=self._nuovo_ordine).grid(
            row=0, column=1, padx=(8, 0)
        )
        ttk.Button(intestazione, text="Aggiorna", command=self.aggiorna).grid(
            row=0, column=2, padx=(8, 0)
        )
        self._filtro.trace_add("write", lambda *_: self.aggiorna())

        self._tabella_ordini = Tabella(
            self,
            (
                Colonna("id", "N.", 50, "center"),
                Colonna("tavolo", "Tavolo", 110),
                Colonna("stato", "Stato", 100),
                Colonna("righe", "Righe", 60, "center"),
                Colonna("totale", "Totale", 100, "e"),
            ),
            altezza=18,
            al_doppio_click=lambda _iid: self._mostra_dettaglio(),
        )
        self._tabella_ordini.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        self._tabella_ordini.albero.bind(
            "<<TreeviewSelect>>", lambda _evento: self._mostra_dettaglio()
        )

        destra = ttk.Frame(self)
        destra.grid(row=1, column=1, sticky="nsew")
        destra.columnconfigure(0, weight=1)
        destra.rowconfigure(1, weight=2)
        destra.rowconfigure(4, weight=3)

        self._titolo = ttk.Label(destra, text="Nessun ordine selezionato", font=("TkDefaultFont", 11, "bold"))
        self._titolo.grid(row=0, column=0, sticky="w")

        self._tabella_righe = Tabella(
            destra,
            (
                Colonna("piatto", "Piatto", 200),
                Colonna("quantita", "Qta", 50, "center"),
                Colonna("prezzo", "Prezzo", 90, "e"),
                Colonna("subtotale", "Subtotale", 100, "e"),
                Colonna("note", "Note", 160),
            ),
            altezza=8,
        )
        self._tabella_righe.grid(row=1, column=0, sticky="nsew", pady=(6, 0))

        self._totale = ttk.Label(destra, text="", font=("TkDefaultFont", 11, "bold"))
        self._totale.grid(row=2, column=0, sticky="e", pady=(4, 0))

        ttk.Label(destra, text="Piatti ordinabili").grid(row=3, column=0, sticky="w", pady=(10, 0))
        self._tabella_piatti = Tabella(
            destra,
            (
                Colonna("piatto", "Piatto", 200),
                Colonna("prezzo", "Prezzo", 90, "e"),
                Colonna("porzioni", "Porzioni", 80, "e"),
                Colonna("stato", "Stato", 120),
            ),
            altezza=8,
            al_doppio_click=lambda _iid: self._aggiungi_riga(),
        )
        self._tabella_piatti.grid(row=4, column=0, sticky="nsew", pady=(4, 0))

        azioni_righe = ttk.Frame(destra)
        azioni_righe.grid(row=5, column=0, sticky="w", pady=(8, 0))
        self._pulsante_aggiungi = ttk.Button(
            azioni_righe, text="Aggiungi al conto", command=self._aggiungi_riga
        )
        self._pulsante_aggiungi.grid(row=0, column=0, padx=(0, 6))
        self._pulsante_quantita = ttk.Button(
            azioni_righe, text="Modifica quantita", command=self._modifica_quantita
        )
        self._pulsante_quantita.grid(row=0, column=1, padx=(0, 6))
        self._pulsante_rimuovi = ttk.Button(
            azioni_righe, text="Rimuovi riga", command=self._rimuovi_riga
        )
        self._pulsante_rimuovi.grid(row=0, column=2)

        azioni_ordine = ttk.Frame(destra)
        azioni_ordine.grid(row=6, column=0, sticky="w", pady=(8, 0))
        self._pulsante_invia = ttk.Button(
            azioni_ordine, text="Invia in cucina", command=self._invia
        )
        self._pulsante_invia.grid(row=0, column=0, padx=(0, 6))
        self._pulsante_chiudi = ttk.Button(
            azioni_ordine, text="Chiudi conto", command=self._chiudi
        )
        self._pulsante_chiudi.grid(row=0, column=1, padx=(0, 6))
        self._pulsante_annulla = ttk.Button(
            azioni_ordine, text="Annulla ordine", command=self._annulla
        )
        self._pulsante_annulla.grid(row=0, column=2)

    def aggiorna(self) -> None:
        """Reloads the order list, detail view, and orderable dishes."""

        stati = FILTRI.get(self._filtro.get(), FILTRI[FILTRO_PREDEFINITO])
        riepiloghi = self._ordini.riepiloghi(stati)
        self._riepiloghi = {voce.ordine.id: voce for voce in riepiloghi}
        self._tabella_ordini.popola(
            [
                RigaTabella(
                    iid=str(voce.ordine.id),
                    valori=(
                        str(voce.ordine.id),
                        voce.ordine.tavolo,
                        voce.ordine.stato.value.lower(),
                        str(voce.numero_righe),
                        formatta_prezzo(voce.totale_cent),
                    ),
                    tags=()
                    if voce.ordine.stato in (StatoOrdine.APERTO, StatoOrdine.INVIATO)
                    else ("spento",),
                )
                for voce in riepiloghi
            ]
        )
        self._aggiorna_piatti()
        self._mostra_dettaglio()

    def _aggiorna_piatti(self) -> None:
        """Reloads the list of orderable dishes with their availability."""

        elenco = self._menu.elenca_con_disponibilita(solo_attivi=True)
        self._piatti = {voce.piatto.id: voce for voce in elenco}
        self._tabella_piatti.popola(
            [
                RigaTabella(
                    iid=str(voce.piatto.id),
                    valori=(
                        voce.piatto.nome + (" ★" if voce.piatto.del_giorno else ""),
                        formatta_prezzo(voce.piatto.prezzo_cent),
                        formatta_porzioni(voce.porzioni_disponibili),
                        "" if voce.disponibile else "finito",
                    ),
                    tags=() if voce.disponibile else ("spento",),
                )
                for voce in elenco
            ]
        )

    def _mostra_dettaglio(self) -> None:
        """Shows the selected order's detail and adjusts the buttons."""

        ordine_id = self._tabella_ordini.selezione_id()
        if ordine_id is None:
            self._dettaglio = None
            self._titolo.configure(text="Nessun ordine selezionato")
            self._tabella_righe.popola([])
            self._totale.configure(text="")
            self._regola_pulsanti(None)
            return
        try:
            dettaglio = self._ordini.dettaglio(ordine_id)
        except GestionaleError:
            self._dettaglio = None
            self._regola_pulsanti(None)
            return
        self._dettaglio = dettaglio
        ordine = dettaglio.ordine
        self._titolo.configure(
            text=f"Ordine {ordine.id} — tavolo {ordine.tavolo} — {ordine.stato.value.lower()}"
            + (f" — inviato {formatta_data(ordine.inviato_il)}" if ordine.inviato_il else "")
        )
        self._tabella_righe.popola(
            [
                RigaTabella(
                    iid=str(voce.riga.id),
                    valori=(
                        voce.nome_piatto,
                        str(voce.riga.quantita),
                        formatta_prezzo(voce.riga.prezzo_unitario_cent),
                        formatta_prezzo(voce.subtotale_cent),
                        voce.riga.note or "",
                    ),
                )
                for voce in dettaglio.righe
            ]
        )
        self._totale.configure(text=f"Totale: {formatta_prezzo(dettaglio.totale_cent)}")
        self._regola_pulsanti(ordine.stato)

    def _regola_pulsanti(self, stato: StatoOrdine | None) -> None:
        """
        Enables only the actions possible in the current state.

        Args:
            stato: state of the selected order, ``None`` if nothing is selected.
        """
        aperto = stato is StatoOrdine.APERTO
        inviato = stato is StatoOrdine.INVIATO
        for pulsante, abilitato in (
            (self._pulsante_aggiungi, aperto),
            (self._pulsante_quantita, aperto),
            (self._pulsante_rimuovi, aperto),
            (self._pulsante_invia, aperto),
            (self._pulsante_chiudi, inviato),
            (self._pulsante_annulla, aperto or inviato),
        ):
            pulsante.configure(state="normal" if abilitato else "disabled")

    def _notifica(self, ordine_id: int | None = None) -> None:
        """
        Reloads the tab keeping the selection, and notifies the main window.

        Args:
            ordine_id: order to reselect, if given.
        """
        self.aggiorna()
        if ordine_id is not None and self._tabella_ordini.albero.exists(str(ordine_id)):
            self._tabella_ordini.albero.selection_set(str(ordine_id))
            self._mostra_dettaglio()
        if self._al_cambio is not None:
            self._al_cambio()

    def _nuovo_ordine(self) -> None:
        """Opens a new order, asking for the table."""

        valori = chiedi_campi(
            self, "Nuovo ordine", (Campo("tavolo", "Tavolo", obbligatorio=True),)
        )
        if valori is None:
            return
        try:
            ordine = self._ordini.apri_ordine(valori["tavolo"])
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._filtro.set(FILTRO_PREDEFINITO)
        self._notifica(ordine.id)

    def _aggiungi_riga(self) -> None:
        """Adds the selected dish to the current order."""

        if self._dettaglio is None or self._dettaglio.ordine.stato is not StatoOrdine.APERTO:
            return
        piatto_id = self._tabella_piatti.selezione_id()
        if piatto_id is None:
            return
        voce = self._piatti.get(piatto_id)
        if voce is None:
            return
        if not voce.disponibile:
            mancanti = ", ".join(voce.ingredienti_mancanti)
            mostra_errore(
                self,
                GestionaleError(
                    f"«{voce.piatto.nome}» e' finito"
                    + (f": manca {mancanti}." if mancanti else ".")
                ),
            )
            return
        valori = chiedi_campi(
            self,
            f"Aggiungi «{voce.piatto.nome}»",
            (
                Campo("quantita", "Quantita", tipo="intero", valore="1", obbligatorio=True),
                Campo("note", "Note di preparazione"),
            ),
        )
        if valori is None:
            return
        try:
            self._ordini.aggiungi_riga(
                self._dettaglio.ordine.id,
                piatto_id,
                leggi_intero(valori["quantita"], "La quantita"),
                valori["note"] or None,
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica(self._dettaglio.ordine.id)

    def _modifica_quantita(self) -> None:
        """Changes the quantity of the selected line."""

        if self._dettaglio is None:
            return
        riga_id = self._tabella_righe.selezione_id()
        if riga_id is None:
            return
        valori = chiedi_campi(
            self,
            "Modifica quantita",
            (Campo("quantita", "Nuova quantita", tipo="intero", obbligatorio=True),),
        )
        if valori is None:
            return
        try:
            self._ordini.modifica_quantita_riga(
                riga_id, leggi_intero(valori["quantita"], "La quantita")
            )
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica(self._dettaglio.ordine.id)

    def _rimuovi_riga(self) -> None:
        """Removes the selected line from the open order."""

        if self._dettaglio is None:
            return
        riga_id = self._tabella_righe.selezione_id()
        if riga_id is None:
            return
        try:
            self._ordini.rimuovi_riga(riga_id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica(self._dettaglio.ordine.id)

    def _invia(self) -> None:
        """Sends the order to the kitchen, drawing down the warehouse stock."""

        if self._dettaglio is None:
            return
        ordine_id = self._dettaglio.ordine.id
        try:
            esito = self._ordini.invia_ordine(ordine_id)
        except MagazzinoInsufficienteError as errore:
            self._mostra_carenze(errore)
            return
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        messaggio = [f"Ordine {ordine_id} inviato in cucina."]
        messaggio.append(f"Movimenti di magazzino registrati: {esito.movimenti_creati}.")
        if esito.avvisi_sotto_soglia:
            elenco = "\n".join(
                f"  • {avviso.nome}: {avviso.giacenza} (soglia {avviso.soglia})"
                for avviso in esito.avvisi_sotto_soglia
            )
            messaggio.append(f"Sotto soglia dopo questo invio:\n{elenco}")
        if esito.stime_coinvolte:
            messaggio.append(
                "Attenzione: per questi ingredienti la giacenza e' una stima, "
                "non una misurazione: " + ", ".join(esito.stime_coinvolte) + "."
            )
        mostra_info(self, "Ordine inviato", "\n\n".join(messaggio))
        self._notifica(ordine_id)

    def _mostra_carenze(self, errore: MagazzinoInsufficienteError) -> None:
        """
        Shows the table of shortages that blocked the sending.

        Args:
            errore: error carrying the shortages.
        """
        FinestraTabella(
            self,
            "Scorte insufficienti: ordine non inviato",
            (
                Colonna("ingrediente", "Ingrediente", 220),
                Colonna("richiesto", "Richiesto", 110, "e"),
                Colonna("disponibile", "Disponibile", 110, "e"),
                Colonna("mancante", "Mancano", 110, "e"),
            ),
            [
                RigaTabella(
                    iid=str(carenza.ingrediente_id),
                    valori=(
                        carenza.nome,
                        str(carenza.richiesto),
                        str(carenza.disponibile),
                        str(carenza.richiesto - carenza.disponibile),
                    ),
                    tags=("allerta",),
                )
                for carenza in errore.carenze
            ],
            nota="Nessuna modifica e' stata registrata: il magazzino e l'ordine "
            "sono rimasti come prima.",
        )

    def _chiudi(self) -> None:
        """Closes the bill for the selected order."""

        if self._dettaglio is None:
            return
        ordine_id = self._dettaglio.ordine.id
        try:
            chiuso = self._ordini.chiudi_ordine(ordine_id)
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        mostra_info(
            self,
            "Conto chiuso",
            f"Ordine {ordine_id}, tavolo {chiuso.tavolo}: "
            f"{formatta_prezzo(chiuso.totale_cent or 0)}.",
        )
        self._notifica(ordine_id)

    def _annulla(self) -> None:
        """Cancels the selected order, reversing stock draw-down if needed."""

        if self._dettaglio is None:
            return
        ordine = self._dettaglio.ordine
        if not chiedi_conferma(
            self,
            "Annullare l'ordine?",
            f"L'ordine {ordine.id} del tavolo {ordine.tavolo} verra' annullato."
            + (
                "\nLe scorte scaricate all'invio verranno ripristinate con un movimento "
                "di storno."
                if ordine.stato is StatoOrdine.INVIATO
                else ""
            ),
        ):
            return
        valori = chiedi_campi(
            self, "Annullo ordine", (Campo("motivo", "Motivo", obbligatorio=True),)
        )
        if valori is None:
            return
        try:
            self._ordini.annulla_ordine(ordine.id, valori["motivo"])
        except GestionaleError as errore:
            mostra_errore(self, errore)
            return
        self._notifica(ordine.id)
