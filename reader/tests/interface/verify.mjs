// The verification layer's acceptance run (design 10.1, task T6), on three sites built from the
// synthetic document tests/fixtures/verify/verify.tex with the synthetic bundles of
// tests/verify_bundles.py (`make test-verify` builds them):
//
//   node reader/tests/interface/verify.mjs SITES_DIR [SHOTS_DIR]
//
// SITES_DIR holds full/, toy/ and plan/. Checks that every state of design 8.3 renders its marker
// and its card (a screenshot of each goes to SHOTS_DIR), that a toy bundle shows nothing as
// confirmed, and that a plan-only bundle shows every card in its not-yet-run form. Prints one
// line per check and exits 1 if any fails.

import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const readerDir = path.resolve(here, '..', '..');
const require = createRequire(path.join(readerDir, 'package.json'));
const { chromium } = require('playwright');

const user = os.userInfo().username;
const scratch = path.join('/n/scratch/users', user[0], user, 'psgw_reader');
const sites = path.resolve(process.argv[2] || path.join(scratch, 'verify'));
const shots = path.resolve(process.argv[3] || path.join(scratch, 'shots', 'verify'));
fs.mkdirSync(shots, { recursive: true });
const urlOf = (name) => pathToFileURL(path.join(sites, name, 'index.html')).href;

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

const browser = await chromium.launch();
const pageErrors = [];

