/* One bounded motion controller. No scroll listener, perpetual RAF or forced reflow. */
(() => {
  'use strict';
  const root = document.documentElement, prefs = window.APP?.prefs || {};
  const system = matchMedia('(prefers-reduced-motion: reduce)'), connection = navigator.connection;
  const active = new Set(), seen = new WeakSet();
  let degraded = false, frame = 0, pending = new Set();
  const requested = prefs.motion_level || 'auto';
  const policy = () => {
    if (system.matches || prefs.reduce_motion || root.classList.contains('p-reduce-motion') || requested === 'off') return 'off';
    if (requested === 'light') return 'light';
    if (requested === 'auto' && (degraded || connection?.saveData ||
        (navigator.deviceMemory && navigator.deviceMemory <= 2) ||
        (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2))) return 'light';
    return 'full';
  };
  function update() {
    root.dataset.motion = policy();
    document.dispatchEvent(new CustomEvent('nv:motion', { detail: root.dataset.motion }));
    for (const animation of active) animation.cancel();
    active.clear();
  }
  update();
  system.addEventListener?.('change', update);
  connection?.addEventListener?.('change', update);
  new MutationObserver(update).observe(root, { attributes: true, attributeFilter: ['class'] });
  function animate(element, frames, duration = 220) {
    if (!element?.animate || document.hidden || root.dataset.motion === 'off' || active.size >= 8) return;
    if (root.dataset.motion === 'light') {
      frames = frames.map(({ opacity = 1 }) => ({ opacity })); duration = Math.min(duration, 100);
    }
    const animation = element.animate(frames, { duration, easing: 'cubic-bezier(.2,.8,.2,1)' });
    active.add(animation);
    const finish = () => active.delete(animation);
    animation.addEventListener('finish', finish, { once: true });
    animation.addEventListener('cancel', finish, { once: true });
    sample();
  }
  let sampling = false;
  function sample() {
    if (sampling || requested !== 'auto' || root.dataset.motion !== 'full') return;
    sampling = true;
    let last = 0, total = 0, count = 0;
    const step = timestamp => {
      if (document.hidden || !active.size || count >= 12) { sampling = false; return; }
      if (last) { total += timestamp - last; count++; }
      last = timestamp;
      if (count >= 2 && total / count > 34) { degraded = true; update(); sampling = false; return; }
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  const entrance = el => {
    if (seen.has(el)) return;
    seen.add(el);
    const r = el.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight || r.width === 0) return;
    animate(el, [{ opacity: .35, transform: 'translateY(7px)' }, { opacity: 1, transform: 'translateY(0)' }]);
  };
  document.querySelectorAll('#main > .card, #main > .page-head, #main article.post').forEach((el, i) => { if (i < 6) entrance(el); });
  const selector = 'article.post, .rk-answer, .rk-question, .msg, .toast, .modal-bg.open .modal';
  function flush() {
    frame = 0;
    let count = 0;
    const work = pending; pending = new Set();
    for (const node of work) {
      if (!node.isConnected) continue;
      if (count >= 12) break;
      if (node.matches(selector)) { entrance(node); count++; }
      for (const el of node.querySelectorAll(selector)) { if (++count > 12) break; entrance(el); }
    }
  }
  const observer = new MutationObserver(records => {
    if (document.hidden || root.dataset.motion === 'off') return;
    for (const record of records) for (const node of record.addedNodes) {
      if (node.nodeType === 1 && pending.size < 20) pending.add(node);
    }
    if (pending.size && !frame) frame = requestAnimationFrame(flush);
  });
  observer.observe(document.body, { childList: true, subtree: true });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      for (const animation of active) animation.cancel();
      active.clear(); pending.clear(); cancelAnimationFrame(frame); frame = 0;
    }
  });
  const badgeObserver = new MutationObserver(records => {
    const badges = new Set(records.map(r => r.target.nodeType === 1 ? r.target.closest('[data-badge]') : r.target.parentElement?.closest('[data-badge]')));
    for (const badge of badges) if (badge?.textContent.trim()) animate(badge,
      [{ opacity: .65, transform: 'scale(.9)' }, { opacity: 1, transform: 'scale(1)' }], 180);
  });
  document.querySelectorAll('[data-badge]').forEach(el => badgeObserver.observe(el, { childList: true, characterData: true, subtree: true }));
  document.addEventListener('click', event => {
    const button = event.target.closest('.act.like, .act.whale, .act[data-act="bookmark"]');
    if (button) animate(button, [{ transform: 'scale(.88)', opacity: .75 }, { transform: 'scale(1)', opacity: 1 }], 180);
    const trigger = event.target.closest('[data-modal], [data-menu], [data-mmenu-open]');
    if (trigger) requestAnimationFrame(() => {
      document.querySelectorAll('.modal-bg.open .modal, .menu.open, .mmenu:not([hidden]) .mmenu-panel').forEach(el => { seen.delete(el); entrance(el); });
    });
  }, true);
  document.addEventListener('submit', event => {
    const form = event.target, message = form.dataset.rkConfirm;
    if (!message || form.dataset.rkConfirmed === '1') return;
    event.preventDefault();
    App.confirm(message).then(yes => { if (yes) { form.dataset.rkConfirmed = '1'; form.requestSubmit(); } });
  });
  window.NVMotion = { get mode() { return root.dataset.motion; }, get active() { return active.size; } };
})();
