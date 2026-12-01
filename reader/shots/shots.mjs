// Screenshots of a built reader site for review (design 10.1, T3; PDF contact sheets are T7's).
//
//   node reader/shots/shots.mjs [SITE] [OUT] [--section <id>]
//
// For each width (1600, 1200, 800) and theme (light, dark): the top of the page, and a reading
// state with cards pinned and a preview open, scrolled to --section (default: the second
// top-level section). Below 1200 px also the card drawer, and at 700 px the outline drawer. The page is
// opened from disk (file://), as a reader would open the folder.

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
const sectionArg = flag('--section');
const user = os.userInfo().username;
const scratch = path.join('/n/scratch/users', user[0], user, 'psgw_reader');
const site = path.resolve(args[0] || path.join(scratch, 'fixture'));
const out = path.resolve(args[1] || path.join(scratch, 'shots', path.basename(site)));
fs.mkdirSync(out, { recursive: true });
const url = pathToFileURL(path.join(site, 'index.html')).href;

const WIDTHS = [1600, 1200, 800];
const THEMES = ['light', 'dark'];
const HEIGHT = 1000;

const browser = await chromium.launch();
const written = [];
async function shot(page, name) {
  const file = path.join(out, name + '.png');
  await page.screenshot({ path: file });
  written.push(file);
}

for (const theme of THEMES) {
  for (const width of WIDTHS) {
    const ctx = await browser.newContext({ viewport: { width, height: HEIGHT }, colorScheme: theme, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.goto(url);
    await page.waitForSelector('html.reader-ready');
    await shot(page, `${width}-${theme}-top`);

    // The reading state: scrolled to a section, three cards pinned, one preview open.
    const sectionId = await page.evaluate((want) => {
      if (want && document.getElementById(want)) return want;
      const tops = [...document.querySelectorAll('#article > section[data-type="section"]')];
      return (tops[2] || tops[1] || tops[0]).id;
    }, sectionArg);
    await page.evaluate(({ id }) => {
      const r = window.reader;
      const sec = document.getElementById(id);
      const pick = (sel) => sec.querySelector(sel) || document.querySelector('#article ' + sel);
      const pins = [pick('[data-ref-type="equation"]'), pick('[data-ref-type="box"]'), pick('.katex .sym')].filter(Boolean);
      pins.reverse().forEach((t) => { const o = r.resolve(t); if (o) r.cards.pin(o); });
      r.setDrawer(false);
      r.navigate(sec, { push: false, flash: false });
    }, { id: sectionId });
    await page.waitForTimeout(1300); // let the pinned cards finish flashing
    const hover = await page.evaluate(() => {
      const bar = document.getElementById('topbar').getBoundingClientRect().bottom;
      const cands = [...document.querySelectorAll('#article a.ref[data-ref-type="equation"], #article a.ref[data-ref-type="box"]')];
      const t = cands.find((n) => { const b = n.getBoundingClientRect(); return b.top > bar + 80 && b.bottom < innerHeight * 0.55 && b.width > 0; });
      if (!t) return null;
      const b = t.getBoundingClientRect();
      return { x: b.left + b.width / 2, y: b.top + b.height / 2 };
    });
    if (hover) {
      await page.mouse.move(hover.x, hover.y, { steps: 2 });
      await page.waitForSelector('.preview', { timeout: 2000 }).catch(() => {});
      await page.waitForTimeout(250);
    }
    await shot(page, `${width}-${theme}-reading`);

    if (width < 1200) {
      await page.mouse.move(5, HEIGHT - 5);
      await page.evaluate(() => window.reader.setDrawer(true, true));
      await page.waitForTimeout(350);
      await shot(page, `${width}-${theme}-cards-drawer`);
      await page.evaluate(() => window.reader.setDrawer(false));
    }
    await ctx.close();
  }
  // Below 900 px the outline is behind a button.
  const ctx = await browser.newContext({ viewport: { width: 700, height: HEIGHT }, colorScheme: theme });
  const page = await ctx.newPage();
  await page.goto(url);
  await page.waitForSelector('html.reader-ready');
  await page.click('.tb-outline');
  await page.waitForTimeout(350);
  await shot(page, `700-${theme}-outline-drawer`);
  await ctx.close();
}
await browser.close();
console.log(written.join('\n'));
console.log(`${written.length} screenshots in ${out}`);
