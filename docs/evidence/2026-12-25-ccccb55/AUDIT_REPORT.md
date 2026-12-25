# VZ Candy — revisione tecnica completa

> Rapporto storico di ccccb55. Gli script originali sono archiviati come file di testo; rinominarli con estensione .py per riprodurre le verifiche.

**25 dicembre 2026 · HA Code Auditor · 95,15/100**

## Esito e perimetro

La revisione candidata **`ccccb5556b778d2f68518774eefca1f83fdd53c9`** del ramo locale `codex/quality-audit-95` raggiunge il punteggio ponderato richiesto per la qualità tecnica del software. La valutazione applica i nove pesi della skill HA Code Auditor e include i risultati del collaudo hardware documentato della revisione precedentemente installata. Il giudizio di maturità software è **Release Candidate per il modello dedicato**, subordinato alla verifica hardware della nuova revisione e allo stato delle dipendenze vincolate dal Core prima della distribuzione.

Il progetto è l'integrazione indipendente `vz_candy`, dedicata alla Candy CBDO485TWME/1-S con interfaccia 3D_DUAL. La revisione di partenza è `19c0728eea6ba36a6239d7d51d34699a72adb1bc`. Il precedente rapporto del commit installato `87ca433` aveva assegnato 83,25/100 prima del collaudo completo sulla macchina. Il confronto numerico include quindi sia le correzioni di oggi sia le prove hardware e documentali sopravvenute.

Le verifiche sono avvenute in copie isolate del repository e in container Docker con rete esterna disabilitata durante i test e sorgenti montati in sola lettura. Le consultazioni di GitHub, PyPI e OSV riguardano metadati pubblici. Non è stato eseguito alcun ciclo sulla lavatrice reale durante questa revisione. Home Assistant in produzione e GitHub sono rimasti intatti.

## Risultati riproducibili

| Verifica | Base | Candidata |
| --- | ---: | ---: |
| Core 2026.12.3, suite completa | 390 superati | 419 superati |
| Core stabile, suite completa | — | 419 superati |
| Test falliti/saltati nella suite candidata | — | 0 / 0 per ambiente |
| Copertura istruzioni | 99,72% | **99,82%** |
| Copertura istruzioni e diramazioni | 98,35% | **98,61%** |
| Regressioni mirate | 27 falliti, 2 superati | **29 superati** |
| Mutazioni deliberate intercettate | — | **5/5** |
| Ruff, formattazione, ty, pip check | superati | superati in entrambi gli ambienti |
| Hassfest | storico verde | 1 integrazione valida, 0 invalide |
| Core ufficiale con trasporto HTTP reale su loopback | collaudo precedente | superato |

Il risolutore ufficiale della stabile ha restituito 2026.12.3. I due job locali usano immagini distinte con Python 3.14.10 su Linux ARM64. Hassfest usa Linux AMD64. I rapporti [minima](full-after.txt), [stabile](stable-after.txt) e [runtime](runtime.txt) registrano gli esiti reali. La configurazione impone già il 99,50% di copertura delle istruzioni; nessuna soglia è stata ridotta. La prova supplementare con `--cov-branch` ha registrato 419 test superati e uscita 1 perché la metrica combinata del 98,61% è inferiore alla soglia del 99,50%. Il progresso rispetto al 98,35% iniziale è di 0,26 punti. Restano sei istruzioni non eseguite e 52 diramazioni parzialmente coperte.

Tutti i 390 test originali sono presenti e conservati senza modifiche. I 29 casi aggiuntivi sono nella suite `tests/test_quality_regressions.py`. Le 26 prove su difetti e la prova negativa con un rifiuto sul controllo sbagliato spiegano i 27 fallimenti della base. Le due prove già verdi verificano la conservazione dei vincoli. Per la sola selezione mirata è stata usata l'opzione `--no-cov`, con il gate mantenuto nelle esecuzioni complete. Ogni mutazione è stata eseguita in una copia distinta della revisione e ha prodotto fallimenti di asserzione; il codice mutato è rimasto fuori dalla revisione candidata.

## Rilievi riprodotti e correzioni

