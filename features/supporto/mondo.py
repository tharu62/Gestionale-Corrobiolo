"""Helper usati dagli step: esecuzione delle operazioni e lettura dello stato.

Gli step restano frasi brevi e leggibili perché la meccanica (risolvere un
nome in un id, catturare l'errore atteso, rileggere una giacenza) sta qui.
Importare da qui, non duplicare.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from gestionale.domain.errors import (
    ConflittoError,
    GestionaleError,
    MagazzinoInsufficienteError,
    NonTrovatoError,
    TransizioneNonValidaError,
    ValidazioneError,
)
from gestionale.domain.models import (
    Ingrediente,
    Ordine,
    Piatto,
    TipoConteggio,
    Unita,
)

#: Prezzo usato quando uno scenario nomina un piatto senza indicarne il prezzo.
PREZZO_PREDEFINITO_CENT = 1000

#: Nomi utilizzabili nello step «l'operazione fallisce con errore "..."».
ERRORI_NOTI: dict[str, type[GestionaleError]] = {
    "validazione": ValidazioneError,
    "non trovato": NonTrovatoError,
    "conflitto": ConflittoError,
    "transizione non valida": TransizioneNonValidaError,
    "magazzino insufficiente": MagazzinoInsufficienteError,
}


# --------------------------------------------------------------------------
# Esecuzione delle operazioni
# --------------------------------------------------------------------------


def esegui(context, operazione: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Esegue un'operazione dei servizi memorizzandone esito o errore.

    Tutti gli step del *When* passano da qui: uno scenario che si aspetta un
    rifiuto non si interrompe, e il *Then* può controllare ``context.errore``.
    Gli errori che non appartengono al dominio (un ``TypeError``, una
    chiamata sbagliata) non vengono catturati: devono far fallire lo scenario.
    """
    context.errore = None
    context.risultato = None
    try:
        context.risultato = operazione(*args, **kwargs)
    except GestionaleError as errore:
        context.errore = errore
    return context.risultato


def errore_atteso(context) -> GestionaleError:
    """Restituisce l'errore dell'ultima operazione, o fa fallire lo step."""
    errore = getattr(context, "errore", None)
    assert errore is not None, (
        "L'ultima operazione è andata a buon fine: nessun errore da verificare. "
        f"Risultato: {context.risultato!r}"
    )
    return errore


def classe_errore(nome: str) -> type[GestionaleError]:
    """Traduce il nome usato nello scenario nella classe di eccezione."""
    chiave = nome.strip().lower()
    if chiave in ERRORI_NOTI:
        return ERRORI_NOTI[chiave]
    for classe in ERRORI_NOTI.values():
        if classe.__name__.lower() == chiave:
            return classe
    attesi = ", ".join(sorted(ERRORI_NOTI))
    raise AssertionError(f"Errore '{nome}' sconosciuto. Valori ammessi: {attesi}.")


# --------------------------------------------------------------------------
# Creazione delle precondizioni
# --------------------------------------------------------------------------


def crea_ingrediente(
    context,
    *,
    nome: str,
    giacenza: int = 0,
    unita: Unita = Unita.PZ,
    conteggio: TipoConteggio = TipoConteggio.ESATTO,
    soglia_minima: int = 0,
    prezzo_acquisto_cent: int | None = None,
) -> Ingrediente:
    """Crea un ingrediente e ne memorizza l'id nel contesto."""
    ingrediente = context.magazzino.crea_ingrediente(
        nome=nome,
        unita=unita,
        conteggio=conteggio,
        giacenza_iniziale=giacenza,
        soglia_minima=soglia_minima,
        prezzo_acquisto_cent=prezzo_acquisto_cent,
    )
    context.ids_ingredienti[ingrediente.nome] = ingrediente.id
    return ingrediente


def crea_piatto(
    context,
    *,
    nome: str,
    prezzo_cent: int = PREZZO_PREDEFINITO_CENT,
    categoria: str = "",
) -> Piatto:
    """Crea un piatto e ne memorizza l'id nel contesto."""
    piatto = context.menu.crea_piatto(
        nome=nome, categoria=categoria, prezzo_cent=prezzo_cent
    )
    context.ids_piatti[piatto.nome] = piatto.id
    return piatto


def assicura_piatto(context, nome: str) -> int:
    """Restituisce l'id del piatto, creandolo al volo se non esiste ancora."""
    try:
        return id_piatto(context, nome)
    except AssertionError:
        return crea_piatto(context, nome=nome).id


def aggiungi_a_ricetta(context, piatto: str, ingrediente: str, quantita: int) -> None:
    """Aggiunge o aggiorna una riga della ricetta, lasciando le altre."""
    piatto_id = assicura_piatto(context, piatto)
    ricetta = dict(context.menu.ricetta(piatto_id))
    ricetta[id_ingrediente(context, ingrediente)] = quantita
    context.menu.imposta_ricetta(piatto_id, ricetta)


def apri_ordine(context, tavolo: str) -> Ordine:
    """Apre un ordine e ne memorizza l'id sotto l'etichetta del tavolo."""
    ordine = context.ordini.apri_ordine(tavolo)
    context.ids_ordini[ordine.tavolo] = ordine.id
    return ordine


# --------------------------------------------------------------------------
# Lettura dello stato
# --------------------------------------------------------------------------


def id_ingrediente(context, nome: str) -> int:
    """Id dell'ingrediente creato nello scenario, cercato anche nel database."""
    if nome in context.ids_ingredienti:
        return context.ids_ingredienti[nome]
    for ingrediente in context.magazzino.elenca():
        if ingrediente.nome == nome:
            context.ids_ingredienti[nome] = ingrediente.id
            return ingrediente.id
    raise AssertionError(f"Nessun ingrediente di nome '{nome}' in questo scenario.")


def id_piatto(context, nome: str) -> int:
    """Id del piatto creato nello scenario, cercato anche nel database."""
    if nome in context.ids_piatti:
        return context.ids_piatti[nome]
    for voce in context.menu.elenca_con_disponibilita(solo_attivi=False):
        if voce.piatto.nome == nome:
            context.ids_piatti[nome] = voce.piatto.id
            return voce.piatto.id
    raise AssertionError(f"Nessun piatto di nome '{nome}' in questo scenario.")


def id_ordine(context, tavolo: str) -> int:
    """Id dell'ordine aperto per quel tavolo nello scenario."""
    if tavolo in context.ids_ordini:
        return context.ids_ordini[tavolo]
    for ordine in context.ordini.elenca():
        if ordine.tavolo == tavolo:
            context.ids_ordini[tavolo] = ordine.id
            return ordine.id
    raise AssertionError(f"Nessun ordine al tavolo '{tavolo}' in questo scenario.")


def ingrediente_per_nome(context, nome: str) -> Ingrediente:
    """Rilegge l'ingrediente dal database, con la giacenza aggiornata."""
    atteso = id_ingrediente(context, nome)
    for ingrediente in context.magazzino.elenca():
        if ingrediente.id == atteso:
            return ingrediente
    raise AssertionError(f"L'ingrediente '{nome}' non è più nel database.")


def giacenza_di(context, nome: str) -> int:
    """Giacenza corrente dell'ingrediente."""
    return ingrediente_per_nome(context, nome).giacenza
