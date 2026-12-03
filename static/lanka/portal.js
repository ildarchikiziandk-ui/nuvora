'use strict';

for (const select of document.querySelectorAll('[data-theme-select]')) {
  select.value = document.documentElement.dataset.theme;
  select.addEventListener('change', () => {
    document.documentElement.dataset.theme = select.value;
    try { localStorage.setItem('lanka-theme', select.value); } catch (_) {}
  });
}
for (const button of document.querySelectorAll('[data-password]')) {
  button.addEventListener('click', () => {
    const field = document.getElementById(button.dataset.password);
    field.type = field.type === 'password' ? 'text' : 'password';
    button.textContent = field.type === 'password' ? 'Показать пароль' : 'Скрыть пароль';
  });
}
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const text = document.getElementById(button.dataset.copy).textContent.trim();
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Скопировано';
    } catch (_) {
      button.textContent = 'Выделите текст для копирования';
    }
  });
}
for (const form of document.querySelectorAll('[data-confirm]')) {
  form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
}

const clock = document.querySelector('[data-colombo]');
if (clock) {
  function updateClock() {
    clock.textContent = new Intl.DateTimeFormat('ru', {timeZone: 'Asia/Colombo', hour: '2-digit', minute: '2-digit'}).format(new Date()) + ' · Шри-Ланка';
  }
  updateClock();
  setInterval(updateClock, 30000);
}
const weather = document.querySelector('[data-weather] p');
if (weather) {
  fetch('/lanka/api/weather', {cache: 'no-store'}).then(response => {
    if (!response.ok) throw new Error();
    return response.json();
  }).then(data => {
    weather.textContent = [data.day, Number.isFinite(data.temperature_2m_min) && Number.isFinite(data.temperature_2m_max)
      ? Math.round(data.temperature_2m_min) + '…' + Math.round(data.temperature_2m_max) + ' °C' : '',
      Number.isFinite(data.precipitation_probability_max) ? 'дождь ' + data.precipitation_probability_max + '%' : '',
      typeof data.sunset === 'string' ? 'закат ' + data.sunset.slice(11, 16) : ''].filter(Boolean).join(' · ') || 'Нет данных';
  }).catch(() => { weather.textContent = 'Прогноз сейчас недоступен.'; });
}

const hotelTable = document.querySelector('[data-hotel-table]');
if (hotelTable) {
  const originals = [...hotelTable.rows];
  const sort = document.querySelector('[data-hotel-sort]');
  const budget = document.querySelector('[data-hotel-budget]');
  function updateHotels() {
    const filtered = originals.slice();
    if (sort.value === 'nightly') filtered.sort((a, b) => (Number(a.dataset.nightly) || Infinity) - (Number(b.dataset.nightly) || Infinity));
    if (sort.value === 'rating') filtered.sort((a, b) => (Number((b.dataset.rating || '').replace(',', '.')) || 0) - (Number((a.dataset.rating || '').replace(',', '.')) || 0));
    for (const row of filtered) {
      row.hidden = budget.checked && !(Number(row.dataset.nightly) > 0 && Number(row.dataset.nightly) <= 10000);
      hotelTable.append(row);
    }
  }
  sort.addEventListener('change', updateHotels);
  budget.addEventListener('change', updateHotels);
}
const search = document.querySelector('[data-record-search]');
if (search) {
  const favorites = document.querySelector('[data-favorites-only]');
  const items = [...document.querySelector('[data-records]').children];
  function filterRecords() {
    for (const box of items) {
      if (!box.firstElementChild) continue;
      const match = (box.textContent + ' ' + box.firstElementChild.dataset.filter).toLowerCase().includes(search.value.trim().toLowerCase());
      box.hidden = !match || (favorites.checked && box.dataset.favorite !== '1');
    }
  }
  search.addEventListener('input', filterRecords);
  favorites.addEventListener('change', filterRecords);
}
const converter = document.querySelector('[data-converter]');
if (converter) {
  const rates = {RUB: 1, USD: Number(converter.dataset.usd), LKR: Number(converter.dataset.lkr)};
  function updateConverter() {
    const value = Number(converter.querySelector('[data-convert-amount]').value);
    const from = converter.querySelector('[data-convert-from]').value;
    const to = converter.querySelector('[data-convert-to]').value;
    converter.querySelector('output').textContent = Number.isFinite(value) && value >= 0
      ? new Intl.NumberFormat('ru', {maximumFractionDigits: 2}).format(value * rates[from] / rates[to]) + ' ' + to : '—';
  }
  converter.addEventListener('input', updateConverter);
  updateConverter();
}

const offline = 'lanka-guide-v1';
const offlineStatus = document.querySelector('[data-offline-status]');
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/lanka/sw.js', {scope: '/lanka'}).catch(() => {});
}
if ('caches' in window) {
  const save = document.querySelector('[data-offline-save]');
  const clear = document.querySelector('[data-offline-clear]');
  async function showOfflineStatus() {
    if (!offlineStatus) return;
    const response = await caches.match('/static/lanka/offline.html', {cacheName: offline});
    const stamp = response?.headers.get('X-Lanka-Saved');
    offlineStatus.textContent = stamp ? 'Сохранено ' + new Date(stamp).toLocaleString('ru') : 'Рекомендации пока не сохранены.';
  }
  if (save && clear) {
    showOfflineStatus().catch(() => {});
    save.addEventListener('click', async () => {
      try {
        const response = await fetch('/static/lanka/offline.html', {cache: 'reload'});
        if (!response.ok) throw new Error();
        const headers = new Headers({'Content-Type': 'text/html; charset=utf-8', 'X-Lanka-Saved': new Date().toISOString()});
        const cache = await caches.open(offline);
        await cache.put('/static/lanka/offline.html', new Response(await response.text(), {headers}));
        await showOfflineStatus();
      } catch (_) {
        offlineStatus.textContent = 'Сохранить рекомендации не удалось.';
      }
    });
    clear.addEventListener('click', async () => { await caches.delete(offline); await showOfflineStatus(); });
  }
  for (const form of document.querySelectorAll('[data-logout]')) {
    form.addEventListener('submit', event => {
      event.preventDefault();
      caches.delete(offline).finally(() => HTMLFormElement.prototype.submit.call(form));
    });
  }
}
