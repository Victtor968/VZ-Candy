# Provenienza e licenza

[English version](provenance.en.md) · [Manuale utente](manuale.md)

## Progetto e perimetro

VZ Candy è un’integrazione indipendente per la CBDO485TWME/1-S, con dominio `vz_candy` e un proprio repository Git. La manutenzione, le prove e i requisiti di compatibilità riguardano il solo modello verificato.

## Storia del codice

Il punto di partenza tecnico è il commit locale `56ef089191e8a7eafef525b33f9615e07c1cd15b` di VZ-Candy. VZ-Candy deriva dal progetto Candy Simply-Fi. Entrambi sono fonti storiche del codice riutilizzato e del lavoro sul protocollo.

- [VZ-Candy storico](https://github.com/Victtor968/VZ-Candy-Storico)
- [Candy Simply-Fi](https://github.com/bigmoby/home-assistant-candy)

Il manifest del componente rimanda al repository indipendente VZ-Candy. Il repository storico conserva il lavoro precedente, inclusa la cronologia della PR #1. Gli eventuali aggiornamenti delle fonti possono essere studiati e incorporati dopo una revisione mirata al modello e test di regressione. Il progetto mantiene il proprio ciclo di sviluppo.

Il recupero della chiave e del catalogo in configurazione riprende la tecnica XOR a testo noto e la sequenza CIAM/Simply-Fi da `client/decryption.py` e `client/cloud.py` del codice recuperato (`e676655`). Il rilevamento LAN riprende la lettura locale `http-read.json` del progetto originale e limita gli indirizzi e le richieste concorrenti. La versione VZ Candy limita il flusso al modello CBDO, verifica la corrispondenza con la chiave della macchina e conserva solo i dati necessari per l’uso offline. I cataloghi originali Candy sono ottenuti dall’account del proprietario e non sono distribuiti con il codice.

## Licenza e attribuzioni

Il codice riutilizzato conserva la licenza MIT e le attribuzioni originali. Consulta [LICENSE.md](../LICENSE.md), presente nella radice del repository e nella cartella del componente distribuito, per il testo completo e le attribuzioni. Le richieste di supporto e le verifiche di compatibilità di VZ Candy riguardano l’integrazione `vz_candy` e il modello CBDO485TWME/1-S.

## Fotografia della targhetta

La [foto della targhetta](images/cbdo485twme-1-s-mod.png) è uno scatto originale pubblicato con il permesso dell’autore per il manuale di VZ Candy. Il numero di serie e il codice QR sono stati oscurati e i metadati rimossi. La licenza MIT del codice non si estende alla fotografia.

La scheda visuale e il disegno SVG della plancia 1.1.0 provengono dalla vista personalizzata sviluppata per il collaudo del proprietario. La rappresentazione è illustrativa e non utilizza fotografie del prodotto né risorse esterne. La vista distribuita conserva esclusivamente riferimenti generici alle entità, risolti localmente durante la generazione.
