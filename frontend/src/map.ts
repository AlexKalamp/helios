/** The map: OpenStreetMap tiles, one draggable marker and the outline of a roof. */

import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { Outline, Point } from './roofGeometry';

/** From here on, single buildings are big enough to click. */
const CLOSE_ZOOM = 16;
const ROOF_ZOOM = 18;

export interface RoofMap {
  show(point: Point): void;
  zoomIn(): void;
  isClose(): boolean;
  /** Distance on the screen, at the current zoom. */
  pixelsBetween(a: Point, b: Point): number;
  /** An empty outline removes the last one. */
  showOutline(outline: Outline, credit?: string): void;
  /** Shows the corners so far, which stops the marker and double-click zoom; null ends that. */
  showDrawing(corners: Point[] | null): void;
}

export function createMap(
  container: HTMLElement,
  start: Point,
  onClick: (point: Point) => void,
  onZoom: () => void,
): RoofMap {
  const map = L.map(container, { scrollWheelZoom: false }).setView(toLatLng(start), 9);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution:
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const marker = L.marker(toLatLng(start), {
    draggable: true,
    keyboard: false,
    icon: L.divIcon({ className: 'pin', iconSize: [22, 22] }),
  }).addTo(map);
  const shapes = L.layerGroup().addTo(map);

  // wrap() brings a point picked after scrolling around the globe back into -180…180.
  const pick = (point: L.LatLng) => {
    const { lat, lng } = point.wrap();
    onClick({ latitude: lat, longitude: lng });
  };
  map.on('click', (event) => pick(event.latlng));
  // The pin may be lying on the very building someone wants to click.
  marker.on('click dragend', () => pick(marker.getLatLng()));

  const isClose = () => map.getZoom() >= CLOSE_ZOOM;
  map.on('zoomend', () => {
    container.classList.toggle('close', isClose());
    onZoom();
  });

  // The form can be folded away on phones; Leaflet has to hear when it gets its size back.
  new ResizeObserver(() => map.invalidateSize()).observe(container);

  return {
    show(point) {
      marker.setLatLng(toLatLng(point));
      if (!map.getBounds().contains(toLatLng(point))) map.setView(toLatLng(point));
    },
    zoomIn() {
      map.setView(marker.getLatLng(), ROOF_ZOOM);
    },
    isClose,
    pixelsBetween(a, b) {
      return map
        .latLngToContainerPoint(toLatLng(a))
        .distanceTo(map.latLngToContainerPoint(toLatLng(b)));
    },
    showOutline(outline, credit) {
      shapes.clearLayers();
      if (outline.length === 0) return;
      // Leaflet shows the credit for as long as the outline is on the map.
      const options = { className: 'outline', interactive: false, attribution: credit ?? '' };
      shapes.addLayer(
        L.polygon(
          outline.map((ring) => ring.map(toLatLng)),
          options,
        ),
      );
    },
    showDrawing(corners) {
      container.classList.toggle('drawing', corners !== null);
      map.doubleClickZoom[corners ? 'disable' : 'enable']();
      shapes.clearLayers();
      if (!corners) return;
      const places = corners.map(toLatLng);
      shapes.addLayer(L.polygon(places, { className: 'outline', interactive: false }));
      for (const place of places) {
        shapes.addLayer(
          L.circleMarker(place, { className: 'corner', radius: 5, interactive: false }),
        );
      }
    },
  };
}

function toLatLng({ latitude, longitude }: Point): L.LatLngTuple {
  return [latitude, longitude];
}
