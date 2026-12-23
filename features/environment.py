"""Preparazione condivisa degli scenari BDD.

behave importa questo file prima di caricare gli step e ne chiama gli hook
attorno a ogni scenario. Qui si fanno tre cose, una volta sola per tutto il
gruppo:

1. si rendono importabili il pacchetto ``gestionale`` (in ``src/``) e il
   pacchetto ``supporto`` (accanto a questo file);
2. si registrano i tipi personalizzati usati nelle frasi degli step;
3. si crea, prima di ogni scenario, un database vuoto con i tre servizi
   dell'applicazione, e lo si butta via subito dopo.

Chi scrive gli scenari non deve toccare questo file.
"""

from __future__ import annotations

import sys
from pathlib import Path

CARTELLA_FEATURES = Path(__file__).resolve().parent
RADICE_PROGETTO = CARTELLA_FEATURES.parent

for cartella in (CARTELLA_FEATURES, RADICE_PROGETTO / "src"):
    if str(cartella) not in sys.path:
        sys.path.insert(0, str(cartella))

from supporto.ambiente import apri_ambiente, chiudi_ambiente  # noqa: E402
from supporto.tipi import registra_tipi  # noqa: E402

# Va fatto qui e non dentro un hook: behave importa questo file prima dei
# file di step, e i tipi devono esistere quando i decoratori @given/@when
# compilano le frasi che li usano.
registra_tipi()


def before_all(context) -> None:
    """Configura il logging di behave."""
    context.config.setup_logging()


def before_scenario(context, scenario) -> None:
    """Dà allo scenario un database vuoto e servizi appena istanziati."""
    apri_ambiente(context)


def after_scenario(context, scenario) -> None:
    """Chiude la connessione: il database in memoria sparisce con lei."""
    chiudi_ambiente(context)
