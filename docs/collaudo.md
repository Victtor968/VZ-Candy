# Registro di collaudo · VZ Candy CBDO485TWME/1-S

[English validation record](validation.en.md) · [Manuale utente](manuale.md) · [Riproduzione dei test](ci.md)

## Perimetro e cronologia

Questo registro raccoglie le prove documentate per il solo modello Candy CBDO485TWME/1-S con interfaccia `3D_DUAL`. I risultati riportati di seguito si riferiscono al collaudo del 25 dicembre 2026 e alle revisioni indicate. Queste prove precedono la release `v1.0.0` e la successiva copia di sviluppo. Per le istruzioni della copia di sviluppo consulta il [manuale](manuale.md).

| Evidenza del 25 dicembre 2026 | Esito |
| --- | --- |
| Laboratorio isolato | 390 test superati per ciascuna delle due configurazioni Docker, copertura istruzioni del 99,72%. |
| GitHub Actions, commit `3660731` | Minima, stabile e verifica di integrazione superate. |
| Installazione su Home Assistant per la macchina reale, codice `87ca433` | Configurazione verificata e 32 file del componente installato corrispondenti alla revisione validata. |
| Partenza ritardata | Special 49′ con Pronto stiro, ritardo confermato di 120 minuti e annullamento dalla plancia. |
| Ciclo completo | Rapido 30 con asciugatura temporizzata di 90 minuti, fino allo stato Finished e alla ricezione della notifica su iPhone. |
| Limiti del firmware emersi | Identificazione ambigua del programma con codice 4, stima iniziale del tempo inferiore alla durata osservata e richiesta di preparazione delle statistiche rifiutata. |

## 1. Verifiche software precedenti al collaudo fisico

### Laboratorio Docker isolato

| Controllo | Risultato storico |
| --- | --- |
| Home Assistant Core 2026.12.3, minima | 390 superati, 0 falliti, 0 saltati |
| Home Assistant Core 2026.12.3, stabile rilevata | 390 superati, 0 falliti, 0 saltati |
| Copertura istruzioni | 99,72%, soglia 99,50% |
| Ruff, formato, ty e pip check | Superati |
| Hassfest | Superato |
| Runtime ufficiale e configurazione indipendente | Superati con dispositivo simulato |

La minima e la stabile coincidevano in questa data. Le verifiche aggiuntive sulla protezione contro il doppio controllo hanno intercettato mutazioni intenzionali del codice introdotte in copie temporanee. Il laboratorio ha riprodotto i comportamenti software con un dispositivo simulato. La procedura per rieseguire queste verifiche è descritta nella [guida CI e Docker](ci.md).

## 2. Installazione e prove sulla macchina reale

### Ambiente del collaudo fisico storico

| Elemento | Configurazione verificata |
| --- | --- |
| Integrazione e versione | `vz_candy` 0.1.0 |
| Commit del codice installato durante il collaudo | `87ca433889334466307ed3ba1b654af2d25c0bb6` |
| Host | Raspberry Pi 4 con Home Assistant OS |
| Core e Python | Home Assistant Core 2026.12.3, Python 3.14.10 |
| Catalogo | 21 programmi e 73 ricette aggiuntive |
| Registrazione | 32 entità per un dispositivo |
| Installazione | Nuova installazione indipendente del 25 dicembre 2026 |

Prima del riavvio è stata eseguita la verifica della configurazione di Home Assistant. I 32 file del componente installato in quella data corrispondevano alla revisione validata.

### Programmazione e annullamento

| Verifica | Risultato osservato il 25 dicembre 2026 |
| --- | --- |
| Programma | Special 49′, lavaggio e asciugatura |
| Temperatura e centrifuga | 30 °C e 1.200 giri/min |
| Asciugatura | Pronto stiro confermata dal sensore e dal display |
| Ritardo | 120 minuti, display 02 |
| Durata stimata | 129 minuti comunicati dalla macchina a programmazione confermata |
| Orario programmato | 13:02 locale, rimasto fisso nelle letture successive |
| Annullamento dalla plancia | Stato Idle confermato, ritardo reale 0, anteprima 120 minuti |

L’utente ha eseguito entrambe le operazioni dalla nuova plancia. Dopo l’annullamento il dispositivo è tornato in attesa. I collegamenti delle due automazioni sono stati verificati con il loro caricamento. Già prima dell’installazione il firmware rifiutava la preparazione delle statistiche e i due sensori dei contatori risultavano sconosciuti.

### Ciclo completo Rapido 30 con asciugatura temporizzata

Il 25 dicembre 2026 alle 11:07 CET l’utente ha avviato Rapido 30 confermando 30 °C, 1.400 giri/min, asciugatura di 90 minuti e ritardo zero. La prima lettura confermata ha restituito 120 minuti complessivi, fase Wash e target `90_minutes`.

