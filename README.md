# VZ Candy · CBDO485TWME/1-S

Integrazione locale per **una lavasciuga Candy CBDO485TWME/1-S con interfaccia 3D_DUAL**. Il dominio Home Assistant è `vz_candy`. Questa versione 0.1.0 è sperimentale. Le verifiche di questo progetto usano una macchina simulata. I precedenti collaudi fisici di VZ-Candy riguardano il dominio `candy`.

La scelta di un solo modello limita le regole del firmware all’apparecchio di cui conosciamo il comportamento. Chi usa altri modelli può continuare a usare l’integrazione originale. Ogni installazione crea la propria voce di configurazione e le proprie entità.

## Requisiti

Serve **Home Assistant Core 2026.12.3 o successivo**. Per l’ambiente di sviluppo la versione minima di Python è **3.14.2**. La versione 0.1.0 identifica il componente. La soglia di Core è dichiarata nei metadati del progetto e in [hacs.json](hacs.json). Viene controllata anche all’apertura della configurazione e al caricamento della voce. Il file HACS non comporta alcuna pubblicazione.

La [CI](docs/ci.md) prova la versione minima e risolve a ogni esecuzione la stabile ufficiale di Core. Le due verifiche possono usare la stessa versione. Una futura versione viene considerata verificata solo dopo l’esecuzione dei controlli su quella specifica versione.

## Prima di iniziare

Per verificare il software senza collegare la macchina segui [i test Docker](docs/ci.md). Per configurare `vz_candy` servono l’indirizzo della macchina e la sua chiave locale. Solo per i comandi serve anche il [catalogo JSON locale](docs/catalogo.md).

Per una futura installazione manuale su un’istanza di laboratorio, copia solo [la cartella del componente](custom_components/vz_candy) nella directory `custom_components` dell’istanza di prova. Dopo aver riavviato l’istanza di laboratorio, cerca **VZ Candy CBDO485TWME/1-S** in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**.

1. Verifica modello e interfaccia. La risposta locale descrive una lavasciuga e da sola non identifica la sigla commerciale. La conferma del modello è necessaria.
2. Inserisci un IPv4 privato stabile e la chiave locale già disponibile, composta da 16 caratteri ASCII stampabili. La chiave viene conservata nella voce di Home Assistant. Proteggi configurazione e backup. Il componente usa il protocollo LAN del dispositivo su HTTP. Tieni il dispositivo su una rete fidata e non esporlo a Internet.
3. Per iniziare lascia **Abilita i comandi locali** disattivato. In questa modalità si leggono stato e contatori, inclusa la richiesta di preparazione delle statistiche. I comandi di avvio e arresto sono bloccati anche nel client.
4. Per usare i comandi serve il catalogo esatto della lavasciuga. In configurazione o riconfigurazione abilita i comandi e incolla il JSON nel campo **Catalogo JSON locale**. In riconfigurazione reinserisci la chiave e lo stesso indirizzo. La nuova configurazione sostituisce le opzioni precedenti. Il progetto non effettua accessi cloud.
5. Con macchina in attesa, verifica controllo remoto, stato e ora dell’ultima lettura. Se il remoto è disattivato controlla anche l’oblò. Il dato sul remoto da solo non attesta che l’oblò sia aperto.

## Un solo controllore

Se `candy` è abilitata o ancora caricata allo stesso IPv4, `vz_candy` blocca la configurazione e il caricamento. Il controllo si ripete prima dell’invio dei comandi, anche dopo un’attesa. Per risolvere il conflitto verifica che la macchina sia ferma e senza avvii programmati, poi mantieni attiva una sola integrazione per la lavasciuga. La verifica riguarda lo stesso indirizzo in questa istanza di Home Assistant. Non rileva altri indirizzi, app esterne o altri server.

## Come leggere la plancia

| Dato | Interpretazione |
| --- | --- |
| Ritardo partenza, campo modificabile | Anteprima in minuti. Sono ammessi 0 e multipli di 60 fino a 1380. Zero richiede l’avvio immediato. |
| Sensore del ritardo | Valore letto dalla macchina. In attesa `DelVal=255` vale 0 minuti. `DelVal=2` vale 120 minuti. |
| Avvio programmato | Stima ancorata alla prima lettura del ritardo confermato. Può cambiare dopo un riavvio completo o una lunga assenza di dati. |
| Durata | `RemTime` è in minuti e il ritardo è separato. Per esempio, 129 minuti equivalgono a 2 h 09 min di ciclo. |
| Asciugatura | `DryT` è il livello segnalato dalla Candy. Da solo non dimostra l’esecuzione della fase. |
| Fase | `PrPh` è il valore del firmware. Può indicare lavaggio anche durante scarico o centrifuga. |
| Codice di errore | `Err=255` resta visibile con significato sconosciuto. La regola di `DelVal` vale solo per il ritardo. |
| Statistiche | Se la preparazione viene rifiutata, i valori già confermati vengono conservati e contrassegnati come precedenti. |

Il pulsante di arresto serve anche ad annullare una partenza programmata. Dopo l’annullamento controlla lo stato di attesa e il sensore a 0. Il campo modificabile può conservare 120 minuti per il tentativo successivo. Per configurare una plancia o un’automazione seleziona le entità create da `vz_candy`. Il loro numero dipende dal catalogo, dalla modalità e dai dati comunicati dalla macchina.

## Comandi e limiti

Per il ciclo combinato il campo di scrittura `Dry` usa 1 per Extra asciutto, 2 per Pronto armadio, 3 per Pronto stiro, 5 per 120 minuti, 6 per 90, 7 per 60 e 8 per 30. L’asciugatura singola segue il percorso `Option`. Le ricette aggiuntive sono riservate al lavaggio. Il catalogo determina quali scelte appaiono. In caso di nomi duplicati il comando viene respinto. Non sono inclusi autodosaggio, diagnostica invasiva o reset di manutenzione.

L’avvio richiede un dato confermato da al massimo 90 secondi. L’arresto può utilizzare una lettura recente, di età inferiore a 360 secondi, se lo stato, la disponibilità e il remoto lo consentono. Una scrittura viene ricontrollata prima dell’invio. Il client non la ripete automaticamente. Dopo un timeout verifica lo stato effettivo prima di un nuovo tentativo. Un HTTP 200 può comunque contenere `ERROR` o `NO GET`. Anche in assenza di un rifiuto occorre verificare la telemetria successiva.

## Provenienza e manutenzione

Base locale [VZ-Candy](https://github.com/Victtor968/VZ-Candy) `56ef089191e8a7eafef525b33f9615e07c1cd15b`, derivata da [Candy Simply-Fi](https://github.com/bigmoby/home-assistant-candy). [Licenza MIT e attribuzioni](LICENSE.md). Il collegamento documentale nel manifest rimanda al progetto di provenienza finché esiste solo il repository locale. Questa guida si riferisce a `vz_candy`.

Per recepire aggiornamenti del padre confronta i cambiamenti del protocollo, delle dipendenze e delle API di Home Assistant in un ramo di prova. Importa solo quanto pertinente al modello, con test di regressione e registrazione della fonte. Il nuovo dominio richiede manutenzione indipendente.
