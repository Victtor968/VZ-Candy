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

## Ciclo completo in osservazione

Il ciclo Rapido 30 con asciugatura temporizzata è iniziato alle 11:07 CET del 25 dicembre 2026. Impostazioni confermate dall’utente: 30 °C, 1.400 giri/min, asciugatura di 90 minuti e ritardo zero. La prima lettura confermata ha restituito 120 minuti complessivi, fase Wash e target `90_minutes`.

Il sensore programma ha visualizzato Rapid 14 con codice firmware 4 durante il ciclo. La selezione pre-avvio era Rapido 30. La discrepanza resta nella documentazione del firmware.

La fase Drying è stata rilevata alle 11:43 CET, con 90 minuti residui. Durante l’asciugatura i registri di temperatura e centrifuga sono tornati a zero. La plancia di prova è stata aggiornata durante il ciclo per omettere questi valori e presentare il programma con il codice firmware ambiguo. Il rendering è stato verificato a 65 minuti residui e l’utente ha inviato una [schermata della plancia corretta](images/plancia-asciugatura.jpg) a 60 minuti. I pulsanti e le altre schede sono rimasti intatti.

L’osservazione prosegue. La conclusione del ciclo sarà riportata dopo la verifica della telemetria e dell’automazione di notifica.