Durante il ciclo il sensore del programma ha visualizzato Rapid 14 con codice firmware 4, mentre la selezione pre-avvio era Rapido 30. La plancia di prova è stata aggiornata per presentare «Rapido · codice 4» e indicare la discrepanza. Durante la fase Drying i registri di temperatura e centrifuga sono tornati a zero, quindi la plancia è stata aggiornata per omettere questi due valori. Il rendering è stato verificato a 65 minuti residui e l’utente ha inviato la schermata seguente a 60 minuti. I pulsanti e le altre schede sono rimasti intatti.

![Plancia Lavatrice durante l’asciugatura con 60 minuti residui, controllo remoto attivo, avvio indisponibile e arresto disponibile. Il programma è identificato come Rapido con codice firmware 4, il target di asciugatura è 90 minuti.](images/plancia-asciugatura.jpg)

*Figura 1. Plancia reale del collaudo del 25 dicembre 2026. L’operazione è in corso e Candy riporta la fase Asciugatura. Il codice 4 è presentato esplicitamente perché il nome Rapid 14 segnalato dal sensore differisce da Rapido 30, selezionato dall’utente.*

### Cronologia e risultati del ciclo

| Verifica | Risultato |
| --- | --- |
| Prima lettura Running | 11:07:09 CET |
| Prima lettura Drying | 11:43:17 CET, 90 minuti residui |
| Raffreddamento | 13:07:37 CET, target `cooldown` e 11 minuti residui |
| Fine ciclo | 13:22:50 CET rilevati da HA, prima acquisizione Finished alle 13:23:01 |
| Durata osservata | 2 h 15 min 52 s fra le prime acquisizioni Running e Finished, circa 16 min oltre i 120 stimati iniziali |
| Tempo residuo finale | 0 minuti, stato Finished |
| Assorbimento | Picco rilevato 1.537,1 W durante il lavaggio, circa 3 W alla fine |
| Telemetria | 415 campioni complessivi, 407 dall’inizio alla fine, nessun errore di accesso API né campione non confermato durante il ciclo |
| Display fisico | L’utente ha confermato l’indicatore dei 90 minuti di asciugatura e la corrispondenza del tempo, inclusi 1 h 53 min |
| Automazione di notifica | Attivata da HA alle 13:22:50 CET, ricezione su iPhone confermata successivamente dall’utente |
| Contatori | Entrambi sconosciuti con `firmware_rejected`, anche dopo la fine del ciclo |

![Grafico del Rapido 30 con asciugatura di 90 minuti. Il tempo residuo scende da 120 a 0 minuti in circa 136 minuti trascorsi. L’assorbimento raggiunge circa 1.500 W nel lavaggio e alterna livelli intorno a 950 W e pause durante l’asciugatura, per ridursi nel raffreddamento finale.](images/ciclo-rapido-30.png)

*Figura 2. Tempo residuo riportato da Candy (in alto) e potenza misurata dalla presa (in basso), dall’inizio alla fine del ciclo. La linea verticale tratteggiata indica il punto di 120 minuti rispetto alla stima iniziale. Il ciclo è proseguito con il raffreddamento fino al completamento.*

Il campionamento è avvenuto circa ogni 20 secondi. Le bande del grafico rappresentano le fasi comunicate dal firmware, con il raffreddamento ricavato dal target. Dopo Ultimo risciacquo il firmware ha segnalato di nuovo Lavaggio, una discrepanza già osservata. Durante l’asciugatura l’assorbimento ha alternato valori intorno a 950 W e pause a potenza inferiore. Il raffreddamento ha mantenuto il tempo residuo a 1 minuto per alcuni minuti prima di Finished.

Dopo l’inizio del raffreddamento, la scheda della plancia è stata aggiornata per mostrare il target `cooldown` come raffreddamento segnalato da Candy. Il rendering è stato verificato durante il ciclo. La durata del programma e la fase provengono dal firmware. Il valore iniziale è quindi una stima e la sequenza delle fasi può differire dall’attività fisica.

Il ciclo combinato, il conto alla rovescia, la transizione in asciugatura, il raffreddamento, la fine del ciclo, l’attivazione dell’automazione e la ricezione della notifica su iPhone risultano verificati. La lettura delle statistiche resta un limite osservato del firmware. I dati grezzi del collaudo sono conservati localmente.

## 3. Prima verifica pubblica su GitHub Actions

