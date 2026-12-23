"""Orologio deterministico per gli scenari."""

from __future__ import annotations

from datetime import datetime, timedelta

ISTANTE_INIZIALE = datetime(2026, 1, 1, 12, 0, 0)
PASSO_PREDEFINITO = timedelta(seconds=1)


class OrologioFisso:
    """Sostituisce ``datetime.now`` nei servizi durante i test.

    Parte da un istante fisso e avanza di un passo a ogni lettura: gli
    scenari non dipendono dall'ora reale e i movimenti di magazzino restano
    ordinati in modo prevedibile. Uno scenario che deve simulare il passare
    del tempo può chiamare :meth:`avanza`.
    """

    def __init__(
        self,
        inizio: datetime = ISTANTE_INIZIALE,
        passo: timedelta = PASSO_PREDEFINITO,
    ) -> None:
        self._adesso = inizio
        self._passo = passo

    def __call__(self) -> datetime:
        """Restituisce l'istante corrente e fa avanzare l'orologio."""
        valore = self._adesso
        self._adesso += self._passo
        return valore

    def adesso(self) -> datetime:
        """Legge l'istante corrente senza far avanzare l'orologio."""
        return self._adesso

    def avanza(self, **durata: float) -> None:
        """Sposta l'orologio in avanti, es. ``avanza(minutes=30)``."""
        self._adesso += timedelta(**durata)
