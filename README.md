# VZ Candy

[English overview](README.en.md) · [English user manual](docs/manual.en.md) · [Manuale italiano](docs/manuale.md)

Integrazione personalizzata indipendente per Home Assistant dedicata alla lavasciuga **Candy CBDO485TWME/1-S** con interfaccia **3D_DUAL**. Il dominio è `vz_candy`. L’integrazione opera localmente sulla rete domestica dopo la configurazione. Il catalogo può essere recuperato una sola volta da simply-Fi.

Prima di configurarla, verifica il [modello sulla targhetta](docs/manuale.md#dove-trovare-la-targhetta) e, separatamente, l’interfaccia. Il supporto riguarda solo questo modello.

> **Versione stabile 1.1.0.** Questa revisione del [manifest](custom_components/vz_candy/manifest.json) aggiunge ricerca LAN, recupero della chiave e catalogo simply-Fi in configurazione, con funzionamento locale successivo. Include le correzioni successive alla [release v1.0.0](https://github.com/Victtor968/VZ-Candy/tree/v1.0.0). Per la precedente versione stabile consulta il [manuale del tag](https://github.com/Victtor968/VZ-Candy/blob/v1.0.0/docs/manuale.md).

## Funzionalità

- Riconoscimento della centrifuga dopo l’ultimo risciacquo e nel programma dedicato (scarico se impostato a zero); il valore firmware originale resta disponibile. Nessuna presa di potenza necessaria.

- Monitoraggio di stato, fase comunicata dal firmware, tempo residuo e disponibilità del controllo remoto.
- [Plancia Lavatrice visuale inclusa](docs/plancia.md), configurabile a partire dalle entità locali.
- Selezione di programmi, temperatura, centrifuga e opzioni compatibili con il catalogo locale.
- Lavaggio, asciugatura singola e ciclo combinato, inclusi livelli di asciugatura e durate temporizzate.
- Partenza ritardata in ore, con orario di avvio stimato e annullamento.
- Gestione della telemetria scaduta, delle risposte di errore e delle statistiche confermate.
- Blocco in caso di conflitto con una voce `candy` abilitata o caricata allo stesso IPv4 nella stessa istanza di Home Assistant.

## Requisiti

| Requisito | Valore |
| --- | --- |
| Home Assistant Core | 2026.12.3 o successivo |
| Modello | CBDO485TWME/1-S |
| Interfaccia | 3D_DUAL |
| Connessione | IPv4 privato stabile e chiave locale recuperata automaticamente o inserita manualmente |
| Per i comandi | Catalogo dello stesso modello, recuperato da simply-Fi in configurazione o importato da JSON |
| Python di sviluppo | 3.14.2 o successivo nella serie 3.14 |

La [CI](docs/ci.md) prova in Docker la versione minima e la stabile di Core. Il [collaudo hardware](docs/collaudo.md) riguarda solo le revisioni e i programmi indicati nel registro.

<!-- ha-marketplace:exclude-start -->

## Installazione tramite Marketplace

Come amministratore, apri **Impostazioni → Marketplace → Aggiungi da link**, collega GitHub, inserisci `https://github.com/Victtor968/VZ-Candy` e scegli la categoria Integrazione. Seleziona la versione pubblicata desiderata. L’ammissione al catalogo pubblico è separata.

[Apri VZ Candy nel Marketplace di Home Assistant](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Victtor968&repository=VZ-Candy&category=integration).

[Requisiti ufficiali del Marketplace](https://contributors.home-assistant.io/marketplace/guides/catalog/).

## Installazione manuale

1. Prepara un backup verificato di Home Assistant. Accertati che la macchina sia ferma e senza partenze programmate.
2. Copia [la cartella del componente](custom_components/vz_candy) della revisione scelta in `custom_components`, poi riavvia Core.
3. In **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** cerca **VZ Candy CBDO485TWME/1-S**.
4. Conferma modello e interfaccia, lascia vuoti indirizzo e chiave per cercare la lavatrice nella LAN, seleziona l’indirizzo trovato e lascia disattivati i comandi locali. In alternativa inserisci la chiave.
5. Confronta la prima lettura con il display. Per abilitare i comandi usa **Riconfigura**, attiva i comandi e il recupero automatico, quindi accedi una volta a simply-Fi. Puoi anche importare il [catalogo JSON locale](docs/catalogo.md) manualmente. Dopo il salvataggio non serve Internet per il controllo della macchina.

Il protocollo usa HTTP. Mantieni la macchina su una rete locale fidata. Disabilita e scarica qualsiasi voce `candy` allo stesso indirizzo prima di configurare VZ Candy.

<!-- ha-marketplace:exclude-end -->

## Documentazione

| Documento | Italiano | English |
| --- | --- | --- |
| Manuale utente | [Italiano](docs/manuale.md) | [English](docs/manual.en.md) |
| Plancia visuale inclusa | [Italiano](docs/plancia.md) | [English](docs/dashboard.en.md) |
| Catalogo JSON locale | [Italiano](docs/catalogo.md) | [English](docs/catalog.en.md) |
| Registro del collaudo hardware | [Italiano](docs/collaudo.md) | [English](docs/validation.en.md) |
| CI e test Docker | [Italiano](docs/ci.md) | [English](docs/ci.en.md) |
| Provenienza e licenza | [Italiano](docs/provenienza.md) | [English](docs/provenance.en.md) |
| Audit e prove riproducibili | [Italiano](docs/audit.md) | [English](docs/audit.en.md) |

Per configurare l’integrazione, parti dal manuale. Un’unica integrazione deve controllare la macchina sullo stesso endpoint. Il registro del collaudo distingue le prove sulla macchina dalle verifiche software successive. La guida CI descrive i rapporti scaricabili e il benchmark riproducibile del parser.

## Provenienza e licenza

VZ Candy è un progetto autonomo con dominio e repository propri. Nasce dal lavoro locale su VZ-Candy, a sua volta derivato da Candy Simply-Fi. Il codice riutilizzato conserva la licenza MIT e le attribuzioni originali. Riferimenti di provenienza e commit di base sono riportati nella [nota di attribuzione](docs/provenienza.md).

Per la licenza completa consulta [LICENSE.md](LICENSE.md).
