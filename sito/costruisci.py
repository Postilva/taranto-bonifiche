"""Legge elenco.md, le schede approvate in interventi/ e richieste.md e scrive i dati in sito/dati.js (usato da tutte le pagine);
poi una pagina per report, sito/r/<id>.html (report.html con titolo, descrizione e anteprima dell'area), sitemap.xml e robots.txt.

Uso:  py sito/costruisci.py [AAAA-MM-GG]   (data dei dati; senza argomento, oggi)

Regole applicate al testo (vedi LEGGIMI.md e le richieste sul sito):
- si usano solo le schede con "Stato scheda: approvata";
- si tolgono paragrafi, punti e righe che contengono "non verificato" o che citano giornali/stampa;
- ogni punto di "Cosa non sappiamo" è "[blocca|altra|fonti] **domanda** frasi": si tiene la domanda e si tolgono
  solo le frasi non verificate, di giornali o con le bozze FOIA; un punto senza etichetta ferma la costruzione;
- ogni punto di "Divieti e avvisi" è "[in vigore|non si sa|scaduto|revocato] **atto** frasi", con le stesse regole;
- le righe "- [costo|disponibili|spesi] ..." in cima a "Soldi" sono le cifre del riquadro: ogni cifra ha chi lo dice,
  quando e la fonte, altrimenti la costruzione si ferma; la riga in grassetto prima del blocco ("**frase** [n]") è la frase
  sui soldi del riquadro e della mappa: senza fonte la costruzione si ferma, se manca in una scheda con cifre c'è un avviso;
- la riga "- [confronto] sì|no · motivo" del blocco dice se "Già spesi" e "Soldi disponibili" si possono confrontare:
  con "sì" (due cifre della stessa fonte o della stessa data) il riquadro mostra la barra, con "no" il motivo;
- le righe "- [stranezza · tipo] frase [n]" del blocco sono le stranezze dei soldi (più del previsto, usati per altro,
  più report, fonti non concordano): senza tipo o senza fonte la costruzione si ferma;
- le bozze FOIA non vanno sul sito.
Il testo non viene riscritto: viene solo convertito da Markdown a HTML.
"""
import html, json, math, re, sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
OGGI = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()

SITO = "https://bonifiche.postilva.it/"
FILTRO = re.compile(r"non verificat|\bgiornal[ei]\b|\bstampa\b|quotidian|noinotizie|legambiente", re.I)
ESCLUSE = re.compile(r"^(fonti|cosa non sappiamo|bozza)", re.I)


# ---------- Markdown → HTML (solo quello che usano le schede) ----------
def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://(?:[^()\s]|\([^()\s]*\))+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r'(?<!href=")(?<!">)(https?://(?:[^\s<()]|\([^\s<()]*\))*(?:[^\s<().,;]|\([^\s<()]*\)))', r'<a href="\1" target="_blank" rel="noopener">link</a>', t)
    return t


