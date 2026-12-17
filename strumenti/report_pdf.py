"""Report PDF di ogni area: sito/s/report/<scheda>.pdf, per chi studia.

Unisce la scheda tecnica (interventi/<scheda>.md), la scheda per tutti (per-tutti/<scheda>.md),
lo stato dei passi (STEPS in sito/comune.js) e le richieste (richieste.md).
Scrive le pagine HTML in una cartella temporanea e le stampa in PDF con Chromium (Playwright, strumenti/stampa_pdf.js).

Uso:  python3 strumenti/report_pdf.py            tutte le aree
      python3 strumenti/report_pdf.py land-a     una sola
Serve: pip install markdown; Node con Playwright e Chromium.
"""
import re, sys, html, json, os, glob, subprocess, tempfile
from pathlib import Path
import markdown

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sito"))
import per_tutti as PT   # stesse letture della scheda per tutti (passi, richieste, testi)

CSS = (ROOT / "strumenti" / "report.css").read_text(encoding="utf-8")
SITO = "https://bonifiche.postilva.it/"

# ---------- testo ----------
def sezioni(t):
    out, cur = {}, None
    for line in t.split("\n"):
        m = re.match(r"^## (.+)$", line)
        if m:
            cur = m.group(1).strip(); out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}

def note(h):
    return re.sub(r"((?:\[\d+\])+)", lambda m: "<sup>" + m.group(1) + "</sup>", h)

def md(t):
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"^(\s*[-*]|\s*\d+\.) \[([^\]\d][^\]]*)\] ", r"\1 **[\2]** ", t, flags=re.M)   # etichette tipo [costo], [blocca]
    return note(markdown.markdown(t, extensions=["tables", "sane_lists"]))

def refs(t):
    return [int(n) for n in re.findall(r"\[(\d+)\]", t)]

# ---------- «chi lo dice»: tipo di ogni fonte (classificazione automatica nostra, dichiarata nel report) ----------
ETI = {"A": ("ok", "atto ufficiale"), "E": ("en", "lo dice un ente pubblico"), "D": ("di", "lo dice chi gestisce"), "N": ("nos", "calcolo nostro"), "X": ("nx", "non si sa")}
def eti(k):
    c, t = ETI[k]
    return f'<span class="eti {c}">{t}</span>'

