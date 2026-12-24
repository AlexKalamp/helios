/**
 * Picking a roof on the map, by clicking a building or by drawing. Either way the result only
 * fills in the form: location, direction and panel area can all be changed there afterwards.
 */

import { findBuilding } from './buildings';
import { byId } from './dom';
import { about, capital, directionName } from './format';
import { createMap } from './map';
import {
  centre,
  contains,
  distance,
  roofArea,
  sidesCross,
  sunnySide,
  towardsEquator,
  wallDirections,
  type Outline,
  type Point,
} from './roofGeometry';
import { START_TILT, type Settings } from './settings';

/** What the form accepts, in m². */
const PANEL_AREA = { min: 1, max: 5000 };
const OUTLINE_CREDIT =
  '<a href="https://openfreemap.org">OpenFreeMap</a> <a href="https://www.openmaptiles.org/">© OpenMapTiles</a>';
const DRAWING_HELP = 'Click the corners of the part where panels can go, one after another.';

const NOTES = {
  building:
    'This is the outline of the building, not of the roof. It does not show ridges, chimneys, water heaters or shade, so take the numbers as a starting point.',
  drawing: 'This is as exact as your drawing, seen from above.',
};

interface Roof {
  source: keyof typeof NOTES;
  outline: Outline;
  area: number;
  directions: number[];
}

export interface RoofOnMap {
  /** Follows the form, whoever changed it. */
  show(settings: Settings): void;
  zoomIn(): void;
}

