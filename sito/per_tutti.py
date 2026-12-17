"""Schede per tutti: sito/s/<scheda>.html, dai testi in per-tutti/<scheda>.md.

La scheda per tutti è la pagina semplice di ogni area; il report tecnico resta in sito/r/<scheda>.html
(decisione di Antonio De Pace, 12/12/2026: «la scheda per tutti, il report per gli studiosi»).
Lo stato dei cinque passi viene da STEPS in sito/comune.js, le richieste da richieste.md.
Le mappe (sito/s/mappe/<scheda>.jpg) sono immagini fisse: si rifanno a mano quando cambia una posizione.
Lo lancia costruisci.py; si può lanciare anche da solo: python3 sito/per_tutti.py
"""
import re, html, json, glob, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SITO_URL = "https://bonifiche.postilva.it/"
R = str(ROOT)

PASSI = [("Capire cosa c'è", "le analisi del terreno e dell'acqua"), ('Capire se fa male', "l'«analisi di rischio»"), ('Chiudere il problema', "coprire o recintare: l'inquinamento resta lì"), ('Toglierlo', 'la bonifica vera e propria'), ('Il timbro finale', 'un ente pubblico certifica che è finita')]
ST = {'done':('ok','fatto'),'part':('half','a metà'),'todo':('no','non fatto'),'no':('no','non previsto'),'na':('no','non si sa')}
TAG = {'sì':'si','si':'si','no':'no','non si sa':'ns','a metà':'ns','neutro':'ne'}
REF = re.compile(r'\s*(\[\d+\])+')
LIM = '<p class="k4note"><b>Cos\'è il «limite di legge»?</b> È la quantità oltre la quale la legge chiede di fare controlli e valutare il rischio. Non è la soglia oltre cui ci si ammala: dice che lì bisogna intervenire o almeno verificare.</p>'
CRED = 'Foto satellitare: Esri, Maxar, Earthstar Geographics'

def leggi_steps():
    js = (ROOT/'sito'/'comune.js').read_text(encoding='utf-8')
    out = {}
    for m in re.finditer(r'^\s*"([a-z0-9-]+)":(\[\[.*\]\]),?\s*$', js, re.M):
        try: out[m.group(1)] = json.loads(m.group(2))
        except ValueError: pass
    return out
STEPS = leggi_steps()
POS = json.loads((ROOT/'sito'/'s'/'mappe'/'posizioni.json').read_text(encoding='utf-8'))

def pulisci(t): return REF.sub('',t).strip()
def refs(*testi):
    out=[]
    for t in testi:
        for n in re.findall(r'\[(\d+)\]', t or ''):
            if int(n) not in out: out.append(int(n))
    return out
def fonti_tecniche(slug):
    """Le fonti della scheda tecnica interventi/<slug>.md: {n: {html, url, copia}}."""
    c = sys.modules.get('__main__')
    if not hasattr(c, 'leggi_fonti'):
        sys.path.insert(0, str(ROOT/'sito')); argv, sys.argv = sys.argv, sys.argv[:1]
        import costruisci as c
        sys.argv = argv   # costruisci legge la data da sys.argv
    t = (ROOT/'interventi'/f'{slug}.md').read_text(encoding='utf-8')
    m = re.search(r'^## Fonti\s*\n(.*?)(?=^## |\Z)', t, re.M|re.S)
    fon = {f['n']: f for f in c.leggi_fonti(m.group(1).splitlines())} if m else {}
    for f in fon.values():   # «Stesso documento del [2]»: i link sono quelli del [2]
        st = re.search(r'[Ss]tesso documento del \[(\d+)\]', f['html'])
        if st and not f['url'] and not f['copia'] and int(st.group(1)) in fon:
            g = fon[int(st.group(1))]; f['url'], f['copia'] = g['url'], g['copia']
    return fon
def md(t):
    t=html.escape(pulisci(t),quote=False)
    t=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',t); t=re.sub(r'\*(.+?)\*',r'<i>\1</i>',t)
    return t
