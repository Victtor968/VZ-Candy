# Catalogo JSON locale

[English catalog guide](catalog.en.md) · [Manuale utente](manuale.md)

Questa guida descrive la [versione di sviluppo](../README.md). Il catalogo della Candy CBDO485TWME/1-S con interfaccia `3D_DUAL` determina le scelte disponibili e i comandi locali.

## Prima di compilare il modulo

- Per il monitoraggio puoi lasciare vuoto il catalogo con **Abilita i comandi locali** disattivato.
- Per comandare la macchina serve il catalogo del modello esatto. Il recupero automatico lo scarica da simply-Fi associandolo alla chiave locale verificata, durante la configurazione. Per l’importazione manuale usa i dati di configurazione che possiedi già. Le traduzioni incluse e i file di test non sostituiscono i dati originali.
- Conserva la chiave locale nel relativo campo del modulo e mantieni i dati di account e le credenziali fuori dal JSON. Incolla esclusivamente il catalogo pertinente alla lavasciuga.

## Struttura

Incolla un solo oggetto JSON di massimo 1.000.000 di caratteri. Ogni chiave deve essere univoca nel proprio oggetto, anche negli oggetti annidati. Questo esempio è valido in sola lettura. Gli elenchi vuoti impediscono di abilitare i comandi.

```json
{
  "device_model": "CBDO485TWME/1-S",
  "interface_type": "3D_DUAL",
  "simply_fi_programs": [],
  "simply_fi_downloadable_programs": []
}
```

| Campo | Funzione |
| --- | --- |
| `device_model` | Identificativo del modello, CBDO485TWME/1-S |
| `interface_type` | Interfaccia `3D_DUAL` |
| `simply_fi_programs` | Elenco dei programmi standard. Per il controllo completo serve almeno un programma valido |
| `simply_fi_downloadable_programs` | Elenco facoltativo delle ricette aggiuntive per il lavaggio |

### Programmi standard

Ogni programma include `name`, `position` e i relativi parametri. Il componente accetta l'oggetto direttamente oppure racchiuso in `program`. Usa un solo campo per i parametri, `command_parameters` oppure `parameters`. Sono ammessi una mappa di chiavi e valori oppure un elenco con campi `name` e `validation` (anche racchiusi in `command_parameter`).

| Informazione del catalogo | Utilizzo |
| --- | --- |
| `name` | Identificativo originale, usato per la traduzione. Il nome visualizzato deve essere non vuoto, entro 255 caratteri. I caratteri non stampabili e i valori riservati `unknown` e `unavailable` vengono rifiutati |
| `position` | Posizione nel catalogo. La posizione 0 è esclusa dalla selezione |
| `selector_position` | Posizione del selettore utilizzata dal comando. La convalida richiede un valore da 1 a 255 |
| `pr_code` | Codice da 0 a 255 per associare il programma alla telemetria |
| `program_type`, `selector_position_dry`, `dry` | Tipo (`W`, `D` o `WD`) e compatibilità di asciugatura. Il selettore di asciugatura usa le posizioni da 1 a 255. Campo assente, stringa vuota e 0 indicano che non è specificata una posizione |
| `default_temperature`, `maximum_temperature`, `default_spin_speed`, `maximum_spin_speed` | Predefiniti e massimi. Temperatura intera da 0 a 90 °C e centrifuga da 0 a 1.400 giri/min a passi di 100. Il predefinito deve rispettare il massimo. Fa eccezione il codice speciale 255, da conservare solo se presente in origine |
| `minimum_soil_level`, `maximum_soil_level`, `default_soil_level` | Minimo e massimo ordinati da 0 a 3. Predefinito compreso nell’intervallo o valore speciale 9 o 255. Se minimo e massimo sono 255, anche il predefinito deve essere 255 e il controllo è assente |
| `available_options`, `steam`, `steam_type` | Opzioni compatibili con il programma |
| `default_duration`, `remaining_time_soil_max`, `remaining_time_soil_medium`, `remaining_time_soil_min` | Dati utilizzati per le stime di durata |
| `max_cycle_capacity`, `liquid_detergent_dose`, `powder_detergent_dose` | Capacità del programma e dosi informative da 1/4 a 4/4. Valori di dose superiori a 4 restano sconosciuti |

I valori devono provenire dal catalogo effettivo del modello. In particolare, `position`, `selector_position` e `pr_code` sono campi distinti e vanno preservati. Evita parametri ripetuti. Per i campi numerici di comando usa gli interi o le stringhe di cifre decimali del catalogo, senza frazioni o valori booleani. I livelli del detersivo non attivano l’autodosaggio.