def blocks(lines):
    """Divide le righe di una sezione in blocchi: ('p', testo), ('ul'/'ol', [voci]), ('table', righe), ('h', titolo)."""
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1; continue
        if ln.startswith("### "):
            out.append(("h", ln[4:].strip())); i += 1; continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            out.append(("table", rows)); continue
        m = re.match(r"^(\s*)(-|\d+\.)\s+", ln)
        if m and len(m.group(1)) == 0:
            kind = "ol" if m.group(2)[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                l2 = lines[i]
                m2 = re.match(r"^(\s*)(-|\d+\.)\s+(.*)", l2)
                if m2 and len(m2.group(1)) == 0:
                    items.append([m2.group(3)]); i += 1
                elif l2.strip() and (l2.startswith(" ") or l2.startswith("\t")) and items:
                    items[-1].append(l2); i += 1
                elif not l2.strip() and i + 1 < len(lines) and (lines[i+1].startswith("  ") or re.match(r"^(-|\d+\.)\s", lines[i+1])) and items:
                    i += 1
                else:
                    break
            out.append((kind, items)); continue
        para = [ln.strip()]; i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(\s*)(-|\d+\.)\s|^\||^#", lines[i]):
            para.append(lines[i].strip()); i += 1
        out.append(("p", " ".join(para)))
    return out


def item_html(item):
    """Una voce di lista, con eventuali sotto-voci indentate e tabelle indentate (il testo dopo una tabella va in un paragrafo)."""
    head, rest = item[0], item[1:]
    if FILTRO.search(head):
        return ""
    sub, dopo, testo, i = [], "", [], 0
    while i < len(rest):
        r = rest[i]
        if r.strip().startswith("|"):
            if testo:
                dopo += f"<p>{inline(' '.join(testo))}</p>" if not FILTRO.search(" ".join(testo)) else ""; testo = []
            rows = []
            while i < len(rest) and rest[i].strip().startswith("|"):
                cells = [c.strip() for c in rest[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            dopo += table_html(rows); continue
        m = re.match(r"^\s+(-|\d+\.)\s+(.*)", r)
        if dopo:
            testo.append(r.strip())
        elif m:
            sub.append(m.group(2))
        elif sub:
            sub[-1] += " " + r.strip()
        else:
            head += " " + r.strip()
        i += 1
    if testo and not FILTRO.search(" ".join(testo)):
        dopo += f"<p>{inline(' '.join(testo))}</p>"
    sub = [s for s in sub if not FILTRO.search(s)]
    h = inline(head)
    if sub:
        h += "<ul>" + "".join(f"<li>{inline(s)}</li>" for s in sub) + "</ul>"
    return f"<li>{h}{dopo}</li>"


def table_html(rows):
    head, body = rows[0], [r for r in rows[1:] if not FILTRO.search(" ".join(r))]
    if not body:
        return ""
    # solo numeri dopo la prima colonna (deciso il 4/11/2026): la tabella resta tabella anche sul telefono, numeri a destra
    numero = lambda c: re.fullmatch(r"\**[\d.,]*%?\**", c.strip()) is not None
    fissa = all(numero(c) for r in body for c in r[1:])
    th = "".join(f'<th{" class=num" if fissa and k else ""}>{inline(c)}</th>' for k, c in enumerate(head))
    tr = "".join("<tr>" + "".join(f'<td{" class=num" if fissa and k else ""} data-l="{html.escape(re.sub(r"[*]", "", head[k]) if k < len(head) else "")}">{inline(c)}</td>' for k, c in enumerate(r)) + "</tr>" for r in body)
    return f'<div class="tbl"><table class="rt{" fissa" if fissa else ""}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def figura_html(val):
    """Riga "**Figura:** file.svg — didascalia [n]" (deciso il 4/11/2026): un disegno nostro in sito/img/, messo dentro la
    pagina (non come <img>) perché usi i colori e il carattere del sito; la didascalia deve finire con la fonte."""
    m = re.match(r"\*\*Figura:\*\*\s*(\S+\.svg)\s*—\s*(.+)", val)
    if not m:
        sys.exit(f"Figura scritta male (serve \"**Figura:** file.svg — didascalia [n]\"): {val[:60]}")
    f = ROOT / "sito" / "img" / m.group(1)
    if not f.exists():
        sys.exit(f"Figura {m.group(1)}: manca in sito/img/")
    if not re.search(r"\[\d+\]\.?\s*$", m.group(2)):
        sys.exit(f"Figura {m.group(1)}: la didascalia non finisce con la fonte")
    return f'<figure class="fig">{f.read_text(encoding="utf-8").strip()}<figcaption>{inline(m.group(2))}</figcaption></figure>'


def section_html(lines):
    out = []
    for kind, val in blocks(lines):
        if kind == "h":
            out.append(f"<h5>{inline(val)}</h5>")
        elif kind == "p" and val.startswith("**Figura:**"):
            out.append(figura_html(val))
        elif kind == "p":
            if not FILTRO.search(val):
                out.append(f"<p>{inline(val)}</p>")
        elif kind in ("ul", "ol"):
            lis = "".join(item_html(it) for it in val)
            if lis:
                out.append(f"<{kind}>{lis}</{kind}>")
        elif kind == "table":
            out.append(table_html(val))
    return "".join(out)


def frasi(t):
    """Toglie da un testo solo le frasi non verificate, di giornali o che rimandano alle bozze FOIA."""
    parti = re.split(r"(?<=[.!?])\s+(?=[A-ZÀÈÉÌÒÙ«\"(⚠*])", t.strip())
    return " ".join(p for p in parti if not FILTRO.search(p) and not re.search(r"bozz", p, re.I))


ETICHETTE = {"Cosa non sappiamo": ("blocca", "altra", "fonti"), "Divieti e avvisi": ("in vigore", "non si sa", "scaduto", "revocato")}


def domanda(item, nome, sezione="Cosa non sappiamo"):
    """Un punto di "Cosa non sappiamo" ([blocca|altra|fonti] **domanda** frasi) o di "Divieti e avvisi"
    ([in vigore|non si sa|scaduto|revocato] **atto** frasi), con eventuali sotto-voci.
    Restituisce {t: etichetta, q: testo in grassetto, h: testo HTML}; senza etichetta la costruzione si ferma."""
    et = ETICHETTE[sezione]
    m = re.match(r"\[(" + "|".join(et) + r")\]\s+\*\*(.+?)\*\*\s*(.*)", item[0])
    if not m:
        sys.exit(f"{nome}: in \"{sezione}\" un punto non ha l'etichetta " + ", ".join(f"[{e}]" for e in et) + f" seguita dal grassetto: {item[0][:60]}")
    head, sub, coda, rientro = m.group(3), [], "", 0
    for r in item[1:]:
        s = re.match(r"^(\s+)(-|\d+\.)\s+(.*)", r)
        if s:
            sub.append(s.group(3)); rientro = len(s.group(1))
        elif sub and len(r) - len(r.lstrip()) > rientro:   # continua la sotto-voce
            sub[-1] += " " + r.strip()
        elif sub:   # testo dopo l'elenco, rientrato come i trattini
            coda += " " + r.strip()
        else:
            head += " " + r.strip()
    head, sub, coda = frasi(head), [x for x in map(frasi, sub) if x], frasi(coda)
    h = (f"<p>{inline(head)}</p>" if head else "") + ("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in sub) + "</ul>" if sub else "") + (f"<p>{inline(coda)}</p>" if coda else "")
    return {"t": m.group(1), "q": inline(m.group(2).strip()), "h": h}


TIPI_SOLDI = ("costo", "disponibili", "spesi")
MESI_BREVI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]


def riga_soldi(t, nome):
    """Una riga del blocco in cima a "## Soldi" (vedi LEGGIMI.md):
    "[tipo] 18.400.000 € · chi lo dice · quando [n] nota" oppure "[tipo] testo al posto della cifra · nota".
    La cifra può cominciare con "circa" o "meno di". Restituisce {k, p, v (euro o None), pre, lbl, chi, quando, qb, t, src, note}."""
    m = re.match(r"\[(" + "|".join(TIPI_SOLDI) + r")(?: · ([^\]]+))?\]\s+(.*)", t)
    if not m:
        sys.exit(f"{nome}: in \"Soldi\" una riga del blocco non ha l'etichetta [costo], [disponibili] o [spesi]: {t[:60]}")
    if FILTRO.search(t):
        sys.exit(f"{nome}: in \"Soldi\" una riga del blocco va sul sito e non può dire \"non verificato\" o citare giornali: {t[:60]}")
    r = {"k": m.group(1), "p": m.group(2) or "", "v": None, "pre": "", "lbl": "", "chi": "", "quando": "", "qb": "", "t": None, "src": "", "note": ""}
    resto = m.group(3).strip()
    c = re.match(r"(?:(circa|meno di)\s+)?(\d{1,3}(?:\.\d{3})*(?:,\d+)?)\s*€\s*(.*)", resto)
    nota = lambda x: inline(re.sub(r"\s+(?=\[\d+\])", "", x.strip()))   # le note [n] attaccate al testo, come nel resto del sito
    if not c:   # nessuna cifra: il testo da mostrare al posto del numero e, dopo " · ", la spiegazione
        lbl, _, note = resto.partition(" · ")
        r.update(lbl=lbl.strip(), note=nota(note))
        return r
    f = re.match(r"·\s*([^·\[]+?)\s*·\s*([^·\[]+?)\s*((?:\[\d+\])+)\s*(.*)", c.group(3))
    if not f:
        sys.exit(f"{nome}: in \"Soldi\" la cifra {c.group(2)} € deve avere \"· chi lo dice · quando [n]\": {t[:80]}")
    v = float(c.group(2).replace(".", "").replace(",", "."))
    quando = f.group(2)
    y = re.search(r"\b(19|20)\d{2}\b", quando)
    if not y:
        sys.exit(f"{nome}: in \"Soldi\" manca l'anno in \"{quando}\"")
    mese = next((MESI[k] for k in MESI if re.search(r"\b" + k + r"\b", quando.lower())), 0)
    r.update(v=v / 2 if c.group(1) == "meno di" else v,   # "meno di 10.000 €": nei totali conta la metà
             pre=c.group(1) or "", lbl=c.group(2), chi=f.group(1), quando=quando,
             qb=(MESI_BREVI[mese - 1] + " " if mese else "") + y.group(0), t=[int(y.group(0)), mese],
             src=f.group(3), note=nota(f.group(4)))
    return r


def confronto(righe, soldi, nome):
    """La riga "[confronto] sì · motivo" o "[confronto] no · motivo" nel blocco dei soldi (vedi LEGGIMI.md): dice se
    "Già spesi" e "Soldi disponibili" coprono la stessa cosa. Con "sì" il sito mostra la barra con la percentuale
    (calcolo nostro), con "no" il motivo. Con due righe [disponibili · chi] si scrive [confronto · chi].
    Restituisce {si, motivo, p, pct, pre, src} o None se la scheda non ha cifre da confrontare."""
    def cifre(k, p):   # le righe con una cifra di quel tipo; con [confronto · chi], quella di chi (o quella senza nome)
        rr = [r for r in soldi if r["k"] == k and r["v"] is not None]
        return [r for r in rr if r["p"] == p] or [r for r in rr if not r["p"]] if p else rr
    if len(righe) > 1:
        sys.exit(f"{nome}: in \"Soldi\" c'è più di una riga [confronto]")
    if not righe:
        if cifre("disponibili", "") and cifre("spesi", ""):
            sys.exit(f"{nome}: in \"Soldi\" ci sono \"disponibili\" e \"spesi\" ma manca la riga \"[confronto] sì|no · motivo\"")
        return None
    t = righe[0][2:].strip()
    m = re.match(r"\[confronto(?: · ([^\]]+))?\]\s+(sì|no)\s+·\s+(\S.*)", t)
    if not m:
        sys.exit(f"{nome}: in \"Soldi\" la riga deve essere \"[confronto] sì · motivo\" o \"[confronto] no · motivo\": {t[:60]}")
    if FILTRO.search(t):
        sys.exit(f"{nome}: in \"Soldi\" la riga [confronto] va sul sito e non può dire \"non verificato\" o citare giornali")
    p, si, motivo = m.group(1) or "", m.group(2) == "sì", m.group(3).strip()
    c = {"si": si, "motivo": inline(re.sub(r"\s+(?=\[\d+\])", "", motivo)), "p": p, "pct": None, "pre": "",
         "src": "".join(re.findall(r"\[\d+\]", motivo))}
    if not si:
        return c
    d, s = cifre("disponibili", p), cifre("spesi", p)
    if len(d) != 1 or len(s) != 1:
        sys.exit(f"{nome}: in \"Soldi\" [confronto] sì vuole una sola cifra di \"disponibili\" e una di \"spesi\""
                 + (" (con più righe si scrive [confronto · chi])" if len(d) > 1 or len(s) > 1 else ""))
    d, s = d[0], s[0]
    if d["chi"] != s["chi"] and d["qb"] != s["qb"]:
        sys.exit(f"{nome}: in \"Soldi\" [confronto] sì vuole due cifre della stessa fonte o della stessa data: "
                 f"{d['chi']} · {d['qb']} e {s['chi']} · {s['qb']}")
    if d["v"] <= 0:
        sys.exit(f"{nome}: in \"Soldi\" [confronto] sì vuole \"disponibili\" maggiore di 0 €")
    sv = float(s["lbl"].replace(".", "").replace(",", ".")) if s["pre"] == "meno di" else s["v"]   # "meno di 10.000 €": la percentuale si fa sulla cifra scritta
    c.update(pct=round(sv / d["v"] * 100, 3),
             pre="" if sv == 0 else "meno di" if s["pre"] == "meno di" else "circa" if s["pre"] or d["pre"] else "")
    return c


TIPI_STRANEZZA = ("più del previsto", "usati per altro", "più report", "fonti non concordano")


def stranezza(t, nome):
    """Una riga "[stranezza · tipo] frase [n]" nel blocco dei soldi (vedi LEGGIMI.md): una cosa strana nei soldi,
    detta in una frase con la sua fonte. Restituisce {t: tipo, h: frase HTML, src}."""
    m = re.match(r"\[stranezza · (" + "|".join(TIPI_STRANEZZA) + r")\]\s+(\S.*)", t)
    if not m:
        sys.exit(f"{nome}: in \"Soldi\" la riga deve essere \"[stranezza · tipo] frase [n]\" con tipo "
                 + ", ".join(f"\"{x}\"" for x in TIPI_STRANEZZA) + f": {t[:60]}")
    if FILTRO.search(t):
        sys.exit(f"{nome}: in \"Soldi\" la riga [stranezza] va sul sito e non può dire \"non verificato\" o citare giornali")
    frase = m.group(2).strip()
    if not re.search(r"\[\d+\]$", frase):
        sys.exit(f"{nome}: in \"Soldi\" la riga [stranezza] deve finire con la sua fonte: {t[:60]}")
    return {"t": m.group(1), "h": inline(re.sub(r"\s+(?=\[\d+\])", "", frase)), "src": "".join(re.findall(r"\[\d+\]", frase))}


# ---------- coordinate UTM fuso 33 Nord → gradi (WGS84) ----------
def utm33_to_ll(E, N):
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    x, y = E - 500000, N
    mu = y / k0 / (a * (1 - e2/4 - 3*e2**2/64 - 5*e2**3/256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p = mu + (3*e1/2 - 27*e1**3/32)*math.sin(2*mu) + (21*e1**2/16 - 55*e1**4/32)*math.sin(4*mu) + (151*e1**3/96)*math.sin(6*mu) + (1097*e1**4/512)*math.sin(8*mu)
    C1, T1 = ep2*math.cos(p)**2, math.tan(p)**2
    N1 = a / math.sqrt(1 - e2*math.sin(p)**2); R1 = a*(1 - e2) / (1 - e2*math.sin(p)**2)**1.5; D = x / (N1*k0)
    lat = p - (N1*math.tan(p)/R1)*(D**2/2 - (5 + 3*T1 + 10*C1 - 4*C1**2 - 9*ep2)*D**4/24 + (61 + 90*T1 + 298*C1 + 45*T1**2 - 252*ep2 - 3*C1**2)*D**6/720)
    lon = (D - (1 + 2*T1 + C1)*D**3/6 + (5 - 2*C1 + 28*T1 - 3*C1**2 + 8*ep2 + 24*T1**2)*D**5/120) / math.cos(p)
    return round(math.degrees(lat), 6), round(15 + math.degrees(lon), 6)


num = lambda s: float(s.replace(".", "").replace(",", ".")) if s.count(",") else float(s)


def coordinate(text):
    """Cerca la riga **Coordinate** della scheda: restituisce lat/lon, testo originale e numero della fonte."""
    tutte = coordinate_per_codice(text)
    return next(iter(tutte.values()), None)


def coordinate_per_codice(text):
    """Tutte le righe **Coordinate**: {codice: coordinata}. Se la riga nomina un codice prima dei numeri
    ("**Coordinate** di D1 (SP1): ...") vale per quel codice, altrimenti per tutta la scheda (chiave "*").
    Le righe **Posizione sulla mappa** (centro delle particelle catastali indicate da un documento, calcolato da noi)
    vengono prima delle righe **Coordinate**: "... [n] — Comune, foglio e particelle — ...: E m E – N m N ... Nota: ..."."""
    out = {}
    righe = text.splitlines()
    for chiave in ("**Posizione sulla mappa**", "**Coordinate**"):
        for ln in righe:
            if chiave not in ln or FILTRO.search(ln.split("(conversione")[0]):
                continue
            m = re.search(r"(\d{6}[,.]\d+)\s*m\s*E\s*[–-]\s*(\d{7}[,.]\d+)\s*m\s*N", ln) or re.search(r"X\s*=\s*(\d{6}[,.]\d+)\s*m\s*[–-]\s*Y\s*=\s*(\d{7}[,.]\d+)\s*m", ln)
            n = re.search(r"\[(\d+)\]", ln)
            if m and n:
                E, N = num(m.group(1)), num(m.group(2))
                lat, lon = utm33_to_ll(E, N)
                c = {"ll": [lat, lon], "e": m.group(1), "n": m.group(2), "fonte": int(n.group(1)),
                     "sistema": "RDN2008 / TM33 (EPSG 6708)" if "RDN2008" in ln else "UTM fuso 33 Nord, datum WGS84"}
                if chiave == "**Posizione sulla mappa**":
                    cat = re.search(r"—\s*(.+?)\s*—", ln)
                    nota = re.search(r"Nota:\s*(.+?)\s*$", ln)
                    c.update(metodo="catasto", sistema="UTM fuso 33 Nord, ETRS89", cat=cat.group(1) if cat else "",
                             nota=(lambda x: x[:1].upper() + x[1:])(re.sub(r"\s*\[\d+\]", "", nota.group(1))) if nota else "")
                elif "SmartEcoGIS" in ln:
                    # punto del Ministero in gradi: il pallino usa quelli, i metri sono la nostra conversione
                    g = re.search(r"(\d{2}[,.]\d+)°\s*N\s*[–-]\s*(\d{2}[,.]\d+)°\s*E", ln)
                    if g:
                        c.update(metodo="gradi", ll=[num(g.group(1)), num(g.group(2))], gradi=f"{g.group(1)}° N – {g.group(2)}° E")
                for cod in re.findall(r"\b[ABCD]\d+\b", ln[:m.start()]) or ["*"]:
                    out.setdefault(cod, c)
    return out


# ---------- date per la cronologia ----------
MESI = {m: i for i, m in enumerate(["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"], 1)}


def data_num(s):
    s = re.sub(r"[*]", "", s).lower()
    if "anni '70" in s or "anni 70" in s:
        return 1970.0
    y = re.search(r"\b(19\d{2}|20\d{2})\b", s)
    if not y:
        return None
    t = float(y.group(1))
    if re.search(r"prima del", s):
        return t - 1
    mese = next((MESI[m] for m in MESI if m in s[: y.start()] or m in s), None)
    g = re.match(r"\s*(\d{1,2})\b", s)
    if mese:
        t += (mese - 1) / 12 + ((int(g.group(1)) - 1) / 31 / 12 if g else 0)
    elif "metà" in s:
        t += .5
    elif "fine" in s:
        t += .9
    return round(t, 4)


# ---------- elenco.md ----------
def leggi_elenco():
    txt = (ROOT / "elenco.md").read_text(encoding="utf-8")
    righe = {}
    for ln in txt.splitlines():
        m = re.match(r"^\|\s*([ABCD]\d+)\s*\|(.+)\|$", ln)
        if not m:
            continue
        c = [x.strip() for x in m.group(2).split("|")]
        name, note, pag, sch = c[0], c[1], c[2], c[3] if len(c) > 3 else ""
        link = re.search(r"interventi/([\w-]+)\.md", sch)
        warn = "⚠" in note
        clean = lambda s: re.sub(r"\s+", " ", re.sub(r"\*\*|\*|⚠|✔", "", s)).strip()
        righe[m.group(1)] = [m.group(1), clean(name), clean(note), pag, link.group(1) if link else None, warn]
    # sottogruppi dei gruppi A (aree di Ilva) e B (ricadute), nell'ordine di elenco.md: [titolo, [codici]]
    # (si saltano quelli senza righe)
    def sottogruppi(lettera):
        sez = txt.split(f"\n## {lettera}.")[1].split("\n## ")[0]
        gr = [[s.split("\n", 1)[0].strip(), re.findall(r"^\|\s*([ABCD]\d+)\s*\|", s, re.M)] for s in sez.split("\n### ")[1:]]
        return [g for g in gr if g[1]]
    return righe, sottogruppi("A"), sottogruppi("B")


# ---------- richieste.md (accesso agli atti: solo colonne pubbliche) ----------
def data_lunga(s):
    g, m, a = (int(x) for x in s.split("/"))
    return f"{g} {list(MESI)[m - 1]} {a}"


STATI_RICHIESTA = ("risposta arrivata", "risposta parziale", "respinta", "in corso", "in attesa", "in ritardo")


def leggi_richieste(codici):
    righe = []
    txt = (ROOT / "richieste.md").read_text(encoding="utf-8")
    agg = re.search(r"^\*\*Esiti aggiornati al:\*\*\s*(\d+/\d+/\d+)", txt, re.M)
    if not agg:
        sys.exit("richieste.md: manca la riga **Esiti aggiornati al:** gg/mm/aaaa")
    for ln in txt.splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|(.+)\|$", ln)
        if not m:
            continue
        aree, a, cosa, inviata, entro, esito = [x.strip() for x in m.group(2).split("|")]
        stato, _, testo = esito.partition(":")
        if stato.strip() not in STATI_RICHIESTA:
            sys.exit(f"richieste.md, richiesta {m.group(1)}: esito «{esito[:40]}» senza uno stato valido ({', '.join(STATI_RICHIESTA)})")
        aree = [x.strip() for x in aree.split(",")]
        for k in aree:
            if k not in codici:
                sys.exit(f"richieste.md, richiesta {m.group(1)}: il codice {k} non è in elenco.md")
        righe.append({"n": m.group(1), "aree": aree, "a": a, "cosa": cosa, "inviata": data_lunga(inviata),
                      "entro": data_lunga(entro), "e": [int(x) for x in reversed(entro.split("/"))], "t": [int(x) for x in reversed(inviata.split("/"))],
                      "es": stato.strip(), "et": testo.strip()})
    return righe, data_lunga(agg.group(1))


def leggi_fonti(body):
    """Righe "[n] testo, link — copia in fonti/..." → [{n, html, url}] (la copia locale non va sul sito)."""
    joined, fon = "\n".join(body), []
    for fm in re.finditer(r"^\[(\d+)\]\s+(.+?)(?=\n\s*\n|^\[\d+\]\s|\Z)", joined, re.M | re.S):
        raw = " ".join(fm.group(2).split())
        url = re.search(r"https?://(?:[^\s()]|\([^\s()]*\))+", raw)   # le parentesi dentro l'indirizzo restano (es. DECRETI(R).0000225)
        testo = re.split(r"\s+—\s+copi[ae]", raw)[0]
        testo = re.sub(r",?\s*https?://\S+", "", testo).strip(" ,")
        u = url.group(0).rstrip(".,;") if url else None
        fon.append({"n": int(fm.group(1)), "html": inline(testo), "url": u, "copia": copia_pdf(u, raw)})
    return fon


# Il sito del Ministero dell'Ambiente (mite.gov.it, mase.gov.it) a volte non risponde o rifiuta la connessione
# (segnalato il 22/11/2026): per ogni fonte di cui abbiamo il PDF il link "leggi" apre la nostra copia in PDF, già pubblica nel repository.
# Sul sito l'indirizzo è bonifiche.postilva.it/fonti/...: vercel.json lo gira a jsDelivr, che legge il repository e manda
# il PDF da aprire nel browser (nessun documento caricato su Vercel). jsDelivr non serve file sopra i 20 MB: per quelli GitHub.
# COPIE_BASE (variabile d'ambiente) cambia l'indirizzo, per le anteprime fuori da Vercel.
import os
COPIE = os.environ.get("COPIE_BASE", "https://bonifiche.postilva.it/")
COPIE_GRANDI = "https://github.com/Postilva/taranto-bonifiche/blob/main/"
def copia_pdf(url, raw):
    # dal 22/11/2026 per tutte le fonti, non solo per quelle del Ministero (Antonio)
    m = re.search(r"copi[ae]\b[^`]*?\bin `(fonti/[^`]+\.pdf)`", raw)
    if not m or not (ROOT / m.group(1)).is_file():
        return None
    base = COPIE if (ROOT / m.group(1)).stat().st_size <= 20_000_000 else COPIE_GRANDI
    return base + quote(m.group(1))


def immagini_di(lines):
    """Righe "**Immagine:** file.jpg" → [nomi dei file]."""
    return [re.match(r"\*\*Immagine:\*\*\s*(\S+)", l.strip()).group(1) for l in lines if l.strip().startswith("**Immagine:**")]


def immagine(lines):
    """La prima riga "**Immagine:**" → nome del file (o None)."""
    return (immagini_di(lines) or [None])[0]


# ---------- immagini.md: registro delle foto (autore, licenza, originale) ----------
def leggi_immagini():
    out = {}
    for ln in (ROOT / "immagini.md").read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) == 5 and re.search(r"\.(jpe?g|png|webp)$", c[0]):
            out[c[0]] = {"did": c[1], "autore": c[2], "licenza": c[3], "url": c[4]}
    return out


# ---------- contesto.md: testi della homepage ----------
def leggi_contesto():
    txt = (ROOT / "contesto.md").read_text(encoding="utf-8")
    secs = {}
    for s in txt.split("\n## ")[1:]:
        titolo, _, corpo = s.partition("\n")
        secs[titolo.strip().lower()] = corpo.splitlines()
    sotto = lambda lines: [(s.split("\n", 1)[0].strip(), s.split("\n", 1)[1].splitlines() if "\n" in s else [])
                           for s in "\n".join(lines).split("\n### ")[1:]]
    prima = lambda lines: "\n".join(lines).split("\n### ")[0].splitlines()   # righe prima del primo ###
    testo = lambda lines: [l for l in lines if not l.strip().startswith("**Immagine:**")]
    out = {}

    # cosa c'è da bonificare: in cima alla home un riquadro per tipo di inquinamento (nome e riga breve), nel pannello
    # la spiegazione di ognuno e cosa vuol dire bonificare. Voci: "- **nome** · riga breve: testo [n]"
    cb, voci = secs["cosa c'è da bonificare"], []
    for kind, val in blocks(cb):
        if kind == "ul":
            for it in val:
                m = re.match(r"\*\*(.+?)\*\*\s*·\s*([^:]+):\s*(.*)", " ".join(x.strip() for x in it))
                if not m:
                    sys.exit(f"contesto.md, Cosa c'è da bonificare: la voce \"{it[0][:40]}\" non è scritta \"- **nome** · riga breve: testo [n]\"")
                if not re.search(r"\[\d+\]\.?\s*$", m.group(3)):
                    sys.exit(f"contesto.md, Cosa c'è da bonificare: la voce \"{m.group(1)}\" non finisce con la fonte")
                voci.append({"nome": m.group(1), "breve": m.group(2).strip(), "html": inline(m.group(3))})
    out["cosa"] = {"intro": "".join(f"<p>{inline(v)}</p>" for k, v in blocks(cb) if k == "p"), "voci": voci}

    st = secs["storia"]
    eventi = []
    for kind, val in blocks(testo(st)):
        if kind == "table":
            for r in val[1:]:
                eventi.append({"t": data_num(r[0]), "quando": r[0], "cosa": inline(r[1]), "fonte": r[2] if len(r) > 2 else ""})
    out["storia"] = {"img": immagini_di(st), "intro": "".join(f"<p>{inline(v)}</p>" for k, v in blocks(testo(st)) if k == "p"), "eventi": eventi}

    ci = secs["come inquina"]
    colonne = []
    for titolo, righe in sotto(ci):
        voci = []
        for kind, val in blocks(righe):
            if kind == "ul":
                for it in val:
                    riga = " ".join(x.strip() for x in it)
                    testo_v, _, codici = riga.partition("→")
                    m = re.match(r"\*\*(.+?)\*\*:?\s*(.*)", testo_v.strip())
                    voci.append({"nome": m.group(1), "html": inline(m.group(2)), "codici": re.findall(r"[ABCD]\d+", codici)})
        colonne.append({"titolo": titolo, "voci": voci})
    out["inquina"] = {"img": immagini_di(ci), "intro": section_html(testo(prima(ci))), "colonne": colonne}

    # la fabbrica: intro, i reparti (lista numerata), chiusura; poi parti "### titolo" con testo e, se c'è, una tabella
    # "| voce | Milioni € |" che il sito mostra come tabella: l'ultima riga è il Totale e la somma delle altre deve tornare
    fa = secs["la fabbrica"]
    reparti, dopo, visto, parti = [], [], False, []
    for kind, val in blocks(testo(fa)):
        if kind == "h":
            parti.append({"titolo": val, "html": "", "righe": []})
        elif parti and kind == "p":
            parti[-1]["html"] += f"<p>{inline(val)}</p>"
        elif parti and kind == "table":
            *righe, tot = [(r[0], float(r[1].replace(".", "").replace(",", "."))) for r in val[1:]]
            if tot[0] != "Totale" or abs(sum(v for _, v in righe) - tot[1]) > 0.05 * len(righe):   # cifre arrotondate a 0,1
                sys.exit(f"contesto.md, La fabbrica, {parti[-1]['titolo']}: l'ultima riga della tabella deve essere il Totale, uguale alla somma delle altre")
            parti[-1]["testa"], parti[-1]["righe"], parti[-1]["tot"] = val[0], [{"nome": n, "v": v} for n, v in righe], tot[1]
            parti[-1]["html"] += "<!--tabella-->"
        elif kind == "ol":
            visto = True
            for it in val:
                m = re.match(r"\*\*(.+?)\*\*:?\s*(.*)", " ".join(x.strip() for x in it))
                reparti.append({"nome": m.group(1), "html": inline(m.group(2))})
        elif kind == "p":
            (dopo if visto else out.setdefault("_fa_intro", [])).append(f"<p>{inline(val)}</p>")
    out["fabbrica"] = {"img": immagini_di(fa), "intro": "".join(out.pop("_fa_intro", [])), "reparti": reparti, "chiusura": "".join(dopo), "parti": parti}

    gl = []
    for titolo, righe in sotto(secs["glossario"]):
        parole = next((re.match(r"\*Parole:\s*(.+?)\*", l.strip()).group(1) for l in righe if l.strip().startswith("*Parole:")), "")
        corpo = [l for l in righe if not l.strip().startswith("*Parole:")]
        gl.append({"id": "g-" + re.sub(r"[^a-z]", "", titolo.split()[0].lower()), "titolo": titolo,
                   "parole": [p.strip() for p in parole.split(",") if p.strip()], "html": section_html(corpo)})
    out["glossario"] = gl
    out["fonti"] = leggi_fonti(secs["fonti"])
    return out


# ---------- fondi.md: da dove vengono i soldi (pagina sito/soldi.html) ----------
# le voci di un fondo, nell'ordine del percorso dei soldi: dato (chi, atto, quanto, per cosa) → finito in quali report → speso
DATO = ("Chi lo dà", "Atto", "Importo", "Per cosa", "CUP", "Versati al Commissario", "Quanto resta")
ALTRE_FONDI = ("Due tipi di soldi", "Parole", "Citati nelle schede ma non per la bonifica", "Report senza un fondo conosciuto", "Cosa non sappiamo", "Fonti")


def slug(t):
    t = t.lower().translate(str.maketrans("àèéìòù", "aeeiou"))
    s = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return s[:50].rsplit("-", 1)[0] if len(s) > 50 else s


def euro_breve(v):
    """Come fmtSoldi in comune.js: sotto il milione euro interi, sopra milioni con due decimali, dal miliardo miliardi."""
    if v >= 1e9:
        return f"{v / 1e9:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".") + " miliardi €"
    if v >= 1e6:
        return f"{v / 1e6:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".") + " mln €"
    return f"{round(v):,}".replace(",", ".") + " €"


cifra_it = lambda s: float(s.replace(".", "").replace(",", "."))
CERTEZZA = ("certo", "probabile", "calcolo nostro")   # certo: la cifra è in una relazione; probabile: lo dicono gli indizi delle fonti
PEZZO = re.compile(r"((?:al massimo )?circa )?(\d{1,3}(?:\.\d{3})*(?:,\d+)?) milioni € · ([^·:]+?) · (" + "|".join(CERTEZZA) + r")(?: · sulla linea ([^:]+?))?: (.+)$")


def pezzi_fondo(f, k, titolo):
    """I pezzi di un fondo per le barre "come erano divisi" (**Per cosa**) e "dove sono andati" (**Usati per altro**): sotto-voci
    "cifra milioni € · nome breve · certo|probabile|calcolo nostro[ · sulla linea mese anno]: testo con le fonti". Le
    sotto-voci che non cominciano con una cifra restano solo testo; si ferma se una cifra non ha il formato o la fonte."""
    if k not in f["voci"]:
        sys.exit(f"fondi.md, {titolo}: manca la voce **{k}:**, che serve alle barre del Patrimonio Destinato")
    pezzi = []
    for r in f["voci"][k]["sub"]:
        m = PEZZO.match(r)
        if not m:
            if re.match(r"(?:(?:al massimo )?circa )?\d", r):
                sys.exit(f"fondi.md, {titolo}, **{k}**: la riga deve essere \"cifra milioni € · nome · certo|probabile|calcolo nostro: testo [n]\": {r[:60]}")
            continue
        pre, num, nome, cert, linea, txt = m.groups()
        fonti = "".join(dict.fromkeys(re.findall(r"\[\d+\]", txt)))
        if not fonti or (cert == "calcolo nostro" and "(calcolo nostro)" not in txt):
            sys.exit(f"fondi.md, {titolo}, **{k}**: la riga \"{nome}\" deve avere le fonti" + (" e \"(calcolo nostro)\"" if cert == "calcolo nostro" else ""))
        t = None
        if linea:
            mese, anno = next((MESI[x] for x in MESI if re.search(r"\b" + x + r"\b", linea.lower())), 0), re.search(r"\b20\d{2}\b", linea)
            if not mese or not anno:
                sys.exit(f"fondi.md, {titolo}, **{k}**: \"sulla linea\" vuole mese e anno: {linea}")
            t = int(anno.group(0)) + mese / 12
        pezzi.append({"v": cifra_it(num), "lbl": num, "pre": (pre or "").strip(), "nome": nome.strip(), "cert": cert, "t": t, "fonti": fonti})
    if not pezzi:
        sys.exit(f"fondi.md, {titolo}, **{k}**: nessuna riga con la cifra")
    return pezzi


STATI = ("pagati", "per altro", "impegnati", "senza impegni", "non usati", "revocati", "da arrivare", "non si sa")
PUNTO = re.compile(r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?) € · \[([a-z0-9-]+)\] · (?:dal (\d{4})(?: fino al (\d{4}))? · )?(" + "|".join(STATI) + r"): (.+)$")


def punto_fondo(f, titolo):
    """La voce **A che punto:** dei fondi pubblici (deciso il 27/10/2026), per "Dove sono finiti i fondi pubblici?": il testo
    è chi dà i soldi, oppure "non contato: motivo [n]"; le sotto-voci "cifra € · [scheda] · dal anno[ fino al anno] · stato:
    testo [n]" dividono la quota di ogni report per stato (pagati, per altro, impegnati, senza impegni, non usati, revocati,
    da arrivare, non si sa). Si ferma se manca la voce o la fonte, o se i pezzi di un report non fanno una cifra della sua
    riga in **Report**."""
    v = f["voci"].get("A che punto")
    if not v:
        sys.exit(f"fondi.md, {titolo}: manca la voce **A che punto:** (chi dà i soldi e le sotto-voci per stato, o \"non contato: motivo [n]\")")
    if v["testo"].startswith("non contato:"):
        if not re.search(r"\[\d+\]\.?$", v["testo"]):
            sys.exit(f"fondi.md, {titolo}, **A che punto**: \"non contato\" vuole il motivo con la fonte")
        return {"escluso": v["testo"][len("non contato:"):].strip()}
    pezzi = []
    for r in v["sub"]:
        m = PUNTO.match(r)
        if not m or not re.search(r"\[\d+\]\.?$", m.group(6)) or m.group(2) not in f["report"]:
            sys.exit(f"fondi.md, {titolo}, **A che punto**: la riga deve essere \"cifra € · [scheda di Report] · dal anno · stato: testo [n]\": {r[:70]}")
        num, sid, dal, fino, stato, h = m.groups()
        pezzi.append({"v": cifra_it(num), "lbl": num, "id": sid, "dal": int(dal) if dal else None, "fino": int(fino) if fino else None, "stato": stato, "h": h})
    if not v["testo"] or not pezzi:
        sys.exit(f"fondi.md, {titolo}, **A che punto**: servono chi dà i soldi e almeno una sotto-voce")
    for sid in dict.fromkeys(p["id"] for p in pezzi):
        tot = sum(p["v"] for p in pezzi if p["id"] == sid)
        cifre = [cifra_it(x) for r in f["voci"]["Report"]["sub"] if r.startswith(f"[{sid}]") for x in re.findall(r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?) €", r)]
        if not any(abs(tot - c) < .005 for c in cifre):
            sys.exit(f"fondi.md, {titolo}, **A che punto**: i pezzi di [{sid}] fanno {num_it(tot, 2)} €, che non è una cifra della sua riga in **Report**")
    return {"chi": v["testo"].rstrip("."), "pezzi": pezzi}


def semestri_fondo(f, titolo):
    """Le sotto-voci di **Speso** "primo|secondo semestre anno · cifra alla fabbrica · cifra di Ilva [n]" (o "· relazioni non
    trovate") e la riga "In questi N semestri fanno X milioni per la fabbrica e Y milioni di Ilva (calcolo nostro)": la
    costruzione si ferma se il totale non torna (con le cifre arrotondate può cambiare di un centesimo per semestre)."""
    righe, tot = [], None
    for r in f["voci"].get("Speso", {"sub": []})["sub"]:
        m = re.match(r"((?:primo|secondo) semestre \d{4}(?: e (?:primo|secondo) semestre \d{4})?) · (.+)$", r)
        if not m:
            mt = re.match(r"In questi (\d+) semestri fanno ([\d.,]+) milioni per la fabbrica e ([\d.,]+) milioni di Ilva \(calcolo nostro\)", r)
            tot = (int(mt.group(1)), mt.group(2), mt.group(3)) if mt else tot
            continue
        if m.group(2).startswith("relazioni non trovate"):
            righe.append({"quando": m.group(1), "manca": m.group(2)}); continue
        pp = m.group(2).split(" · ")
        fonti = re.search(r"((?:\[\d+\])+)$", pp[-1])
        if len(pp) != 2 or not fonti:
            sys.exit(f"fondi.md, {titolo}, **Speso**: la riga deve essere \"semestre · cifra alla fabbrica · cifra di Ilva [n]\": {r[:60]}")
        val = lambda p: 0.0 if p.startswith("nessun") else cifra_it(re.match(r"([\d.,]+) milioni", p).group(1))
        righe.append({"quando": m.group(1), "fab": val(pp[0]), "ilva": val(pp[1]), "fonti": fonti.group(1)})
    if not righe:
        return None
    dati = [x for x in righe if "manca" not in x]
    if not tot or tot[0] != len(dati) or any(abs(sum(x[k] for x in dati) - cifra_it(s)) > .006 * len(dati) for k, s in (("fab", tot[1]), ("ilva", tot[2]))):
        sys.exit(f"fondi.md, {titolo}, **Speso**: manca la riga \"In questi N semestri fanno ...\" o le cifre non tornano con i {len(dati)} semestri")
    return {"righe": righe, "tot": tot}


def leggi_fondi(schede):
    """Una sezione "## nome" per fondo, con voci "- **Chi lo dà:** ...", "**Report:**" (sotto-voci "[scheda] cifra"),
    "**Speso:**", "**Da sapere:**"; le sezioni senza testo ("## Fondi pubblici") sono i gruppi. Restituisce
    {gruppi: [[titolo, [fondo]]], altre: {titolo: righe}, fonti, controllo}; si ferma se un fondo non ha chi, importo
    o report, se una scheda non esiste o se una fonte non è nell'elenco."""
    txt = (ROOT / "fondi.md").read_text(encoding="utf-8")
    ids = {s["id"] for s in schede}
    gruppi, altre = [], {}
    for sez in txt.split("\n## ")[1:]:
        titolo, _, corpo = sez.partition("\n")
        titolo, righe = titolo.strip(), [l for l in corpo.splitlines() if l.strip() != "---"]
        if titolo in ALTRE_FONDI:
            altre[titolo] = righe; continue
        if not any(l.strip() for l in righe):
            gruppi.append([titolo, []]); continue
        f = {"nome": titolo, "id": "f-" + slug(titolo), "voci": {}, "report": []}
        for kind, val in blocks(righe):
            for it in (val if kind == "ul" else []):
                m = re.match(r"\*\*(.+?):?\*\*:?\s*(.*)", it[0])
                if not m:
                    sys.exit(f"fondi.md, {titolo}: una voce non comincia con l'etichetta in grassetto: {it[0][:60]}")
                sub, rientro = [], None
                for r in it[1:]:   # sotto-voci "  - ..." (le righe rientrate di più continuano la sotto-voce)
                    s = re.match(r"^(\s+)-\s+(.*)", r)
                    if s and (rientro is None or len(s.group(1)) <= rientro):
                        sub.append(s.group(2)); rientro = len(s.group(1))
                    elif sub:
                        sub[-1] += " " + r.strip()
                f["voci"][m.group(1).strip()] = {"testo": m.group(2).strip(), "sub": sub}
        for k in ("Chi lo dà", "Importo", "Report"):
            if k not in f["voci"]:
                sys.exit(f"fondi.md, {titolo}: manca la voce **{k}:**")
        for r in f["voci"]["Report"]["sub"]:
            sm = re.match(r"\[([a-z0-9-]+)\]\s*(.*)", r)
            if sm:
                if sm.group(1) not in ids:
                    sys.exit(f"fondi.md, {titolo}: la scheda [{sm.group(1)}] non c'è fra le schede approvate")
                f["report"].append(sm.group(1))
        imp = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?)\s*(miliardi|milioni)?\s*€", f["voci"]["Importo"]["testo"])
        f["importo"] = float(imp.group(1).replace(".", "").replace(",", ".")) * {"miliardi": 1e9, "milioni": 1e6}.get(imp.group(2), 1) if imp else None
        if "Quanto resta" in f["voci"]:   # la linea "Quanto resta": una sotto-voce "cifra milioni € · fine mese anno [n]" per punto
            f["resta"], f["resta_note"] = [], []
            for r in f["voci"]["Quanto resta"]["sub"]:
                if r.startswith("Nota:"):   # "Nota: frase [n]": va accanto alla linea
                    if not re.search(r"\[\d+\]\.?$", r):
                        sys.exit(f"fondi.md, {titolo}: in **Quanto resta** la nota deve finire con la fonte: {r[:60]}")
                    f["resta_note"].append(r[5:].strip()); continue
                rm = re.match(r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?)\s*milioni €\s*·\s*([^\[·]+?)\s*((?:\[\d+\])+)$", r)
                mese = next((MESI[k] for k in MESI if re.search(r"\b" + k + r"\b", rm.group(2).lower())), 0) if rm else 0
                anno = re.search(r"\b(?:19|20)\d{2}\b", rm.group(2)) if rm else None
                if not mese or not anno:
                    sys.exit(f"fondi.md, {titolo}: in **Quanto resta** ogni riga deve essere \"cifra milioni € · mese anno [n]\": {r[:60]}")
                f["resta"].append({"v": float(rm.group(1).replace(".", "").replace(",", ".")), "lbl": rm.group(1), "quando": rm.group(2).strip(),
                                   "t": int(anno.group(0)) + mese / 12, "anno": int(anno.group(0)), "src": rm.group(3)})
            if not f["resta"]:
                sys.exit(f"fondi.md, {titolo}: **Quanto resta** non ha righe \"cifra milioni € · mese anno [n]\"")
            f["pezzi"] = {k: pezzi_fondo(f, k, titolo) for k in ("Per cosa", "Usati per altro")}
            # dove sono andati i soldi delle bonifiche (deciso il 31/10/2026): fabbrica e aree di Ilva, dentro il "al massimo"
            if "Pagati per le bonifiche" in f["voci"]:
                f["pezzi"]["Pagati per le bonifiche"] = pezzi_fondo(f, "Pagati per le bonifiche", titolo)
            prev = sum(p["v"] for p in f["pezzi"]["Per cosa"])
            if not f["importo"] or abs(prev - f["importo"] / 1e6) > .5:
                sys.exit(f"fondi.md, {titolo}: i pezzi di **Per cosa** fanno {num_it(prev, 2)} milioni, non l'importo")
            f["semestri"] = semestri_fondo(f, titolo)
        if not gruppi:
            sys.exit(f"fondi.md: il fondo {titolo} non sta sotto un gruppo (## Fondi pubblici, ## I soldi di Ilva)")
        if "pubblic" in gruppi[-1][0].lower():
            f["punto"] = punto_fondo(f, titolo)
        gruppi[-1][1].append(f)
    fonti = leggi_fonti(altre.get("Fonti", []))
    numeri = {x["n"] for x in fonti}
    for n in map(int, re.findall(r"\[(\d+)\]", txt.split("\n## Fonti")[0])):
        if n not in numeri:
            sys.exit(f"fondi.md: la fonte [{n}] non è nell'elenco delle fonti")
    controllo = next((l.strip() for l in altre.get("Fonti", []) if l.startswith("Ultimo controllo")), "")
    parole = []   # "## Parole": "- **parola**: spiegazione [n]", spiegate al tocco nella pagina; ogni spiegazione con la sua fonte
    for kind, val in blocks(altre.get("Parole", [])):
        for it in (val if kind == "ul" else []):
            m = re.match(r"\*\*(.+?)\*\*: (.+)$", " ".join(x.strip() for x in it))
            if not m or not re.search(r"\[\d+\]\.?$", m.group(2)):
                sys.exit(f"fondi.md, Parole: la riga deve essere \"- **parola**: spiegazione [n]\", con la fonte alla fine: {' '.join(it)[:60]}")
            parole.append({"k": m.group(1), "h": m.group(2)})
    due = []   # "## Due tipi di soldi": "### titolo" e righe "- **voce:** testo [n]", un riquadro per tipo in cima alla pagina
    for kind, val in blocks(altre.get("Due tipi di soldi", [])):
        if kind == "h":
            due.append((val, []))
        for it in (val if kind == "ul" and due else []):
            m = re.match(r"\*\*(.+?):\*\* (.+)$", " ".join(x.strip() for x in it))
            if not m or not re.search(r"\[\d+\]\.?$", m.group(2)):
                sys.exit(f"fondi.md, Due tipi di soldi: la riga deve essere \"- **voce:** testo [n]\", con la fonte alla fine: {' '.join(it)[:60]}")
            due[-1][1].append((m.group(1), m.group(2)))
    if due and (len(due) != 2 or not any("Patrimonio" in t for t, _ in due)):
        sys.exit("fondi.md, Due tipi di soldi: servono due ### , uno per il Patrimonio Destinato e uno per i fondi pubblici")
    return {"gruppi": [g for g in gruppi if g[1]], "altre": altre, "fonti": fonti, "controllo": controllo, "parole": parole, "due": due}


def num_it(x, dec, fisso=True):
    """Un numero all'italiana arrotondato come toLocaleString("it-IT") del sito: dec decimali fissi o, con fisso=False, al massimo dec."""
    s = f"{Decimal(x).quantize(Decimal(1).scaleb(-dec), ROUND_HALF_UP):,.{dec}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return s.rstrip("0").rstrip(",") if dec and not fisso else s


# le cifre come le scrive il sito (fmtSoldi, fmtRiga e pctSpesi in comune.js): i totali e la tabella delle aree di Ilva in soldi.html
# si calcolano qui, così la pagina resta statica; le cifre della home le prende da qui (DATA.soldi)
fmt_soldi = lambda v: (num_it(v, 0), "€") if v < 1e6 else (num_it(v / 1e6, 2), "mln €")
fmt_riga = lambda r: (r["lbl"], "€") if r["pre"] == "meno di" else fmt_soldi(r["v"])
num_js = lambda x: str(int(x)) if float(x).is_integer() else repr(float(x))   # un numero scritto come in JavaScript (5.0 → 5)


def pct_spesi(c):
    if 0 < c["pct"] < 0.1:
        return "meno di 0,1%"
    return (c["pre"] + " " if c["pre"] else "") + num_it(c["pct"], 1 if c["pct"] < 100 else 0, False) + "%"


def ordine_codice(c, gruppo_di):   # come codeCmp in comune.js: gruppo A prima del B, poi lettera e numero
    return (gruppo_di.get(c, "Z"), c[0], int(c[1:]))


def elenco_codici(cs, gruppo_di):
    """Come elencoCodici nella home: numeri di fila uniti ("D1–D5", "A5 e A6")."""
    cs, pezzi, i = sorted(cs, key=lambda c: ordine_codice(c, gruppo_di)), [], 0
    while i < len(cs):
        j = i
        while j + 1 < len(cs) and cs[j + 1][0] == cs[i][0] and int(cs[j + 1][1:]) == int(cs[j][1:]) + 1:
            j += 1
        pezzi += [f"{cs[i]}–{cs[j]}"] if j - i >= 2 else cs[i:j + 1]; i = j + 1
    return ", ".join(pezzi[:-1]) + " e " + pezzi[-1] if len(pezzi) > 1 else "".join(pezzi)


def scrivi_soldi(fondi, schede, gruppo_di, short):
    """sito/soldi.html, "I soldi della bonifica" (rifatta il 31/10/2026): in cima i quattro numeri della home, ognuno con
    "Dettagli" che apre il suo dettaglio in una finestra (i soldi dei Riva: come erano divisi e la tabella di Ilva; dove sono
    andati e i pagati per le bonifiche. I fondi pubblici: da dove vengono; a che punto sono e da quanto aspettano); poi che
    differenza c'è fra i due tipi di soldi e, chiusi, "Per controllare" (un riquadro per fondo con il percorso dei soldi:
    dato → finito in quali report → speso), cosa non sappiamo, le parole e le fonti.
    Pagina statica: si legge anche senza JavaScript (il codice in fondo apre la fonte o il fondo indicati dal link e
    mostra le cifre della linea al tocco)."""
    schede = sorted(schede, key=lambda s: ordine_codice(s["code"], gruppo_di))   # nell'ordine della home
    per_id = {s["id"]: s for s in schede}

    def cita(h, base="#fondi-f"):   # come cite() in comune.js: [3][4][5] → [3–5]; base: dove porta il numero
        def nota(m):
            ns, pezzi, i = sorted({int(x) for x in re.findall(r"\d+", m.group(0))}), [], 0
            while i < len(ns):
                j = i
                while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
                    j += 1
                if j - i >= 2:
                    pezzi.append(f'<a href="{base}{ns[i]}-{ns[j]}" aria-label="fonti da {ns[i]} a {ns[j]}">{ns[i]}–{ns[j]}</a>'); i = j + 1
                else:
                    pezzi.append(f'<a href="{base}{ns[i]}" aria-label="fonte {ns[i]}">{ns[i]}</a>'); i += 1
            return f'<sup class="c">[{", ".join(pezzi)}]</sup>'
        return re.sub(r"(?:\[\d+\])+", nota, h)

    testo = lambda t: cita(inline(re.sub(r"\s+(?=\[\d+\])", "", frasi(t))))
    nome_breve = lambda s: short.get(s["id"]) or re.split(r" \(|:", s["title"])[0]

    def chip(sid):
        s = per_id[sid]
        return f'<a class="area g{gruppo_di.get(s["code"], "A")}" href="r/{sid}.html"><b>{elenco_codici(s["codes"], gruppo_di)}</b>{html.escape(nome_breve(s))}</a>'

    # ---- le cifre dei report: si sommano solo "Soldi disponibili" e "Già spesi"; le cifre dette da Ilva a parte. Servono a
    # In breve e alla tabella delle aree di Ilva (le sezioni con le barre report per report sono state tolte il 27/10/2026)
    ilva = lambda r: bool(re.match(r"Ilva\b", r["chi"]))
    righe = [(s, r) for s in schede for r in s["soldi"] if r["v"] is not None]
    somma = lambda k, di_ilva: sum(r["v"] for s, r in righe if r["k"] == k and ilva(r) == di_ilva)
    js = (ROOT / "sito" / "comune.js").read_text(encoding="utf-8")
    info = ('<button type="button" class="info-i" aria-expanded="false" aria-controls="soldi-info" aria-label="Cosa vogliono dire le cifre">i</button>',
            re.search(r'^const soldiInfoBox = id => `(.*?)`;', js, re.M | re.S).group(1).replace("${id}", "soldi-info"))
    cifre_di = lambda s, k, di_ilva: [r for r in s["soldi"] if r["k"] == k and r["v"] is not None and ilva(r) == di_ilva]
    fra = lambda r: (r["pre"] + " " if r["pre"] else "") + " ".join(fmt_riga(r))

    def ferme(di_ilva):
        """I report con cifre di quel tipo: con il confronto (riga [confronto] sì), dalla percentuale spesa più bassa, e gli
        altri con il motivo per cui il confronto non si può fare."""
        barre, altri = [], []
        for s in schede:
            d, sp, cf = cifre_di(s, "disponibili", di_ilva), cifre_di(s, "spesi", di_ilva), s["confronto"]
            if not d and not sp:
                continue
            dc = None
            if cf and cf["si"]:
                dc = (next((r for r in d if r["p"] == cf["p"]), None) or next((r for r in d if not r["p"]), None)) if cf["p"] else (d[0] if d else None)
            if dc:
                barre.append((s, cf, dc, sp[0])); continue
            altri.append((s, d[0] if d else None, sp[0] if sp else None,
                          html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"\[\d+\]", "", cf["motivo"]))) if cf and not cf["si"]
                          else "nel report c'è solo la cifra dei soldi disponibili" if not sp else "nel report c'è solo la cifra dei già spesi"))
        barre.sort(key=lambda b: b[1]["pct"])
        return barre, altri

    stat = {}   # per tipo di soldi (True: secondo Ilva): totali, report e righe, per In breve e la tabella delle aree di Ilva
    for di_ilva in (True, False):
        barre, altri = ferme(di_ilva)
        con_cifre = len(barre) + len(altri)
        sp = somma("spesi", di_ilva)
        if di_ilva:
            # la tabella di Ilva di febbraio 2023: solo i report con la cifra stanziata, e i pagati solo di quei report (deciso
            # il 31/10/2026: prima c'erano anche i 20,2 milioni dell'amianto, C35, che sono di marzo 2025)
            con_d = {s["id"] for s in schede if cifre_di(s, "disponibili", True)}
            altri = [a for a in altri if a[0]["id"] in con_d]
            sp = sum(r["v"] for s, r in righe if r["k"] == "spesi" and ilva(r) and s["id"] in con_d)
        stat[di_ilva] = {"d": somma("disponibili", di_ilva), "sp": sp, "barre": barre, "altri": altri,
                         "n_rep": len({s["id"] for s, r in righe if r["k"] == "disponibili" and ilva(r) == di_ilva}),
                         "con_cifre": con_cifre, "sotto5": sum(1 for b in barre if b[1]["pct"] < 5)}

    # ---- dove sono finiti i soldi dei Riva: come erano divisi, dove sono andati, quanto resta (Patrimonio Destinato di Ilva)
    dom = [domanda(it, "fondi.md") for kind, val in blocks(fondi["altre"].get("Cosa non sappiamo", [])) if kind == "ol" for it in val]
    riva_p = []   # i pannelli dei due numeri dei soldi dei Riva: (id, html)
    pd = next((f for _, ff in fondi["gruppi"] for f in ff if f.get("resta")), None)
    if pd:
        previsti, usati, ultimo = pd["pezzi"]["Per cosa"], pd["pezzi"]["Usati per altro"], pd["resta"][-1]
        tot, n_usati = pd["importo"] / 1e6, sum(p["v"] for p in usati)
        fonte_imp = "".join(re.findall(r"\[\d+\]", pd["voci"]["Importo"]["testo"].split(".")[0] + "."))
        resto = tot - n_usati - ultimo["v"]   # quello che resta dal conto: bonifiche e altre spese, al massimo (calcolo nostro)
        andati = usati + [{"v": resto, "lbl": num_it(resto, 0), "pre": "al massimo circa", "nome": "bonifiche e altre spese", "cert": "calcolo nostro", "fonti": fonte_imp + ultimo["src"], "t": None},
                          {"v": ultimo["v"], "lbl": ultimo["lbl"], "pre": "", "nome": "rimasti a " + ultimo["quando"], "cert": "certo", "fonti": ultimo["src"], "t": None, "resta": True}]
        bonifiche = sum(p["v"] for p in previsti if "decarbonizzazione" not in p["nome"])
        adi = {c: sum(p["v"] for p in usati if p["nome"].startswith("Acciaierie d'Italia") and p["cert"] == c) for c in CERTEZZA}
        tag = lambda c: f'<small class="cert">{c}</small>'
        grigi = [p for p in previsti if "Aree escluse" not in p["nome"]]

        def colore(p):   # giallo: usati per altro (righe se probabili); arancione: le Aree escluse di Ilva e quello che resta;
            if any(p is q for q in usati):     # tratteggiato: il resto "al massimo" (calcolo nostro); grigi: gli altri pezzi
                return "c-altro" + (" prob" if p["cert"] == "probabile" else "")
            if p["pre"].startswith("al massimo"):
                return "c-max"
            if "Aree escluse" in p["nome"] or p.get("resta"):
                return "c-ilva"
            return f"c-g{1 + next((i for i, q in enumerate(grigi) if q is p), 0)}"

        def barra(pezzi, titolo):   # una barra in pila, stessa scala per le due (il totale del fondo); la cifra dentro solo nei pezzi larghi
            somma = sum(p["v"] for p in pezzi)
            seg = "".join(f'<span class="pz {colore(p)}" style="flex-grow:{num_js(round(p["v"], 2))}" title="{html.escape(p["nome"])}: {p["pre"] + " " if p["pre"] else ""}{p["lbl"]} milioni €">'
                          f'{p["lbl"] if p["v"] / somma >= .1 else ""}</span>' for p in pezzi)
            leg = "".join(f'<li><i class="sw {colore(p)}"></i><b>{p["lbl"]}</b><span>{html.escape(p["nome"])}{", " + p["pre"] if p["pre"] else ""} {tag(p["cert"])}{cita(p["fonti"])}</span></li>' for p in pezzi)
            return (f'<div class="pzb" role="img" aria-label="{titolo}, in milioni di euro: ' + "; ".join(f'{p["nome"]} {p["lbl"]}' for p in pezzi) + f'">{seg}</div>'
                    f'<ul class="pz-leg">{leg}</ul>')

        domande_pd = [d for d in dom if re.search(r"Patrimonio Destinato|dei Riva|Aree escluse", d["q"])]
        # 3. quanto ha speso Ilva nelle sue aree (deciso il 27/10/2026, al posto della linea "quanto resta" e della sezione a
        # parte con le barre): una tabella come quella dei fondi pubblici, dalla percentuale spesa più bassa
        si = stat[True]
        def riga_i(s, cf, d, sp):
            return (f'<tr><td><a class="fr-n" href="r/{s["id"]}.html"><b class="g{gruppo_di.get(s["code"], "A")}">{elenco_codici(s["codes"], gruppo_di)}</b>{html.escape(nome_breve(s))}</a></td>'
                    f'<td>{fra(d)}</td><td>{fra(sp)}</td><td>{pct_spesi(cf)}</td></tr>')
        def riga_nd(s, d, sp, motivo):
            return (f'<tr><td><a class="fr-n" href="r/{s["id"]}.html"><b class="g{gruppo_di.get(s["code"], "A")}">{elenco_codici(s["codes"], gruppo_di)}</b>{html.escape(nome_breve(s))}</a>'
                    f'<small>{html.escape(motivo, quote=False)}</small></td><td>{fra(d) if d else "?"}</td><td>{fra(sp) if sp else "?"}</td><td>?</td></tr>')
        # nella finestra "Nel fondo" (deciso il 31/10/2026), accanto ai soldi previsti per le aree di Ilva: le cifre di Ilva
        # sono stanziamenti, non spese; dentro i soldi usciti ("al massimo") c'è solo la parte spesa
        aree_p = next(p for p in previsti if "Aree escluse" in p["nome"])
        ilva_tab = (f'<h3 class="pz-h" id="ilva">Quanto aveva speso Ilva nelle sue aree {info[0]}<small>secondo Ilva, febbraio 2023</small></h3>{info[1]}'
                    f'<p class="chart-intro">Dei {aree_p["lbl"]} milioni € per le aree di Ilva{cita(aree_p["fonti"])}, nella tabella di febbraio 2023 Ilva ne aveva stanziati <b>{num_it(si["d"] / 1e6, 2)}</b> per le {si["n_rep"]} aree del sito '
                    f'e ne aveva spesi <b>{num_it(si["sp"] / 1e6, 2)}</b>, circa il {num_it(si["sp"] / si["d"] * 100, 0)}% (calcolo nostro). In {si["sotto5"]} aree su {len(si["barre"])} era stato speso meno del 5% (calcolo nostro). '
                    'Sono le cifre dichiarate da Ilva: nessun ente pubblico le ha controllate, e dopo febbraio 2023 non ci sono cifre area per area.</p>'
                    '<table class="resta-tab fp-tab ilva-tab"><thead><tr><th>Area</th><th>Stanziati</th><th>Già spesi</th><th>%</th></tr></thead><tbody>'
                    + "".join(riga_i(*b) for b in si["barre"]) + "".join(riga_nd(*a) for a in si["altri"])
                    + f'<tr class="tot"><td>{si["n_rep"]} aree (calcolo nostro)</td><td>{num_it(si["d"] / 1e6, 2)} mln €</td><td>{num_it(si["sp"] / 1e6, 2)} mln €</td><td>circa {num_it(si["sp"] / si["d"] * 100, 0)}%</td></tr>'
                    '</tbody></table>')
        # dentro le "bonifiche e altre spese" (**Pagati per le bonifiche** di fondi.md, deciso il 31/10/2026): quanto è andato
        # alla fabbrica e quanto alle aree di Ilva, con il tratteggio del pezzo "al massimo"
        pagati_b = pd["pezzi"].get("Pagati per le bonifiche", [])
        dentro = (f'<div class="pz-p"><h3>Dentro le bonifiche e altre spese<small>milioni €, secondo i commissari di Ilva, dal 2018 a fine 2024</small></h3><ul class="pz-leg">'
                  + "".join(f'<li><i class="sw c-max"></i><b>{p["lbl"]}</b><span>{html.escape(p["nome"])}{", " + p["pre"] if p["pre"] else ""} {tag(p["cert"])}{cita(p["fonti"])}</span></li>' for p in pagati_b)
                  + '</ul><p class="note">Le aree di Ilva sono contate tutte insieme. Area per area ci sono solo le cifre di Ilva di febbraio 2023: '
                  '<a href="#ilva">quanto aveva speso Ilva nelle sue aree →</a></p></div>') if pagati_b else ""
        # i due numeri della home si aprono (deciso il 31/10/2026): "Nel fondo" su come erano divisi e quanto aveva speso Ilva
        # nelle sue aree, "Usati per altro" su dove sono andati e cosa c'è dentro le bonifiche
        certezza = (f'<p class="note">Accanto a ogni cifra: {tag("certo")} è scritta in una relazione, {tag("probabile")} lo dicono più fonti ma nessuna relazione, '
                    f'{tag("calcolo nostro")} l\'abbiamo calcolata noi.</p>')
        riva_p = [
            ("p-fondo", f'<p class="chart-intro">Il Patrimonio Destinato è il fondo di Ilva per le bonifiche e il risanamento, nato soprattutto dall\'accordo con la famiglia Riva{cita(fonte_imp)}.</p>'
                        f'<div class="pz-p"><h3>Come erano divisi<small>milioni €, secondo Ilva, giugno 2022</small></h3>{barra(previsti, "Come erano divisi")}</div>'
                        + certezza + ilva_tab
                        + "".join(f'<p class="aperta"><b>{cita(d["q"])}</b> <a href="#domande">Cosa non sappiamo →</a></p>' for d in domande_pd)
                        + f'<p class="note"><a href="#{pd["id"]}">Il Patrimonio Destinato, da dove viene e per cosa →</a></p>'),
            ("resta", f'<p class="risposta">Dei {num_it(tot, 0)} milioni € per bonifiche e risanamento{cita(fonte_imp)}, circa <b>{num_it(n_usati, 0)} milioni</b> sono stati usati per altro, soprattutto per far funzionare la fabbrica (calcolo nostro). '
                      f'Per le bonifiche ne sono andati <b>al massimo circa {num_it(resto, 0)}</b> (calcolo nostro). A {ultimo["quando"]} ne restavano <b>{ultimo["lbl"]} milioni</b>{cita(ultimo["src"])}.</p>'
                      f'<div class="pz-p"><h3>Dove sono andati<small>milioni €, fino a fine 2025</small></h3>{barra(andati, "Dove sono andati")}'
                      f'<p class="note">Usati per altro, in giallo: circa <b>{num_it(n_usati, 0)} milioni</b>. Ad Acciaierie d\'Italia, per far funzionare la fabbrica, ne sono andati {num_it(adi["certo"], 0) + (" certi, " + num_it(adi["certo"] + adi["probabile"], 0) + " contando i probabili" if adi["probabile"] else "")}. '
                      f'Il resto, al massimo circa {num_it(resto, 0)} milioni, comprende le bonifiche nella fabbrica e nelle aree di Ilva e le altre spese del fondo, contro i {num_it(bonifiche, 0)} milioni previsti per le bonifiche (calcolo nostro).</p></div>'
                      + dentro + certezza)]


    # ---- dove sono finiti i fondi pubblici (deciso il 27/10/2026), come per i soldi dei Riva: 1. da dove vengono (per chi li
    # dà), 2. a che punto sono (per stato), 3. da quanto tempo aspettano (una riga per quota di report). Dalla voce **A che
    # punto** di fondi.md: si contano solo le quote dei report, non i fondi interi; i fondi "non contati" sono detti sotto
    pub = [f for t, ff in fondi["gruppi"] if "pubblic" in t.lower() for f in ff]
    pz_pub = [dict(p, f=f) for f in pub if "pezzi" in f.get("punto", {}) for p in f["punto"]["pezzi"]]
    esclusi = [f for f in pub if "escluso" in f.get("punto", {})]
    tot_pub = sum(p["v"] for p in pz_pub)
    GRUPPI_ST = [("pagati", ("pagati",), "c-pag", "Pagati", "usciti dai conti: pagati per i lavori o girati a un Comune"),
                 ("altro", ("per altro",), "c-altro", "Usati per altro", "dati per una cosa e usati per altre"),
                 ("fermi", ("impegnati", "senza impegni"), "c-fermi", "Non ancora pagati", "impegnati, o ancora senza impegni"),
                 ("arrivo", ("da arrivare",), "c-max", "Devono ancora arrivare", "assegnati, arrivano a rate negli anni prossimi"),
                 ("persi", ("revocati", "non usati"), "c-persi", "Revocati o non usati", "tolti dopo essere stati assegnati, o avanzati a lavoro finito"),
                 ("nonsi", ("non si sa",), "c-nonsi", "Non si sa", "le fonti non dicono se e come sono stati spesi")]
    gr_di = {s: g for g in GRUPPI_ST for s in g[1]}
    g_tot = {g[0]: sum(p["v"] for p in pz_pub if gr_di[p["stato"]] is g) for g in GRUPPI_ST}
    m2 = lambda v: num_it(v / 1e6, 2)
    nome_f = lambda f: f["nome"].split(" (")[0]

    def pct_q(v, tot):   # "circa il 3%", "meno dell'1%"
        x = v / tot * 100
        return "0%" if not x else "meno dell'1%" if x < 1 else f"circa il {num_it(x, 0)}%" if x < 99.5 else "tutto"

    def barra_st(segs, titolo, alta=True):   # segs: (classe, valore €, nome); la cifra dentro solo nei pezzi larghi
        tot = sum(v for _, v, _ in segs) or 1
        return (f'<div class="pzb{"" if alta else " sottile"}" role="img" aria-label="{titolo}, in milioni di euro: ' + "; ".join(f"{html.escape(n)} {m2(v)}" for _, v, n in segs) + '">'
                + "".join(f'<span class="pz {c}" style="flex-grow:{num_js(round(v / tot * 100, 3))}" title="{html.escape(n)}: {m2(v)} milioni €">{m2(v) if alta and v / tot >= .12 else ""}</span>' for c, v, n in segs) + "</div>")

    pub_p = []   # i pannelli dei due numeri dei fondi pubblici: (id, html)
    if pz_pub:
        # 1. da dove vengono: per chi dà i soldi, dal più grande; sotto ognuno i suoi fondi
        per_chi = {}
        for p in pz_pub:
            per_chi.setdefault(p["f"]["punto"]["chi"], []).append(p)
        chi_ord = sorted(per_chi.items(), key=lambda kv: -sum(p["v"] for p in kv[1]))
        col_chi = dict(zip([c for c, _ in chi_ord], ("c-chi1", "c-chi2", "c-g2", "c-g3", "c-g1")))
        def fondi_li(pp):   # i fondi di chi dà i soldi, dal più grande, con i report che pagano
            ff = {}
            for p in pp:
                f0, v0, rr = ff.get(p["f"]["id"], (p["f"], 0, []))
                ff[p["f"]["id"]] = (f0, v0 + p["v"], rr + ([p["id"]] if p["id"] not in rr else []))
            return "".join(f'<li><p><b>{m2(v)} milioni €</b> · <a href="#{f["id"]}">{html.escape(f["nome"])}</a></p><div class="aree">{"".join(chip(r) for r in rr)}</div></li>'
                           for f, v, rr in sorted(ff.values(), key=lambda x: -x[1]))
        # come la parte 2: ogni riga si apre con la freccia sui suoi fondi
        leg1 = "".join(f'<details class="fp-st"><summary><i class="sw {col_chi[c]}"></i><b>{m2(sum(p["v"] for p in pp))}</b><span>{html.escape(c)}'
                       f'<small>{"1 fondo" if len({p["f"]["id"] for p in pp}) == 1 else str(len({p["f"]["id"] for p in pp})) + " fondi"}</small></span></summary><ul class="strane">{fondi_li(pp)}</ul></details>'
                       for c, pp in chi_ord)
        parte1 = barra_st([(col_chi[c], sum(p["v"] for p in pp), c) for c, pp in chi_ord], "Da dove vengono") + f'<div class="fp-leg">{leg1}</div>'
        # 2. a che punto sono: per stato; ogni stato si apre sui suoi pezzi, con il report, il fondo e la fonte
        def pezzo_li(p):
            return f'<li>{chip(p["id"])}<p><b>{p["lbl"]} €</b> · {html.escape(nome_f(p["f"]))}: {testo(p["h"])}</p></li>'
        leg2 = "".join(f'<details class="fp-st"><summary><i class="sw {cls}"></i><b>{m2(g_tot[k])}</b><span>{nome}<small>{spiega}</small></span></summary>'
                       f'<ul class="strane">{"".join(pezzo_li(p) for p in sorted([p for p in pz_pub if gr_di[p["stato"]][0] == k], key=lambda p: -p["v"]))}</ul></details>'
                       for k, _, cls, nome, spiega in GRUPPI_ST if g_tot[k])
        parte2 = barra_st([(cls, g_tot[k], nome) for k, _, cls, nome, _ in GRUPPI_ST if g_tot[k]], "A che punto sono") + f'<div class="fp-leg">{leg2}</div>'
        if g_tot["pagati"] < stat[False]["sp"]:
            parte2 += (f'<p class="note">Nelle schede dei report i soldi già spesi sono di più ({m2(stat[False]["sp"])} milioni, sommandoli): quando una fonte non dice '
                       'con quale fondo sono stati fatti i pagamenti, qui quei soldi sono fra i "non si sa" (calcolo nostro).</p>')
        # 3. da quanto tempo aspettano: una riga per quota (fondo e report), dall'anno in cui i soldi ci sono a oggi, o a
        # quando sono stati spesi tutti; i pezzi senza anno (i revocati) non ci sono
        quote = {}
        for p in pz_pub:
            quote.setdefault((p["f"]["id"], p["id"]), []).append(p)
        righe_t = []
        for pp in quote.values():
            dal = min((p["dal"] for p in pp if p["dal"]), default=None)
            if dal is None:
                continue
            aperta = any(gr_di[p["stato"]][0] in ("fermi", "arrivo", "nonsi") for p in pp)
            righe_t.append({"pp": pp, "dal": dal, "fine": OGGI.year if aperta else max(p["fino"] or dal for p in pp), "aperta": aperta, "q": sum(p["v"] for p in pp)})
        righe_t.sort(key=lambda r: (r["dal"], -r["q"]))
        def riga_t(r):   # una riga della tabella: la quota, da quando, quanti anni, a che punto
            pp, n = r["pp"], r["fine"] - r["dal"]
            gruppi = [(g, sum(p["v"] for p in pp if gr_di[p["stato"]] is g)) for g in GRUPPI_ST]
            gruppi = [(g, v) for g, v in gruppi if v]
            pag = sum(v for g, v in gruppi if g[0] == "pagati")
            sid = pp[0]["id"]
            anni = (str(n) if n else "&lt;1") if r["aperta"] else ("✓ " + (str(n) if n else "&lt;1"))
            resto = ", ".join(f'{g[3].lower()} ' + pct_q(v, r["q"]).replace("circa il ", "").replace("tutto", "100%") for g, v in sorted(gruppi, key=lambda gv: -gv[1]) if g[0] != "pagati")   # il resto della quota, a parole
            return (f'<tr><td><a class="fr-n" href="r/{sid}.html"><b class="g{gruppo_di.get(per_id[sid]["code"], "A")}">{elenco_codici(per_id[sid]["codes"], gruppo_di)}</b>{html.escape(nome_breve(per_id[sid]))}</a>'
                    f'<small>{euro_breve(r["q"])} · {html.escape(pp[0]["f"]["punto"]["chi"])}</small></td><td>{r["dal"]}</td><td class="{"" if r["aperta"] else "ok"}">{anni}</td>'
                    f'<td><b>pagati {pct_q(pag, r["q"]).replace("circa il ", "").replace("tutto", "100%")}</b>{f"<small>{resto}</small>" if resto else ""}</td></tr>')
        parte3 = ('<table class="resta-tab fp-tab"><thead><tr><th>Quota</th><th>Dal</th><th>Anni</th><th>A che punto</th></tr></thead><tbody>'
                  + "".join(map(riga_t, righe_t)) + "</tbody></table>")
        risposta = (f'Per le aree del sito sono stati assegnati <b>circa {num_it(tot_pub / 1e6, 0)} milioni €</b> di fondi pubblici, e ne risultano pagati '
                    f'<b>{m2(g_tot["pagati"])} milioni</b>, {pct_q(g_tot["pagati"], tot_pub)} (calcolo nostro). '
                    f'Circa {num_it(g_tot["altro"] / 1e6, 0)} milioni sono stati usati per altro, {num_it(g_tot["fermi"] / 1e6, 0)} aspettano ancora di essere pagati '
                    f'e di {num_it(g_tot["nonsi"] / 1e6, 0)} non si sa cosa ne è stato; altri {num_it(g_tot["arrivo"] / 1e6, 0)} devono ancora arrivare'
                    + (f' e {num_it(g_tot["persi"] / 1e6, 0)} sono stati revocati o non usati' if g_tot["persi"] else '') + ' (calcolo nostro).')
        # i due numeri della home si aprono (deciso il 31/10/2026): "Assegnati ai report" su da dove vengono, "Pagati" su a
        # che punto sono e da quanto tempo aspettano
        pub_p = [
            ("p-assegnati", '<p class="chart-intro">Le quote dei fondi pubblici che vanno ai report del sito, atto per atto: non contiamo la parte dei fondi che va ad altri interventi.</p>'
                            f'<div class="pz-p"><h3>Da dove vengono<small>milioni €, per chi li dà</small></h3>{parte1}</div>'
                            + (f'<p class="note">Non contiamo: ' + "; ".join(f'<a href="#{f["id"]}">{html.escape(nome_f(f))}</a>, perché {testo(f["punto"]["escluso"])[:-1] if testo(f["punto"]["escluso"]).endswith(".") else testo(f["punto"]["escluso"])}' for f in esclusi) + ".</p>" if esclusi else "")),
            ("fondi-pubblici", f'<p class="risposta">{risposta}</p>'
                               f'<div class="pz-p"><h3>A che punto sono<small>milioni €, con le ultime cifre trovate</small></h3>{parte2}</div>'
                               '<h3 class="pz-h">Da quanto tempo aspettano</h3>'
                               '<p class="chart-intro">Una riga per ogni quota, dalla più vecchia. <b>Anni</b>: da quanti anni ci sono i soldi; con ✓ sono stati spesi tutti, e il numero dice in quanti anni. Le percentuali sono calcolo nostro.</p>'
                               + parte3)]

    # ---- i quattro numeri della home in cima (deciso il 31/10/2026, al posto di "In breve"): le stesse caselle del riquadro
    # "Soldi" della home (DATA.soldi), due per tipo di soldi; ogni casella è un bottone "Dettagli" che apre il suo dettaglio
    # in una finestra sopra la pagina (dialog). Senza JavaScript i dettagli si vedono tutti, sotto le caselle
    casella = lambda nome, n, u, sotto: {"nome": nome, "n": n, "u": u, "sotto": sotto}
    caselle = {"riva": [casella("Nel fondo", num_it(tot, 0), "mln €", "lasciati dai Riva per bonifiche e risanamento"),
                        casella("Usati per altro", f"circa {num_it(n_usati, 0)}", "mln €", "soprattutto per far funzionare la fabbrica (calcolo nostro)")] if pd else [],
               "pub": [casella("Assegnati ai report", f"circa {num_it(tot_pub / 1e6, 0)}", "mln €", "quote dei fondi per i report del sito (calcolo nostro)"),
                       casella("Pagati", m2(g_tot["pagati"]), "mln €", f"{pct_q(g_tot['pagati'], tot_pub)} (calcolo nostro)")] if pz_pub else []}

    def sezione(sid, cls, titolo, sotto, cc, pannelli):
        if not cc:
            return ""
        bott = "".join(f'<button type="button" class="nb" aria-haspopup="dialog" aria-controls="{pid}"><small>{html.escape(c["nome"])}</small><b>{html.escape(c["n"])}</b>'
                       f'<span class="u">{c["u"]}</span><span class="s">{html.escape(c["sotto"])}</span><span class="ap" aria-hidden="true">Dettagli</span></button>'
                       for c, (pid, _) in zip(cc, pannelli))
        pan = "".join(f'<dialog class="nb-d {cls}" id="{pid}" open aria-labelledby="{pid}-t"><header class="nb-dh"><div><small>{html.escape(titolo)}</small>'
                      f'<b id="{pid}-t">{html.escape(c["nome"])}: {html.escape(c["n"])} {c["u"]}</b></div>'
                      f'<button type="button" class="nb-x" aria-label="Chiudi">×</button></header><div class="nb-p">{segna(h)}</div></dialog>'
                      for c, (pid, h) in zip(cc, pannelli))
        return (f'<section class="card chart sz nb-s {cls}" id="{sid}"><h2>{titolo}<small>{sotto}</small></h2>'
                f'<div class="nb-g">{bott}</div>{pan}</section>')

    # ---- che differenza c'è fra i due tipi di soldi (## Due tipi di soldi di fondi.md): una tabellina a due colonne, con
    # da dove vengono, chi li spende, chi dà le cifre e in quanti report
    revocato = lambda f: "revocat" in f["nome"]
    rep_pub = {r for t, ff in fondi["gruppi"] if "pubblic" in t.lower() for f in ff if not revocato(f) for r in f["report"]}
    rep_pd = set(pd["report"]) if pd else set()
    def quanti(di_ilva):
        n, c = (len(rep_pd), stat[True]["con_cifre"]) if di_ilva else (len(rep_pub), stat[False]["con_cifre"])
        return f"{n} report del sito" + (", tutti con le cifre" if c >= n else f", {c} con le cifre")
    diff = ""
    if fondi["due"]:
        col = sorted(fondi["due"], key=lambda tr: "Patrimonio" not in tr[0])   # prima i soldi dei Riva
        voci = list(dict.fromkeys(k for _, rr in col for k, _ in rr))
        val = lambda rr, k: next((testo(v) for kk, v in rr if kk == k), "")
        diff = ('<section class="card chart sz" id="differenza"><h2>Che differenza c\'è</h2>'
                '<div class="dt"><span></span><b class="dt-h dt-pd">I soldi dei Riva</b><b class="dt-h dt-pub">I fondi pubblici</b>'
                + "".join(f'<span class="dt-k">{html.escape(k)}</span>' + "".join(f'<div>{val(rr, k)}</div>' for _, rr in col) for k in voci)
                + f'<span class="dt-k">Quanti report</span><div>{quanti(True)}</div><div>{quanti(False)}</div></div></section>')

    # ---- le parole difficili (## Parole di fondi.md): in ogni sezione, la prima volta che compare una parola, un link che
    # la spiega al tocco (la spiegazione è nel riquadro "Le parole" in fondo, che funziona anche senza JavaScript)
    glos = [dict(p, id="parola-" + slug(p["k"]), re=re.compile(r"\b" + re.escape(p["k"]).replace("'", "(?:'|&#x27;|&#39;|’)") + r"\b", re.I)) for p in fondi["parole"]]

    def segna(h):
        fatte, out, dentro = set(), [], 0
        for pz in re.split(r"(<[^>]+>)", h):
            if pz.startswith("<"):
                m = re.match(r"<(/?)(a|h\d|summary|button|small|sup|label|select|option|template)\b", pz)
                if m:
                    dentro += -1 if m.group(1) else 1
            elif not dentro:
                for g in glos:
                    if g["id"] not in fatte:
                        pz, n = g["re"].subn(lambda m, g=g: f'<a class="parola" href="#{g["id"]}" aria-haspopup="dialog">{m.group(0)}</a>', pz, count=1)
                        if n:
                            fatte.add(g["id"])
            out.append(pz)
        return "".join(out)
    parole = (f'<details class="acc" id="parole"><summary><span>Le parole<small>Cosa vogliono dire {len(glos)} parole che tornano spesso</small></span></summary><div class="body"><dl class="parole">'
              + "".join(f'<div id="{g["id"]}"><dt>{html.escape(g["k"])}</dt><dd>{cita(inline(g["h"]))}</dd></div>' for g in glos) + "</dl></div></details>") if glos else ""

    def voce_report(r):   # "[scheda] cifra e per cosa" → il report e la sua quota; le altre righe come testo
        m = re.match(r"\[([a-z0-9-]+)\]\s*(.*)", r)
        return f'<li>{chip(m.group(1))}<span>{testo(m.group(2))}</span></li>' if m else f'<li class="altro"><span>{testo(r)}</span></li>'

    def voce(v, cls=""):   # testo della voce e sotto-voci; dei pezzi delle barre ("cifra · nome · certo: testo") la cifra in grassetto e il testo
        h = f"<p>{testo(v['testo'])}</p>" if frasi(v["testo"]) else ""
        pezzo = lambda m: f"**{(m.group(1) or '')}{m.group(2)} milioni €**: {m.group(6)}"
        sub = [PEZZO.sub(pezzo, x) for x in v["sub"] if frasi(x)]
        return h + (f'<ul{cls}>' + "".join(f"<li>{testo(x)}</li>" for x in sub) + "</ul>" if sub else "")

    def fondo(f):
        v = f["voci"]
        nome, _, sotto = f["nome"].partition(" (")
        sotto = sotto.rstrip(")")
        n = len(dict.fromkeys(f["report"]))
        dato = "".join(f'<div><span class="k">{k}</span>{voce(v[k])}</div>' for k in list(DATO) + [k for k in v if k not in DATO + ("Report", "Speso", "Da sapere", "A che punto")] if k in v)
        rep = v["Report"]
        finito = (f"<p>{testo(rep['testo'])}</p>" if rep["testo"] else "") + f'<ul class="dove">{"".join(voce_report(r) for r in rep["sub"])}</ul>'
        speso = voce(v["Speso"]) if "Speso" in v else "<p>Le fonti non lo dicono.</p>"
        sapere = f'<div class="sapere"><h4>Da sapere</h4>{voce(v["Da sapere"])}</div>' if "Da sapere" in v else ""
        som = [x for x in (html.escape(sotto), euro_breve(f["importo"]) if f["importo"] else "", f"{n} report" if n else "") if x]
        return (f'<details class="acc fondo" id="{f["id"]}"><summary><span>{html.escape(nome)}<small>{" · ".join(som)}</small></span></summary>'
                f'<div class="body"><ol class="percorso">'
                f'<li><span class="tappa">Dato</span><div class="dato">{dato}</div></li>'
                f'<li><span class="tappa">Finito in</span>{finito}</li>'
                f'<li><span class="tappa">Speso</span>{speso}</li></ol>{sapere}</div></details>')

    gruppi = "".join(f'<div class="gruppo"><h3>{html.escape(t)}<small>{len(ff)} {"fondo" if len(ff) == 1 else "fondi"}</small></h3><div class="accs">{"".join(map(fondo, ff))}</div></div>' for t, ff in fondi["gruppi"])
    altre = fondi["altre"]
    lista = lambda righe: "".join(voce_report(" ".join(x.strip() for x in it)) for kind, val in blocks(righe) if kind == "ul" for it in val)
    altro = lambda righe: "".join(f"<li><span>{testo(' '.join(x.strip() for x in it))}</span></li>" for kind, val in blocks(righe) if kind == "ul" for it in val)
    # "Per controllare" (deciso il 31/10/2026): una riga sola che si apre sui fondi, uno per riquadro, e sui soldi citati
    # nelle schede che non pagano una bonifica; sotto, sempre in vista, cosa non sappiamo, le parole e le fonti
    extra = []
    if altre.get("Report senza un fondo conosciuto"):
        extra.append(f'<details class="acc"><summary><span>Report senza un fondo conosciuto</span></summary><div class="body"><ul class="dove">{lista(altre["Report senza un fondo conosciuto"])}</ul></div></details>')
    if altre.get("Citati nelle schede ma non per la bonifica"):
        extra.append(f'<details class="acc"><summary><span>Citati nelle schede ma non per la bonifica<small>Soldi che non pagano una bonifica del censimento</small></span></summary><div class="body"><ul class="dove">{altro(altre["Citati nelle schede ma non per la bonifica"])}</ul></div></details>')
    n_f = {("pub" if "pubblic" in t.lower() else "ilva"): len(ff) for t, ff in fondi["gruppi"]}
    conta = " e ".join(x for x in (f'{n_f["pub"]} {"fondo pubblico" if n_f["pub"] == 1 else "fondi pubblici"}' if n_f.get("pub") else "",
                                   f'{n_f["ilva"]} di Ilva' if n_f.get("ilva") else "") if x)
    dopo = [f'<details class="acc" id="fondi"><summary><span>Per controllare<small>Fondo per fondo, con le fonti: {conta}</small></span></summary><div class="body">'
            '<p class="chart-intro">Ogni riquadro è un fondo: un atto (una delibera, un decreto, un accordo) che ha messo soldi per la bonifica. '
            'Dentro c\'è il percorso dei soldi: chi li ha dati, in quali report sono finiti e quanto è stato speso. '
            'Se lo stesso atto paga più interventi, le quote stanno nello stesso riquadro, così nessun fondo si conta due volte.</p>'
            f'{gruppi}' + (f'<div class="gruppo"><h3>Altro</h3><div class="accs">{"".join(extra)}</div></div>' if extra else "") + '</div></details>']
    if dom:
        ol = lambda xs, k="": f'<ol class="unk {k}">' + "".join(f'<li><span><b>{cita(d["q"])}</b>{cita(d["h"])}</span></li>' for d in xs) + "</ol>"
        al, fo = [d for d in dom if d["t"] != "fonti"], [d for d in dom if d["t"] == "fonti"]
        dopo.append(f'<details class="acc" id="domande"><summary><span>Cosa non sappiamo<small>{len(dom)} domande sui soldi</small></span></summary><div class="body">'
                    + (f'<h4 class="unk-h">Domande aperte</h4>{ol(al, "altra")}' if al else "")
                    + (f'<div class="unk-fonti"><h4 class="unk-h">Le fonti non concordano</h4>{ol(fo)}</div>' if fo else "") + "</div></details>")
    if parole:
        dopo.append(parole)
    apri_doc = lambda u, c=None: ((f' · <a href="{html.escape(c)}" target="_blank" rel="noopener">leggi</a>' if c else "")
                                  + (f' · <a href="{html.escape(u)}" target="_blank" rel="noopener">{"originale" if c else "apri il documento"}</a>' if u else ""))
    dopo.append(f'<details class="acc" id="fonti"><summary><span>Fonti<small>{len(fondi["fonti"])} documenti ufficiali</small></span></summary><div class="body"><ol class="fonti">'
                + "".join(f'<li id="fondi-f{x["n"]}"><span>[{x["n"]}]</span><span>{x["html"]}{apri_doc(x["url"], x.get("copia"))}</span></li>' for x in fondi["fonti"])
                + "</ol></div></details>")
    corpo = ('<header class="sd-head"><h1>I soldi della bonifica</h1>'
             '<p class="lead">Quanti soldi ci sono per la bonifica delle aree dell\'Ilva, quanti ne sono stati spesi e da dove vengono. '
             'Solo cifre di documenti ufficiali; le somme e le percentuali fatte da noi sono scritte "calcolo nostro".</p>'
             f'<p class="note">{html.escape(fondi["controllo"])}</p>'
             '<p class="due-i">Per la bonifica ci sono <b>due tipi di soldi</b>, in conti separati: sul sito li teniamo divisi e non li sommiamo mai.</p></header>'
             # come la home (deciso il 31/10/2026): i quattro numeri del riquadro "Soldi", ognuno si apre sul suo dettaglio;
             # poi che differenza c'è fra i due tipi di soldi e, chiusi, i fondi uno per uno, cosa non sappiamo, parole e fonti
             + '<div class="nb-due">'
             + sezione("riva", "nb-pd", "I soldi dei Riva", "Patrimonio Destinato di Ilva: cifre di Ilva e dei suoi commissari", caselle["riva"], riva_p)
             + sezione("pubblici", "nb-pub", "I fondi pubblici", "Stato, Regione Puglia e Unione europea", caselle["pub"], pub_p)
             + '</div>' + diff
             + f'<div class="accs sd-fine">{"".join(dopo)}</div>')
    tpl = (ROOT / "sito" / "report.html").read_text(encoding="utf-8")
    testa = tpl.split("<main")[0]   # stessa testata dei report (meta, caratteri, menu), con titolo e descrizione della pagina
    desc = "I soldi per la bonifica delle aree dell'Ilva: quanti ce ne sono, quanti ne sono stati spesi e da dove vengono, solo con documenti ufficiali."
    testa = re.sub(r'<!-- questa pagina rimanda.*?-->\n<meta name="robots"[^>]*>\n', "", testa)
    testa = testa.replace("<title>Report · Bonifiche Ilva</title>", f'<title>I soldi della bonifica · Bonifiche Ilva</title>\n<link rel="canonical" href="{SITO}soldi.html">')
    testa = testa.replace('content="Report · Bonifiche Ilva"', 'content="I soldi della bonifica · Bonifiche Ilva"').replace(f"{SITO}report.html", f"{SITO}soldi.html")
    testa = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*', lambda m: m.group(1) + desc, testa)
    testa = testa.replace('<a href="soldi.html">', '<a href="soldi.html" aria-current="page">')
    piede = re.sub(r"\s*<p>Mappa:.*?</p>", "", tpl.split("</main>")[1].split("<script")[0])   # qui non c'è la mappa
    contatto = re.search(r'^const CONTATTO = "([^"]*)";', js, re.M).group(1)
    js = ("<script>\n/* Apre il fondo (#f-...) o la fonte (#fondi-f3, #fondi-f3-6) indicati dal link e li evidenzia per un attimo. */\n"
          f'document.querySelectorAll(".contatto").forEach(a => {{ const u = "{contatto}"; if (u) a.href = u; else a.hidden = true; }});\n'
          "// i quattro numeri in cima: \"Dettagli\" apre il dettaglio in una finestra sopra la pagina; si chiude con la ×, toccando fuori o con Esc.\n"
          "// Senza JavaScript i dettagli restano aperti sotto le caselle\n"
          "const finestre = [...document.querySelectorAll(\".nb-d\")]; finestre.forEach(d => d.close());\n"
          "const apriFin = d => { if (!d.open) { d.showModal(); d.scrollTop = 0; } };\n"
          "document.addEventListener(\"click\", e => {\n"
          "  const b = e.target.closest(\".nb\"); if (b) return apriFin(document.getElementById(b.getAttribute(\"aria-controls\")));\n"
          "  if (e.target.closest(\".nb-x\") || finestre.includes(e.target)) e.target.closest(\"dialog\").close(); });\n"
          "// apre tutto quello che contiene el (i riquadri a fisarmonica e la finestra di un numero) e chiude le finestre in cui non è\n"
          "function mostra(el){\n"
          "  finestre.forEach(d => { if (d.open && !d.contains(el)) d.close(); });\n"
          "  for (let x = el; x; x = x.parentElement) { if (x.tagName === \"DETAILS\") x.open = true; if (x.tagName === \"DIALOG\") apriFin(x); } }\n"
          "function apri(){\n"
          "  const h = decodeURIComponent(location.hash.slice(1)), m = h.match(/^fondi-f(\\d+)(?:-(\\d+))?$/);\n"
          "  const els = m ? Array.from({length: +(m[2] || m[1]) - +m[1] + 1}, (_, k) => document.getElementById(\"fondi-f\" + (+m[1] + k))).filter(Boolean)\n"
          "    : [document.getElementById(h)].filter(x => x && (x.tagName === \"DETAILS\" || x.tagName === \"DIALOG\" || x.closest(\"dialog\")));\n"
          "  if (!els.length) return;\n"
          "  els.forEach(mostra);\n"
          "  els[0].scrollIntoView({block: m ? \"center\" : \"start\"});\n"
          "  els.forEach(el => { el.classList.add(\"flash\"); setTimeout(() => el.classList.remove(\"flash\"), 1800); });\n"
          "}\n"
          "addEventListener(\"hashchange\", apri); apri();\n"
          "// la stessa nota toccata due volte non cambia l'hash: si riapre a mano\n"
          "document.addEventListener(\"click\", e => { const a = e.target.closest('a[href^=\"#\"]'); if (a && a.getAttribute(\"href\") === location.hash) apri(); });\n"
          "// la \"i\" accanto ai totali: cosa vogliono dire le cifre\n"
          "document.addEventListener(\"click\", e => { const b = e.target.closest(\".info-i\"); if (!b) return;\n"
          "  const open = b.getAttribute(\"aria-expanded\") !== \"true\"; b.setAttribute(\"aria-expanded\", open); document.getElementById(b.getAttribute(\"aria-controls\")).hidden = !open; });\n"
          + """// le parole: al tocco la spiegazione, presa dal riquadro "Le parole", in una finestrella sotto la parola
const pop = document.createElement("div"); pop.className = "gl-pop"; pop.setAttribute("role", "dialog"); pop.hidden = true; document.body.append(pop);
document.addEventListener("click", e => {
  const a = e.target.closest("a.parola");
  if (!a) { if (!e.target.closest(".gl-pop")) pop.hidden = true; return; }
  const d = document.getElementById(a.getAttribute("href").slice(1)); if (!d) return;
  e.preventDefault();
  pop.innerHTML = `<p><b>${d.querySelector("dt").textContent}</b>: ${d.querySelector("dd").innerHTML}</p><a href="#parole">Tutte le parole →</a>`;
  // dentro una finestra la spiegazione va nella finestra, altrimenti resterebbe sotto
  const fin = a.closest("dialog"), host = fin || document.body; if (pop.parentElement !== host) host.append(pop);
  pop.hidden = false;
  const r = a.getBoundingClientRect(), w = Math.min(340, innerWidth - 32), o = fin ? fin.getBoundingClientRect() : {left: -scrollX, top: -scrollY};
  pop.style.width = w + "px"; pop.style.left = (Math.min(Math.max(r.left, 16), innerWidth - w - 16) - o.left) + "px"; pop.style.top = (r.bottom - o.top + (fin ? fin.scrollTop : 0) + 8) + "px";
});
addEventListener("keydown", e => { if (e.key === "Escape") pop.hidden = true; });
addEventListener("hashchange", () => pop.hidden = true);
// le tabelle lunghe: sul telefono le prime 6 righe (e il totale), la freccia sotto mostra tutte e di nuovo meno;
// senza JavaScript e su schermo grande si vedono intere
if (!matchMedia("(min-width:900px)").matches) document.querySelectorAll(".fp-tab").forEach(t => {
  const altre = [...t.tBodies[0].rows].filter((r, i) => i >= 6 && !r.classList.contains("tot"));
  if (altre.length < 3) return;
  const b = document.createElement("button"); b.type = "button"; b.className = "tab-piu";
  const chiudi = c => { altre.forEach(r => r.hidden = c); b.setAttribute("aria-expanded", !c); b.setAttribute("aria-label", c ? `Mostra le altre ${altre.length} righe` : "Mostra meno righe"); };
  chiudi(true); t.after(b);
  b.addEventListener("click", () => chiudi(b.getAttribute("aria-expanded") === "true"));
});
</script>
""")
    pg = ("<!doctype html>\n<!-- Scritta da sito/costruisci.py leggendo fondi.md e le schede: non modificare a mano. -->\n" + testa.replace("<!doctype html>\n", "", 1)
          + f'<main class="rp sd">\n  <div class="wrap">{corpo}</div>\n</main>' + piede + js)
    (ROOT / "sito" / "soldi.html").write_text(pg, encoding="utf-8")
    # le cifre per il riquadro "Soldi" della home (deciso il 27/10/2026): le stesse caselle in cima alla pagina dei soldi, già
    # scritte, così home e pagina dicono sempre la stessa cosa
    return caselle


# ---------- schede ----------
def leggi_scheda(path):
    txt = path.read_text(encoding="utf-8")
    lines = txt.splitlines()
    if "approvata" not in lines[1]:
        return None
    m = re.match(r"#\s+(.+?)\s+[–-]\s+(.+)", lines[0])
    codes = re.findall(r"[ABCD]\d+", m.group(1))
    title = m.group(2).strip()
    stato = lines[1].strip("* ")
    upd = re.search(r"aggiornata all?'?([^*·]+)", stato).group(1).strip()
    warn = None
    if "·" in lines[1]:
        warn = re.sub(r"^[*\s]*|[*\s]*$", "", lines[1].split("·", 1)[1]).replace("⚠", "").strip()
    # sezioni ##
    secs, cur = [], None
    for ln in lines[2:]:
        if ln.startswith("## "):
            cur = [ln[3:].strip(), []]; secs.append(cur)
        elif cur:
            cur[1].append(ln)
    out = {"id": path.stem, "codes": codes, "code": codes[0], "title": title, "updated": upd, "warnNote": warn,
           "sections": [], "nonsappiamo": [], "divieti": [], "soldi": [], "soldiFrase": "", "confronto": None, "stranezze": [], "fonti": [], "date": [], "verdict": "", "punto": [], "fatto": "", "chi": [], "posto": "", "perche": ""}
    for t, body in secs:
        tl = t.lower()
        if tl.startswith("cosa è stato fatto"):
            k = next((j for j, b in enumerate(body) if b.strip()), None)
            vm = k is not None and re.match(r"\*\*(.+?)\*\*\s*((?:\[\d+\])*)\s*(.*)", body[k].strip())
            if vm:
                out["verdict"] = vm.group(1).strip()
                body = body[:k] + ([vm.group(3)] if vm.group(3) else []) + body[k + 1:]
        if tl.startswith("fonti"):
            out["fonti"] = leggi_fonti(body)
            continue
        if tl.startswith("a che punto"):   # tre blocchi ### (finora, cosa manca, adesso) con le loro fonti
            cur = None
            for ln in body:
                if ln.startswith("### "):
                    cur = [ln[4:].strip(), []]; out["punto"].append(cur)
                elif cur:
                    cur[1].append(ln)
            out["punto"] = [{"title": t2, "html": section_html(b2)} for t2, b2 in out["punto"]]
            continue
        if tl.startswith("che posto è"):
            out["posto"] = section_html(body); continue
        if tl.startswith("perché è inquinata"):
            out["perche"] = section_html(body); continue
        if tl.startswith("divieti e avvisi"):   # solo atti ufficiali, ognuno con il suo stato (vedi LEGGIMI.md)
            for kind, val in blocks(body):
                if kind == "ul":
                    out["divieti"] += [domanda(it, path.name, "Divieti e avvisi") for it in val]
            continue
        if tl.startswith("cosa non sappiamo"):
            for kind, val in blocks(body):
                if kind == "ol":
                    for it in val:
                        out["nonsappiamo"].append(domanda(it, path.name))
                if kind == "h":
                    break
            continue
        if ESCLUSE.match(t):
            continue
        if tl.startswith("soldi"):   # la frase in grassetto e il blocco con le etichette vanno nel riquadro "Soldi"; il resto è il racconto
            k = next((j for j, b in enumerate(body) if b.strip()), None)
            if k is not None and body[k].startswith("**"):
                fm = re.match(r"\*\*(.+?)\*\*\s*((?:\[\d+\])+)\s*$", body[k].strip())
                if not fm:
                    sys.exit(f"{path.name}: in \"Soldi\" la frase in grassetto deve finire con la sua fonte: {body[k][:60]}")
                if FILTRO.search(fm.group(1)):
                    sys.exit(f"{path.name}: in \"Soldi\" la frase va sul sito e non può dire \"non verificato\" o citare giornali")
                out["soldiFrase"] = fm.group(1).strip() + fm.group(2)
                body = body[:k] + body[k + 1:]
            blocco = [ln for ln in body if re.match(r"- \[[^\]]+\](?!\()", ln)]   # non i link [testo](url)
            conf = [ln for ln in blocco if ln.startswith("- [confronto")]
            strane = [ln for ln in blocco if ln.startswith("- [stranezza")]
            out["stranezze"] = [stranezza(ln[2:].strip(), path.name) for ln in strane]
            out["soldi"] = [riga_soldi(ln[2:].strip(), path.name) for ln in blocco if ln not in conf and ln not in strane]
            out["confronto"] = confronto(conf, out["soldi"], path.name)
            body = [ln for ln in body if ln not in blocco]
        if tl.startswith("date principali"):
            for kind, val in blocks(body):
                if kind == "table":
                    for r in val[1:]:
                        if len(r) >= 2 and not FILTRO.search(" ".join(r)):
                            dn = data_num(r[0])
                            if dn:
                                quando = re.sub(r"\*\*", "", r[0])
                                out["date"].append({"t": dn, "quando": quando, "cosa": inline(re.sub(r"\*\*", "", r[1])),
                                                    "fonte": r[2] if len(r) > 2 else "", "plan": dn > OGGI.year + (OGGI.month - 1) / 12 + OGGI.day / 372})
        if tl.startswith("chi se ne occupa"):
            for kind, val in blocks(body):
                if kind in ("ul", "ol"):
                    for it in val:   # i nomi in grassetto nella prima riga di ogni punto, prima delle note [n]
                        for b in re.findall(r"\*\*(.+?)\*\*", it[0].split("[")[0]):
                            nome = b.strip(" :")
                            if nome[:1].isupper() and nome.lower() != "attenzione" and not FILTRO.search(nome) and nome not in out["chi"]:
                                out["chi"].append(nome)
        h = section_html(body)
        if not h and tl.startswith("soldi") and not out["soldi"]:
            h = "<p>Nessuna cifra verificata: i costi non si trovano nei documenti ufficiali.</p>"
        if tl.startswith("cosa è stato fatto"):
            out["fatto"] = h; continue
        if h:
            out["sections"].append({"title": t, "html": h})
    if len(out["punto"]) != 3:   # ogni scheda racconta a che punto è in tre blocchi (vedi LEGGIMI.md)
        sys.exit(f"{path.name}: manca \"## A che punto è\" con i blocchi ### Finora, ### Cosa manca, ### Adesso")
    numeri = {f["n"] for f in out["fonti"]}
    for src in [r["src"] for r in out["soldi"] + out["stranezze"]] + re.findall(r"\[\d+\]", out["soldiFrase"]) + [(out["confronto"] or {}).get("src", "")]:   # cifre, frase e stranezze rimandano a una fonte della scheda
        for n in map(int, re.findall(r"\d+", src)):
            if n not in numeri:
                sys.exit(f"{path.name}: in \"Soldi\" la fonte [{n}] non è nell'elenco delle fonti")
    if out["soldi"] and not out["soldiFrase"]:
        print(f"Avviso: {path.name} ha le cifre dei soldi ma non la frase in grassetto all'inizio di \"Soldi\"")
    out["coord"] = coordinate(txt)
    per_cod = coordinate_per_codice(txt)
    out["coords"] = {k: v for k, v in per_cod.items() if k != "*"} or None
    out["immagine"] = immagine(lines)
    return out


# ---------- una pagina per report, sitemap e robots ----------
def iso_data(upd):   # "8 ottobre 2026" → 2026-10-08
    g, m, y = upd.split()
    return f"{y}-{MESI[m.lower()]:02d}-{int(g):02d}"


def testo_statico(s):
    """Il testo del report scritto nella pagina, per chi la legge senza JavaScript (motori di ricerca, anteprime,
    assistenti): gli stessi pezzi che vanno in dati.js, già filtrati, in ordine di lettura. Con JavaScript la pagina
    lo nasconde e report.html lo sostituisce con il report vero."""
    e = lambda v: html.escape(v, quote=False)
    h = [f'<h1>{e(s["code"])} {e(s["title"])}</h1>']
    if s["verdict"]:
        h.append(f'<p><strong>{inline(s["verdict"])}</strong></p>')
    h.append(f'<p>Aggiornato al {e(s["updated"])}.</p>')
    if s["posto"]:
        h.append("<h2>Che posto è</h2>" + s["posto"])
    if s["perche"]:
        h.append("<h2>Perché è inquinata</h2>" + s["perche"])
    h.append("<h2>A che punto è</h2>" + "".join(f'<h3>{e(b["title"])}</h3>{b["html"]}' for b in s["punto"]))
    if s["divieti"]:
        h.append("<h2>Divieti e avvisi</h2><ul>" + "".join(f'<li><strong>{d["q"]}</strong> ({e(d["t"])}){d["h"]}</li>' for d in s["divieti"]) + "</ul>")
    if s["fatto"]:
        h.append("<h2>Cosa è stato fatto</h2>" + s["fatto"])
    if s["soldiFrase"]:
        h.append(f'<h2>Soldi, in breve</h2><p><strong>{inline(s["soldiFrase"])}</strong></p>')
    for sec in s["sections"]:
        if sec["title"].lower().startswith("date principali"):
            continue   # le date sono qui sotto, già filtrate
        h.append(f'<h2>{e(sec["title"])}</h2>{sec["html"]}')
    if s["date"]:
        h.append("<h2>Date principali</h2><ul>" + "".join(f'<li>{e(d["quando"])}: {d["cosa"]} {e(d["fonte"])}</li>' for d in s["date"]) + "</ul>")
    if s["nonsappiamo"]:
        h.append("<h2>Cosa non sappiamo</h2><ul>" + "".join(f'<li><strong>{d["q"]}</strong>{d["h"]}</li>' for d in s["nonsappiamo"]) + "</ul>")
    if s["fonti"]:
        h.append("<h2>Fonti</h2><ol>" + "".join(f'<li value="{f["n"]}">{f["html"]}</li>' for f in s["fonti"]) + "</ol>")
    return '<article class="statico prose">' + "\n".join(h) + "</article>"


def scrivi_pagine(schede):
    """sito/r/<id>.html per ogni scheda: lo stesso codice di report.html, con <title>, description e og: dell'area
    scritti nella pagina (per le anteprime su WhatsApp e per Google) e i percorsi relativi spostati di una cartella."""
    sito = ROOT / "sito"
    tpl = (sito / "report.html").read_text(encoding="utf-8")
    js = (sito / "comune.js").read_text(encoding="utf-8")
    short = json.loads(re.search(r"^const SHORT = (\{.*\});$", js, re.M).group(1))   # gli stessi nomi brevi del sito
    tpl = re.sub(r'<!-- questa pagina rimanda.*?-->\n<meta name="robots"[^>]*>\n', "", tpl)
    tpl = re.sub(r'((?:href|src)=")(?!https?:|#|/|data:|mailto:|\$)', r"\1../", tpl)   # non i link scritti dal codice (${…})
    a = lambda v: html.escape(v, quote=False).replace('"', "&quot;")   # valori tra virgolette doppie
    cartella = sito / "r"
    cartella.mkdir(exist_ok=True)
    for vecchia in cartella.glob("*.html"):   # report tolti o rinominati
        if vecchia.stem not in {s["id"] for s in schede}:
            vecchia.unlink()
    for s in schede:
        nome = short.get(s["id"]) or re.split(r" \(|:", s["title"])[0]
        titolo = a(f'{s["code"]} {nome} · Bonifiche Ilva')
        desc = a(s["verdict"] or s["title"])
        url = f'{SITO}r/{s["id"]}.html'
        # dati per i motori di ricerca (schema.org): di cosa parla la pagina, chi la cura e quando è stata aggiornata
        ld = json.dumps({"@context": "https://schema.org", "@type": "Article", "headline": f'{s["code"]} {nome}', "description": s["verdict"] or s["title"],
                         "inLanguage": "it", "dateModified": iso_data(s["updated"]), "mainEntityOfPage": url, "image": SITO + "anteprima.jpg",
                         "author": {"@type": "Organization", "name": "Postilva", "url": "https://www.postilva.it/"},
                         "publisher": {"@type": "Organization", "name": "Bonifiche Ilva", "url": SITO}}, ensure_ascii=False).replace("</", "<\\/")
        # con JavaScript il testo scritto nella pagina resta nascosto finché report.html non lo sostituisce (niente sfarfallio)
        testa = (f'<title>{titolo}</title>\n<link rel="canonical" href="{url}">\n<script type="application/ld+json">{ld}</script>\n'
                 '<script>document.documentElement.className = "js";</script>\n<style>.js .statico { display: none; }</style>')
        cambi = [("<title>Report · Bonifiche Ilva</title>", testa),
                 ('<meta property="og:type" content="website">', '<meta property="og:type" content="article">'),
                 ('<meta property="og:title" content="Report · Bonifiche Ilva">', f'<meta property="og:title" content="{titolo}">'),
                 (f'<meta property="og:url" content="{SITO}report.html">', f'<meta property="og:url" content="{url}">'),
                 ('<div class="wrap" id="rp">', f'<div class="wrap" id="rp" data-scheda="{a(s["id"])}">')]
        pg = tpl.replace("<!doctype html>\n", "<!doctype html>\n<!-- Scritta da sito/costruisci.py a partire da report.html: non modificare a mano. -->\n", 1)
        for vecchio, nuovo in cambi:
            if pg.count(vecchio) != 1:
                sys.exit(f"report.html è cambiata: non trovo {vecchio!r}")
            pg = pg.replace(vecchio, nuovo)
        pg = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*', lambda m: m.group(1) + desc, pg)
        vuoto = f'data-scheda="{a(s["id"])}"></div>'
        if pg.count(vuoto) != 1:
            sys.exit(f"report.html è cambiata: non trovo {vuoto!r}")
        pg = pg.replace(vuoto, vuoto[:-6] + "\n" + testo_statico(s) + "\n</div>")
        (cartella / f'{s["id"]}.html').write_text(pg, encoding="utf-8")

    iso = iso_data
    urls = [(SITO, OGGI.isoformat()), (SITO + "mappa.html", OGGI.isoformat()), (SITO + "soldi.html", OGGI.isoformat())] + [(f'{SITO}r/{s["id"]}.html', iso(s["updated"])) for s in schede]
    urls += [(f'{SITO}s/{s["id"]}.html', iso(s["updated"])) for s in schede if (ROOT / "per-tutti" / f'{s["id"]}.md').exists()]
    (sito / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls) + "</urlset>\n", encoding="utf-8")
    (sito / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITO}sitemap.xml\n", encoding="utf-8")


def main():
    elenco, gruppi_a, gruppi_b = leggi_elenco()
    # solo interventi/*.md: le schede in interventi/fuori-perimetro/ non vanno sul sito
    schede = [s for s in (leggi_scheda(p) for p in sorted((ROOT / "interventi").glob("*.md"))) if s]
    # le richieste di accesso agli atti: in ogni scheda quelle sui suoi codici, dalla più vecchia; in home il totale
    richieste, esiti_al = leggi_richieste(elenco)
    for s in schede:
        rr = [r for r in richieste if set(r["aree"]) & set(s["codes"])]
        s["richieste"] = [{k: r[k] for k in ("n", "a", "cosa", "inviata", "entro", "e", "es", "et")} for r in sorted(rr, key=lambda r: (r["t"], int(r["n"])))]
    enti = {re.sub(r"^(al|alla|ad|allo|all')\s*", "", r["a"]) for r in richieste}
    # in home: quante richieste hanno già una risposta (per i numeri con più righe basta una riga con risposta)
    risposte = {r["n"] for r in richieste if r["es"] in ("risposta arrivata", "risposta parziale", "respinta")}
    immagini = leggi_immagini()
    contesto = leggi_contesto()
    usate = contesto["storia"]["img"] + contesto["inquina"]["img"] + contesto["fabbrica"]["img"] + [s["immagine"] for s in schede if s["immagine"]]
    for f in usate:   # ogni foto usata deve essere nel registro (autore e licenza) e in sito/img/
        if f not in immagini or not (ROOT / "sito" / "img" / f).exists():
            sys.exit(f"Immagine {f}: manca in immagini.md o in sito/img/")
    # da dove vengono i soldi: in ogni scheda i fondi che la pagano (per i link del riquadro "Soldi"), poi la pagina soldi.html
    fondi = leggi_fondi(schede)
    for s in schede:
        s["fondi"] = [{"id": f["id"], "nome": f["nome"] if "revocat" in f["nome"] else f["nome"].split(" (")[0]} for _, ff in fondi["gruppi"] for f in ff if s["id"] in f["report"]]
    short = json.loads(re.search(r"^const SHORT = (\{.*\});$", (ROOT / "sito" / "comune.js").read_text(encoding="utf-8"), re.M).group(1))
    gruppo_di = {c: g for g, gg in (("A", gruppi_a), ("B", gruppi_b)) for _, cc in gg for c in cc}
    soldi_home = scrivi_soldi(fondi, schede, gruppo_di, short)
    for s in schede:   # ha la scheda per tutti (per-tutti/<id>.md → sito/s/<id>.html)?
        s["perTutti"] = (ROOT / "per-tutti" / f'{s["id"]}.md').exists()
    data = {"elenco": elenco, "gruppiA": gruppi_a, "gruppiB": gruppi_b, "schede": schede, "contesto": contesto, "soldi": soldi_home,
            "immagini": immagini, "richieste": {"n": len({r["n"] for r in richieste}), "enti": len(enti), "risposte": len(risposte), "al": esiti_al},
            "generato": OGGI.isoformat()}
    js = ("/* Generato da sito/costruisci.py leggendo elenco.md e le schede approvate: non modificare a mano. */\n"
          "const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
    (ROOT / "sito" / "dati.js").write_text(js, encoding="utf-8")
    scrivi_pagine(schede)
    # le schede per tutti (sito/s/), dai testi in per-tutti/: la pagina semplice di ogni area, il report tecnico resta in r/
    import per_tutti
    n_pt = len(per_tutti.scrivi_schede())
    print(f"{n_pt} schede per tutti in sito/s/.")
    print(f"{len(schede)} schede approvate, {len(elenco)} righe dell'elenco, "
          f"{sum(1 for x in schede if x['coord'])} con coordinate, {sum(len(x['date']) for x in schede)} date, "
          f"{len(schede)} pagine in sito/r/.")


if __name__ == "__main__":
    main()
