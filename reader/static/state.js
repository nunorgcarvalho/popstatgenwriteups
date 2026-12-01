// The reader's shared state: the data registry, remembered view choices, small helpers.
// Loaded in <head>, before anything is drawn, so that the theme and the view switches apply
// to the first paint. Classic scripts on one namespace (not modules), so the site also works
// when opened from disk (file://), where browsers refuse module scripts.
(function () {
  'use strict';

  const S = window.PSGW_STRINGS || {};
  const root = document.documentElement;

  const reader = (window.reader = window.reader || {});
  reader.S = S;

  // Fill `{name}` slots of an interface phrase.
  reader.fmt = function (key, vars) {
    const s = S[key] === undefined ? key : S[key];
    return s.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] !== undefined ? vars[k] : ''));
  };

  // ---- data files ---------------------------------------------------------------------------
  // A data file is a script that calls reader.register(name, value) (design 2.3). Files listed
  // in the page are registered before the interface starts; others are loaded on demand.
  reader.data = reader.data || {};
  const waiting = {};
  reader.register = function (name, value) {
    reader.data[name] = value;
    if (waiting[name]) { waiting[name].forEach((fn) => fn(value)); delete waiting[name]; }
  };
  reader.load = function (name) {
    if (reader.data[name] !== undefined) return Promise.resolve(reader.data[name]);
    return new Promise((resolve, reject) => {
      (waiting[name] = waiting[name] || []).push(resolve);
      const s = document.createElement('script');
      s.src = 'data/' + name + '.js';
      s.onerror = () => reject(new Error('cannot load data/' + name + '.js'));
      document.head.appendChild(s);
    });
  };

  // ---- remembered view choices --------------------------------------------------------------
  const KEY = 'psgw-reader:view';
  const defaults = { underlines: 'first', markers: 'on', notes: 'shown', changes: 'marked', theme: 'system' };
  let saved = {};
  try { saved = JSON.parse(window.localStorage.getItem(KEY) || '{}') || {}; } catch (e) { saved = {}; }
  const prefs = Object.assign({}, defaults, saved);

  function apply() {
    if (prefs.theme === 'light' || prefs.theme === 'dark') root.setAttribute('data-theme', prefs.theme);
    else root.removeAttribute('data-theme');
    root.setAttribute('data-underlines', prefs.underlines);
    root.setAttribute('data-markers', prefs.markers);
    root.setAttribute('data-notes', prefs.notes);
    root.setAttribute('data-changes', prefs.changes);
  }
  apply();

  reader.prefs = {
    get: (k) => prefs[k],
    set(k, v) {
      prefs[k] = v;
      apply();
      try {
        const keep = {};
        for (const p in prefs) if (prefs[p] !== defaults[p]) keep[p] = prefs[p];
        window.localStorage.setItem(KEY, JSON.stringify(keep));
      } catch (e) { /* storage unavailable: the choice lasts for this visit */ }
      reader.emit('prefs', { key: k, value: v });
    },
  };

  // ---- events -------------------------------------------------------------------------------
  const listeners = {};
  reader.on = (name, fn) => { (listeners[name] = listeners[name] || []).push(fn); };
  reader.emit = (name, detail) => { (listeners[name] || []).forEach((fn) => fn(detail)); };

  // ---- helpers ------------------------------------------------------------------------------
  // el('div', {class: 'x', onclick: fn}, child, 'text', ...)
  reader.el = function (tag, attrs) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const k in attrs) {
        const v = attrs[k];
        if (v === null || v === undefined || v === false) continue;
        if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2), v);
        else if (k === 'html') node.innerHTML = v;
        else node.setAttribute(k, v === true ? '' : v);
      }
    }
    for (let i = 2; i < arguments.length; i++) {
      const c = arguments[i];
      if (c === null || c === undefined || c === false) continue;
      node.append(c.nodeType ? c : document.createTextNode(String(c)));
    }
    return node;
  };

  // A copy of a part of the article for a preview or a card. Ids move to data-clone-of, so the
  // page never has two elements with one id; verification anchors are dropped.
  reader.copy = function (node) {
    const c = node.cloneNode(true);
    const all = [c, ...c.querySelectorAll('[id]')];
    for (const n of all) {
      if (n.id) { n.setAttribute('data-clone-of', n.id); n.removeAttribute('id'); }
    }
    c.querySelectorAll('.vq').forEach((n) => n.remove());
    return c;
  };

  // The element an id names, in the article only (never a copy in a card).
  reader.target = function (id) {
    const n = id ? document.getElementById(id) : null;
    return n && reader.article && reader.article.contains(n) ? n : null;
  };

  // Hooks with which later layers (glossary, verification) add to a card. Each is called as
  // fn(card) with card = {key, kind, target, body} after the card's own content is drawn.
  reader.cardSections = reader.cardSections || [];
})();
