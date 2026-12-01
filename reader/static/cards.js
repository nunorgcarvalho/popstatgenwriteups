// What a reference points at, how it previews, and the column of pinned cards (design 5.3, 5.4).
(function () {
  'use strict';
  const reader = window.reader;
  const S = reader.S;
  const el = reader.el;

  // ---- objects ------------------------------------------------------------------------------
  // An object is anything that can be previewed or pinned:
  //   {key, kind, id, target}  kind: equation | box | figure | table | cite | section | gloss
  // `target` is the element in the article (for an equation line: the line's span).
  reader.kinds = reader.kinds || {};

  const TYPES = { equation: 1, box: 1, figure: 1, table: 1, cite: 1, section: 1 };

  // The object an article element is (for addresses: #eq:x?card).
  reader.objectOf = function (target) {
    if (!target) return null;
    let kind = target.getAttribute('data-type');
    if (!kind && target.tagName === 'LI' && target.closest('.bibliography')) kind = 'cite';
    if (!TYPES[kind]) return null;
    return { key: target.id, kind, id: target.id, target };
  };

  // The object a trigger (an element with data-ref or data-gloss) points at, or null.
  reader.resolve = function (t) {
    if (!t) return null;
    const ref = t.getAttribute('data-ref');
    if (ref) {
      const target = reader.target(ref);
      if (!target) return null;
      const obj = reader.objectOf(target);
      if (!obj) return null;
      const declared = t.getAttribute('data-ref-type');
      if (declared === 'cite') obj.kind = 'cite';
      return obj;
    }
    const g = t.getAttribute('data-gloss');
    if (g && reader.kinds.gloss && reader.kinds.gloss.has(g)) {
      return { key: 'gloss:' + g, kind: 'gloss', id: g, target: null };
    }
    return null;
  };

  // ---- article objects ----------------------------------------------------------------------
  function numberOf(n) {
    const own = n.getAttribute('data-number');
    if (own) return own;
    const inner = n.querySelector('[data-number]');
    return inner ? inner.getAttribute('data-number') : '';
  }

  function displayCopy(obj) {
    const display = obj.target.closest('.display') || obj.target;
    const c = reader.copy(display);
    if (display !== obj.target) {
      const line = c.querySelector('[data-clone-of="' + CSS.escape(obj.id) + '"]');
      if (line) line.classList.add('hl-line');
    }
    return c;
  }

  function boxName(box) {
    const span = el('span', { class: 'card-title-text' });
    span.append(el('span', { class: 'box-id-title' }, reader.fmt('box', { id: box.getAttribute('data-box') })));
    const name = box.querySelector('.box-name');
    if (name) span.append(' ', ...reader.copy(name).childNodes);
    return span;
  }

  function citeNumber(li) {
    return li.getAttribute('data-number') ||
      String([...li.parentNode.children].indexOf(li) + 1);
  }

  // The headings above a section, outermost first: its place in the outline.
  function sectionPath(sec) {
    const path = [];
    for (let s = sec.parentElement && sec.parentElement.closest('section[data-type="section"]'); s;
      s = s.parentElement && s.parentElement.closest('section[data-type="section"]')) path.unshift(s);
    return path;
  }
  function headingOf(sec) {
    return sec.querySelector(':scope > h2, :scope > h3, :scope > h4, :scope > h5, :scope > h6');
  }
  function headingLine(sec, cls) {
    const h = headingOf(sec);
    const line = el('div', { class: cls });
    if (h) line.append(...reader.copy(h).childNodes);
    return line;
  }

  reader.kinds.equation = {
    title: (o) => reader.fmt('equation', { n: numberOf(o.target) }),
    preview: (o) => displayCopy(o),
    body: (o) => displayCopy(o),
  };
  reader.kinds.box = {
    title: (o) => boxName(o.target),
    preview: (o) => reader.copy(o.target),
    body(o) {
      const c = reader.copy(o.target);
      const head = c.querySelector('.box-head');
      if (head) head.remove();
      return c;
    },
  };
  reader.kinds.figure = {
    title: (o) => reader.fmt('figure', { n: numberOf(o.target) }),
    preview: (o) => reader.copy(o.target),
    body: (o) => reader.copy(o.target),
  };
  reader.kinds.table = {
    title: (o) => reader.fmt('table', { n: numberOf(o.target) }),
    preview: (o) => reader.copy(o.target),
    body: (o) => reader.copy(o.target),
  };
  reader.kinds.cite = {
    title: (o) => reader.fmt('citation', { n: citeNumber(o.target) }),
    preview(o) {
      const d = el('div', { class: 'pv-cite' }, el('span', { class: 'cite-num' }, reader.fmt('citation', { n: citeNumber(o.target) })), ' ');
      d.append(...reader.copy(o.target).childNodes);
      return d;
    },
    body(o) {
      const d = el('div', { class: 'card-cite' });
      d.append(...reader.copy(o.target).childNodes);
      return d;
    },
  };
  reader.kinds.section = {
    preview(o) {
      const d = el('div', { class: 'pv-section' });
      const path = sectionPath(o.target);
      if (path.length) {
        const p = el('div', { class: 'pv-path' });
        path.forEach((s, i) => {
          if (i) p.append(el('span', { class: 'pv-sep', 'aria-hidden': 'true' }, '›'));
          p.append(headingLine(s, 'pv-crumb'));
        });
        d.append(p);
      }
      d.append(headingLine(o.target, 'pv-heading'));
      return d;
    },
    // Sections navigate; they have no card.
  };

  // ---- the card column ----------------------------------------------------------------------
  let column, feed, clearBtn;
  const cards = new Map(); // key -> {node, obj}

  function build() {
    clearBtn = el('button', { class: 'cards-clear', type: 'button', onclick: () => reader.cards.clear() }, S.clearAll);
    const closeDrawer = el('button', {
      class: 'cards-hide icon-btn', type: 'button', 'aria-label': S.close, title: S.close,
      onclick: () => reader.setDrawer(false),
    }, '×');
    feed = el('div', { class: 'cards-feed' });
    column = el('aside', { id: 'cards', class: 'cards', 'aria-label': S.cards },
      el('div', { class: 'cards-head' }, clearBtn, closeDrawer), feed);
    document.body.append(column);
    update();
  }

  function update() {
    column.classList.toggle('empty', cards.size === 0);
    reader.emit('cards', { count: cards.size });
  }

  function flash(node) {
    node.classList.remove('flash');
    void node.offsetWidth; // restart the animation
    node.classList.add('flash');
  }

  function makeCard(obj) {
    const kind = reader.kinds[obj.kind];
    const title = kind.title(obj);
    const titleBtn = el('button', {
      class: 'card-title', type: 'button', title: S.goTo,
      onclick: () => reader.goToObject(obj),
    });
    if (typeof title === 'string') titleBtn.textContent = title; else titleBtn.append(title);
    const node = el('section', { class: 'card', 'data-key': obj.key, 'data-kind': obj.kind },
      el('header', { class: 'card-head' }, titleBtn,
        el('button', {
          class: 'card-close icon-btn', type: 'button', 'aria-label': S.close, title: S.close,
          onclick: () => reader.cards.close(obj.key),
        }, '×')),
      el('div', { class: 'card-body' }, kind.body(obj)));
    return node;
  }

  reader.cards = {
    pin(obj) {
      if (!obj || !reader.kinds[obj.kind] || !reader.kinds[obj.kind].body) return;
      let entry = cards.get(obj.key);
      if (entry) {
        feed.prepend(entry.node);
      } else {
        const node = makeCard(obj);
        entry = { node, obj };
        cards.set(obj.key, entry);
        feed.prepend(node);
        const body = node.querySelector('.card-body');
        reader.cardSections.forEach((fn) => fn({ key: obj.key, kind: obj.kind, target: obj.target, body }));
        if (reader.fit) reader.fit(body, { floor: 0.7 });
      }
      column.scrollTop = 0;
      flash(entry.node);
      update();
      reader.setDrawer(true);
    },
    close(key) {
      const entry = cards.get(key);
      if (!entry) return;
      entry.node.remove();
      cards.delete(key);
      update();
    },
    closeTop() {
      const first = feed.firstElementChild;
      if (!first) return false;
      reader.cards.close(first.getAttribute('data-key'));
      return true;
    },
    clear() {
      cards.forEach((e) => e.node.remove());
      cards.clear();
      update();
    },
    has: (key) => cards.has(key),
    keys: () => [...feed.children].map((n) => n.getAttribute('data-key')),
    count: () => cards.size,
    refit() { if (reader.fit) reader.fit(feed, { floor: 0.7 }); },
  };

  reader.on('init', build);
})();
