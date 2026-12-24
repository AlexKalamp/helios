/** Turns the forecast into the "Next 7 days" tab. */

import type { Forecast } from './api';
import { byId } from './dom';
import {
  bestTimeText,
  clock,
  dayInSentence,
  dayName,
  likelyRange,
  rough,
  timeRange,
} from './forecastText';
import { drawHourlyCharts } from './hourlyCharts';
import { fillAssumptions, fillTable } from './tables';

export function showForecast(forecast: Forecast): void {
  const { days, hours, timezone } = forecast;
  const total = days.reduce((sum, day) => sum + day.energy_kwh, 0);
  byId('forecast-headline').textContent = `Expect about ${rough(total)} kWh over the next 7 days.`;

  const energies = days.map((day) => day.energy_kwh);
  const describe = (energy: number) => {
    const index = energies.indexOf(energy);
    return `${dayInSentence(days[index]!.date, index)} with about ${rough(energy)} kWh`;
  };
  byId('forecast-detail').textContent =
    `The strongest day is ${describe(Math.max(...energies))}, the weakest ${describe(Math.min(...energies))}.`;

  byId('best-time').textContent = bestTimeText(days, timezone);
  showDays(forecast);
  drawHourlyCharts(forecast);
  fillTable(
    byId<HTMLTableElement>('hours-table'),
    ['Time', 'Power (kW)', 'Cloud', 'Temperature'],
    hours.map((hour) => [
      `${new Intl.DateTimeFormat('en-GB', { timeZone: timezone, weekday: 'short' }).format(new Date(hour.time))} ${clock(hour.time, timezone)}`,
      hour.power_kw.toFixed(1),
      `${Math.round(hour.cloud_cover * 100)}%`,
      `${Math.round(hour.temp_air)} °C`,
    ]),
  );

  const retrieved = new Date(forecast.retrieved_at);
  const date = new Intl.DateTimeFormat('en-GB', {
    timeZone: timezone,
    day: 'numeric',
    month: 'long',
  }).format(retrieved);
  byId('forecast-source').textContent =
    `Forecast fetched on ${date} at ${clock(forecast.retrieved_at, timezone)}. All times are local to the roof (${timezone.replaceAll('_', ' ')}).`;
  fillAssumptions(byId('forecast-assumptions'), forecast.assumptions);
}

function showDays({ days, timezone }: Forecast): void {
  const table = byId<HTMLTableElement>('days');
  fillTable(
    table,
    ['Day', 'Energy (kWh), likely range below', 'Best hours'],
    days.map((day, index) => [
      dayName(day.date, index),
      rough(day.energy_kwh),
      day.best_hours
        ? timeRange(day.best_hours, timezone)
        : index === 0
          ? 'None left'
          : 'Too little sun',
    ]),
  );
  const most = Math.max(...days.map((day) => day.energy_kwh), Number.MIN_VALUE);
  days.forEach((day, index) => {
    const bar = document.createElement('span');
    bar.className = 'bar';
    bar.style.setProperty('--share', `${day.energy_kwh / most}`);
    const range = document.createElement('span');
    range.className = 'range';
    range.textContent = likelyRange(day);
    const cell = table.tBodies[0]?.rows[index]?.cells[1];
    cell?.prepend(bar);
    cell?.append(range);
  });
}
