@framework
Feature: Impianto dei test BDD
  Controllo dell'impianto condiviso, non dei requisiti del gestionale:
  verifica che ogni scenario parta da un database vuoto, che i tre servizi
  siano istanziabili, che gli step comuni e i tipi personalizzati funzionino
  e che gli errori di dominio vengano catturati invece di interrompere lo
  scenario.

  Si esegue da solo con "behave --tags=framework" e si esclude dal
  conteggio della relazione con "behave --tags=-framework".

  Scenario: Ogni scenario parte da un database vuoto
    Then non esistono ingredienti in magazzino
    And non esistono piatti in menu
    And non esistono ordini

  Scenario: Gli step comuni preparano magazzino, menu e ordine
    Given un ingrediente "pomodoro" con 10 unita in magazzino
    And un piatto "pizza" a 8,50 euro
    And un piatto "pizza" che usa 2 unita di "pomodoro"
    And un ordine aperto al tavolo "7"
    When l'impianto invia un ordine di prova con 3 "pizza" al tavolo "7"
    Then l'operazione va a buon fine
    And in magazzino restano 4 unita di "pomodoro"

  Scenario: Lo scenario precedente non ha lasciato traccia
    Then non esistono ingredienti in magazzino
    And non esistono piatti in menu
    And non esistono ordini

  Scenario: Un errore di dominio viene catturato e non interrompe lo scenario
    When l'impianto esegue un'operazione rifiutata dal dominio
    Then l'operazione fallisce con errore "validazione"
    And il messaggio di errore contiene "quantita"

  Scenario: Le tabelle e i tipi personalizzati sono disponibili
    Given gli ingredienti
      | nome     | giacenza | unita | conteggio | soglia | prezzo |
      | farina   | 5000     | g     | esatto    | 1000   | 0,90   |
      | prosecco | 12       | pz    | stimato   | 4      | 3,50   |
    Then l'ingrediente "farina" ha giacenza 5000 e unita "G"
    And l'ingrediente "prosecco" ha conteggio "STIMATO" e soglia 4
