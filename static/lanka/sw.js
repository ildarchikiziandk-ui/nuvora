'use strict';
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin || event.request.mode !== 'navigate' ||
      !(url.pathname === '/lanka' || url.pathname.startsWith('/lanka/'))) return;
  event.respondWith(fetch(event.request).catch(async () => {
    const guide = await caches.match('/static/lanka/offline.html', {cacheName: 'lanka-guide-v1'});
    return guide || new Response('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><title>Sri Lanka 2027</title><h1>Нет подключения</h1><p>Чтобы открыть путеводитель, подключитесь к интернету.</p><a href="/lanka">Повторить</a>', {
      status: 503, headers: {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'},
    });
  }));
});
