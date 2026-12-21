/** Location map: OpenStreetMap tiles with one draggable marker. */

import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

export interface LocationMap {
  show(latitude: number, longitude: number): void;
}

export function createMap(
  container: HTMLElement,
  start: { latitude: number; longitude: number },
  onPick: (latitude: number, longitude: number) => void,
): LocationMap {
  const map = L.map(container, { scrollWheelZoom: false }).setView(
    [start.latitude, start.longitude],
    9,
  );
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution:
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const marker = L.marker([start.latitude, start.longitude], {
    draggable: true,
    keyboard: false,
    icon: L.divIcon({ className: 'pin', iconSize: [22, 22] }),
  }).addTo(map);

  // wrap() brings a point picked after scrolling around the globe back into -180…180.
  const pick = (point: L.LatLng) => {
    const { lat, lng } = point.wrap();
    onPick(Number(lat.toFixed(3)), Number(lng.toFixed(3)));
  };
  map.on('click', (event) => pick(event.latlng));
  marker.on('dragend', () => pick(marker.getLatLng()));

  // The form can be folded away on phones; Leaflet has to hear when it gets its size back.
  new ResizeObserver(() => map.invalidateSize()).observe(container);

  return {
    show(latitude, longitude) {
      marker.setLatLng([latitude, longitude]);
      if (!map.getBounds().contains([latitude, longitude])) map.setView([latitude, longitude]);
    },
  };
}