La [pipeline pubblica del commit `3660731`](https://github.com/Victtor968/VZ-Candy/actions/runs/51776967723) è stata eseguita il 25 dicembre 2026. In quella esecuzione i job Home Assistant 2026.12.3, Home Assistant stable e integration si sono conclusi con successo. Entrambi i report scaricabili documentano 390 test superati e copertura del 99,72%, in Linux x86_64 con Core 2026.12.3. Il job integration comprendeva Hassfest e runtime simulato.

## 4. Validazione hardware della revisione ottimizzata

Il 25 dicembre è stata installata la revisione ottimizzata 3029921 con backup verificato e conservazione delle 32 entità. La prova Special 49′ con Pronto stiro e due ore di ritardo ha confermato 129 minuti, l'orario fisso e l'annullamento.

### Ciclo reale Rapido 14

L'utente ha avviato dalla plancia Rapido 14, solo lavaggio, 30 °C e 800 giri/min, ritardo 0 e target `no_dry`. La prima lettura Running confermata risale alle 18:38:25 CET. Alle 18:59:46 CET la lettura indicava Finished, fase End e tempo residuo 0. Nello stesso istante si è attivata l’automazione. La durata fra le letture è **21 min 20,9 s** rispetto ai 14 minuti iniziali stimati. L'utente ha confermato la ricezione della notifica.

Sono stati acquisiti 76 campioni complessivi, 64 durante il ciclo e 61 letture confermate distinte, senza errori API né campioni del ciclo non confermati. L'intervallo mediano fra le letture distinte campionate è stato circa 21 s (massimo 41,9 s). La sequenza riportata dal firmware è stata Wash, Rinse, Last rinse, Wash ed End. L'utente ha confermato che la fase nuovamente chiamata Wash corrispondeva fisicamente a scarico e distribuzione del carico. Il residuo è stato ricalcolato da 4 a 6 minuti e l'ultimo minuto è durato circa 3 min 09 s. La telemetria riporta fedelmente l'andamento della Candy. Il codice 255 è rimasto disponibile come valore di significato non confermato. I contatori erano ancora sconosciuti con stato `firmware_rejected`. Non risultano errori dell'integrazione al termine.

Il [campionamento della telemetria](evidence/2026-12-25-performance/hardware-samples.jsonl) riporta i tempi relativi alla prima lettura Running e i valori del dispositivo, senza identificativi delle entità o altre informazioni domestiche. I tempi di setup dell'integrazione sul Pi, esclusa l'attesa per le importazioni, sono stati 3,85 s (16,85 s compresa l'attesa di 13 s). La nota informativa del codice 4 della plancia spiega una discrepanza firmware già documentata. L'effettiva selezione del ciclo era Rapido 14 e `DryT` indicava assenza di asciugatura.

[Audit completo della candidata 3029921](audit.md).

## 5. Ciclo Special 49′ con partenza ritardata e Pronto stiro

Il 26 dicembre 2026 la revisione 6a41855 è stata collaudata sulla CBDO485TWME/1-S con Special 49′, lavaggio e asciugatura, 30 °C e 1.200 giri/min, Pronto stiro e due ore di ritardo. La macchina ha confermato 129 minuti stimati e una partenza alle 18:58, rimasta fissa durante l'attesa. Il proprietario ha confermato l'indicatore 02 e l'icona Pronto stiro. L'avvio automatico è stato osservato alle 18:58 e il termine alle 22:17. Durante l'asciugatura il firmware ha ricalcolato il tempo da 65 a 113 minuti. Il display fisico ha poi confermato i 48 minuti mostrati da Home Assistant. Il raffreddamento e la fine sono stati osservati. La traccia dell'automazione di notifica è terminata regolarmente e il proprietario ha poi confermato la ricezione su iPhone. È stato registrato un campione di telemetria indisponibile durante il lavaggio, recuperato alla lettura successiva.

Il [rapporto dettagliato del collaudo](evidence/2026-12-26-6a41855-special49/report.it.md) contiene la cronologia, 1.270 campioni delle 32 entità, 906 letture confermate distinte, 76 osservazioni delle schede della plancia, i limiti e le evidenze riproducibili.

## 6. Configurazione automatica sulla Candy reale

Il 30 dicembre 2026 la revisione `6557d98` ha trovato la lavatrice nella LAN in due ricerche successive, recuperato la chiave effettiva e scaricato e validato il catalogo simply-Fi (21 programmi e 73 ricette) al secondo tentativo di autenticazione. Il collaudo fisico è stato svolto dal Mac in sola lettura. Le verifiche Docker hanno superato 1.033 test per profilo, con copertura combinata del 100%. Il [verbale e le evidenze](evidence/2026-12-30-6557d98-onboarding/report.it.md) distinguono i risultati reali, i limiti e le prove con simulatore.

## 7. Riconoscimento centrifuga (2 gennaio 2027, versione 1.1.0)

La candidata è stata collaudata su Candy CBDO485TWME/1-S con Home Assistant 2026.12.4. Durante un ciclo Rapid 14 freddo, 1.000 giri/min impostati e senza asciugatura, il firmware ha comunicato Ultimo risciacquo (4), Lavaggio (2), Fine (5). L’integrazione ha dedotto la centrifuga, visualizzata correttamente su Mac e iPhone dopo l’aggiornamento della cache dell’app. L’utente ha osservato fisicamente centrifuga, termine e ricezione della notifica. Il codice originale è conservato; non viene misurata la velocità effettiva del motore. Un precedente ciclo Special 49′ con asciugatura ha confermato la stessa sequenza firmware, prima dell’installazione della candidata. Il riconoscimento del programma dedicato e lo scarico senza centrifuga sono verificati con test software.
