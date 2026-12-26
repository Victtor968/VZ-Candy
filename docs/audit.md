# Audit tecnico · VZ Candy CBDO485TWME/1-S

[English audit report](audit.en.md) · [Registro del collaudo](collaudo.md) · [CI e Docker](ci.md)

## Perimetro

Revisione del 25 dicembre 2026 con HA Code Auditor. L'integrazione indipendente `vz_candy` è dedicata alla Candy CBDO485TWME/1-S con interfaccia 3D_DUAL. Home Assistant Core 2026.12.3 è il requisito minimo e risultava anche la release stabile al momento delle verifiche. La revisione tecnica di riferimento è [`3029921`](https://github.com/Victtor968/VZ-Candy/commit/302992197806afbd425988f478122fda9381a491), confrontata con `ccccb55`. I test dei componenti sono stati effettuati con sorgenti in sola lettura e rete disattivata nei container.

Il [rapporto storico di ccccb55](evidence/2026-12-25-ccccb55/AUDIT_REPORT.md) documenta il precedente risultato di **95,15/100**, con 419 test, 99,82% di copertura delle istruzioni e le relative evidenze. È archiviato con l'esatto perimetro di allora.

> **Rapporto storico.** Risultati, punteggi e prove sulla macchina riguardano le revisioni indicate. Per verificare la copia di sviluppo segui la [guida CI](ci.md).

### Verificare gli archivi

Nel rapporto storico di `ccccb55` il riferimento a `AUDIT.sha256` va letto come [SHA256SUMS](evidence/2026-12-25-ccccb55/SHA256SUMS). Il [secondo archivio](evidence/2026-12-25-performance/SHA256SUMS) ha il proprio elenco. Dalla radice del repository verifica separatamente i due archivi originali.

```sh
set -eu
(cd docs/evidence/2026-12-25-ccccb55 && shasum -a 256 -c SHA256SUMS)
(cd docs/evidence/2026-12-25-performance && shasum -a 256 -c SHA256SUMS)
```

Per verificare anche gli 82 [file sorgente di ccccb55](evidence/2026-12-25-ccccb55/SOURCES.sha256), apri una copia pulita del commit `ccccb55` ed esegui dalla sua radice `shasum -a 256 -c /percorso/assoluto/SOURCES.sha256` sostituendo il percorso con quello dell’elenco originale. Le revisioni successive contengono file diversi.

## Risultati dell'ottimizzazione

L'ottimizzazione decodifica e convalida i registri critici una volta sola. Conserva il controllo dei tipi, dei valori numerici e degli intervalli, il rifiuto delle fasi sconosciute per i comandi e il trattamento dei valori sentinella. La ricerca degli stati validi usa una cache limitata alle corrispondenze degli enum. Valori sconosciuti respinti non entrano nella cache. Il parser delle statistiche usa una singola aggregazione per gruppo, mantenendo la validazione dei contatori prima dell'uso.

| Operazione sintetica | Prima (µs) | Dopo (µs) | Riduzione |
| --- | ---: | ---: | ---: |
| Decodifica stato | 5,109 | 2,242 | 56,1% |
| Convalida e aggregazione statistiche | 1,461 | 0,682 | 53,3% |
| Entrambe | 6,872 | 3,028 | 55,9% |
| Statistiche con 38 registri sintetici (inclusi 21 contatori Program ignorati) | 5,998 | 3,115 | 48,1% |

Il confronto è stato eseguito nella stessa immagine Docker minima Linux ARM64, Python 3.14.10, alternando base e candidata (due esecuzioni per ciascuna). Ogni esecuzione contiene sette campioni su 100.000 operazioni per scenario, preceduti da 1.000 chiamate di warm-up. Il picco di allocazioni Python tracciate per lo stato passa da 1.680 a 1.704 byte. Nelle statistiche passa da 472 a 184 byte, con zero byte correnti tracciati al termine. Le misure sono del parser e non rappresentano tempi di risposta o consumo CPU del Raspberry. Il [benchmark supplementare dei contatori completi](evidence/2026-12-25-performance/benchmark_full_counters.py.txt) usa lo stesso metodo, include tutti i contatori riconosciuti e 21 registri ignorati, ed è conservato come script di testo da copiare con estensione .py.