| ID | Gravità | Causa e modifica | Evidenza |
| --- | --- | --- | --- |
| 1 | Alta | `client/model.py:32` e parser di stato — valori numerici frazionari, booleani o negativi potevano diventare registri apparentemente validi. La lettura valida solo codici interi e intervalli dei registri critici; una risposta anomala non rinnova la freschezza. | 7 valori malformati riprodotti; prova aggiuntiva nel Core ufficiale, mutazione intercettata |
| 2 | Alta | `remote_button.py:107` — il programma poteva cambiare mentre lo Stop era accodato. Il controllo finale usa il codice programma acquisito all'ammissione del comando. | Test di concorrenza sul servizio HA, zero richieste di scrittura; mutazione intercettata |
| 3 | Alta | `button.py:372,377` — il valore 255 del limite di programma indica impostazione fissa. Il controllo poteva respingere un programma Rapido col valore di centrifuga predefinito. Il comando usa i valori di catalogo e rifiuta sovrascritture incompatibili. | Avvio simulato riuscito, selettori indisponibili, quadro parametri corretto; due prove negative |
| 4 | Alta | `button.py:328,441` — stati locali obsoleti delle opzioni potevano aggiungere vapore o maschere di opzioni incompatibili. Il costruttore verifica le opzioni manuali dei programmi standard e delle ricette aggiuntive rispetto al catalogo. | Rifiuto e nessuna scrittura in tre casi, ricetta con maschera supportata mantiene OptMsk=17 |
| 5 | Media | `client/model.py:575,588`, `helpers.py:117` e `__init__.py:441` — contatori malformati o singoli subtotali in regressione potevano sostituire i valori confermati; un ripristino parziale poteva fabbricare zeri e il ripristino tardivo poteva perdersi. Ogni contatore confermato è protetto e gli attributi sconosciuti rimangono tali. | Tre prove di statistiche malformate/regressive, quattro ripristini parziali, ripristino tardivo seguito da rifiuto, mutazione intercettata |
| 6 | Media | `status_coordinator.py:68` — una riprogrammazione esterna durante un ritardo poteva mantenere un orario vecchio. Si ricalcola l'ancora se cambia la selezione o aumenta il ritardo, preservando la stima durante il normale decremento in ore. | Riprogrammazione e countdown simulati; test preesistenti di annullamento e ripristino superati |
| 7 | Media | `__init__.py:313,577` — in caso di fallimento della configurazione delle piattaforme potevano rimanere runtime e listener. La pulizia viene registrata con il ciclo di vita della config entry e riutilizzata allo scaricamento. | Errore di setup indotto e registro runtime liberato; riavvio e riconfigurazione nel Core ufficiale |
| 8 | Media | `client/__init__.py:107` — le risposte HTTP potevano essere lette senza limite; ora le risposte dei registri sono limitate a 64 KiB, anche in streaming. | Status e conferma di comando sovradimensionati rifiutati, recupero su vero HTTP locale, mutazione intercettata |
| 9 | Media | `client/washer_start_diagnostics.py:17`, `remote_button.py` — valori non numerici e cause di eccezioni di trasporto potevano comparire nei log. La diagnostica usa valori numerici limitati e i messaggi di trasporto sono sanificati. | Due prove con valori sentinella sintetici, una verifica del traceback |
| 10 | Media | `docker/build-backends.lock` — la consultazione OSV ha rilevato avvisi per setuptools 80.9.0 e wheel 0.45.1. I backend sono ora 84.1.0 e 0.46.2, con hash PyPI ufficiali. | Nuova build Docker completata e nuova scansione OSV senza segnalazioni per questi backend |

I rilievi sul comportamento sono documentati in [regressions-before.txt](regressions-before.txt) e [regressions-after.txt](regressions-after.txt). Le prove negative indipendenti dalle esecuzioni complete sono riportate in [mutations.txt](mutations.txt).

## Effettiva integrazione Home Assistant e dispositivo

Il Core ufficiale 2026.12.3 è stato avviato due volte con configurazione temporanea, server HTTP sintetico su loopback, registri e servizi HA reali. Ha verificato configurazione, identificativi di entità, lettura 14→0 minuti, errore 255, recupero dopo NO GET, conservazione dei contatori prima del rifiuto di preparazione, scaricamento, ripartenza, riconfigurazione, partenza Special 49 con DryT=3 e RemTime=129 e annullamento del ritardo. La prova è stata ampliata con risposta sovradimensionata e telemetria malformata, seguite da un ritorno confermato alla disponibilità senza ulteriori scritture. Il codice del componente e dello script di runtime sono identici tra `0506b55` e `ccccb55`; il secondo commit aggiunge soltanto due test.

La prova fisica del 25 dicembre è riferita alla revisione produttiva precedente. Per il ciclo Rapido 30 con asciugatura 90 minuti a 30 °C e 1.400 giri/min sono stati raccolti 415 campioni complessivi, con 407 campioni fra avvio e fine; durata osservata 2 h 15 min 52 s, transizione reale in asciugatura, raffreddamento, Fine ciclo, residuo zero e attivazione dell'automazione alle 13:22:50. L'utente ha successivamente confermato la ricezione su iPhone. Il verbale del repository è stato aggiornato con tale conferma. La discrepanza del nome Rapido 30/Rapid 14 con codice 4 e il rifiuto di preparazione delle statistiche restano documentati come limiti firmware. La verifica del nuovo commit sulla macchina reale è ancora da effettuare.

## Sicurezza e compatibilità