async function open(site, opts = {}) {
  const ctx = await browser.newContext({
    viewport: { width: opts.width || 1600, height: opts.height || 1000 },
    colorScheme: opts.scheme || 'light',
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
  page.on('pageerror', (e) => pageErrors.push(site + ': ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') pageErrors.push(site + ': ' + m.text()); });
  await page.goto(urlOf(site) + (opts.hash || ''));
  await page.waitForSelector('html.reader-ready');
  await page.waitForTimeout(150);
  return page;
}

// The place of an item, and its marker.
const placeOf = (page, id) => page.evaluate((i) => window.reader.data.verification.items[i].place, id);
async function marker(page, id) {
  const pid = await placeOf(page, id);
  return page.locator(`.vmark[data-place="${pid}"]`);
}
// Open an item's card from its marker; return the card and wait for its data.
async function openCard(page, id) {
  await page.evaluate(() => window.reader.cards.clear());
  const m = await marker(page, id);
  await m.evaluate((n) => n.scrollIntoView({ block: 'center' }));
  await m.click();
  const card = page.locator('.cards-feed > .card').first();
  await card.locator(`.vitem[data-item="${id}"]`).waitFor();
  const it = card.locator(`.vitem[data-item="${id}"]`);
  if (!(await it.evaluate((d) => d.open))) await it.locator('> summary').click();
  await it.locator('.vbody > .vblock').last().waitFor();
  return { card, it };
}
async function shotCard(card, name) {
  await card.evaluate((c) => { c.closest('.cards').scrollTop = 0; });
  await card.screenshot({ path: path.join(shots, name + '.png') });
}

// What each item of the synthetic bundle must show in the full (evidential) site: marker state,
// the shape it is drawn with, and the item's state line.
const S = await (async () => {
  const p = await open('full');
  const s = await p.evaluate(() => window.PSGW_STRINGS);
  await p.context().close();
  return s;
})();
const fill = (k, v) => S[k].replace(/\{(\w+)\}/g, (_, x) => v[x]);
const FULL = [
  // item, marker state at its place, glyph selector, state line
  ['claim:eq:v-one', 'confirmed', 'circle.g-fill', fill('v_confirmed', { evidence: S.vmw_simulation })],
  ['claim:eq:v-row-a', 'partly', 'path.g-part', fill('v_partly', { consistent: 1, expected: 2 })],
  ['claim:eq:v-row-b', 'inconclusive', 'circle.g-part', S.v_inconclusiveMore],
  ['claim:Q-unbiased', 'not_run', 'circle.g-line', S.v_not_run],
  ['claim:Q-variance', 'discrepancy', 'path.g-fill', S.v_discrepancy],
  ['claim:tab:v', 'error', 'path.g-stroke', S.v_error],
  ['claim:Q-weights', 'not_checkable', 'path.g-stroke', S.v_not_checkable],
  ['definition:eq:v-def', 'definition', 'path.g-line', S.v_definition],
  ['claim:Q-added', 'not_run', 'circle.g-clock', fill('v_stale', { line: S.v_not_run })],
  ['assumption:Synth-A', 'as_expected', 'rect.g-fill', fill('v_asExpectedIntended', { holds: 1, intended: 1 })],
  ['assumption:Synth-B', 'attention', 'path.g-fill', fill('v_attention', { what: S.va_unexpected_violation })],
  ['assumption:Synth-C', 'inconclusive', 'rect.g-line', S.v_inconclusiveMore],
  ['assumption:Synth-D', 'not_run', 'rect.g-line', S.v_not_run],
  ['assumption:Synth-E', 'not_checkable', 'path.g-stroke', S.v_not_checkable],
  ['assumption:I1', 'not_run', 'rect.g-line', S.v_not_run],
];

try {
  let page = await open('full');

  await check('F6 in the build: every item placed (build.json), quoted stretches marked in the page', async () => {
    const b = JSON.parse(fs.readFileSync(path.join(sites, 'full', 'build.json'), 'utf8'));
    assert(b.checks.F6 && b.checks.F6.status === 'pass', 'F6: ' + JSON.stringify(b.checks.F6 && b.checks.F6.detail));
    assert(b.checks.F6.unplaced.length === 0, 'unplaced');
    const n = await page.evaluate(() => window.reader.data.verification.places.filter((p) => p.quote).length);
    assert(await page.locator('.vq[data-edge="start"]').count() === n && await page.locator('.vq[data-edge="end"]').count() === n, 'vq ends');
  });

  for (const [id, state, shape, line] of FULL) {
    await check(`marker and card: ${id} (${state})`, async () => {
      const m = await marker(page, id);
      assert(await m.count() === 1, 'one marker');
      const own = await page.evaluate((i) => window.reader.data.verification.places
        .find((p) => p.id === window.reader.data.verification.items[i].place).items.length, id);
      if (own === 1) {
        assert(await m.getAttribute('data-state') === state, 'marker state ' + await m.getAttribute('data-state'));
        assert(await m.locator('svg.vglyph ' + shape).count() >= 1, 'glyph shape ' + shape);
        assert(await m.getAttribute('data-toy') === null, 'not drawn as toy');
      }
      const { card, it } = await openCard(page, id);
      assert((await it.locator('> summary .vline').innerText()) === line, 'state line: ' + await it.locator('> summary .vline').innerText());
      assert(await it.locator('> summary svg.vglyph').getAttribute('data-state') === state, 'card glyph');
      await shotCard(card, 'state-' + id.replace(/[:/]/g, '_'));
    });
  }

  await check('skipped: no marker for a skipped box; a skipped part shares its place silently', async () => {
    assert(await (await marker(page, 'assumption:Synth-F')).count() === 0, 'Synth-F has a marker');
    const shared = await marker(page, 'claim:tab:v/parts');
    assert(await shared.getAttribute('data-state') === 'error' && await shared.getAttribute('data-n') === null, 'shared with tab:v');
  });

  await check('7.1 several items at one place: one marker, one card, a row per item', async () => {
    const m = await marker(page, 'claim:eq:v-one');
    assert(await m.getAttribute('data-n') === '2', 'count on the marker');
    const { card } = await openCard(page, 'claim:eq:v-one');
    assert(await card.locator('.vitem').count() === 2, 'two rows');
    assert(await card.getAttribute('data-kind') === 'equation' && (await card.locator('.card-title').innerText()) === 'Equation (1.2)', 'the equation card');
    assert(await card.locator('.vitem[open]').count() === 2, 'both rows open (three or fewer)');
    const sym = card.locator('.vitem[data-item="claim:eq:v-one/symbolic"]');
    await sym.locator('.vrec').waitFor();
    assert(await sym.locator('.vblock-title', { hasText: S.vm_symbolic }).count() === 1, 'symbolic block');
    assert(await sym.locator('.v-meta', { hasText: S.vm_symbolicNote }).count() === 1, 'algebra, not evidence');
    await shotCard(card, 'shared-place');
  });

  await check('7.3 confirmed card: method block, comparison, figure, rests on, diagnosis, details, report link', async () => {
    const { card, it } = await openCard(page, 'claim:eq:v-one');
    assert(await it.locator('.vblock-title', { hasText: S.vm_simulation }).count() === 1, 'simulation block');
    const rec = it.locator('.vrec').first();
    assert(!(await rec.evaluate((d) => d.open)), 'each check closed to one line');
    await rec.locator('> summary').click();
    assert(await rec.locator('.v-fig svg').count() === 1, 'figure');
    const cmp = await rec.locator('.v-compare').innerText();
    assert(cmp.includes('1.001') && cmp.includes(fill('v_interval', { lo: '-0.003', hi: '0.0054' })), 'comparison: ' + cmp);
    assert(await rec.locator('details.v-about > summary', { hasText: S.v_aboutScenario }).count() === 1, 'scenario description closed and labeled');
    assert((await rec.locator('.v-about .v-desc').textContent()).startsWith('Synthetic random mating'), 'scenario description');
    assert(await it.locator('.vblock-title', { hasText: S.v_restsOn }).count() === 1, 'rests on');
    assert(await it.locator('summary', { hasText: fill('v_inForce', { n: 2 }) }).count() === 1, 'in force, closed');
    assert(await it.locator('.v-diag', { hasText: S.vd_confirmed }).count() >= 1, 'diagnosis');
    assert(await it.locator('.v-details').count() >= 1, 'details');
    await shotCard(card, 'claim-confirmed-open');
  });

  await check('7.3 not yet run: what the plan says will run, by method and scenario', async () => {
    const { card, it } = await openCard(page, 'claim:Q-unbiased');
    assert(await it.locator('.vrec').count() === 0, 'no records');
    const plan = it.locator('.vblock', { hasText: S.v_willRun });
    assert(await plan.count() === 1, 'what will run');
    const t = await plan.innerText();
    for (const w of [S.vm_simulation, S.vm_symbolic, 'rm', 'am', 'pm']) assert(t.includes(w), 'lists ' + w);
    assert(await card.getAttribute('data-kind') === 'vplace', 'a statement card');
    assert((await card.locator('.card-title').innerText()) === fill('v_statementIn', { n: '1' }), 'title');
    assert((await card.locator('.v-quote').innerText()).startsWith('It follows that the sample mean'), 'the statement as written');
  });

  await check('glossary and verification together: terms inside a quoted statement stay live', async () => {
    const inQuote = await page.evaluate(() => {
      const pl = window.reader.verification.placeOf[window.reader.data.verification.items['claim:Q-unbiased'].place];
      const r = document.createRange();
      r.setStartAfter(pl.start);
      r.setEndBefore(pl.end);
      return [...document.querySelectorAll('.term[data-gloss="sample-mean"]')].some((t) => r.intersectsNode(t));
    });
    assert(inQuote, 'the term is marked inside the quoted stretch');
    const { card } = await openCard(page, 'claim:Q-unbiased');
    const term = card.locator('.v-quote .term[data-gloss="sample-mean"]');
    assert(await term.count() === 1, 'the statement card shows the term');
    await term.click();
    assert((await page.evaluate(() => window.reader.cards.keys()))[0] === 'gloss:sample-mean', 'glossary card pinned');
    await page.evaluate(() => window.reader.cards.close('gloss:sample-mean'));
    await shotCard(page.locator('.card[data-key="place:' + (await placeOf(page, 'claim:Q-unbiased')) + '"]'), 'quote-with-glossary-term');
  });

  await check('7.3 cannot be checked yet: the plan\'s reason, verbatim', async () => {
    const { it } = await openCard(page, 'claim:Q-weights');
    assert((await it.locator('.v-reason').innerText()) === 'A qualitative statement: it needs an operational form.', 'reason');
  });

  await check('7.3 discrepancy: the fixed diagnosis sentence', async () => {
    const { it } = await openCard(page, 'claim:Q-variance');
    assert(await it.locator('.v-diag[data-diagnosis="discrepancy"]').first().textContent() === S.vd_discrepancy, 'diagnosis');
  });

  await check('7.3 partly: the expected check that has not run is listed', async () => {
    const { it } = await openCard(page, 'claim:eq:v-row-a');
    const miss = it.locator('.vblock', { hasText: S.v_missing });
    assert(await miss.count() === 1 && (await miss.innerText()).includes('am'), 'missing am');
  });

  await check('7.4 assumption card: box, scope with live revocation link, status by scenario, notes', async () => {
    const { card, it } = await openCard(page, 'assumption:Synth-A');
    assert(await card.locator('.box-body').count() === 1, 'the complete box');
    const scope = it.locator('.vblock', { hasText: S.v_scope });
    assert((await scope.innerText()).includes(fill('v_scopePartial', { pairs: 'mates' })), 'partial revocation');
    assert(await it.locator('.v-pill', { hasText: S.vv_violatedIntended }).count() >= 1, 'violated as intended');
    assert(await it.locator('.v-because', { hasText: 'mates are chosen on a trait' }).count() === 1, 'structural reason');
    const notes = it.locator('.v-notes');
    assert(!(await notes.evaluate((d) => d.open)) && (await notes.locator('summary').innerText()).includes(S.v_notesBy), 'notes closed, labeled');
    await notes.locator('summary').click();
    assert((await notes.innerText()).includes(S.v_provisional), 'provisional reading');
    assert(await it.locator('summary', { hasText: fill('v_neededBy', { n: 11 }) }).count() === 1, 'needed by');
    await shotCard(card, 'assumption-open');
    await scope.locator('.v-placelink').click();
    const tinted = await page.evaluate(() => CSS.highlights.has('vq-flash'));
    assert(tinted, 'the revocation is tinted');
  });

  await check('7.4 scope forms: revoked at, replaced by, until a section ends', async () => {
    let { it } = await openCard(page, 'assumption:Synth-C');
    assert((await it.innerText()).includes(S.v_scopeRevoked), 'revoked');
    ({ it } = await openCard(page, 'assumption:Synth-D'));
    assert((await it.innerText()).includes(S.v_scopeReplaced) && await it.locator('.v-chip[data-ref="approximation.Synth-B"]').count() === 1, 'replaced by');
    ({ it } = await openCard(page, 'assumption:Synth-B'));
    assert((await it.innerText()).includes(fill('v_scopeUntil', { section: '1 Model' })), 'until the section ends');
  });

  await check('implicit assumption: its statement card, labeled as identified by the translation', async () => {
    const { card } = await openCard(page, 'assumption:I1');
    assert((await card.locator('.card-title').innerText()) === fill('v_implicit', { id: 'I1' }), 'title');
    assert(await card.locator('.v-meta', { hasText: S.v_implicitNote }).count() === 1, 'note');
  });

  await check('rests-on chips are live: an assumption chip opens its box', async () => {
    const { card } = await openCard(page, 'claim:Q-unbiased');
    await card.locator('.v-chip[data-ref="assumption.Synth-A"]').first().click();
    assert((await page.evaluate(() => window.reader.cards.keys()))[0] === 'assumption.Synth-A', 'box card on top');
  });

  await check('item data loads lazily, on first opening', async () => {
    const p = await open('full');
    const before = await p.evaluate(() => Object.keys(window.reader.data).filter((k) => k.startsWith('items/')).length);
    assert(before === 0, 'loaded before any card');
    await openCard(p, 'claim:tab:v');
    const after = await p.evaluate(() => Object.keys(window.reader.data).filter((k) => k.startsWith('items/')));
    assert(after.length === 1 && after[0] === 'items/item-tab-v', 'loaded: ' + after + ' (the row of the skipped part stays closed and unloaded)');
    await p.context().close();
  });

  await check('an address opens the card of an equation with its verification', async () => {
    const p = await open('full', { hash: '#eq:v-row-a?card' });
    await p.locator('.card[data-key="eq:v-row-a"] .vitem[data-item="claim:eq:v-row-a"]').waitFor();
    await p.context().close();
  });

  await check('7.2 hover: the one-line status, and a quoted statement is tinted', async () => {
    await page.evaluate(() => window.reader.cards.clear());
    const m = await marker(page, 'claim:Q-variance');
    await m.evaluate((n) => n.scrollIntoView({ block: 'center' }));
    await m.hover();
    assert((await page.locator('.vtip').innerText()) === S.v_discrepancy, 'tooltip');
    assert(await page.evaluate(() => CSS.highlights.has('vq-hover')), 'tinted');
    await page.screenshot({ path: path.join(shots, 'hover-quote.png') });
    await page.mouse.move(5, 500);
    assert(!(await page.evaluate(() => CSS.highlights.has('vq-hover'))), 'tint removed');
  });

  await check('markers sit in the gutter, level with their objects', async () => {
    const bad = await page.evaluate(() => {
      const out = [];
      const art = document.getElementById('article').getBoundingClientRect();
      document.querySelectorAll('.vmark').forEach((m) => {
        const r = m.getBoundingClientRect();
        const pl = window.reader.verification.placeOf[m.dataset.place];
        const t = pl.p.quote ? pl.start : (pl.target.querySelector('.katex-tag, .tag, .box-head') || pl.target);
        const tr = (t.getClientRects()[0] || t.getBoundingClientRect());
        const mid = (r.top + r.bottom) / 2;
        if (r.left < art.right - 50 || r.right > art.right + 1) out.push(m.dataset.place + ' x');
        if (!pl.target || !pl.target.matches('figure')) {
          if (mid < tr.top - 2 || mid > tr.bottom + 2) out.push(m.dataset.place + ' y');
        }
      });
      return out;
    });
    assert(!bad.length, bad.join(', '));
  });

  await check('view menu: status markers can be switched off and on', async () => {
    await page.click('.tb-view');
    await page.click('.seg[data-pref="markers"] [data-value="off"]');
    assert(!(await page.locator('.vmark').first().isVisible()), 'hidden');
    await page.click('.seg[data-pref="markers"] [data-value="on"]');
    assert(await page.locator('.vmark').first().isVisible(), 'shown');
    await page.click('.tb-view');
  });

  await check('strings.js holds every phrase of the verification layer on screen', async () => {
    await openCard(page, 'assumption:Synth-A');
    await page.locator('.cards-feed > .card').first().locator('details').evaluateAll((ds) => ds.forEach((d) => { d.open = true; }));
    const bad = await page.evaluate(() => {
      const S = window.PSGW_STRINGS;
      const values = new Set(Object.values(S));
      const patterns = Object.values(S).filter((v) => /\{\w+\}/.test(v))
        .map((v) => new RegExp('^' + v.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\\?\{\w+\\?\}/g, '.+') + '$'));
      const known = (t) => values.has(t) || patterns.some((re) => re.test(t));
      const out = [];
      document.querySelectorAll('.vblock-title, .vline, .v-sub > summary, .v-pill, .v-toytag, .tb-note, .v-kv dt, .v-scope, .v-plan-method').forEach((n) => {
        const t = n.textContent.trim();
        if (!t) return;
        const parts = n.matches('.v-pill') ? t.split(': ') : [t];
        const head = n.matches('.v-scope') ? n.firstChild.textContent.trim() : null;
        if (head !== null) { if (!known(head)) out.push(head); return; }
        if (n.matches('.v-sub > summary')) {
          const first = n.childNodes[0] ? n.childNodes[0].textContent.trim() : t;
          if (!known(first) && !/^\S+ \(\d+\)$/.test(first)) out.push(first);
          return;
        }
        parts.forEach((x) => { if (!known(x)) out.push(x); });
      });
      return out;
    });
    assert(!bad.length, 'not in strings.js: ' + JSON.stringify(bad));
  });

  await check('screenshots: 1200 and 800 px, dark theme', async () => {
    for (const [w, scheme] of [[1200, 'light'], [800, 'light'], [1600, 'dark']]) {
      const p = await open('full', { width: w, scheme });
      await openCard(p, 'claim:eq:v-row-a');
      await p.screenshot({ path: path.join(shots, `page-${w}-${scheme}.png`) });
      const off = await p.evaluate(() => [...document.querySelectorAll('.vmark')].filter((m) => {
        const r = m.getBoundingClientRect();
        return !m.hidden && (r.right > document.documentElement.clientWidth || r.left < 0);
      }).length);
      assert(off === 0, `${off} markers outside the window at ${w}px`);
      await p.context().close();
    }
  });
  await page.context().close();

  // ---- the toy bundle (7.7) ---------------------------------------------------------------------
  page = await open('toy');
  await check('toy: the top bar says so; nothing is shown as confirmed', async () => {
    assert((await page.locator('.tb-note.tb-toy').innerText()) === S.v_toyRun, 'top bar');
    // (the key to the markers, in the view menu, draws every shape, solid ones included)
    const solid = await page.evaluate(() => [...document.querySelectorAll('svg.vglyph')]
      .filter((g) => !g.closest('.vm-legend') && ['confirmed', 'partly'].includes(g.dataset.state) && !g.hasAttribute('data-toy')).length);
    assert(solid === 0, solid + ' solid confirmed markers');
    await page.locator('.tb-note.tb-toy').click();
    assert(await page.locator('.view-menu:not([hidden]) details.vm-legend[open] .lg-toyrun').count() === 1, 'the notice opens the key, which says what a toy run is');
    await page.keyboard.press('Escape');
    await page.mouse.click(5, 500);
    assert(await page.locator('.vmark[data-state="confirmed"][data-toy]').count() >= 1, 'a toy confirmation is drawn in outline');
    await page.screenshot({ path: path.join(shots, 'toy-page.png') });
  });
  await check('toy: a card says toy and draws its records dashed; the state line says not evidence', async () => {
    const { card, it } = await openCard(page, 'claim:eq:v-row-a');
    assert((await it.locator('> summary .vline').innerText()) === fill('v_toy', { line: fill('v_partly', { consistent: 1, expected: 2 }) }), 'state line');
    assert(await it.locator('.vrec[data-toy] .v-toytag').count() >= 1, 'toy tag');
    const solid = await card.evaluate((c) => [...c.querySelectorAll('svg.vglyph')]
      .filter((g) => ['confirmed', 'partly'].includes(g.dataset.state) && !g.hasAttribute('data-toy')).length);
    assert(solid === 0, 'solid confirmed glyph in the card');
    await it.locator('.vrec > summary').first().click();
    await shotCard(card, 'toy-card');
  });
  await page.context().close();

  // ---- the plan-only bundle -----------------------------------------------------------------------
  page = await open('plan');
  await check('plan only: every card is in its not-yet-run form', async () => {
    const ids = await page.evaluate(() => {
      const v = window.reader.data.verification;
      return Object.keys(v.items).filter((i) => v.items[i].place && v.items[i].rollup.state !== 'skipped');
    });
    const wrong = [];
    for (const id of ids) {
      const state = await page.evaluate((i) => window.reader.data.verification.items[i].rollup.state, id);
      const { it } = await openCard(page, id);
      if (await it.locator('.vrec').count()) wrong.push(id + ' has records');
      if (state === 'not_run') {
        if ((await it.locator('> summary .vline').innerText()) !== S.v_not_run) wrong.push(id + ' line');
        const plan = await it.locator('.vblock', { hasText: S.v_willRun }).count();
        const scen = await it.locator('.vblock', { hasText: S.v_byScenario }).count();
        if (!plan && !scen) wrong.push(id + ' says nothing of what will run');
      } else if (!['definition', 'not_checkable'].includes(state)) wrong.push(id + ' state ' + state);
    }
    assert(!wrong.length, wrong.join('; '));
    const states = await page.evaluate(() => [...new Set([...document.querySelectorAll('.vmark')].map((m) => m.dataset.state))].sort());
    assert(JSON.stringify(states) === JSON.stringify(['definition', 'not_checkable', 'not_run']), 'marker states ' + states);
    const { card } = await openCard(page, 'claim:Q-unbiased');
    await shotCard(card, 'plan-not-run');
    await page.screenshot({ path: path.join(shots, 'plan-page.png') });
  });
  await page.context().close();

  await check('no script errors on any page', async () => {
    assert(pageErrors.length === 0, pageErrors.join(' | '));
  });
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r[0]).length;
console.log(`\n${results.length - failed} passed, ${failed} failed (${sites}; screenshots in ${shots})`);
process.exit(failed ? 1 : 0);