Il [benchmark riproducibile](../scripts/benchmark_status.py), i [campioni completi e il calcolo delle mediane](evidence/2026-12-25-performance/benchmark.json) e il [confronto deterministico del contratto](evidence/2026-12-25-performance/parser-contract.json) consentono la ripetizione del controllo. Tutti i **6.790 casi sintetici** dei due parser generano risultati e messaggi di rifiuto identici, verificati con un confronto byte per byte.

## Verifiche software e CI

| Controllo | Risultato |
| --- | --- |
| Docker Core 2026.12.3, minima ARM64 | 451 superati, 0 falliti, 0 saltati |
| Docker Core stabile 2026.12.3, ARM64 | 451 superati, 0 falliti, 0 saltati |
| GitHub Actions Core minima e stabile, x86_64 | 451 superati in ciascun job |
| Copertura istruzioni | 99,82%, soglia 99,50% superata in entrambi gli ambienti |
| Copertura combinata istruzioni/diramazioni, supplementare | 98,63%, tutti i 451 test superati. La soglia del 99,50% sulla metrica combinata ha prodotto il codice di uscita 1 |
| Ruff, formato, ty, pip check | Superati |
| Hassfest e runtime Core ufficiale | Superati in Docker e su GitHub |
| Pacchetto wheel offline | 32 file del componente, risorse JSON e traduzioni incluse |
| Mutazioni deliberate | 6 su 6 intercettate da asserzioni di test |
| Prove offline di fallimento della shell CI | 11/12 su `3029921`. La correzione presente in `9f71bc5` supera 12/12 |

I 419 test di base sono intatti e se ne aggiungono 32. Le mutazioni riguardano chiave di asciugatura, comandi accodati, contatori in regressione, limite HTTP, controllo numerico e convalida dei contatori. Nel caso della mutazione numerica la fase macchina frazionaria viene ancora bloccata dal controllo indipendente dell'enum. Il caso programma frazionario e i test diretti del contratto rilevano la mutazione.

