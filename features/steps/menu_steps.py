"""Step della feature Menu.

Proprietario del file: (indicare il nome)

Scrivere qui soltanto gli step degli scenari di menu e ricette. Prima di
aggiungere una frase, controllare che non esista già in ``common_steps.py``:
behave registra le frasi in uno spazio globale e due definizioni uguali
fermano l'esecuzione con ``AmbiguousStep``.

Dal ``context`` si raggiungono i servizi (``context.magazzino``,
``context.menu``, ``context.ordini``); gli helper per eseguire le operazioni
e leggere lo stato stanno in ``supporto/mondo.py``. Schema tipico:

    from behave import then, when

    from supporto.mondo import esegui, id_piatto

    @when('tolgo dal menu il piatto "{nome}"')
    def step_disattiva(context, nome):
        esegui(context, context.menu.disattiva_piatto, id_piatto(context, nome))
"""

from __future__ import annotations
