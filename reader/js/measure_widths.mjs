// Fidelity check F7: measure each formula typeset without and with its glossary wrappers.
//
// Usage: node measure_widths.mjs <page.html> <out.json>
//   page: <div class="pair" data-id="..."><div class="a">KaTeX HTML</div><div class="b">...</div></div>
//   out:  {"results": [{"id": "...", "a": [w, ...], "b": [w, ...], "ha": h, "hb": h}]}
//
// For each side the widths are those of KaTeX's top-level boxes (each .base, then the .tag if
// there is one), in CSS pixels, read in a headless Chromium after the fonts have loaded.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '..', 'package.json'));
const { chromium } = require('playwright');

const [, , pagePath, outPath] = process.argv;
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  await page.goto(pathToFileURL(path.resolve(pagePath)).href);
  await page.evaluate(() => document.fonts.ready);
  const results = await page.evaluate(() => {
    const boxes = (side) => {
      const h = side.querySelector('.katex-html');
      if (!h) return { w: [], h: 0 };
      const parts = [...h.children].filter((c) => c.classList.contains('base') || c.classList.contains('tag'));
      return { w: parts.map((c) => c.getBoundingClientRect().width), h: h.getBoundingClientRect().height };
    };
    return [...document.querySelectorAll('.pair')].map((p) => {
      const a = boxes(p.querySelector('.a'));
      const b = boxes(p.querySelector('.b'));
      return { id: p.dataset.id, a: a.w, b: b.w, ha: a.h, hb: b.h };
    });
  });
  fs.writeFileSync(outPath, JSON.stringify({ results }));
} finally {
  await browser.close();
}