Il [run GitHub Actions 51822029539](https://github.com/Victtor968/VZ-Candy/actions/runs/51822029539) è verde in tutti e quattro i job (minima, stabile, Hassfest, runtime). Sono stati scaricati e ispezionati i quattro rapporti. Ciascuno specifica lo SHA esatto. Le due suite eseguono anche il benchmark diagnostico. I tempi del runner GitHub dipendono dalle sue risorse. I rapporti di integrazione sono separati, includendo il caso di errore di un validatore senza impedire l'esecuzione dell'altro.

La pipeline conserva anche errori di risoluzione e build nel rapporto, con codice d’uscita 1. Il job della versione minima costruisce il wheel in una copia temporanea e verifica la corrispondenza dei file. Il progetto dichiara gli stessi backend corretti presenti nel lock (setuptools 84.1.0, wheel 0.46.2), e usa una selezione esplicita dei pacchetti e dei dati del componente, evitando l'errore precedente di rilevamento automatico delle directory di primo livello. Il wheel è usato esclusivamente per verificare la costruzione del pacchetto in laboratorio e CI.

[Risultati strutturati](evidence/2026-12-25-performance/verification.json) · [Riproduzione dei test](ci.md) · [Mutazioni](evidence/2026-12-25-performance/mutations.txt) · [Minima GitHub](evidence/2026-12-25-performance/github-test-report-test.txt) · [Stabile GitHub](evidence/2026-12-25-performance/github-test-report-test-stable.txt) · [Hassfest GitHub](evidence/2026-12-25-performance/github-integration-report-hassfest.txt) · [Runtime GitHub](evidence/2026-12-25-performance/github-integration-report-runtime.txt).

## Sicurezza e dipendenze

Restano attive le protezioni di controllo esclusivo, modalità di sola lettura, freschezza della telemetria, verifica prima di ogni scrittura, limiti della risposta, gestione ERROR/NO GET, conservazione dei contatori e sanificazione diagnostica. La verifica delle dipendenze con OSV il 25 dicembre ha interrogato 153 coppie pubbliche nome/versione. Gli avvisi residui riguardano orjson 3.13.0 e Pillow 13.0.0, entrambi imposti dal Core 2026.12.3. L'integrazione usa JSON standard. La presenza dei pacchetti nel Core richiede il monitoraggio degli aggiornamenti senza attribuire una sfruttabilità attraverso il componente che non è stata dimostrata.

Consulta la [scansione OSV](evidence/2026-12-25-performance/osv.txt), gli [inventari minima](evidence/2026-12-25-performance/minimum-packages.json) e [stabile](evidence/2026-12-25-performance/stable-packages.json). Restano i limiti intrinseci al protocollo HTTP locale e alla granularità del firmware. Al momento di questo audit, la validazione remota del Marketplace rimaneva separata dai controlli locali su manifest e metadati.

## Installazione controllata e prova reale

La nuova revisione è stata installata sul Raspberry Pi con backup completo e copia separata del componente verificati. Gli otto file diversi sono stati sostituiti e tutti i 32 file installati corrispondono alla revisione tecnica. Verifica di configurazione e riavvio completati. Tutti i 32 identificativi di entità e il dispositivo sono stati preservati. La telemetria è tornata confermata senza errori attribuibili all'integrazione al caricamento.

Nella prova Special 49′ con Pronto stiro, 30 °C e 1.200 giri/min, la macchina ha confermato 120 minuti di ritardo e una durata stimata di 129 minuti. L’orario è rimasto fisso alle 20:34 locali in letture distinte. L’utente ha verificato sul display il valore 02 e l’icona Pronto stiro. L'annullamento dalla plancia ha riportato lo stato Idle, il ritardo reale a 0 e l'orario programmato indisponibile. Il firmware ha successivamente segnalato remoto disattivato, per cui anche l'anteprima è rimasta temporaneamente indisponibile.

### Ciclo reale Rapido 14

L'utente ha avviato dalla plancia Rapido 14, solo lavaggio, 30 °C e 800 giri/min, ritardo 0 e target `no_dry`. La prima lettura Running confermata risale alle 18:38:25 CET. Alle 18:59:46 CET la lettura indicava Finished, fase End e tempo residuo 0. Nello stesso istante si è attivata l’automazione. La durata fra le letture è **21 min 20,9 s** rispetto ai 14 minuti iniziali stimati. L'utente ha confermato la ricezione della notifica.

Sono stati acquisiti 76 campioni complessivi, 64 durante il ciclo e 61 letture confermate distinte, senza errori API né campioni del ciclo non confermati. L'intervallo mediano fra le letture distinte campionate è stato circa 21 s (massimo 41,9 s). La sequenza riportata dal firmware è stata Wash, Rinse, Last rinse, Wash ed End. L'utente ha confermato che la fase nuovamente chiamata Wash corrispondeva fisicamente a scarico e distribuzione del carico. Il residuo è stato ricalcolato da 4 a 6 minuti e l'ultimo minuto è durato circa 3 min 09 s. La telemetria riporta fedelmente l'andamento della Candy. Il codice 255 è rimasto disponibile come valore di significato non confermato. I contatori erano ancora sconosciuti con stato `firmware_rejected`. Non risultano errori dell'integrazione al termine.

Il [campionamento della telemetria](evidence/2026-12-25-performance/hardware-samples.jsonl) riporta i tempi relativi alla prima lettura Running e i valori del dispositivo, senza identificativi delle entità o altre informazioni domestiche. I tempi di setup dell'integrazione sul Pi, esclusa l'attesa per le importazioni, sono stati 3,85 s (16,85 s compresa l'attesa di 13 s). La nota informativa del codice 4 della plancia spiega una discrepanza firmware già documentata. L'effettiva selezione del ciclo era Rapido 14 e `DryT` indicava assenza di asciugatura.

[Esito hardware strutturato](evidence/2026-12-25-performance/hardware.json). Le precedenti prove di asciugatura completa e notifica iPhone restano documentate nel [registro del collaudo](collaudo.md).

## Documentazione e riferimenti

La revisione ha riorganizzato i manuali e le guide di progetto in cinque coppie italiano/inglese. Il manuale contiene onboarding, catalogo, mappa delle entità, esempio di organizzazione della plancia, schermata reale con didascalia accessibile, programmazione e annullamento, contatori, notifiche e diagnosi. Tre revisioni specializzate separate hanno esaminato la manualistica, la documentazione tecnica e il registro storico. Una revisione indipendente della pipeline ha inoltre verificato 12 percorsi di uscita con comandi simulati, rilevando e facendo correggere l'incongruenza dei backend, la raccolta dei rapporti prima della build e la redirezione diagnostica su shell POSIX. Su 3029921 erano superati 11 casi su 12, con fallimento del job correttamente propagato anche nel dodicesimo. La correzione finale supera tutti i 12 casi.

[Script](evidence/2026-12-25-performance/pipeline_independent_check.py.txt) · [Esito di 3029921](evidence/2026-12-25-performance/pipeline-independent-3029921.txt) · [Esito dopo la correzione](evidence/2026-12-25-performance/pipeline-independent-corrected.txt).

Sono state consultate le fonti ufficiali [Home Assistant Quality Scale](https://contributors.home-assistant.io/core/quality-scale/rules/), [config entry](https://contributors.home-assistant.io/core/integrations/config-entries/), [letture e coordinamento](https://contributors.home-assistant.io/core/integrations/fetching-data/) e [OSV](https://google.github.io/osv.dev/post-v1-querybatch/).

## Valutazione ponderata

Il punteggio tecnico ponderato di HA Code Auditor passa da **95,15/100 a 96,85/100** (miglioramento di 1,70 punti). I pesi e la scala sono gli stessi del rapporto precedente.

| Categoria | Peso | Prima | Candidata | Evidenza e limite |
| --- | ---: | ---: | ---: | --- |
| Architettura | 10% | 9,5 | 9,5 | Perimetro monomodello e responsabilità separate già collaudati. Package discovery esplicito. |
| Qualità del codice | 10% | 9,5 | 9,7 | Decodifica unica, contratto preservato, correzioni di metadata e costruzione wheel, Ruff e ty verdi. |
| Funzionalità | 15% | 9,6 | 9,8 | Controllo combinato ritardato e ciclo fisico sulla candidata, insieme alle precedenti prove di asciugatura completa. |
| Affidabilità | 15% | 9,6 | 9,7 | Contratto equivalente, 32 entità preservate, ripartenza e recupero. Persistono ambiguità firmware. |
| Sicurezza | 15% | 9,2 | 9,4 | Guardie inalterate, backend di build allineati e nuova verifica OSV. Due pacchetti vincolati dal Core. |
| Qualità dei test | 15% | 9,8 | 9,9 | 451 test per ambiente, 6.790 casi equivalenti, sei mutazioni, prove indipendenti shell, Core e CI. Copertura combinata ancora sotto la soglia supplementare. |
| Conformità HA | 10% | 9,5 | 9,7 | Core ufficiale, Hassfest, installazione reale, configurazione, quattro job CI e registri verificati. Validazione remota Marketplace ancora separata al momento dell’audit. |
| Prestazioni | 5% | 9,1 | 9,6 | Decodifica combinata −55,9%, contatori completi −48,1%, prova fisica su Pi. Profilazione CPU del parser sul Pi assente. |
| Documentazione | 5% | 9,6 | 9,9 | Manuali e guide bilingui complete, esempi reali e accessibili, audit versionati, collegamenti verificati. |

I [voti motivati](evidence/2026-12-25-performance/ratings.json) e il [risultato del calcolo](evidence/2026-12-25-performance/score.json) applicano lo script di scoring della skill HA Code Auditor. Tutte le categorie sono valutate. I limiti indicati restano parte del giudizio.

Le verifiche della revisione `3029921` riguardavano il laboratorio e i programmi effettivamente provati sul modello dichiarato. A quella data restavano aperti gli avvisi sulle dipendenze del Core, le ambiguità del firmware, la verifica remota del Marketplace e la profilazione CPU sul Raspberry. La [release v1.0.0](https://github.com/Victtor968/VZ-Candy/tree/v1.0.0) è successiva a queste prove.

