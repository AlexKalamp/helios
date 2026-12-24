/** Wording and local times for the forecast. Times are always shown where the roof is. */

import type { BestHours, ForecastDay } from './api';

/** Two digits: a daily forecast is far less exact than a yearly total. */
export function rough(value: number): string {
  return new Intl.NumberFormat('en-GB', { maximumSignificantDigits: 2 }).format(value);
}

/** The range that held the outcome on 8 of 10 past days like this one. */
export function likelyRange({ low_kwh, high_kwh }: ForecastDay): string {
  const [low, high] = [rough(low_kwh), rough(high_kwh)];
  return low === high ? `about ${low}` : `${low}–${high}`;
}

export function localHour(time: string, timeZone: string): number {
  const text = new Intl.DateTimeFormat('en-GB', { timeZone, hour: '2-digit', hourCycle: 'h23' });
  return Number(text.format(new Date(time)));
}

export function clock(time: string, timeZone: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(time));
}

export function timeRange({ start, end }: BestHours, timeZone: string): string {
  return `${clock(start, timeZone)}–${clock(end, timeZone)}`;
}

export function weekday(time: string, timeZone: string, width: 'long' | 'short'): string {
  return new Intl.DateTimeFormat('en-GB', { timeZone, weekday: width }).format(new Date(time));
}

export function dayName(date: string, index: number): string {
  if (index === 0) return 'Today';
  if (index === 1) return 'Tomorrow';
  // The date is already local to the roof, so it must not be shifted again.
  return weekday(`${date}T00:00:00Z`, 'UTC', 'long');
}

/** Day names inside a sentence: "today", but "Wednesday". */
export function dayInSentence(date: string, index: number): string {
  const name = dayName(date, index);
  return index < 2 ? name.toLowerCase() : name;
}

export function bestTimeText(days: ForecastDay[], timeZone: string): string {
  const index = days.findIndex((day) => day.best_hours);
  const day = days[index];
  if (!day?.best_hours) return 'There is too little sun this week to plan around.';
  return `Good time to run the washing machine: ${dayInSentence(day.date, index)}, ${timeRange(day.best_hours, timeZone)}.`;
}
