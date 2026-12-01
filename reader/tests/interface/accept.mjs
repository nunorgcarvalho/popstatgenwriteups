// The interface's acceptance run (design 10.1, task T3), on the fixture site, opened from disk.
//
//   node reader/tests/fixture/build.mjs [SITE]
//   node reader/tests/interface/accept.mjs [SITE]
//
// Covers each row of the table in 5.3 except the status marker, each behavior of 5.4, headings
// clearing the top bar, current-section tracking, themes, narrow windows, display fitting, the
// view menu, addresses, keys, and that strings.js holds every interface phrase. Prints one line
// per check and exits 1 if any fails.

import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const readerDir = path.resolve(here, '..', '..');
const require = createRequire(path.join(readerDir, 'package.json'));
const { chromium } = require('playwright');

const user = os.userInfo().username;
const site = path.resolve(process.argv[2] || path.join('/n/scratch/users', user[0], user, 'psgw_reader', 'fixture'));
const url = pathToFileURL(path.join(site, 'index.html')).href;

const results = [];
async function check(name, fn) {
  try {
    await fn();
    results.push([true, name]);
    console.log('PASS  ' + name);
  } catch (e) {
    results.push([false, name]);
    console.log('FAIL  ' + name + '\n        ' + String(e && e.message || e).split('\n')[0]);
  }
}
function assert(cond, msg) { if (!cond) throw new Error(msg || 'assertion failed'); }
const esc = (id) => id.replace(/([:.])/g, '\\$1');

const browser = await chromium.launch();
const pageErrors = [];

