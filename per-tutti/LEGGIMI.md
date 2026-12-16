# Schede per tutti

La versione semplice di ogni scheda, per chi non sa niente di bonifiche (decisione di Antonio, 12/12/2026: **la scheda per tutti, il report per chi studia**). Un file per ogni scheda di `interventi/`, con lo stesso nome. Il sito pubblicato non li legge ancora: si vedono nella pagina di prova finché il modello non è approvato.

## Regole

- **Parole di tutti.** Niente gergo: falda → «l'acqua sotto terra»; riporti → «scarti della fabbrica usati per riempire il terreno»; SIN → «la zona che lo Stato ha dichiarato da bonificare»; caratterizzazione → «le analisi»; messa in sicurezza → «chiudere il problema» (coprire o recintare: l'inquinamento resta lì); Ilva in A.S. → «i commissari di Ilva». Se una parola tecnica serve, va tra virgolette con la spiegazione accanto.
- **Frasi corte**, una cosa per frase. Al massimo 2 righe per risposta.
- **Le regole del sito valgono uguali:** ogni frase ha la sua fonte, con gli stessi numeri della scheda tecnica (`[3]`): sul sito non si vedono, servono a «Da dove lo sappiamo» e a chi controlla. «Bonificato» solo con il certificato; scenario peggiore per i passi. Il testo semplice **non dice niente che la scheda tecnica non dica**.
- **Il vuoto è un'informazione:** se qualcosa non si sa, si scrive «non si sa» o «nessun documento trovato».
- **Salute:** il «limite di legge» non è una soglia di malattia. Non si scrive mai che un'area fa ammalare o che è innocua.

## Modello

```
# <nome che si capisce>
*Per tutti · scheda <codici> (`interventi/<nome>.md`) · aggiornata al <data>*

- **Nome ufficiale:** <nome della scheda tecnica>
- **Numero grande:** <numero> · <cosa> · <sotto> · conta dal AAAA-MM-GG   (l'ultima parte solo se il numero sono anni che passano)
- **Passi:** <fatto|a metà|non fatto> ×5 · siamo al passo <1-5> · <frase>
- **Anteprima:** <una frase per l'immagine che si vede su WhatsApp>
- **Condividi:** <testo pronto per chi condivide il link>

## Quattro domande
- **<È inquinato/a?>** [sì|no|non si sa|a metà|neutro] <risposta in grassetto> · <una frase> [n]
- **<È stato/a bonificato/a?>** [...] ...
- **<Chi deve farlo?>** [...] ...
- **<Quando?>** [...] ...

## Riquadri
- **<titolo>** · <testo> · <nota piccola> [n]
- **<titolo>** · <testo> · <nota piccola> [n]

## Come siamo arrivati qui
- <anno> · <una frase> [n]
- <anno> · [fermo] <una frase> [n]   (in arancione: i momenti in cui tutto si ferma)

## I soldi
<una o due frasi> [n]

## Ultima novità
<GG/MM> · <una frase> [n]
```

**Lo stato dei passi non si decide qui:** si copia da `STEPS` in `sito/comune.js` (done → fatto, part → a metà, todo → non fatto, no → non previsto, na → non si sa), così la scheda per tutti non contraddice mappa e report. Per le schede in `NO_STEPS` o `PASSI_SUOI` si scrive `- **Passi:** nessuno · <frase>`. I passi sono sempre questi cinque: 1 capire cosa c'è (le analisi), 2 capire se fa male (l'analisi di rischio), 3 chiudere il problema (messa in sicurezza), 4 toglierlo (la bonifica), 5 il timbro finale (la certificazione). «Siamo qui» è la stessa tappa della mappa (`fase()` in `comune.js`): il passo dopo l'ultimo «fatto» tra analisi, analisi di rischio e messa in sicurezza; se la bonifica o il certificato sono «fatto», o la bonifica «non prevista» dopo un'analisi di rischio fatta, niente «siamo qui». `sito/per_tutti.py` lo calcola da solo: nella riga basta tenerlo allineato.

Le richieste di accesso agli atti si prendono da sole da `richieste.md`; la mappa dalla posizione della scheda tecnica.
