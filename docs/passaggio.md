# Passaggio dal dominio candy

Questa è una procedura per un futuro collaudo autorizzato. Il repository non installa componenti e non modifica il registro di Home Assistant.

## Prima del passaggio

1. Verifica che Core sia almeno alla versione 2026.12.3. Attendi che la lavasciuga sia ferma e senza partenze programmate. Annota l’ora dell’ultima lettura, i contatori e i dati disponibili.
2. Esegui un backup completo e salva separatamente il vecchio componente e la plancia. Verifica checksum, leggibilità, chiave di ripristino e possibilità di ripristinare in un ambiente isolato. Se il recupero è incerto, fermati.
3. Inventaria le entità effettive e le dipendenze di plancia, notifiche, automazioni, scene, script e statistiche. Il conteggio storico di 34 entità rappresenta il vecchio sistema. Le entità opzionali dipendono da catalogo, modalità e registri presenti.
4. In una copia isolata disattiva la vecchia voce relativa alla stessa macchina, senza eliminarla. Il nuovo dominio rifiuta una voce `candy` attiva allo stesso IP durante la configurazione e prima dei comandi. L’indirizzo è un controllo locale e non riconosce alias di rete o comandi emessi da altre applicazioni. Mantieni un solo controllore.
5. Segui [la guida](../README.md) in modalità di monitoraggio. Confronta gli stati prima di abilitare i comandi.

## Catalogo

Per controllare la macchina è necessario scegliere **una sola** sorgente di programmi.

- **Copia dalla voce disabilitata** richiede una sola voce `candy` per lo stesso indirizzo, disabilitata e con il profilo esatto. Vengono copiati solo i campi previsti dei programmi. La chiave va inserita separatamente. La voce precedente rimane intatta.
- **Catalogo JSON locale** deve contenere `device_model` uguale a `CBDO485TWME/1-S`, `interface_type` uguale a `3D_DUAL` e un elenco `simply_fi_programs` con i programmi effettivi. `simply_fi_downloadable_programs` è facoltativo. Ogni programma ha nome `name`, posizione `position` e `command_parameters` con il selettore del modello e le impostazioni del produttore. Sono accettate anche le strutture annidate del vecchio catalogo. Non incollare configurazioni complete, chiavi o esportazioni di account. Evita dati di altri modelli e cataloghi inventati. Le fixture servono solo alle simulazioni.

Se il modello o il catalogo non sono disponibili, mantieni il solo monitoraggio. Il controllo formale non dimostra la provenienza del catalogo. La voce può essere riconfigurata allo stesso IPv4. Dopo un cambio di modalità i pulsanti già registrati possono restare visibili come indisponibili.

## Confronto in sola lettura

`scripts/plan_migration.py` accetta su standard input due inventari minimi. Per ciascun registro fornisci solo le entità della singola macchina. Il campo `entry` deve corrispondere al prefisso dei rispettivi `unique_id`. Esempio ridotto e fittizio.

```json
{
  "old": {
    "platform": "candy",
    "model": "CBDO485TWME/1-S",
    "entry": "old1",
    "entities": [{"entity_id":"sensor.ritardo","unique_id":"old1-wash_delay"}]
  },
  "new": {
    "platform": "vz_candy",
    "model": "CBDO485TWME/1-S",
    "entry": "new2",
    "entities": [{"entity_id":"sensor.ritardo_2","unique_id":"new2-wash_delay"}]
  }
}
```

```sh
docker compose run --rm -T test python -m scripts.plan_migration < /percorso/privato/inventari.json
```

Il confronto usa il dominio dell’entità e il suffisso funzionale del suo identificativo univoco. I nomi visualizzati sono irrilevanti. L’esito 0 indica una corrispondenza uno a uno dei campi analizzati, 1 segnala elementi mancanti o aggiuntivi, 2 input non valido o ambiguo. Il risultato contiene identificativi locali e va tenuto privato. Verifica a mano anche unità, stato, semantica, `device_id` e collegamenti. La [registrazione delle entità in Home Assistant](https://developers.home-assistant.io/docs/entity_registry_index/) distingue la piattaforma di integrazione. Non è prevista la migrazione automatica di registro, storico, statistiche a lungo termine o riferimenti Lovelace.

## Collaudo fisico da autorizzare

Confronta prima in sola lettura tempi, `DryT`, fase, controllo remoto e statistiche. Con il proprietario presente e una nuova autorizzazione, esegui una sola programmazione ritardata di Special 49′ a 30 °C e 1.200 giri/min con Pronto stiro. Controlla che il ritardo sia davvero di 120 minuti prima dell’invio. Verifica letture successive, orario stabile, icona e durata sul display. Nel precedente collaudo del fork il riferimento era `DryT=3` e `RemTime=129`. Annulla prima dell’avvio e controlla il ritorno in attesa, il ritardo del sensore a 0 e la sola anteprima a 120. Registra eventuali differenze. Un intero ciclo combinato, le notifiche e il recupero da perdita di connessione richiedono prove separate.

## Ritorno alla configurazione precedente

Dopo aver verificato fisicamente l’assenza di un ciclo o di un ritardo attivo, disabilita `vz_candy`. Riabilita la vecchia voce `candy`, ricollega le eventuali dipendenze modificate e verifica identificativi, disponibilità e contatori rispetto all’inventario. Se il risultato non coincide, interrompi il collaudo e usa il backup verificato secondo la procedura concordata. Non cancellare il vecchio registro e non modificare direttamente `.storage`.
