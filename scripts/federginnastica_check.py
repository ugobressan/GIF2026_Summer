#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
federginnastica_check.py
------------------------
Analizza i testi (estratti) dei PDF classifiche di federginnastica.it per
Ginnastica in Festa 2026 e produce, per la societa' Ginnastica Ritmica Padova
(codice 3475):

  1) l'elenco dei risultati per categoria (Feature B);
  2) la deduzione delle FINALI a cui Padova partecipa (Feature A), con
     l'ordine di lavoro (ODL) dedotto come ordine inverso della classifica
     di qualificazione tra le sole qualificate.

INPUT  : una cartella (default ./data) con un file .txt per ogni PDF
         (il testo estratto del PDF, cosi' come restituito da web_fetch).
OUTPUT : JSON su stdout (o su --out file) + facoltativi frammenti HTML.

Nota sul metodo finaliste:
  - se nel PDF esiste gia' la sezione "- FINALE -" per la categoria, le
    finaliste sono lette direttamente da li' (metodo autoritativo);
  - altrimenti si usano le prime N della qualificazione, dove N e' dedotto
    dal numero di partecipanti di una finale gia' pubblicata dello stesso
    campionato, oppure dal default --cutoff.
Il colore/evidenziazione del PDF non e' necessario: le sezioni FINALE e le
classifiche complete sono presenti come testo.
"""
import re, os, sys, json, argparse, glob, datetime

CODE = "3475"
SOC_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*-\s*(.+)")          # comitato/societa - NOME
SCORE_RE = re.compile(r"([\d]+,\d{2,3})")                      # punteggio es. 36,900
RANK_END_RE = re.compile(r"\b(\d{1,3})\s*$")                   # rank a fine riga
ATTREZZI = ["CORPO LIBERO", "C. LIBERO", "CLAVETTE", "CERCHIO", "PALLA", "NASTRO", "FUNE"]
HEADER_RE = re.compile(r"^CAMPIONATO\b.*", re.I)

def parse_header(line):
    """Estrae da una riga CAMPIONATO ... il titolo, la categoria, il tipo e il campo."""
    h = {"raw": line.strip(), "categoria": "", "tipo": "", "campo": "", "titolo": ""}
    m = re.search(r"CAMPO\s+([A-Z0-9]+)\s*$", line)
    if m: h["campo"] = m.group(1)
    m = re.search(r"CAT\.\s*([A-Z0-9]+)", line)
    if m: h["categoria"] = m.group(1)
    if re.search(r"\bFINALE\b", line, re.I): h["tipo"] = "FINALE"
    elif re.search(r"\bQUALIFICAZIONE\b", line, re.I): h["tipo"] = "QUALIFICAZIONE"
    elif re.search(r"\bUNICA\b", line, re.I): h["tipo"] = "UNICA"
    else: h["tipo"] = "UNICO"
    # disciplina: INDIVIDUALE / SQUADRA / INSIEME
    if re.search(r"INDIVIDUALE", line, re.I): h["disc"] = "INDIVIDUALE"
    elif re.search(r"DI\s+SQUADRA", line, re.I): h["disc"] = "SQUADRA"
    elif re.search(r"INSIEME", line, re.I): h["disc"] = "INSIEME"
    else: h["disc"] = ""
    # titolo = parte iniziale prima di " - CAT."
    h["titolo"] = re.split(r"\s+-\s+CAT\.", line, 1)[0].strip()
    # disciplina/livello sintetico (es. "INDIVIDUALE LE", "DI SQUADRA SILVER LE", "DI INSIEME LE2")
    h["campionato"] = h["titolo"].replace("CAMPIONATO", "").strip()
    return h

def split_sections(text):
    """Divide il testo del PDF in sezioni a partire dalle righe CAMPIONATO."""
    lines = [l.rstrip() for l in text.splitlines()]
    sections, cur = [], None
    for i, l in enumerate(lines):
        if HEADER_RE.match(l.strip()):
            if cur: sections.append(cur)
            cur = {**parse_header(l), "lines": [], "data": ""}
        elif cur is not None:
            if l.strip().startswith("Rimini,"):
                cur["data"] = l.split(",", 1)[1].strip()
            cur["lines"].append(l)
    if cur: sections.append(cur)
    return sections

def is_apparatus_section(sec):
    """True se la sezione e' una classifica di singolo attrezzo (non all-around)."""
    for l in sec["lines"][:6]:
        u = l.upper()
        if u.startswith("CLASSIFICA") and any(" - " + a in u or u.endswith(a) for a in ATTREZZI):
            return True
    return False

def find_padova_rows(sec):
    """Trova le righe di Padova (3475) in una sezione, con rank/punteggio/nome."""
    rows = []
    L = sec["lines"]
    for i, l in enumerate(L):
        if "/%s" % CODE not in l.replace(" ", "") and CODE not in l:
            continue
        if "GINNASTICA RITMICA PADOVA" not in l.upper() and ("/%s" % CODE) not in l.replace(" ", ""):
            continue
        if "PADOVA" not in l.upper():
            # la riga puo' contenere solo il codice; richiede il nome societa' per sicurezza
            if "GINNASTICA RITMICA PADOVA" not in " ".join(L[max(0,i-1):i+2]).upper():
                continue
        # rank: leading int (formato insieme " 5 3/3475 - ...") oppure trailing int (formato squadre/individuale)
        rank, score, atleta = None, None, None
        mlead = re.match(r"\s*(\d{1,3})\s+\d+\s*/\s*%s\b" % CODE, l)
        if mlead:
            rank = int(mlead.group(1))
        # punteggio e rank in coda (individuale: "... A.S.D. 20,800 19")
        msc = SCORE_RE.search(l)
        if msc: score = msc.group(1)
        if rank is None:
            mend = RANK_END_RE.search(l)
            if mend and (not msc or l.rstrip().endswith(mend.group(1))):
                # evita di confondere col punteggio
                tail = l.rstrip()
                if msc and tail.endswith(msc.group(1)):
                    rank = None
                else:
                    rank = int(mend.group(1))
        # etichetta squadra (insieme/squadre)
        disc = sec.get("disc", "")
        sq = None
        for j in range(i, min(i+4, len(L))):
            ms = re.search(r"Squadra:\s*(.+?)(?:\s+COPPIA|\s+\d|$)", L[j])
            if ms:
                sq = ms.group(1).strip(); break
        # punteggio per insieme/squadre spesso sulla riga "Squadra: ... COPPIA 10,675 ..."
        if not score:
            for j in range(i, min(i+4, len(L))):
                ms2 = SCORE_RE.search(L[j])
                if ms2 and ("Squadra" in L[j] or "COPPIA" in L[j]):
                    score = ms2.group(1); break
        atleta, ginn = None, []
        if disc == "INDIVIDUALE":
            # nome atleta = riga maiuscola subito sopra il codice societa'
            prev = L[i-1].strip() if i > 0 else ""
            if prev and prev.isupper() and not re.search(r"\d|/|CLASSIFICA", prev) and "PADOVA" not in prev:
                atleta = prev.title()
            nome = atleta or "Padova"
        else:
            # insieme/squadre: raccogli i nomi delle ginnaste fino alla prossima societa'
            for j in range(i+1, min(i+6, len(L))):
                t = L[j].strip()
                if re.match(r"\s*\d*\s*\d+\s*/\s*\d+\s*-", t):
                    break
                if t and t.isupper() and not re.search(r"\d|CLASSIFICA|SQUADRA|COPPIA|POWERED|/", t) \
                   and "PADOVA" not in t and "A.S.D" not in t:
                    ginn.append(t.title())
            sqlabel = (sq or "").replace("^", "ª").strip()
            nome = ("Padova " + sqlabel).strip() if sqlabel else "Squadra Padova"
        rows.append({
            "rank": rank, "score": score, "atleta": atleta, "squadra": sq,
            "ginnaste": ginn, "nome": nome, "line": l.strip()
        })
    return rows

def analyze(folder, cutoff):
    sections = []
    for fp in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        txt = open(fp, encoding="utf-8", errors="ignore").read()
        for sec in split_sections(txt):
            sec["file"] = os.path.basename(fp)
            sec["apparatus"] = is_apparatus_section(sec)
            sec["padova"] = find_padova_rows(sec)
            sections.append(sec)

    # indicizza per (campionato, categoria)
    results, finals = [], []
    by_cat = {}
    for sec in sections:
        key = (sec["campionato"], sec["categoria"])
        by_cat.setdefault(key, []).append(sec)

    for (camp, cat), secs in by_cat.items():
        allround = [s for s in secs if not s["apparatus"]]
        qual = next((s for s in allround if s["tipo"] == "QUALIFICAZIONE"), None)
        fin = next((s for s in allround if s["tipo"] == "FINALE"), None)
        uni = next((s for s in allround if s["tipo"] in ("UNICO", "UNICA")), None)

        # risultati Padova (per categoria) dalla sezione piu' rilevante
        src = fin or qual or uni
        if src:
            for r in src["padova"]:
                results.append({
                    "campionato": camp, "categoria": cat, "tipo": src["tipo"],
                    "campo": src["campo"], "data": src["data"],
                    "rank": r["rank"], "score": r["score"], "nome": r["nome"],
                    "ginnaste": r["ginnaste"], "squadra": r["squadra"]
                })

        # deduzione finale
        if uni and not fin:
            continue  # gara "Unico": nessuna finale
        if fin:
            padova_in = bool(fin["padova"])
            finals.append({
                "campionato": camp, "categoria": cat, "campo": fin["campo"],
                "data": fin["data"], "stato_finale": "pubblicata",
                "padova_in_finale": padova_in,
                "partecipanti_padova": [
                    {"nome": p["nome"], "rank_finale": p["rank"], "ginnaste": p["ginnaste"]}
                    for p in fin["padova"]
                ]
            })
        elif qual:
            N = cutoff
            padova_q = qual["padova"]
            padova_in = any((p["rank"] or 999) <= N for p in padova_q)
            if padova_in:
                # ODL finale = ordine inverso della qualifica tra le prime N
                finals.append({
                    "campionato": camp, "categoria": cat, "campo": qual["campo"],
                    "data": qual["data"], "stato_finale": "dedotta (qualifica)",
                    "cutoff": N, "padova_in_finale": True,
                    "partecipanti_padova": [
                        {"nome": p["nome"], "rank_qualifica": p["rank"],
                         "odl_inverso": (N - p["rank"] + 1) if p["rank"] and p["rank"] <= N else None,
                         "ginnaste": p["ginnaste"]}
                        for p in padova_q if (p["rank"] or 999) <= N
                    ]
                })
    return {"generato": datetime.datetime.now().isoformat(timespec="seconds"),
            "societa": "GINNASTICA RITMICA PADOVA (3475)",
            "risultati": results, "finali": finals}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", help="cartella con i testi PDF (.txt)")
    ap.add_argument("--cutoff", type=int, default=8, help="N finaliste se la finale non e' pubblicata")
    ap.add_argument("--out", default="", help="scrivi JSON su file")
    args = ap.parse_args()
    res = analyze(args.data, args.cutoff)
    out = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(out)
    print(out)

if __name__ == "__main__":
    main()