def leggi(path):
    s=Path(path).read_text(encoding='utf-8'); d={'slug':os.path.basename(path)[:-3]}
    d['nome']=re.search(r'^# (.+)$',s,re.M).group(1).strip()
    cod=re.search(r'^\*Per tutti · sched[ae] ([^(`]+?) \(',s,re.M)
    d['codici']=[]
    if cod:
        for a_,b_ in re.findall(r'([A-D]\d+)(?:\s*[–-]\s*([A-D]?\d+))?',cod.group(1)):
            if b_:
                l=a_[0]; d['codici']+= [f'{l}{i}' for i in range(int(a_[1:]),int(re.sub(r'\D','',b_))+1)]
            else: d['codici'].append(a_)
    agg=re.search(r'aggiornata a(?:l|ll\')\s*([^*]+)\*',s); d['agg']=agg.group(1).strip() if agg else ''
    d['agg']=re.sub(r"^l'",'',d['agg'])
    def campo(n):
        m=re.search(r'^- \*\*'+n+r':\*\*\s*(.+)$',s,re.M); return m.group(1).strip() if m else ''
    d['ufficiale']=campo('Nome ufficiale'); d['numero']=campo('Numero grande'); d['passi']=campo('Passi')
    def sez0(n):
        m=re.search(r'^## '+n+r'\s*\n(.*?)(?=^## |\Z)',s,re.M|re.S); return m.group(1) if m else ''
    d['ref']={'domande':refs(sez0('Quattro domande'),d['numero']),'passi':refs(d['passi']),'riquadri':refs(sez0('Riquadri')),
              'storia':refs(sez0('Come siamo arrivati qui')),'soldi':refs(sez0('I soldi')),'novita':refs(sez0('Ultima novità'))}
    d['anteprima']=pulisci(campo('Anteprima')); d['condividi']=pulisci(campo('Condividi'))
    def sez(n):
        m=re.search(r'^## '+n+r'\s*\n(.*?)(?=^## |\Z)',s,re.M|re.S); return m.group(1).strip() if m else ''
    d['domande']=[]
    for ln in sez('Quattro domande').splitlines():
        m=re.match(r'- \*\*(.+?)\*\*\s*\[([^\]]+)\]\s*(.+)$',ln)
        if not m: continue
        q,tag,rest=m.groups(); parti=rest.split(' · ',1)
        a=parti[0]; t=parti[1] if len(parti)>1 else ''
        d['domande'].append((q,TAG.get(tag.strip().lower(),'ne'),md(a.replace('**','')),md(t)))
    d['riquadri']=[]
    for ln in sez('Riquadri').splitlines():
        m=re.match(r'- \*\*(.+?)\*\*\s*·\s*(.+)$',ln)
        if not m: continue
        p=m.group(2).split(' · '); d['riquadri'].append((m.group(1),md(p[0]),md(' · '.join(p[1:])) if len(p)>1 else ''))
    d['storia']=[]
    for ln in sez('Come siamo arrivati qui').splitlines():
        m=re.match(r'- (.+?) · (.+)$',ln)
        if not m: continue
        t=m.group(2); stop='[fermo]' in t; d['storia'].append((m.group(1),md(t.replace('[fermo]','').strip()),stop))
    d['soldi']=md(' '.join(sez('I soldi').splitlines()))
    nov=sez('Ultima novità').strip().lstrip('- ')
    d['novita']=md(nov)
    return d
def grande(num):
    p=[x.strip() for x in pulisci(num).split(' · ')]
    dal=None
    if p and p[-1].startswith('conta dal'): dal=p[-1].split()[-1]; p=p[:-1]
    n=html.escape(p[0]); cosa=html.escape(p[1]) if len(p)>1 else ''; sotto=html.escape(' · '.join(p[2:])) if len(p)>2 else ''
    if dal: return f'<div class="bzferm v3live" data-dal="{dal}" data-coda="{sotto}"><span class="bzn">{n}</span><span class="bzt">{cosa}<span class="v3sub">{sotto}</span></span></div>'
    return f'<div class="bzferm"><span class="bzn">{n}</span><span class="bzt">{cosa}<span>{sotto}</span></span></div>'
def tappa(k):
    """Il passo «siamo qui»: lo stesso della tappa sulla mappa (fase() in comune.js); None se il percorso è finito."""
    if k[4]=='done' or k[3]=='done' or (k[3]=='no' and k[1]=='done'): return None
    if k[2]=='done': return 3
    if k[1]=='done': return 2
    if k[0]=='done': return 1
    return 0

