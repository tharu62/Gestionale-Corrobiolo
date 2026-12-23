"""Step comuni a tutte le feature.

Qui stanno le frasi che servono a più di una feature: creare ingredienti e
piatti, definire una ricetta, aprire un ordine, verificare una giacenza o
l'esito di un'operazione.

Regole d'uso, per non pestarsi i piedi:

* behave registra le frasi in un unico spazio globale. Se due file di step
  definiscono la stessa frase l'esecuzione si ferma con ``AmbiguousStep``:
  prima di scrivere uno step, controllare se è già qui.
* se serve una variante, scriverla nel proprio file con parole diverse,
  oppure estendere questo file e avvisare il gruppo nella stessa modifica.

L'elenco aggiornato delle frasi disponibili è in ``features/README.md``.
"""

from __future__ import annotations

from behave import given, then

from gestionale.domain.models import TipoConteggio, Unita

from supporto.mondo import (
    aggiungi_a_ricetta,
    apri_ordine,
    classe_errore,
    crea_ingrediente,
    crea_piatto,
    errore_atteso,
    giacenza_di,
)
from supporto.tipi import euro_in_centesimi, tipo_di_conteggio, unita_di_misura


# --------------------------------------------------------------------------
# Given: magazzino
# --------------------------------------------------------------------------


@given('un ingrediente "{nome}" con {giacenza:d} unita in magazzino')
def step_ingrediente_con_giacenza(context, nome: str, giacenza: int) -> None:
    crea_ingrediente(context, nome=nome, giacenza=giacenza)


@given(
    'un ingrediente "{nome}" con {giacenza:d} unita in magazzino '
    "e conteggio {conteggio:Conteggio}"
)
def step_ingrediente_con_conteggio(context, nome: str, giacenza: int, conteggio) -> None:
    crea_ingrediente(context, nome=nome, giacenza=giacenza, conteggio=conteggio)


@given(
    'un ingrediente "{nome}" con {giacenza:d} unita in magazzino '
    "e soglia minima {soglia:d}"
)
def step_ingrediente_con_soglia(context, nome: str, giacenza: int, soglia: int) -> None:
    crea_ingrediente(context, nome=nome, giacenza=giacenza, soglia_minima=soglia)


@given("gli ingredienti")
@given("gli ingredienti:")
def step_tabella_ingredienti(context) -> None:
    """Colonne ammesse: nome, giacenza, unita, conteggio, soglia, prezzo.

    Solo ``nome`` è obbligatoria; le altre prendono i valori predefiniti
    (0 unità, PZ, conteggio esatto, nessuna soglia, nessun prezzo).
    """
    assert context.table is not None, "Questo step richiede una tabella."
    colonne = context.table.headings
    for riga in context.table:
        prezzo = riga["prezzo"].strip() if "prezzo" in colonne else ""
        crea_ingrediente(
            context,
            nome=riga["nome"],
            giacenza=int(riga["giacenza"]) if "giacenza" in colonne else 0,
            unita=unita_di_misura(riga["unita"]) if "unita" in colonne else Unita.PZ,
            conteggio=(
                tipo_di_conteggio(riga["conteggio"])
                if "conteggio" in colonne
                else TipoConteggio.ESATTO
            ),
            soglia_minima=int(riga["soglia"]) if "soglia" in colonne else 0,
            prezzo_acquisto_cent=euro_in_centesimi(prezzo) if prezzo else None,
        )


# --------------------------------------------------------------------------
# Given: menu e ricette
# --------------------------------------------------------------------------


@given('un piatto "{nome}" a {prezzo:Euro} euro')
def step_piatto_con_prezzo(context, nome: str, prezzo: int) -> None:
    crea_piatto(context, nome=nome, prezzo_cent=prezzo)


@given('un piatto "{piatto}" che usa {quantita:d} unita di "{ingrediente}"')
def step_piatto_con_ingrediente(
    context, piatto: str, quantita: int, ingrediente: str
) -> None:
    """Crea il piatto se non esiste e gli aggiunge una riga di ricetta."""
    aggiungi_a_ricetta(context, piatto, ingrediente, quantita)


@given('la ricetta di "{piatto}"')
@given('la ricetta di "{piatto}":')
def step_tabella_ricetta(context, piatto: str) -> None:
    """Colonne richieste: ingrediente, quantita."""
    assert context.table is not None, "Questo step richiede una tabella."
    for riga in context.table:
        aggiungi_a_ricetta(context, piatto, riga["ingrediente"], int(riga["quantita"]))


# --------------------------------------------------------------------------
# Given: ordini
# --------------------------------------------------------------------------


@given('un ordine aperto al tavolo "{tavolo}"')
def step_ordine_aperto(context, tavolo: str) -> None:
    apri_ordine(context, tavolo)


# --------------------------------------------------------------------------
# Then: esito dell'operazione
# --------------------------------------------------------------------------


@then("l'operazione va a buon fine")
def step_nessun_errore(context) -> None:
    assert context.errore is None, f"Operazione rifiutata: {context.errore}"


@then('l\'operazione fallisce con errore "{tipo}"')
def step_errore_atteso(context, tipo: str) -> None:
    errore = errore_atteso(context)
    attesa = classe_errore(tipo)
    assert isinstance(errore, attesa), (
        f"Atteso {attesa.__name__}, ottenuto {type(errore).__name__}: {errore}"
    )


@then('il messaggio di errore contiene "{frammento}"')
def step_messaggio_errore(context, frammento: str) -> None:
    errore = errore_atteso(context)
    assert frammento.lower() in str(errore).lower(), (
        f"Il messaggio non contiene '{frammento}': {errore}"
    )


# --------------------------------------------------------------------------
# Then: stato del magazzino
# --------------------------------------------------------------------------


@then('in magazzino restano {giacenza:d} unita di "{nome}"')
def step_giacenza_attesa(context, giacenza: int, nome: str) -> None:
    attuale = giacenza_di(context, nome)
    assert attuale == giacenza, (
        f"Giacenza di '{nome}': attese {giacenza} unità, trovate {attuale}."
    )
