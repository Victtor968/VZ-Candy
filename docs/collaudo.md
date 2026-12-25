# Collaudo · CBDO485TWME/1-S

## Revisione installata e ambiente

- Integrazione `vz_candy` 0.1.0, commit di codice `87ca433889334466307ed3ba1b654af2d25c0bb6`.
- Home Assistant OS su Raspberry Pi 4, Core 2026.12.3 e Python 3.14.10.
- Installazione indipendente del 25 dicembre 2026. Catalogo di 21 programmi e 73 ricette aggiuntive, 32 entità registrate per un dispositivo.
- La configurazione è stata verificata con Home Assistant prima del riavvio. I 32 file del componente installato corrispondono alla revisione validata.

## Laboratorio Docker

| Controllo | Risultato |
| --- | --- |
| Core 2026.12.3 minima | 390 superati, 0 falliti, 0 saltati |
| Core 2026.12.3 stabile rilevata | 390 superati, 0 falliti, 0 saltati |
| Copertura istruzioni | 99,72%, soglia 99,50% |
| Ruff, formato, ty e pip check | Superati |
| Hassfest | Superato |
| Runtime ufficiale e configurazione indipendente | Superati con dispositivo simulato |
| Linux amd64, minima e stabile | 390 test per servizio, copertura 99,72% |

La minima e la stabile coincidevano in questa data. Le verifiche aggiuntive sulla protezione contro il doppio controllo hanno rilevato le mutazioni intenzionali del codice in una copia temporanea. La guida alla riproduzione è in [CI e test Docker](ci.md).

## Prova reale di programmazione e annullamento

| Verifica | Risultato osservato il 25 dicembre 2026 |
| --- | --- |
| Programma | Special 49′, lavaggio e asciugatura |
| Temperatura e centrifuga | 30 °C e 1.200 giri/min |
| Asciugatura | Pronto stiro confermata dal sensore e dal display |
| Ritardo | 120 minuti, display 02 |
| Durata stimata | 129 minuti |
| Orario | 13:02 locale, rimasto fisso nelle letture successive |
| Annullamento dalla plancia | Stato Idle confermato, ritardo reale 0, anteprima 120 minuti |

Il dispositivo è tornato in attesa. L’utente ha eseguito entrambe le operazioni dalla nuova plancia. I due collegamenti delle automazioni sono stati verificati con il loro caricamento. Il firmware rifiutava già prima dell’installazione la preparazione delle statistiche, e i due sensori dei contatori risultavano sconosciuti.

## Ciclo completo del 25 dicembre 2026

Il ciclo Rapido 30 con asciugatura temporizzata è iniziato alle 11:07 CET del 25 dicembre 2026. L’utente ha confermato 30 °C, 1.400 giri/min, asciugatura di 90 minuti e ritardo zero. La prima lettura confermata ha restituito 120 minuti complessivi, fase Wash e target `90_minutes`.

Il sensore programma ha visualizzato Rapid 14 con codice firmware 4 durante il ciclo. La selezione pre-avvio era Rapido 30. La discrepanza resta nella documentazione del firmware.

La fase Drying è stata rilevata alle 11:43 CET, con 90 minuti residui. Durante l’asciugatura i registri di temperatura e centrifuga sono tornati a zero. La plancia di prova è stata aggiornata durante il ciclo per omettere questi valori e presentare il programma con il codice firmware ambiguo. Il rendering è stato verificato a 65 minuti residui e l’utente ha inviato una [schermata della plancia corretta](images/plancia-asciugatura.jpg) a 60 minuti. I pulsanti e le altre schede sono rimasti intatti.

### Risultato del ciclo

| Verifica | Risultato |
| --- | --- |
| Prima lettura Running | 11:07:09 CET |
| Prima lettura Drying | 11:43:17 CET, 90 minuti residui |
| Raffreddamento | 13:07:37 CET, target `cooldown` e 11 minuti residui |
| Fine ciclo | 13:22:50 CET rilevati da HA, prima acquisizione Finished alle 13:23:01 |
| Durata osservata | 2 h 15 min 52 s fra le due acquisizioni, circa 16 min oltre i 120 stimati iniziali |
| Tempo residuo finale | 0 minuti, stato Finished |
| Assorbimento | Picco rilevato 1.537,1 W durante lavaggio, circa 3 W alla fine |
| Telemetria | 415 campioni complessivi, 407 dall’inizio alla fine, nessun errore di accesso API né campione non confermato durante il ciclo |
| Display fisico | L’utente ha confermato l’indicatore dei 90 minuti di asciugatura e la corrispondenza del tempo, inclusi 1 h 53 min |
| Automazione di notifica | Attivata da HA alle 13:22:50 CET, ricezione su iPhone confermata successivamente dall’utente |
| Contatori | Entrambi sconosciuti con `firmware_rejected`, anche dopo la fine del ciclo |

![Andamento del tempo residuo e dell’assorbimento durante l’intero ciclo Rapido 30 con asciugatura di 90 minuti](images/ciclo-rapido-30.png)

Il campionamento è avvenuto circa ogni 20 secondi. Le bande del grafico rappresentano le fasi comunicate dal firmware, con il raffreddamento ricavato dal target. Dopo Ultimo risciacquo il firmware ha segnalato di nuovo Lavaggio, una discrepanza già osservata. Durante l’asciugatura l’assorbimento ha alternato valori intorno a 950 W e pause a potenza inferiore. Il raffreddamento ha mantenuto il tempo residuo a 1 minuto per alcuni minuti prima di Finished.

Dopo l’inizio del raffreddamento, la scheda della plancia è stata aggiornata per mostrare il target `cooldown` come raffreddamento segnalato da Candy. Il rendering è stato verificato durante il ciclo. La durata del programma e la fase provengono dal firmware, quindi il valore iniziale è una stima e la sequenza delle fasi può differire dall’attività fisica.

Il ciclo combinato, il countdown, la transizione in asciugatura, il raffreddamento, la fine del ciclo, l’attivazione dell’automazione e la ricezione della notifica su iPhone sono verificati. La lettura delle statistiche resta un limite del firmware. I dati grezzi del collaudo sono conservati localmente.

## Prima verifica GitHub Actions

Il repository indipendente ha eseguito la [pipeline pubblica del commit 3660731](https://github.com/Victtor968/VZ-Candy/actions/runs/51776967723) il 25 dicembre 2026. I job Home Assistant 2026.12.3, Home Assistant stable e integration sono tutti conclusi con successo. Entrambi i report scaricabili documentano 390 test superati e copertura del 99,72%, in Linux x86_64 con Core 2026.12.3. Il job integration comprende Hassfest e runtime simulato. Il codice installato sul Raspberry corrisponde a `87ca433`; le revisioni successive aggiornano documentazione, verifica del repository e CI.
