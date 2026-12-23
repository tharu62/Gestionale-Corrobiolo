# Test BDD — impianto condiviso

Questa cartella contiene l'impianto per scrivere ed eseguire i test BDD del
gestionale con [behave](https://behave.readthedocs.io). È stato configurato
una volta sola: da qui in avanti ogni persona aggiunge il proprio file
`.feature` e il proprio file di step, senza toccare i file degli altri.

## Requisiti ed esecuzione

```bash
python -m pip install -r requirements-bdd.txt   # serve behave >= 1.3
behave                                           # tutti gli scenari
behave features/magazzino.feature                # una sola feature
behave --tags=framework                          # solo il controllo dell'impianto
behave --tags=-framework                         # tutto tranne quel controllo
behave --junit                                   # aggiunge i report XML in reports/junit
```

Due avvertenze pratiche:

- **behave va lanciato dalla radice del repository**, perché `behave.ini` e i
  percorsi sono relativi a quella.
- **non serve installare il pacchetto**: `features/environment.py` aggiunge
  `src/` alla `sys.path`. Se avete già fatto `pip install -e .` funziona
  comunque, e vale sempre il codice presente in `src/`.

## Com'è organizzata

```
behave.ini                      configurazione di behave
requirements-bdd.txt            dipendenze dei soli test BDD
features/
  environment.py                hook di behave: database e servizi per scenario
  framework.feature             controllo dell'impianto (tag @framework)
  <feature>.feature             gli scenari di ciascuno
  steps/
    common_steps.py             step comuni a tutte le feature
    framework_steps.py          step del solo controllo dell'impianto
    magazzino_steps.py          step della feature Magazzino
    menu_steps.py               step della feature Menu
    ordini_steps.py             step della feature Ordini
  supporto/
    ambiente.py                 costruzione del database e dei servizi
    mondo.py                    helper per eseguire operazioni e leggere lo stato
    orologio.py                 orologio deterministico
    tipi.py                     tipi personalizzati delle frasi (Euro, Unita, Conteggio)
```

Se le tre feature scelte non sono magazzino, menu e ordini, rinominate i tre
file di step di conseguenza: il nome del file non ha alcun effetto, conta solo
che ognuno abbia il suo.

## Cosa succede prima di ogni scenario

`environment.py` crea un database SQLite **in memoria**, vi applica lo schema
e costruisce i tre servizi riusando `costruisci_servizi` del punto di ingresso
dell'applicazione: gli scenari esercitano lo stesso cablaggio del programma
vero. A fine scenario la connessione si chiude e il database sparisce, quindi
ogni scenario parte pulito e l'ordine di esecuzione non conta.

Attributi disponibili nel `context` dentro gli step:

| Attributo | Contenuto |
|---|---|
| `context.magazzino`, `context.menu`, `context.ordini` | i tre servizi |
| `context.servizi` | il contenitore con tutti e tre |
| `context.conn` | la connessione SQLite dello scenario |
| `context.orologio` | orologio deterministico; `context.orologio.avanza(minutes=30)` |
| `context.ids_ingredienti`, `context.ids_piatti`, `context.ids_ordini` | nome usato nello scenario → id |
| `context.risultato` | valore restituito dall'ultima operazione eseguita con `esegui` |
| `context.errore` | eccezione di dominio dell'ultima operazione, o `None` |

Per ispezionare il database dopo un fallimento si può passare a un file
temporaneo: `GESTIONALE_BDD_DB=file behave`.

## Step già disponibili

Sono in `steps/common_steps.py` e valgono per tutte le feature. **Non
ridefiniteli nei vostri file**: behave tiene le frasi in un unico spazio
globale e due definizioni uguali fermano l'esecuzione con `AmbiguousStep`.

| Frase | Effetto |
|---|---|
| `Given un ingrediente "pomodoro" con 10 unita in magazzino` | crea l'ingrediente (PZ, conteggio esatto) con quella giacenza |
| `Given un ingrediente "birra" con 12 unita in magazzino e conteggio stimato` | come sopra, scegliendo `esatto`/`stimato` |
| `Given un ingrediente "farina" con 5000 unita in magazzino e soglia minima 1000` | come sopra, con soglia di riordino |
| `Given gli ingredienti:` + tabella | crea più ingredienti; colonne: `nome` (obbligatoria), `giacenza`, `unita`, `conteggio`, `soglia`, `prezzo` |
| `Given un piatto "pizza" a 8,50 euro` | crea il piatto (il prezzo arriva al servizio in centesimi) |
| `Given un piatto "pizza" che usa 2 unita di "pomodoro"` | crea il piatto se manca e aggiunge la riga di ricetta |
| `Given la ricetta di "pizza":` + tabella | righe di ricetta; colonne: `ingrediente`, `quantita` |
| `Given un ordine aperto al tavolo "7"` | apre un ordine e lo registra sotto quell'etichetta |
| `Then l'operazione va a buon fine` | l'ultima operazione non ha sollevato errori |
| `Then l'operazione fallisce con errore "magazzino insufficiente"` | tipi ammessi: `validazione`, `non trovato`, `conflitto`, `transizione non valida`, `magazzino insufficiente` |
| `Then il messaggio di errore contiene "scorte"` | confronto senza distinzione di maiuscole |
| `Then in magazzino restano 4 unita di "pomodoro"` | giacenza attesa dopo l'operazione |

I due step con tabella accettano la frase con e senza i due punti finali.

## Come si aggiunge uno step

Nel proprio file di step, due righe di impianto e la frase:

```python
from behave import then, when

from supporto.mondo import esegui, giacenza_di, id_ingrediente


@when('carico {quantita:d} unita di "{nome}"')
def step_carico(context, quantita, nome):
    esegui(context, context.magazzino.carico, id_ingrediente(context, nome), quantita)


@then('lo storico di "{nome}" contiene {numero:d} movimenti')
def step_storico(context, nome, numero):
    movimenti = context.magazzino.storico(id_ingrediente(context, nome))
    assert len(movimenti) == numero, f"Movimenti trovati: {len(movimenti)}"
```

Tre convenzioni che tengono gli scenari leggibili e i fallimenti diagnosticabili:

1. **Il *When* passa sempre da `esegui`.** Cattura solo le eccezioni di
   dominio e le mette in `context.errore`, così uno scenario che si aspetta un
   rifiuto arriva al *Then* invece di interrompersi. Gli errori di
   programmazione (un `TypeError`, un argomento sbagliato) restano scoperti e
   fanno fallire lo scenario, com'è giusto.
2. **Il *Then* controlla lo stato, non solo l'eccezione.** Dopo
   un'operazione rifiutata verificare anche che il magazzino sia rimasto
   invariato: è quello che la specifica chiede.
3. **Ogni `assert` porta il valore trovato nel messaggio.** Un fallimento
   deve dire "attese 4 unità, trovate 6", non limitarsi a `False is not True`.

Per i parametri delle frasi si usano i tipi di `parse`: `{nome}` (testo),
`{quantita:d}` (intero), più i tre tipi registrati dall'impianto —
`{prezzo:Euro}` (arriva in centesimi), `{unita:Unita}`, `{conteggio:Conteggio}`.

Le parole chiave Gherkin restano in inglese (`Feature`, `Scenario`, `Given`,
`When`, `Then`, `And`) e il testo degli step in italiano. Negli step evitiamo
le lettere accentate, come nel resto del codice.

## Numeri per la relazione

Il riepilogo finale di `behave` è già nel formato che serve alla relazione
(scenari passati, falliti, saltati). Per la consegna conviene eseguire
`behave --tags=-framework`, così il controllo dell'impianto non entra nel
conteggio degli scenari delle tre feature, e riportare il numero di scenari
oltre a quello degli step. Con `--junit` restano anche i file XML in
`reports/junit`, utili come allegato o per la pipeline.
