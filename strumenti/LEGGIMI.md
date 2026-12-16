# Strumenti

Programmi che non girano su Vercel (servono Python, Node e Chromium con Playwright): si lanciano a mano e si salvano i file prodotti.

- `report_pdf.py` · i report PDF per chi studia, `sito/s/report/<scheda>.pdf`. Da rifare quando cambia una scheda tecnica, una scheda per tutti, le fasi (`STEPS`) o le richieste: `python3 strumenti/report_pdf.py` (tutte) o `python3 strumenti/report_pdf.py <scheda>`. Usa `report.css`, `glossario.html`, `metodo.html` e `stampa_pdf.js`. Le etichette «chi lo dice» classificano le fonti in automatico (atto ufficiale / lo dice chi gestisce): il report lo dichiara.
- `og_tutte.py` · le anteprime per WhatsApp e Facebook, `sito/s/og/<scheda>.jpg`. Da rifare quando cambiano nome, numero grande o anteprima di una scheda per tutti (il numero è fisso nell'immagine: rifarle almeno ogni qualche mese).
- Le mappe fisse `sito/s/mappe/<scheda>.jpg` sono state fatte il 16/12/2026 con un programma che sta nel repo dell'associazione (`postilva-hub`, `sito/bozze/2026-12-16_genera-mappe-tutte.js`): da rifare solo se cambia una posizione.

Le pagine delle schede per tutti (`sito/s/*.html`) invece le scrive `sito/per_tutti.py`, lanciato da `sito/costruisci.py`.
