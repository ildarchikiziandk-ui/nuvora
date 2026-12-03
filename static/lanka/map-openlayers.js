'use strict';
const container = document.getElementById('map');
const state = JSON.parse(container.dataset.map);
container.tabIndex = 0;
const project = point => ol.proj.fromLonLat([point[1], point[0]]);
const layers = new ol.source.Vector();
const routeDisplay = new ol.source.Vector();
const locationSource = new ol.source.Vector();
const map = new ol.Map({target: container, layers: [
  new ol.layer.Tile({source: new ol.source.XYZ({url: state.tiles.replace('{s}', '{a-c}'), maxZoom: 19,
    attributions: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'})}),
  new ol.layer.Vector({source: routeDisplay}), new ol.layer.Vector({source: layers}),
  new ol.layer.Vector({source: locationSource})
], interactions: ol.interaction.defaults.defaults({mouseWheelZoom: false}),
view: new ol.View({center: project([7.75, 80.72]), zoom: 7, maxZoom: 19})});
const island = ol.extent.boundingExtent([project([5.89, 79.64]), project([9.85, 82.02])]);
function showIsland() {
  overlay.setPosition(undefined);
  map.getView().fit(island, {padding: [16, 16, 16, 16]});
}
const popup = document.createElement('div');
popup.className = 'map-overlay';
const overlay = new ol.Overlay({element: popup, positioning: 'bottom-center', offset: [0,-15], autoPan: {animation: {duration: 200}}});
map.addOverlay(overlay);
showIsland();
document.querySelector('[data-map-reset]')?.addEventListener('click', showIsland);
function openPoint(feature) {
  const close = document.createElement('button'); close.type = 'button'; close.className = 'button secondary'; close.textContent = 'Закрыть';
  close.addEventListener('click', () => overlay.setPosition(undefined));
  popup.replaceChildren(close, makePopup(feature.get('point')));
  overlay.setPosition(feature.getGeometry().getCoordinates());
}
map.on('singleclick', event => {
  const feature = map.forEachFeatureAtPixel(event.pixel, item => item.get('point') ? item : undefined, {hitTolerance: 8});
  if (feature) openPoint(feature); else overlay.setPosition(undefined);
});
map.on('pointermove', event => {
  if (!event.dragging) container.style.cursor = map.forEachFeatureAtPixel(event.pixel, item => Boolean(item.get('point')), {hitTolerance: 8}) ? 'pointer' : '';
});
new ResizeObserver(() => map.updateSize()).observe(container);
const filter = document.querySelector('[data-map-filter]');
const select = document.querySelector('[data-map-route]');
const reverse = document.querySelector('[data-map-return]');
const show = document.querySelector('[data-map-show]');
const statusNode = document.querySelector('[data-map-status]');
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
  layers.clear(); overlay.setPosition(undefined);
  for (const point of state.markers) {
    if (filter.value && filter.value !== point.category) continue;
    const number = point.number ? String(Number(point.number)) : '';
    const marker = new ol.Feature({geometry: new ol.geom.Point(project(point.point)), point});
    marker.setStyle(new ol.style.Style({image: new ol.style.Circle({radius: number ? 13 : 8,
      fill: new ol.style.Fill({color:'#168c87'}), stroke: new ol.style.Stroke({color:'#fff',width:2})}),
      text: number ? new ol.style.Text({text:number,fill:new ol.style.Fill({color:'#fff'}),font:'bold 12px sans-serif'}) : undefined}));
    layers.addFeature(marker);
    if (active && point.id === active) {
      map.getView().setCenter(project(point.point)); map.getView().setZoom(14); openPoint(marker);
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
    routeDisplay.clear();
    const features = new ol.format.GeoJSON().readFeatures(data.geometry, {dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'});
    if (!features.length) throw new Error('Empty route');
    const style = new ol.style.Style({stroke: new ol.style.Stroke({color:colors[route.color] || colors.excursion,width:5,lineDash:back ? [8,6] : undefined})});
    features.forEach(feature => feature.setStyle(style));
    routeDisplay.addFeatures(features);
    map.getView().fit(routeDisplay.getExtent(), {padding:[28,28,28,28],maxZoom:17,duration:250});
    statusNode.textContent = (back ? 'Обратное направление' : 'Прямое направление') + ' · ' +
      (data.distance / 1000).toFixed(1) + ' км · около ' + Math.round(data.duration / 60) + ' мин';
  } catch (_) {
    routeDisplay.clear();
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
    locationSource.clear();
    position = new ol.Feature(new ol.geom.Point(project(latlng)));
    position.setStyle(new ol.style.Style({image:new ol.style.Circle({radius:8,fill:new ol.style.Fill({color:'#245ab0'}),stroke:new ol.style.Stroke({color:'#fff',width:2})})}));
    locationSource.addFeature(position);
    map.getView().animate({center:project(latlng),zoom:13,duration:250});
    statusNode.textContent = 'На карте показано ваше местоположение.';
  }, () => { statusNode.textContent = 'Не удалось определить местоположение.'; }, {timeout: 8000, maximumAge: 30000});
});
