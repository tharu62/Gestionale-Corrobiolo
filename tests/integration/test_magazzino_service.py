"""Test dei casi d'uso dell'area magazzino."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gestionale.domain.errors import (
    ConflittoError,
    MagazzinoInsufficienteError,
    NonTrovatoError,
    ValidazioneError,
)
from gestionale.domain.models import (
    Ingrediente,
    Piatto,
    TipoConteggio,
    TipoMovimento,
    Unita,
)
from gestionale.services.magazzino_service import MagazzinoService
from gestionale.services.menu_service import MenuService


def test_creazione_con_giacenza_iniziale_registra_un_carico(
    magazzino: MagazzinoService,
) -> None:
    ingrediente = magazzino.crea_ingrediente(
        nome="Fusto IPA",
        unita=Unita.ML,
        conteggio=TipoConteggio.ESATTO,
        giacenza_iniziale=5000,
    )
    assert ingrediente.giacenza == 5000
    movimenti = magazzino.storico(ingrediente.id)
    assert len(movimenti) == 1
    assert movimenti[0].tipo is TipoMovimento.CARICO
    assert movimenti[0].motivo == "giacenza iniziale"


def test_creazione_senza_giacenza_non_registra_movimenti(
    magazzino: MagazzinoService,
) -> None:
    ingrediente = magazzino.crea_ingrediente(
        nome="Farina", unita=Unita.G, conteggio=TipoConteggio.ESATTO
    )
    assert magazzino.storico(ingrediente.id) == []


@pytest.mark.parametrize("variante", ["Farina", "farina", "  FARINA  "])
def test_nome_duplicato_a_meno_di_maiuscole_e_spazi(
    magazzino: MagazzinoService, variante: str
) -> None:
    magazzino.crea_ingrediente(nome="Farina", unita=Unita.G, conteggio=TipoConteggio.ESATTO)
    with pytest.raises(ConflittoError):
        magazzino.crea_ingrediente(
            nome=variante, unita=Unita.G, conteggio=TipoConteggio.ESATTO
        )


def test_nome_vuoto_rifiutato(magazzino: MagazzinoService) -> None:
    with pytest.raises(ValidazioneError):
        magazzino.crea_ingrediente(
            nome="   ", unita=Unita.G, conteggio=TipoConteggio.ESATTO
        )


def test_giacenza_iniziale_negativa_rifiutata(magazzino: MagazzinoService) -> None:
    with pytest.raises(ValidazioneError):
        magazzino.crea_ingrediente(
            nome="Farina",
            unita=Unita.G,
            conteggio=TipoConteggio.ESATTO,
            giacenza_iniziale=-1,
        )


def test_carico_aumenta_la_giacenza(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=500)
    magazzino.carico(ingrediente.id, 250, motivo="consegna Berté")
    assert magazzino.elenca()[0].giacenza == 750


def test_carico_di_quantita_non_positiva_rifiutato(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente()
    with pytest.raises(ValidazioneError):
        magazzino.carico(ingrediente.id, 0)


def test_carico_su_ingrediente_disattivato_rifiutato(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente()
    magazzino.disattiva_ingrediente(ingrediente.id)
    with pytest.raises(ConflittoError):
        magazzino.carico(ingrediente.id, 100)


def test_carico_su_ingrediente_inesistente(magazzino: MagazzinoService) -> None:
    with pytest.raises(NonTrovatoError):
        magazzino.carico(999, 100)


def test_rettifica_allinea_al_valore_contato(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=1000)
    movimento = magazzino.rettifica(ingrediente.id, 850, "conteggio del lunedì")
    assert movimento is not None
    assert movimento.delta == -150
    assert movimento.tipo is TipoMovimento.RETTIFICA
    assert magazzino.elenca()[0].giacenza == 850


def test_rettifica_senza_variazione_non_crea_movimenti(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=1000)
    assert magazzino.rettifica(ingrediente.id, 1000, "controllo") is None
    assert len(magazzino.storico(ingrediente.id)) == 1


def test_rettifica_senza_motivo_rifiutata(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=1000)
    with pytest.raises(ValidazioneError):
        magazzino.rettifica(ingrediente.id, 900, "   ")


def test_rettifica_negativa_vietata_sugli_esatti(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(conteggio=TipoConteggio.ESATTO, giacenza=10)
    with pytest.raises(ValidazioneError):
        magazzino.rettifica(ingrediente.id, -1, "errore di conta")


def test_rettifica_negativa_ammessa_sugli_stimati(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(
        nome="Ragu", conteggio=TipoConteggio.STIMATO, giacenza=100
    )
    movimento = magazzino.rettifica(ingrediente.id, -50, "la stima era sbagliata")
    assert movimento is not None
    assert magazzino.elenca()[0].giacenza == -50


def test_scarto_riduce_la_giacenza(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=500)
    magazzino.scarto(ingrediente.id, 100, "scaduto")
    assert magazzino.elenca()[0].giacenza == 400


def test_scarto_oltre_la_giacenza_vietato_sugli_esatti(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=50)
    with pytest.raises(MagazzinoInsufficienteError) as errore:
        magazzino.scarto(ingrediente.id, 100, "rotto")
    assert errore.value.carenze[0].richiesto == 100
    assert errore.value.carenze[0].disponibile == 50
    assert magazzino.elenca()[0].giacenza == 50


def test_scarto_senza_motivo_rifiutato(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente()
    with pytest.raises(ValidazioneError):
        magazzino.scarto(ingrediente.id, 10, "")


def test_filtro_sotto_soglia(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    crea_ingrediente(nome="Bottiglie", unita=Unita.PZ, giacenza=2, soglia=5)
    crea_ingrediente(nome="Farina", giacenza=5000, soglia=1000)
    crea_ingrediente(nome="Sale", giacenza=0, soglia=0)
    sotto = magazzino.elenca(solo_sotto_soglia=True)
    assert [ingrediente.nome for ingrediente in sotto] == ["Bottiglie"]


def test_soglia_zero_non_genera_avvisi(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    crea_ingrediente(nome="Sale", giacenza=0, soglia=0)
    assert magazzino.ingredienti_sotto_soglia() == []


def test_unita_non_modificabile_se_ci_sono_movimenti(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=100)
    with pytest.raises(ConflittoError):
        magazzino.aggiorna_ingrediente(
            ingrediente.id,
            nome="Farina",
            unita=Unita.PZ,
            conteggio=TipoConteggio.ESATTO,
            soglia_minima=0,
            prezzo_acquisto_cent=None,
        )


def test_unita_modificabile_se_l_ingrediente_e_appena_nato(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    ingrediente = crea_ingrediente(giacenza=0)
    aggiornato = magazzino.aggiorna_ingrediente(
        ingrediente.id,
        nome="Farina",
        unita=Unita.PZ,
        conteggio=TipoConteggio.ESATTO,
        soglia_minima=3,
        prezzo_acquisto_cent=150,
    )
    assert aggiornato.unita is Unita.PZ
    assert aggiornato.soglia_minima == 3
    assert aggiornato.prezzo_acquisto_cent == 150


def test_aggiornamento_con_nome_di_un_altro_ingrediente(
    magazzino: MagazzinoService, crea_ingrediente: Callable[..., Ingrediente]
) -> None:
    crea_ingrediente(nome="Farina")
    secondo = crea_ingrediente(nome="Lievito")
    with pytest.raises(ConflittoError):
        magazzino.aggiorna_ingrediente(
            secondo.id,
            nome="farina",
            unita=Unita.G,
            conteggio=TipoConteggio.ESATTO,
            soglia_minima=0,
            prezzo_acquisto_cent=None,
        )


def test_disattivazione_segnala_i_piatti_coinvolti(
    magazzino: MagazzinoService,
    menu: MenuService,
    crea_ingrediente: Callable[..., Ingrediente],
    crea_piatto: Callable[..., Piatto],
) -> None:
    ingrediente = crea_ingrediente(giacenza=1000)
    piatto = crea_piatto(nome="Pizza", ricetta={ingrediente.id: 250})
    coinvolti = magazzino.disattiva_ingrediente(ingrediente.id)
    assert [elemento.id for elemento in coinvolti] == [piatto.id]
    assert magazzino.elenca(solo_attivi=True) == []


def test_storico_di_un_ingrediente_inesistente(magazzino: MagazzinoService) -> None:
    with pytest.raises(NonTrovatoError):
        magazzino.storico(999)
