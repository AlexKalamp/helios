/** Turns API answers into the results column. */

import type { Plan, RoofComparison } from './api';
import { drawHeatmap } from './dial';
import { SHARE_STEPS } from './dialGeometry';
import { about, assumptionValue, paybackText, percent, roofText } from './format';
import { byId } from './dom';
import { drawMonthlyChart, MONTHS } from './monthlyChart';

export function showPlan(plan: Plan): void {
  byId('plan').hidden = false;
  byId('headline').textContent = `This roof would make about ${about(plan.annual_kwh)} kWh a year.`;
  const spread = plan.pvgis
    ? ` The weather typically moves that up or down by about ${about(plan.pvgis.year_to_year_sd_kwh)} kWh from year to year.`
    : '';
  byId('headline-detail').textContent =
    `That is ${about(plan.specific_yield)} kWh for each of its ${Number(plan.kwp.toFixed(1))} kWp.${spread}`;

  drawMonthlyChart(byId<HTMLCanvasElement>('monthly'), plan.monthly_kwh);
  fillTable(
    byId<HTMLTableElement>('monthly-table'),
    ['Month', 'Helios (kWh)', 'PVGIS (kWh)'],
    plan.monthly_kwh.map((kwh, month) => {
      const theirs = plan.pvgis?.monthly_kwh[month];
      return [MONTHS[month] ?? '', about(kwh), theirs === undefined ? 'n/a' : about(theirs)];
    }),
  );
  showPayback(plan);
  showPvgisCheck(plan);
  showAssumptions(plan);
}

function showPayback({ economics }: Plan): void {
  const cost = `€${about(economics.installed_cost)}`;
  byId('payback').textContent =
    economics.payback_years === null
      ? `The system costs about ${cost}. At these prices it saves nothing, so it never pays for itself.`
      : `The system costs about ${cost} and saves about €${about(economics.annual_savings)} a year, so it pays for itself in ${paybackText(economics.payback_years)}.`;
}

function showPvgisCheck({ pvgis }: Plan): void {
  if (!pvgis) {
    byId('pvgis-check').textContent =
      'PVGIS did not answer, so there is no cross-check. Calculate again to retry.';
    return;
  }
  const gap = Math.abs(pvgis.difference);
  const position =
    gap < 0.0005 ? 'the same' : `${percent(gap, 1)} ${pvgis.difference > 0 ? 'above' : 'below'} it`;
  byId('pvgis-check').textContent =
    `The European Commission's own calculator gives about ${about(pvgis.annual_kwh)} kWh a year for this system. Our figure is ${position}.`;
}

function showAssumptions({ assumptions, weather_source: source }: Plan): void {
  byId('weather-source').textContent =
    `Weather is a typical year built from ${source.year_min}–${source.year_max} satellite data (${source.radiation_db}).`;
  byId('assumptions').replaceChildren(
    ...assumptions.map((item) => {
      const row = document.createElement('div');
      const term = document.createElement('dt');
      term.textContent = item.label;
      const value = document.createElement('dd');
      value.textContent = assumptionValue(item);
      const note = document.createElement('dd');
      note.className = 'source';
      note.textContent = item.source;
      row.append(term, value, note);
      return row;
    }),
  );
}

export function showRoofComparison(
  comparison: RoofComparison,
  yours: { tilt: number; azimuth: number },
): void {
  const { best } = comparison;
  const share = comparison.yours.share_of_best;
  byId('roof-verdict').textContent =
    share > 0.995
      ? `Yes. It makes as much as the best possible roof here, which is ${roofText(best.tilt, best.azimuth)}.`
      : `It makes ${percent(share)} of the best possible roof here, which is ${roofText(best.tilt, best.azimuth)}.`;

  const readout = byId('heatmap-readout');
  const describe = (tilt: number, azimuth: number, specificYield: number) =>
    `A roof ${roofText(tilt, azimuth)} makes about ${about(specificYield)} kWh per kWp, ${percent(specificYield / best.specific_yield)} of the best.`;
  const invite = () => {
    readout.textContent = 'Point at a roof on the chart, or tap it, to see what it would make.';
  };
  invite();
  drawHeatmap(byId('heatmap'), comparison, yours, (cell) => {
    if (cell) readout.textContent = describe(cell.tilt, cell.azimuth, cell.specificYield);
    else invite();
  });

  byId('heatmap-legend').replaceChildren(
    ...SHARE_STEPS.map((from, step) => {
      const item = document.createElement('li');
      item.className = `step-${step}`;
      const to = SHARE_STEPS[step + 1] ?? 1;
      item.textContent = step === 0 ? 'Under 50%' : `${percent(from)} to ${percent(to)}`;
      return item;
    }),
  );
  fillTable(
    byId<HTMLTableElement>('heatmap-table'),
    ['Tilt', ...comparison.azimuths.map((azimuth) => `${azimuth}°`)],
    comparison.tilts.map((tilt, row) => [
      `${tilt}°`,
      ...(comparison.specific_yield[row] ?? []).map(about),
    ]),
  );
  byId('comparison').hidden = false;
  byId('heatmap-details').hidden = false;
}

export function clearRoofComparison(message: string): void {
  byId('roof-verdict').textContent = message;
  byId('comparison').hidden = true;
  byId('heatmap-details').hidden = true;
}

function fillTable(table: HTMLTableElement, head: string[], rows: string[][]): void {
  table.replaceChildren();
  const headRow = table.createTHead().insertRow();
  for (const text of head) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    headRow.append(cell);
  }
  const body = table.createTBody();
  for (const [first, ...rest] of rows) {
    const row = body.insertRow();
    const name = document.createElement('th');
    name.scope = 'row';
    name.textContent = first ?? '';
    row.append(name);
    for (const text of rest) row.insertCell().textContent = text;
  }
}
