# GIF2026_Summer — GR Padova · Ginnastica in Festa 2026

Sito di monitoraggio gare della **Ginnastica Ritmica Padova** (cod. 3475) a
*Ginnastica in Festa 2026 – Summer Edition* (Rimini, 20–28 giugno 2026).

Sito statico (HTML + CSS + JS in `index.html`), pubblicato su **Netlify**.

## Ambienti e workflow

| Branch    | Ambiente   | URL |
|-----------|------------|-----|
| `main`    | Produzione | https://gr-padova-gif-2026.netlify.app |
| `develop` | Sviluppo   | `develop--<sito>.netlify.app` (branch deploy) |

Flusso di lavoro:

1. Si sviluppa sul branch **`develop`**.
2. Netlify genera in automatico l'URL di **staging** del branch deploy.
3. Si **rivede** l'anteprima su staging (validazione manuale).
4. Dopo l'OK, si fa **merge `develop` → `main`**: Netlify pubblica in produzione.

> L'aggiornamento dati giornaliero continua a essere pubblicato direttamente in
> produzione dal processo automatico; il branch `develop` serve a testare le
> nuove funzionalità prima del merge.

## Struttura

```
index.html                     # il sito (produzione)
netlify.toml                   # config Netlify (publish root, contesti, header)
scripts/federginnastica_check.py   # check classifiche FGI + deduzione finali
data/                          # testi PDF di lavoro (ignorati da git)
README.md
```

## Check federginnastica (Feature A + B)

`scripts/federginnastica_check.py` analizza i testi dei PDF classifiche
pubblicati su federginnastica.it e produce, per il codice 3475:

- **Feature B** – elenco dei risultati di Padova per categoria
  (categoria, tipo, campo, piazzamento, punteggio, ginnaste/squadra);
- **Feature A** – deduzione delle **finali** a cui Padova partecipa:
  - se il PDF contiene gia' la sezione `- FINALE -`, le finaliste sono lette
    direttamente (metodo autoritativo);
  - altrimenti si usano le **prime N** della qualificazione (N dal parametro
    `--cutoff` o dedotto da una finale gia' pubblicata dello stesso campionato);
  - l'**ODL della finale** e' dedotto come **ordine inverso** della classifica
    di qualificazione tra le sole qualificate.

Il colore/evidenziazione del PDF non e' necessario: classifiche e sezioni
FINALE sono presenti come testo.

### Uso

```bash
# 1) salvare in data/ il testo di ogni PDF classifiche (un file .txt per PDF)
# 2) eseguire il check
python3 scripts/federginnastica_check.py --data data --cutoff 8 --out check.json
```

Output: JSON con `risultati` (per categoria) e `finali` (con
`padova_in_finale`, partecipanti e ODL inverso). L'integrazione nel sito
riempie le schede "Finale" e la sezione "Risultati Padova per categoria".

## Setup iniziale (una tantum)

```bash
git init                       # se non gia' inizializzato
git remote add origin https://github.com/ugobressan/GIF2026_Summer.git
git add .
git commit -m "Baseline produzione + scaffold dev (netlify.toml, check FGI)"
git branch -M main
git push -u origin main
git checkout -b develop
git push -u origin develop
```

Poi su **Netlify** (UI):
1. *Site configuration → Build & deploy → Continuous deployment*: collega il
   repo GitHub `ugobressan/GIF2026_Summer` (autorizzazione OAuth).
2. **Production branch** = `main`; **Branch deploys** = `develop` (o "All").
3. Verifica che *Publish directory* sia la root (`.`) e *Build command* vuoto.
