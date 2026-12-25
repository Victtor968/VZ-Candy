# Catalogo JSON locale

[English catalog guide](catalog.en.md) · [Manuale utente](manuale.md)

Il catalogo descrive i programmi della propria Candy CBDO485TWME/1-S con interfaccia `3D_DUAL`. Il componente usa queste informazioni per mostrare le selezioni compatibili e costruire i comandi locali.

## Prima di compilare il modulo

- Per il monitoraggio puoi lasciare vuoto il catalogo con **Abilita i comandi locali** disattivato.
- Per comandare la macchina serve una copia locale attendibile del catalogo del modello esatto. L'integrazione non effettua una ricerca del catalogo via cloud.
- Conserva la chiave locale nel relativo campo del modulo e mantieni i dati di account e le credenziali fuori dal JSON. Incolla esclusivamente il catalogo pertinente alla lavasciuga.

## Struttura

Il catalogo deve essere un oggetto JSON di massimo 1.000.000 di caratteri. Questo esempio mostra soltanto la struttura minima per la lettura. L’elenco vuoto impedisce di abilitare i comandi.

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

Ogni programma include `name`, `position` e i relativi parametri. Il componente accetta l'oggetto direttamente oppure racchiuso in `program`. I parametri possono essere forniti in `command_parameters` o `parameters`, come mappa di chiavi e valori oppure come elenco con campi `name` e `validation` (anche racchiusi in `command_parameter`).

| Informazione del catalogo | Utilizzo |
| --- | --- |
| `name` | Identità del programma, utilizzata per la visualizzazione del nome nella lingua scelta |
| `position` | Posizione nel catalogo; le voci con posizione 0 vengono escluse dai programmi standard |
| `selector_position` | Posizione del selettore utilizzata dal comando. La convalida richiede un valore da 1 a 255 |
| `pr_code` | Codice utilizzato anche per associare il programma alla telemetria |
| `program_type`, `selector_position_dry`, `dry` | Tipo (`W`, `D` o `WD` dopo la normalizzazione) e compatibilità di asciugatura, secondo i dati specifici del programma |
| `default_temperature`, `maximum_temperature`, `default_spin_speed`, `maximum_spin_speed` | Valori predefiniti e limiti di temperatura e centrifuga. In convalida, un valore predefinito deve rientrare fra 0 e 90 °C o fra 0 e 1.400 giri/min, rispettivamente, oppure essere 255 se così previsto dal firmware |
| `minimum_soil_level`, `maximum_soil_level`, `default_soil_level` | Intervallo e livello di sporco predefinito |
| `available_options`, `steam`, `steam_type` | Opzioni compatibili con il programma |
| `default_duration`, `remaining_time_soil_max`, `remaining_time_soil_medium`, `remaining_time_soil_min` | Dati utilizzati per le stime di durata |
| `max_cycle_capacity`, `liquid_detergent_dose`, `powder_detergent_dose` | Metadati del catalogo per le informazioni aggiuntive, se disponibili |

I valori devono provenire dal catalogo effettivo del modello. In particolare, `position`, `selector_position` e `pr_code` sono campi distinti e vanno preservati. La posizione del selettore e i flag di compatibilità influiscono sui comandi. I metadati del detersivo sono informativi e non attivano l’autodosaggio.

### Ricette aggiuntive

L'elenco facoltativo `simply_fi_downloadable_programs` conserva gli attributi `name`, `position`, `temperature`, `parent`, `spin_speed`, `soil_level`, `options` e `steam` presenti nel catalogo. Il componente abbina le ricette riconosciute e dotate di traduzione a un programma standard del modello. Una ricetta non riconosciuta o priva di una corrispondenza può essere esclusa. Le ricette aggiuntive sono dedicate al lavaggio.

## Inserimento e riconfigurazione

1. In **Impostazioni → Dispositivi e servizi**, apri la configurazione di VZ Candy.
2. Conferma il modello, inserisci l’indirizzo IPv4 locale e la chiave nel campo apposito.
3. Per il controllo completo attiva **Abilita i comandi locali** e incolla l'oggetto JSON in **Catalogo JSON locale**.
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
| Ricetta non visibile | Verifica che sia riconosciuta e associabile a un programma standard presente nel catalogo del modello |

La convalida formale del catalogo e la lettura della telemetria verificano l'input e la risposta locale. La provenienza dei programmi dipende dal catalogo fornito. Se hai dubbi sui valori, rimani in sola lettura e confronta il catalogo con la macchina. Vedi anche [requisiti e limiti](../README.md).