GESTORI = r"^(Ilva|ILVA|Acciaierie d.Italia|ArcelorMittal|AdI|Commissari Ilva|Commissari straordinari di ILVA|Direttore dei lavori per Ilva|Sviluppo Italia|INGEO|AmbienteSC|AV Sanification)"
# chi fa i lavori e ne scrive lo stato: il Commissario per la bonifica e i Comuni. I loro atti formali (decreti, ordinanze,
# determinazioni, collaudi) sono «atto ufficiale»; relazioni, comunicati, pagine web e risposte alle nostre richieste no.
ATTUATORI = r"^(Commissario|Comune)"
ATTI = r"\b(Decret[oi]|decret[oi]|Determin\w*|determin\w*|Deliberazione|Delibera|delibera|Sentenza|sentenza|Ordinanza|ordinanza|Verbale|verbale|Conferenza di servizi|Report di validazione|Gazzetta Ufficiale|Certificato di (?:ultimazione|collaudo)|Avvio di procedimento)\b"
RISPOSTE = r"Istanze di accesso|[Rr]ichieste di accesso|risposta alla (?:nostra )?richiesta|[Rr]iscontro|Trasmissione documentazione"
ENTI = r"^(D\.\s?Lgs|Decreto legislativo|D\.\s?L\.|D\.P\.R|Legge|L\. n|Codice|Agenzia delle Entrate|ARPA|ISPRA|MASE|MATTM|MiTE|Ministero|Ministro|Regione|Provincia|Parlamento|Senato|Camera|Commissione parlamentare|Corte|TAR|Consiglio di Stato|Tribunale|Istituto Superiore|ISS|Prefettura|OpenCoesione|OpenCUP|ANAC|AgID|Ragioneria|CIPE|Presidenza del Consiglio|ASL|Gazzetta|INAIL|Commissione europea|Unione europea|Albo nazionale)"
# enti pubblici che non gestiscono i lavori, quando non firmano un atto né un controllo: comunicati, notizie, pagine web, proposte
COMUNICATI = r"[Cc]omunicat[oi]\b|\bnotizia\b|pagina (?:ufficiale|web|\*)|scheda sul sito|sito web|[Rr]iflessioni e proposte"
def tipo_fonte(testo, tutte=None):
    t = testo.strip().lstrip("*")
    st = re.match(r"Stess[oa] (?:documento|risposta) del \[(\d+)\]", t)
    if st and tutte and st.group(1) in tutte:            # «Stesso documento del [2]»: vale l'etichetta del [2]
        return tipo_fonte(tutte[st.group(1)], tutte)
    if re.match(GESTORI, t): return "D"
    senza = re.sub(r"\([^()]*\)", "", t)[:260]          # ciò che è tra parentesi non dice che tipo di documento è
    if re.match(ATTUATORI, t):
        return "A" if re.search(ATTI, senza) and not re.search(RISPOSTE, t) else "D"
    if re.match(r"(D\.\s?Lgs|Decreto legislativo|D\.\s?L\.|D\.P\.R|Legge|L\. n)", t): return "A"   # le leggi
    if re.match(ENTI, t, re.I) and re.search(COMUNICATI, t[:300]): return "E"
    if re.search(ATTI, senza): return "A"
    if re.match(ENTI, t, re.I): return "A"
    return "D"

def tipo_di(nums, tipi):
    return "A" if any(tipi.get(n) == "A" for n in nums) else ("D" if nums else "X")

def etichette(nums, tipi):
    """Tutte le etichette delle fonti di una frase: se c'è un atto e anche una dichiarazione del gestore, si vedono tutte e due."""
    k = list(dict.fromkeys(tipi.get(n, "D") for n in nums)) or ["X"]
    return " ".join(eti(x) for x in sorted(k, key="AEDNX".index))

# ---------- pezzi ----------
STATI = {"done": ("ok", "Fatto"), "part": ("half", "A metà"), "todo": ("no", "Non fatto"), "no": ("no", "Non previsto"), "na": ("no", "Non si sa")}
NOMI_PASSI = ["Analisi (caratterizzazione)", "Analisi di rischio", "Messa in sicurezza", "Bonifica", "Certificazione"]

def sec(n, tit, corpo, cls=""):
    return f'<section class="sez {cls}"><h2><span>{n}</span>{tit}</h2>{corpo}</section>' if corpo.strip() else ""

def per_tutti_grezzo(slug):
    """Le righe della scheda per tutti con le fonti [n] (per_tutti.leggi le toglie)."""
    s = (ROOT / "per-tutti" / f"{slug}.md").read_text(encoding="utf-8")
    def sez(n):
        m = re.search(r"^## " + n + r"\s*\n(.*?)(?=^## |\Z)", s, re.M | re.S); return m.group(1).strip() if m else ""
    dom = []
    for ln in sez("Quattro domande").splitlines():
        m = re.match(r"- \*\*(.+?)\*\*\s*\[([^\]]+)\]\s*(.+)$", ln)
        if m:
            q, tag, rest = m.groups(); p = rest.split(" · ", 1)
            dom.append((q, p[0].replace("**", "").rstrip().rstrip(","), p[1] if len(p) > 1 else ""))
    storia = []
    for ln in sez("Come siamo arrivati qui").splitlines():
        m = re.match(r"- (.+?) · (.+)$", ln)
        if m: storia.append((m.group(1), m.group(2).replace("[fermo]", "").strip(), "[fermo]" in m.group(2)))
    return dom, storia

