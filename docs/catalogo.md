# Catalogo JSON locale

Per monitorare la lavasciuga lascia **Abilita i comandi locali** disattivato. Per comandarla serve il catalogo della tua CBDO485TWME/1-S con interfaccia `3D_DUAL`. La chiave locale va inserita nel suo campo separato. Evita di incollare configurazioni complete, dati di account o credenziali.

Il catalogo deve essere un oggetto JSON di massimo 1.000.000 di caratteri. Questo esempio mostra soltanto la struttura minima per la lettura. L’elenco vuoto impedisce di abilitare i comandi.

```json
{
  "device_model": "CBDO485TWME/1-S",
  "interface_type": "3D_DUAL",
  "simply_fi_programs": [],
  "simply_fi_downloadable_programs": []
}
```

Per i comandi, `simply_fi_programs` deve contenere almeno un programma valido. Ogni programma ha un nome `name`, una posizione `position` e i parametri `command_parameters`. Utilizza solo i valori effettivi del modello, inclusi il selettore `selector_position` e le impostazioni del produttore. L’elenco `simply_fi_downloadable_programs` è facoltativo e contiene le ricette aggiuntive.

In **Impostazioni → Dispositivi e servizi**, apri la configurazione di VZ Candy. Conferma il modello, inserisci l’indirizzo e la chiave, abilita i comandi e incolla il catalogo. In riconfigurazione inserisci di nuovo il JSON se vuoi mantenere i programmi. Salvare senza JSON in sola lettura rimuove il catalogo dalla voce. Alcuni controlli registrati possono restare visibili come indisponibili.

Se la configurazione viene rifiutata, verifica i dati e l’eventuale presenza di un altro controllore. Il controllo formale del catalogo e la lettura della telemetria non certificano la provenienza dei programmi. Se hai dubbi sui valori, rimani in sola lettura. Vedi anche [requisiti e limiti](../README.md).
