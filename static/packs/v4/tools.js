/* Small, account-scoped tools. No uploads, telemetry or external dependencies. */
(function () {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const app = window.APP || {};
  const notify = text => window.App?.toast(text);
  const all = $('[data-notif-all]');
  if (all) all.addEventListener('change', () => $$('[data-notif-id]').forEach(x => { x.checked = all.checked; }));
  $$('[data-notif-action]').forEach(button => button.addEventListener('click', async () => {
    const ids = $$('[data-notif-id]:checked').map(x => Number(x.dataset.notifId));
    if (!ids.length) { notify('Сначала выберите уведомления'); return; }
    if (button.dataset.notifAction === 'delete' && !await App.confirm('Удалить выбранные уведомления?')) return;
    button.disabled = true;
    try {
      await App.api('/notifications/selection', { ids, action: button.dataset.notifAction });
      location.reload();
    } catch (_) { button.disabled = false; }
  }));
  $$('[data-notif-unread]').forEach(button => button.addEventListener('click', async () => {
    button.disabled = true;
    try { await App.api('/notifications/' + button.dataset.notifUnread + '/unread'); notify('Отмечено непрочитанным'); }
    catch (_) { button.disabled = false; }
  }));

  const composer = $('#composer');
  const textarea = composer && $('textarea[name=content]', composer);
  if (!textarea || !Number.isSafeInteger(app.prefs?._account_id) || app.prefs?.draft_history === false) return;
  const key = 'nv:draft-history:' + app.prefs._account_id;
  let versions = [];
  try { const saved = JSON.parse(localStorage.getItem(key) || '[]'); if (Array.isArray(saved)) versions = saved.filter(x => typeof x.text === 'string' && Number.isFinite(x.time)).slice(-10); } catch (_) {}
  const panel = document.createElement('details'); panel.className = 'card small';
  const summary = document.createElement('summary'); summary.textContent = 'История черновика на этом устройстве';
  const list = document.createElement('div'); list.className = 'stack mt';
  const status = document.createElement('p'); status.className = 'tiny muted'; status.setAttribute('role','status');
  const clear = document.createElement('button'); clear.type = 'button'; clear.className = 'btn ghost sm mt'; clear.textContent = 'Удалить историю';
  panel.append(summary, list, status, clear); composer.after(panel);
  function draw() {
    list.replaceChildren();
    if (!versions.length) { const empty=document.createElement('p'); empty.textContent='Пока нет сохранённых версий.'; list.append(empty); }
    versions.slice().reverse().forEach(entry => {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'btn soft sm';
      button.style.whiteSpace = 'normal'; button.style.textAlign = 'left';
      button.textContent = new Date(entry.time).toLocaleString() + ': ' + entry.text.slice(0, 60);
      button.addEventListener('click', async () => {
        if (textarea.value && textarea.value !== entry.text && !await App.confirm('Восстановить эту версию? Текущий текст останется в истории.')) return;
        if (!snapshot(true)) { notify('Не удалось сохранить текущую версию. Восстановление отменено, чтобы не потерять текст.'); return; }
        textarea.value=entry.text; textarea.dispatchEvent(new Event('input',{bubbles:true})); textarea.focus();
      });
      list.append(button);
    });
    clear.disabled = !versions.length;
  }
  let paused = false, dirty = false;
  function snapshot(force = false) {
    if (paused) return false;
    if (!dirty && !force) return true;
    const text=textarea.value;
    if (!text.trim() || versions.at(-1)?.text === text) { dirty = false; return true; }
    const next=[...versions,{text:text,time:Date.now()}].slice(-10);
    try { localStorage.setItem(key,JSON.stringify(next)); versions=next; dirty=false; status.textContent='Версия сохранена на этом устройстве'; draw(); return true; }
    catch (_) { status.textContent='Не удалось сохранить историю: хранилище устройства недоступно или заполнено.'; return false; }
  }
  let timer;
  textarea.addEventListener('input', () => { paused = false; dirty=true; clearTimeout(timer); timer=setTimeout(snapshot,1500); });
  window.addEventListener('pagehide',() => snapshot());
  clear.addEventListener('click', async () => {
    if (!await App.confirm('Удалить историю этого черновика на устройстве? Текст в редакторе останется.')) return;
    clearTimeout(timer); paused = true; dirty=false;
    try { localStorage.removeItem(key); versions=[]; status.textContent='История удалена'; draw(); } catch (_) { notify('Не удалось очистить историю'); }
  });
  draw();
})();
