// Hover previews (design 5.4). A preview appears after a short delay near the pointer, shows the
// object itself and nothing around it, and leaves when the pointer does. Previews are live: a
// reference inside one opens a further preview beside it, so the open previews form a stack.
(function () {
  'use strict';
  const reader = window.reader;
  const el = reader.el;

  const OPEN_DELAY = 260;     // ms before a first preview opens
  const SWITCH_DELAY = 120;   // ms before it is replaced while another is open
  const CLOSE_DELAY = 220;    // ms of grace to move from a trigger into its preview

  // stack[i] = {trigger, node, key}; a preview at index i was opened from level i (0 is the
  // page itself: the article, the cards and the bars), and its own content is level i + 1.
  const stack = [];
  let openTimer = null;
  let closeTimer = null;
  let lastPointer = { x: 0, y: 0 };

  const levelOf = (node) => {
    const p = node && node.closest && node.closest('.preview');
    return p ? Number(p.getAttribute('data-level')) + 1 : 0;
  };

  function closeFrom(level) {
    while (stack.length > level) stack.pop().node.remove();
  }

  // The rectangle of the trigger nearest the pointer (a reference can wrap over two lines).
  function anchorRect(trigger) {
    const rects = [...trigger.getClientRects()];
    if (!rects.length) return trigger.getBoundingClientRect();
    let best = rects[0];
    let bestD = Infinity;
    for (const r of rects) {
      const dx = Math.max(r.left - lastPointer.x, 0, lastPointer.x - r.right);
      const dy = Math.max(r.top - lastPointer.y, 0, lastPointer.y - r.bottom);
      const d = dx + dy;
      if (d < bestD) { bestD = d; best = r; }
    }
    return best;
  }

  function place(node, trigger) {
    const r = anchorRect(trigger);
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;
    const top0 = reader.topbarHeight ? reader.topbarHeight() : 0;
    const margin = 8;
    const gap = 6;
    node.style.maxHeight = '';
    const w = node.offsetWidth;
    const h = node.offsetHeight;
    const below = vh - r.bottom - gap - margin;
    const above = r.top - gap - margin - top0;
    let top;
    if (h <= below || below >= above) {
      top = r.bottom + gap;
      node.style.maxHeight = Math.max(below, 120) + 'px';
    } else {
      node.style.maxHeight = Math.max(above, 120) + 'px';
      top = Math.max(r.top - gap - node.offsetHeight, top0 + margin);
    }
    let left = Math.min(r.left, vw - w - margin);
    left = Math.max(left, margin);
    node.style.top = Math.round(top) + 'px';
    node.style.left = Math.round(left) + 'px';
  }

  function open(trigger, level) {
    const obj = reader.resolve(trigger);
    if (!obj) return;
    const kind = reader.kinds[obj.kind];
    if (!kind || !kind.preview) return;
    closeFrom(level);
    const node = el('div', { class: 'preview', role: 'tooltip', 'data-level': String(level), 'data-key': obj.key, 'data-kind': obj.kind });
    node.append(kind.preview(obj));
    document.body.append(node);
    if (reader.fit) reader.fit(node, { floor: 0.7 });
    place(node, trigger);
    stack.push({ trigger, node, key: obj.key });
  }

  function cancelOpen() { clearTimeout(openTimer); openTimer = null; pendingTrigger = null; }
  function cancelClose() { clearTimeout(closeTimer); closeTimer = null; }

  let pendingTrigger = null;

  // Called on pointerover and pointermove, so that a reference scrolled under a still pointer
  // opens once the pointer moves. Idempotent while the pointer stays on one trigger.
  function onOver(e) {
    if (e.pointerType === 'touch') return; // no hover on touch: a tap pins
    lastPointer = { x: e.clientX, y: e.clientY };
    const level = levelOf(e.target);
    const trigger = reader.triggerAt(e.target);
    if (trigger) {
      cancelClose();
      if (stack[level] && stack[level].trigger === trigger) {
        cancelOpen();
        if (stack.length > level + 1 && e.type === 'pointerover') closeFrom(level + 1);
        return;
      }
      if (openTimer && pendingTrigger === trigger) return;
      cancelOpen();
      const delay = stack.length > level ? SWITCH_DELAY : OPEN_DELAY;
      pendingTrigger = trigger;
      openTimer = setTimeout(() => { openTimer = null; pendingTrigger = null; open(trigger, level); }, delay);
    } else {
      cancelOpen();
      if (stack.length > level && !closeTimer) closeTimer = setTimeout(() => { closeTimer = null; closeFrom(level); }, CLOSE_DELAY);
    }
  }

  function onOut(e) {
    if (e.pointerType === 'touch') return;
    if (!e.relatedTarget) { // left the window
      cancelOpen();
      closeTimer = setTimeout(() => closeFrom(0), CLOSE_DELAY);
    }
  }

  reader.popover = {
    closeAll() { cancelOpen(); cancelClose(); const had = stack.length > 0; closeFrom(0); return had; },
    count: () => stack.length,
    // Keyboard: a focused reference previews at once.
    show(trigger) { cancelOpen(); cancelClose(); open(trigger, levelOf(trigger)); },
  };

  reader.on('init', () => {
    document.addEventListener('pointerover', onOver);
    document.addEventListener('pointermove', onOver, { passive: true });
    document.addEventListener('pointerout', onOut);
    window.addEventListener('scroll', () => {
      cancelOpen();
      closeFrom(0); // a preview is placed by its trigger, which has moved
    }, { passive: true });
  });
})();
