import { describe, expect, it } from 'vitest';
import {
  bestTimeText,
  dayName,
  likelyRange,
  localHour,
  rough,
  timeRange,
} from '../src/forecastText';

const day = (date: string, start?: string, end?: string) => ({
  date,
  energy_kwh: 10,
  low_kwh: 8.4,
  high_kwh: 12.3,
  best_hours: start && end ? { start, end } : null,
});

describe('rough', () => {
  it('keeps two digits, since a forecast is less exact than a yearly total', () => {
    expect(rough(118.4)).toBe('120');
    expect(rough(21.6)).toBe('22');
    expect(rough(7.43)).toBe('7.4');
    expect(rough(0)).toBe('0');
    expect(rough(1234)).toBe('1,200');
  });
});

describe('likelyRange', () => {
  it('rounds both ends like the forecast itself', () => {
    expect(likelyRange(day('2026-12-22'))).toBe('8.4–12');
  });

  it('does not show a range from a number to itself', () => {
    expect(likelyRange({ ...day('2026-12-22'), low_kwh: 0, high_kwh: 0 })).toBe('about 0');
  });
});

describe('local time', () => {
  it('shows hours where the roof is, not where the browser is', () => {
    const range = { start: '2026-12-22T09:00:00Z', end: '2026-12-22T12:00:00Z' };
    expect(timeRange(range, 'Europe/Athens')).toBe('11:00–14:00');
    expect(timeRange(range, 'Asia/Kolkata')).toBe('14:30–17:30');
    expect(localHour('2026-12-21T22:00:00Z', 'Europe/Athens')).toBe(0);
  });
});

describe('dayName', () => {
  it('uses today and tomorrow, then weekdays', () => {
    expect(dayName('2026-12-21', 0)).toBe('Today');
    expect(dayName('2026-12-22', 1)).toBe('Tomorrow');
    expect(dayName('2026-12-23', 2)).toBe('Wednesday');
  });
});

describe('bestTimeText', () => {
  const start = '2026-12-22T09:00:00Z';
  const end = '2026-12-22T12:00:00Z';

  it('suggests the first day with good hours', () => {
    const days = [day('2026-12-21'), day('2026-12-22', start, end)];
    expect(bestTimeText(days, 'Europe/Athens')).toBe(
      'Good time to run the washing machine: tomorrow, 11:00–14:00.',
    );
  });

  it('says so when the whole week is dark', () => {
    expect(bestTimeText([day('2026-12-21')], 'Europe/Athens')).toBe(
      'There is too little sun this week to plan around.',
    );
  });
});
