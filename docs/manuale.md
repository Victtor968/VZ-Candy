# Manuale utente · VZ Candy CBDO485TWME/1-S

[English user manual](manual.en.md) · [Catalogo JSON locale](catalogo.md) · [Collaudo](collaudo.md)

VZ Candy integra questa lavasciuga in Home Assistant per consultare lo stato, scegliere il programma e, se abilitati, inviare comandi locali.

## Dove trovare la targhetta

1. A macchina ferma e con l’oblò sbloccato, apri lo sportello.
2. Guarda **in alto a sinistra sul bordo fisso dell’apertura**, sotto il cassetto del detersivo. La targhetta è appena sopra la cerniera, accanto alla guarnizione.
3. Cerca la voce **Mod.** e confronta il codice completo, incluso il suffisso **/1-S**. VZ Candy supporta solo **CBDO485TWME/1-S**.

<p align="center">
  <a href="images/cbdo485twme-1-s-mod.png"><img src="images/cbdo485twme-1-s-mod.png" width="324" alt="Targhetta sul bordo in alto a sinistra dell’apertura dell’oblò, sotto il cassetto del detersivo. Il campo Mod. riporta CBDO485TWME/1-S."></a><br>
  <em>Targhetta della lavasciuga · Mod. CBDO485TWME/1-S</em>
</p>

Per verificare la compatibilità basta il modello. Se condividi una foto, copri il numero di serie e il codice QR.

