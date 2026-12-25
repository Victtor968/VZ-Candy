# Manuale utente · VZ Candy CBDO485TWME/1-S

## Requisiti

Serve **Home Assistant Core 2026.12.3 o successivo**. Per l’ambiente di sviluppo la versione minima di Python è **3.14.2**. La versione 0.1.0 identifica il componente. La soglia di Core è dichiarata nei metadati del progetto e in [hacs.json](../hacs.json). Viene controllata anche all’apertura della configurazione e al caricamento della voce. Il file HACS non comporta alcuna pubblicazione.

La [CI](ci.md) prova la versione minima e risolve a ogni esecuzione la stabile ufficiale di Core. Le due verifiche possono usare la stessa versione. Una futura versione viene considerata verificata solo dopo l’esecuzione dei controlli su quella specifica versione.

## Prima di iniziare

Per verificare il software senza collegare la macchina segui [i test Docker](ci.md). Per configurare `vz_candy` servono l’indirizzo della macchina e la sua chiave locale. Solo per i comandi serve anche il [catalogo JSON locale](catalogo.md).

Per un’installazione manuale, dopo aver preparato un backup verificato di Home Assistant, copia solo [la cartella del componente](../custom_components/vz_candy) nella directory `custom_components` dell’istanza. Dopo aver riavviato Home Assistant, cerca **VZ Candy CBDO485TWME/1-S** in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**.

1. Verifica modello e interfaccia. La risposta locale descrive una lavasciuga e da sola non identifica la sigla commerciale. La conferma del modello è necessaria.
2. Inserisci un IPv4 privato stabile e la chiave locale già disponibile, composta da 16 caratteri ASCII stampabili. La chiave viene conservata nella voce di Home Assistant. Proteggi configurazione e backup. Il componente usa il protocollo LAN del dispositivo su HTTP. Tieni il dispositivo su una rete fidata e non esporlo a Internet.
3. Per iniziare lascia **Abilita i comandi locali** disattivato. In questa modalità si leggono stato e contatori, inclusa la richiesta di preparazione delle statistiche. I comandi di avvio e arresto sono bloccati anche nel client.
4. Per usare i comandi serve il catalogo esatto della lavasciuga. In configurazione o riconfigurazione abilita i comandi e incolla il JSON nel campo **Catalogo JSON locale**. In riconfigurazione reinserisci la chiave e lo stesso indirizzo. La nuova configurazione sostituisce le opzioni precedenti. Il progetto non effettua accessi cloud.
5. Con macchina in attesa, verifica controllo remoto, stato e ora dell’ultima lettura. Se il remoto è disattivato controlla anche l’oblò. Il dato sul remoto da solo non attesta che l’oblò sia aperto.

## Un solo controllore

Se `candy` è abilitata o ancora caricata allo stesso IPv4, `vz_candy` blocca la configurazione e il caricamento. Il controllo si ripete prima dell’invio dei comandi, anche dopo un’attesa. Per risolvere il conflitto verifica che la macchina sia ferma e senza avvii programmati, poi mantieni attiva una sola integrazione per la lavasciuga. La verifica riguarda lo stesso indirizzo in questa istanza di Home Assistant. Alias, app esterne e altri server rimangono fuori dal suo controllo.

## Plancia e automazioni

Home Assistant registra nuove entità per il dominio `vz_candy`. Il componente fornisce i controlli; la plancia illustrata in questa guida è una configurazione separata di Home Assistant, da creare con gli identificativi della propria installazione. Un dispositivo con catalogo completo ha registrato 32 entità nella prova reale del 25 dicembre 2026.

La vista Lavatrice collaudata comprende lo stato della macchina, il programma selezionato o in corso, i comandi e le impostazioni del ciclo. La sezione Consumi reali proviene da una presa con misura dell'assorbimento, configurata separatamente. La notifica di fine ciclo e il recupero automatico sono automazioni locali. Per una nuova configurazione, seleziona il sensore principale di `vz_candy` come origine della transizione da Running o Paused a Finished. Associa il servizio di notifica del tuo telefono.

### Esempio durante l’asciugatura

![Plancia Lavatrice durante l’asciugatura temporizzata, 60 minuti residui](images/plancia-asciugatura.jpg)

Schermata reale del 25 dicembre 2026. La fase Asciugatura è riportata dalla Candy, il target è di 90 minuti e il tempo residuo è di 60 minuti. La visualizzazione del codice 4 evita di attribuire con certezza il nome Rapid 14 alla selezione Rapido 30. I pulsanti restano associati allo stato effettivo del dispositivo.

### Avviare un ciclo

1. Accendi la lavasciuga, chiudi l’oblò e attiva il controllo remoto dal pannello fisico.
2. Attendi una lettura confermata e verifica che la macchina sia in attesa.
3. Seleziona tipologia, programma, temperatura, centrifuga e, per il ciclo combinato, il livello di asciugatura. Se temperatura o centrifuga sono fisse secondo il catalogo, il rispettivo selettore è indisponibile e Avvia usa i valori predefiniti del programma. Le opzioni incompatibili con il programma sono rifiutate.
4. Imposta il ritardo a zero per partire subito. Per programmare una partenza scegli un multiplo di 60 minuti.
5. Premi **Avvia lavaggio** e conferma. Attendi una nuova lettura e confronta le impostazioni con il display della macchina.