export function createRoofOnMap(
  start: Settings,
  coverage: number,
  setFields: (values: Partial<Settings>) => void,
): RoofOnMap {
  /** The location everything here belongs to. */
  let spot: Point = { latitude: start.latitude, longitude: start.longitude };
  let roof: Roof | null = null;
  /** Chosen as a flat roof, which the direction alone does not tell. */
  let flat = false;
  /** What the form says. */
  let form: Settings = start;
  /** The corners so far, or null when not drawing. */
  let corners: Point[] | null = null;
  let latestLookup = 0;

  const say = (text: string) => {
    byId('map-hint').textContent = text;
  };
  const sayWhatToDo = () => {
    if (corners) say(corners.length ? drawingText(corners) : DRAWING_HELP);
    else if (roof) say('');
    else if (map.isClose()) {
      say('Click your building to use its outline. If it is not on the map, draw the roof.');
    } else {
      say('Click the map to set the spot. To use your own roof, zoom in and click your building.');
    }
  };

  let wasClose = false;
  const map = createMap(byId('map'), start, handleClick, () => {
    byId('zoom-in').hidden = map.isClose();
    // Only when it changes, so that zooming does not wipe out a message.
    if (map.isClose() !== wasClose) sayWhatToDo();
    wasClose = map.isClose();
  });
  sayWhatToDo();

  function handleClick(point: Point): void {
    if (corners) addCorner(point);
    // Already picked: keep the side and size chosen since, and put a dragged pin back.
    else if (roof && contains(roof.outline, point)) setFields({});
    else void pickSpot(point);
  }

  async function pickSpot(point: Point): Promise<void> {
    const close = map.isClose();
    // Far out, a click is not meant to the metre.
    moveTo(point, close ? 5 : 3);
    if (!close) return;
    const lookup = ++latestLookup;
    say('Looking up the building…');
    try {
      const outline = await findBuilding(point);
      if (lookup !== latestLookup) return;
      if (outline) useRoof('building', outline);
      else say('No building is mapped here. Click inside an outline, or draw the roof.');
    } catch (error) {
      if (lookup === latestLookup) say((error as Error).message);
    }
  }

  function moveTo(point: Point, decimals: number, others: Partial<Settings> = {}): void {
    setFields({
      latitude: Number(point.latitude.toFixed(decimals)),
      longitude: Number(point.longitude.toFixed(decimals)),
      ...others,
    });
  }

  function useRoof(source: Roof['source'], outline: Outline): void {
    const outer = outline[0]!;
    const middle = centre(outer);
    const picked = { source, outline, area: roofArea(outline), directions: wallDirections(outer) };
    const share = source === 'building' ? coverage : 1;
    // Moving the location forgets the previous roof, so the new one is set after it.
    moveTo(middle, 5);
    roof = picked;
    flat = false;
    listSides(picked.directions, middle.latitude);
    map.showOutline(outline, source === 'building' ? OUTLINE_CREDIT : undefined);
    sayWhatToDo();
    setFields({
      azimuth: sunnySide(picked.directions, middle.latitude),
      twoSides: false,
      sizeMode: 'area',
      panelArea: panelArea(picked.area * share),
    });
  }

  function listSides(directions: number[], latitude: number): void {
    const best = sunnySide(directions, latitude);
    const turned = (turn: number) => (best + turn) % 360;
    const equator = directionName(towardsEquator(latitude));
    byId('roof-sides').replaceChildren(
      ...[0, 90, 270, 180].map((turn) => {
        const direction = turned(turn);
        return option(`${direction}`, `${capital(directionName(direction))} (${direction}°)`);
      }),
      ...[90, 0].map((turn) => {
        // From low to high, so east comes before west.
        const [a, b] = [turned(turn), turned(turn + 180)].sort((x, y) => x - y) as [number, number];
        const names = `${capital(directionName(a))} and ${directionName(b)}`;
        return option(pairValue(a, b), `${names} (${a}° and ${b}°)`);
      }),
      option('flat', `Flat roof, with panels on frames facing ${equator}`),
    );
  }

  byId('roof-sides').addEventListener('input', (event) => {
    const { value } = event.target as HTMLInputElement;
    flat = value === 'flat';
    const [azimuth, second] = value.split('+').map(Number);
    if (flat) {
      setFields({ twoSides: false, azimuth: towardsEquator(spot.latitude), tilt: START_TILT });
    } else if (second === undefined) {
      setFields({ twoSides: false, azimuth });
    } else {
      // The same on both sides, as long as it fits: each side is half of the roof.
      const each = panelArea(Math.min(form.panelArea || 0, (roof?.area ?? 0) / 2));
      setFields({
        twoSides: true,
        azimuth,
        secondAzimuth: second,
        secondTilt: form.tilt || START_TILT,
        secondKwp: form.kwp || form.secondKwp,
        panelArea: each,
        secondPanelArea: each,
      });
    }
  });
  const slider = byId<HTMLInputElement>('roof-share-slider');
  slider.addEventListener('input', () => {
    if (!roof) return;
    const total = (roof.area * slider.valueAsNumber) / 100;
    if (form.twoSides) {
      const each = panelArea(total / 2);
      setFields({ panelArea: each, secondPanelArea: each });
    } else {
      setFields({ panelArea: panelArea(total) });
    }
  });

  // Drawing

  function showDrawing(next: Point[] | null): void {
    corners = next;
    map.showDrawing(next);
    byId('map-tools').hidden = next !== null;
    byId('draw-tools').hidden = next === null;
    byId<HTMLButtonElement>('draw-undo').disabled = !next?.length;
    byId<HTMLButtonElement>('draw-finish').disabled = (next?.length ?? 0) < 3;
    sayWhatToDo();
  }

  function addCorner(point: Point): void {
    if (!corners) return;
    if (!map.isClose()) {
      say('Zoom in first, until you can see single buildings.');
      return;
    }
    const [first] = corners;
    const last = corners.at(-1);
    // Coming back to the first corner is a natural way to close the shape.
    if (first && corners.length >= 3 && map.pixelsBetween(first, point) < 14) finish();
    // The second half of a double click.
    else if (!last || map.pixelsBetween(last, point) > 3) showDrawing([...corners, point]);
  }

  function finish(): void {
    if (!corners || corners.length < 3) return;
    if (sidesCross(corners)) {
      say('The sides cross each other. Undo a corner or two and try again.');
      return;
    }
    if (roofArea([corners]) < PANEL_AREA.min) {
      say('That is too small for a panel. Undo the corners and draw it larger.');
      return;
    }
    const outline = [corners];
    showDrawing(null);
    useRoof('drawing', outline);
    byId('draw').focus();
  }

  byId('zoom-in').addEventListener('click', () => map.zoomIn());
  byId('draw').addEventListener('click', () => {
    forgetRoof();
    if (!map.isClose()) map.zoomIn();
    showDrawing([]);
    byId('draw-cancel').focus();
  });
  byId('draw-undo').addEventListener('click', () => {
    if (corners) showDrawing(corners.slice(0, -1));
  });
  byId('draw-finish').addEventListener('click', finish);
  byId('draw-cancel').addEventListener('click', () => {
    showDrawing(null);
    byId('draw').focus();
  });

  function forgetRoof(): void {
    latestLookup++;
    roof = null;
    byId('roof').hidden = true;
    map.showOutline([]);
  }

  return {
    zoomIn: () => map.zoomIn(),
    show(now) {
      form = now;
      if (now.latitude !== spot.latitude || now.longitude !== spot.longitude) {
        spot = { latitude: now.latitude, longitude: now.longitude };
        forgetRoof();
        if (corners) showDrawing(null);
        sayWhatToDo();
      }
      map.show(spot);
      byId('roof').hidden = roof === null;
      if (!roof) return;
      const what = roof.source === 'building' ? 'This building covers' : 'You drew';
      byId('roof-size').textContent = `${what} about ${about(roof.area)} m²`;
      byId('roof-note').textContent = NOTES[roof.source];
      flat &&= !now.twoSides && now.azimuth === towardsEquator(spot.latitude);
      const single = flat ? 'flat' : `${now.azimuth}`;
      const chosen = now.twoSides ? pairValue(now.azimuth, now.secondAzimuth) : single;
      for (const input of byId('roof-sides').querySelectorAll('input')) {
        input.checked = input.value === chosen;
      }
      // A size given in kWp says nothing about the area.
      byId('roof-share').hidden = now.sizeMode !== 'area';
      const panels = (now.panelArea || 0) + (now.twoSides ? now.secondPanelArea || 0 : 0);
      const share = Math.round((panels / roof.area) * 100);
      slider.value = `${share}`;
      byId('roof-share-text').textContent = `${share}%`;
    },
  };
}

/** The same whichever side comes first. */
const pairValue = (a: number, b: number) => `${Math.min(a, b)}+${Math.max(a, b)}`;

function panelArea(area: number): number {
  return Number(Math.min(PANEL_AREA.max, Math.max(PANEL_AREA.min, area)).toFixed(1));
}

function drawingText(corners: Point[]): string {
  if (corners.length === 1) return 'First corner set. Click the next one.';
  const side = `Last side ${distance(corners.at(-2)!, corners.at(-1)!).toFixed(1)} m`;
  if (corners.length === 2) return `${side}. Click the next corner.`;
  return `${side}, about ${about(roofArea([corners]))} m² so far. Add corners or finish.`;
}

function option(value: string, text: string): HTMLLabelElement {
  const input = document.createElement('input');
  Object.assign(input, { type: 'radio', name: 'roofSide', value });
  const label = document.createElement('label');
  label.append(input, text);
  return label;
}
