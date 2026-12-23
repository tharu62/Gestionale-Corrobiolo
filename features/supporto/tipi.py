"""Tipi personalizzati usabili nelle frasi degli step.

Registrati una volta in ``environment.py``, valgono per tutti i file di step.
Si usano con la sintassi ``{nome_parametro:NomeTipo}``:

    @given('un piatto "{nome}" a {prezzo:Euro}')
    @given('un ingrediente "{nome}" in {unita:Unita}')
    @given('un ingrediente "{nome}" con conteggio {conteggio:Conteggio}')

``Euro`` arriva allo step già convertito in centesimi interi, perché nel
dominio non esistono numeri in virgola mobile.
"""

from __future__ import annotations

import parse
from behave import register_type

from gestionale.domain.models import TipoConteggio, Unita


@parse.with_pattern(r"\d+(?:[.,]\d{1,2})?")
def euro_in_centesimi(testo: str) -> int:
    """Converte ``8,50`` o ``8.5`` nei 850 centesimi del dominio."""
    intero, _, decimali = testo.replace(",", ".").partition(".")
    return int(intero) * 100 + int(decimali.ljust(2, "0") or 0)


@parse.with_pattern(r"[Pp][Zz]|[Gg]|[Mm][Ll]")
def unita_di_misura(testo: str) -> Unita:
    """Converte ``pz``, ``g``, ``ml`` nell'enum delle unità."""
    return Unita(testo.upper())


@parse.with_pattern(r"[Ee][Ss][Aa][Tt][Tt][Oo]|[Ss][Tt][Ii][Mm][Aa][Tt][Oo]")
def tipo_di_conteggio(testo: str) -> TipoConteggio:
    """Converte ``esatto`` e ``stimato`` nell'enum del conteggio."""
    return TipoConteggio(testo.upper())


def registra_tipi() -> None:
    """Rende i tipi disponibili agli step. Chiamata da ``before_all``."""
    register_type(
        Euro=euro_in_centesimi,
        Unita=unita_di_misura,
        Conteggio=tipo_di_conteggio,
    )