def percorso(slug,passi_md,src):
    p=[x.strip() for x in pulisci(passi_md).split(' · ')]
    frase=html.escape(p[-1]) if p else ''
    st=STEPS.get(slug)
    if not st or (p and p[0].lower().startswith('nessuno')):
        return f'<div class="k4box"><h3>Il percorso di una bonifica</h3><p><b>{frase}</b></p>{src}</div>'
    k=[x[0] for x in st]; qui=tappa(k)
    li=''
    for i,((t,sub),s) in enumerate(zip(PASSI,k)):
        cl,lab=ST[s]; h='<span class="here">siamo qui</span>' if i==qui else ''
        li+=f'<li class="{cl}"><i></i><span class="t">{i+1}. {t}{h}<small>{sub}</small></span><span class="s">{lab}</span></li>'
    return f'<div class="k4box"><h3>Il percorso di una bonifica</h3><p><b>{frase}</b></p><ol class="k4p">{li}</ol>{src}</div>'
def richieste():
    out=[]
    for ln in (ROOT/'richieste.md').read_text(encoding='utf-8').splitlines():
        c=[x.strip() for x in ln.split('|')]
        if len(c)<9 or not re.fullmatch(r'\d+',c[1]): continue
        out.append(dict(n=c[1],aree=[x.strip() for x in c[2].split(',')],a=c[3],cosa=c[4],il=c[5],entro=c[6],esito=c[7]))
    return out
def dmy(s):
    m=re.match(r'(\d\d)/(\d\d)/(\d{4})',s); return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else ''
def req_html(r):
    stato,_,es=r['esito'].partition(':'); stato=stato.strip().lower(); es=es.strip()
    prima=re.split(r'(?<=\.)\s',es,maxsplit=1)[0] if es else ''
    if stato in('in ritardo','in attesa'):
        st=f'<span class="st late v3live" data-scad="{dmy(r["entro"])}" data-tipo="late" data-lbl="{r["entro"]}">In ritardo</span>'
        if not prima: prima='Nessuna risposta finora.'
    elif stato=='in corso':
        m=re.search(r'entro il (\d{1,2}) (\w+) (\d{4})',es)
        if m:
            sc=f'{m.group(3)}-{MESI[m.group(2)]:02d}-{int(m.group(1)):02d}'; lbl=f'{int(m.group(1)):02d}/{MESI[m.group(2)]:02d}/{m.group(3)}'
            st=f'<span class="st wait v3live" data-scad="{sc}" data-tipo="wait" data-lbl="{lbl}">In attesa</span>'
        else: st='<span class="st part">In corso</span>'
    elif stato=='risposta arrivata': st='<span class="st done">Risposta arrivata</span>'
    elif stato=='risposta parziale': st='<span class="st part">Risposta a metà</span>'
    elif stato=='respinta': st='<span class="st no">Respinta</span>'
    else: st=f'<span class="st part">{html.escape(stato.capitalize())}</span>'
    return f'<div class="v3r"><div class="w">N. {r["n"]} · inviata il {r["il"]} · {html.escape(r["a"])}</div><p class="q">{html.escape(r["cosa"])}</p>{st}<p class="es">{html.escape(prima)}</p></div>'

MESI = {'gennaio':1,'febbraio':2,'marzo':3,'aprile':4,'maggio':5,'giugno':6,'luglio':7,'agosto':8,'settembre':9,'ottobre':10,'novembre':11,'dicembre':12}
def al(data):   # «al 24 novembre», «all'11 novembre»
    if re.match(r'1\b', data): return 'al 1°' + data[1:]
    return ("all'" if re.match(r'(8|11)\b', data) else 'al ') + data
RQ = richieste()

