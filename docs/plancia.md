# Plancia Lavatrice inclusa in VZ Candy 1.1.0

[English instructions](dashboard.en.md) · [Manuale](manuale.md)

La vista distribuita deriva dalla plancia di produzione della Candy CBDO485TWME/1-S. Include la rappresentazione originale della lavasciuga, l'animazione illustrativa delle fasi, stato e comandi, programmazione, opzioni aggiuntive, avvio e annullamento con conferma. La scheda comunica la telemetria ricevuta dal firmware e non invia comandi. I pulsanti nativi conservano le protezioni del componente.

La plancia si aggiunge su richiesta a una installazione in modalità controllo completo. Le risorse JavaScript sono fornite con il componente e servite da Home Assistant sulla rete locale. L'integrazione non modifica le viste esistenti, le automazioni o le risorse Lovelace automaticamente. L'indicazione di un cesto in movimento è illustrativa e segue la fase confermata, senza sensori di movimento fisici.

![VZ Candy visual dashboard — simulated delayed start](images/plancia-visuale-ritardo-demo.png)

*Anteprima desktop simulata. Vedi anche le immagini dell’asciugatura e della vista mobile nel [manuale](manuale.md#anteprima-della-nuova-plancia-visuale).*

## Installazione della vista

1. Installa VZ Candy 1.1.0, configura il modello esatto con controllo completo e verifica la disponibilità delle entità.
2. In Home Assistant attiva la modalità avanzata del profilo, accedi a **Impostazioni → Plance → Risorse** e aggiungi come modulo JavaScript il percorso `/vz_candy/dashboard/vz-candy-visual-v1.js`. Se avevi già una precedente versione locale della scheda, sostituisci la relativa risorsa per evitare due moduli che registrano lo stesso tipo di scheda.
3. Genera il JSON della vista usando il registro delle entità dell'installazione di destinazione. Dal PC con accesso alla cartella di configurazione di Home Assistant o dal suo terminale con Python 3, esegui il programma incluso. Sostituisci `/config` con il percorso reale della cartella montata sul tuo sistema.

   ```sh
   python3 /config/custom_components/vz_candy/dashboard/render.py \
     --registry /config/.storage/core.entity_registry > lavatrice.json
   ```

   Il programma legge esclusivamente il registro locale e scrive su standard output un JSON, valido anche come YAML. Risolve gli identificativi in base agli ID univoci delle entità VZ Candy, anche se sono state rinominate. Richiede una sola voce VZ Candy e verifica la presenza delle entità necessarie al controllo completo. Conserva localmente il registro e il file generato.

4. Crea una nuova plancia vuota o aggiungi una vista alla tua plancia. Apri **Modifica plancia → Editor di configurazione grezza**. Per una plancia vuota usa il contenuto completo di `lavatrice.json`. Per una plancia esistente aggiungi esclusivamente l'oggetto sotto `views`, conservando le altre viste. Verifica che il percorso `vz-candy` sia univoco. Salva e ricarica la pagina.
5. Con la macchina ferma, controlla il rendering, le entità e la conferma dei pulsanti. Durante una partenza ritardata verifica l'orario e la durata, e usa **Annulla partenza** al termine della prova.

Il [modello della vista](../custom_components/vz_candy/dashboard/view.it.json) contiene identificativi segnaposto. Usa il generatore per ottenere valori effettivi. Le etichette della plancia sono italiane.

I passaggi di registrazione del modulo seguono la [documentazione ufficiale delle risorse Home Assistant](https://contributors.home-assistant.io/frontend/custom-ui/resources/).

## Consumi e recupero aggiuntivo

La vista usata nel collaudo dispone anche di un'automazione locale di recupero e sensori di una presa con misura dell'energia. Sono componenti opzionali del proprio impianto e non vengono creati dall'integrazione. La vista predefinita li omette. Se li hai già configurati, passa al generatore i relativi identificativi registrati, ad esempio:

```sh
python3 /config/custom_components/vz_candy/dashboard/render.py \
  --registry /config/.storage/core.entity_registry \
  --recovery automation.example_recovery \
  --power sensor.example_power \
  --power-state sensor.example_power_state \
  --energy-today sensor.example_energy_today \
  --energy-month sensor.example_energy_month > lavatrice.json
```

Ogni opzione è indipendente e il generatore rifiuta riferimenti inesistenti o di dominio errato. Le schede dei consumi e il grafico appaiono solo per le entità associate. I comandi per il recupero e le misure di energia dipendono dalle configurazioni locali qui selezionate.

## Verifiche

I test Python verificano il legame con il registro, l'assenza di riferimenti personali, la disponibilità delle risorse e i template Home Assistant. Il servizio Docker `dashboard` prova la telemetria JavaScript con dati simulati, inclusi ritardo, stima, asciugatura, ambiguità dei Rapidi e telemetria non confermata. La [guida CI](ci.md) descrive i comandi riproducibili.

Le schermate del manuale sono riproducibili dal repository con `python3 -m http.server 8898 --bind 127.0.0.1`, aprendo `http://127.0.0.1:8898/tests/dashboard/preview.html` nel browser. Per la scena di asciugatura aggiungi `?sample=drying`. La pagina usa un orologio e una telemetria sintetici. Chiudi il server locale al termine.

Il [verbale di verifica della revisione](evidence/2026-12-30-8d2bab2-dashboard/report.it.md) contiene conteggi e impronte delle immagini.

### Aggiornamento dalla versione precedente

Se dopo l’aggiornamento la scheda mostra ancora Lavaggio al posto di Centrifuga, ricarica la plancia e, se necessario, aggiorna la cache del frontend della Companion App. Non eliminare la configurazione dell’integrazione o i dati di Home Assistant. La centrifuga è dedotta dalla sequenza delle fasi, non misurata; la presa di potenza è facoltativa.
