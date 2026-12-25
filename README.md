# VZ Candy

[English overview](README.en.md) · [English user manual](docs/manual.en.md) · [Manuale italiano](docs/manuale.md)

Integrazione personalizzata indipendente per Home Assistant dedicata alla lavasciuga **Candy CBDO485TWME/1-S** con interfaccia **3D_DUAL**. Il dominio è `vz_candy`. L’integrazione opera localmente sulla rete domestica.

Il progetto ha un perimetro preciso, definito dal modello disponibile per le prove hardware. Le funzionalità e gli aggiornamenti sono sviluppati e verificati per questo apparecchio. Altri modelli Candy e Hoover richiedono un progetto che li supporti esplicitamente.

## Funzionalità

- Monitoraggio di stato, fase comunicata dal firmware, tempo residuo e disponibilità del controllo remoto.
- Selezione di programmi, temperatura, centrifuga e opzioni compatibili con il catalogo locale.
- Lavaggio, asciugatura singola e ciclo combinato, inclusi livelli di asciugatura e durate temporizzate.
- Partenza ritardata in ore, con orario di avvio stimato e annullamento.
- Gestione della telemetria scaduta, delle risposte di errore e delle statistiche confermate.
- Protezioni contro il doppio controllo della stessa lavasciuga.

## Requisiti

| Requisito | Valore |
| --- | --- |
| Home Assistant Core | 2026.12.3 o successivo |
| Modello | CBDO485TWME/1-S |
| Interfaccia | 3D_DUAL |
| Connessione | IPv4 privato e chiave locale del dispositivo |
| Per i comandi | Catalogo JSON locale dello stesso modello |
| Python di sviluppo | 3.14.2 o successivo nella serie 3.14 |

La versione 1.0.0 è la prima release stabile per il modello CBDO485TWME/1-S. La verifica Docker comprende la versione minima e l’ultima stabile di Home Assistant. Il collaudo hardware è documentato separatamente nella guida dedicata.

<!-- ha-marketplace:exclude-start -->

## Installazione tramite Marketplace

Da Home Assistant 2026.11 il Marketplace è integrato in Core. Un amministratore può aggiungere VZ Candy da **Impostazioni → Marketplace → Aggiungi da link**, usando `https://github.com/Victtor968/VZ-Candy` e la categoria Integrazione. La connessione GitHub è necessaria per i repository personalizzati. L'inserimento nel catalogo pubblico richiede un'ammissione separata. In alternativa è disponibile l'installazione manuale descritta nel [manuale](docs/manuale.md).

[Apri VZ Candy nel Marketplace di Home Assistant](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Victtor968&repository=VZ-Candy&category=integration).

[Requisiti ufficiali del Marketplace](https://contributors.home-assistant.io/marketplace/guides/catalog/).

<!-- ha-marketplace:exclude-end -->

## Documentazione

| Documento | Italiano | English |
| --- | --- | --- |
| Manuale utente | [Italiano](docs/manuale.md) | [English](docs/manual.en.md) |
| Catalogo JSON locale | [Italiano](docs/catalogo.md) | [English](docs/catalog.en.md) |
| Registro del collaudo hardware | [Italiano](docs/collaudo.md) | [English](docs/validation.en.md) |
| CI e test Docker | [Italiano](docs/ci.md) | [English](docs/ci.en.md) |
| Provenienza e licenza | [Italiano](docs/provenienza.md) | [English](docs/provenance.en.md) |
| Audit e prove riproducibili | [Italiano](docs/audit.md) | [English](docs/audit.en.md) |

Per configurare l’integrazione, parti dal manuale. Un’unica integrazione deve controllare la macchina sullo stesso endpoint. Il registro del collaudo distingue le prove sulla macchina dalle verifiche software successive. La guida CI descrive i rapporti scaricabili e il benchmark riproducibile del parser.

## Provenienza e licenza

VZ Candy è un progetto autonomo con dominio e repository propri. Nasce dal lavoro locale su VZ-Candy, a sua volta derivato da Candy Simply-Fi. Il codice riutilizzato conserva la licenza MIT e le attribuzioni originali. Riferimenti di provenienza e commit di base sono riportati nella [nota di attribuzione](docs/provenienza.md).

Per la licenza completa consulta [LICENSE.md](LICENSE.md).
