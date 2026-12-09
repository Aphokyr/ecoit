# EcoIt News – aggiornamento automatico ISPRA

Questo repository contiene il JSON letto dall'app iOS EcoIt e lo script che lo aggiorna automaticamente dal feed RSS ufficiale delle notizie ISPRA.

## Funzionamento

- GitHub Actions esegue `scripts/update_news.py` ogni 6 ore.
- Lo script legge `https://www.isprambiente.gov.it/it/news/notizie/RSS`.
- Estrae titolo, descrizione completa effettivamente fornita dal feed, data e link alla pagina ISPRA.
- Non tronca artificialmente le descrizioni: se il feed ISPRA fornisce solo un estratto breve, il JSON conterrà comunque solo quell'estratto.
- Assegna una delle sei categorie EcoIt tramite parole chiave.
- Deduplica gli articoli e conserva fino a 100 notizie.
- Aggiorna `news.json`; GitHub Actions effettua il commit solo se il file è cambiato.

Non serve una API key e non servono dipendenze Python esterne.

## Creazione del repository

1. Crea su GitHub un repository chiamato **eccoit-news**.
2. Impostalo **Public**: l'app scarica il JSON senza autenticazione da `raw.githubusercontent.com`.
3. Carica tutti i file di questa cartella mantenendo la struttura, inclusa `.github/workflows/update-news.yml`.
4. Usa `main` come branch predefinito.
5. Apri **Actions** e abilita i workflow, se GitHub te lo chiede.
6. Seleziona **Aggiorna notizie ISPRA** → **Run workflow** per il primo aggiornamento immediato.
7. Controlla che `news.json` venga aggiornato.

Il workflow è programmato con `17 */6 * * *` (UTC): alle 00:17, 06:17, 12:17 e 18:17 UTC. GitHub può ritardare gli avvii programmati in periodi di carico elevato.

## URL del JSON per EcoIt

`https://raw.githubusercontent.com/Aphokyr/eccoit-news/main/news.json`

Il progetto Swift incluso nella consegna è già configurato per questo indirizzo. Se il tuo nome utente GitHub è diverso da `Aphokyr`, modifica `feedURL` in `EcoIt/Models/NewsStore.swift` con il tuo URL raw.

## Formato JSON

Ogni elemento ha i campi usati dall'app:

- `id`: identificatore stabile
- `category`: `acqua`, `clima`, `energia`, `rifiuti`, `natura`, `territorio`
- `title`: titolo
- `source`: ISPRA
- `date`: data ISO 8601 UTC
- `summary`: descrizione breve presente nel feed
- `url`: collegamento alla notizia originale

## Licenze e attribuzione

ISPRA dichiara che, salvo diversa indicazione, i dati e le informazioni del sito sono disponibili con licenza CC BY 4.0. La licenza va verificata per ciascun contenuto, in particolare per immagini e materiali di terzi. L'app mostra la fonte ISPRA e il collegamento alla pubblicazione originale.

Note legali ISPRA: https://www.isprambiente.gov.it/it/note-legali
Feed RSS ISPRA: https://www.isprambiente.gov.it/it/feed-rss

## Nota sul funzionamento

Il job automatico interroga ISPRA una volta per esecuzione, non una volta per utente. Ogni installazione di EcoIt scarica il JSON da GitHub al massimo una volta ogni 6 ore e conserva localmente le notizie già ricevute.