def report(slug):
    d = PT.leggi(str(ROOT / "per-tutti" / f"{slug}.md"))
    tec = (ROOT / "interventi" / f"{slug}.md").read_text(encoding="utf-8")
    S = sezioni(tec)
    titolo = re.search(r"^# (.+)$", tec, re.M).group(1).strip()
    dom, storia = per_tutti_grezzo(slug)

    # fonti e tipo
    fonti_txt = S.get("Fonti", "")
    fonti = re.findall(r"^\[(\d+)\]\s*(.+?)(?=^\[\d+\]|\Z)", fonti_txt, re.M | re.S)
    tutte = dict(fonti)
    tipi = {int(n): tipo_fonte(t, tutte) for n, t in fonti}
    FON = PT.fonti_tecniche(slug)   # testo e link come sul sito: originale e nostra copia
    def li_fonte(n, t):
        f = FON.get(int(n))
        testo = f["html"] if f else note(md(" ".join(t.split()))[3:-4])
        ln = []
        if f and f["url"]: ln.append(f'<a href="{html.escape(f["url"])}">documento originale</a>')
        if f and f["copia"]: ln.append(f'<a href="{html.escape(f["copia"])}">la nostra copia</a>')
        lk = f' <span class="fl">{" · ".join(ln)}</span>' if ln else ""
        return f'<li id="fonte-{n}"><b>[{n}]</b> {eti(tipi[int(n)])} {testo}{lk}</li>'
    fonti_html = '<ol class="fonti">' + "".join(li_fonte(n, t) for n, t in fonti) + "</ol>"

    # copertina
    st = PT.STEPS.get(slug)
    passi_cop = ""
    if st:
        corti = ["Analisi", "Rischio", "Sicurezza", "Bonifica", "Certificato"]
        passi_cop = '<div class="steps">' + "".join(f'<span class="{STATI[k][0]}"><i></i>{c}</span>' for (k, _), c in zip(st, corti)) + "</div>"
    g = [x.strip() for x in PT.pulisci(d["numero"]).split(" · ")]
    g = [x for x in g if not x.startswith("conta dal")] + ["", "", ""]
    tiles = "".join(f'<div><h3>{html.escape(h)}</h3><p>{a}</p>{f"<p class=q>{b}</p>" if b else ""}</div>' for h, a, b in d["riquadri"][:4])
    agg = d["agg"]
    cover = (f'<section class="cover"><div class="brand">BONIFICHE <span>ILVA</span> · un progetto di Postilva, tavolo Bonifiche</div>'
             f'<p class="kick">Report tecnico · scheda {" ".join(d["codici"])}</p><h1>{html.escape(d["nome"])}</h1>'
             f'<p class="agg">{html.escape(titolo)}</p><p class="agg">Versione {html.escape(PT.al(agg))} · {SITO}s/{slug}.html</p>'
             + (f'<div class="ferm"><b>{html.escape(g[0])}</b><span>{html.escape(g[1])}<br><small>{html.escape(g[2])}</small></span></div>' if g[0] else "")
             + f'<p class="verd">{html.escape(d["anteprima"])}</p>' + passi_cop + (f'<div class="grid">{tiles}</div>' if tiles else ""))

    # 1. le cose da sapere: le quattro domande della scheda per tutti, con chi lo dice
    cose = '<ol class="c5">' + "".join(
        f'<li><b>{html.escape(q)} {html.escape(PT.pulisci(a))}</b> {html.escape(PT.pulisci(t))} <span class="chi">{etichette(refs(a + t), tipi)}'
        + (f'<sup>{"".join(f"[{n}]" for n in dict.fromkeys(refs(a + t)))}</sup>' if refs(a + t) else "") + "</span></li>"
        for q, a, t in dom) + "</ol>"
    legenda = ('<div class="leg"><b>Chi lo dice.</b> ' + eti("A") + " un decreto, una delibera, un atto protocollato o un ente di controllo (ARPA, ISPRA, Regione, Ministero) · "
               + eti("E") + " un ente pubblico che non gestisce i lavori, in un comunicato, una pagina web o una proposta · " + eti("D") + " lo scrive chi gestisce (il Commissario, il Comune, Ilva) senza un atto che lo confermi · " + eti("X")
               + " nessun documento lo dice. La classificazione delle fonti è nostra (automatica, ricontrollata a mano): è nell'appendice A, accanto a ogni fonte.</div>")

    # 3. la linea del tempo
    rail = '<div class="rail">' + "".join(
        f'<div class="ry {"stop" if stop else ""}"><span class="y">{html.escape(a)}</span><i></i><span class="tx">{html.escape(PT.pulisci(t))}'
        + (f'<sup>{"".join(f"[{n}]" for n in dict.fromkeys(refs(t)))}</sup> {etichette(refs(t), tipi)}' if refs(t) else "") + "</span></div>"
        for a, t, stop in storia) + "</div>"

    # 4. i passi
    if st:
        passi = '<div class="passi">' + "".join(
            f'<div class="ps {STATI[k][0]}"><i></i><div><b>{n}</b> <span class="esito">{STATI[k][1]}</span><p>{html.escape(why)}</p></div></div>'
            for n, (k, why) in zip(NOMI_PASSI, st)) + "</div>"
    else:
        passi = f'<div class="call">{html.escape(PT.pulisci(d["passi"]).split(" · ")[-1])}</div>'

    # 8. cosa non sappiamo
    ns = S.get("Cosa non sappiamo", "").split("### Bozza di richiesta")[0]
    items = re.findall(r"^\d+\. \[(blocca|altra|fonti)\] (.+?)(?=^\d+\. \[|^###|\Z)", ns, re.M | re.S)
    if items:
        ns_html = ""
        for gk, tit in (("blocca", "Bloccano la bonifica"), ("altra", "Altre domande aperte"), ("fonti", "Le fonti non tornano")):
            els = [t for k, t in items if k == gk]
            if els:
                ns_html += f'<h3>{tit} <span class="cnt">{len(els)}</span></h3><ol class="dom {gk}">' + "".join(f"<li>{md(t.strip())}</li>" for t in els) + "</ol>"
    else:
        ns_html = md(ns)

    # 9. richieste
    req = [r for r in PT.RQ if set(r["aree"]) & set(d["codici"])]
    tab_req = ""
    if req:
        tab_req = ("<p>Le richieste di accesso agli atti che Postilva ha mandato su quest'area. I nomi dei funzionari non sono riportati.</p>"
                   '<table class="t"><thead><tr><th>N.</th><th>A chi</th><th>Cosa abbiamo chiesto</th><th>Inviata</th><th>Esito</th></tr></thead><tbody>')
        for r in req:
            stato, _, testo = r["esito"].partition(":")
            tab_req += (f'<tr><td class="n">{r["n"]}</td><td>{html.escape(r["a"][:1].upper() + r["a"][1:])}</td><td>{html.escape(r["cosa"][:1].upper() + r["cosa"][1:])}</td>'
                        f'<td class="n">{r["il"]}</td><td><b>{html.escape(stato.strip())}.</b> {html.escape(testo.strip())}</td></tr>')
        tab_req += "</tbody></table>"
    else:
        tab_req = "<p>Su quest'area Postilva non ha ancora mandato richieste di accesso agli atti.</p>"

    # date
    righe = [r for r in S.get("Date principali", "").split("\n") if r.startswith("|") and not re.match(r"^\|\s*-", r) and not re.match(r"^\|\s*Data", r)]
    crono = "".join(f'<tr><td class="d">{html.escape(c[0])}</td><td>{note(html.escape(c[1], quote=False))}</td><td class="f">{note(c[2]) if len(c) > 2 else ""}</td></tr>'
                    for c in ([x.strip() for x in r.strip().strip("|").split("|")] for r in righe))
    crono = f'<table class="t crono"><thead><tr><th>Quando</th><th>Cosa succede</th><th>Fonte</th></tr></thead><tbody>{crono}</tbody></table>' if crono else ""

    # glossario: i passi sempre, le sostanze solo se la scheda ne parla
    gl = (ROOT / "strumenti" / "glossario.html").read_text(encoding="utf-8")
    voci = re.findall(r"(<dt>.*?</dt><dd>.*?</dd>)", gl, re.S)
    gfonti = re.findall(r"(<li>\[G\d\].*?</li>)", gl, re.S)
    chiavi = {"PCB": r"\bPCB\b|policlorobifenil", "Diossine": r"diossin", "IPA": r"\bIPA\b|benzo\(a\)pirene|idrocarburi policiclici", "Metalli": r"metall|piombo|cadmio|arsenico|nichel"}
    usate, gsel = [], []
    for i, v in enumerate(voci):
        k = next((k for k in chiavi if v.startswith(f"<dt>{k}")), None)
        if k is None:
            usate.append(v)
        elif re.search(chiavi[k], tec, re.I):
            usate.append(v); gsel += [x for x in gfonti if re.search(r"\[G%d\]" % (len(gsel) + 1), v) or False]
    gref = set(re.findall(r"\[G\d\]", "".join(usate)))
    glossario = '<dl class="gl">' + "".join(usate) + "</dl>" + ('<ol class="fonti gfonti">' + "".join(x for x in gfonti if re.search(r"\[G\d\]", x).group(0) in gref) + "</ol>" if gref else "")

    metodo = (ROOT / "strumenti" / "metodo.html").read_text(encoding="utf-8").replace(
        "</ul>", "<li><b>Chi lo dice.</b> Le etichette «atto ufficiale», «lo dice un ente pubblico», «lo dice chi gestisce» e «non si sa» seguono la classificazione delle fonti dell'appendice A: è fatta in automatico dal tipo di documento e da chi lo firma, ricontrollata a mano il 17/12/2026. Comunicati, pagine web e proposte di enti pubblici che non gestiscono i lavori (Regione, Ministeri, ARPA) sono «lo dice un ente pubblico». Gli atti formali del Commissario e dei Comuni (decreti, ordinanze, determinazioni, collaudi) sono «atto ufficiale»; le loro relazioni, i comunicati e le risposte alle nostre richieste sono «lo dice chi gestisce». Nel dubbio vale il testo della fonte.</li></ul>")

    # sezioni in più della scheda tecnica (approfondimenti)
    base = {"A che punto è", "Che posto è", "Perché è inquinata", "Fonti", "Date principali", "Cosa è stato fatto", "Cosa non sappiamo",
            "Chi se ne occupa", "Soldi", "Dove si trova e quanto è grande", "Divieti e avvisi"}
    luogo_extra = [k for k in S if k not in base and re.match(r"Cosa c'è|Perché è sotto sequestro|Misure|Chi usava", k)]
    altre = [k for k in S if k not in base and k not in luogo_extra]

    corpo = sec(1, "Le cose da sapere", cose + legenda, "cinque")
    corpo += sec(2, "Il luogo e l'inquinamento",
                 "<h3>Che posto è</h3>" + md(S.get("Che posto è", "")) + md(S.get("Dove si trova e quanto è grande", ""))
                 + "<h3>Perché è inquinata</h3>" + md(S.get("Perché è inquinata", ""))
                 + "".join(f"<h3>{html.escape(k)}</h3>" + md(S[k]) for k in luogo_extra), "pg")
    corpo += sec(3, "La storia in una pagina", '<p class="cap">I fatti principali. In arancione i momenti in cui tutto si ferma. Tutte le date sono nell\'appendice C.</p>' + rail, "pg")
    corpo += sec(4, "A che punto è, passaggio per passaggio", passi + md(S.get("A che punto è", "")), "pg")
    corpo += sec(5, "Chi se ne occupa", md(S.get("Chi se ne occupa", "")))
    corpo += sec(6, "I soldi", md(S.get("Soldi", "")))
    corpo += sec(7, "Divieti e avvisi", md(S.get("Divieti e avvisi", "")))
    corpo += sec(8, "Cosa non sappiamo", ns_html)
    corpo += sec(9, "Cosa abbiamo chiesto", tab_req)
    corpo += sec("A", "Fonti", '<p class="cap">I numeri tra parentesi quadre nel testo rimandano a questo elenco. Accanto a ogni fonte c\'è il link al documento originale.</p><div class="cols">' + fonti_html + "</div>", "app pg compatta")
    corpo += sec("B", "Cosa è stato fatto, per intero", '<div class="compatta">' + md(S.get("Cosa è stato fatto", "")) + "</div>", "app pg")
    corpo += sec("C", "Tutte le date", '<div class="compatta">' + crono + "</div>", "app pg")
    corpo += sec("D", "Approfondimenti", "".join(f"<h3>{html.escape(k)}</h3>" + '<div class="compatta">' + md(S[k]) + "</div>" for k in altre), "app pg")
    corpo += sec("E" if altre else "D", "Glossario", glossario, "app")
    corpo += sec("F" if altre else "E", "Come lavoriamo", metodo, "app")

    nomi = [re.sub(r"<.*?>", "", m) for m in re.findall(r'<h2><span>[^<]*</span>(.*?)</h2>', corpo)]
    num = [x for x in re.findall(r'<h2><span>([^<]*)</span>', corpo)]
    principali = [n for k, n in zip(num, nomi) if k.isdigit()]
    app = [f"{k}. {n}" for k, n in zip(num, nomi) if not k.isdigit()]
    toc = ('<nav class="toc"><h3 class="toch">In questo report</h3><ol>' + "".join(f"<li>{html.escape(x)}</li>" for x in principali) + "</ol>"
           + '<p class="appx">Appendici: ' + " · ".join(html.escape(x) for x in app) + "</p></nav>")
    doc = (f'<!doctype html><html lang="it"><meta charset="utf-8"><title>Report {" ".join(d["codici"])} · {html.escape(d["nome"])}</title>'
           f"<style>{CSS}</style><body>{cover}{toc}</section>{corpo}</body></html>")
    piede = f'Postilva · Bonifiche Ilva · report {" ".join(d["codici"])} · {d["nome"]} · versione {PT.al(agg)}'
    return doc, piede

