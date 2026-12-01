// Screenshots of the glossary layer on a built site (design 6, task T5).
//
//   node reader/shots/glossary.mjs SITE [OUT] [--entries id,id,...] [--width 1600]
//
// For each entry: the first symbol in a formula (or, failing that, the first term in prose)
// that opens it, scrolled into view, with its preview open (`<id>-preview.png`) and then its
// card pinned (`<id>-card.png`), in the light and dark themes. Also the appendix tables
// rendered from glossary.yaml (`appendix-<theme>.png`). The page is opened from disk.

import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const readerDir = path.resolve(here, '..');
const require = createRequire(path.join(readerDir, 'package.json'));
const { chromium } = require('playwright');

const args = process.argv.slice(2);
const flag = (name) => { const i = args.indexOf(name); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const entries = (flag('--entries') || 'coefficient-of-kinship,gametic-disequilibrium,pedigree').split(',');
const width = Number(flag('--width') || 1600);
const user = os.userInfo().username;
const site = path.resolve(args[0]);
const out = path.resolve(args[1] || path.join('/n/scratch/users', user[0], user, 'psgw_reader', 'shots', path.basename(site) + '-glossary'));
fs.mkdirSync(out, { recursive: true });
const url = pathToFileURL(path.join(site, 'index.html')).href;

const browser = await chromium.launch();
const written = [];
for (const theme of ['light', 'dark']) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto(url);
  await page.waitForSelector('html.reader-ready');
  for (const id of entries) {
    const sel = await page.evaluate((id) => {
      const q = (s) => document.querySelector('#article ' + s);
      const esc = CSS.escape(id);
      const t = q(`.katex .sym[data-gloss="${esc}"]`) || q(`.term.home[data-gloss="${esc}"]`) ||
        q(`.term.first[data-gloss="${esc}"]`);
      if (!t) return null;
      t.setAttribute('data-shot', id);
      window.reader.cards.clear && window.reader.cards.clear();
      window.reader.navigate(t.closest('p, .display, li, aside, figure') || t, { push: false, flash: false });
      return `[data-shot="${id}"]`;
    }, id);
    if (!sel) { console.log(`no trigger for ${id}`); continue; }
    await page.waitForTimeout(400);
    await page.hover(sel);
    await page.waitForSelector('.preview', { timeout: 3000 }).catch(() => {});
    await page.waitForTimeout(300);
    let file = path.join(out, `${id}-preview-${theme}.png`);
    await page.screenshot({ path: file });
    written.push(file);
    await page.click(sel);
    await page.mouse.move(5, 5);
    await page.waitForTimeout(1600);
    file = path.join(out, `${id}-card-${theme}.png`);
    await page.screenshot({ path: file });
    written.push(file);
  }
  const app = await page.evaluate(() => {
    const a = document.querySelector('#article .glossary-appendix section');
    if (!a) return false;
    window.reader.navigate(a, { push: false, flash: false });
    return true;
  });
  if (app) {
    await page.waitForTimeout(500);
    const file = path.join(out, `appendix-${theme}.png`);
    await page.screenshot({ path: file });
    written.push(file);
  }
  await ctx.close();
}
await browser.close();
console.log(written.join('\n'));
