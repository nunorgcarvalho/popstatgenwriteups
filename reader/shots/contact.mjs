// F8, second half: contact sheets of the labeled displays, the PDF beside the reader (design 4.9).
//
//   python shots/contact_pdf.py SITE F8DIR      (pages and display numbers from the PDF)
//   node shots/contact.mjs SITE F8DIR
//
// For every display with a number, the reader's display (1600 px window, light theme) is
// screenshotted, and the PDF crop is cut from the page image around the same number: the
// display's height and the number's place in it are taken from the reader, at the PDF's scale
// (12 pt text rendered as large as the reader's 18 px). One sheet per top-level section, split
// every 8 displays: F8DIR/sheets/<section>-<k>.png. A display whose number the PDF side did
// not find is listed and drawn with an empty PDF cell.

import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '..', 'package.json'));
const { chromium } = require('playwright');

const [siteArg, f8Arg] = process.argv.slice(2);
const site = path.resolve(siteArg);
const f8 = path.resolve(f8Arg);
const pdf = JSON.parse(fs.readFileSync(path.join(f8, 'pdf_tags.json'), 'utf8'));
const px = pdf.dpi / 72;                       // image px per pt
const crops = path.join(f8, 'reader');
const sheets = path.join(f8, 'sheets');
fs.mkdirSync(crops, { recursive: true });
fs.mkdirSync(sheets, { recursive: true });
const PER_SHEET = 8;
const PAD = 8;
const TEXT = [72 * px - 10, (595.28 - 72) * px + 10];   // the PDF's text block, 1 in margins

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 1200 }, colorScheme: 'light' });
await page.goto(pathToFileURL(path.join(site, 'index.html')).href);
await page.waitForSelector('html.reader-ready');
await page.addStyleTag({ content: '.vmarks { display: none !important; }' });

const displays = await page.evaluate(() => [...document.querySelectorAll('#article .display')].map((d, i) => {
  const tags = [...d.querySelectorAll('.katex-tag, .tag')];
  const nums = [...new Set([
    ...(d.dataset.number ? [d.dataset.number] : []),
    ...[...d.querySelectorAll('[data-number]')].map((e) => e.dataset.number)])];
  if (!nums.length || !tags.length) return null;
  d.setAttribute('data-f8', String(i));
  const sec = d.closest('#article > section');
  return { i, nums, sec: sec ? sec.id : 'front', secnum: sec ? sec.dataset.number || sec.id : '' };
}).filter(Boolean));

const rows = [];
const missing = [];
for (const d of displays) {
  const el = page.locator(`[data-f8="${d.i}"]`);
  await el.scrollIntoViewIfNeeded();
  const g = await el.evaluate((e) => {
    const r = e.getBoundingClientRect();
    let left = r.left, right = r.right;
    e.querySelectorAll('.katex-html > *').forEach((k) => { const b = k.getBoundingClientRect(); if (b.width) { left = Math.min(left, b.left); right = Math.max(right, b.right); } });
    const t = e.querySelector('.katex-tag, .tag').getBoundingClientRect();
    return { x: left, y: r.top, w: right - left, h: r.height, tagMid: (t.top + t.bottom) / 2 - r.top };
  });
  const file = path.join(crops, `d${d.i}.png`);
  await page.screenshot({ path: file, clip: { x: g.x - PAD, y: g.y - PAD, width: g.w + 2 * PAD, height: g.h + 2 * PAD } });
  const tag = pdf.tags[d.nums[0]];
  let crop = null;
  if (tag) {
    const [pg, , y0, , y1] = tag;
    const mid = ((y0 + y1) / 2) * px;
    crop = { page: pg, x: TEXT[0], y: Math.max(0, mid - g.tagMid - PAD - 24), w: TEXT[1] - TEXT[0], h: g.h + 2 * PAD + 48 };
  } else missing.push(d.nums.join(', '));
  rows.push({ ...d, file, w: g.w + 2 * PAD, h: g.h + 2 * PAD, crop });
}

const bySec = new Map();
rows.forEach((r) => { if (!bySec.has(r.sec)) bySec.set(r.sec, []); bySec.get(r.sec).push(r); });
const written = [];
for (const [sec, list] of bySec) {
  for (let k = 0; k * PER_SHEET < list.length; k++) {
    const part = list.slice(k * PER_SHEET, (k + 1) * PER_SHEET);
    const pageImg = (n) => pathToFileURL(path.join(f8, 'pages', `p-${String(n).padStart(String(pdf.pages).length, '0')}.png`)).href;
    const body = part.map((r) => {
      const left = r.crop
        ? `<div class="pdf" style="width:${r.crop.w}px;height:${r.crop.h}px;background:url('${pageImg(r.crop.page)}') -${r.crop.x}px -${r.crop.y}px no-repeat"></div>`
        : '<div class="pdf none">number not found in the PDF</div>';
      return `<tr><th>(${r.nums.join(')<br>(')})</th><td>${left}</td><td><img src="${pathToFileURL(r.file).href}"></td></tr>`;
    }).join('');
    const html = `<!doctype html><meta charset="utf-8"><style>
      body { margin: 12px; font: 13px system-ui, sans-serif; background: #fff; }
      h1 { font-size: 15px; margin: 0 0 8px; } table { border-collapse: collapse; }
      th { vertical-align: top; text-align: left; padding: 6px 10px 6px 0; color: #555; font-weight: normal; white-space: nowrap; }
      td { vertical-align: top; padding: 6px 8px; border-top: 1px solid #ddd; }
      td:nth-child(2) { border-right: 1px solid #ddd; } .none { color: #b00; width: 400px; }
    </style><h1>F8 contact sheet: section ${part[0].secnum} (${k + 1}); left the PDF, right the reader</h1><table>${body}</table>`;
    const htmlFile = path.join(sheets, `${sec.replace(/[^\w.-]/g, '_')}-${k + 1}.html`);
    fs.writeFileSync(htmlFile, html);
    const p2 = await browser.newPage({ viewport: { width: 1600, height: 800 } });
    await p2.goto(pathToFileURL(htmlFile).href);
    await p2.waitForLoadState('load');
    const out = htmlFile.replace(/\.html$/, '.png');
    await p2.screenshot({ path: out, fullPage: true });
    await p2.close();
    written.push(out);
  }
}
await browser.close();
console.log(`${rows.length} displays on ${written.length} sheets in ${sheets}`);
if (missing.length) console.log(`numbers not found in the PDF: ${missing.join('; ')}`);