async function open(opts = {}) {
  const ctx = await browser.newContext({
    viewport: { width: opts.width || 1600, height: opts.height || 1000 },
    colorScheme: opts.scheme || 'light',
    hasTouch: !!opts.touch,
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  page.on('pageerror', (e) => pageErrors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') pageErrors.push(m.text()); });
  await page.goto(url + (opts.hash || ''));
  await page.waitForSelector('html.reader-ready');
  return page;
}

// Move the pointer away, wait for previews to close.
async function rest(page) {
  await page.mouse.move(5, 500);
  await page.waitForFunction(() => document.querySelectorAll('.preview').length === 0, null, { timeout: 2000 });
}
async function hoverPreview(page, selector) {
  await rest(page);
  const target = page.locator(selector).first();
  await target.evaluate((n) => n.scrollIntoView({ block: 'center' }));
  // Point at the middle of the element, as a reader would, and check that it is what is there.
  const b = await target.boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  const hit = await target.evaluate((n, [px, py]) => n.contains(document.elementFromPoint(px, py)), [x, y]);
  if (!hit) throw new Error('something covers ' + selector);
  await page.mouse.move(x, y, { steps: 2 });
  await page.waitForSelector('.preview', { timeout: 2000 });
  return page.locator('.preview').last();
}
async function clearCards(page) {
  await page.evaluate(() => window.reader.cards.clear());
}
const cardKeys = (page) => page.evaluate(() => [...document.querySelectorAll('.cards-feed > .card')].map((c) => c.dataset.key));
const cardTitle = (page, key) => page.locator(`.card[data-key="${key}"] .card-title`).innerText();

try {
  let page = await open();

  // ---- 5.3: what can be pointed at ------------------------------------------------------------
  await check('5.3 equation reference: hover previews the display; click pins it', async () => {
    const pv = await hoverPreview(page, 'a[data-ref="eq:allele-freq"]');
    assert(await pv.getAttribute('data-kind') === 'equation', 'preview kind');
    assert(await pv.locator('.display[data-clone-of="eq:allele-freq"] .katex-display').count() === 1, 'preview holds the display');
    await page.click('a[data-ref="eq:allele-freq"]');
    assert((await cardKeys(page))[0] === 'eq:allele-freq', 'card on top');
    assert(await cardTitle(page, 'eq:allele-freq') === 'Equation (1.1)', 'card title');
    assert(await page.locator('.card[data-key="eq:allele-freq"] .card-body .katex-display').count() === 1, 'card shows the display');
  });

  await check('5.3 equation reference inside math, to one line of a multi-line display', async () => {
    const pv = await hoverPreview(page, '#eq\\:sigma-g [data-ref="eq:var-g"]');
    assert(await pv.locator('.hl-line[data-clone-of="eq:var-g"]').count() === 1, 'the referenced line is marked');
    await page.click('#eq\\:sigma-g [data-ref="eq:var-g"]');
    assert(await cardTitle(page, 'eq:var-g') === 'Equation (1.5)', 'card title names the line');
  });

  await check('5.3 section reference: hover shows the heading and its place in the outline; click navigates', async () => {
    const pv = await hoverPreview(page, 'a[data-ref="sec:variance"]');
    assert((await pv.locator('.pv-heading').innerText()).includes('1.2.1'), 'heading');
    const crumbs = await pv.locator('.pv-crumb').allInnerTexts();
    assert(crumbs.length === 2 && crumbs[0].startsWith('1') && crumbs[1].startsWith('1.2'), 'path: ' + crumbs.join(' / '));
    const before = (await cardKeys(page)).length;
    await page.click('a[data-ref="sec:variance"]');
    const top = await page.evaluate(() => document.querySelector('#sec\\:variance > h4').getBoundingClientRect().top);
    const bar = await page.evaluate(() => document.getElementById('topbar').getBoundingClientRect().bottom);
    assert(top >= bar && top < bar + 40, `heading at ${top}, bar ends at ${bar}`);
    assert((await cardKeys(page)).length === before, 'no card for a section');
  });

  await check('5.3 figure reference: hover previews the figure with its caption; click pins it', async () => {
    const pv = await hoverPreview(page, 'a[data-ref="fig:pedigree"]');
    assert(await pv.locator('svg').count() === 1 && await pv.locator('figcaption').count() === 1, 'figure and caption');
    await page.click('a[data-ref="fig:pedigree"]');
    assert(await cardTitle(page, 'fig:pedigree') === 'Figure 1', 'title');
    assert(await page.locator('.card[data-key="fig:pedigree"] figcaption').count() === 1, 'caption in card');
  });

  await check('5.3 table reference: hover previews the table with its caption; click pins it', async () => {
    const pv = await hoverPreview(page, '#sec\\:relatives > p a[data-ref="tab:kinship"]');
    assert(await pv.locator('table').count() === 1 && await pv.locator('figcaption').count() === 1, 'table and caption');
    await page.click('#sec\\:relatives > p a[data-ref="tab:kinship"]');
    assert(await cardTitle(page, 'tab:kinship') === 'Table 1', 'title');
  });

  await check('5.3 assumption id: hover shows the complete box; click pins box with id and name as title', async () => {
    const pv = await hoverPreview(page, '#sec\\:values a[data-ref="assumption.HWE"]');
    for (const part of ['.box-head', '.box-body', '.box-related', '.display']) {
      assert(await pv.locator(part).count() >= 1, 'preview lacks ' + part);
    }
    await page.click('#sec\\:values a[data-ref="assumption.HWE"]');
    assert(await cardTitle(page, 'assumption.HWE') === '[HWE] Hardy–Weinberg proportions', 'title: ' + await cardTitle(page, 'assumption.HWE'));
    assert(await page.locator('.card[data-key="assumption.HWE"] .box-body .display').count() === 1, 'box body with its equation');
  });

  await check('5.3 approximation id: the box with its justification', async () => {
    const pv = await hoverPreview(page, '#sec\\:relatives a[data-ref="approximation.Many-variants"]');
    assert(await pv.locator('.box-justification').count() === 1, 'justification');
    await page.click('#sec\\:relatives a[data-ref="approximation.Many-variants"]');
    assert(await cardTitle(page, 'approximation.Many-variants') === '[Many-variants] Infinitesimal limit', 'title');
  });

  await check('5.3 citation: hover previews the reference entry; click pins it', async () => {
    const pv = await hoverPreview(page, '#sec\\:relatives a[data-ref="cite:wright1922"]');
    assert((await pv.innerText()).includes('Coefficients of inbreeding'), 'entry text');
    await page.click('#sec\\:relatives a[data-ref="cite:wright1922"]');
    assert(await cardTitle(page, 'cite:wright1922') === '[2]', 'title');
  });

  await check('5.3 symbol in a formula: hover shows name and definition; click pins the glossary entry', async () => {
    const sel = '#eq\\:cov-rel [data-gloss="kinship"]';
    const pv = await hoverPreview(page, sel);
    const t = await pv.innerText();
    assert(t.includes('kinship coefficient') && t.includes('identical by descent'), 'name and definition');
    await page.click(sel);
    assert((await cardKeys(page))[0] === 'gloss:kinship', 'glossary card on top');
    assert((await cardTitle(page, 'gloss:kinship')).includes('kinship coefficient'), 'title');
  });

  await check('5.3 symbol inside inline math and inside a box', async () => {
    const pv = await hoverPreview(page, '#assumption\\.Unlinked .math [data-gloss="std-genotype"]');
    assert((await pv.innerText()).includes('standardized genotype'), 'inline symbol in a box');
  });

  await check('5.3 term in prose: hover shows the definition; click pins the entry; repeats in a section are inert', async () => {
    const pv = await hoverPreview(page, '#sec\\:remarks .term[data-gloss="std-genotype"]');
    assert((await pv.innerText()).includes('centered on its mean'), 'definition');
    await page.click('#sec\\:remarks .term[data-gloss="std-genotype"]');
    assert((await cardKeys(page))[0] === 'gloss:std-genotype', 'card');
    // The kinship coefficient appears three times in the prose of section 2: only its home is marked.
    const terms = page.locator('#sec\\:relatives > p .term[data-gloss="kinship"]');
    assert(await terms.count() === 3, 'fixture has three occurrences');
    await rest(page);
    await terms.nth(2).hover();
    await page.waitForTimeout(600);
    assert(await page.locator('.preview').count() === 0, 'a repeated term previews nothing');
    const ul = await terms.nth(2).evaluate((n) => getComputedStyle(n).textDecorationLine);
    assert(ul === 'none', 'repeated term is not underlined');
  });

  await check('5.3 the number beside a display does not preview itself; clicking it copies a link', async () => {
    await clearCards(page);
    await rest(page);
    const tag = page.locator('#eq\\:allele-freq').locator('.katex-tag, .tag');
    await tag.evaluate((n) => n.scrollIntoView({ block: 'center' }));
    await tag.hover();
    await page.waitForTimeout(700);
    assert(await page.locator('.preview').count() === 0, 'no preview on the number');
    await tag.click();
    const link = await page.evaluate(() => window.reader.lastCopiedLink);
    assert(link && link.endsWith('#eq:allele-freq'), 'link ' + link);
    assert((await cardKeys(page)).length === 0, 'no card');
    assert(await page.locator('.toast.shown').count() === 1, 'confirmation shown');
    // A numbered line of a multi-line display copies its own address.
    const lineTag = page.locator('#eq\\:var-g');
    await lineTag.evaluate((n) => n.scrollIntoView({ block: 'center' }));
    const lb = await lineTag.boundingBox();
    await page.mouse.click(lb.x + lb.width / 2, lb.y + lb.height / 2);
    assert((await page.evaluate(() => window.reader.lastCopiedLink)).endsWith('#eq:var-g'), 'line link');
  });

  // ---- 5.4: previews and cards ----------------------------------------------------------------
  await check('5.4 reopening promotes the card and flashes it; never two cards for one object', async () => {
    await clearCards(page);
    await page.click('a[data-ref="eq:allele-freq"]');
    await page.click('#sec\\:values a[data-ref="assumption.HWE"]');
    assert((await cardKeys(page)).join() === 'assumption.HWE,eq:allele-freq', 'order before');
    await page.evaluate(() => document.querySelectorAll('.card').forEach((c) => c.classList.remove('flash')));
    await page.click('#sec\\:values a[data-ref="eq:allele-freq"]');
    const keys = await cardKeys(page);
    assert(keys.join() === 'eq:allele-freq,assumption.HWE', 'order after: ' + keys.join());
    assert(await page.locator('.card[data-key="eq:allele-freq"].flash').count() === 1, 'flashed');
  });

  await check('5.4 card title navigates to the object; back control and browser Back return', async () => {
    await page.evaluate(() => window.scrollTo(0, document.getElementById('sec:remarks').offsetTop));
    await page.waitForTimeout(100);
    const y0 = await page.evaluate(() => window.scrollY);
    const depth0 = await page.evaluate(() => (history.state && history.state.depth) || 0);
    await page.click('.card[data-key="assumption.HWE"] .card-title');
    const box = await page.evaluate(() => {
      const r = document.getElementById('assumption.HWE').getBoundingClientRect();
      return { top: r.top, bottom: r.bottom, bar: document.getElementById('topbar').getBoundingClientRect().bottom, h: innerHeight };
    });
    assert(box.top >= box.bar && box.bottom <= box.h, 'box in view');
    assert(await page.locator('#assumption\\.HWE.flash-target').count() === 1, 'target flashed');
    assert(await page.locator('.back-pill.shown').count() === 1, 'back control shown');
    await page.click('.back-pill');
    await page.waitForFunction((y) => Math.abs(window.scrollY - y) < 2, y0, { timeout: 2000 });
    assert(await page.evaluate(() => (history.state && history.state.depth) || 0) === depth0, 'back to the same history entry');
    assert(await page.locator('.back-pill.shown').count() === (depth0 > 0 ? 1 : 0), 'back control as before the jump');
    // The browser's Back button does the same.
    await page.click('.card[data-key="eq:allele-freq"] .card-title');
    await page.goBack();
    await page.waitForFunction((y) => Math.abs(window.scrollY - y) < 2, y0, { timeout: 2000 });
  });

  await check('5.4 a glossary card title leads to the introducing occurrence', async () => {
    await page.click('#eq\\:cov-rel [data-gloss="kinship"]');
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.click('.card[data-key="gloss:kinship"] .card-title');
    const inView = await page.evaluate(() => {
      const r = document.querySelector('.term.home[data-gloss="kinship"]').getBoundingClientRect();
      return r.top > document.getElementById('topbar').getBoundingClientRect().bottom && r.bottom < innerHeight;
    });
    assert(inView, 'home term in view');
  });

  await check('5.4 close removes one card; clear all removes every card', async () => {
    const n = (await cardKeys(page)).length;
    await page.click('.card[data-key="assumption.HWE"] .card-close');
    assert((await cardKeys(page)).length === n - 1 && !(await cardKeys(page)).includes('assumption.HWE'), 'closed');
    await page.click('.cards-clear');
    assert((await cardKeys(page)).length === 0, 'cleared');
  });

  await check('5.4 previews and cards are live: a reference in a card previews and pins; previews nest', async () => {
    await page.click('#sec\\:values a[data-ref="assumption.HWE"]');
    const inCard = '.card[data-key="assumption.HWE"] a[data-ref="assumption.Unlinked"]';
    const pv = await hoverPreview(page, inCard);
    assert(await pv.getAttribute('data-kind') === 'box', 'preview from a card');
    // Into the preview, onto a symbol inside it: a second preview opens beside the first.
    await page.hover('.preview [data-clone-of="assumption.Unlinked"] .math [data-gloss="std-genotype"]');
    await page.waitForFunction(() => document.querySelectorAll('.preview').length === 2, null, { timeout: 2000 });
    assert(await page.locator('.preview[data-level="1"][data-kind="gloss"]').count() === 1, 'nested glossary preview');
    await page.click('.preview[data-level="1"]', { position: { x: 5, y: 5 } }).catch(() => {});
    await page.click('.preview [data-clone-of="assumption.Unlinked"] .math [data-gloss="std-genotype"]');
    assert((await cardKeys(page))[0] === 'gloss:std-genotype', 'pinned from inside a preview');
    assert(await page.locator('.preview').count() === 0, 'previews closed after pinning');
    // A related entry in a glossary card is itself live.
    await page.click('.card[data-key="gloss:std-genotype"] .g-rel[data-gloss="genotype"]');
    assert((await cardKeys(page))[0] === 'gloss:genotype', 'related entry pinned');
  });

  await check('5.4 a preview leaves when the pointer does', async () => {
    await hoverPreview(page, 'a[data-ref="eq:std"]');
    await page.mouse.move(5, 500);
    await page.waitForTimeout(500);
    assert(await page.locator('.preview').count() === 0, 'closed');
  });

  await check('5.4 Esc closes the preview, then the top card', async () => {
    await hoverPreview(page, 'a[data-ref="eq:std"]');
    await page.keyboard.press('Escape');
    assert(await page.locator('.preview').count() === 0, 'preview closed');
    const n = (await cardKeys(page)).length;
    await page.keyboard.press('Escape');
    assert((await cardKeys(page)).length === n - 1, 'top card closed');
  });

  await check('a figure opens enlarged on click; a click or Esc closes it', async () => {
    const fig = page.locator('#fig\\:pedigree > svg');
    await fig.evaluate((n) => n.scrollIntoView({ block: 'center' }));
    await fig.click();
    assert(await page.locator('.lightbox svg').count() === 1, 'enlarged');
    await page.keyboard.press('Escape');
    assert(await page.locator('.lightbox').count() === 0, 'closed by Esc');
    await fig.click();
    await page.click('.lightbox');
    assert(await page.locator('.lightbox').count() === 0, 'closed by click');
  });

  await check('back control: hidden on arrival, shown after a jump, hidden again on return', async () => {
    const p = await open();
    assert(await p.locator('.back-pill.shown').count() === 0, 'hidden on arrival');
    await p.click('#sec\\:about a[data-ref="cite:fisher1918"]');
    await p.click('.card[data-key="cite:fisher1918"] .card-title');
    assert(await p.locator('.back-pill.shown').count() === 1, 'shown after the jump');
    await p.click('.back-pill');
    await p.waitForFunction(() => window.scrollY < 2, null, { timeout: 2000 });
    assert(await p.locator('.back-pill.shown').count() === 0, 'hidden on return');
    await p.context().close();
  });

  // ---- outline, headings, keys ------------------------------------------------------------------
  await check('headings clear the top bar after every outline click', async () => {
    const ids = await page.evaluate(() => [...document.querySelectorAll('.o-link')].map((a) => a.dataset.section));
    for (const id of ids) {
      // Subsections of a closed top-level section are hidden: open it by its parent first.
      await page.evaluate((i) => {
        const li = document.querySelector(`.o-link[data-section="${i}"]`).closest('.o-item[data-level="2"]');
        if (li) li.classList.add('open');
      }, id);
      await page.click(`.o-link[data-section="${id}"]`);
      const r = await page.evaluate((i) => {
        const h = document.getElementById(i).querySelector(':scope > h2, :scope > h3, :scope > h4');
        return { top: h.getBoundingClientRect().top, bar: document.getElementById('topbar').getBoundingClientRect().bottom };
      }, id);
      assert(r.top >= r.bar && r.top < r.bar + 40, `${id}: heading at ${r.top}, bar ends at ${r.bar}`);
    }
  });

  await check('outline follows the reading position and keeps the current item open and in view', async () => {
    await page.evaluate(() => document.getElementById('sec:wide').scrollIntoView());
    await page.mouse.wheel(0, 1);
    await page.waitForTimeout(150);
    const state = await page.evaluate(() => ({
      current: document.querySelector('.o-item.current > .o-link').dataset.section,
      open: [...document.querySelectorAll('.o-item.open > .o-link')].map((a) => a.dataset.section),
      path: [...document.querySelectorAll('.o-item.on-path > .o-link')].map((a) => a.dataset.section),
    }));
    assert(state.current === 'sec:wide', 'current ' + state.current);
    assert(state.open.join() === 'sec:relatives', 'open ' + state.open.join());
    assert(state.path.join() === 'sec:relatives', 'path ' + state.path.join());
    const visible = await page.evaluate(() => {
      const a = document.querySelector('.o-item.current > .o-link').getBoundingClientRect();
      const s = document.querySelector('.outline-scroll').getBoundingClientRect();
      return a.height > 0 && a.top >= s.top && a.bottom <= s.bottom;
    });
    assert(visible, 'current item visible');
  });

  await check('keys [ and ] step to the previous and next section', async () => {
    await page.click('.o-link[data-section="sec:relatives"]');
    await page.keyboard.press(']');
    await page.waitForTimeout(100);
    assert(await page.evaluate(() => window.reader.outline.current()) === 'sec:wide', 'next');
    await page.keyboard.press('[');
    await page.waitForTimeout(100);
    assert(await page.evaluate(() => window.reader.outline.current()) === 'sec:relatives', 'previous');
  });

  // ---- display fitting (4.5) ----------------------------------------------------------------------
  async function overlaps(p, scope) {
    return p.evaluate((sc) => {
      const bad = [];
      document.querySelectorAll(sc + ' .display').forEach((d) => {
        const html = d.querySelector('.katex-display > .katex > .katex-html');
        const tag = html && html.querySelector(':scope > .katex-tag, :scope > .tag');
        if (!tag) return;
        const t = tag.getBoundingClientRect();
        let right = -Infinity;
        html.querySelectorAll(':scope > .katex-base, :scope > .base').forEach((b) => { right = Math.max(right, b.getBoundingClientRect().right); });
        if (right > t.left + 0.5 && !d.classList.contains('fit-scroll')) bad.push((d.id || d.querySelector('[id]')?.id) + ` (${Math.round(right - t.left)} px)`);
      });
      return bad;
    }, scope);
  }
  await check('display fitting: wide displays extend, then scale to no less than 80 %, then scroll', async () => {
    const st = await page.evaluate(() => Object.fromEntries(['eq:wide-gutter', 'eq:wide-scale', 'eq:wide-scroll'].map((id) => {
      const d = document.getElementById(id);
      const k = d.querySelector('.katex-display > .katex');
      return [id, { cls: d.className, size: k.style.fontSize, gutter: d.getBoundingClientRect().right - document.getElementById('article').getBoundingClientRect().right }];
    })));
    assert(!/fit-scroll/.test(st['eq:wide-gutter'].cls), 'first does not scroll');
    assert(/fit-extend/.test(st['eq:wide-scale'].cls), 'second extends into the gutter');
    assert(/fit-scroll/.test(st['eq:wide-scroll'].cls) && parseFloat(st['eq:wide-scroll'].size) === 80, 'third scrolls at 80 %: ' + JSON.stringify(st['eq:wide-scroll']));
    const bad = await overlaps(page, '#article');
    assert(bad.length === 0, 'formula runs into its number: ' + bad.join(', '));
  });

  await check('display fitting in cards: no formula runs into its number, floor 70 %', async () => {
    await clearCards(page);
    for (const id of ['eq:wide-scale', 'eq:app-cov', 'eq:wide-gutter']) {
      await page.click(`a[data-ref="${id}"], #article [data-ref="${id}"]`).catch(async () => {
        await page.evaluate((i) => window.reader.cards.pin(window.reader.objectOf(document.getElementById(i))), id);
      });
      if (!(await cardKeys(page)).includes(id)) {
        await page.evaluate((i) => window.reader.cards.pin(window.reader.objectOf(document.getElementById(i))), id);
      }
    }
    const bad = await overlaps(page, '.cards');
    assert(bad.length === 0, bad.join(', '));
    const sizes = await page.evaluate(() => [...document.querySelectorAll('.card .katex-display > .katex')].map((k) => parseFloat(k.style.fontSize || '100')));
    assert(sizes.every((s) => s >= 70), 'sizes ' + sizes.join());
  });

  // ---- view menu, themes, notes, revisions ---------------------------------------------------------
  await check('view menu: author notes and tracked changes switch, and the choice is remembered', async () => {
    await page.click('.tb-view');
    await page.click('.seg[data-pref="notes"] [data-value="hidden"]');
    assert(await page.locator('#article .note.todo').evaluate((n) => getComputedStyle(n).display) === 'none', 'notes hidden');
    await page.click('.seg[data-pref="changes"] [data-value="accepted"]');
    assert(await page.locator('#article del.rev').evaluate((n) => getComputedStyle(n).display) === 'none', 'removal gone');
    assert(await page.locator('#article div.rev-del').evaluate((n) => getComputedStyle(n).display) === 'none', 'removed block gone');
    await page.reload();
    await page.waitForSelector('html.reader-ready');
    assert(await page.evaluate(() => document.documentElement.dataset.notes) === 'hidden', 'remembered');
    await page.click('.tb-view');
    await page.click('.seg[data-pref="notes"] [data-value="shown"]');
    await page.click('.seg[data-pref="changes"] [data-value="marked"]');
    assert(await page.locator('#article del.rev').evaluate((n) => getComputedStyle(n).display) !== 'none', 'removal back');
    await page.keyboard.press('Escape');
    assert(await page.locator('.view-menu').isHidden(), 'menu closes on Esc');
  });

  await check('view menu: glossary underlines first / all / none', async () => {
    const repeated = page.locator('#sec\\:relatives > p .term[data-gloss="kinship"]').nth(2);
    await page.click('.tb-view');
    await page.click('.seg[data-pref="underlines"] [data-value="all"]');
    assert(await repeated.evaluate((n) => getComputedStyle(n).textDecorationLine) === 'underline', 'all');
    await page.click('.seg[data-pref="underlines"] [data-value="none"]');
    const first = page.locator('#sec\\:remarks .term[data-gloss="std-genotype"]');
    assert(await first.evaluate((n) => getComputedStyle(n).textDecorationLine) === 'none', 'none');
    assert(await page.evaluate(() => window.reader.termActive(document.querySelector('#sec\\:remarks .term[data-gloss="std-genotype"]'))) === false, 'inert');
    await page.click('.seg[data-pref="underlines"] [data-value="first"]');
    await page.keyboard.press('Escape');
  });

  await check('themes: system dark, then light and dark set in the menu', async () => {
    const dark = await open({ scheme: 'dark' });
    const bg = await dark.evaluate(() => getComputedStyle(document.body).backgroundColor);
    assert(bg === 'rgb(22, 23, 25)', 'system dark: ' + bg);
    await dark.click('.tb-view');
    await dark.click('.seg[data-pref="theme"] [data-value="light"]');
    assert(await dark.evaluate(() => getComputedStyle(document.body).backgroundColor) === 'rgb(252, 251, 248)', 'light');
    await dark.click('.seg[data-pref="theme"] [data-value="dark"]');
    assert(await dark.evaluate(() => document.documentElement.dataset.theme) === 'dark', 'dark set');
    await dark.click('.seg[data-pref="theme"] [data-value="system"]');
    await dark.context().close();
  });

  // ---- narrow windows -----------------------------------------------------------------------------
  await check('narrow window (1000 px): cards become a drawer that opens on pinning', async () => {
    const p = await open({ width: 1000 });
    assert(await p.evaluate(() => document.getElementById('cards').getBoundingClientRect().left >= innerWidth - 1), 'drawer hidden');
    await p.click('a[data-ref="eq:allele-freq"]');
    await p.waitForTimeout(300);
    assert(await p.evaluate(() => document.documentElement.classList.contains('cards-open')), 'opened');
    assert(await p.evaluate(() => document.getElementById('cards').getBoundingClientRect().right <= innerWidth + 1), 'drawer on screen');
    await p.click('.cards-hide');
    assert(await p.locator('.tb-cards').isVisible(), 'cards button with count');
    assert((await p.locator('.tb-count').innerText()) === '1', 'count');
    await p.click('.tb-cards');
    assert(await p.evaluate(() => document.documentElement.classList.contains('cards-open')), 'reopened by button');
    await p.context().close();
  });

  await check('narrow window (700 px): the outline is behind a button', async () => {
    const p = await open({ width: 700 });
    assert(await p.locator('.tb-outline').isVisible(), 'button');
    assert(await p.evaluate(() => document.getElementById('outline').getBoundingClientRect().right <= 0), 'outline hidden');
    await p.click('.tb-outline');
    await p.waitForTimeout(300);
    assert(await p.evaluate(() => document.getElementById('outline').getBoundingClientRect().left >= -1), 'outline shown');
    await p.click('.o-link[data-section="sec:remarks"]');
    assert(!(await p.evaluate(() => document.documentElement.classList.contains('outline-open'))), 'closes after choosing');
    const top = await p.evaluate(() => document.querySelector('#sec\\:remarks > h2').getBoundingClientRect().top);
    assert(top >= 42 && top < 90, 'heading clears the bar: ' + top);
    await p.context().close();
  });

  await check('touch: no hover; a tap pins the card', async () => {
    const p = await open({ width: 1000, touch: true });
    await p.locator('a[data-ref="eq:allele-freq"]').scrollIntoViewIfNeeded();
    await p.tap('a[data-ref="eq:allele-freq"]');
    await p.waitForTimeout(400);
    assert(await p.locator('.preview').count() === 0, 'no preview');
    assert(await p.locator('.card[data-key="eq:allele-freq"]').count() === 1, 'pinned');
    await p.context().close();
  });

  // ---- addresses ------------------------------------------------------------------------------------
  await check('addresses: #<label> scrolls to the object; #<label>?card also opens its card', async () => {
    const p = await open({ hash: '#eq:var-g?card' });
    await p.waitForSelector('.card[data-key="eq:var-g"]');
    const r = await p.evaluate(() => document.getElementById('eq:var-g').getBoundingClientRect().top);
    assert(r > 42 && r < 1000, 'in view: ' + r);
    await p.goto(url + '#sec:remarks');
    await p.waitForSelector('html.reader-ready');
    await p.waitForTimeout(100);
    const top = await p.evaluate(() => document.querySelector('#sec\\:remarks > h2').getBoundingClientRect().top);
    assert(top >= 42 && top < 80, 'section heading clears the bar: ' + top);
    await p.context().close();
  });

  // ---- strings.js holds every interface phrase -----------------------------------------------------
  await check('strings.js holds every interface phrase on screen', async () => {
    const p = await open();
    await p.click('a[data-ref="eq:allele-freq"]');
    await p.click('#sec\\:values a[data-ref="assumption.HWE"]');
    await p.click('#sec\\:values .math [data-gloss="effect"]');
    await p.click('.card[data-key="eq:allele-freq"] .card-title');
    await p.locator('#eq\\:allele-freq').locator('.katex-tag, .tag').click();
    await p.click('.tb-view');
    const bad = await p.evaluate(() => {
      const S = window.PSGW_STRINGS;
      const values = new Set(Object.values(S));
      const patterns = Object.values(S).filter((v) => /\{\w+\}/.test(v))
        .map((v) => new RegExp('^' + v.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\\?\{\w+\\?\}/g, '.+') + '$'));
      const known = (t) => values.has(t) || patterns.some((re) => re.test(t));
      const out = [];
      // Interface words: everything outside the article and outside copies of its content.
      const chrome = document.querySelectorAll('#topbar, .view-menu, #cards, .floaters');
      const isContent = (n) => n.closest('.tb-title, .card-body, .g-title, .card-title-text');
      for (const root of chrome) {
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          const t = n.textContent.trim();
          if (!t || !/[A-Za-z]/.test(t) || isContent(n.parentElement)) continue;
          const host = n.parentElement.closest('.card-title');
          const full = host && !host.querySelector('.card-title-text') ? host.textContent.trim() : t;
          if (!known(full)) out.push(full);
        }
        root.querySelectorAll('[aria-label], [title]').forEach((e) => {
          for (const a of ['aria-label', 'title']) {
            const v = e.getAttribute(a);
            if (v && !known(v)) out.push(a + '=' + v);
          }
        });
      }
      return out;
    });
    assert(bad.length === 0, 'not in strings.js: ' + JSON.stringify(bad));
    await p.context().close();
  });

  await check('no script errors on any page', async () => {
    assert(pageErrors.length === 0, pageErrors.join(' | '));
  });
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r[0]).length;
console.log(`\n${results.length - failed} passed, ${failed} failed (${url})`);
process.exit(failed ? 1 : 0);