La revisione mantiene il dominio dedicato, la modalità di sola lettura predefinita, la restrizione agli IPv4 privati, il rifiuto dei redirect, il blocco del doppio controllo riconoscibile nella stessa istanza e la serializzazione delle richieste. Il collaudo riproduce le protezioni degli avvii accodati, delle statistiche, dei rifiuti HTTP 200 e della partenza ritardata. Il protocollo usa HTTP locale e XOR; l'identità di rete e la conferma fisica dipendono dalla rete domestica e dai limiti del firmware. Le risposte vuote previste dal protocollo richiedono comunque riscontro nella telemetria successiva. Le verifiche di riservatezza hanno utilizzato dati fittizi.

La [scansione OSV iniziale](osv.txt) ha consultato 153 coppie pubbliche nome/versione e trovato quattro coppie segnalate. La [scansione dopo la ricostruzione](osv-after.txt) ne rileva due: orjson 3.13.0 e Pillow 13.0.0. Entrambi sono fissati esattamente da Home Assistant 2026.12.3, come dimostra [la verifica dei vincoli installati](dependency-constraints.txt). Il componente usa la libreria JSON standard. La presenza dei pacchetti nel Core rappresenta un rischio di dipendenza da seguire e la sfruttabilità attraverso questa integrazione non è stata dimostrata. I backend di sviluppo sono stati corretti senza alterare i pacchetti imposti dal Core. Gli avvisi pubblici e i relativi fix sono elencati in [osv-details.txt](osv-details.txt). I 25 avvisi pytest provengono da backoff (API asyncio deprecata in preparazione a Python 3.16) e da HA/aiohttp. Il target verificato rimane Python 3.14.

