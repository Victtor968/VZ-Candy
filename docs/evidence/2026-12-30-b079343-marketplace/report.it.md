# Collaudo della prerelease VZ Candy 1.1.0rc1 tramite Marketplace

30 dicembre 2026 · revision `b079343f6c97b76710adedc231b2ae4ff706f0a0` · Home Assistant Core 2026.12.3 su Raspberry Pi 4 · Candy CBDO485TWME/1-S, interfaccia 3D_DUAL.

## Installazione pulita e configurazione reale

Il vecchio collegamento Marketplace ricordava l'ID del repository storico, incompatibile con il nuovo repository indipendente. Dopo la verifica in sola lettura dei dati e del codice Core, il Marketplace è stato ricaricato, il repository corretto aggiunto nuovamente e l'utente ha abilitato le prerelease. L'ID corretto `1511291627` è stato verificato anche dopo il riavvio di Core. L'utente ha eliminato la precedente voce dopo il backup; i 34 file del componente 1.0.0 sono stati spostati in una posizione reversibile. Il controllo della configurazione e il riavvio normale sono riusciti.

La 1.1.0rc1 è stata installata dal Marketplace dall'utente. Il Marketplace indica `installed=true` e `v1.1.0rc1`. Tutti i 42 file dell'integrazione installata coincidono byte per byte con l'archivio GitHub e la revisione collaudata. L'utente conferma di aver lasciato vuoti IP e chiave e di aver utilizzato ricerca LAN, recupero automatico della chiave e accesso simply-Fi direttamente in Home Assistant per scaricare il catalogo. Il modello, l'interfaccia, l'indirizzo e la chiave coincidono con la precedente configurazione. Il catalogo in modalità controllo completo contiene 21 programmi e 73 ricette. La normalizzazione del vecchio catalogo con il validatore attuale rende **identici** i due elenchi, con le stesse posizioni e nessun parametro di comando differente. Nessun campo di credenziali cloud è conservato nella nuova voce. Il solo dato di autenticazione necessario al protocollo locale rimane la chiave del dispositivo.

## Entità, plancia e risorse

Sono state ricreate 32 entità per una voce. Trenta ID coincidevano immediatamente. Due sensori temporali avevano ID rigenerati secondo le traduzioni italiane; sono stati rinominati attraverso il registro delle entità al precedente ID. Tutti i 32 ID coincidono ora con il backup. La configurazione della vista Lavatrice coincide byte per byte con la copia precedente. La sola risorsa Lovelace della lavatrice è stata aggiornata dall'URL locale storico al modulo distribuito `/vz_candy/dashboard/vz-candy-visual-v1.js`. I tre moduli frontend sono serviti dal Core con HTTP 200, MIME JavaScript e contenuto identico alla revisione GitHub. La vista è stata verificata in Chrome, inclusi i comandi e le schede energetiche già esistenti. Entrambe le automazioni Lavatrice risultano attive.

L'icona della scheda Marketplace usa il servizio pubblico Brands, che per `vz_candy` durante la verifica restituiva il segnaposto `icon not available`. Le immagini `brand/icon.png` e `brand/icon@2x.png` sono regolarmente incluse nella prerelease e l'icona locale è visibile nella pagina del dispositivo. Il catalogo pubblico è in attesa di ammissione (PR #17225).

## Programmazione e annullamento reale

L'utente ha selezionato Special 49′, lavaggio e asciugatura, 30 °C, 1.200 giri/min, Pronto stiro, 120 minuti di ritardo. Prima dell'avvio l'anteprima era 129 minuti, ritardo reale 0. Si è attesa una lettura fresca prima di autorizzare il pulsante. L'utente ha premuto Avvia dalla plancia e confermato 02 e l'icona Pronto stiro sul display fisico.

| Osservazione | Esito |
| --- | --- |
| Prima lettura programmata | 12:05:03 CET, Delayed start programmed, ritardo 120 minuti, target `iron_dry`, durata 129 minuti |
| Seconda lettura distinta | 12:05:24 CET, stessi parametri, partenza stabile alle 14:05:03 CET |
| Plancia reale | Partenza confermata 14:05, durata stimata 2 h 9 min, Pronto stiro e pulsante Annulla partenza |
| Annullamento dalla plancia | Confermato dall'utente, stato Idle e ritardo effettivo 0 dalla lettura delle 12:10:16 CET |
| Anteprima dopo l'annullamento | Plancia in attesa, 129 minuti stimati, 120 minuti esplicitamente come anteprima, Avvia nuovamente disponibile |
| Contatori | Entrambi sconosciuti con `firmware_rejected`, limite noto del firmware |
| Registri | Solo avvertenza standard relativa alle integrazioni personalizzate; nessun errore `vz_candy` nei log del periodo verificato |

La prova è terminata con la Candy ferma, senza partenza programmata. Nessun ciclo immediato è stato eseguito. La notifica di fine ciclo non è stata nuovamente provata su questa prerelease; le automazioni sono attive e la notifica è documentata nelle prove hardware precedenti. Il funzionamento senza Internet dopo la configurazione è verificato in laboratorio isolato; in questa sessione non sono state modificate le connessioni Internet del Raspberry.

[Metriche installazione](installation.json) · [Prima dell'avvio](before-start.json) · [Prima conferma](scheduled-first.json) · [Seconda conferma](scheduled-second.json) · [Annullamento](cancelled.json).
