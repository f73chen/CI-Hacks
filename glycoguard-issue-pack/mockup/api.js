/* The four seams between the screen and the real system.
   Today each returns sample data. Wire them in this order; the screen does not change.

   STEP 1  extractNote   -> Cohere reads the note            (issue C1)
   STEP 2  predictRisk   -> the bedside model                (issues M2, M3)
   STEP 3  decideMeds    -> the rule table                   (issue D1; logic.js is the reference)
   STEP 4  explain       -> guideline passages via Cohere    (issues C2, C3; rag/ is the starter code)

   To wire one: replace its body with a fetch to your backend that returns the same shape, e.g.
     const r = await fetch('/api/extract', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                             body: JSON.stringify({ note: noteText }) });
     return r.json();
*/
(function () {
  const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const post = async (path, body) => {
    const r = await fetch(path.replace(/^\//, ''), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(path + ' answered ' + r.status);
    return r.json();
  };

  window.Api = {
    /* Flip one flag to true when that backend endpoint is real. Needs the page served by server.py, not opened as a file. */
    LIVE: { extract: true, predict: true, decide: true, explain: true },

    /* A PDF note. pdf.js (loaded from a CDN on first use) turns each page into a picture for Cohere Parse and
       also takes the PDF's own text, which the server uses when Parse cannot answer. -> {text, by, pages, cut} */
    async readPdf(file) {
      const CDN = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/';
      const pdfjs = await import(CDN + 'pdf.min.mjs');
      pdfjs.GlobalWorkerOptions.workerSrc = CDN + 'pdf.worker.min.mjs';
      const pdf = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
      const count = Math.min(pdf.numPages, 4), pages = [], lines = [];
      for (let n = 1; n <= count; n++) {
        const page = await pdf.getPage(n), view = page.getViewport({ scale: 2 });
        const canvas = document.createElement('canvas');
        canvas.width = view.width; canvas.height = view.height;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height);
        await page.render({ canvasContext: ctx, viewport: view }).promise;
        pages.push(canvas.toDataURL('image/jpeg', 0.9));
        let last = null, text = '';
        for (const item of (await page.getTextContent()).items) {       // a new height on the page is a new line
          if (last !== null && Math.abs(item.transform[5] - last) > 2) text += '\n';
          text += item.str + (item.hasEOL ? '\n' : '');
          last = item.transform[5];
        }
        lines.push(text.replace(/\n{2,}/g, '\n').trim());
      }
      const out = await post('/api/parse', { pages, text: lines.join('\n\n') });
      return Object.assign(out, { pages: count, cut: pdf.numPages > count });
    },

    async extractNote(noteText) {            // STEP 1  POST /api/extract {note} -> {patient, headline, inputs, home_meds, facts}
      if (this.LIVE.extract) return post('/api/extract', { note: noteText });
      await wait(600);
      return clone(Fixtures.extract);
    },
    async predictRisk(inputs) {              // STEP 2  POST /api/predict {inputs} -> {probability, times_ward_average, tier, reasons, imputed, insulin_what_if}
      if (this.LIVE.predict) return post('/api/predict', { inputs });
      await wait(200);
      return clone(Fixtures.risk);
    },
    async decideMeds(homeMeds, facts, answers) {   // STEP 3  POST /api/decide {home_meds, facts, answers} -> same list logic.js returns
      if (this.LIVE.decide) return post('/api/decide', { home_meds: homeMeds, facts, answers });
      return Logic.decideMeds(homeMeds, facts, answers);
    },
    async explain(medicine, facts) {         // STEP 4  POST /api/explain {medicine, facts} -> [{source, text, section?, url?}]
      if (this.LIVE.explain) return post('/api/explain', { medicine, facts });
      return medicine.passages;
    }
  };
})();