I controlli HA usano le linee guida ufficiali di [Quality Scale](https://contributors.home-assistant.io/core/quality-scale/rules/), [gestione delle config entry](https://contributors.home-assistant.io/core/integrations/config-entries/), [fallimenti di setup](https://contributors.home-assistant.io/core/integrations/setup-failures/), [coordinamento delle letture](https://contributors.home-assistant.io/core/integrations/fetching-data/) e [sicurezza](https://contributors.home-assistant.io/security/guides/integrations/). La verifica del file HACS e della sua coerenza con il manifest è inclusa nei test di repository. La CI pubblica del commit precedente era verde. Il nuovo commit è locale, quindi il workflow remoto e la validazione HACS remota non sono ancora eseguiti su di esso.

## Prestazioni e documentazione

Il benchmark riproducibile [benchmark_status.py](benchmark_status.py.txt) su una fixture sintetica misura la decodifica di stato e statistiche, inclusa la nuova validazione. Cinque serie da 20.000 operazioni per revisione, dopo riscaldamento. La mediana passa da 4,71 a 6,87 μs per operazione e il picco di allocazioni Python tracciate resta 1.680 byte. Il costo dei controlli aggiuntivi è 2,16 μs nel laboratorio. La misura riguarda il parser nel container ARM64 e il ciclo fisico precedente documenta la regolarità della telemetria. Il profilo CPU, memoria e latenza della nuova revisione sul Raspberry resta da misurare.

Sono stati verificati sette documenti, 43 collegamenti locali e tre riferimenti a immagini. Il manuale documenta i campi fissi di programma, le opzioni incompatibili, la riprogrammazione del ritardo e i limiti del firmware. La guida CI esplicita le prove di regressione, la copertura delle diramazioni, la convalida HTTP e gli avvisi di dipendenza. Il dominio, la provenienza MIT e il perimetro CBDO sono coerenti tra README italiano, inglese e manifest.

## Valutazione ponderata HA Code Auditor

| Categoria | Peso | Voto / 10 | Punti / 100 | Motivazione e limite |
| --- | ---: | ---: | ---: | --- |
| Architettura | 10% | 9,5 | 9,50 | Modello unico, dominio indipendente, config flow, profilo, coordinatore, codec, trasporto e statistiche con responsabilità delineate. Pulizia del runtime verificata. Alcuni moduli delle entità sono voluminosi. |
| Qualità del codice | 10% | 9,5 | 9,50 | Ruff, format, ty, pip check, diff check e 99,82% delle istruzioni. Validazione mirata e contatori opzionali espliciti. Sei istruzioni non eseguite e deprecazioni di libreria. |
| Funzionalità | 15% | 9,6 | 14,40 | Verifica end-to-end con Core, 29 casi aggiuntivi, ciclo reale precedente completato con notifica iPhone, protezioni e programmazione confermate. Il candidato richiede ancora verifica fisica. |
| Affidabilità | 15% | 9,6 | 14,40 | Timeout, rifiuti, risposte malformate, ripristino dopo errori, riprogrammazione, contatori e concorrenza provati. Restano ambiguità firmware e granularità oraria. |
| Sicurezza | 15% | 9,2 | 13,80 | Read-only di default, IPv4 vincolati, nessun redirect, guardie pre-scrittura, risposta limitata e sanitizzazione. Audit dipendenze con backend corretti; due pacchetti vincolati dal Core e limiti del protocollo locale restano aperti. |
| Qualità test | 15% | 9,8 | 14,70 | 419 test su due immagini, originali integri, 27 casi che falliscono sulla base e cinque mutazioni intercettate. Runtime vero e prove di scenario. La copertura combinata è 98,61%, con gate combinato non superato. |
| Conformità HA | 10% | 9,5 | 9,50 | Manifest, confine minimo, Core ufficiale, setup, unload, reconfigure, registri, diagnostica e Hassfest verificati. HACS remoto e nuova CI pubblica da eseguire. |
| Prestazioni | 5% | 9,1 | 4,55 | Benchmark prima/dopo, limite di risposta, serializzazione, poll misurati durante il ciclo reale precedente e attese reali nel simulatore. Profilazione nuova revisione sul Pi mancante. |
| Documentazione | 5% | 9,6 | 4,80 | Perimetro e provenienza espliciti, guida bilingue di ingresso, immagini di collaudo, comandi riproducibili e conferma iPhone registrata. Manuale principale in italiano e prove hardware del nuovo commit da integrare. |
| **Totale** | **100%** | | **95,15** | Tutte le categorie valutate con evidenze e limiti espliciti. |

Il [calcolo deterministico](score.json) applica i pesi ufficiali della skill ai [voti motivati](ratings.json). Si tratta di una valutazione tecnica ponderata, distinta dalla copertura e dalla certificazione di pubblicazione. Il collaudo software ha raggiunto il traguardo; la qualificazione definitiva dell'installazione in produzione richiede le prove fisiche del candidato.

## Riproduzione

Dalla radice del commit candidato, con Docker Compose v2 e le copie locali delle immagini:

```sh
set -eu
export HA_STABLE=2026.12.3
docker compose build test test-stable
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14
docker compose run --rm -T test-stable sh scripts/verify.sh "$HA_STABLE" 3.14
docker compose run --rm -T hassfest
docker compose run --rm -T runtime
```

Per riprodurre le 29 sonde, applicare `tests/test_quality_regressions.py` come file aggiuntivo a una copia isolata della base, quindi eseguire sia sulla base sia sul candidato:

```sh
docker compose run --rm -T test python -m pytest -q --no-cov -p no:cacheprovider --show-capture=no --tb=short tests/test_quality_regressions.py
```

Per la copertura delle diramazioni aggiungere `--cov-branch` alla suite intera, preservando le soglie. Per le mutazioni, in copie diverse sostituire rispettivamente la chiave Dry con Option nel costruttore, la verifica del programma nello Stop con una condizione sempre falsa, la guardia contro regressioni dei contatori con una condizione sempre falsa, il limite di risposta da 64 KiB a 1 MiB e il controllo del tipo intero con accettazione di int e float. Eseguire i test specificati in [mutations.txt](mutations.txt) per osservare i fallimenti. Le mutazioni non fanno parte del bundle.

L'audit OSV si può ripetere con [osv_scan.py](osv_scan.py.txt) e gli inventari pubblici dei pacchetti dei container, ottenuti con `python -m pip list --format=json`. Per misurare le prestazioni, copiare il benchmark nella radice di ciascuna copia e usare `docker compose run --rm -T test python benchmark_status.py`. Il calcolo del punteggio si ripete con `python3 scripts/score.py - < ratings.json` dalla directory della skill.

Il [riepilogo delle esecuzioni](results.txt), gli [identificativi Docker](images.txt), i [checksum dei sorgenti](SOURCES.sha256) e `AUDIT.sha256` permettono di verificare la corrispondenza delle evidenze. Eseguire `shasum -a 256 -c AUDIT.sha256` dalla directory del rapporto e `shasum -a 256 -c /percorso/SOURCES.sha256` dalla radice della revisione candidata.

## Prima della distribuzione

- Autorizzare separatamente il backup verificato e il collaudo del commit candidato sul Raspberry, con programmazione ritardata, annullamento, avvio di un programma Rapido a valori fissi, telemetria e contatori, seguito da un ciclo combinato completo e nuova conferma della notifica.
- Rieseguire la CI remota e i controlli HACS applicabili quando sarà autorizzata la pubblicazione.
- Monitorare gli avvisi orjson e Pillow e la versione stabile del Core; rieseguire la matrice quando Home Assistant pubblicherà pacchetti corretti. Conservare il limite di copertura esistente e continuare a ridurre le diramazioni parziali tramite casi pertinenti.

Il ramo e il bundle sono pronti per la revisione tecnica locale. È richiesto il consenso dell'utente prima di installare una nuova revisione in produzione.
