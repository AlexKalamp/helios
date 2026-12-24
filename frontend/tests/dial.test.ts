import { describe, expect, it } from 'vitest';
import { markersFor, orientationAt, positionOf, shareStep } from '../src/dialGeometry';

describe('dial geometry', () => {
  it('puts south at the bottom, east on the right and flat in the centre', () => {
    const south = positionOf(45, 180);
    expect(south.x).toBeCloseTo(0);
    expect(south.y).toBeGreaterThan(0);
    expect(positionOf(45, 90).x).toBeGreaterThan(0);
    expect(positionOf(0, 123)).toEqual({ x: 0, y: 0 });
  });

  it('reads a point back as a roof, in 5 degree steps', () => {
    const { x, y } = positionOf(31, 201);
    expect(orientationAt(x, y)).toEqual({ tilt: 30, azimuth: 200 });
  });

  it('never goes steeper than vertical or past 355 degrees', () => {
    expect(orientationAt(0, 5).tilt).toBe(90);
    expect(orientationAt(-0.001, -0.5).azimuth).toBe(0);
  });
});

describe('markersFor', () => {
  const best = positionOf(30, 180);
  const texts = (...yours: [number, number][]) =>
    markersFor(
      best,
      yours.map(([tilt, azimuth]) => positionOf(tilt, azimuth)),
    ).map(({ text }) => text);

  it('labels one or two sides', () => {
    expect(texts([30, 90])).toEqual(['Best', 'Yours']);
    expect(texts([30, 90], [30, 270])).toEqual(['Best', 'Side 1', 'Side 2']);
  });

  it('joins labels that would cover each other', () => {
    expect(texts([30, 185])).toEqual(['Yours, near the best']);
    expect(texts([30, 180], [30, 0])).toEqual(['Side 1, near the best', 'Side 2']);
    expect(texts([30, 90], [30, 95])).toEqual(['Best', 'Both sides']);
    expect(texts([30, 180], [30, 185])).toEqual(['Both sides, near the best']);
  });
});

describe('shareStep', () => {
  it('sorts the share of the best yield into six steps', () => {
    expect(shareStep(0.25)).toBe(0);
    expect(shareStep(0.5)).toBe(1);
    expect(shareStep(0.89)).toBe(4);
    expect(shareStep(1)).toBe(5);
  });
});
