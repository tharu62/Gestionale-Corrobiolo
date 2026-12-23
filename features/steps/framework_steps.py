"""Step della feature "Impianto dei test BDD".

Servono solo a controllare che l'impianto condiviso funzioni. Non usarli
negli scenari delle tre feature: le frasi cominciano tutte con "l'impianto"
proprio per non interferire con quelle del gruppo.
"""

from __future__ import annotations

from behave import then, when

from supporto.mondo import (
    esegui,
    id_ingrediente,
    id_ordine,
    id_piatto,
    ingrediente_per_nome,
)


@when('l\'impianto invia un ordine di prova con {quantita:d} "{piatto}" al tavolo "{tavolo}"')
def step_invio_di_prova(context, quantita: int, piatto: str, tavolo: str) -> None:
    ordine_id = id_ordine(context, tavolo)
    context.ordini.aggiungi_riga(ordine_id, id_piatto(context, piatto), quantita)
    esegui(context, context.ordini.invia_ordine, ordine_id)


@when("l'impianto esegue un'operazione rifiutata dal dominio")
def step_operazione_rifiutata(context) -> None:
    """Quantità non positiva: il dominio deve sollevare ValidazioneError."""
    from gestionale.domain.models import TipoConteggio, Unita

    ingrediente = context.magazzino.crea_ingrediente(
        nome="ingrediente di controllo",
        unita=Unita.PZ,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=1,
    )
    esegui(context, context.magazzino.carico, ingrediente.id, 0)


@then("non esistono ingredienti in magazzino")
def step_magazzino_vuoto(context) -> None:
    presenti = context.magazzino.elenca()
    assert presenti == [], f"Trovati {len(presenti)} ingredienti: {presenti}"


@then("non esistono piatti in menu")
def step_menu_vuoto(context) -> None:
    presenti = context.menu.elenca_con_disponibilita(solo_attivi=False)
    assert presenti == [], f"Trovati {len(presenti)} piatti: {presenti}"


@then("non esistono ordini")
def step_nessun_ordine(context) -> None:
    presenti = context.ordini.elenca()
    assert presenti == [], f"Trovati {len(presenti)} ordini: {presenti}"


@then('l\'ingrediente "{nome}" ha giacenza {giacenza:d} e unita "{unita}"')
def step_giacenza_e_unita(context, nome: str, giacenza: int, unita: str) -> None:
    ingrediente = ingrediente_per_nome(context, nome)
    assert ingrediente.giacenza == giacenza, f"Giacenza: {ingrediente.giacenza}"
    assert ingrediente.unita.value == unita, f"Unita: {ingrediente.unita.value}"


@then('l\'ingrediente "{nome}" ha conteggio "{conteggio}" e soglia {soglia:d}')
def step_conteggio_e_soglia(context, nome: str, conteggio: str, soglia: int) -> None:
    ingrediente = ingrediente_per_nome(context, nome)
    assert ingrediente.conteggio.value == conteggio, f"Conteggio: {ingrediente.conteggio}"
    assert ingrediente.soglia_minima == soglia, f"Soglia: {ingrediente.soglia_minima}"
    assert id_ingrediente(context, nome) == ingrediente.id
