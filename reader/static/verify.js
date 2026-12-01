// The verification layer (design 7.1 to 7.4 and 7.7), from data/verification.js:
//
//   reader.register("verification", {schema: "psgw.reader_verification/1", run, document,
//     report, scenarios, order: [item id, ...], items: {id: {...}}, places: [{id, target, quote,
//     edge, items, section}], unplaced})
//
// and, loaded when a card first shows an item, data/items/<slug>.js with its records. A place is
// where items sit: an element of the article (`target`: a box, a display or one of its lines, a
// figure, a table) or a quoted stretch between two empty <span class="vq" data-place="pN">. Each
// place with items has one marker in the gutter; a marker opens the card of its place, and every
// card of an object with items gains a verification section (reader.cardSections). The states
// are psgs's (rollup); this script only draws them.
(function () {
  'use strict';
  const reader = window.reader;
  const S = reader.S;
  const el = reader.el;
  const fmt = reader.fmt;
  const SVGNS = 'http://www.w3.org/2000/svg';

  const V = () => reader.data.verification;
  const item = (id) => V().items[id];
  const placeOf = {};           // place id -> {p, target, start, end, marker}
  const placesAt = new Map();   // article element -> [place id]
  const ORDER = {};             // item id -> document order

  // ---- states ---------------------------------------------------------------------------------

  // Whether a record is evidence (design 8.5): an evidential run, no profile (symbolic, exact),
  // a test of the simulator (spec, self), or true by construction.
  function isEvidence(rec) {
    return V().run.evidential || !rec.profile || rec.method === 'spec' || rec.method === 'self' ||
      rec.verdict === 'by_construction';
  }

  // The state to draw for an item: psgs's `state`, or, for a toy run whose records say more than
  // the evidence does, its `preview_state` drawn in outline (7.7).
  function shown(it) {
    const r = it.rollup || {};
    if (!V().run.evidential && r.preview_state && r.preview_state !== r.state) {
      return { state: r.preview_state, toy: true, base: r.state };
    }
    return { state: r.state, toy: false };
  }

  const isAssumption = (it) => it.kind === 'assumption';

  // One state for several items at one place (7.1): the most pressing first, then how much of
  // what can be checked is confirmed.
  function combine(ids) {
    const s = ids.map((id) => Object.assign({ id, a: isAssumption(item(id)) }, shown(item(id))))
      .filter((x) => x.state && x.state !== 'skipped');
    if (!s.length) return null;
    if (s.length === 1) return s[0];
    const has = (k) => s.some((x) => x.state === k);
    let st;
    if (has('discrepancy')) st = 'discrepancy';
    else if (has('attention')) st = 'attention';
    else if (has('error')) st = 'error';
    else {
      const ok = s.filter((x) => x.state === 'confirmed' || x.state === 'as_expected');
      const checkable = s.filter((x) => x.state !== 'not_checkable' && x.state !== 'definition');
      if (!checkable.length) st = has('not_checkable') ? 'not_checkable' : 'definition';
      else if (ok.length === checkable.length) st = s.every((x) => x.a) ? 'as_expected' : 'confirmed';
      else if (ok.length || has('partly')) st = 'partly';
      else if (has('inconclusive')) st = 'inconclusive';
      else st = 'not_run';
    }
    const toy = s.some((x) => x.toy && (x.state === st || st === 'partly'));
    return { state: st, toy, a: s.every((x) => x.a), n: s.length };
  }

  // The hover line of one item (7.2).
  function stateLine(id) {
    const it = item(id);
    const r = it.rollup || {};
    const sh = shown(it);
    let line = lineFor(it, sh.state);
    if (r.stale === true) line = fmt('v_stale', { line });
    if (sh.toy) line = fmt('v_toy', { line });
    return line;
  }

  function lineFor(it, state) {
    const r = it.rollup || {};
    const h = it.hover || {};
    switch (state) {
      case 'confirmed':
        return fmt('v_confirmed', { evidence: (r.evidence || []).map(methodWord).join(', ') || '' }).replace(/:\s*$/, '');
      case 'partly':
        return fmt('v_partly', { consistent: (r.checks || {}).consistent, expected: (r.checks || {}).expected });
      case 'inconclusive':
        return h.needs_replicates ? S.v_inconclusiveMore : S.v_inconclusive;
      case 'as_expected': {
        const c = h.scenarios || {};
        return c.violated_expected ? fmt('v_asExpectedIntended', { holds: c.holds, intended: c.violated_expected })
          : fmt('v_as_expected', { holds: c.holds });
      }
      case 'attention':
        return fmt('v_attention', { what: (it.attention || []).map((a) => S['va_' + a] || a).join(', ') });
      case 'not_checkable':
        return S.v_not_checkable;
      default:
        return S['v_' + state] || state;
    }
  }

  function methodWord(m) {
    return S['vmw_' + m] || m;
  }

  function placeLine(pid) {
    const ids = placeOf[pid].p.items.filter((id) => (item(id).rollup || {}).state !== 'skipped');
    if (ids.length === 1) return stateLine(ids[0]);
    const counts = new Map();
    ids.forEach((id) => {
      const sh = shown(item(id));
      const k = S['vs_' + sh.state] || sh.state;
      counts.set(k, (counts.get(k) || 0) + 1);
    });
    const parts = [...counts].map(([k, n]) => fmt('v_count', { n, state: k }));
    const toy = ids.some((id) => shown(item(id)).toy);
    const line = fmt('v_several', { n: ids.length, counts: parts.join(', ') });
    return toy ? fmt('v_toy', { line }) : line;
  }

  // ---- glyphs ---------------------------------------------------------------------------------
  // Shape carries the state (7.2): circles for statements, squares for assumptions; filled,
  // half-filled, dotted or hollow; a triangle for a discrepancy, a cross for an error, a dash for
  // what cannot be checked, a small diamond for a definition. A toy state is drawn in outline.

  function glyph(state, opts) {
    const o = Object.assign({ square: false, toy: false, stale: false }, opts);
    const svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('viewBox', '0 0 14 14');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'vglyph');
    svg.setAttribute('data-state', state);
    if (o.toy) svg.setAttribute('data-toy', '');
    if (o.stale) svg.setAttribute('data-stale', '');
    const add = (tag, attrs) => {
      const n = document.createElementNS(SVGNS, tag);
      for (const k in attrs) n.setAttribute(k, attrs[k]);
      svg.append(n);
      return n;
    };
    const ring = (cls) => (o.square ? add('rect', { x: 2.25, y: 2.25, width: 9.5, height: 9.5, rx: 1, class: cls })
      : add('circle', { cx: 7, cy: 7, r: 4.75, class: cls }));
    switch (state) {
      case 'confirmed':
      case 'as_expected':
        ring('g-fill');
        break;
      case 'partly':
        ring('g-line');
        if (o.square) add('rect', { x: 2.25, y: 2.25, width: 4.75, height: 9.5, class: 'g-fill g-part' });
        else add('path', { d: 'M7 2.25 A4.75 4.75 0 0 0 7 11.75 Z', class: 'g-fill g-part' });
        break;
      case 'inconclusive':
        ring('g-line');
        add('circle', { cx: 7, cy: 7, r: 1.6, class: 'g-fill g-part' });
        break;
      case 'not_run':
        ring('g-line');
        break;
      case 'discrepancy':
      case 'attention':
        add('path', { d: 'M7 1.8 L12.4 11.6 L1.6 11.6 Z', class: 'g-fill' });
        break;
      case 'error':
        add('path', { d: 'M3.2 3.2 L10.8 10.8 M10.8 3.2 L3.2 10.8', class: 'g-stroke' });
        break;
      case 'not_checkable':
        add('path', { d: 'M3.5 7 L10.5 7', class: 'g-stroke' });
        break;
      case 'definition':
        add('path', { d: 'M7 3.6 L10.4 7 L7 10.4 L3.6 7 Z', class: 'g-line' });
        break;
      default:
        ring('g-line');
    }
    if (o.stale) {
      // A small clock: the records judged an older version of the statement.
      add('circle', { cx: 11.4, cy: 11.4, r: 2.4, class: 'g-clock' });
      add('path', { d: 'M11.4 10.2 L11.4 11.4 L12.4 11.4', class: 'g-clock-hand' });
    }
    return svg;
  }

  function itemGlyph(id) {
    const it = item(id);
    const sh = shown(it);
    return glyph(sh.state, { square: isAssumption(it), toy: sh.toy, stale: (it.rollup || {}).stale === true });
  }

  // ---- places ---------------------------------------------------------------------------------

  // The article element a place's marker sits beside and its card belongs to.
  function objectElement(node) {
    if (!node) return null;
    if (node.classList.contains('anchor')) return node.closest('.display') || node;
    return node;
  }

  function locatePlaces() {
    V().order.forEach((id, k) => { ORDER[id] = k; });
    const starts = {};
    const ends = {};
    reader.article.querySelectorAll('.vq[data-place]').forEach((s) => {
      (s.getAttribute('data-edge') === 'end' ? ends : starts)[s.getAttribute('data-place')] = s;
    });
    V().places.forEach((p) => {
      const rec = { p, target: null, start: starts[p.id] || null, end: ends[p.id] || null, marker: null };
      if (p.target) rec.target = objectElement(reader.target(p.target));
      placeOf[p.id] = rec;
      if (rec.target && !p.edge) {
        if (!placesAt.has(rec.target)) placesAt.set(rec.target, []);
        placesAt.get(rec.target).push(p.id);
      }
    });
  }

  // The object a place opens: the article's own object (equation, box, figure, table), or, for a
  // quoted stretch, a card of kind `vplace`.
  function placeObject(pid) {
    const pl = placeOf[pid];
    if (pl.target) {
      const obj = reader.objectOf(pl.target);
      if (obj && obj.kind !== 'section') return obj;
    }
    return { key: 'place:' + pid, kind: 'vplace', id: pid, target: pl.start || pl.target };
  }

  reader.openItem = function (id) {
    const it = item(id);
    if (!it || !it.place || !placeOf[it.place]) return;
    reader.popover.closeAll();
    reader.cards.pin(placeObject(it.place));
  };

  // The quoted stretch of a place as a Range (for tinting and for its card).
  function rangeOf(pid) {
    const pl = placeOf[pid];
    if (!pl || !pl.start || !pl.end) return null;
    const r = document.createRange();
    r.setStartAfter(pl.start);
    r.setEndBefore(pl.end);
    return r;
  }

  function tint(pid, name) {
    if (!(window.CSS && CSS.highlights && window.Highlight)) return;
    const r = pid && rangeOf(pid);
    if (r) CSS.highlights.set(name, new Highlight(r)); else CSS.highlights.delete(name);
  }

  function sectionLabel(p) {
    const s = p.section || {};
    return s.number || s.title || '';
  }

  // Cards of quoted stretches.
  reader.kinds.vplace = {
    title(o) {
      const p = placeOf[o.id].p;
      const ids = p.items;
      if (ids.length === 1 && item(ids[0]).assumption_kind === 'implicit') {
        return el('span', { class: 'card-title-text' }, el('span', { class: 'box-id-title' }, fmt('v_implicit', { id: item(ids[0]).label })));
      }
      const n = sectionLabel(p);
      return n ? fmt('v_statementIn', { n }) : S.v_statement;
    },
    preview: (o) => statementCopy(o.id),
    body: (o) => statementCopy(o.id),
  };

  function statementCopy(pid) {
    const r = rangeOf(pid);
    const q = el('blockquote', { class: 'v-quote' });
    if (r) {
      const frag = r.cloneContents();
      const wrap = el('div');
      wrap.append(frag);
      const c = reader.copy(wrap);
      q.append(...c.childNodes);
    }
    const ids = placeOf[pid].p.items;
    if (ids.length === 1 && item(ids[0]).assumption_kind === 'implicit') {
      return el('div', {}, q, el('p', { class: 'v-meta' }, S.v_implicitNote));
    }
    return q;
  }

  // ---- markers --------------------------------------------------------------------------------

  let layer;
  let tip;

  function buildMarkers() {
    layer = el('div', { class: 'vmarks', 'aria-hidden': 'false' });
    reader.article.append(layer);
    tip = el('div', { class: 'vtip', role: 'tooltip', hidden: true });
    document.body.append(tip);
    Object.values(placeOf).forEach((pl) => {
      const st = pl.p.items.length && combine(pl.p.items);
      if (!st) return;
      const stale = pl.p.items.some((id) => (item(id).rollup || {}).stale === true);
      const g = glyph(st.state, { square: st.a, toy: st.toy, stale });
      const m = el('button', {
        class: 'vmark', type: 'button', 'data-place': pl.p.id, 'data-state': st.state,
        'data-toy': st.toy ? '' : null, 'data-n': st.n > 1 ? String(st.n) : null,
        'aria-label': placeLine(pl.p.id),
      }, g);
      if (st.toy) m.append(el('span', { class: 'vmark-toy', 'aria-hidden': 'true' }, S.v_toyMark));
      if (st.n > 1) m.append(el('span', { class: 'vmark-n', 'aria-hidden': 'true' }, String(st.n)));
      m.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        hideTip();
        reader.cards.pin(placeObject(pl.p.id));
      });
      m.addEventListener('pointerenter', () => showTip(m, pl.p.id));
      m.addEventListener('pointerleave', hideTip);
      m.addEventListener('focus', () => showTip(m, pl.p.id));
      m.addEventListener('blur', hideTip);
      pl.marker = m;
      layer.append(m);
      // A display with a marker leaves the marker room when it extends into the gutter
      // (reader.fit).
      const disp = pl.target && !pl.p.quote && pl.target.closest('.display');
      if (disp && !disp.closest('.box, figure')) disp.setAttribute('data-vmark', '');
    });
    place();
  }

  function showTip(m, pid) {
    tip.textContent = placeLine(pid);
    tip.hidden = false;
    const r = m.getBoundingClientRect();
    const w = tip.offsetWidth;
    let left = r.left - w - 8;
    if (left < 8) left = Math.min(r.right + 8, document.documentElement.clientWidth - w - 8);
    tip.style.left = Math.round(left) + 'px';
    tip.style.top = Math.round(r.top + r.height / 2 - tip.offsetHeight / 2) + 'px';
    tint(placeOf[pid].start ? pid : null, 'vq-hover');
  }
  function hideTip() {
    if (tip) tip.hidden = true;
    tint(null, 'vq-hover');
  }

  // The vertical middle of what a marker stands beside: the number of a display or of its line,
  // the header line of a box, the first line of a quoted stretch, the top line of a float.
  function anchorY(pl) {
    if (pl.p.quote) {
      if (!pl.start) return null;
      const rects = pl.start.getClientRects();
      const r = rects.length ? rects[0] : pl.start.getBoundingClientRect();
      if (!r.height && !r.width && !r.top) return null;
      return r.top + r.height / 2;
    }
    const t = pl.target;
    if (!t) return null;
    let ref = t;
    if (t.matches('.display')) ref = t.querySelector('.katex-tag, .tag') || t;
    else if (t.matches('aside.box')) ref = t.querySelector('.box-head') || t;
    else if (t.matches('section')) ref = t.querySelector(':scope > h2, :scope > h3, :scope > h4, :scope > h5') || t;
    else if (t.matches('.subequations, figure')) {
      const r = t.getBoundingClientRect();
      return r.height ? r.top + 14 : null;
    }
    const r = ref.getBoundingClientRect();
    if (!r.height) return null;
    if (ref.matches('.box-head')) {
      const lh = parseFloat(getComputedStyle(ref).lineHeight) || 24;
      return r.top + lh / 2;
    }
    return r.top + r.height / 2;
  }

  const STEP = 15;   // px between markers side by side
  const SIZE = 16;

  function place() {
    if (!layer) return;
    const base = reader.article.getBoundingClientRect().top;
    const rows = [];
    Object.values(placeOf).forEach((pl) => {
      if (!pl.marker) return;
      const y = anchorY(pl);
      if (y === null || isNaN(y)) { pl.marker.hidden = true; return; }
      pl.marker.hidden = false;
      // Beside the number of a display that extends into the gutter, the marker moves to the
      // gutter's outer edge so that it never covers the number.
      const disp = pl.target && !pl.p.quote && pl.target.closest('.display[data-vmark]');
      pl.marker.classList.toggle('vmark-edge', !!disp && disp.classList.contains('fit-extend'));
      rows.push({ m: pl.marker, y: y - base });
    });
    rows.sort((a, b) => a.y - b.y);
    // Markers closer than a marker's height share a row, side by side, centered in the gutter.
    let row = [];
    const flush = () => {
      row.forEach((x, k) => {
        x.m.style.top = Math.round(row[0].y - SIZE / 2) + 'px';
        x.m.style.setProperty('--slot', String(k - (row.length - 1) / 2));
      });
      row = [];
    };
    rows.forEach((x) => {
      if (row.length && x.y - row[0].y >= SIZE - 2) flush();
      row.push(x);
    });
    flush();
  }

  let pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; place(); });
  }

  // ---- the verification section of a card ----------------------------------------------------

  function section({ key, kind, target, body }) {
    let pids = [];
    if (kind === 'vplace') pids = [key.slice('place:'.length)];
    else if (target && placesAt.has(target)) pids = placesAt.get(target);
    else if (target && target.matches && target.matches('.display')) {
      // A display's card: the places of its lines too.
      target.querySelectorAll('[id]').forEach((n) => { if (placesAt.has(n)) pids = pids.concat(placesAt.get(n)); });
    }
    const ids = [];
    pids.forEach((pid) => placeOf[pid].p.items.forEach((id) => { if (!ids.includes(id)) ids.push(id); }));
    if (!ids.length) return;
    ids.sort((a, b) => ORDER[a] - ORDER[b]);
    const sec = el('div', { class: 'vsec' });
    // A row per item; up to three rows start open (each loads its data), more start closed.
    const shown = ids.filter((id) => (item(id).rollup || {}).state !== 'skipped');
    const openAll = shown.length <= 3;
    ids.forEach((id) => sec.append(itemBlock(id, ids.length === 1, openAll && shown.includes(id))));
    body.append(sec);
  }

  function itemBlock(id, single, open) {
    const it = item(id);
    // Several items at one place: each row names its item by the translation's label.
    const text = el('span', { class: 'vhead-text' });
    if (!single) text.append(el('code', { class: 'vlabel' }, it.label));
    text.append(el('span', { class: 'vline' }, stateLine(id)));
    const head = el('summary', { class: 'vhead' }, itemGlyph(id), text);
    const d = el('details', { class: 'vitem', 'data-item': id }, head);
    const inner = el('div', { class: 'vbody' });
    d.append(inner);
    let loaded = false;
    const load = () => {
      if (loaded) return;
      loaded = true;
      inner.append(el('p', { class: 'v-meta v-loading' }, S.v_loading));
      reader.load(it.file).then((data) => {
        inner.textContent = '';
        try {
          fillItem(inner, it, data);
        } catch (e) {
          inner.append(el('p', { class: 'v-meta' }, S.v_loadFailed));
          if (window.console) console.error(e);
        }
        if (reader.fit) reader.fit(inner, { floor: 0.7 });
      }, () => {
        inner.textContent = '';
        inner.append(el('p', { class: 'v-meta' }, S.v_loadFailed));
      });
    };
    d.addEventListener('toggle', () => { if (d.open) load(); });
    if (open) { d.open = true; load(); }
    return d;
  }

  // ---- item content (7.3, 7.4) -----------------------------------------------------------------

  function fillItem(box, it, data) {
    const recs = (data.records || []).slice();
    const st = (it.rollup || {}).state;
    if ((it.status === 'todo' || st === 'not_checkable') && it.reason) {
      box.append(block(S.v_reason, el('p', { class: 'v-reason' }, it.reason)));
    } else if (it.status === 'skip' && it.reason) {
      box.append(block(S.v_skipReason, el('p', { class: 'v-reason' }, it.reason)));
    }
    if (it.kind === 'assumption') {
      fillAssumption(box, it, data, recs);
    } else if (it.kind === 'claim') {
      fillClaim(box, it, data, recs);
    }
    box.append(detailsBlock(it, data));
    const notes = notesBlock(it);
    if (notes) box.append(notes);
  }

  function block(title, ...children) {
    return el('div', { class: 'vblock' }, el('div', { class: 'vblock-title' }, title), ...children);
  }

  const METHOD_ORDER = ['simulation', 'symbolic', 'pedigree', 'self', 'spec'];
  const byMethod = (a, b) => METHOD_ORDER.indexOf(a) - METHOD_ORDER.indexOf(b);

  function fillClaim(box, it, data, recs) {
    // What ran, grouped by method; each check closed to one line.
    const methods = [...new Set(recs.map((r) => r.method))].sort(byMethod);
    methods.forEach((m) => {
      const g = block(S['vm_' + m] || m);
      if (m === 'self') g.append(el('p', { class: 'v-meta' }, S.vm_selfNote));
      recs.filter((r) => r.method === m).forEach((r) => g.append(recordBlock(r, it, false, recs.length === 1, data)));
      box.append(g);
    });
    // What has not run (the plan's expected checks without a record).
    const missing = (data.expected || []).filter((x) => !recs.some((r) => r.method === x.method && (r.scenario || null) === (x.scenario || null) &&
      (!x.key || !(r.provenance || {}).check || (r.provenance || {}).check === x.key)));
    if (missing.length) box.append(block(recs.length ? S.v_missing : S.v_willRun, planList(missing)));
    // Rests on.
    const rests = it.rests_on || [];
    const ro = block(S.v_restsOn);
    if (rests.length) ro.append(chips(rests, null));
    const inForce = data.in_force || [];
    if (inForce.length) {
      const list = el('ul', { class: 'v-inforce' });
      inForce.forEach((x) => {
        const li = el('li', {}, chip(x.id, null));
        if (x.except_pairs && x.except_pairs.length) li.append(' ', el('span', { class: 'v-meta' }, fmt('v_except', { pairs: words(x.except_pairs) })));
        list.append(li);
      });
      ro.append(el('details', { class: 'v-sub' }, el('summary', {}, fmt('v_inForce', { n: inForce.length })), list));
    }
    if (rests.length || inForce.length) box.append(ro);
    // Diagnosis: the most telling of the records' diagnoses.
    const rank = ['discrepancy', 'explained', 'holds_despite', 'confirmed'];
    const diags = recs.map((r) => r.diagnosis).filter((d) => rank.includes(d));
    if (diags.length) {
      const d = rank.find((x) => diags.includes(x));
      box.append(block(S.v_diagnosis, el('p', { class: 'v-diag', 'data-diagnosis': d }, S['vd_' + d])));
    }
  }

  function fillAssumption(box, it, data, recs) {
    box.append(scopeBlock(it));
    // Status by scenario: what the design guarantees and what was measured.
    const structural = data.structural || {};
    const expect = it.expect || {};
    const scen = new Set();
    Object.keys(structural).forEach((s) => { if (structural[s] && structural[s].verdict !== 'not_evaluated') scen.add(s); });
    recs.forEach((r) => { if (r.scenario) scen.add(r.scenario); });
    (data.expected || []).forEach((x) => { if (x.scenario) scen.add(x.scenario); });
    if (scen.size) {
      const list = el('div', { class: 'v-scens' });
      // Simulations first; path models and pedigrees where the assumption is simply taken as
      // given fold into one closed line (design 7.4).
      const kindOf = (s) => ((V().scenarios || {})[s] || {}).kind;
      const plain = (s) => kindOf(s) !== 'simulation' && (structural[s] || {}).verdict === 'assumed' &&
        !recs.some((r) => r.scenario === s) && !(data.expected || []).some((x) => x.scenario === s && x.check !== 'structural');
      const order = [...scen].sort((a, b) => (kindOf(a) === 'simulation' ? 0 : 1) - (kindOf(b) === 'simulation' ? 0 : 1) || (a < b ? -1 : 1));
      const folded = order.filter(plain);
      order.filter((s) => !plain(s)).forEach((s) => {
        const sv = structural[s] || {};
        const row = el('div', { class: 'v-scen' });
        const head = el('div', { class: 'v-scen-head' }, scenarioName(s));
        if (sv.verdict) {
          const intended = sv.verdict === 'violated' && expect[s] === 'violated';
          // A design verdict in a scenario this run did not judge (psgs's rollup.design_only) says
          // so, so that the list and the state line's count agree.
          const notJudged = ((it.rollup || {}).design_only || {})[s] !== undefined;
          head.append(el('span', { class: 'v-pill', 'data-verdict': intended ? 'intended' : sv.verdict },
            S.v_design + ': ' + (intended ? S.vv_violatedIntended : (S['vv_' + sv.verdict] || sv.verdict)) + (notJudged ? ' ' + S.v_notJudged : '')));
        }
        const measured = recs.filter((r) => r.scenario === s && r.check !== 'structural');
        measured.forEach((r) => {
          const intended = r.verdict === 'violated' && expect[s] === 'violated';
          head.append(el('span', { class: 'v-pill', 'data-verdict': intended ? 'intended' : r.verdict, 'data-toy': isEvidence(r) ? null : '' },
            S.v_measured + ': ' + (intended ? S.vv_violatedIntended : (S['vv_' + r.verdict] || r.verdict))));
        });
        const exp = (data.expected || []).filter((x) => x.scenario === s && x.check !== 'structural' &&
          !measured.some((r) => r.check === x.check && r.method === x.method));
        if (exp.length) head.append(el('span', { class: 'v-pill', 'data-verdict': 'not_run' }, S.v_measured + ': ' + S.vv_not_run));
        row.append(head);
        const because = (sv.because || []).map((b) => b && b.reason).filter(Boolean);
        if (because.length) row.append(el('ul', { class: 'v-because' }, ...because.map((b) => el('li', {}, b))));
        measured.forEach((r) => row.append(recordBlock(r, it, true, false, data)));
        list.append(row);
      });
      if (folded.length) {
        list.append(el('details', { class: 'v-sub v-folded' }, el('summary', {}, fmt('v_assumedIn', { n: folded.length })),
          el('div', { class: 'v-chips' }, ...folded.map((s) => scenarioName(s)))));
      }
      box.append(block(S.v_byScenario, list));
    }
    const noScen = recs.filter((r) => !r.scenario);
    if (noScen.length) {
      const g = block(S.v_noScenario);
      noScen.forEach((r) => g.append(recordBlock(r, it, false, false, data)));
      box.append(g);
    }
    // Needed by, and what an approximation justifies.
    const need = (it.needed_by || []).filter((id) => item(id));
    if (need.length) {
      box.append(el('div', { class: 'vblock' }, el('details', { class: 'v-sub' },
        el('summary', {}, fmt('v_neededBy', { n: need.length })), itemChips(need))));
    }
    if ((it.justifies || []).length) box.append(block(S.v_justifies, chips(it.justifies, null)));
  }

  function scopeBlock(it) {
    const sc = it.scope || {};
    const ends = sc.ends || {};
    const b = block(S.v_scope);
    const p = el('p', { class: 'v-scope' }, S.v_scopeFrom, ' ');
    if (ends.kind === 'never' || !ends.kind) p.append(S.v_scopeNever);
    else if (ends.kind === 'replaced_by') p.append(S.v_scopeReplaced, ' ', chip(ends.by, null), '.');
    else if (ends.kind === 'until' && ends.at && (ends.at.kind === 'section_end' || ends.at.kind === 'section')) {
      p.append(fmt('v_scopeUntil', { section: sectionName(ends.place) || ends.at.value }));
    } else p.append(S.v_scopeRevoked, ' ', placeLink(ends.place, ends.at));
    b.append(p);
    (sc.partial_ends || []).forEach((pe) => {
      b.append(el('p', { class: 'v-scope' }, fmt('v_scopePartial', { pairs: words(pe.pairs || []) }), ' ', placeLink(pe.place, pe.at)));
    });
    (sc.conditional_ends || []).forEach((ce) => {
      const e = ce.ends || {};
      const when = Object.entries(ce.when || {}).map(([k, v]) => k + ': ' + v).join(', ');
      b.append(el('p', { class: 'v-scope v-meta' }, fmt('v_scopeWhen', { when }), ' ',
        e.at && e.at.kind === 'section_end' ? fmt('v_scopeUntil', { section: sectionName(e.place) || e.at.value }) : placeLink(e.place, e.at)));
    });
    return b;
  }

  function sectionName(pid) {
    const pl = pid && placeOf[pid];
    if (!pl || !pl.target) return '';
    const h = pl.target.querySelector(':scope > h2, :scope > h3, :scope > h4, :scope > h5');
    return h ? h.textContent.replace(/\s+/g, ' ').trim() : '';
  }

  // A live link to a place: the quoted stretch itself, which scrolls there and tints it.
  function placeLink(pid, anchor) {
    const pl = pid && placeOf[pid];
    if (!pl) return el('span', { class: 'v-meta' }, anchor ? anchor.value : '');
    if (pl.target && !pl.p.quote) {
      const a = el('a', { class: 'ref', href: '#' + pl.target.id, 'data-ref': pl.target.id });
      a.textContent = sectionName(pid) || pl.target.id;
      return a;
    }
    const q = el('button', { class: 'v-placelink', type: 'button', title: S.goTo });
    const c = statementCopy(pid);
    q.append(...(c.matches('blockquote') ? c.childNodes : c.querySelector('blockquote').childNodes));
    q.addEventListener('click', () => goToPlace(pid));
    return q;
  }

  function goToPlace(pid) {
    const pl = placeOf[pid];
    if (!pl) return;
    reader.setDrawer(false);
    reader.navigate(pl.start || pl.target, { flash: !pl.start });
    flashRange(pid);
  }

  function flashRange(pid) {
    if (!placeOf[pid] || !placeOf[pid].start) return;
    tint(pid, 'vq-flash');
    clearTimeout(flashRange.t);
    flashRange.t = setTimeout(() => tint(null, 'vq-flash'), 1600);
  }

  // A chip for an assumption id: live (its box previews and opens; an implicit assumption opens
  // its statement), with its state.
  function chip(aid, status) {
    const iid = 'assumption:' + aid;
    const it = item(iid);
    const boxId = it && it.place && placeOf[it.place] && placeOf[it.place].target ? placeOf[it.place].target.id : null;
    const attrs = { class: 'v-chip', type: 'button' };
    if (boxId) { attrs['data-ref'] = boxId; attrs['data-ref-type'] = 'box'; } else if (it) attrs['data-vitem'] = iid;
    const c = el('button', attrs);
    if (it) c.append(itemGlyph(iid));
    c.append(el('span', { class: 'v-chip-id' }, aid));
    if (status) c.append(el('span', { class: 'v-chip-status', 'data-verdict': status }, S['vv_' + status] || status));
    return c;
  }
  function chips(ids, statuses) {
    return el('div', { class: 'v-chips' }, ...ids.map((a) => chip(a, statuses ? statuses[a] : null)));
  }
  function itemChips(ids) {
    return el('div', { class: 'v-chips' }, ...ids.map((id) => {
      const c = el('button', { class: 'v-chip', type: 'button', 'data-vitem': id, title: item(id).label }, itemGlyph(id), el('span', { class: 'v-chip-id' }, itemName(id)));
      return c;
    }));
  }

  // A chip's name for an item: the name of the object it is placed at, as its card title says
  // ("Equation (1.3)", "Table 5"), with the part of the plan's label after a slash; otherwise
  // the plan's label. The label stays in the chip's tooltip.
  function itemName(id) {
    const it = item(id);
    const label = it.label || id;
    const pl = it.place && placeOf[it.place];
    const t = pl && !pl.p.quote && pl.target;
    if (!t) return label;
    const obj = reader.objectOf(t);
    const kind = obj && obj.kind !== 'section' && obj.kind !== 'box' && reader.kinds[obj.kind];
    const name = kind && kind.title ? kind.title(obj) : null;
    if (typeof name !== 'string' || !name) return label;
    const k = label.indexOf('/');
    return k < 0 ? name : name + ' \u00b7 ' + label.slice(k + 1);
  }

  // A scenario's description is the translation's (agent-written): closed, and labeled so
  // (design 7.3).
  function descBlock(text) {
    return el('details', { class: 'v-sub v-about' }, el('summary', {}, S.v_aboutScenario), el('p', { class: 'v-desc' }, text));
  }

  function words(list) {
    return list.map((x) => String(x).replace(/_/g, ' ')).join(', ');
  }

  // A scenario by its title, with psgs's id beside it in monospace.
  function scenarioName(s) {
    const sc = (V().scenarios || {})[s];
    const id = el('code', { class: 'v-scen-name', title: sc && sc.description ? sc.description : null }, s);
    if (!sc || !sc.title) return id;
    return el('span', { class: 'v-scen-label' }, el('span', { class: 'v-scen-title' }, sc.title), ' ', id);
  }

  // What the plan says will run (7.3, not yet run): "Simulation: rm, am_from_rm."
  function planList(expected) {
    const ul = el('ul', { class: 'v-plan' });
    const methods = [...new Set(expected.map((x) => x.method))].sort(byMethod);
    methods.forEach((m) => {
      const li = el('li', {}, el('span', { class: 'v-plan-method' }, S['vm_' + m] || m), ' ');
      const scs = [...new Set(expected.filter((x) => x.method === m).map((x) => x.scenario))];
      scs.forEach((s, k) => {
        if (k) li.append(', ');
        if (s) {
          const d = el('details', { class: 'v-inline' }, el('summary', {}, scenarioName(s)));
          const sc = (V().scenarios || {})[s];
          if (sc && sc.description) d.append(el('p', { class: 'v-desc' }, el('span', { class: 'v-k' }, S.v_aboutScenario + ':'), ' ', sc.description));
          li.append(d);
        } else li.append(S.v_noScenario);
      });
      ul.append(li);
    });
    return ul;
  }

  // ---- one record (7.3, block 3) ---------------------------------------------------------------

  function num(x) {
    if (x === null || x === undefined) return '';
    if (typeof x === 'number') {
      if (Number.isInteger(x)) return String(x);
      const a = Math.abs(x);
      if (a !== 0 && (a < 1e-3 || a >= 1e5)) {
        // 1.67e-4 as 1.67×10⁻⁴
        const [m, e] = x.toExponential(2).split('e');
        const sup = String(Number(e)).replace(/[-0-9]/g, (c) => '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'['-0123456789'.indexOf(c)]);
        return m.replace('-', '\u2212') + '×10' + sup;
      }
      return String(Number(x.toPrecision(4)));
    }
    if (Array.isArray(x)) {
      if (x.length <= 4) return '[' + x.map(num).join(', ') + ']';
      return '[' + x.slice(0, 3).map(num).join(', ') + ', …] (' + fmt('v_valuesN', { n: x.length }) + ')';
    }
    if (typeof x === 'object') return Object.entries(x).map(([k, v]) => k + ' ' + num(v)).join(', ');
    return String(x);
  }

  // solo: the item's only record, whose assumptions and diagnosis the card itself shows.
  function recordBlock(r, it, inScenario, solo, data) {
    const toy = !isEvidence(r);
    const intended = r.verdict === 'violated' && r.scenario && (it.expect || {})[r.scenario] === 'violated';
    const sum = el('summary', { class: 'vrec-head' },
      el('span', { class: 'v-pill', 'data-verdict': intended ? 'intended' : r.verdict },
        intended ? S.vv_violatedIntended : (S['vv_' + r.verdict] || r.verdict)));
    if (!inScenario) sum.append(' ', r.scenario ? scenarioName(r.scenario) : el('span', { class: 'v-meta' }, S.v_noScenario));
    if (r.check && r.check !== 'derived') sum.append(' ', el('span', { class: 'v-meta' }, r.check));
    if (toy) sum.append(' ', el('span', { class: 'v-toytag' }, S.v_toyTag));
    if (r.method === 'symbolic' && r.verdict === 'not_applicable' && r.reason) sum.append(' ', el('span', { class: 'v-meta' }, r.reason));
    const d = el('details', { class: 'vrec', 'data-method': r.method, 'data-toy': toy ? '' : null }, sum);
    const b = el('div', { class: 'vrec-body' });
    d.append(b);
    // The scenario: its description and sizes.
    if (r.scenario && !inScenario) {
      const sc = (V().scenarios || {})[r.scenario];
      if (sc && sc.sizes) b.append(sizesLine(sc.sizes));
      if (sc && sc.description) b.append(descBlock(sc.description));
    }
    if (r.reason) b.append(el('p', { class: 'v-reason' }, r.reason));
    // A check that did not run or failed to run says why in its messages: shown, not in details.
    if (r.verdict === 'not_run' || r.verdict === 'error') {
      (r.messages || []).filter((m) => typeof m === 'string').forEach((m) => b.append(el('p', { class: 'v-reason' }, m)));
    }
    // What was compared.
    compareLines(r, data).forEach((x) => b.append(x));
    if (r.method === 'symbolic') b.append(el('p', { class: 'v-meta' }, S.vm_symbolicNote));
    // The record's figure, drawn by psgs.
    if (r.svg) {
      const f = el('div', { class: 'v-fig', html: r.svg });
      b.append(f);
      if (r.svg_points) b.append(el('p', { class: 'v-meta' }, fmt('v_pointsCut', r.svg_points)));
    }
    if (r.sweep && r.sweep.targets) b.append(sweepList(r.sweep));
    // The rows, collapsed.
    const rows = (r.table || []).filter((x) => x && typeof x === 'object');
    if (rows.length > 1) b.append(tableBlock(rows, r.rows_total));
    // The assumptions this check rests on, with their status in this scenario.
    const rs = r.rests_on && typeof r.rests_on === 'object' ? r.rests_on : {};
    if (Object.keys(rs).length && !solo) b.append(el('div', { class: 'v-rec-rests' }, el('span', { class: 'v-k' }, S.v_restsOn), chips(Object.keys(rs), rs)));
    if (r.diagnosis && S['vd_' + r.diagnosis] && !solo) b.append(el('p', { class: 'v-diag', 'data-diagnosis': r.diagnosis }, S['vd_' + r.diagnosis]));
    b.append(recordDetails(r));
    return d;
  }

  function sizesLine(z) {
    const parts = [];
    ['individuals', 'sites', 'generations', 'replicates'].forEach((k) => {
      if (z[k] === undefined || z[k] === null) return;
      // A count by level ({founders: 5, population: 6}) is named first.
      parts.push(typeof z[k] === 'object' ? S['vz_' + k] + ' ' + num(z[k]) : num(z[k]) + ' ' + S['vz_' + k]);
    });
    if (z.profile) parts.push(fmt('v_profile', { p: z.profile }));
    return el('p', { class: 'v-meta v-sizes' }, parts.join(' · '));
  }

  // What was compared (design 7.3), from the record's own fields: a regression row says
  // "slope 1.001 against 1 across 200 variants"; where the plan says what quantity is measured
  // (measured_as), that comes first and the numbers are its two values; "left" and "right" only
  // when the check is the statement's two sides as written.
  function compareLines(r, data) {
    const out = [];
    const has = (v) => v !== null && v !== undefined;
    const ma = data && data.measured_as;
    const rows = (r.table || []).filter((x) => x && typeof x === 'object');
    const row = rows.length === 1 ? rows[0] : null;
    const side = (v) => (typeof v === 'string' ? el('code', {}, v) : num(v));
    if (ma && (ma.lhs || ma.rhs) && r.check !== 'sensitivity') {
      out.push(el('p', { class: 'v-measured' }, el('span', { class: 'v-k' }, S.v_measuredAs), ' ',
        el('code', {}, String(ma.lhs || '')), ' ' + S.v_against + ' ', el('code', {}, String(ma.rhs || ''))));
    }
    const bits = [];
    let head = null;
    if (row && row.coefficient && has(row.value)) {
      const sc = r.scenario && (V().scenarios || {})[r.scenario];
      const n = !row.pairs_by_relation && sc && sc.sizes && typeof sc.sizes.sites === 'number' ? sc.sizes.sites : null;
      head = fmt(n ? 'v_regressionN' : 'v_regression', { coef: row.coefficient, value: num(row.value), target: num(row.target), n: num(n) });
    } else if (has(r.lhs) || has(r.rhs)) {
      head = el('span');
      if (ma) head.append(side(r.lhs), ' ' + S.v_against + ' ', side(r.rhs));
      else {
        if (r.relation) head.append(el('span', { class: 'v-rel' }, S.v_left + ' ' + r.relation + ' ' + S.v_right), ': ');
        head.append(S.v_left + ' ', side(r.lhs), ', ' + S.v_right + ' ', side(r.rhs));
      }
    }
    if (has(r.deviation) && (head || has(r.band))) bits.push(fmt('v_deviation', { d: num(r.deviation) }));
    if (row && Array.isArray(row.interval)) bits.push(fmt('v_interval', { lo: num(row.interval[0]), hi: num(row.interval[1]) }));
    if (has(r.band)) bits.push(fmt('v_band', { b: num(r.band) }));
    if (head || bits.length) {
      const p = el('p', { class: 'v-compare' });
      if (head) p.append(head);
      if (bits.length) p.append((head ? '; ' : '') + bits.join(', '));
      p.append('.');
      out.push(p);
    }
    return out;
  }

  function sweepList(sw) {
    const ul = el('ul', { class: 'v-because' });
    (sw.targets || []).forEach((t) => {
      if (!t || typeof t !== 'object') return;
      const li = el('li', {}, el('code', {}, String(t.id || '')));
      if (t.own_verdict) li.append(' ', el('span', { class: 'v-pill', 'data-verdict': t.own_verdict }, S['vv_' + t.own_verdict] || t.own_verdict));
      ul.append(li);
    });
    return ul.childNodes.length ? ul : el('span');
  }

  function tableBlock(rows, total) {
    const keys = [];
    rows.forEach((x) => Object.keys(x).forEach((k) => {
      if (!keys.includes(k) && k !== 'flags' && k !== 'messages') keys.push(k);
    }));
    const t = el('table', { class: 'v-table' });
    t.append(el('thead', {}, el('tr', {}, ...keys.map((k) => el('th', {}, k.replace(/_/g, ' '))))));
    const tb = el('tbody');
    rows.forEach((x) => tb.append(el('tr', {}, ...keys.map((k) => el('td', { 'data-verdict': k === 'verdict' ? x[k] : null }, k === 'verdict' ? (S['vv_' + x[k]] || x[k] || '') : num(x[k]))))));
    t.append(tb);
    const label = total && total > rows.length ? fmt('v_rowsCut', { shown: rows.length, total }) : S.v_rows + ' (' + rows.length + ')';
    return el('details', { class: 'v-sub' }, el('summary', {}, label), el('div', { class: 'v-scroll' }, t));
  }

  function kv(pairs) {
    const dl = el('dl', { class: 'v-kv' });
    pairs.forEach(([k, v]) => {
      if (v === null || v === undefined || v === '' || (Array.isArray(v) && !v.length)) return;
      dl.append(el('dt', {}, k), el('dd', {}, typeof v === 'object' && v.nodeType ? v : (Array.isArray(v) && typeof v[0] === 'string' ? v.join(', ') : num(v))));
    });
    return dl;
  }

  function recordDetails(r) {
    const prov = r.provenance || {};
    const msgs = (r.messages || []).filter((m) => typeof m === 'string');
    const d = el('details', { class: 'v-sub v-details' }, el('summary', {}, S.v_details),
      kv([[S.vk_tolerance, r.tolerance], [S.vk_z, r.z], [S.vk_se, r.se], [S.vk_confidence, r.confidence_z],
        [S.vk_quantile, r.quantile], [S.vk_df, r.df], [S.vk_replicates, r.replicates],
        [S.vk_needed, r.replicates_needed], [S.vk_flags, (r.flags || []).map((f) => f.replace(/_/g, ' '))],
        [S.vk_check, prov.check], [S.vk_tool, [prov.tool, prov.code].filter(Boolean)]]));
    if (msgs.length) d.append(el('ul', { class: 'v-msgs' }, ...msgs.map((m) => el('li', {}, m))));
    return d;
  }

  function detailsBlock(it, data) {
    const r = it.rollup || {};
    const run = V().run || {};
    const pairs = [
      [S.vk_kind, [it.claim_kind || it.assumption_kind || it.kind].filter(Boolean)],
      [S.vk_relation, it.relation ? [it.relation] : null],
      [S.vk_measured, data.measured_as ? el('code', {}, data.measured_as.lhs + '  ' + (it.relation || '') + '  ' + data.measured_as.rhs) : null],
      [S.vk_tolerance, data.tolerance && Object.keys(data.tolerance).length ? data.tolerance : null],
      [S.vk_counts, r.counts && Object.keys(r.counts).length ? r.counts : null],
      [S.vk_flags, (r.flags || []).map((f) => f.replace(/_/g, ' '))],
      [S.vk_stale, r.stale === 'unknown' ? [S.vk_unknown] : (r.stale ? [S.v_yes] : null)],
      [S.vk_tools, run.tools],
      [S.vk_digest, data.digest ? [String(data.digest).slice(0, 12)] : null],
      [S.vk_plan, run.plan_digest ? [String(run.plan_digest).slice(0, 12)] : null],
    ];
    const d = el('details', { class: 'v-sub v-details' }, el('summary', {}, S.v_details), kv(pairs));
    if (V().report && it.slug) {
      d.append(el('p', {}, el('a', { href: V().report + '#' + it.slug, target: '_blank', rel: 'noopener' }, S.v_report)));
    }
    return el('div', { class: 'vblock' }, d);
  }

  function notesBlock(it) {
    if (!it.note && !it.provisional) return null;
    const d = el('details', { class: 'v-sub v-notes' },
      el('summary', {}, S.v_notes, ' ', el('span', { class: 'v-agent' }, S.v_notesBy)));
    if (it.note) d.append(el('p', {}, it.note));
    if (it.provisional) d.append(el('p', {}, el('span', { class: 'v-k' }, S.v_provisional), ' ', it.provisional));
    return el('div', { class: 'vblock' }, d);
  }

  // ---- the top bar (7.7) -----------------------------------------------------------------------

  function topbarLines() {
    const bar = document.getElementById('topbar');
    if (!bar) return;
    const space = bar.querySelector('.tb-space');
    if (!V().run.evidential) {
      // The notice opens the key to the markers, which says what a toy run is.
      const b = el('button', { class: 'tb-note tb-toy', type: 'button', title: S.v_toyRunTitle }, S.v_toyRun);
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        const menu = reader.openMenu();
        const key = menu && menu.querySelector('.vm-legend');
        if (key) key.open = true;
      });
      bar.insertBefore(b, space.nextSibling);
    }
    if (V().document && V().document.matches === false) {
      bar.insertBefore(el('span', { class: 'tb-note', title: S.v_otherVersionTitle },
        fmt('v_otherVersion', { commit: V().document.commit || '?' })), space.nextSibling);
    }
  }

  // ---- the key to the markers (7.2), a panel of the view menu ------------------------------------

  function legend() {
    const rows = [
      ['confirmed', 'lg_confirmed'], ['partly', 'lg_partly'], ['inconclusive', 'lg_inconclusive'],
      ['discrepancy', 'lg_discrepancy'], ['error', 'lg_error'], ['not_run', 'lg_not_run'],
      ['not_checkable', 'lg_not_checkable'], ['definition', 'lg_definition'],
    ].map(([st, k]) => el('li', {}, glyph(st), el('span', {}, S[k])));
    rows.push(el('li', {}, glyph('confirmed', { square: true }), el('span', {}, S.lg_square)));
    rows.push(el('li', {}, glyph('confirmed', { toy: true }), el('span', {}, S.lg_toy)));
    rows.push(el('li', {}, glyph('confirmed', { stale: true }), el('span', {}, S.lg_stale)));
    rows.push(el('li', {}, el('span', { class: 'lg-n' }, '2'), el('span', {}, S.lg_count)));
    const d = el('details', { class: 'vm-legend' }, el('summary', {}, S.lg_title));
    if (!V().run.evidential) d.append(el('p', { class: 'lg-toyrun' }, S.lg_toyRun));
    d.append(el('ul', { class: 'lg-list' }, ...rows));
    return d;
  }

  // ---- start ----------------------------------------------------------------------------------

  reader.on('init', () => {
    if (!V()) {
      document.documentElement.classList.add('no-verification');
      return;
    }
    document.documentElement.classList.add('has-verification');
    locatePlaces();
    reader.menuExtras.push(legend);
    topbarLines();
    buildMarkers();
    reader.cardSections.push(section);
    reader.on('layout', schedule);
    reader.on('prefs', schedule);
    reader.on('cards', schedule);
    window.addEventListener('resize', schedule);
    window.addEventListener('load', schedule);
    if (window.ResizeObserver) new ResizeObserver(schedule).observe(reader.article);
    // Chips of items with no box of their own open the item's card.
    document.addEventListener('click', (e) => {
      const c = e.target.closest && e.target.closest('[data-vitem]');
      if (!c) return;
      e.preventDefault();
      reader.openItem(c.getAttribute('data-vitem'));
    });
    // A card title of a quoted stretch leads to it and tints it.
    const go = reader.goToObject;
    reader.goToObject = function (obj) {
      if (obj && obj.kind === 'vplace') { goToPlace(obj.id); return; }
      go(obj);
    };
    reader.verification = { placeOf, combine, shown, stateLine, placeLine, openItem: reader.openItem, place };
  });
})();
