# Collaudo reale Special 49′ con Pronto stiro

**26 dicembre 2026 · Candy CBDO485TWME/1-S · Home Assistant Core 2026.12.3 · revisione 6a41855**

## Esito

Il ciclo combinato è stato programmato dalla plancia Home Assistant, è partito automaticamente all'ora prevista e si è concluso con stato Terminato, fase Fine e 0 minuti. Sono state osservate l'asciugatura e la fase di raffreddamento. Il proprietario ha confermato sul display sia il ritardo 02 e l'icona Pronto stiro, sia la corrispondenza del tempo residuo di 48 minuti durante l'asciugatura. Il collaudo è stato effettuato senza interventi sulla produzione o invii di ulteriori comandi da parte del sistema diagnostico. L'automazione di notifica è risultata attivata alle 22:17:15 e la sua traccia si è conclusa regolarmente nell'azione di notifica dopo 0,510 s. Il proprietario ha successivamente confermato la ricezione su iPhone della notifica di fine ciclo, riferendo che era arrivata circa 20 minuti prima del suo messaggio. L'ora esatta di consegna non è stata misurata. La qualità fisica dell'asciugatura resta da confermare.

| Impostazione e riscontro | Valore |
| --- | --- |
| Programma | Special 49′, lavaggio e asciugatura |
| Temperatura e centrifuga selezionate e confermate | 30 °C e 1.200 giri/min |
| Target | Pronto stiro |
| Ritardo programmato | 120 min |
| Durata stimata prima dell'invio e dopo conferma | 129 min (2 h 9 min) |
| Orario di partenza confermato, invariato | 18:58:20 CET |
| Prima lettura Running confermata | 18:58:04 CET |
| Prima lettura Fine confermata | 22:17:15 CET |
| Tempo tra Running e Fine | 3 h 19 min 11 s |
| Differenza rispetto al primo orario di fine stimato (21:07:20) | +1 h 9 min 55 s |

Gli orari dei cambi di stato sono le prime letture del dispositivo acquisite, con la risoluzione del polling. Non indicano l'istante fisico esatto del cambio. La prima lettura Running precede l'orario stimato di circa 16 s.

## Cronologia

| Ora locale CET | Evento | Minuti residui o ritardo |
| --- | --- | --- |
| 16:57:42 | Attesa confermata, anteprima pronta e avvio disponibile | Ritardo reale 0, anteprima 120 |
| 16:58:05 | Invio comando rilevato, avvio e arresto indisponibili | Anteprima 129 |
| 16:58:20 | Prima lettura di partenza ritardata confermata, Pronto stiro | Ritardo 120, stima 129 |
| 17:28:05 | Registro di ritardo passato da due ore a un'ora. Partenza confermata ancora 18:58:20 | Ritardo 60 |
| 18:58:04 | Avvio automatico, fase Lavaggio | 129 |
| 19:22:58 | Un campione con entità indisponibili | Sconosciuto |
| 19:23:02 | Lettura successiva confermata, lavaggio ripreso in telemetria | 106 |
| 19:24:48 | Risciacquo, piccolo ricalcolo del residuo da 98 a 99 | 99 |
| 19:32:31 | Ultimo risciacquo | 94 |
| 19:37:04 | Fase nuovamente indicata come Lavaggio | 91 |
| 19:53:12 | Asciugatura, target Pronto stiro | 80 |
| 20:09:18 | Ricalcolo durante asciugatura, da 65 a 113 | 113 |
| 21:18:57 | Telemetria confermata e display fisico corrispondenti | 48 |
| 21:57:48 | Raffreddamento finale, target cooldown | 10 |
| 22:07 circa | Ultimo minuto visualizzato, mantenuto per circa 9 min 48 s | 1 |
| 22:17:15 | Terminato, Fine, automazione di notifica attivata | 0 |
| 22:18:16 | Seconda lettura Fine confermata | 0 |

Il firmware ha ricalcolato il tempo durante il ciclo e ha mantenuto visibile l'ultimo minuto durante il raffreddamento. Le letture di Home Assistant riflettono il tempo comunicato dalla Candy, compresa la verifica fisica dei 48 minuti. Il significato fisico della fase Lavaggio dopo l'ultimo risciacquo non è stato confermato per questo ciclo e non viene reinterpretato.

## Telemetria e affidabilità

Sono stati archiviati 1.270 campioni completi delle 32 entità VZ Candy esposte in Home Assistant, 1.263 campioni confermati con 906 timestamp di lettura distinti. I 788 campioni Running confermati comprendono 566 letture distinte. L'intervallo mediano del campionamento è 15,1 s. Il massimo durante il ciclo attivo è 27,3 s. Durante l'attesa c'è un intervallo massimo di 106,6 s nel file integrale dovuto al passaggio dalla prova di comando al monitoraggio esteso. In tale intervallo sono state osservate altre letture, in particolare la conferma alle 16:59:44, ma non costituiscono campioni integrali del file. I primi 13 campioni sono stati acquisiti prima di includere la presa, quindi non hanno il campo di potenza.

Sette campioni totali risultano non confermati. Sei riguardano il periodo prima e durante l'invio, uno riguarda l'indisponibilità del ciclo alle 19:22:58, recuperata al campionamento successivo (15,3 s dopo). Nessuna richiesta del lettore MCP è fallita. La breve indisponibilità è un'osservazione della piattaforma. Non è stato identificato il motivo a monte. I due contatori sono rimasti sconosciuti con indicazione firmware_rejected, come prima della prova.

La potenza della presa durante i campioni Running confermati ha raggiunto 1.450,9 W. All'avvio dell'asciugatura sono stati osservati valori tipici intorno a 900 W. Durante il raffreddamento l'assorbimento è sceso intorno a decine di watt e alla fine è tornato a 2,9 W. La presa è un indicatore indipendente dell'attività, con aggiornamenti propri. Non certifica la temperatura o l'umidità del bucato.

## Plancia

76 osservazioni delle due schede renderizzate. La plancia ha distinto l'anteprima dalla partenza confermata, ha mostrato una sola volta l'orario delle 18:58 e la durata di 2 h 9 min. Ha segnalato il programma e il target confermati, mantenuto indisponibile Avvia durante il ciclo e mostrato il raffreddamento. A fine ciclo ha mostrato Terminato, Fine e 0 min. La dicitura Arresto disponibile rimane a stato Finished, coerentemente con l'attuale condizione del pulsante di arresto. È un dettaglio di interfaccia da valutare separatamente. La prova non ha esercitato il pulsante Annulla partenza, perché il proprietario ha scelto di completare il ciclo.

## Riproduzione

Il file compresso [telemetry.jsonl.gz](telemetry.jsonl.gz) contiene gli stati e gli attributi esposti dalle entità HA, con gli identificativi delle entità pseudonimizzati. Il campionamento non è una cattura diretta dei pacchetti o di tutti i registri grezzi del firmware. [dashboard.jsonl](dashboard.jsonl) contiene il testo renderizzato. [observations.jsonl](observations.jsonl) contiene le conferme fisiche e le osservazioni dell'automazione. [events.csv](events.csv) e [summary.json](summary.json) sono generati da [analyze.py.txt](analyze.py.txt).

Dalla directory delle evidenze eseguire con Python 3 e senza accesso di rete.

```sh
shasum -a 256 -c SHA256SUMS
python3 -B analyze.py.txt
shasum -a 256 -c SHA256SUMS
```

Le prove hardware si riferiscono al commit 6a4185595b000836da96e3e00e236249ebfbde6f. I dati sono separati dai risultati simulati e non estendono la compatibilità a modelli diversi.
