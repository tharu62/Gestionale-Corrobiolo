"""Dati dimostrativi.

"""

from __future__ import annotations

from gestionale.domain.models import TipoConteggio, Unita
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService
from gestionale.services.ordini_service import OrdiniService


def popola_demo(
    magazzino: MagazzinoService, menu: MenuService, ordini: OrdiniService
) -> bool:

    if magazzino.elenca() or menu.elenca_con_disponibilita(solo_attivi=False):
        return False

    fusto = magazzino.crea_ingrediente(
        nome="Fusto IPA Carrobiolo",
        unita=Unita.ML,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=5000,
        soglia_minima=1000,
        prezzo_acquisto_cent=1,
    )
    bottiglie = magazzino.crea_ingrediente(
        nome="Bottiglie di Lambrusco",
        unita=Unita.PZ,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=2,
        soglia_minima=5,
        prezzo_acquisto_cent=450,
    )
    ragu = magazzino.crea_ingrediente(
        nome="Ragu di carne",
        unita=Unita.G,
        conteggio=TipoConteggio.STIMATO,
        giacenza_iniziale=2000,
        soglia_minima=500,
        prezzo_acquisto_cent=2,
    )
    tagliatelle = magazzino.crea_ingrediente(
        nome="Tagliatelle fresche",
        unita=Unita.G,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=3000,
        soglia_minima=1000,
        prezzo_acquisto_cent=1,
    )

    carasau = magazzino.crea_ingrediente(
        nome="Pane carasau",
        unita=Unita.PZ,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=0,
    )

    coperto = menu.crea_piatto(nome="Coperto", categoria="Servizio", prezzo_cent=200)
    primo = menu.crea_piatto(nome="Tagliatelle al ragu", categoria="Primi", prezzo_cent=1200)
    birra = menu.crea_piatto(nome="Birra IPA 0,4", categoria="Birre", prezzo_cent=600)
    tagliere = menu.crea_piatto(
        nome="Tagliere con pane carasau", categoria="Antipasti", prezzo_cent=1400
    )
    lambrusco = menu.crea_piatto(
        nome="Lambrusco in bottiglia", categoria="Vini", prezzo_cent=1600
    )

    menu.imposta_ricetta(primo.id, {tagliatelle.id: 120, ragu.id: 150})
    menu.imposta_ricetta(birra.id, {fusto.id: 400})
    menu.imposta_ricetta(tagliere.id, {carasau.id: 2})
    menu.imposta_ricetta(lambrusco.id, {bottiglie.id: 1})
    menu.imposta_del_giorno(primo.id, True)

    servito = ordini.apri_ordine("7")
    ordini.aggiungi_riga(servito.id, coperto.id, 2)
    ordini.aggiungi_riga(servito.id, primo.id, 2)
    ordini.aggiungi_riga(servito.id, birra.id, 2)
    ordini.invia_ordine(servito.id)
    ordini.chiudi_ordine(servito.id)

    in_corso = ordini.apri_ordine("12")
    ordini.aggiungi_riga(in_corso.id, coperto.id, 3)
    ordini.aggiungi_riga(in_corso.id, primo.id, 1, note="senza formaggio")

    return True
