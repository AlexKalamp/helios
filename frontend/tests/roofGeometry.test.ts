import { describe, expect, it } from 'vitest';
import {
  centre,
  contains,
  distance,
  roofArea,
  sidesCross,
  sunnySide,
  wallDirections,
  type Point,
} from '../src/roofGeometry';

const HOME = { latitude: 35.2362, longitude: 25.1599 };
const METRES_PER_DEGREE = 111_195;

/** Places corners given in metres east and north of a point, turned clockwise. */
function shape(corners: [number, number][], turn = 0, home = HOME): Point[] {
  const angle = (turn * Math.PI) / 180;
  return corners.map(([east, north]) => {
    const x = east * Math.cos(angle) + north * Math.sin(angle);
    const y = north * Math.cos(angle) - east * Math.sin(angle);
    return {
      latitude: home.latitude + y / METRES_PER_DEGREE,
      longitude:
        home.longitude + x / (METRES_PER_DEGREE * Math.cos((home.latitude * Math.PI) / 180)),
    };
  });
}
const box = (width: number, depth: number): [number, number][] => [
  [0, 0],
  [width, 0],
  [width, depth],
  [0, depth],
];

describe('roofArea', () => {
  it('measures a house in square metres', () => {
    expect(roofArea([shape(box(12, 10), 25)])).toBeCloseTo(120, 0);
  });

  it('does not depend on the order of the corners', () => {
    expect(roofArea([shape(box(12, 10)).reverse()])).toBeCloseTo(120, 0);
  });

  it('leaves out a courtyard', () => {
    const yard = shape([
      [5, 5],
      [5, 9],
      [10, 9],
      [10, 5],
    ]);
    expect(roofArea([shape(box(20, 20)), yard])).toBeCloseTo(380, 0);
  });

  it('is zero before there are three corners', () => {
    expect(roofArea([[]])).toBe(0);
    expect(roofArea([shape(box(12, 10)).slice(0, 2)])).toBe(0);
  });
});

it('measures the distance between two corners in metres', () => {
  const [from, to] = shape(box(12, 10), 40);
  expect(distance(from!, to!)).toBeCloseTo(12, 1);
});

it('finds the centre by area, not by counting corners', () => {
  // The extra corners along one wall must not pull the centre towards it.
  const outline = shape([
    [0, 0],
    [3, 0],
    [6, 0],
    [9, 0],
    [12, 0],
    [12, 10],
    [0, 10],
  ]);
  const [expected] = shape([[6, 5]]);
  expect(distance(centre(outline), expected!)).toBeLessThan(0.05);
});

describe('wallDirections', () => {
  it.each([0, 25, 45, 80])('finds the four sides of a house turned by %i°', (turn) => {
    const directions = wallDirections(shape(box(12, 10), turn));
    const expected = [turn, turn + 90, turn + 180, turn + 270].map((d) => d % 360);
    expect(directions).toEqual(expected.sort((a, b) => a - b));
  });

  it('is not thrown off by a cut corner', () => {
    const outline = shape(
      [
        [0, 0],
        [12, 0],
        [12, 8],
        [10, 10],
        [0, 10],
      ],
      20,
    );
    expect(wallDirections(outline)).toEqual([20, 110, 200, 290]);
  });
});

describe('sunnySide', () => {
  it('is the side nearest to south in the north', () => {
    expect(sunnySide([20, 110, 200, 290], 35)).toBe(200);
  });
  it('is the side nearest to north in the south', () => {
    expect(sunnySide([80, 170, 260, 350], -35)).toBe(350);
  });
});

describe('contains', () => {
  const rings = [
    shape(box(20, 20)),
    shape([
      [5, 5],
      [5, 9],
      [10, 9],
      [10, 5],
    ]),
  ];
  it.each([
    ['on the roof', [2, 2], true],
    ['next to it', [21, 2], false],
    ['in the courtyard', [7, 7], false],
  ] as [string, [number, number], boolean][])('%s', (_, place, inside) => {
    expect(contains(rings, shape([place])[0]!)).toBe(inside);
  });
});

describe('sidesCross', () => {
  it('accepts a normal roof', () => {
    expect(sidesCross(shape(box(12, 10), 30))).toBe(false);
  });
  it('rejects a bow tie', () => {
    const [a, b, c, d] = shape(box(12, 10));
    expect(sidesCross([a!, c!, b!, d!])).toBe(true);
  });
});