def mappa(d):
    p = POS.get(d['slug'])
    if not p or not os.path.exists(f"{R}/sito/s/mappe/{d['slug']}.jpg"): return ''
    cap = {'stab':'Il contorno dello stabilimento è indicativo, come nella mappa.',
           'uff':'La posizione viene da un documento ufficiale.',
           'ind':'<b>Posizione indicativa</b>, messa da noi: nessun documento ufficiale dà il punto esatto.'}[p['posizione']]
    m = f"../mappa.html#{p['codice']}"
    return (f'<figure class="v3map"><a href="{m}"><img src="mappe/{d["slug"]}.jpg" alt="Foto satellitare: dove si trova {html.escape(d["nome"])}" width="390" height="240" loading="lazy"></a>'
            f'<figcaption>{cap} <a href="{m}">Apri nella mappa ›</a><small>{CRED}{" · contorno © OpenStreetMap" if p["posizione"]=="stab" else ""}</small></figcaption></figure>')

def corpo(d):
    # il report per chi studia: il PDF (strumenti/report_pdf.py); se manca, il report tecnico del sito
    pdf = f"{R}/sito/s/report/{d['slug']}.pdf"
    tec = f'report/{d["slug"]}.pdf' if os.path.exists(pdf) else f'../r/{d["slug"]}.html'
    kb = f' ({os.path.getsize(pdf)//1024:,} KB)'.replace(',', '.') if os.path.exists(pdf) else ''
    FON = fonti_tecniche(d['slug'])
    def src(chiave):
        ns = [n for n in d['ref'][chiave] if n in FON]
        if not ns: return ''
        li = []
        for n in ns:
            f = FON[n]; ln = []
            if f['url']: ln.append(f'<a href="{html.escape(f["url"])}" target="_blank" rel="noopener">documento originale ↗</a>')
            if f['copia']: ln.append(f'<a href="{html.escape(f["copia"])}" target="_blank" rel="noopener">la nostra copia ↗</a>')
            if not ln: ln.append('<span>nessun link pubblico al documento</span>')
            li.append(f'<li><b>[{n}]</b> {f["html"]}<span class="k4fl">{" ".join(ln)}</span></li>')
        q = 'fonte' if len(ns) == 1 else 'fonti'
        return (f'<details class="k4src"><summary>Da dove lo sappiamo · {len(ns)} {q}</summary><ol class="k4fonti">{"".join(li)}</ol>'
                f'<a class="k4tutte" href="{tec}" download>Tutte le fonti, nel report PDF ›</a></details>')
    req = [r for r in RQ if set(r['aree']) & set(d['codici'])]
    cod0 = (d['codici'] or [''])[0]
    lim = LIM if 'limit' in Path(f"{R}/per-tutti/{d['slug']}.md").read_text(encoding='utf-8') else ''
    condividi = html.escape(d['condividi'])
    url = f'{SITO_URL}s/{d["slug"]}.html'
    m = [f'<main class="bzmk">',
         f'<div class="k4top"><a class="bzback" href="../mappa.html#{cod0}">← Mappa</a><a class="bzback k4dl" href="{tec}" download><svg width=\"16\" height=\"16\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.4\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 4v11M7 10l5 5 5-5M5 20h14\"/></svg>Scarica il report</a></div>',
         f'<h1>{html.escape(d["nome"])}</h1><p class="k4off">{html.escape(pulisci(d["ufficiale"]))} · scheda {" ".join(d["codici"])}</p>',
         '<div class="k4b">'+''.join(f'<div class="{c}"><span class="dq">{html.escape(q)}</span><span class="da"><b>{a}</b> {t}</span></div>' for q,c,a,t in d['domande'])+'</div>'+src('domande'),
         mappa(d), grande(d['numero']) if d['numero'] else '',
         percorso(d['slug'], d['passi'], src('passi')),
         '<div class="bztiles">'+''.join(f'<div class="bztile"><h3>{html.escape(h)}</h3><p>{a}</p>{f"<p class=bzq>{b}</p>" if b else ""}</div>' for h,a,b in d['riquadri'])+'</div>'+src('riquadri'),
         '<p class="k4sec">Come siamo arrivati qui</p><div class="k4box"><ol class="k4tl">'+''.join(f'<li class="{"stop" if s else ""}"><b>{html.escape(a)}</b><span>{t}</span></li>' for a,t,s in d['storia'])+f'</ol>{lim}{src("storia")}</div>',
         f'<div class="k4box"><h3>I soldi</h3><p>{d["soldi"]}</p>{src("soldi")}</div>' if d['soldi'] else '',
         ('<p class="k4sec">Cosa ha chiesto Postilva</p><div class="v3req">'+''.join(req_html(r) for r in req)+'</div>') if req else '',
         f'<div class="v3upd" style="margin-top:16px"><b>Aggiornata {html.escape(al(d["agg"]))}</b><span>Ultima novità · {d["novita"]}</span>{src("novita")}</div>',
         f'<a class="btn2 k4rep" href="{tec}" download>Per chi studia: il report in PDF <small>tutti i dettagli e le fonti{kb}</small></a>',
         f'<div class="v3share"><button type="button" data-t="{condividi}">Condividi</button><a href="https://wa.me/?text={condividi}%20{url}" target="_blank" rel="noopener">WhatsApp</a></div>',
         '<p class="bzupd">Ogni frase ha la sua fonte: tocca «Da dove lo sappiamo» per vederle e aprire i documenti.</p></main>']
    return '\n'.join(x for x in m if x)

