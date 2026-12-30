# VZ Candy — collaudo reale dell'onboarding automatico

30 dicembre 2026. Base `80b40db`, correzione locale `6557d98ccf1a75ac0139b09697dfad4f71c206ac`, ramo `codex/cbdo-lan-live-validation`.

## Rete e dispositivo reale

- La lavatrice è stata accesa dal proprietario, con oblò chiuso e remoto attivo, ferma senza partenza programmata. Home Assistant ha confermato `Idle`, remoto attivo e tempo residuo 0.
- Rilevamento iniziale del container bridge senza risultati. La lettura diretta dalla rete bridge di Docker non ha raggiunto la lavatrice (timeout dopo circa 5,25 s). Anche la prova in rete host di Docker Desktop non è riuscita ad aprire la connessione. Dal Mac, invece, una lettura HTTP in sola lettura ha ottenuto HTTP 200, 788 byte, in circa 1,66 s.
- La risposta reale ha mostrato `MachMd=1`, `PrPh=0`, `DelVal=255`, `WiFiStatus=1`. Payload esadecimale cifrato, chiave XOR recuperata corrispondente alla configurazione effettiva. La latenza di circa 1,57–1,66 s superava il timeout iniziale di 1 s e quello di lettura di 0,6 s.
- Correzione del probe: 4 s complessivi, connessione 1 s, lettura 3,5 s e limite complessivo della ricerca 30 s. Le risposte confermate vengono conservate anche alla scadenza del tempo totale. I risultati vengono conservati in ordine deterministico e le richieste ancora in corso vengono annullate.
- Primo tentativo sull'ambiente Python temporaneo macOS con timeout corretto: nessun candidato. Il probe indirizzato ha poi confermato HTTP 200, decodifica e risposta valida in circa 1,56 s. Ricerca ripetuta sulla macchina stabile: 1 candidato, indirizzo configurato trovato, chiave coincidente, 8,03 s, remoto attivo e stato in attesa. La ricerca reale ha usato gli adapter del Mac nella sottorete direttamente collegata all'elettrodomestico, forniti al codice discovery senza alterare la sua logica HTTP; nessuna integrazione in produzione è stata installata, arrestata o modificata.

Una ulteriore ricerca indipendente, successiva all’autenticazione, ha ripetuto l’esito positivo: un candidato, chiave corrispondente e 8,03 s. La procedura ha utilizzato esclusivamente letture.

## Regressioni Docker dopo la correzione

Home Assistant 2026.12.3, Python 3.14.10: entrambi i profili locali minimo e stabile hanno superato 1.033 test, 0 falliti, 0 saltati. Copertura delle istruzioni 3.885/3.885, combinata 4.965/4.965, entrambe 100%. Due nuovi casi rispetto al commit precedente. Ruff, C901, format, ty, benchmark, verifica dipendenze, Hassfest (0 integrazioni non valide), wheel (37 file, 42 voci RECORD) e 9 verifiche del runtime ufficiale superati. Il runtime usa una lavatrice simulata su loopback, non la produzione.

## Accesso Simply-Fi

Il primo tentativo di autenticazione reale si è arrestato al passaggio `authorize`; nessun catalogo è stato scaricato. Le credenziali sono state digitate dal proprietario in un terminale locale con input nascosto e non sono incluse nel rapporto o nel repository. L'endpoint del progetto originale risulta invariato. Il secondo tentativo autorizzato ha scaricato e validato il catalogo effettivo della CBDO485TWME/1-S, interfaccia 3D_DUAL, con 21 programmi e 73 ricette. La chiave recuperata localmente corrispondeva a quella configurata e il catalogo era associato alla stessa chiave dall’API. Il confronto delle impronte con il catalogo esistente ha dato esito diverso. Applicando il validatore attuale al catalogo già installato sono cambiate 8 righe, con la rimozione di 8 campi `selector_position_dry` vuoti e di un campo `program_type` vuoto. Le quantità coincidono e il catalogo ricevuto è valido. L’esatta equivalenza dei contenuti non è stata dimostrata perché il catalogo scaricato non è stato conservato. Non è stato eseguito un terzo accesso.

## Vincoli

Nessun comando di avvio, arresto o programmazione è stato inviato alla Candy. Nessun dato di account, indirizzo reale, catalogo integrale o chiave è pubblicato nei rapporti. Durante il collaudo non sono stati eseguiti push, tag o release. Il collaudo ha confermato il recupero del catalogo reale. Il flusso completo di installazione, il funzionamento offline e i comandi sono stati verificati con l’ambiente Docker e fixtures; questa revisione non è stata installata sul Raspberry in questa sessione.

Per riprodurre le verifiche di laboratorio consulta la [guida CI](../../ci.md).
