/** Measures roof outlines on the ground. Pure functions; directions are degrees from north. */

export interface Point {
  latitude: number;
  longitude: number;
}

/** The outer edge first, then any courtyards. The first corner is not repeated. */
export type Outline = Point[][];

type Metres = [east: number, north: number];

const METRES_PER_DEGREE = 111_195;
const radians = (degrees: number) => (degrees * Math.PI) / 180;

/** A flat grid around `origin`; exact enough for anything as small as a building. */
function toMetres(points: Point[], origin: Point): Metres[] {
  const perDegreeEast = METRES_PER_DEGREE * Math.cos(radians(origin.latitude));
  return points.map(({ latitude, longitude }) => [
    (longitude - origin.longitude) * perDegreeEast,
    (latitude - origin.latitude) * METRES_PER_DEGREE,
  ]);
}

/** Each corner with the one after it, going all the way round. */
function sides<T>(corners: T[]): [T, T][] {
  return corners.map((corner, i) => [corner, corners[(i + 1) % corners.length]!]);
}

const cross = ([ax, ay]: Metres, [bx, by]: Metres) => ax * by - bx * ay;

function ringArea(ring: Point[]): number {
  if (ring.length < 3) return 0;
  const twice = sides(toMetres(ring, ring[0]!)).reduce((sum, [a, b]) => sum + cross(a, b), 0);
  return Math.abs(twice) / 2;
}

/** In m², seen from above. */
export function roofArea([outer = [], ...courtyards]: Outline): number {
  return courtyards.reduce((area, yard) => area - ringArea(yard), ringArea(outer));
}

/** In metres. */
export function distance(from: Point, to: Point): number {
  return Math.hypot(...toMetres([to], from)[0]!);
}

/** The centre of the area. Needs a shape that has one. */
export function centre(ring: Point[]): Point {
  const origin = ring[0]!;
  let twiceArea = 0;
  let east = 0;
  let north = 0;
  for (const [a, b] of sides(toMetres(ring, origin))) {
    const part = cross(a, b);
    twiceArea += part;
    east += (a[0] + b[0]) * part;
    north += (a[1] + b[1]) * part;
  }
  const perDegreeEast = METRES_PER_DEGREE * Math.cos(radians(origin.latitude));
  return {
    latitude: origin.latitude + north / (3 * twiceArea) / METRES_PER_DEGREE,
    longitude: origin.longitude + east / (3 * twiceArea) / perDegreeEast,
  };
}

/**
 * The four directions the building's sides face, in whole degrees from low to high.
 * The longest wall sets them; walls nearly in line with it, or square to it, refine them.
 */
export function wallDirections(ring: Point[]): number[] {
  const walls = sides(toMetres(ring, ring[0]!)).map(([a, b]) => ({
    length: Math.hypot(b[0] - a[0], b[1] - a[1]),
    direction: (Math.atan2(b[0] - a[0], b[1] - a[1]) * 180) / Math.PI,
  }));
  const longest = walls.reduce((a, b) => (b.length > a.length ? b : a));
  let turn = 0;
  let total = 0;
  for (const { length, direction } of walls) {
    const quarterTurns = (direction - longest.direction) / 90;
    const off = (quarterTurns - Math.round(quarterTurns)) * 90;
    if (Math.abs(off) > 15) continue;
    turn += off * length;
    total += length;
  }
  const first = Math.round(longest.direction + turn / total + 360) % 90;
  return [first, first + 90, first + 180, first + 270];
}

/** The direction panels should face to get the most sun over a year. */
export const towardsEquator = (latitude: number) => (latitude < 0 ? 0 : 180);

export function sunnySide(directions: number[], latitude: number): number {
  const towardsSun = (direction: number) => Math.cos(radians(direction - towardsEquator(latitude)));
  return directions.reduce((a, b) => (towardsSun(b) > towardsSun(a) ? b : a));
}

export function contains(outline: Outline, point: Point): boolean {
  // Counts the sides crossed on the way out; a courtyard's sides count too.
  let inside = false;
  for (const ring of outline) {
    for (const [[ax, ay], [bx, by]] of sides(toMetres(ring, point))) {
      if (ay > 0 !== by > 0 && ax + (-ay / (by - ay)) * (bx - ax) > 0) inside = !inside;
    }
  }
  return inside;
}

/** True when the outline runs across itself, so it has no meaningful area. */
export function sidesCross(ring: Point[]): boolean {
  if (ring.length < 4) return false;
  const all = sides(toMetres(ring, ring[0]!));
  const turn = (a: Metres, b: Metres, c: Metres) =>
    Math.sign(cross([b[0] - a[0], b[1] - a[1]], [c[0] - a[0], c[1] - a[1]]));
  return all.some(([a, b], i) =>
    all.some(([c, d], j) => {
      const neighbours = Math.abs(i - j) <= 1 || Math.abs(i - j) === all.length - 1;
      return !neighbours && turn(a, b, c) !== turn(a, b, d) && turn(c, d, a) !== turn(c, d, b);
    }),
  );
}