def scrivi_schede():
    sito = ROOT/'sito'
    tpl = (sito/'report.html').read_text(encoding='utf-8')
    i, j = tpl.index('<header class="topbar">'), tpl.index('</header>\n\n<main')+len('</header>\n')
    testa, barra = tpl[:i], tpl[i:j]
    k = tpl.index('<footer class="end">'); piede = tpl[k:tpl.index('</footer>')+len('</footer>')]
    testa = re.sub(r'<!-- questa pagina rimanda.*?-->\n<meta name="robots"[^>]*>\n', '', testa)
    rel = lambda t: re.sub(r'((?:href|src)=")(?!https?:|#|/|data:|mailto:|\$)', r'\1../', t)
    testa, barra, piede = rel(testa), rel(barra), rel(piede)
    a = lambda v: html.escape(v, quote=False).replace('"', '&quot;')
    out = sito/'s'
    fatte = []
    for f in sorted(glob.glob(f'{R}/per-tutti/*.md')):
        if f.endswith('LEGGIMI.md'): continue
        d = leggi(f)
        if not os.path.exists(f"{R}/interventi/{d['slug']}.md"):
            sys.exit(f"per-tutti/{d['slug']}.md non ha una scheda tecnica in interventi/")
        url = f'{SITO_URL}s/{d["slug"]}.html'
        titolo = a(f'{d["nome"]} · Bonifiche Ilva')
        desc = a(d['anteprima'] or d['nome'])
        t = testa.replace('<title>Report · Bonifiche Ilva</title>', f'<title>{titolo}</title>\n<link rel="canonical" href="{url}">')
        t = t.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">')
        t = t.replace('<meta property="og:title" content="Report · Bonifiche Ilva">', f'<meta property="og:title" content="{titolo}">')
        t = t.replace(f'<meta property="og:url" content="{SITO_URL}report.html">', f'<meta property="og:url" content="{url}">')
        t = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*', lambda m: m.group(1)+desc, t)
        if os.path.exists(f"{R}/sito/s/og/{d['slug']}.jpg"):   # l'anteprima dell'area (per WhatsApp e Facebook), fatta con l'immagine fissa
            t = t.replace(f'content="{SITO_URL}anteprima.jpg"', f'content="{SITO_URL}s/og/{d["slug"]}.jpg"')
            t = re.sub(r'(<meta property="og:image:alt" content=")[^"]*', lambda m: m.group(1)+a(f'{d["nome"]}: {d["anteprima"]}'), t)
        if t.count(url) < 2: sys.exit('report.html è cambiata: non riesco a scrivere titolo e indirizzo delle schede per tutti')
        t += '<link rel="stylesheet" href="per-tutti.css?v=2">\n'
        pg = ('<!-- Scritta da sito/per_tutti.py a partire da per-tutti/'+d['slug']+'.md: non modificare a mano. -->\n'
              + t + '\n' + barra + '\n' + corpo(d) + '\n\n' + piede + '\n<script src="per-tutti.js?v=1"></script>\n')
        (out/f'{d["slug"]}.html').write_text(pg, encoding='utf-8')
        fatte.append(d['slug'])
    for vecchia in out.glob('*.html'):
        if vecchia.stem not in fatte: vecchia.unlink()
    return fatte

if __name__ == '__main__':
    print(len(scrivi_schede()), 'schede per tutti in sito/s/')
