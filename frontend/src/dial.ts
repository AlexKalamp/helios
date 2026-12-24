/** Draws the roof dial, both as the direction picker and as the yield heatmap. */

import type { RoofComparison } from './api';
import {
  cellPath,
  markersFor,
  orientationAt,
  positionOf,
  RIM_TILT,
  shareStep,
  type Marker,
  type Point,
} from './dialGeometry';
import type { Side } from './settings';

const SVG = 'http://www.w3.org/2000/svg';

function svgElement(name: string, attributes: Record<string, string | number>): SVGElement {
  const element = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, `${value}`);
  return element;
}

function baseDial(label: string): SVGSVGElement {
  const svg = svgElement('svg', { viewBox: '-1.2 -1.2 2.4 2.4', role: 'img' }) as SVGSVGElement;
  svg.setAttribute('aria-label', label);
  for (const [text, x, y] of [
    ['N', 0, -1.1],
    ['E', 1.1, 0],
    ['S', 0, 1.1],
    ['W', -1.1, 0],
  ] as const) {
    const letter = svgElement('text', { x, y, class: 'dial-letter' });
    letter.textContent = text;
    svg.append(letter);
  }
  return svg;
}

export interface RoofPicker {
  /** One or two roof sides. */
  show(sides: Side[]): void;
}

/** Drag or tap to set direction and tilt together. The number fields are the keyboard route. */
export function createRoofPicker(
  container: HTMLElement,
  onPick: (index: number, side: Side) => void,
): RoofPicker {
  const svg = baseDial('Roof direction and tilt');
  svg.append(svgElement('circle', { r: 1, class: 'dial-face' }));
  for (const tilt of [30, 60]) {
    svg.append(svgElement('circle', { r: tilt / RIM_TILT, class: 'dial-ring' }));
  }
  container.append(svg);

  const pointFrom = (event: MouseEvent): Point => {
    const box = svg.getBoundingClientRect();
    return {
      x: ((event.clientX - box.left) / box.width) * 2.4 - 1.2,
      y: ((event.clientY - box.top) / box.height) * 2.4 - 1.2,
    };
  };
  const pick = (index: number, { x, y }: Point) => onPick(index, orientationAt(x, y));

  // The first side is drawn last, so it lies on top.
  const handles = [1, 0].map((index) => createHandle(svg, index, (at) => pick(index, at)));
  handles.reverse();
  function createHandle(parent: SVGElement, index: number, onDrag: (at: Point) => void) {
    const group = svgElement('g', { class: `dial-side-${index + 1}` });
    const arm = svgElement('line', { x1: 0, y1: 0, class: 'dial-arm' });
    const circle = svgElement('circle', { r: 0.13, class: 'dial-handle' });
    const number = svgElement('text', { class: 'dial-number' });
    group.append(arm, circle, number);
    parent.append(group);
    // Only the handle blocks scrolling (touch-action in CSS), so a phone can scroll past the dial.
    circle.addEventListener('pointerdown', (event) => {
      circle.setPointerCapture((event as PointerEvent).pointerId);
    });
    circle.addEventListener('pointermove', (event) => {
      const pointer = event as PointerEvent;
      if (circle.hasPointerCapture(pointer.pointerId)) onDrag(pointFrom(pointer));
    });
    return { group, arm, circle, number };
  }

  let shown: Side[] = [];
  svg.addEventListener('click', (event) => {
    // A drag ends with a click on the handle.
    if (handles.some(({ circle }) => circle === event.target)) return;
    const at = pointFrom(event);
    const distances = shown.map(({ tilt, azimuth }) => {
      const { x, y } = positionOf(tilt, azimuth);
      return Math.hypot(x - at.x, y - at.y);
    });
    pick(distances.indexOf(Math.min(...distances)), at);
  });

  return {
    show(sides) {
      shown = sides;
      handles.forEach(({ group, arm, circle, number }, index) => {
        const side = sides[index];
        group.toggleAttribute('hidden', !side);
        if (!side) return;
        const { x, y } = positionOf(side.tilt, side.azimuth);
        for (const [element, across, down] of [
          [arm, 'x2', 'y2'],
          [circle, 'cx', 'cy'],
          [number, 'x', 'y'],
        ] as const) {
          element.setAttribute(across, `${x}`);
          element.setAttribute(down, `${y}`);
        }
        number.textContent = sides.length > 1 ? `${index + 1}` : '';
      });
    },
  };
}

export function drawHeatmap(
  container: HTMLElement,
  comparison: RoofComparison,
  yours: Side[],
  onHover: (cell: { tilt: number; azimuth: number; specificYield: number } | null) => void,
): void {
  const { tilts, azimuths, specific_yield: yields, best } = comparison;
  const svg = baseDial('Yearly yield for every roof direction and tilt');
  const halfTilt = 5;
  const halfTurn = 180 / azimuths.length;

  const addCell = (shape: SVGElement, tilt: number, azimuth: number, specificYield: number) => {
    shape.setAttribute('class', `cell step-${shareStep(specificYield / best.specific_yield)}`);
    shape.addEventListener('pointerenter', () => onHover({ tilt, azimuth, specificYield }));
    svg.append(shape);
  };
  tilts.forEach((tilt, row) => {
    azimuths.forEach((azimuth, column) => {
      const value = yields[row]?.[column] ?? 0;
      if (tilt === 0) {
        if (column === 0) addCell(svgElement('circle', { r: halfTilt / RIM_TILT }), 0, 0, value);
        return;
      }
      const d = cellPath(tilt - halfTilt, tilt + halfTilt, azimuth - halfTurn, azimuth + halfTurn);
      addCell(svgElement('path', { d }), tilt, azimuth, value);
    });
  });
  svg.addEventListener('pointerleave', () => onHover(null));

  const markers = markersFor(
    positionOf(best.tilt, best.azimuth),
    yours.map(({ tilt, azimuth }) => positionOf(tilt, azimuth)),
  );
  const [one, two] = markers.filter(({ isBest }) => !isBest);
  // Two labels above their markers would run into each other, so they go to the outsides.
  const crowded = one && two && Math.abs(one.point.x - two.point.x) < 0.5;
  for (const marker of markers) {
    let place: LabelPlace = marker.isBest ? 'below' : 'above';
    if (crowded && !marker.isBest) {
      const other = marker === one ? two : one;
      const isLeft =
        marker.point.x < other.point.x || (marker.point.x === other.point.x && marker === one);
      place = isLeft ? 'left' : 'right';
    }
    addMarker(svg, marker, place);
  }
  container.replaceChildren(svg);
}

const LABEL_PLACES = {
  above: { dx: 0, dy: -0.13, anchor: 'middle' },
  below: { dx: 0, dy: 0.13, anchor: 'middle' },
  left: { dx: -0.1, dy: 0, anchor: 'end' },
  right: { dx: 0.1, dy: 0, anchor: 'start' },
} as const;
type LabelPlace = keyof typeof LABEL_PLACES;

function addMarker(svg: SVGElement, { point, text, isBest }: Marker, place: LabelPlace): void {
  const { x, y } = point;
  const className = `marker ${isBest ? 'marker-best' : 'marker-yours'}`;
  svg.append(svgElement('circle', { cx: x, cy: y, r: 0.055, class: className }));
  const { dx, dy, anchor } = LABEL_PLACES[place];
  const label = svgElement('text', { x: x + dx, y: y + dy, class: 'marker-label' });
  label.style.textAnchor = anchor;
  label.textContent = text;
  svg.append(label);
}
