// The reader's frame and behaviors (design 5.1 to 5.5): top bar, view menu, narrow-window
// drawers, what a click does, navigation with a way back, display fitting, addresses and keys.
// Loaded last; the other scripts register on reader.on('init').
(function () {
  'use strict';
  const reader = window.reader;
  const S = reader.S;
  const el = reader.el;
  const root = document.documentElement;

  reader.article = document.getElementById('article');
  if (!reader.article) return;

  const NARROW_CARDS = '(max-width: 1199.98px)';
  const NARROW_OUTLINE = '(max-width: 899.98px)';
  const narrowCards = () => window.matchMedia(NARROW_CARDS).matches;
  const narrowOutline = () => window.matchMedia(NARROW_OUTLINE).matches;

  let topbar;
  reader.topbarHeight = () => (topbar ? topbar.getBoundingClientRect().height : 0);

  // ---- triggers -----------------------------------------------------------------------------
  // A trigger is an element that points at something: a reference (data-ref, also inside math)
  // or a glossary symbol or term (data-gloss). The number beside a display is not a trigger.
  reader.triggerAt = function (node) {
    if (!node || !node.closest) return null;
    const t = node.closest('[data-ref], [data-gloss]');
    if (!t) return null;
    if (t.hasAttribute('data-gloss') && !reader.termActive(t)) return null;
    if (t.closest('#topbar, #outline, .view-menu')) return null;
    return t;
  };

  // ---- top bar ------------------------------------------------------------------------------
  let cardsBtn, menu, menuBtn, backBtn, toast;

  function buildTopbar() {
    const h1 = reader.article.querySelector('.doc-title, h1');
    const title = el('a', { class: 'tb-title', href: '#', onclick: (e) => { e.preventDefault(); window.scrollTo(0, 0); } });
    if (h1) title.append(...reader.copy(h1).childNodes);
    const outlineBtn = el('button', {
      class: 'tb-btn tb-outline', type: 'button', 'aria-label': S.outline, title: S.outline,
      onclick: () => reader.setOutlineOpen(!root.classList.contains('outline-open')),
    }, icon('outline'));
    cardsBtn = el('button', {
      class: 'tb-btn tb-cards', type: 'button', title: S.cards,
      onclick: () => reader.setDrawer(!root.classList.contains('cards-open'), true),
    }, el('span', { class: 'tb-label' }, S.cards), el('span', { class: 'tb-count' }, '0'));
    menuBtn = el('button', {
      class: 'tb-btn tb-view', type: 'button', 'aria-label': S.view, title: S.view,
      'aria-haspopup': 'true', 'aria-expanded': 'false',
      onclick: (e) => { e.stopPropagation(); toggleMenu(); },
    }, icon('dots'));
    topbar = el('header', { id: 'topbar', class: 'topbar' },
      outlineBtn, title, el('span', { class: 'tb-space' }), cardsBtn, menuBtn);
    document.body.prepend(topbar);

    backBtn = el('button', { class: 'back-pill', type: 'button', onclick: () => history.back() },
      el('span', { class: 'back-arrow', 'aria-hidden': 'true' }, '↩'), ' ', S.back);
    toast = el('div', { class: 'toast', role: 'status', 'aria-live': 'polite' });
    document.body.append(el('div', { class: 'floaters' }, backBtn, toast));
  }

  function icon(name) {
    const paths = {
      outline: 'M3 5h14M3 10h10M3 15h12',
      dots: 'M4.5 10h.01M10 10h.01M15.5 10h.01',
    };
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'icon icon-' + name);
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', paths[name]);
    svg.append(p);
    return svg;
  }

  // ---- view menu (5.5) ----------------------------------------------------------------------
  function buildMenu() {
    const rows = [];
    const has = (sel) => !!reader.article.querySelector(sel);
    if (reader.data.glossary && has('.term[data-gloss]')) {
      rows.push(['underlines', S.menuUnderlines, [['first', S.underlinesFirst], ['all', S.underlinesAll], ['none', S.underlinesNone]]]);
    }
    if (reader.data.verification) rows.push(['markers', S.menuMarkers, [['on', S.on], ['off', S.off]]]);
    if (has('.note')) rows.push(['notes', S.menuNotes, [['shown', S.shown], ['hidden', S.hidden]]]);
    if (has('.rev')) rows.push(['changes', S.menuChanges, [['marked', S.changesMarked], ['accepted', S.changesAccepted]]]);
    rows.push(['theme', S.menuTheme, [['system', S.themeSystem], ['light', S.themeLight], ['dark', S.themeDark]]]);

    menu = el('div', { class: 'view-menu', role: 'dialog', 'aria-label': S.view, hidden: true });
    rows.forEach(([key, label, options]) => {
      const group = el('div', { class: 'seg', role: 'radiogroup', 'aria-label': label, 'data-pref': key });
      options.forEach(([value, text]) => {
        group.append(el('button', {
          type: 'button', role: 'radio', 'data-value': value, class: 'seg-opt',
          onclick: () => { reader.prefs.set(key, value); syncMenu(); },
        }, text));
      });
      menu.append(el('div', { class: 'vm-row' }, el('div', { class: 'vm-label' }, label), group));
    });
    // Other layers add panels below the switches (verify.js: the key to the markers).
    (reader.menuExtras || []).forEach((make) => { const x = make(); if (x) menu.append(x); });
    document.body.append(menu);
    syncMenu();
    document.addEventListener('click', (e) => {
      if (!menu.hidden && !menu.contains(e.target) && e.target !== menuBtn) toggleMenu(false);
    });
  }

  function syncMenu() {
    menu.querySelectorAll('.seg').forEach((g) => {
      const v = reader.prefs.get(g.getAttribute('data-pref'));
      g.querySelectorAll('.seg-opt').forEach((b) => b.setAttribute('aria-checked', String(b.getAttribute('data-value') === v)));
    });
  }

  reader.menuExtras = reader.menuExtras || [];
  reader.openMenu = function () { toggleMenu(true); return menu; };

  function toggleMenu(force) {
    const show = force === undefined ? menu.hidden : force;
    menu.hidden = !show;
    menuBtn.setAttribute('aria-expanded', String(show));
    if (show) {
      const r = menuBtn.getBoundingClientRect();
      menu.style.top = Math.round(r.bottom + 6) + 'px';
      menu.style.right = Math.round(document.documentElement.clientWidth - r.right) + 'px';
    }
  }

  // ---- narrow windows -----------------------------------------------------------------------
  // Below about 1200 px the cards are a drawer over the page; below about 900 px the outline is
  // behind a button, so that the article keeps its measure (design 5.1 says about 800 px).
  reader.setDrawer = function (open, byUser) {
    if (open && !narrowCards()) open = false;
    if (open && !byUser && !narrowCards()) return;
    root.classList.toggle('cards-open', !!open);
  };
  reader.setOutlineOpen = function (open) {
    root.classList.toggle('outline-open', !!open && narrowOutline());
  };

  reader.on('cards', ({ count }) => {
    if (!cardsBtn) return;
    cardsBtn.querySelector('.tb-count').textContent = String(count);
    root.classList.toggle('has-cards', count > 0);
    if (count === 0) root.classList.remove('cards-open');
  });

  // ---- navigation and the way back ----------------------------------------------------------
  // Every jump (a card title, a section reference, the outline, an address) is a history entry,
  // so the "back" control and the browser's Back button both return to where the reader was.
  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
  const depth = () => (history.state && history.state.depth) || 0;
  let lastPop = 0;

  function scrollToElement(target, how) {
    const bar = reader.topbarHeight();
    const r = target.getBoundingClientRect();
    let y;
    if (how === 'start') {
      y = window.scrollY + r.top - bar - 12;
    } else {
      // An object is placed a little above the middle, with what leads up to it in view.
      const room = window.innerHeight - bar;
      y = window.scrollY + r.top - bar - Math.max(12, Math.min(room * 0.25, room - r.height - 12));
    }
    window.scrollTo({ top: Math.max(0, Math.round(y)), behavior: 'instant' });
  }

  function flashTarget(node) {
    node.classList.remove('flash-target');
    void node.offsetWidth;
    node.classList.add('flash-target');
    setTimeout(() => node.classList.remove('flash-target'), 1600);
  }

  function idOf(node) { return node.id || node.getAttribute('data-clone-of') || ''; }

  reader.navigate = function (target, opts) {
    if (!target) return;
    const o = Object.assign({ push: true, flash: true }, opts);
    const isSection = target.matches('section, h2, h3, h4, h5, h6');
    if (o.push) {
      history.replaceState(Object.assign({}, history.state, { y: window.scrollY }), '');
      history.pushState({ depth: depth() + 1, y: null }, '', '#' + idOf(target));
    }
    scrollToElement(target, isSection ? 'start' : 'object');
    if (o.flash && !isSection) {
      flashTarget(target.closest('.display') || target);
      if (target.closest('.katex-tag, .tag')) flashTarget(target);
    }
    syncBack();
  };

  reader.goToObject = function (obj) {
    let target = obj.target;
    if (obj.kind === 'gloss') target = reader.kinds.gloss.home(obj);
    reader.setDrawer(false);
    reader.navigate(target);
  };

  function syncBack() { backBtn.classList.toggle('shown', depth() > 0); }

  window.addEventListener('popstate', (e) => {
    lastPop = performance.now();
    const y = e.state && typeof e.state.y === 'number' ? e.state.y : null;
    const go = () => {
      if (y !== null) window.scrollTo({ top: y, behavior: 'instant' });
      else openAddress(false);
    };
    go();
    requestAnimationFrame(go); // after anything the browser does itself
    syncBack();
  });
  window.addEventListener('hashchange', () => {
    if (performance.now() - lastPop < 200) return;
    openAddress(false);
  });

  // ---- addresses (5.5) ----------------------------------------------------------------------
  // #<id> scrolls to the object with that id (the document's own label); #<id>?card also pins
  // its card.
  function parseAddress() {
    let h = decodeURIComponent(location.hash.replace(/^#/, ''));
    const card = /\?card$/.test(h);
    if (card) h = h.replace(/\?card$/, '');
    return { id: h, card };
  }
  function openAddress(initial) {
    const { id, card } = parseAddress();
    const target = reader.target(id);
    if (!target) return;
    reader.navigate(target, { push: false, flash: !initial });
    if (card) {
      const obj = reader.objectOf(target);
      if (obj && obj.kind !== 'section') reader.cards.pin(obj);
    }
  }

  // ---- copying a link from a display's number -----------------------------------------------
  function tagLineAt(tag, e) {
    const direct = e.target.closest('[data-type="equation"]');
    if (direct && tag.contains(direct)) return direct;
    // A click beside the number (on a parenthesis): the numbered line nearest the pointer.
    let best = null;
    let bestD = Infinity;
    tag.querySelectorAll('[data-number]').forEach((n) => {
      const r = n.getBoundingClientRect();
      const d = Math.abs((r.top + r.bottom) / 2 - e.clientY);
      if (d < bestD) { bestD = d; best = n; }
    });
    return best || tag.closest('.display');
  }

  function showToast(text) {
    toast.textContent = text;
    toast.classList.add('shown');
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.remove('shown'), 1400);
  }

  function copyText(text) {
    const fallback = () => {
      const ta = el('textarea', { style: 'position:fixed;opacity:0;top:0;left:0' });
      ta.value = text;
      document.body.append(ta);
      ta.select();
      try { document.execCommand('copy'); } catch (e) { /* nothing more to try */ }
      ta.remove();
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).catch(fallback);
    } else {
      fallback();
    }
  }

  function copyLink(node) {
    const id = idOf(node);
    if (!id) return;
    const url = location.href.split('#')[0] + '#' + id;
    copyText(url);
    reader.lastCopiedLink = url;
    showToast(S.linkCopied);
  }

  // ---- clicks -------------------------------------------------------------------------------
  // A figure opens enlarged on click (4.6); a click or Esc closes it.
  let lightbox = null;
  function closeLightbox() { if (!lightbox) return false; lightbox.remove(); lightbox = null; return true; }
  function openLightbox(img) {
    closeLightbox();
    const copy = img.cloneNode(true);
    copy.removeAttribute('id');
    copy.removeAttribute('width');
    copy.removeAttribute('height');
    if (copy.tagName.toLowerCase() === 'img' && img.getAttribute('data-w')) {
      // Twice the size it has in the PDF, within the window.
      copy.style.width = 'min(94vw, ' + (2 * parseFloat(img.getAttribute('data-w')) * 4 / 3) + 'px)';
    } else {
      copy.style.width = 'min(94vw, 1200px)';
    }
    lightbox = el('div', { class: 'lightbox', role: 'dialog', onclick: closeLightbox }, copy);
    document.body.append(lightbox);
  }

  function onClick(e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const pic = e.target.closest && e.target.closest('figure[data-type="figure"] img.figure-svg, figure[data-type="figure"] > svg');
    if (pic && !e.target.closest('.lightbox')) {
      e.preventDefault();
      reader.popover.closeAll();
      openLightbox(pic);
      return;
    }
    const tag = e.target.closest('.display .katex-tag, .display .tag');
    if (tag) {
      e.preventDefault();
      copyLink(tagLineAt(tag, e));
      return;
    }
    const trigger = reader.triggerAt(e.target);
    if (!trigger) return;
    const obj = reader.resolve(trigger);
    if (!obj) return;
    e.preventDefault();
    reader.popover.closeAll();
    if (obj.kind === 'section') {
      reader.setDrawer(false);
      reader.navigate(obj.target);
    } else {
      reader.cards.pin(obj);
    }
  }

  function onKey(e) {
    if (e.target.closest && e.target.closest('input, textarea, select, [contenteditable]')) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === 'Escape') {
      if (closeLightbox()) return;
      if (!menu.hidden) { toggleMenu(false); return; }
      if (reader.popover.closeAll()) return;
      if (root.classList.contains('outline-open')) { reader.setOutlineOpen(false); return; }
      reader.cards.closeTop();
      return;
    }
    if (e.key === 'Enter') {
      const trigger = reader.triggerAt(e.target);
      if (trigger && !trigger.matches('a[href]')) { onClick({ target: trigger, button: 0, preventDefault() {} }); }
      return;
    }
    if (e.key === '[') { e.preventDefault(); reader.outline.step(-1); }
    else if (e.key === ']') { e.preventDefault(); reader.outline.step(1); }
  }

  // ---- display fitting (4.5) ----------------------------------------------------------------
  // A display wider than its column first extends into the gutter, then is scaled down to no
  // less than `floor` (80 % in the article, 70 % in a card), and only then scrolls sideways
  // inside its own block. Before any of that, a numbered display that cannot be centered beside
  // its number is set against the number, as amsmath does.
  const TAG_GAP_EM = 0.75;
  const MARK_ROOM = 22;   // px a status marker needs at the gutter's outer edge (verify.js)

  reader.fit = function (scope, opts) {
    const o = Object.assign({ floor: 0.8, gutter: 0 }, opts);
    const displays = [...scope.querySelectorAll('.display')];
    if (!displays.length) return;
    // Reset (writes), then measure (reads), then apply (writes): one layout pass.
    displays.forEach((d) => {
      d.classList.remove('fit-shift', 'fit-extend', 'fit-scroll');
      const k = d.querySelector('.katex-display > .katex');
      if (k) k.style.fontSize = '';
    });
    const plans = displays.map((d) => {
      const k = d.querySelector('.katex-display > .katex');
      if (!k) return null;
      const html = k.querySelector(':scope > .katex-html');
      if (!html) return null;
      const bases = html.querySelectorAll(':scope > .katex-base, :scope > .base');
      const tag = html.querySelector(':scope > .katex-tag, :scope > .tag');
      let left = Infinity;
      let right = -Infinity;
      bases.forEach((b) => {
        const r = b.getBoundingClientRect();
        left = Math.min(left, r.left);
        right = Math.max(right, r.right);
      });
      if (!(right > left)) return null;
      const em = parseFloat(getComputedStyle(k).fontSize) || 16;
      const w = right - left;
      const tw = tag ? tag.getBoundingClientRect().width + TAG_GAP_EM * em : 0;
      const avail = d.clientWidth;
      // A display with a status marker leaves the marker its room at the gutter's edge.
      let extra = o.gutter && !d.closest('.box, figure, .preview, .card') ? o.gutter : 0;
      if (extra && d.hasAttribute('data-vmark')) extra = Math.max(0, extra - MARK_ROOM);
      return { d, k, w, tw, avail, extra };
    });
    plans.forEach((p) => {
      if (!p) return;
      const { d, k, w, tw, avail, extra } = p;
      const centered = w + 2 * tw;
      const flush = w + tw;
      d.style.setProperty('--tag-room', tw + 'px');
      if (centered <= avail) return;
      if (flush <= avail) { d.classList.add('fit-shift'); return; }
      const room = avail + extra;
      if (extra) d.classList.add('fit-extend');
      if (centered <= room) return;
      d.classList.add('fit-shift');
      if (flush <= room) return;
      const s = Math.max(o.floor, (room - 1) / flush);
      k.style.fontSize = (s * 100).toFixed(2) + '%';
      if (flush * s > room + 0.5) d.classList.add('fit-scroll');
    });
  };

  function gutterWidth() {
    return parseFloat(getComputedStyle(reader.article).paddingRight) || 0;
  }

  function fitArticle() {
    reader.fit(reader.article, { floor: 0.8, gutter: gutterWidth() });
    reader.emit('layout');
  }

  // ---- start --------------------------------------------------------------------------------
  function init() {
    buildTopbar();
    reader.emit('init');
    buildMenu();
    reader.article.addEventListener('focusin', (e) => {
      const t = reader.triggerAt(e.target);
      if (t && e.target.matches(':focus-visible')) reader.popover.show(t);
    });
    document.addEventListener('click', onClick);
    document.addEventListener('keydown', onKey);
    window.addEventListener('resize', () => {
      clearTimeout(init.resizeTimer);
      init.resizeTimer = setTimeout(() => {
        fitArticle();
        reader.cards.refit();
        if (!narrowCards()) root.classList.remove('cards-open');
        if (!narrowOutline()) root.classList.remove('outline-open');
      }, 120);
    });
    reader.on('prefs', () => syncMenu());
    fitArticle();
    syncBack();
    const ready = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
    ready.then(() => {
      fitArticle();
      reader.cards.refit();
      if (location.hash) openAddress(true);
      root.classList.add('reader-ready');
    });
  }

  // Every script at the end of <body> has run by DOMContentLoaded, whatever their order.
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
