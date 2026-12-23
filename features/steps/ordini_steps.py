"""Step della feature Ordini.

Proprietario del file: (indicare il nome)

Scrivere qui soltanto gli step degli scenari di ordini. Prima di aggiungere
una frase, controllare che non esista già in ``common_steps.py``: behave
registra le frasi in uno spazio globale e due definizioni uguali fermano
l'esecuzione con ``AmbiguousStep``.

Dal ``context`` si raggiungono i servizi (``context.magazzino``,
``context.menu``, ``context.ordini``); gli helper per eseguire le operazioni
e leggere lo stato stanno in ``supporto/mondo.py``. Schema tipico:

    from behave import then, when

    from supporto.mondo import esegui, id_ordine

    @when('invio l\\'ordine del tavolo "{tavolo}"')
    def step_invio(context, tavolo):
        esegui(context, context.ordini.invia_ordine, id_ordine(context, tavolo))
"""

from __future__ import annotations
