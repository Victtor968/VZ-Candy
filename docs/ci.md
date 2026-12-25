# Verifica locale riproducibile

Dalla radice del nuovo repository, con Docker Compose v2 e un motore Linux, esegui i seguenti comandi. Per la prima build servono le immagini e i pacchetti o una cache locale completa. I test avvengono in container senza rete esterna, con il progetto montato in sola lettura. Non montare mai la configurazione reale di Home Assistant.

```sh
docker compose build test test-2025-10-4
docker compose run --rm -T test-2025-10-4 sh scripts/verify.sh 2025.10.4 3.13
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14
docker compose run --rm -T hassfest
docker compose run --rm -T runtime
```

Il [workflow locale](../.github/workflows/test.yml) definisce le due combinazioni su richiesta manuale o pull request. Non contiene operazioni di pubblicazione. [Lo script](../scripts/verify.sh) verifica le versioni installate, `pip check`, Ruff, la formattazione, ty sul componente e l’intera suite. La configurazione di ty documenta l’eccezione per le proprietà Home Assistant. [pytest.ini](../pytest.ini) impone il 99,50% delle istruzioni Python di `custom_components.vz_candy` nelle esecuzioni complete, incluso pytest lanciato a mano. Il risultato non misura i rami né il codice dei test. Il precaricamento di Home Assistant evita conflitti di importazione dei plugin. Per provare un solo scenario a scopo diagnostico si può eseguire il comando seguente. La soglia resta attiva e una selezione parziale può fallire per copertura insufficiente.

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
| [Confronto entità](../tests/test_migration.py) | Inventari sintetici e registro HA di prova | Nessuna migrazione reale |
| [Runtime](../docker/check_ha_runtime.py) | Due avvii del Core 2026.12.3, una configurazione temporanea, HTTP locale su loopback, servizi con attese reali, avvio ritardato e annullamento simulati | Nessun hardware, nessun frontend |

Le dipendenze di test effettive sono nei lock di [Docker](../docker) con hash e immagini base fissate per digest. Gli intervalli nei file requirements verificano la compatibilità. Cambiando versione ricreare i lock per le architetture destinatarie e provare entrambe le versioni. Il runtime ufficiale usa un’immagine distinta dai container pytest. Hassfest richiede Linux amd64 o emulazione. I controlli di HACS e le esecuzioni su GitHub restano fuori dal collaudo locale.
