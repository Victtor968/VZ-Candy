# Verifiche Docker e integrazione continua

Il [workflow](../.github/workflows/test.yml) definisce due job di test indipendenti, con `fail-fast` disattivato, più un job per Hassfest e il runtime ufficiale. Gli eventi previsti sono push su main, pull request, avvio manuale e lunedì alle 05:27 UTC sul ramo predefinito. Il workflow richiede lettura dei contenuti. Ogni job della matrice salva il risultato delle verifiche e il rapporto di copertura come artefatto scaricabile della rispettiva esecuzione. Il fallimento delle verifiche rimane un errore del job.

| Canale | Risoluzione | Verifiche |
| --- | --- | --- |
| `test` | Core **2026.12.3**, Python 3.14.10 per digest e [lock con hash](../docker/requirements-3.14.lock) | Dipendenze, Ruff, formato, ty e intera suite |
| `test-stable` | [Ultima release stabile di Core](https://github.com/home-assistant/core/releases/latest) da GitHub a ogni esecuzione | Stessi controlli sulla versione esatta pubblicata e su `pytest-homeassistant` della stessa versione |
| `hassfest` e `runtime` | Immagini ufficiali bloccate per digest, runtime sulla minima | Manifest e metadati, due avvii di Core e simulazione HTTP locale |

I due job restano separati anche quando la minima coincide con la stabile. In questo caso vengono eseguiti due ambienti per una sola versione di Core. L’immagine della stabile risolve le dipendenze in fase di build e può differire dalla minima. Le dipendenze della minima sono fissate nel lock. La prima build può richiedere Internet. I container di test non hanno rete esterna e montano solo i sorgenti in lettura. Non montare la configurazione reale di Home Assistant.

## Riproduzione

Dalla radice del nuovo repository, con Docker Compose v2 e un motore Linux, esegui il blocco seguente in una shell POSIX. Per individuare la stabile si usa la libreria standard di Python sul computer di sviluppo.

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

Il [risolutore](../scripts/stable_version.py) legge [l’API delle release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release), esclude bozze e prerelease e rifiuta versioni più vecchie della minima. Se GitHub non risponde, il pacchetto di test corrispondente manca o la stabile richiede una nuova serie di Python, il controllo fallisce. In tal caso verificare l’errore e aggiornare l’ambiente, senza sostituire la stabile con il minimo. Per riprodurre una verifica passata annotare la versione risolta e l’immagine utilizzata.

[Lo script di verifica](../scripts/verify.sh) controlla le versioni di Core, del plugin e di Python, poi esegue `pip check`, Ruff, formattazione, ty sul componente e pytest. L’eccezione di ty sulle proprietà HA è documentata in `pyproject.toml`. [pytest.ini](../pytest.ini) mantiene la soglia del 99,50% sulle istruzioni di `custom_components.vz_candy`. Il precaricamento di Home Assistant evita conflitti fra plugin. Una selezione parziale può fallire per copertura insufficiente.

```sh
docker compose run --rm -T test python -m pytest -p no:cacheprovider tests/test_combined_cycle.py
```

## Cosa viene provato

| Prova | Evidenza | Limite |
| --- | --- | --- |
| [Configurazione](../tests/test_setup.py) | Inserimento, voce duplicata, modello, catalogo, blocco con Candy attiva, riconfigurazione | Configurazioni sintetiche |
| [Ciclo combinato](../tests/test_combined_cycle.py) | Servizi HA, comando atteso, rilettura di durata e ritardo, annullamento | Risposta del firmware simulata |
| [Scritture accodate](../tests/test_queued_writes.py) | Cambi di stato, scadenza, concorrenza e perdita della configurazione | Tempi controllati |
| [Ripristino orario](../tests/test_schedule_reload.py) | Ricaricamento breve con lo stesso programma, variazioni e annullamento | Nessuna promessa di precisione al minuto dopo un lungo arresto |
| [Telemetria](../tests/test_firmware.py) | Errori, timeout, contatori, valori mancanti, comandi rifiutati | Fixture e HTTP simulato |
| [Controllo esclusivo](../tests/test_control_conflict.py) | Conflitti in configurazione, all’avvio e durante l’attesa di avvio e arresto | Voci HA di prova, indirizzi simulati |
| [Regressioni audit](../tests/test_quality_regressions.py) | Registri malformati, limite risposta HTTP, recupero contatori, rifiuto di scritture accodate, riprogrammazione, setup fallito, programmi a valori fissi, opzioni incompatibili e riservatezza | Fixture sintetiche, nessun accesso all’hardware |
| [Runtime](../docker/check_ha_runtime.py) | Due avvii del Core 2026.12.3, una configurazione temporanea, HTTP locale su loopback, servizi con attese reali, avvio ritardato, annullamento e recupero dopo risposte HTTP anomale simulati | Nessun hardware, nessun frontend |

Il runtime ufficiale sulla minima parte con una configurazione vuota. Esegue il flusso di configurazione in sola lettura, poi usa un catalogo JSON sintetico in riconfigurazione e un server HTTP simulato. Il job mobile esegue la suite pytest con il Core selezionato. Hassfest richiede Linux amd64 o emulazione. Le verifiche remote di HACS e le esecuzioni su GitHub restano fuori dal collaudo Docker.

## Ripetere le verifiche di regressione

Per confrontare il comportamento prima e dopo una modifica, eseguire i test di regressione su copie isolate delle revisioni. Il comando seguente disabilita la misurazione della copertura esclusivamente per la selezione mirata.

```sh
docker compose run --rm -T test python -m pytest --no-cov -p no:cacheprovider tests/test_quality_regressions.py
```

Per misurare anche le diramazioni, eseguire l’intera suite aggiungendo `--cov-branch`. La soglia configurata in pytest resta attiva e viene applicata alla metrica combinata. Il rapporto distingue la copertura delle istruzioni da quella che include le diramazioni.

## Controllo delle dipendenze

Il lock dei backend di build fissa setuptools 84.1.0 e wheel 0.46.2, aggiornamenti che correggono gli avvisi [GHSA-h35f-9h28-mq5c](https://github.com/advisories/GHSA-h35f-9h28-mq5c), [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w) e [GHSA-8rrh-rw8j-w5fx](https://github.com/advisories/GHSA-8rrh-rw8j-w5fx).

Per il controllo degli avvisi pubblici si possono esportare i nomi e le versioni dei pacchetti dai container con `python -m pip list --format=json` e interrogare l’[API OSV](https://google.github.io/osv.dev/post-v1-querybatch/). La verifica del 25 dicembre 2026 ha segnalato anche orjson 3.13.0 e Pillow 13.0.0, entrambi fissati da Core 2026.12.3. La gestione di queste dipendenze compete a Home Assistant. La compatibilità del componente viene valutata con i pacchetti esatti del Core; gli avvisi non sono una dimostrazione di sfruttabilità attraverso VZ Candy.