Le scelte mostrate dipendono dal programma. Il selettore di temperatura propone 0, 20, 30, 40, 60 e 90 °C entro il massimo previsto. La centrifuga offre un sottoinsieme dei valori ammessi. Un massimo di 255 rende indisponibile il rispettivo selettore. Per lo sporco, i livelli 1, 2 e 3 corrispondono a Basso, Normale e Alto. Puoi scegliere solo i livelli previsti nell’intervallo regolabile del programma.

**Sporco a 90 °C.** Se Basso è già il livello predefinito, rimane invariato. Se scegli Basso al posto di un altro livello predefinito, sia il comando sia la stima della durata usano Normale. Se il programma esclude Normale, in questo secondo caso l’integrazione rifiuta l’avvio e lascia la durata sconosciuta.

### Ricette aggiuntive

L'elenco facoltativo `simply_fi_downloadable_programs` conserva gli attributi `name`, `position`, `temperature`, `parent`, `spin_speed`, `soil_level`, `options` e `steam` presenti nel catalogo. Il campo `parent` identifica un gruppo nella [tabella di corrispondenza](../custom_components/vz_candy/client/parent_to_program.json). Conserva il valore originale anche se differisce dalla posizione del programma. Per le ricette riconosciute, la posizione deve essere fra 1 e 255, la temperatura fra 0 e 90 °C e lo sporco fra 0 e 3. La centrifuga accetta multipli di 100 da 0 a 1.400 giri/min oppure `MAX`, che usa il massimo della base.

Ogni ricetta riconosciuta e associata a una base deve avere una `position` univoca. Ad esempio, `56` e `"056"` indicano la stessa posizione. Una posizione duplicata impedisce l’importazione per il controllo completo. Se un catalogo già salvato contiene duplicati, non è possibile avviare le ricette interessate.

Per visualizzarle scegli **Lavaggio**, attiva **Impostazione programma NFC** e apri **Programma di lavaggio**. Le ricette devono avere una traduzione e una base di lavaggio `W` compatibile.

Quando abiliti i comandi, una ricetta abbinata a una base di asciugatura (`D`) o combinata (`WD`) impedisce l’importazione. Nelle voci già salvate queste ricette rimangono nascoste. La temperatura della ricetta è fissa. Centrifuga e sporco vengono determinati dalla ricetta e dalla base. Se disattivi il filtro, ricontrolla il programma e le impostazioni prima dell’avvio.

## Inserimento e riconfigurazione

1. In **Impostazioni → Dispositivi e servizi**, apri la configurazione di VZ Candy.
2. Conferma il modello e l’interfaccia, inserisci l’indirizzo IPv4 locale e la chiave nel campo apposito.
3. Per il controllo completo attiva **Abilita i comandi locali** e incolla l’oggetto JSON in **Catalogo JSON locale**. Se preferisci il recupero automatico, lascia il JSON vuoto, seleziona il recupero automatico e accedi al tuo account simply-Fi quando richiesto.
4. Verifica che il catalogo venga accettato, attendi una lettura confermata e controlla che la lista programmi e le selezioni disponibili siano coerenti con il dispositivo.
5. In riconfigurazione usa lo stesso indirizzo, reinserisci la chiave e incolla di nuovo il JSON se vuoi mantenere il catalogo.

Salvare senza JSON in sola lettura rimuove il catalogo dalla voce. Alcuni controlli precedentemente registrati possono restare visibili come indisponibili.

## Se la configurazione o un'opzione viene rifiutata

| Controllo | Cosa verificare |
| --- | --- |
| Modello e interfaccia | Il catalogo appartiene esattamente alla CBDO485TWME/1-S con interfaccia 3D_DUAL |
| Forma del documento | L'oggetto JSON è sintatticamente valido, rispetta il limite di lunghezza e gli elenchi hanno il formato previsto |
| Programmi | È presente almeno un programma standard valido per il controllo completo, con i valori effettivi del proprio catalogo |
| Connessione | L'indirizzo e la chiave sono corretti, la lavasciuga risponde e non è attivo un altro controllore allo stesso IPv4 |
| Opzione indisponibile | Verifica se il catalogo prevede l'opzione per il programma selezionato. Alcuni programmi hanno temperatura o centrifuga fisse |
| Ricetta non visibile | Controlla la tipologia Lavaggio, l’interruttore NFC e la presenza di una base compatibile |
| Avvio rifiutato per ambiguità | Controlla eventuali nomi visualizzati uguali, basi o posizioni di ricette duplicate oppure programmi di sola asciugatura con la stessa `selector_position`. Usa un programma identificabile con certezza |

Il controllo del formato e la lettura locale non certificano la provenienza del catalogo. Se hai dubbi sui valori, rimani in sola lettura e confronta il catalogo con la macchina. Vedi anche [requisiti e limiti](../README.md).
