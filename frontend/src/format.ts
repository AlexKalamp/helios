/** Text shown to the user: rounding, compass names, durations. */

import type { Battery, Household } from './api';

/** Rounds to about 1 % of the value, since the model is not more exact than that. */
export function roundSensibly(value: number): number {
  if (value === 0) return 0;
  const step = 10 ** Math.floor(Math.log10(Math.abs(value))) / 20;
  return Math.round(value / step) * step;
}

const wholeNumber = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 });

export function about(value: number): string {
  return wholeNumber.format(roundSensibly(value));
}

export function percent(share: number, digits = 0): string {
  return `${(share * 100).toFixed(digits)}%`;
}

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

const DIRECTIONS = [
  'north',
  'north-east',
  'east',
  'south-east',
  'south',
  'south-west',
  'west',
  'north-west',
] as const;

export function directionName(azimuth: number): string {
  return DIRECTIONS[Math.round(azimuth / 45) % 8] ?? 'north';
}

export function roofText(tilt: number, azimuth: number): string {
  return tilt === 0 ? 'flat' : `facing ${directionName(azimuth)}, tilted ${tilt}°`;
}

/** One or two roof sides in words. */
export function roofsText(sides: { tilt: number; azimuth: number }[]): string {
  const texts = [...new Set(sides.map(({ tilt, azimuth }) => roofText(tilt, azimuth)))];
  const [first, second] = sides;
  if (texts.length > 1 && first && second && first.tilt === second.tilt) {
    const names = `${directionName(first.azimuth)} and ${directionName(second.azimuth)}`;
    return `facing ${names}, tilted ${first.tilt}°`;
  }
  return texts.join(', and ');
}

export function paybackText(years: number): string {
  const halves = Math.round(years * 2);
  if (halves < 2) return 'less than a year';
  const whole = Math.floor(halves / 2);
  const amount = halves % 2 ? `${whole}½` : `${whole}`;
  return `about ${amount} ${halves === 2 ? 'year' : 'years'}`;
}

export function euros(amount: number): string {
  return `${amount < 0 ? '−' : ''}€${about(Math.abs(amount))}`;
}

export function batteryText(battery: Battery, without: Household, lifeYears: number): string {
  const { capacity_kwh: size, extra_savings: extra, payback_years: years } = battery;
  const use = `With a ${size} kWh battery you would use ${percent(battery.used_share)} of your solar energy yourself instead of ${percent(without.used_share)}.`;
  if (years === null) {
    return `${use} At these prices that saves nothing extra, so the battery never pays for itself.`;
  }
  const money = `${use} It costs about ${euros(battery.cost)} and saves about ${euros(extra)} more a year, so it pays for itself in ${paybackText(years)}`;
  if (years > lifeYears)
    return `${money}. That is longer than the ${lifeYears} years it should last.`;
  return `${money}, and should last about ${lifeYears}.`;
}

export function assumptionValue({ value, unit }: { value: number; unit: string }): string {
  if (unit === 'fraction') return `${Number((value * 100).toFixed(2))}%`;
  if (unit === '1/°C') return `${Number((value * 100).toFixed(3))}% per °C`;
  if (unit === 'ratio') return `${value}`;
  return `${value} ${unit}`;
}
