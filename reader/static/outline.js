// The outline (design 5.1): the document's section tree, fixed while scrolling. The current
// section is highlighted and kept in view; the levels below the current top-level section are
// open and the other top-level sections closed.
(function () {
  'use strict';
  const reader = window.reader;
  const S = reader.S;
  const el = reader.el;

  let nav, scroller;
  let items = []; // [{section, heading, link, li, level, parentIndex}]
  let current = -1;

  const levelOf = (h) => Number(h.tagName.slice(1));

  function build() {
    const sections = [...reader.article.querySelectorAll('section[data-type="section"]')];
    const rootList = el('ol', { class: 'outline-list' });
    const lists = [{ level: 0, list: rootList, index: -1 }];
    sections.forEach((section) => {
      const heading = section.querySelector(':scope > h2, :scope > h3, :scope > h4, :scope > h5, :scope > h6');
      if (!heading) return;
      const level = levelOf(heading);
      // Unnumbered headings below the top level (\paragraph) stay out, as in a table of contents.
      if (level > 2 && !section.hasAttribute('data-number')) return;
      while (lists.length > 1 && lists[lists.length - 1].level >= level) lists.pop();
      const parent = lists[lists.length - 1];
      const copy = reader.copy(heading);
      const num = copy.querySelector('.secnum');
      if (num) num.remove();
      const number = section.getAttribute('data-number') || '';
      const link = el('a', { class: 'o-link', href: '#' + section.id, 'data-section': section.id },
        number ? el('span', { class: 'o-num' }, number) : null,
        el('span', { class: 'o-title' }, ...copy.childNodes));
      const li = el('li', { class: 'o-item', 'data-level': String(level) }, link);
      const sub = el('ol', { class: 'outline-list' });
      li.append(sub);
      parent.list.append(li);
      const index = items.length;
      items.push({ section, heading, link, li, level, parentIndex: parent.index, top: index });
      lists.push({ level, list: sub, index });
    });
    items.forEach((it) => {
      if (!it.li.querySelector(':scope > ol > li')) it.li.querySelector(':scope > ol').remove();
      it.top = it.parentIndex < 0 ? items.indexOf(it) : items[it.parentIndex].top;
    });
    scroller = el('div', { class: 'outline-scroll' }, rootList);
    nav = el('nav', { id: 'outline', class: 'outline', 'aria-label': S.outline }, scroller);
    document.body.append(nav);

    nav.addEventListener('click', (e) => {
      const a = e.target.closest('a.o-link');
      if (!a) return;
      e.preventDefault();
      const it = items.find((x) => x.link === a);
      reader.navigate(it.section, { flash: false });
      reader.setOutlineOpen(false);
    });
  }

  // The current section: the last whose heading is above a line a fifth of the way down the
  // reading area.
  function locate() {
    const line = reader.topbarHeight() + 0.2 * (window.innerHeight - reader.topbarHeight());
    let found = -1;
    for (let i = 0; i < items.length; i++) {
      if (items[i].heading.getBoundingClientRect().top <= line + 1) found = i; else break;
    }
    return found;
  }

  function mark(index) {
    if (index === current) return;
    current = index;
    const onPath = new Set();
    for (let i = index; i >= 0; i = items[i].parentIndex) onPath.add(i);
    const top = index >= 0 ? items[index].top : -1;
    items.forEach((it, i) => {
      it.li.classList.toggle('current', i === index);
      it.li.classList.toggle('on-path', onPath.has(i) && i !== index);
      if (it.parentIndex < 0) it.li.classList.toggle('open', i === top);
    });
    if (index >= 0) {
      if (items[index].link.getAttribute('aria-current') !== 'location') {
        items.forEach((it) => it.link.removeAttribute('aria-current'));
        items[index].link.setAttribute('aria-current', 'location');
      }
      keepInView(items[index].link);
    } else {
      items.forEach((it) => it.link.removeAttribute('aria-current'));
    }
    reader.emit('section', { id: index >= 0 ? items[index].section.id : null });
  }

  function keepInView(link) {
    const s = scroller.getBoundingClientRect();
    const r = link.getBoundingClientRect();
    if (r.top < s.top + 8 || r.bottom > s.bottom - 8) {
      scroller.scrollTop += r.top - s.top - s.height / 3;
    }
  }

  let pending = false;
  function onScroll() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; mark(locate()); });
  }

  reader.outline = {
    current: () => (current >= 0 ? items[current].section.id : null),
    refresh: () => { current = -2; mark(locate()); },
    // [ and ]: the previous or next section, at any level.
    step(dir) {
      const at = locate();
      let i;
      if (dir > 0) i = at + 1;
      else {
        // From inside a section, [ first returns to its own heading.
        const h = at >= 0 ? items[at].heading.getBoundingClientRect().top : 0;
        i = at >= 0 && h < reader.topbarHeight() - 2 ? at : at - 1;
      }
      if (i < 0 || i >= items.length) return;
      reader.navigate(items[i].section, { push: false, flash: false });
    },
  };

  reader.on('init', () => {
    build();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    reader.on('layout', () => reader.outline.refresh());
  });
})();
