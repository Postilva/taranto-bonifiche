"""Anteprime per WhatsApp e Facebook (1200x630) di ogni scheda per tutti: sito/s/og/<scheda>.jpg.
Uso: python3 strumenti/og_tutte.py   (serve Node con Playwright). Da rifare quando cambiano nome, numero grande o anteprima di una scheda."""
import sys, glob, os, html, re, subprocess, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'sito')); import per_tutti as P
TMP = ROOT / 'strumenti' / '.og'; TMP.mkdir(exist_ok=True)
CSS=(ROOT/'sito'/'stile.css').read_text(encoding='utf-8').replace('url(font/',f'url({ROOT}/sito/font/').replace("url('font/",f"url('{ROOT}/sito/font/")
n=0
for f in sorted(glob.glob(str(ROOT/'per-tutti'/'*.md'))):
    if f.endswith('LEGGIMI.md'): continue
    d=P.leggi(f); e=html.escape
    g=[x.strip() for x in P.pulisci(d['numero']).split(' · ')]
    g=[x for x in g if not x.startswith('conta dal')]+['','','']
    lung=len(g[0])
    nsz=118 if lung<=7 else (92 if lung<=10 else 72)
    h=f'''<!doctype html><html><head><meta charset="utf-8"><style>{CSS}
html,body{{margin:0;width:1200px;height:630px;background:var(--bg);color:var(--ink);overflow:hidden}}
.c{{box-sizing:border-box;width:1200px;height:630px;padding:52px 64px;display:flex;flex-direction:column;border-left:14px solid var(--gA)}}
.top{{font:700 22px/1 var(--f-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2)}}.top b{{color:var(--gA)}}
.code{{font:700 24px/1 var(--f-mono);color:var(--gB);margin-top:38px}}
h1{{font:700 {58 if len(d['nome'])<40 else 48}px/1.05 var(--f-body);margin:12px 0 0;letter-spacing:-.01em}}
.big{{display:flex;align-items:baseline;gap:22px;margin-top:30px}}
.n{{font:700 {nsz}px/1 var(--f-mono);color:var(--gA);white-space:nowrap}}
.t{{font:700 36px/1.15 var(--f-body)}}.t span{{display:block;font-weight:400;font-size:26px;color:var(--ink-2);margin-top:6px}}
.r{{font:400 29px/1.3 var(--f-body);margin-top:auto;color:var(--ink)}}
.u{{display:flex;justify-content:space-between;font:500 22px/1 var(--f-mono);color:var(--ink-2);margin-top:20px}}.u b{{color:var(--gB)}}
</style></head><body><div class="c"><div class="top"><b>Bonifiche Ilva</b> · Postilva</div>
<div class="code">Scheda {e(" ".join(d['codici']))}</div><h1>{e(d['nome'])}</h1>
<div class="big"><span class="n">{e(g[0])}</span><span class="t">{e(g[1])}<span>{e(g[2])}</span></span></div>
<div class="r">{e(d['anteprima'])}</div><div class="u"><b>bonifiche.postilva.it</b><span>aggiornata {e(P.al(d['agg']))}</span></div></div></body></html>'''
    (TMP/f'{d["slug"]}.html').write_text(h, encoding='utf-8'); n+=1
subprocess.run(['node', str(ROOT/'strumenti'/'ogtutte.js'), str(TMP), str(ROOT/'sito'/'s'/'og')], check=True)
shutil.rmtree(TMP)
print(n, 'anteprime in sito/s/og/')
