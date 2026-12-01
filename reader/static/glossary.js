// Glossary previews and cards (design 6.3, 6.4), from data/glossary.js:
//
//   reader.register("glossary", {schema: "psgw.reader_glossary/1", order: [id, ...],
//     entries: {id: {term, symbol, kind, definition, domain, forms: [...], related: [id, ...],
//                    draft, home}}})
//
// symbol, definition, domain and forms are HTML with the math already typeset; home is the id
// of the element that introduces the entry (a labeled display or a section), or null, in which
// case the introducing term (.term.home) is used.
(function () {
  'use strict';
  const reader = window.reader;
  const S = reader.S;
  const el = reader.el;

  const data = () => reader.data.glossary;
  const entry = (id) => (data() && data().entries[id]) || null;
  const html = (cls, h) => el('span', { class: cls, html: h });

  function title(e, id) {
    const t = el('span', { class: 'card-title-text g-title' });
    if (e.symbol) t.append(html('g-sym', e.symbol), ' ');
    t.append(el('span', { class: 'g-term' }, e.term));
    if (e.draft) t.append(' ', el('span', { class: 'g-draft', title: S.draftTitle }, S.draft));
    t.setAttribute('data-entry', id);
    return t;
  }

  reader.kinds.gloss = {
    has: (id) => !!entry(id),
    title: (o) => title(entry(o.id), o.id),
    preview(o) {
      const e = entry(o.id);
      return el('div', { class: 'pv-gloss' },
        el('div', { class: 'pv-gloss-title' }, title(e, o.id)),
        el('div', { class: 'g-def', html: e.definition }));
    },
    body(o) {
      const e = entry(o.id);
      const b = el('div', { class: 'g-card' }, el('div', { class: 'g-def', html: e.definition }));
      if (e.domain) {
        const d = el('div', { class: 'g-domain' });
        if (e.symbol) d.append(html('g-sym', e.symbol));
        d.append(el('span', { class: 'g-in' }, '∈'), html('g-dom', e.domain));
        b.append(d);
      }
      if (e.forms && e.forms.length) {
        const f = el('div', { class: 'g-forms' }, el('span', { class: 'g-label' }, S.otherForms));
        e.forms.forEach((h, i) => { if (i) f.append(', '); f.append(html('g-form', h)); });
        b.append(f);
      }
      const rel = (e.related || []).filter((r) => entry(r));
      if (rel.length) {
        const r = el('div', { class: 'g-related' }, el('span', { class: 'g-label' }, S.related));
        rel.forEach((id) => r.append(el('span', { class: 'g-rel', 'data-gloss': id, tabindex: '0' }, entry(id).term)));
        b.append(r);
      }
      return b;
    },
    // Where the card's title leads: the entry's home, else the introducing term.
    home(o) {
      const e = entry(o.id);
      return (e && e.home && reader.target(e.home)) ||
        reader.article.querySelector('.term.home[data-gloss="' + CSS.escape(o.id) + '"]') ||
        reader.article.querySelector('[data-gloss="' + CSS.escape(o.id) + '"]');
    },
  };

  // A term in prose responds only when it is marked: its home always, otherwise according to
  // the underline setting (the first in each lowest-level section, all, or none).
  reader.termActive = function (t) {
    if (!t.classList.contains('term')) return true;
    if (!entry(t.getAttribute('data-gloss'))) return false;
    if (t.classList.contains('home')) return true;
    const mode = reader.prefs.get('underlines');
    return mode === 'all' || (mode === 'first' && t.classList.contains('first'));
  };

  reader.on('init', () => {
    if (!data()) {
      document.documentElement.classList.add('no-glossary');
      return;
    }
    // Mark the first occurrence of each entry in each lowest-level section.
    const seen = new Map(); // section -> Set of ids
    reader.article.querySelectorAll('.term[data-gloss]').forEach((t) => {
      const sec = t.closest('section') || reader.article;
      const id = t.getAttribute('data-gloss');
      if (!seen.has(sec)) seen.set(sec, new Set());
      const ids = seen.get(sec);
      if (!ids.has(id)) { ids.add(id); t.classList.add('first'); }
    });
    // Symbols with an entry respond to the pointer; the others stay plain.
    reader.article.querySelectorAll('.katex [data-gloss]').forEach((s) => {
      if (entry(s.getAttribute('data-gloss'))) s.classList.add('sym');
    });
  });
})();