Per annullare una partenza programmata usa **Annulla partenza**. Il sensore del ritardo deve tornare a 0 e la macchina in attesa. Il campo modificabile conserva l’anteprima. Prima di iniziare subito imposta nuovamente quel campo a 0.

### Come leggere la plancia

| Dato | Interpretazione |
| --- | --- |
| Ritardo partenza, campo modificabile | Anteprima in minuti. Sono ammessi 0 e multipli di 60 fino a 1380. Zero richiede l’avvio immediato. |
| Sensore del ritardo | Valore letto dalla macchina. In attesa `DelVal=255` vale 0 minuti. `DelVal=2` vale 120 minuti. |
| Avvio programmato | Stima ancorata alla prima lettura del ritardo confermato. Può cambiare dopo un riavvio completo o una lunga assenza di dati. |
| Durata | `RemTime` è in minuti e il ritardo è separato. Per esempio, 129 minuti equivalgono a 2 h 09 min di ciclo. |
| Asciugatura | `DryT` è il livello segnalato dalla Candy. Da solo non dimostra l’esecuzione della fase. |
| Fase | `PrPh` è il valore del firmware. Può indicare lavaggio anche durante scarico o centrifuga. Durante l’asciugatura la plancia omette temperatura e centrifuga di lavaggio, perché i registri possono tornare a zero. |
| Codice di errore | `Err=255` resta visibile con significato sconosciuto. La regola di `DelVal` vale solo per il ritardo. |
| Statistiche | Se la preparazione viene rifiutata, i valori già confermati vengono conservati e contrassegnati come precedenti. |

Il pulsante di arresto serve anche ad annullare una partenza programmata. Dopo l’annullamento controlla lo stato di attesa e il sensore a 0. Se la Candy comunica un programma differente o un aumento del ritardo mentre una partenza è programmata, l’orario stimato viene ricalcolato dalla nuova lettura. Il normale decremento in ore mantiene l’orario già confermato. Il campo modificabile può conservare 120 minuti per il tentativo successivo. Per configurare una plancia o un’automazione seleziona le entità create da `vz_candy`. Il loro numero dipende dal catalogo, dalla modalità e dai dati comunicati dalla macchina.

## Asciugatura

Per i cicli combinati sono disponibili i livelli Extra asciutto, Pronto armadio, Pronto stiro e le durate di 30, 60, 90 e 120 minuti se ammessi dal catalogo. Il sensore Target asciugatura mostra la conferma ricevuta dalla macchina. Quando il valore passa a `cooldown`, la plancia indica il raffreddamento segnalato da Candy. Durante il ciclo, il sensore Tempo rimanente ciclo comprende la stima complessiva fornita dal firmware. Durante il raffreddamento, l’ultimo minuto può restare visualizzato per diversi aggiornamenti. La fine ciclo viene confermata dallo stato Finished.

| Impostazione | Significato |
| --- | --- |
| Extra asciutto | Obiettivo di asciugatura più elevato |
| Pronto armadio | Obiettivo per riporre i capi |
| Pronto stiro | Obiettivo per lo stiro |
| 30, 60, 90, 120 minuti | Durata di asciugatura selezionata |

## Comandi e limiti

Per il ciclo combinato il campo di scrittura `Dry` usa 1 per Extra asciutto, 2 per Pronto armadio, 3 per Pronto stiro, 5 per 120 minuti, 6 per 90, 7 per 60 e 8 per 30. L’asciugatura singola segue il percorso `Option`. Le ricette aggiuntive sono riservate al lavaggio. Il catalogo determina quali scelte appaiono. In caso di nomi duplicati il comando viene respinto. Non sono inclusi autodosaggio, diagnostica invasiva o reset di manutenzione.

L’avvio richiede un dato confermato da al massimo 90 secondi. L’arresto può utilizzare una lettura recente, di età inferiore a 360 secondi, se lo stato, la disponibilità e il remoto lo consentono. Una scrittura viene ricontrollata prima dell’invio. Il client non la ripete automaticamente. Dopo un timeout verifica lo stato effettivo prima di un nuovo tentativo. Un HTTP 200 può comunque contenere `ERROR` o `NO GET`. Anche in assenza di un rifiuto occorre verificare la telemetria successiva.

## Risoluzione dei problemi

| Sintomo | Verifica |
| --- | --- |
| Avvio indisponibile | Controlla oblò, controllo remoto, macchina in attesa e ora dell’ultima lettura. |
| Ultimo stato non confermato | Attendi il prossimo aggiornamento della telemetria. Se persiste usa Aggiorna dati una volta. |
| Programma visualizzato diverso dalla selezione | Confronta codice firmware, durata e display prima di attribuire un nome al ciclo. Durante il collaudo la selezione Rapido 30 ha prodotto il codice firmware 4, interpretato come Rapid 14 dal sensore. La plancia di prova mostra “Rapido · codice 4” con una nota sulla discrepanza. |
| Statistiche sconosciute | Il firmware può rifiutare la richiesta. I contatori già confermati dalla voce vengono conservati quando disponibili. |
| Asciugatura assente sul display | Controlla la tipologia combinata, la selezione dell’asciugatura e il target restituito. |
| Avvio ritardato dopo un annullamento | Controlla l’anteprima del ritardo e impostala a 0 per avviare subito. |

Per i risultati verificati con questo dominio, consulta il [collaudo](collaudo.md). Per le prove tecniche riproducibili, consulta la [documentazione della CI](ci.md).
