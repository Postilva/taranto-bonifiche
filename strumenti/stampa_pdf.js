// Stampa in PDF le pagine scritte da report_pdf.py (lavori.json: [{html, pdf, piede}]).
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const lavori = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const b = await chromium.launch(); const p = await b.newPage();
  const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  for (const l of lavori) {
    await p.goto('file://' + l.html, { waitUntil: 'load' }); await p.evaluate(() => document.fonts.ready);
    await p.pdf({ path: l.pdf, format: 'A4', printBackground: true, displayHeaderFooter: true, headerTemplate: '<span></span>',
      footerTemplate: `<div style="font:7.5pt sans-serif;color:#888;width:100%;padding:0 21mm;display:flex;justify-content:space-between"><span>${esc(l.piede)}</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>`,
      margin: { top: '22mm', bottom: '24mm', left: '21mm', right: '21mm' } });
  }
  await b.close();
})();
