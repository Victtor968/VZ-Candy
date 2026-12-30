# Manuale utente · VZ Candy CBDO485TWME/1-S

[English user manual](manual.en.md) · [Catalogo JSON locale](catalogo.md) · [Collaudo](collaudo.md)

Con VZ Candy puoi consultare lo stato della lavasciuga in Home Assistant e, se abiliti i comandi locali, preparare e avviare un ciclo.

> **Guida della candidata 1.1.0rc1.** Il [manifest](../custom_components/vz_candy/manifest.json) identifica la revisione con ricerca LAN, recupero chiave e catalogo simply-Fi in configurazione. Il comportamento offline successivo è previsto anche con il recupero automatico. Se hai installato la versione pubblicata `v1.0.0`, consulta il [manuale del tag](https://github.com/Victtor968/VZ-Candy/blob/v1.0.0/docs/manuale.md).

[Installazione](#installazione-e-configurazione) · [Plancia e automazioni](#plancia-e-automazioni) · [Avvio e annullamento](#eseguire-un-ciclo) · [Problemi comuni](#risoluzione-dei-problemi)

## Dove trovare la targhetta

1. A macchina ferma e con l’oblò sbloccato, apri lo sportello.
2. Guarda **in alto a sinistra sul bordo fisso dell’apertura**, sotto il cassetto del detersivo. La targhetta è appena sopra la cerniera, accanto alla guarnizione.
3. Cerca la voce **Mod.** e confronta il codice completo, incluso il suffisso **/1-S**. VZ Candy supporta solo **CBDO485TWME/1-S**.

<p align="center">
  <a href="images/cbdo485twme-1-s-mod.png"><img src="images/cbdo485twme-1-s-mod.png" width="324" alt="Targhetta sul bordo in alto a sinistra dell’apertura dell’oblò, sotto il cassetto del detersivo. Il campo Mod. riporta CBDO485TWME/1-S."></a><br>
  <em>Targhetta della lavasciuga · Mod. CBDO485TWME/1-S</em>
</p>

La targhetta conferma il **modello**. Verifica separatamente che l’**interfaccia** sia `3D_DUAL` nei dati di configurazione attendibili di quella macchina, ad esempio nel campo `interface_type` del suo [catalogo originale](catalogo.md). Se non puoi verificare entrambi i dati, lascia vuota la casella di conferma e interrompi la configurazione. Prima di condividere una foto copri numero di serie e codice QR.

[Scheda ufficiale Candy](https://www.candy-home.com/it_IT/products/31800947-cbdo485twme-1-s) · [Provenienza della foto](provenienza.md#fotografia-della-targhetta)

## Requisiti

| Requisito | Valore |
| --- | --- |
| Modello e interfaccia | Candy CBDO485TWME/1-S · 3D_DUAL |
| Home Assistant Core | **2026.12.3** o successivo |
| Rete | IPv4 privato stabile della lavasciuga sulla LAN fidata |
| Credenziale | Chiave locale di 16 caratteri ASCII stampabili, recuperata automaticamente o inserita manualmente |
| Programmazione e comandi | Catalogo specifico recuperato una volta da simply-Fi oppure importato da JSON |

Il requisito minimo di Core è dichiarato in [hacs.json](../hacs.json) e viene verificato in configurazione e al caricamento. La [CI](ci.md) prova la versione minima e la stabile di Core. Per sviluppare il componente serve Python 3.14.2 o successivo della serie 3.14.

Usa un indirizzo in una delle reti private `10.0.0.0/8`, `172.16.0.0/12` o `192.168.0.0/16`, preferibilmente con prenotazione DHCP. Controlla sul router che appartenga ancora alla lavasciuga. La riconfigurazione richiede lo stesso indirizzo.

La modalità automatica legge la chiave dalla risposta locale della lavatrice. Per il controllo completo, senza un JSON fornito, chiede l’accesso al proprio account simply-Fi una sola volta. Verifica che la chiave corrisponda univocamente a un apparecchio Candy CBDO485TWME/1-S con interfaccia 3D_DUAL e convalida i programmi ricevuti. Home Assistant conserva chiave e catalogo nella voce di configurazione. Email, password dell’account e token non vengono salvati dall’integrazione. Il servizio di autenticazione originale usa HTTPS e trasmette le credenziali come parametri URL del servizio Candy. Proteggi configurazione e backup, limita l’HTTP locale alla LAN fidata e mantieni privati chiave, catalogo, indirizzi e registri completi. Dopo la configurazione, il funzionamento richiede soltanto la rete locale.

## Installazione e configurazione

### Prima di iniziare

Accertati che la macchina sia ferma e senza partenze programmate. Prepara un backup verificato di Home Assistant e controlla che ci sia [un solo controllore](#un-solo-controllore). Per le prove senza lavasciuga vedi [i test Docker](ci.md). Per installare il componente scegli una delle due procedure seguenti.

### Installazione da Marketplace

Come amministratore, apri **Impostazioni → Marketplace → Aggiungi da link**. Collega GitHub quando richiesto, inserisci `https://github.com/Victtor968/VZ-Candy` e scegli la categoria Integrazione. Seleziona la versione pubblicata desiderata. Segui l’eventuale richiesta di riavvio di Home Assistant.

Il repository personalizzato è indipendente dall’ammissione al catalogo pubblico. Vedi la [guida ufficiale](https://www.home-assistant.io/integrations/marketplace/).

### Installazione manuale

Copia la [cartella del componente](../custom_components/vz_candy) dalla revisione scelta in `custom_components` dell’istanza. Verifica il percorso `custom_components/vz_candy/manifest.json`, poi riavvia Home Assistant.

### Compilazione del modulo

Dopo l’installazione vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**. Cerca **VZ Candy CBDO485TWME/1-S**. Puoi configurare una sola voce `vz_candy` per istanza.

| Campo | Valore da utilizzare |
| --- | --- |
| Indirizzo IPv4 privato | Lascia vuoto per il rilevamento iniziale oppure inserisci l’indirizzo locale della lavasciuga |
| Chiave locale | Lascia vuoto con il recupero automatico oppure inserisci la chiave di 16 caratteri |
| Confermo di avere il modello CBDO485TWME/1-S con interfaccia 3D_DUAL | Seleziona dopo aver verificato il modello sulla targhetta e l'interfaccia |
| Abilita i comandi locali | Lascia disattivato per provare le sole letture. Abilita successivamente per usare i controlli |
| Recupero automatico della chiave e del catalogo | Seleziona per recuperare la chiave dalla lavatrice e scaricare il catalogo quando abiliti i comandi |
| Catalogo JSON locale | Facoltativo con recupero automatico. In modalità manuale inserisci il [catalogo del modello](catalogo.md) per abilitare i comandi |

Il modulo verifica l’indirizzo privato e richiede una lettura locale. Con il recupero automatico la chiave deve decodificare una risposta cifrata di stato della lavatrice. Il catalogo automatico richiede anche la corrispondenza univoca con la chiave e il modello registrato nell’account. Una lettura manuale in chiaro da sola non autentica il modello o la chiave.

### Rilevamento automatico sulla rete domestica

Con la lavatrice accesa, conferma il modello e lascia vuoto il campo IPv4 nella prima configurazione. Il rilevamento interroga in sola lettura gli indirizzi IPv4 privati sulle interfacce di rete abilitate di Home Assistant, dando precedenza a quella predefinita. Rispetta le sottoreti più piccole e limita la ricerca a una porzione /24 per le reti più grandi, fino a 508 indirizzi e 32 richieste contemporanee. La ricerca ha un limite complessivo di 30 secondi e conserva i risultati già confermati anche se alcuni indirizzi non rispondono entro il limite.

Se appare una lista di indirizzi, seleziona quello della tua Candy. Il rilevamento riconosce le risposte valide di stato di una lavatrice Simply-Fi. L’identificazione precisa del modello e dell’interfaccia avviene mediante la conferma dell’utente e, nel recupero del catalogo, il confronto con l’account Simply-Fi. Anche la chiave viene recuperata automaticamente se lasciata vuota. Nessun ciclo viene avviato durante il rilevamento.

Se non compare alcuna lavatrice o se si trova su una rete separata, inserisci manualmente l’IPv4. Puoi utilizzare l’indirizzo visualizzato dal router. La ricerca avviene solo durante la configurazione iniziale su richiesta; durante il funzionamento normale l’integrazione usa l’indirizzo salvato. La riconfigurazione richiede lo stesso indirizzo.

### Scegli la modalità

| Modalità | Operazioni disponibili |
| --- | --- |
| Sola lettura | Lettura dello stato, della telemetria e richiesta di preparazione delle statistiche. Avvio, arresto e selezione delle impostazioni locali sono disabilitati |
| Controllo completo | Letture, selezioni di programma e opzioni compatibili, avvio e arresto con controllo di sicurezza prima dell'invio |

Inizia in sola lettura. Confronta stato, controllo remoto e orario dell’ultima lettura con la macchina. Se il remoto è disattivato, controlla il pannello e l’oblò. Se i dati non coincidono, resta in sola lettura. Anche in questa modalità VZ Candy invia alla macchina la richiesta di preparazione delle statistiche.

### Riconfigurazione

Quando le letture sono confermate, apri la voce VZ Candy in **Impostazioni → Dispositivi e servizi** e usa la riconfigurazione. Inserisci lo stesso indirizzo e abilita i comandi locali. Seleziona il recupero automatico per accedere una volta a simply-Fi oppure inserisci chiave e catalogo manualmente. La configurazione aggiornata sostituisce le opzioni precedenti. Per tornare in sola lettura, disabilita i comandi. Inserisci nuovamente il catalogo se vuoi conservarlo nella voce.

### Aggiornare una plancia esistente

In controllo completo, **Descrizione programma** passa dal dominio `select` a `sensor`. La migrazione conserva il nome personalizzato quando crea il nuovo sensore. Se esiste già un sensore per la stessa descrizione, le sue impostazioni hanno precedenza. Cerca il nuovo identificativo nella pagina del dispositivo e aggiorna i riferimenti manuali nelle plance, nei modelli e nelle automazioni. **Programma di lavaggio** resta il selettore per scegliere il ciclo.

Controlla anche le automazioni che confrontano il testo del **sensore Programma di lavaggio**. Se più programmi standard condividono il selettore e i dati ricevuti non ne identificano uno solo, il sensore mostra il numero del selettore e l’attributo `ambiguous_program: true`. Per esempio, un confronto con `Rapid 14` può smettere di funzionare. Non attribuire il numero `4` a una variante precisa. Per le notifiche di fine ciclo usa lo stato del sensore Lavasciuga.

**Prima di premere Avvia**, verifica sul selettore del programma l’attributo `start_blocked_reason`. Se vale `ambiguous_drying_program`, due programmi di sola asciugatura condividono la stessa posizione. Scegliere un livello diverso o impostare il ritardo non risolve il conflitto. L’integrazione blocca l’invio. Verifica il catalogo originale prima di riprovare. Non modificare i codici a mano.

Per una plancia personalizzata usa il nuovo ID della descrizione solo nelle righe di lettura. Lascia invariati il selettore del programma e il sensore principale. Per il Rapido mostra una dicitura generica quando la posizione è 4 e il sensore numerico segnala ambiguità. Lo [strumento locale](../scripts/dashboard_compat.py) prepara in memoria una copia della vista italiana di riferimento. Richiede gli ID verificati e rifiuta strutture diverse. Non installa nulla.

## Un solo controllore

Se `candy` è abilitata o ancora caricata allo stesso IPv4, `vz_candy` blocca la configurazione e il caricamento. Il controllo si ripete prima dell’invio dei comandi, anche dopo un’attesa. Per risolvere il conflitto verifica che la macchina sia ferma e senza avvii programmati, poi mantieni attiva una sola integrazione per la lavasciuga. La verifica riguarda lo stesso indirizzo in questa istanza di Home Assistant. Alias, app esterne e altri server rimangono fuori dal suo controllo.

## Plancia e automazioni

La 1.1.0 include la nuova [plancia Lavatrice visuale](plancia.md) derivata dalla configurazione di produzione. Puoi importarla in una vista separata usando gli ID della tua installazione. Le schermate storiche di questo manuale mostrano la precedente plancia di prova. Il componente fornisce le entità da cui costruire la vista. Un dispositivo con catalogo completo ha registrato 32 entità nella prova reale del 25 dicembre 2026. Il numero effettivo dipende dal catalogo, dalla modalità e dai dati comunicati dalla macchina.

### Anteprima della nuova plancia visuale

![Scheda visuale con Special 49′, partenza alle 12:00 e durata stimata di 2 h 9 min.](images/plancia-visuale-ritardo-demo.png)

*Simulazione desktop: Special 49′, 30 °C, 1.200 giri/min e Pronto stiro, con partenza alle 12:00 e durata stimata di 129 minuti.*

![Scheda visuale in asciugatura con 48 minuti residui e programma Rapido codice 4.](images/plancia-visuale-asciugatura-demo.png)

*Simulazione dell’asciugatura: 48 minuti residui, target di asciugatura di 90 minuti e indicazione esplicita dell'ambiguità del codice 4. Temperatura e centrifuga di lavaggio non sono confermate in questa fase.*

![Scheda visuale su smartphone con orario, parametri e fasi su due righe.](images/plancia-visuale-mobile-demo.png)

*Simulazione a 390 px: le informazioni si adattano alla larghezza dello schermo. L'animazione del cestello è illustrativa. Le tre immagini sono ottenute dal codice distribuito con dati sintetici e non rappresentano tre nuovi collaudi sulla macchina reale. Per l'installazione della vista consulta la [guida dedicata](plancia.md).*

### Entità da consultare e controlli da aggiungere

Nella pagina del dispositivo VZ Candy apri l'elenco delle entità e trova le seguenti voci in base al nome e al dominio. I nomi sono quelli delle traduzioni del componente. Usa gli identificativi effettivi della tua installazione anche quando modifichi una plancia già esistente.

| Entità | Tipo | Utilizzo |
| --- | --- | --- |
| Lavasciuga | `sensor` | Stato generale e attributi di telemetria, programma e controllo remoto |
| Controllo remoto | `binary_sensor` | Indicatore del remoto riportato dal firmware |
| Programma di lavaggio | `sensor` | Programma riportato, con eventuale `program_code` e identificativo ricetta |
| Stato ciclo di lavaggio | `sensor` | Fase del ciclo riportata dal firmware |
| Tempo rimanente ciclo | `sensor` | Minuti residui durante Running o Paused |
| Durata stimata lavaggio | `sensor` | Anteprima dal catalogo. Con partenza programmata usa il tempo positivo comunicato dalla macchina |
| Ritardo partenza | `sensor` | Ritardo comunicato dalla macchina |
| Avvio programmato / Fine prevista | `sensor` | Stima degli orari di inizio e fine |
| Target asciugatura | `sensor` | Obiettivo di asciugatura riportato dalla macchina |
| Descrizione programma | `sensor` | Descrizione della selezione o del programma rilevato sulla macchina. È indisponibile se il programma è ambiguo |
| Temperatura lavaggio, Velocità centrifuga, Livello di sporco | `sensor` | Valori comunicati dalla macchina, se disponibili |
| Codice di errore | `sensor` | Ultimo codice ricevuto o conservato in memoria |
| Capacità carico ciclo, Detersivo liquido, Detersivo in polvere | `sensor` | Dati indicativi del catalogo. Le dosi sono livelli da 1/4 a 4/4 |
| Tipologia programma, Programma di lavaggio | `select` | Selezione del prossimo ciclo |
| Temperatura di lavaggio, Velocità centrifuga, Impostazione asciugatura, Livello di sporco | `select` | Impostazioni applicabili al programma selezionato |
| Ritardo partenza | `number` | Ritardo che verrà inviato con il prossimo Avvia lavaggio |
| Avvia lavaggio / Ferma lavaggio | `button` | Avvio o arresto, incluso l'annullamento del ritardo |
| Cicli totali, Cicli di asciugatura totali | `sensor` | Contatori confermati, se disponibili |

In controllo completo puoi aggiungere gli interruttori compatibili col catalogo e **Impostazione programma NFC** per le [ricette aggiuntive](catalogo.md#ricette-aggiuntive). I selettori e gli interruttori preparano il prossimo ciclo. Alcune impostazioni tornano ai valori predefiniti quando cambi programma.

**Avvia lavaggio** invia il comando alla lavasciuga. Il pulsante nativo può agire subito. Nella plancia di prova è stata aggiunta una conferma esplicita.

### Esempio di organizzazione della vista

Questa organizzazione illustrativa usa anche schede standard di Home Assistant e separa le informazioni ricevute dalle impostazioni locali.

| Sezione | Contenuto |
| --- | --- |
| Stato e comandi | Stato generale, orario dell'ultima lettura, durata, fase, controllo remoto e disponibilità di avvio o arresto |
| Programma | Programma in corso o selezionato, obiettivo di asciugatura e orario di partenza quando programmato |
| Programmazione | Tipologia, programma, temperatura, centrifuga, asciugatura, ritardo e opzioni compatibili |
| Diagnostica e consumi | Codice di errore, contatori e, se presente, potenza fornita da una presa con misura dell'assorbimento |

Nella plancia affianca agli indicatori colorati e ai pulsanti una scritta di stato. Mostra solo le azioni pertinenti e richiedi conferma per l’avvio. Aggiornamento manuale, recupero automatico, notifiche di fine ciclo e consumi richiedono configurazioni separate.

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

Durante l’asciugatura la plancia omette temperatura e centrifuga di lavaggio, perché i rispettivi registri possono tornare a zero. Nella schermata storica «codice 4» è l’etichetta della plancia. Il campo `program` del sensore Lavasciuga indica il numero del selettore. L’eventuale `program_code` riporta il registro separato `PrCode`.

## Eseguire un ciclo

### Avviare subito

1. Verifica che il carico sia adatto al programma e all’eventuale asciugatura seguendo il manuale Candy. Controlla la macchina di persona, chiudi l’oblò e attiva il controllo remoto dal pannello.
2. Attendi una lettura confermata, senza allarmi e con stato `Idle` o `Finished`. Verifica sul display che non ci siano cicli o partenze già programmati.
3. Scegli **Tipologia programma**, poi **Programma di lavaggio**. Controlla temperatura, centrifuga, livello di sporco e opzioni applicabili. Per un ciclo combinato scegli **Lavaggio - asciugatura** e verifica l’**Impostazione asciugatura**. I programmi con temperatura o centrifuga fisse usano i valori del catalogo. A 90 °C il comando può [portare lo sporco da Basso a Normale](catalogo.md#programmi-standard).
4. Imposta il campo **Ritardo partenza** a **0 minuti** e ricontrolla tutte le selezioni.
5. Premi **Avvia lavaggio** una sola volta. Se compare una richiesta di conferma, verifica il riepilogo prima di accettare.
6. Attendi la lettura successiva. Verifica lo stato `Running` e confronta programma e impostazioni con il display. In caso di dubbio [evita un secondo invio](#se-avvia-resta-indisponibile-dopo-un-invio).

### Fermare un ciclo

Se devi interrompere un ciclo verifica sulla macchina lo stato effettivo e segui le indicazioni Candy. Quando disponibile, **Ferma lavaggio** invia una richiesta di arresto. Attendi la conferma sul display e una nuova lettura. Il comando via rete può arrivare in ritardo o fallire. In caso di urgenza usa i controlli fisici secondo le istruzioni del produttore.

### Programmare una partenza e annullarla

Prepara il ciclo come sopra, poi scegli un ritardo da 60 a 1.380 minuti a passi di 60 e premi **Avvia lavaggio** una volta. Controlla lo stato `Delayed start programmed` e il **sensore** del ritardo. Il solo valore del campo modificabile non conferma la programmazione.

Per annullare una partenza già programmata premi **Ferma lavaggio**. La plancia di prova chiama questa azione **Annulla partenza**. Il campo del ritardo non è modificabile durante l’attesa programmata.

Lo schema seguente illustra i riquadri con dati della prova Special 49′, lavaggio e asciugatura con Pronto stiro, 30 °C e 1.200 giri/min del [collaudo reale del 25 dicembre 2026](collaudo.md).

| Fase | Stato / orario | Durata | Ritardo confermato / campo modificabile |
| --- | --- | --- | --- |
| Selezione | In attesa, orario mostrato come anteprima | Stima basata sulla selezione | 0 / 120 min |
| Programmazione confermata | Partenza alle 13:02 | 2 h 09 min (129 min) | 120 min / campo non disponibile |
| Dopo l'annullamento | In attesa, orario mostrato come anteprima | Stima basata sulla selezione | 0 / 120 min |

In questa versione di sviluppo **Durata stimata lavaggio** mostra per Special 49′ senza opzioni aggiuntive **129 minuti** con Pronto stiro, 199 con Pronto armadio e 219 con Extra asciutto, se il catalogo corrisponde al profilo provato. Queste anteprime includono lavaggio e asciugatura. Scegliendo invece 90 minuti temporizzati, la stima è 49 + 90 = 139 minuti.

Con Pronto stiro e 120 minuti di ritardo, la fine è prevista fra **4 h 09 min**. Dopo la conferma della programmazione prevale il valore positivo `RemTime` del firmware. Nel collaudo la macchina ha comunicato 129 minuti a programmazione già confermata. La durata può cambiare durante il ciclo.

Dopo l’annullamento controlla lo stato `Idle`, il sensore del ritardo a 0 e il display. Il campo modificabile può conservare **120 minuti di anteprima**, oppure risultare indisponibile se il remoto si disattiva. Prima di un nuovo avvio immediato riportalo a **0 minuti**.

## Telemetria, tempi e asciugatura

### Come leggere i valori

| Dato | Interpretazione |
| --- | --- |
| Ritardo partenza, campo modificabile | Anteprima in minuti. Sono ammessi 0 e multipli di 60 fino a 1.380. Zero richiede l’avvio immediato. |
| Sensore del ritardo | In `Idle`, `DelVal=255` vale 0 minuti. `DelVal=2` vale 120 minuti. Se manca il registro, il sensore resta sconosciuto. Verifica la programmazione sul display. |
| Orario di partenza | Stima ancorata alla prima lettura del ritardo confermato. Può cambiare dopo un riavvio completo o una lunga assenza di dati. |
| Durata | `RemTime` indica i minuti di ciclo, escluso il ritardo. Durante l’attesa programmata consulta la durata stimata. Il tempo residuo vale 0 fino a `Running` o `Paused`. |
| Asciugatura | `DryT` è il livello segnalato dalla Candy. Per verificare l’esecuzione della fase, confronta fase e display della macchina. |
| Fase | `PrPh` è il valore del firmware. Può indicare lavaggio anche durante scarico o centrifuga. L'attributo `physical_phase_reliable` indica il limite di questa telemetria. |
| Codice di errore | `Err=255` resta visibile con significato sconosciuto. La regola di `DelVal` vale solo per il ritardo. |
| Statistiche | I valori già confermati vengono conservati se la preparazione viene rifiutata. |

Il normale conto alla rovescia in ore mantiene l’orario di partenza stimato. Se il programma cambia o il ritardo aumenta, VZ Candy ricalcola l’orario quando riceve un nuovo ritardo positivo. Durante il ciclo, **Fine prevista** somma il residuo positivo all’ora della lettura che lo ha fornito. Una pausa o una nuova stima può spostare la fine. I calcoli usano i minuti effettivi anche al cambio dell’ora.

### Verificare l’ultima lettura

Negli strumenti per sviluppatori apri gli attributi del sensore **Lavasciuga**. Guarda `last_successful_read` per l’ora della risposta effettiva. Un aggiornamento dello stato in Home Assistant può riutilizzare dati precedenti. `telemetry_confirmed` indica se la lettura era recente e confermata all’ultimo aggiornamento. Da solo non autorizza i comandi. `command_pending` e `statistics_pending` segnalano rispettivamente un comando o una lettura dei contatori in corso.

Durante un ciclo o una partenza programmata l’intervallo previsto fra le letture è di circa 20 secondi. In attesa è normalmente di 60 secondi. Se la connessione cade, `Off` può essere dedotto dalla mancata risposta. Verifica sempre sul display lo spegnimento o l’annullamento.

### Asciugatura

| Impostazione | Significato |
| --- | --- |
| Extra asciutto | Obiettivo di asciugatura più elevato |
| Pronto armadio | Obiettivo per riporre i capi |
| Pronto stiro | Obiettivo per lo stiro |
| 30, 60, 90, 120 minuti | Durata di asciugatura selezionata |

Per il solo lavaggio scegli **Lavaggio**. Per la sola asciugatura scegli **Asciugatura**, un programma compatibile e un obiettivo. Se più programmi di sola asciugatura condividono la stessa posizione del selettore, VZ Candy rifiuta l’avvio anche con ritardo. Scegli il programma sul pannello della lavasciuga.

Il sensore Target asciugatura mostra la conferma ricevuta dalla macchina. Quando il valore passa a `cooldown`, la plancia indica il raffreddamento segnalato da Candy. Durante il ciclo, il sensore Tempo rimanente ciclo comprende la stima complessiva fornita dal firmware. Durante il raffreddamento, l’ultimo minuto può restare visualizzato per diversi aggiornamenti. La fine ciclo viene confermata dallo stato Finished.

### Contatori e notifiche

Il totale di lavaggio somma i contatori di temperatura disponibili e può sottostimare i cicli senza riscaldamento. Il totale di asciugatura richiede dati sia per il cotone sia per i sintetici. Se manca un gruppo, il totale resta sconosciuto o conserva il valore precedente. Dopo il caricamento possono ricomparire valori validi salvati da Home Assistant.

Consulta l’attributo `statistics_status`, quando presente.

| Valore | Significato |
| --- | --- |
| `firmware_rejected` | La macchina ha rifiutato la preparazione e manca un dato confermato |
| `firmware_rejected_cached` | Preparazione rifiutata, valore precedente conservato |
| `cached` | Dato memorizzato in attesa di una nuova lettura valida |
| `unknown` | Dato ancora sconosciuto |

Per creare una notifica di fine ciclo scegli come origine il sensore Lavasciuga, usa come transizione Running o Paused → Finished e associa il servizio di notifica del telefono. Usa la telemetria confermata per verificare la fine. Un tempo residuo di zero può comparire anche quando la macchina è in attesa o ha una partenza programmata, quindi la transizione di stato è importante. La ricezione della notifica su iPhone è documentata nel [collaudo reale](collaudo.md).

## Comandi e limiti

Per il ciclo combinato il campo di scrittura `Dry` usa 1 per Extra asciutto, 2 per Pronto armadio, 3 per Pronto stiro, 5 per 120 minuti, 6 per 90, 7 per 60 e 8 per 30. L’asciugatura singola segue il percorso `Option`. Le ricette aggiuntive sono riservate al lavaggio. Il catalogo determina quali scelte appaiono. In caso di nomi duplicati il comando viene respinto. Le selezioni si effettuano tramite Home Assistant, che costruisce il comando a partire dal catalogo. Il perimetro del componente comprende il controllo dei cicli, mentre autodosaggio, diagnostica invasiva e reset di manutenzione restano fuori dal suo supporto.

- **Avvia** richiede remoto attivo e una lettura confermata da non più di 90 secondi. In `Idle` la fase deve essere `Stopped` o `End`. Fasi sconosciute o di errore, dati discordanti in attesa e codice di errore mancante bloccano l’avvio.
- **Ferma** può usare anche una lettura memorizzata da meno di 360 secondi se lo stato, la disponibilità e il remoto lo consentono. Può attendere la conclusione di una richiesta di statistiche.
- Durante l’invio le modifiche a selettori, ritardo e interruttori sono bloccate. VZ Candy ricontrolla ogni comando prima dell’invio e non lo ripete automaticamente. Se durante l’attesa una lettura indica che il programma o le sue impostazioni sono cambiati, l’avvio viene rifiutato. Ricontrolla la selezione. Di norma attende 15 secondi prima di richiedere la rilettura.
- Un HTTP 200 può contenere `ERROR` o `NO GET`. Anche dopo `OK` o `SUCCESS` verifica il display e la lettura successiva. Evita tentativi automatici dopo un timeout.

### Se la macchina segnala un errore

Controlla il pannello e segui il manuale Candy. Per i codici riconosciuti, Home Assistant può mostrare una notifica persistente. L’attributo `error_code_source: cached` indica un codice conservato. Il valore `Err=255` ha significato sconosciuto. Da solo non impedisce l’avvio, ma non cancella un allarme precedente. Finché l’allarme è in memoria, per sbloccare l’avvio occorre una lettura coerente con `Err=0`, senza stato o fase di errore.

### Se Avvia resta indisponibile dopo un invio

Una risposta HTTP vuota lascia l’esito incerto e genera un avviso nel registro. Anche con una risposta positiva, se la macchina continua a indicare attesa o fine ciclo, VZ Candy blocca un secondo avvio. Il blocco riguarda anche la partenza ritardata. Le letture da cache e le disconnessioni non lo rimuovono.

1. Controlla il display e attendi una nuova lettura. Se Candy conferma un ciclo, una pausa o una partenza programmata, usa i controlli previsti per quello stato.
2. Solo se hai verificato di persona che la macchina è ferma e senza programmazioni, disattiva il remoto dal pannello. Attendi che Home Assistant rilevi `Idle` con fase `Stopped` o `End` e remoto disattivato. Poi riattiva il remoto. Anche una lettura diretta di macchina spenta rimuove il blocco del secondo invio.

**Dopo un riavvio.** Il blocco del secondo invio e quello dovuto a un allarme restano in memoria quando ricarichi la voce. Un riavvio completo di Home Assistant li elimina entrambi. Prima di riattivare il remoto o avviare un ciclo controlla di persona che l’allarme sia risolto e che la macchina sia ferma e senza programmazioni.

## Risoluzione dei problemi

| Sintomo | Verifica |
| --- | --- |
| Configurazione rifiutata | Controlla modello, interfaccia, versione Core, indirizzo, chiave e catalogo del modello. |
| Conflitto con Candy | Controlla le integrazioni attive e assicurati che una sola gestisca quello stesso indirizzo. |
| Avvio indisponibile | Controlla l’oblò, il remoto, lo stato `Idle` o `Finished`, la fase, gli allarmi e l’ora della lettura. Vedi [comandi e limiti](#comandi-e-limiti). |
| Ultimo stato non confermato | Attendi il prossimo aggiornamento della telemetria. Se persiste usa Aggiorna dati una volta, se configurato. |
| Comando senza conferma o rifiutato | Verifica il display e lo stato successivo prima di un nuovo tentativo. |
| Sensore programma numerico o diverso dalla selezione | Nel collaudo storico il sensore indicava Rapid 14 dopo la scelta di Rapido 30. Questa versione mostra solo il numero del selettore se il programma è ambiguo. Confronta codice, durata e display e [verifica le automazioni](#aggiornare-una-plancia-esistente). |
| Statistiche sconosciute | Il firmware può rifiutare la richiesta. I contatori già confermati dalla voce vengono conservati quando disponibili. |
| Asciugatura assente sul display | Controlla la tipologia combinata, la selezione dell’asciugatura e il target restituito. |
| Avvio ritardato dopo un annullamento | Controlla l’anteprima del ritardo e impostala a 0 per avviare subito. |
| Notifica non arrivata | Controlla lo stato Finished, il sensore usato dall'automazione, l'attivazione dell'automazione e il servizio di notifica del telefono. |

Per chiedere assistenza indica versione di Core, revisione installata, modalità, stato e fase osservati. Puoi scaricare la diagnostica dalla voce dell’integrazione. Prima di condividerla controlla che non contenga informazioni personali. Ometti le credenziali e i dati identificativi della rete e dell’apparecchio.

Consulta il [collaudo](collaudo.md), il [grafico di tempo residuo e assorbimento del ciclo reale](images/ciclo-rapido-30.png) e la [guida ai test Docker](ci.md).
