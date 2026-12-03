'use strict';
const container = document.getElementById('map');
const state = JSON.parse(container.dataset.map);
const island = [[5.89, 79.64], [9.85, 82.02]];
const map = L.map(container, {scrollWheelZoom: false});
map.attributionControl.setPrefix(false);
function showIsland() {
  map.closePopup();
  map.fitBounds(island, {padding: [16, 16], animate: false});
}
showIsland();
document.querySelector('[data-map-reset]')?.addEventListener('click', showIsland);
L.tileLayer(state.tiles, {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
}).addTo(map);
L.marker([7.48, 80.70], {
  interactive: false,
  icon: L.divIcon({className: 'map-label', html: 'Шри-Ланка', iconSize: [90, 14]}),
}).addTo(map);

const filter = document.querySelector('[data-map-filter]');
const select = document.querySelector('[data-map-route]');
const reverse = document.querySelector('[data-map-return]');
const show = document.querySelector('[data-map-show]');
const statusNode = document.querySelector('[data-map-status]');
const layers = L.layerGroup().addTo(map);
const routeDisplay = L.layerGroup().addTo(map);
const colors = {main: '#168c87', private: '#ad792e', excursion: '#245ab0', optional: '#5b6267', airport: '#bd3745'};

function makePopup(point) {
  const card = document.createElement('div');
  card.className = 'map-popup';
  if (point.image) {
    const photo = document.createElement('img');
    photo.src = point.image;
    photo.alt = point.title;
    photo.referrerPolicy = 'no-referrer';
    card.append(photo);
    if (point.credit && point.source) {
      const credit = document.createElement('a');
      credit.href = point.source;
      credit.textContent = point.credit;
      credit.rel = 'noreferrer';
      card.append(credit);
    }
  }
  const title = document.createElement('strong');
  title.textContent = point.title;
  card.append(title);
  const info = document.createElement('p');
  info.textContent = [point.description, point.address, point.distance, point.duration].filter(Boolean).join(' · ');
  card.append(info);
  const detail = document.createElement('a');
  detail.href = '/lanka/item/' + point.id;
  detail.textContent = 'Карточка места';
  card.append(detail, document.createElement('br'));
  const link = document.createElement('a');
  const url = new URL('https://www.google.com/maps/dir/');
  url.searchParams.set('api', '1');
  url.searchParams.set('destination', point.point.join(','));
  link.href = url.href;
  link.rel = 'noreferrer';
  link.textContent = 'Маршрут в Google Maps';
  card.append(link);
  return card;
}
function renderMarkers(active) {
  layers.clearLayers();
  for (const point of state.markers) {
    if (filter.value && filter.value !== point.category) continue;
    const number = point.number ? String(Number(point.number)) : '';
    const icon = L.divIcon({className: 'map-pin', iconSize: number ? [24, 24] : [15, 15], html: number});
    const marker = L.marker(point.point, {icon, title: point.title}).bindPopup(() => makePopup(point)).addTo(layers);
    if (active && point.id === active) {
      map.setView(point.point, 14);
      marker.openPopup();
    }
  }
}
renderMarkers(state.selected);
filter.addEventListener('change', () => renderMarkers(0));

function selected() {
  return state.routes.find(row => String(row.id) === select.value);
}
select.addEventListener('change', () => {
  reverse.disabled = !selected()?.return;
  reverse.checked = false;
  statusNode.textContent = '';
});
show.addEventListener('click', async () => {
  const route = selected();
  if (!route) { statusNode.textContent = 'Выберите маршрут.'; return; }
  const back = reverse.checked;
  show.disabled = true;
  statusNode.textContent = 'Строим маршрут по дорогам…';
  try {
    const response = await fetch('/lanka/api/route/' + route.id + '?back=' + back, {cache: 'no-store'});
    if (!response.ok) throw new Error();
    const data = await response.json();
    routeDisplay.clearLayers();
    const line = L.geoJSON(data.geometry, {style: {color: colors[route.color] || colors.excursion,
      weight: 5, opacity: .9, dashArray: back ? '8 6' : null}}).addTo(routeDisplay);
    map.fitBounds(line.getBounds(), {padding: [28, 28]});
    statusNode.textContent = (back ? 'Обратное направление' : 'Прямое направление') + ' · ' +
      (data.distance / 1000).toFixed(1) + ' км · около ' + Math.round(data.duration / 60) + ' мин';
  } catch (_) {
    routeDisplay.clearLayers();
    statusNode.textContent = 'Маршрут сейчас недоступен. Проверьте направление в Google Maps.';
    const url = new URL('https://www.google.com/maps/dir/');
    const stops = back ? route.points.slice().reverse() : route.points.slice();
    url.searchParams.set('api', '1');
    url.searchParams.set('origin', stops.shift().join(','));
    url.searchParams.set('destination', stops.pop().join(','));
    if (stops.length) url.searchParams.set('waypoints', stops.map(p => p.join(',')).join('|'));
    const link = document.createElement('a');
    link.href = url;
    link.rel = 'noreferrer';
    link.textContent = ' Открыть направление';
    statusNode.append(link);
  } finally { show.disabled = false; }
});
if (state.routes.some(route => route.id === state.selected_route)) {
  select.value = String(state.selected_route);
  select.dispatchEvent(new Event('change'));
  show.click();
}
let position;
document.querySelector('[data-locate]').addEventListener('click', () => {
  if (!navigator.geolocation) { statusNode.textContent = 'Геолокация недоступна на этом устройстве.'; return; }
  navigator.geolocation.getCurrentPosition(data => {
    const latlng = [data.coords.latitude, data.coords.longitude];
    if (position) map.removeLayer(position);
    position = L.circleMarker(latlng, {radius: 8, color: '#245ab0', fillOpacity: 1}).addTo(map);
    map.setView(latlng, 13);
    statusNode.textContent = 'На карте показано ваше местоположение.';
  }, () => { statusNode.textContent = 'Не удалось определить местоположение.'; }, {timeout: 8000, maximumAge: 30000});
});
