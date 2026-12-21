/** Draws the roof dial, both as the direction picker and as the yield heatmap. */

import type { RoofComparison } from './api';
import {
  cellPath,
  orientationAt,
  positionOf,
  RIM_TILT,
  shareStep,
  type Point,
} from './dialGeometry';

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
  show(tilt: number, azimuth: number): void;
}

/** Drag or tap to set direction and tilt together. The number fields are the keyboard route. */
export function createRoofPicker(
  container: HTMLElement,
  onPick: (tilt: number, azimuth: number) => void,
): RoofPicker {
  const svg = baseDial('Roof direction and tilt');
  svg.append(svgElement('circle', { r: 1, class: 'dial-face' }));
  for (const tilt of [30, 60]) {
    svg.append(svgElement('circle', { r: tilt / RIM_TILT, class: 'dial-ring' }));
  }
  const arm = svgElement('line', { x1: 0, y1: 0, class: 'dial-arm' });
  const handle = svgElement('circle', { r: 0.13, class: 'dial-handle' });
  svg.append(arm, handle);
  container.append(svg);

  const pointFrom = (event: PointerEvent): Point => {
    const box = svg.getBoundingClientRect();
    return {
      x: ((event.clientX - box.left) / box.width) * 2.4 - 1.2,
      y: ((event.clientY - box.top) / box.height) * 2.4 - 1.2,
    };
  };
  const pick = (event: PointerEvent) => {
    const { x, y } = pointFrom(event);
    const roof = orientationAt(x, y);
    onPick(roof.tilt, roof.azimuth);
  };

  // Only the handle blocks scrolling (touch-action in CSS), so a phone can scroll past the dial.
  handle.addEventListener('pointerdown', (event) => {
    handle.setPointerCapture((event as PointerEvent).pointerId);
  });
  handle.addEventListener('pointermove', (event) => {
    const pointer = event as PointerEvent;
    if (handle.hasPointerCapture(pointer.pointerId)) pick(pointer);
  });
  svg.addEventListener('click', (event) => pick(event as PointerEvent));

  return {
    show(tilt, azimuth) {
      const { x, y } = positionOf(tilt, azimuth);
      for (const [name, value] of [
        ['x2', x],
        ['y2', y],
      ] as const) {
        arm.setAttribute(name, `${value}`);
      }
      handle.setAttribute('cx', `${x}`);
      handle.setAttribute('cy', `${y}`);
    },
  };
}

export function drawHeatmap(
  container: HTMLElement,
  comparison: RoofComparison,
  yours: { tilt: number; azimuth: number },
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

  const bestPoint = positionOf(best.tilt, best.azimuth);
  const yourPoint = positionOf(yours.tilt, yours.azimuth);
  const together = Math.hypot(bestPoint.x - yourPoint.x, bestPoint.y - yourPoint.y) < 0.18;
  addMarker(svg, bestPoint, 'marker-best', together ? 'Yours, near the best' : 'Best', 1);
  if (!together) addMarker(svg, yourPoint, 'marker-yours', 'Yours', -1);
  container.replaceChildren(svg);
}

function addMarker(
  svg: SVGElement,
  { x, y }: Point,
  className: string,
  text: string,
  side: 1 | -1, // label below (1) or above (-1), so the two labels keep apart
): void {
  svg.append(svgElement('circle', { cx: x, cy: y, r: 0.055, class: `marker ${className}` }));
  const label = svgElement('text', { x, y: y + side * 0.13, class: 'marker-label' });
  label.textContent = text;
  svg.append(label);
}