[Scheda ufficiale Candy](https://www.candy-home.com/it_IT/products/31800947-cbdo485twme-1-s) · [Provenienza della foto](provenienza.md#fotografia-della-targhetta)

## Requisiti

| Requisito | Valore |
| --- | --- |
| Modello e interfaccia | Candy CBDO485TWME/1-S · 3D_DUAL |
| Home Assistant Core | **2026.12.3** o successivo |
| Rete | IPv4 privato stabile della lavasciuga sulla LAN fidata |
| Credenziale | Chiave locale esistente di 16 caratteri ASCII stampabili |
| Programmazione e comandi | Catalogo JSON specifico del modello |

La versione del componente è 1.0.0. Il requisito di Core è dichiarato in [hacs.json](../hacs.json) e nei metadati del progetto, ed è controllato durante configurazione e caricamento della voce. Il Marketplace integrato in Home Assistant usa il file `hacs.json` per i metadati di compatibilità.

L’ambiente di sviluppo richiede Python 3.14.2 o successivo nella serie 3.14. La [CI](ci.md) prova la versione minima e risolve la stabile ufficiale di Core a ogni esecuzione. Le due verifiche possono usare la stessa versione. Una versione futura si considera verificata dopo l'esecuzione delle prove su quella specifica versione.

## Installazione e configurazione

### Prima di iniziare

Per verificare il software senza collegare la macchina segui [i test Docker](ci.md). Prepara un backup verificato di Home Assistant, controlla che la lavasciuga sia ferma e che non abbia una partenza programmata. Per l’installazione manuale, copia [la cartella del componente](../custom_components/vz_candy) nella directory `custom_components` dell’istanza, in modo da ottenere `custom_components/vz_candy`. Riavvia Home Assistant e vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**. Cerca **VZ Candy CBDO485TWME/1-S**.

### Installazione da Marketplace

Accedi come amministratore a **Impostazioni → Marketplace → Aggiungi da link**. Collega GitHub quando richiesto, inserisci l'URL `https://github.com/Victtor968/VZ-Candy` e seleziona la categoria Integrazione. Scegli la versione e conferma l'installazione. La configurazione avviene dal menu Dispositivi e servizi. Per aggiornamenti di integrazioni già caricate, segui la richiesta di riavvio di Home Assistant.

Il progetto può essere aggiunto come repository personalizzato anche prima dell'ammissione al catalogo pubblico. Vedi la [guida ufficiale](https://www.home-assistant.io/integrations/marketplace/).

### Compilazione del modulo

| Campo | Valore da utilizzare |
| --- | --- |
| Indirizzo IPv4 privato | Indirizzo locale della propria lavasciuga |
| Chiave locale | Chiave di 16 caratteri già disponibile |
| Confermo di avere il modello CBDO485TWME/1-S con interfaccia 3D_DUAL | Seleziona dopo aver verificato il modello sulla targhetta e l'interfaccia |
| Abilita i comandi locali | Lascia disattivato per provare le sole letture. Abilita successivamente per usare i controlli |
| Catalogo JSON locale | Inserisci il [catalogo del modello](catalogo.md) quando abiliti i comandi |

La risposta locale identifica la famiglia di apparecchio. Per il modello commerciale è necessaria la conferma esplicita nel modulo. La chiave viene conservata nella voce di Home Assistant. Proteggi configurazione e backup, tieni il dispositivo su una rete fidata e mantieni il suo endpoint HTTP accessibile esclusivamente in LAN. Le comunicazioni di VZ Candy avvengono sulla LAN.

### Scegli la modalità

| Modalità | Operazioni disponibili |
| --- | --- |
| Sola lettura | Lettura dello stato, della telemetria e richiesta di preparazione delle statistiche. Avvio, arresto e selezione delle impostazioni locali sono disabilitati |
| Controllo completo | Letture, selezioni di programma e opzioni compatibili, avvio e arresto con controllo di sicurezza prima dell'invio |

Inizia in sola lettura. Con macchina in attesa, verifica il controllo remoto, lo stato e l'orario dell’ultima lettura. Se il remoto è disattivato, controlla anche l’oblò e il pannello fisico. Il remoto disattivato può dipendere da diverse condizioni della lavasciuga.

### Riconfigurazione

Quando le letture sono confermate e disponi del catalogo esatto, apri la voce VZ Candy in **Impostazioni → Dispositivi e servizi** e usa la riconfigurazione. Reinserisci la chiave e lo stesso indirizzo, abilita i comandi locali e incolla il catalogo. La configurazione aggiornata sostituisce le opzioni precedenti. Per tornare in sola lettura, disabilita i comandi. Inserisci nuovamente il catalogo se vuoi conservarlo nella voce.

In una nuova installazione, Home Assistant registra gli identificativi delle entità di `vz_candy`. Usa questi identificativi nelle plance e nelle automazioni.

## Un solo controllore

Se `candy` è abilitata o ancora caricata allo stesso IPv4, `vz_candy` blocca la configurazione e il caricamento. Il controllo si ripete prima dell’invio dei comandi, anche dopo un’attesa. Per risolvere il conflitto verifica che la macchina sia ferma e senza avvii programmati, poi mantieni attiva una sola integrazione per la lavasciuga. La verifica riguarda lo stesso indirizzo in questa istanza di Home Assistant. Alias, app esterne e altri server rimangono fuori dal suo controllo.

## Plancia e automazioni

La plancia **Lavatrice** nelle schermate di questo manuale è una configurazione separata di Home Assistant. Il componente fornisce le entità da cui costruire la vista. Un dispositivo con catalogo completo ha registrato 32 entità nella prova reale del 25 dicembre 2026. Il numero effettivo dipende dal catalogo, dalla modalità e dai dati comunicati dalla macchina.

### Entità da consultare e controlli da aggiungere

Nella pagina del dispositivo VZ Candy apri l'elenco delle entità e trova le seguenti voci in base al nome e al dominio. I nomi sono quelli delle traduzioni del componente. Usa gli identificativi effettivi della tua installazione anche quando modifichi una plancia già esistente.

| Entità | Tipo | Utilizzo |
| --- | --- | --- |
| Lavasciuga | `sensor` | Stato generale e attributi di telemetria, programma e controllo remoto |
| Controllo remoto | `binary_sensor` | Indicatore del remoto riportato dal firmware |
| Programma di lavaggio | `sensor` | Programma riportato, con eventuale `program_code` e identificativo ricetta |
| Stato ciclo di lavaggio | `sensor` | Fase del ciclo riportata dal firmware |
| Tempo rimanente ciclo | `sensor` | Minuti residui durante Running o Paused |
| Durata stimata lavaggio | `sensor` | Durata di anteprima; con partenza programmata usa i minuti effettivamente riportati, se positivi |
| Ritardo partenza | `sensor` | Ritardo comunicato dalla macchina |
| Wash scheduled start / Wash scheduled finish | `sensor` | Stima degli orari di inizio e fine |
| Target asciugatura | `sensor` | Obiettivo di asciugatura riportato dalla macchina |
| Tipologia programma, Programma di lavaggio | `select` | Selezione del prossimo ciclo |
| Temperatura di lavaggio, Velocità centrifuga, Impostazione asciugatura, Livello di sporco | `select` | Impostazioni applicabili al programma selezionato |
| Ritardo partenza | `number` | Ritardo che verrà inviato con il prossimo Avvia lavaggio |
| Avvia lavaggio / Ferma lavaggio | `button` | Avvio o arresto, incluso l'annullamento del ritardo |
| Cicli totali, Cicli di asciugatura totali | `sensor` | Contatori confermati, se disponibili |

In modalità controllo completo si possono aggiungere anche gli interruttori delle opzioni supportate dal catalogo, incluso quello dei programmi NFC aggiuntivi. I selettori e gli interruttori preparano le impostazioni del prossimo ciclo. Il pulsante di avvio invia il comando al dispositivo. L'interfaccia nativa Home Assistant può inviare subito l'azione quando viene premuto il pulsante. Nella plancia di prova è stata configurata una conferma specifica prima dell'invio.

### Esempio di organizzazione della vista

Questa organizzazione illustrativa usa anche schede standard di Home Assistant e separa le informazioni ricevute dalle impostazioni locali.

| Sezione | Contenuto |
| --- | --- |
| Stato e comandi | Stato generale, orario dell'ultima lettura, durata, fase, controllo remoto e disponibilità di avvio o arresto |
| Programma | Programma in corso o selezionato, obiettivo di asciugatura e orario di partenza quando programmato |
| Programmazione | Tipologia, programma, temperatura, centrifuga, asciugatura, ritardo e opzioni compatibili |
| Diagnostica e consumi | Codice di errore, contatori e, se presente, potenza fornita da una presa con misura dell'assorbimento |

Nella vista mantieni sempre una scritta di stato accanto agli indicatori colorati e ai pulsanti. Mostra una sola azione appropriata quando possibile, con conferma esplicita per l'avvio. Se aggiungi la funzione di aggiornamento manuale o il recupero automatico, configuralo come azione o automazione locale. Anche le notifiche e i consumi derivano da configurazioni separate dal componente.

### Esempio reale durante l’asciugatura

![Plancia Lavatrice del 25 dicembre 2026. Indica In corso con 60 minuti residui e Asciugatura, controllo remoto attivo, avvio non disponibile e arresto disponibile. Programma Rapido con codice firmware 4 e obiettivo di asciugatura 90 minuti.](images/plancia-asciugatura.jpg)

*Schermata reale della plancia di collaudo, acquisita il 25 dicembre 2026 durante l'asciugatura temporizzata. Le etichette sono quelle della plancia personalizzata.*

| Indicazione nella schermata | Come interpretarla |
| --- | --- |
| In corso · 60 min | Tempo residuo comunicato dalla lavasciuga per il ciclo in esecuzione |
| Fase comunicata da Candy · Asciugatura | Valore della fase che il firmware ha fornito alla lettura |
| Controllo remoto · Attivo, ultima lettura reale 12:15:14 | Controllo remoto riportato e orario della lettura acquisita |
| Rapido · codice 4 | Il firmware ha restituito un codice ambiguo per il programma Rapido. Nel collaudo era stato selezionato Rapido 30 |
| Asciugatura · 90 min | Obiettivo temporizzato impostato e confermato, distinto dai 60 minuti residui in alto |
| Ferma lavaggio | Azione di arresto disponibile nella situazione osservata |
| Aggiorna dati / Recupero auto | Controlli della plancia di prova, configurati separatamente |

Durante l’asciugatura la plancia omette temperatura e centrifuga di lavaggio, perché i rispettivi registri possono tornare a zero. Il codice programma viene mostrato per evitare attribuzioni certe non giustificate dai dati.

## Eseguire un ciclo

### Avviare subito

1. Accendi la lavasciuga, chiudi l’oblò e attiva il controllo remoto dal pannello fisico.
2. Attendi una lettura confermata e verifica che la macchina sia pronta, in stato Idle o Finished.
3. Seleziona tipologia, programma, temperatura, centrifuga e, per il ciclo di asciugatura o combinato, il livello di asciugatura desiderato. Se temperatura o centrifuga sono fisse secondo il catalogo, il rispettivo selettore è indisponibile e Avvia usa i valori predefiniti del programma. Le opzioni incompatibili con il programma sono rifiutate.
4. Imposta il ritardo a **0 minuti** e controlla i valori selezionati.
5. Premi **Avvia lavaggio**. Se la plancia prevede un messaggio di conferma, conferma una sola volta.
6. Attendi una nuova lettura reale. Verifica che la macchina mostri il programma e le impostazioni richieste, con lo stato Running quando parte immediatamente.

### Programmare una partenza e annullarla

Scegli un ritardo in multipli di 60 minuti (da 60 a 1380), ricontrolla il programma e premi Avvia una volta. Quando Candy conferma la partenza, verifica che il sensore del ritardo riporti il valore programmato e che lo stato sia Delayed start programmed. Il pulsante **Ferma lavaggio** annulla anche la partenza programmata. Nella plancia di collaudo questa azione è denominata **Annulla partenza**.

Lo schema seguente illustra i riquadri con dati della prova Special 49′, lavaggio e asciugatura con Pronto stiro, 30 °C e 1.200 giri/min del [collaudo reale del 25 dicembre 2026](collaudo.md).

| Fase | Stato / orario | Durata | Ritardo confermato / campo modificabile |
| --- | --- | --- | --- |
| Selezione | In attesa, orario mostrato come anteprima | Stima basata sulla selezione | 0 / 120 min |
| Programmazione confermata | Partenza alle 13:02 | 2 h 09 min (129 min) | 120 min / impostazione locale 120 min |
| Dopo l'annullamento | In attesa, orario mostrato come anteprima | Stima basata sulla selezione | 0 / 120 min |

Prima dell’avvio il sensore **Durata stimata lavaggio** usa il catalogo locale e le stime iniziali osservate sulla CBDO485TWME/1-S. Per Special 49′ con Pronto stiro, la stima iniziale di **129 minuti** comprende lavaggio e asciugatura. Il ritardo si aggiunge solo per calcolare l’ora di fine. Con 120 minuti di ritardo, la fine prevista è quindi fra 4 h 09 min. Quando la Candy conferma la programmazione, il sensore usa il valore `RemTime` comunicato dalla macchina. La durata può cambiare durante il ciclo.

Dopo l’annullamento controlla lo stato di attesa e il sensore del ritardo a 0. Il campo modificabile conserva **120 minuti di anteprima**: prima di avviare subito un nuovo ciclo, riportalo a **0 minuti**.

## Telemetria, tempi e asciugatura

### Come leggere i valori

| Dato | Interpretazione |
| --- | --- |
| Ritardo partenza, campo modificabile | Anteprima in minuti. Sono ammessi 0 e multipli di 60 fino a 1380. Zero richiede l’avvio immediato. |
| Sensore del ritardo | Valore letto dalla macchina. In attesa `DelVal=255` vale 0 minuti. `DelVal=2` vale 120 minuti. |
| Orario di partenza | Stima ancorata alla prima lettura del ritardo confermato. Può cambiare dopo un riavvio completo o una lunga assenza di dati. |
| Durata | `RemTime` è in minuti e il ritardo è separato. Per esempio, 129 minuti equivalgono a 2 h 09 min di ciclo. Durante l'attesa programmata usa il sensore della durata stimata; il sensore del tempo residuo vale 0 fino a Running o Paused. |
| Asciugatura | `DryT` è il livello segnalato dalla Candy. Per verificare l’esecuzione della fase, confronta fase e display della macchina. |
| Fase | `PrPh` è il valore del firmware. Può indicare lavaggio anche durante scarico o centrifuga. L'attributo `physical_phase_reliable` indica il limite di questa telemetria. |
| Codice di errore | `Err=255` resta visibile con significato sconosciuto. La regola di `DelVal` vale solo per il ritardo. |
| Statistiche | I valori già confermati vengono conservati se la preparazione viene rifiutata. |

Se Candy comunica un programma differente o un aumento del ritardo mentre una partenza è programmata, l’orario stimato viene ricalcolato dalla nuova lettura. Il normale decremento in ore mantiene l’orario già confermato. L'orario di fine è una stima e può variare in funzione della durata effettiva del ciclo.

Per verificare la freschezza dei dati, apri gli attributi del sensore Lavasciuga negli strumenti per sviluppatori di Home Assistant. Gli attributi `last_successful_read` e `telemetry_confirmed` riportano rispettivamente l'ultima lettura riuscita e la validità della telemetria per i comandi. `command_pending` e `statistics_pending` indicano le rispettive operazioni in corso. L'ora dell'ultima lettura reale resta distinta dall'ora di aggiornamento dello stato di Home Assistant.

### Asciugatura

| Impostazione | Significato |
| --- | --- |
| Extra asciutto | Obiettivo di asciugatura più elevato |
| Pronto armadio | Obiettivo per riporre i capi |
| Pronto stiro | Obiettivo per lo stiro |
| 30, 60, 90, 120 minuti | Durata di asciugatura selezionata |

Per il ciclo combinato sono disponibili queste selezioni se ammesse dal catalogo. Per un lavaggio senza asciugatura scegli Lavaggio come tipologia. Per l'asciugatura singola scegli Asciugatura e un programma compatibile.

Il sensore Target asciugatura mostra la conferma ricevuta dalla macchina. Quando il valore passa a `cooldown`, la plancia indica il raffreddamento segnalato da Candy. Durante il ciclo, il sensore Tempo rimanente ciclo comprende la stima complessiva fornita dal firmware. Durante il raffreddamento, l’ultimo minuto può restare visualizzato per diversi aggiornamenti. La fine ciclo viene confermata dallo stato Finished.

### Contatori e notifiche

Nei sensori dei contatori consulta, quando presente, l'attributo `statistics_status`. `firmware_rejected` indica il rifiuto della preparazione senza un valore confermato disponibile. `firmware_rejected_cached` indica il rifiuto con conservazione del valore precedente. Gli stati `cached` e `unknown` distinguono rispettivamente un valore memorizzato da uno ancora sconosciuto. I contatori sconosciuti richiedono una lettura valida del dispositivo.

Per creare una notifica di fine ciclo scegli come origine il sensore Lavasciuga, usa come transizione Running o Paused → Finished e associa il servizio di notifica del telefono. Usa la telemetria confermata per verificare la fine. Un tempo residuo di zero può comparire anche quando la macchina è in attesa o ha una partenza programmata, quindi la transizione di stato è importante. La ricezione della notifica su iPhone è documentata nel [collaudo reale](collaudo.md).

## Comandi e limiti

Per il ciclo combinato il campo di scrittura `Dry` usa 1 per Extra asciutto, 2 per Pronto armadio, 3 per Pronto stiro, 5 per 120 minuti, 6 per 90, 7 per 60 e 8 per 30. L’asciugatura singola segue il percorso `Option`. Le ricette aggiuntive sono riservate al lavaggio. Il catalogo determina quali scelte appaiono. In caso di nomi duplicati il comando viene respinto. Le selezioni si effettuano tramite Home Assistant, che costruisce il comando a partire dal catalogo. Il perimetro del componente comprende il controllo dei cicli, mentre autodosaggio, diagnostica invasiva e reset di manutenzione restano fuori dal suo supporto.

L’avvio richiede un dato confermato da al massimo 90 secondi. L’arresto può utilizzare una lettura recente, di età inferiore a 360 secondi, se lo stato, la disponibilità e il remoto lo consentono. Una scrittura viene ricontrollata prima dell’invio. Il client non la ripete automaticamente. Dopo un timeout verifica lo stato effettivo prima di un nuovo tentativo. Un HTTP 200 può comunque contenere `ERROR` o `NO GET`. Anche in assenza di un rifiuto occorre verificare la telemetria successiva.

### Se Avvia resta indisponibile dopo un invio

Una risposta HTTP vuota lascia l’esito incerto e genera un avviso nel registro. Anche con una risposta positiva, se la macchina continua a indicare attesa o fine ciclo, VZ Candy blocca un secondo avvio. Il blocco riguarda anche la partenza ritardata. Le letture da cache e le disconnessioni non lo rimuovono.

Verifica il display e attendi una nuova lettura. Se Candy conferma un ciclo, una pausa o una partenza programmata, restano disponibili i normali controlli previsti per quello stato. Se hai verificato che la macchina è ferma e senza programmazioni, puoi disattivare il remoto dal pannello, attendere che Home Assistant rilevi la macchina in attesa con remoto disattivato e poi riattivarlo. Anche una lettura diretta di macchina spenta rimuove il blocco. Il blocco in memoria sopravvive al ricaricamento dell’integrazione e si perde al riavvio completo di Home Assistant. Dopo un riavvio ricontrolla sempre lo stato fisico.

Se manca l’intero gruppo di contatori del cotone o dei sintetici, il totale di asciugatura resta sconosciuto o conserva il valore già confermato. Un totale pari a zero richiede valori espliciti in entrambi i gruppi.

## Risoluzione dei problemi

| Sintomo | Verifica |
| --- | --- |
| Configurazione rifiutata | Controlla modello, versione Core, indirizzo, chiave e catalogo del modello. |
| Conflitto con Candy | Controlla le integrazioni attive e assicurati che una sola gestisca quello stesso indirizzo. |
| Avvio indisponibile | Controlla oblò, controllo remoto, stato Idle o Finished e ora dell’ultima lettura. |
| Ultimo stato non confermato | Attendi il prossimo aggiornamento della telemetria. Se persiste usa Aggiorna dati una volta, se configurato. |
| Comando senza conferma o rifiutato | Verifica il display e lo stato successivo prima di un nuovo tentativo. |
| Programma visualizzato diverso dalla selezione | Confronta codice firmware, durata e display prima di attribuire un nome al ciclo. Durante il collaudo la selezione Rapido 30 ha prodotto il codice firmware 4, interpretato come Rapid 14 dal sensore. La plancia di prova mostra “Rapido · codice 4” con una nota sulla discrepanza. |
| Statistiche sconosciute | Il firmware può rifiutare la richiesta. I contatori già confermati dalla voce vengono conservati quando disponibili. |
| Asciugatura assente sul display | Controlla la tipologia combinata, la selezione dell’asciugatura e il target restituito. |
| Avvio ritardato dopo un annullamento | Controlla l’anteprima del ritardo e impostala a 0 per avviare subito. |
| Notifica non arrivata | Controlla lo stato Finished, il sensore usato dall'automazione, l'attivazione dell'automazione e il servizio di notifica del telefono. |

Per i risultati verificati con questo dominio, consulta il [collaudo](collaudo.md), che include il [grafico di tempo residuo e assorbimento del ciclo reale](images/ciclo-rapido-30.png). Per le prove tecniche riproducibili, consulta la [documentazione della CI](ci.md).
