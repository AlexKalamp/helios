/**
 * The roof dial is a map of every possible roof: direction is the compass direction,
 * distance from the centre is steepness (centre = flat, rim = vertical).
 * Coordinates are on a unit circle with y pointing down, as in SVG.
 */

// The rim is drawn slightly past 90° so that cells centred on 90° fit inside.
export const RIM_TILT = 95;

export interface Point {
  x: number;
  y: number;
}

export function positionOf(tilt: number, azimuth: number): Point {
  if (tilt === 0) return { x: 0, y: 0 };
  const radius = tilt / RIM_TILT;
  const angle = (azimuth * Math.PI) / 180;
  return { x: radius * Math.sin(angle), y: -radius * Math.cos(angle) };
}

/** The roof at a point, in 5° steps: finer than that is not worth dragging for. */
export function orientationAt(x: number, y: number): { tilt: number; azimuth: number } {
  const degrees = (Math.atan2(x, -y) * 180) / Math.PI;
  const tilt = Math.round((Math.hypot(x, y) * RIM_TILT) / 5) * 5;
  // The extra "+ 360" keeps western directions positive.
  return { tilt: Math.min(tilt, 90), azimuth: (Math.round(degrees / 5) * 5 + 360) % 360 };
}

export interface Marker {
  point: Point;
  text: string;
  isBest: boolean;
}

/** Labels for the best roof and yours. Those too close to tell apart share one marker. */
export function markersFor(best: Point, yours: Point[]): Marker[] {
  const near = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y) < 0.18;
  let sides = yours.map((point, i) => ({
    point,
    text: yours.length > 1 ? `Side ${i + 1}` : 'Yours',
    isBest: false,
  }));
  const [first, second] = yours;
  if (first && second && near(first, second)) {
    sides = [{ point: first, text: 'Both sides', isBest: false }];
  }
  const close = sides.filter(({ point }) => near(point, best));
  const name = close.length > 1 ? 'Both sides' : close[0]?.text;
  return [
    { point: best, text: name ? `${name}, near the best` : 'Best', isBest: true },
    ...sides.filter((side) => !close.includes(side)),
  ];
}

/** SVG path of one ring segment. */
export function cellPath(tiltFrom: number, tiltTo: number, azFrom: number, azTo: number): string {
  const at = (tilt: number, azimuth: number) => {
    const { x, y } = positionOf(tilt, azimuth);
    return `${x.toFixed(4)} ${y.toFixed(4)}`;
  };
  const outer = tiltTo / RIM_TILT;
  const inner = tiltFrom / RIM_TILT;
  return (
    `M${at(tiltTo, azFrom)}A${outer} ${outer} 0 0 1 ${at(tiltTo, azTo)}` +
    `L${at(tiltFrom, azTo)}A${inner} ${inner} 0 0 0 ${at(tiltFrom, azFrom)}Z`
  );
}

/** Lower bound of each colour step, as a share of the best yield. */
export const SHARE_STEPS = [0, 0.5, 0.6, 0.7, 0.8, 0.9] as const;

export function shareStep(share: number): number {
  return SHARE_STEPS.findLastIndex((from) => share >= from);
}
