# Verifiche Docker e integrazione continua

[English version](ci.en.md) · [Manuale utente](manuale.md) · [Registro del collaudo](collaudo.md)

Questa guida descrive i controlli automatizzati di VZ Candy, dedicata alla CBDO485TWME/1-S con interfaccia 3D_DUAL. Consente di ripetere localmente gli stessi comandi della CI e di interpretarne i rapporti. Le prove hardware sono documentate nel registro del collaudo.

## Pipeline GitHub Actions

Il [workflow `CBDO verification`](../.github/workflows/test.yml) utilizza due matrici con `fail-fast: false`, per quattro job Docker indipendenti, oltre alla convalida Marketplace. Il permesso del token è limitato a `contents: read`. Le azioni di checkout e pubblicazione degli artefatti sono fissate per commit.

| Job | Ambiente | Controlli | Artefatto scaricabile |
| --- | --- | --- | --- |
| `Home Assistant 2026.12.3` | Core minimo, Python 3.14.10 per digest, [lock con hash](../docker/requirements-3.14.lock) | Dipendenze, Ruff, formato, ty, suite completa, benchmark del parser | `test-report-test` |
| `Home Assistant stable` | Ultima release stabile di Core [risolta a ogni esecuzione](https://github.com/home-assistant/core/releases/latest) | Stessi controlli sulla versione esatta di Core e `pytest-homeassistant` corrispondente | `test-report-test-stable` |
| `Integration hassfest` | Immagine ufficiale fissata per digest, Linux amd64 | Manifest e metadati dell’integrazione | `integration-report-hassfest` |
| `Integration runtime` | Immagine ufficiale Core 2026.12.3 fissata per digest | Avvii di Core, configurazione, rilettura e servizi reali con dispositivo HTTP simulato | `integration-report-runtime` |
| `Marketplace validation` | Azione ufficiale fissata per commit | Requisiti catalogo del repository pubblico | Log del job |

Gli eventi di avvio sono push su `main`, pull request, `workflow_dispatch` e la pianificazione del lunedì alle 05:27 UTC sul ramo predefinito. Ogni job Docker ha un rapporto distinto. La convalida Marketplace pubblica il risultato nei log GitHub. Se uno dei comandi di verifica fallisce, il job termina con errore e gli altri job proseguono. Il rapporto della matrice pytest viene avviato prima della risoluzione di Core e della build dell’immagine, così da raccogliere sia i log di queste fasi sia l’output dello script di verifica. Gli artefatti vengono salvati anche quando queste fasi falliscono, purché il file del rapporto sia stato generato. L’errore mantiene il job rosso con codice di uscita 1. Per errori di checkout, interruzioni del runner o problemi di caricamento degli artefatti, consulta i log del job.

I due ambienti pytest restano distinti anche quando la minima coincide con la stabile. L’immagine della minima installa le dipendenze fissate nel lock; quella della stabile le risolve in fase di build. Per i risultati storici registra data, versione effettivamente risolta e commit esaminato. I risultati GitHub del singolo commit vanno consultati nella relativa esecuzione.

## Verifiche prima della pubblicazione nel Marketplace

La predisposizione del repository comprende dominio indipendente `vz_candy`, metadata `hacs.json`, manifest con `issue_tracker`, licenza MIT, traduzioni e icone originali in `custom_components/vz_candy/brand/`. Il validatore Marketplace usa i dati pubblici di GitHub; Hassfest e le prove Docker verificano i file della revisione candidata.

Prima di richiedere l'inserimento nel catalogo pubblico:

1. Verifica sia la CI della revisione candidata sia la convalida Marketplace completa sul contenuto effettivamente pubblicato.
2. Verifica che la pagina GitHub esponga una descrizione, topic, Issues e licenza. Mantieni manifest e versione della release coerenti.
3. Pubblica una release GitHub completa dopo l'approvazione del maintainer e prova l'installazione da link in un'istanza isolata di Home Assistant.
4. Invia la candidatura al catalogo tramite `hacs/default` con collegamenti alle verifiche riuscite e alla release.

Il progetto è distribuibile come repository personalizzato. L’ammissione al catalogo pubblico è separata. Per i requisiti e il flusso di revisione consulta la [guida ufficiale del Marketplace](https://contributors.home-assistant.io/marketplace/guides/catalog/) e i [controlli di convalida](https://contributors.home-assistant.io/marketplace/reference/validation/). I nomi `hacs.json`, `hacs/default` e `hacs/action` restano quelli previsti dal Marketplace.

## Riprodurre la pipeline in locale

### Prerequisiti

- Copia Git della revisione da verificare, nella radice del repository.
- Docker Compose v2 e un motore Linux, eventualmente con emulazione amd64 per Hassfest.
- Python 3 sul computer di sviluppo per interrogare la versione stabile tramite la libreria standard.
- Connessione Internet durante la risoluzione della stabile, il download delle immagini e la prima build.

I container di verifica usano `network_mode: none` e montano i sorgenti in sola lettura. Usa una copia isolata del repository, senza montare la configurazione reale di Home Assistant o fornire chiavi e indirizzi della lavatrice.

### Comandi

Esegui questo blocco dalla radice del repository in una shell POSIX.

```sh
set -eu

docker compose build test
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14

HA_STABLE="$(python3 scripts/stable_version.py)"
export HA_STABLE
docker compose build test-stable
docker compose run --rm -T test-stable sh scripts/verify.sh "$HA_STABLE" 3.14

docker compose run --rm -T hassfest
docker compose run --rm -T runtime
```

Il [risolutore della stabile](../scripts/stable_version.py) legge [l’API delle release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release), rifiuta bozze, prerelease e versioni inferiori al minimo dichiarato. [Lo script di verifica](../scripts/verify.sh) controlla che Core, `pytest-homeassistant` e Python corrispondano alle versioni richieste; poi esegue nell’ordine `pip check`, Ruff, controllo del formato, ty, pytest e benchmark. Se Core richiede una nuova serie Python o manca il plugin della stessa versione, il job fallisce. Registra il risultato e verifica l’ambiente di conseguenza.

Entrambi i job eseguono il controllo di complessità McCabe di Ruff (`C901`). Il limite è 25 per il repository e 15 per tutte le funzioni di `custom_components/vz_candy/__init__.py` e `button.py`, incluse quelle che gestiscono le letture e preparano i comandi. Il superamento di uno dei limiti interrompe il job. I comandi di verifica riportati sopra applicano entrambe le soglie.

L’eccezione di ty sulle proprietà di Home Assistant è documentata in [pyproject.toml](../pyproject.toml). Il precaricamento di Home Assistant in [pytest.ini](../pytest.ini) evita conflitti fra plugin. Lo stesso file attiva `--cov-branch` e impone una copertura combinata minima del **99,50%** sulla suite completa di `custom_components.vz_candy`, anche eseguendo pytest direttamente.

### Regressioni mirate e copertura delle diramazioni

Per isolare un comportamento, ripeti lo stesso controllo su copie della revisione di partenza e della revisione candidata. I comandi seguenti eseguono una selezione mirata e disabilitano la copertura esclusivamente per quella selezione. Il controllo della suite completa mantiene il gate del 99,50%.

```sh
docker compose run --rm -T test python -m pytest --no-cov -p no:cacheprovider tests/test_quality_regressions.py
docker compose run --rm -T test python -m pytest --no-cov -p no:cacheprovider tests/test_parser_contract.py
```

Per ripetere i due controlli della CI con l’immagine minima già disponibile, esegui la suite completa tramite lo script condiviso.

```sh
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14
```

La copertura combinata divide la somma delle istruzioni e delle diramazioni eseguite per la somma di quelle misurate. Dopo pytest, [il controllo aggiuntivo della CI](../scripts/check_coverage.py) richiede almeno il **99,50%** sia sulla metrica combinata sia sulle sole istruzioni. Usa i conteggi esatti del rapporto JSON temporaneo e rifiuta una misurazione senza diramazioni. Un arrotondamento favorevole o un’alta copertura delle diramazioni non compensano una copertura insufficiente delle istruzioni. Se pytest termina con errore, il job si interrompe già a quel punto. I conteggi e l’esito sono disponibili nel rapporto testuale del job.

### Confrontare il contratto del parser tra due revisioni

[Lo script di confronto](../scripts/compare_parser_contract.py) genera un JSONL deterministico con 6.790 casi sintetici. Il file consente di confrontare le risposte decodificate e i rifiuti del parser sui medesimi input. La verifica riguarda il comportamento del codice, indipendentemente dal tempo di esecuzione.

Prepara due checkout isolati, `baseline` e `candidate`, nella stessa directory. Usa la stessa immagine Docker minima e fixture equivalenti. Copia nella base lo script della candidata per assicurarti che entrambe le versioni eseguano lo stesso confronto. Esegui i seguenti comandi dalla directory che contiene i due checkout.

```sh
cp candidate/scripts/compare_parser_contract.py baseline/scripts/
(cd baseline && docker compose run --rm -T test python -m scripts.compare_parser_contract) > parser-before.jsonl
(cd candidate && docker compose run --rm -T test python -m scripts.compare_parser_contract) > parser-after.jsonl
cmp parser-before.jsonl parser-after.jsonl
```

Il codice di uscita 0 di `cmp` conferma che i due file sono identici. Se compare una differenza, esamina l’input e il risultato corrispondenti prima di valutare la modifica. Conserva i due JSONL e gli identificativi delle revisioni. L’equivalenza dei casi sintetici costituisce un’evidenza di regressione del parser da integrare con la suite completa e il collaudo hardware.

## Misurare le prestazioni del parser

[Il benchmark](../scripts/benchmark_status.py), già incluso in `verify.sh`, misura tre operazioni su risposte sintetiche 3D_DUAL: decodifica dello stato, validazione e somma dei contatori, e l’esecuzione di entrambe. Per eseguirlo da solo usa il comando seguente.

```sh
docker compose run --rm -T test python -m scripts.benchmark_status
```

Per ciascuna operazione effettua un riscaldamento di 1.000 chiamate, sette serie temporizzate da 100.000 chiamate e un ulteriore passaggio di 1.000 chiamate con `tracemalloc`. Le asserzioni verificano anche i risultati del parser. Il rapporto JSON contiene i sette campioni temporali in microsecondi per operazione, la mediana e l’allocazione corrente e di picco rilevata da `tracemalloc`, in byte.

Per un confronto prima/dopo usa lo stesso script, la stessa fixture, l’immagine Docker minima identica, la stessa macchina e lo stesso numero di ripetizioni. Se lo script non è presente nella revisione di partenza, copialo in `scripts/` della copia isolata prima di ripetere la misura. Registra le revisioni e identifica le condizioni di misura; alterna esecuzioni della base e della candidata per limitare l’influenza di carico e temperatura del sistema. Confronta le mediane riportando anche tutti i campioni.

Il benchmark misura il costo del parser Python su dati sintetici e le allocazioni tracciate. Il tempo complessivo di polling, la memoria del processo e le prestazioni sulla macchina reale richiedono misure dedicate. Il tempo dipende dall’host. La CI registra i dati senza una soglia temporale assoluta.

## Matrice delle evidenze

| Ambito | Cosa viene provato | Limite |
| --- | --- | --- |
| [Configurazione](../tests/test_setup.py) | Inserimento, voce duplicata, modello, catalogo, blocco con Candy attiva, riconfigurazione | Configurazioni sintetiche |
| [Ciclo combinato](../tests/test_combined_cycle.py) | Servizi HA, comando atteso, rilettura di durata e ritardo, annullamento | Risposta del firmware simulata |
| [Scritture accodate](../tests/test_queued_writes.py) | Cambi di stato, scadenza, concorrenza, perdita della configurazione | Tempi controllati |
| [Ripristino orario](../tests/test_schedule_reload.py) | Ricaricamento breve, variazioni e annullamento | L’orario dopo un lungo arresto rimane una stima |
| [Telemetria](../tests/test_firmware.py) | Errori, timeout, contatori, valori mancanti, comandi rifiutati | Fixture e HTTP simulato |
| [Controllo esclusivo](../tests/test_control_conflict.py) | Conflitti in configurazione, all’avvio e nell’attesa di avvio e arresto | Voci HA di prova, indirizzi simulati |
| [Regressioni audit](../tests/test_quality_regressions.py) | Registri malformati, limite risposta HTTP, recupero contatori, rifiuto di scritture accodate, riprogrammazione, setup fallito, programmi a valori fissi, opzioni incompatibili, riservatezza | Fixture sintetiche |
| [Contratto del parser](../tests/test_parser_contract.py) | Forme numeriche valide e malformate, fase sconosciuta, contatori indipendenti e validazione delle risposte | Fixture sintetiche |
| [Runtime](../docker/check_ha_runtime.py) | Due avvii del Core minimo, configurazione temporanea, HTTP locale su loopback, servizi con attese reali, avvio ritardato e recupero dopo errori | Dispositivo simulato, frontend escluso |

Il runtime ufficiale parte da una configurazione vuota. Esegue il flusso di configurazione in sola lettura, poi usa un catalogo JSON sintetico in riconfigurazione e un server HTTP simulato. Il job mobile esegue la suite pytest sul Core risolto. Il rapporto locale documenta l’esecuzione locale. Hassfest verifica metadati e manifest. Il job Marketplace usa l’azione ufficiale `hacs/action` con il riferimento Git fissato e tutti i controlli abilitati. L’azione accede al repository GitHub e può valutare i file del ramo predefinito o della release pubblicata. Il suo wrapper richiama tuttora un’immagine con tag `main`, quindi la riproducibilità completa del validatore esterno non è garantita. Leggi il [registro del collaudo](collaudo.md) per i risultati della macchina reale.

## Verifica del pacchetto

Sulla minima la pipeline costruisce anche un wheel in una copia temporanea, con i backend già verificati e senza rete, quindi confronta il contenuto del componente con i file sorgente. Il pacchetto è una verifica tecnica locale e CI. La distribuzione Home Assistant resta documentata nel manuale.

```sh
docker compose run --rm -T test sh scripts/check_wheel.sh
```

## Controllo delle dipendenze

Il lock dei backend di build fissa setuptools 84.1.0 e wheel 0.46.2, aggiornamenti che correggono gli avvisi [GHSA-h35f-9h28-mq5c](https://github.com/advisories/GHSA-h35f-9h28-mq5c), [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w) e [GHSA-8rrh-rw8j-w5fx](https://github.com/advisories/GHSA-8rrh-rw8j-w5fx).

Per un controllo degli avvisi pubblici, esporta i nomi e le versioni dei pacchetti dai container con `python -m pip list --format=json` e interroga l’[API OSV](https://google.github.io/osv.dev/post-v1-querybatch/). La verifica del 25 dicembre 2026 ha segnalato anche orjson 3.13.0 e Pillow 13.0.0, entrambi fissati da Core 2026.12.3. La gestione di queste dipendenze compete a Home Assistant. La compatibilità viene valutata con i pacchetti esatti del Core. Gli avvisi identificano vulnerabilità delle versioni dei pacchetti e l’effettiva sfruttabilità attraverso VZ Candy richiede una verifica specifica. Conserva la data del controllo poiché gli avvisi possono cambiare nel tempo.
