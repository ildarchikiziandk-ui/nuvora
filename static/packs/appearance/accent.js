/* Apply the saved account accent inside the installed WebView as well as web. */
(function () {
  'use strict';
  const root = document.documentElement;
  const color = root.dataset.accent;
  if (!/^#[0-9a-f]{6}$/.test(color || '')) return;
  const hex = color.slice(1);
  const icon = '/appearance/brand/icon/' + hex + '.png?brand=20261207';
  const known = new Set(['/static/brand/nuvora-icon-180.png', '/static/brand/nuvora.svg', '/static/brand/logo-warm.png', '/static/brand/logo-1024.png', '/static/brand/nuvora-icon-192.png', '/static/brand/nuvora-icon-512.png']);
  function logos(container) {
    const ink = getComputedStyle(root).getPropertyValue('--accent').trim();
    const visible = /^#[0-9a-f]{6}$/i.test(ink) ? ink.slice(1) : hex;
    const mark = '/appearance/brand/mark/' + visible + '.svg?brand=20261207';
    container.querySelectorAll('img').forEach(img => {
      const src = img.getAttribute('src');
      if (known.has(src) || img.dataset.nvBrand === 'mark') {
        img.dataset.nvBrand = 'mark';
        if (src !== mark) img.src = mark;
      }
    });
  }
  function chrome() {
    const css = getComputedStyle(root);
    // Use the surface colour for OS bars. It contains the chosen accent and
    // keeps the WebView edge continuous with the actual page background.
    const probe = document.createElement('span');
    probe.style.color = css.getPropertyValue('--bg');
    document.body.append(probe);
    const resolved = getComputedStyle(probe).color;
    probe.remove();
    let bg = root.dataset.theme === 'dark' ? '#1d1916' : '#f4ede3';
    const values = (resolved.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
    const srgb = resolved.startsWith('color(srgb');
    if (values.length === 3) bg = '#' + values.map(v => Math.max(0, Math.min(255, Math.round(v * (srgb ? 255 : 1)))).toString(16).padStart(2, '0')).join('');
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = bg;
    try { window.NuvoraApp?.setTheme?.(root.dataset.theme === 'dark', bg); } catch (_) { /* Older app. */ }
  }
  function start() {
    logos(document);
    document.querySelectorAll('link[rel="icon"], link[rel="apple-touch-icon"]').forEach(link => { link.href = icon; });
    chrome();
    new MutationObserver(() => { logos(document); chrome(); }).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    document.addEventListener('app:content', () => logos(document));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
