# Collaudo della plancia distribuibile

Revisione `8d2bab2f89f67c29eefb641ec1267afb12b38518`, 30 dicembre 2026.

La vista nuova del Raspberry è stata letta senza modificarla. Tutti i 24 riferimenti alle entità Candy sono registrati. Il generatore con le opzioni locali ha riprodotto le tre sezioni rispettivamente con 4, 2 e 8 schede. Nel modello distribuito gli identificativi della casa sono sostituiti da segnaposto; le schede dipendenti da prese, sensori energetici o automazioni sono facoltative. Il componente serve le risorse statiche, e la prova runtime ha verificato il contenuto HTTP dei tre moduli e l’esclusione del file di configurazione.

Entrambe le suite Docker (Core 2026.12.3 e 2026.12.4) hanno superato 1.050 test senza fallimenti o salti, con 100% di copertura delle istruzioni e combinata. Ruff, C901, formattazione, ty, benchmark, Hassfest, wheel e runtime ufficiale sono superati. La suite Node 22 ha superato i sette casi JavaScript. Le nuove immagini del manuale sono generate dalla scheda con dati simulati e verificate a viewport 900 e 390 px, senza overflow orizzontale o eccezioni JavaScript.

[Metriche e impronte delle immagini](verification.json) · [Guida alla plancia](../../plancia.md) · [Riproduzione in Docker](../../ci.md). L’installazione della nuova versione tramite Marketplace sulla macchina reale è ancora da effettuare.
