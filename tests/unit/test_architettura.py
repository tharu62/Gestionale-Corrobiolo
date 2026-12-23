"""La regola di dipendenza fra strati, verificata analizzando gli import.

Se questo test diventa rosso non e' il test da correggere: e' il codice che ha
scavalcato uno strato.
"""

from __future__ import annotations

import ast
from pathlib import Path

RADICE = Path(__file__).resolve().parents[2] / "src" / "gestionale"

# Per ogni strato, i prefissi di import vietati.
DIVIETI: dict[str, tuple[str, ...]] = {
    "domain": (
        "sqlite3",
        "tkinter",
        "gestionale.persistence",
        "gestionale.services",
        "gestionale.ui",
    ),
    "persistence": ("tkinter", "gestionale.services", "gestionale.ui"),
    "services": ("tkinter", "gestionale.ui"),
    "ui": ("sqlite3", "gestionale.persistence"),
}

PAROLE_SQL = ("SELECT ", "INSERT INTO", "UPDATE ", "DELETE FROM")


def _moduli_importati(sorgente: str, percorso: Path) -> list[tuple[str, int]]:
    """Estrae i moduli importati da un file, con il numero di riga.

    Args:
        sorgente: contenuto del file.
        percorso: percorso del file, usato nei messaggi.

    Returns:
        Coppie ``(nome del modulo, riga)``.
    """
    albero = ast.parse(sorgente, filename=str(percorso))
    moduli: list[tuple[str, int]] = []
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            moduli.extend((alias.name, nodo.lineno) for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            moduli.append((nodo.module, nodo.lineno))
    return moduli


def _file_dello_strato(strato: str) -> list[Path]:
    """Elenca i file Python di uno strato.

    Args:
        strato: nome della cartella dello strato.

    Returns:
        I file ``.py`` contenuti nello strato.
    """
    return sorted((RADICE / strato).rglob("*.py"))


def test_gli_strati_esistono() -> None:
    for strato in DIVIETI:
        assert (RADICE / strato).is_dir(), f"Strato mancante: {strato}"


def test_la_regola_di_dipendenza_e_rispettata() -> None:
    violazioni: list[str] = []
    for strato, vietati in DIVIETI.items():
        for percorso in _file_dello_strato(strato):
            sorgente = percorso.read_text(encoding="utf-8")
            for modulo, riga in _moduli_importati(sorgente, percorso):
                for vietato in vietati:
                    if modulo == vietato or modulo.startswith(vietato + "."):
                        violazioni.append(
                            f"{percorso.relative_to(RADICE)}:{riga} importa '{modulo}', "
                            f"vietato nello strato '{strato}'"
                        )
    assert not violazioni, "Violazioni della regola di dipendenza:\n" + "\n".join(violazioni)


def test_nessun_sql_nello_strato_di_interfaccia() -> None:
    violazioni: list[str] = []
    for percorso in _file_dello_strato("ui"):
        sorgente = percorso.read_text(encoding="utf-8")
        for numero, riga in enumerate(sorgente.splitlines(), start=1):
            for parola in PAROLE_SQL:
                if parola in riga:
                    violazioni.append(
                        f"{percorso.relative_to(RADICE)}:{numero} contiene '{parola.strip()}'"
                    )
    assert not violazioni, "SQL fuori dallo strato di persistenza:\n" + "\n".join(violazioni)