def main(scelte):
    tutte = sorted(Path(f).stem for f in glob.glob(str(ROOT / "per-tutti" / "*.md")) if not f.endswith("LEGGIMI.md"))
    slugs = scelte or tutte
    out = ROOT / "sito" / "s" / "report"
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="report-"))
    lavori = []
    for s in slugs:
        doc, piede = report(s)
        # i rimandi [n] portano alla fonte nell'appendice A
        doc = re.sub(r"<sup>(.*?)</sup>", lambda m: "<sup>" + re.sub(r"\[(\d+)\]", r'<a class="rif" href="#fonte-\1">[\1]</a>', m.group(1)) + "</sup>", doc, flags=re.S)
        p = ROOT / "strumenti" / f".report-{s}.html"   # accanto a report.css, così i caratteri si trovano
        p.write_text(doc, encoding="utf-8")
        lavori.append({"html": str(p), "pdf": str(out / f"{s}.pdf"), "piede": piede})
    (tmp / "lavori.json").write_text(json.dumps(lavori, ensure_ascii=False), encoding="utf-8")
    try:
        subprocess.run(["node", str(ROOT / "strumenti" / "stampa_pdf.js"), str(tmp / "lavori.json")], check=True)
    finally:
        for l in lavori:
            Path(l["html"]).unlink(missing_ok=True)
    print(len(lavori), "report in sito/s/report/")

if __name__ == "__main__":
    main(sys.argv[1:])
