/**
 * Power, cloud cover and temperature as three charts sharing one time axis. Separate charts
 * rather than an overlay with several scales, which would suggest crossings that mean nothing.
 */

import {
  CategoryScale,
  Chart,
  Filler,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js';
import type { Forecast } from './api';
import { animation, applyChartStyle } from './chartStyle';
import { byId } from './dom';
import { clock, localHour, weekday } from './forecastText';

Chart.register(
  CategoryScale,
  Filler,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
);

interface Row {
  id: string;
  values: number[];
  color: string;
  max?: number;
  ticks: number;
  fill?: string;
}

let charts: Chart<'line', number[], string>[] = [];

export function drawHourlyCharts(forecast: Forecast): void {
  const color = applyChartStyle();
  const { hours, timezone } = forecast;
  const localHours = hours.map((hour) => localHour(hour.time, timezone));
  const dayStarts = new Set(localHours.flatMap((hour, index) => (hour === 0 ? [index] : [])));
  const best = bestHourPositions(forecast);
  const describe = (index: number): string[] => {
    const hour = hours[index];
    if (!hour) return [];
    return [
      `${hour.power_kw.toFixed(1)} kW`,
      `${Math.round(hour.cloud_cover * 100)}% cloud`,
      `${Math.round(hour.temp_air)} °C`,
    ];
  };

  const rows: Row[] = [
    {
      id: 'power-chart',
      values: hours.map((hour) => hour.power_kw),
      color: color('--step-3'),
      fill: `${color('--step-1')}55`,
      ticks: 5,
    },
    {
      id: 'cloud-chart',
      values: hours.map((hour) => hour.cloud_cover * 100),
      color: color('--muted'),
      max: 100,
      ticks: 3,
    },
    {
      id: 'temperature-chart',
      values: hours.map((hour) => hour.temp_air),
      color: color('--muted'),
      ticks: 3,
    },
  ];

  charts.forEach((chart) => chart.destroy());
  charts = rows.map(
    ({ id, values, color: line, max, ticks, fill }, row) =>
      new Chart(byId<HTMLCanvasElement>(id), {
        type: 'line',
        data: {
          labels: hours.map((hour) => hour.time),
          datasets: [
            {
              data: values,
              borderColor: line,
              borderWidth: 2,
              backgroundColor: fill ?? 'transparent',
              fill: fill !== undefined,
              // The piece of the curve after each point stands for that hour.
              segment: fill
                ? {
                    backgroundColor: ({ p0DataIndex }) =>
                      best.has(p0DataIndex) ? color('--sun') : undefined,
                  }
                : {},
              pointRadius: 0,
              pointHoverRadius: 4,
              pointHoverBackgroundColor: line,
            },
          ],
        },
        options: {
          maintainAspectRatio: false,
          animation: animation(),
          interaction: { mode: 'index', intersect: false },
          onHover: (_event, active) => showSameHour(row, active[0]?.index),
          scales: {
            x: {
              grid: {
                drawTicks: false,
                color: ({ index }) => (dayStarts.has(index) ? color('--line') : 'transparent'),
              },
              ticks: {
                autoSkip: false,
                maxRotation: 0,
                // One name per day, under its noon.
                callback: (_value, index) =>
                  localHours[index] === 12 ? weekday(hours[index]!.time, timezone, 'short') : '',
              },
            },
            y: {
              // Clear-sky zero for power and clouds; temperature picks its own range.
              ...(id === 'temperature-chart' ? {} : { beginAtZero: true }),
              ...(max === undefined ? {} : { max }),
              grid: { color: color('--line') },
              border: { display: false },
              ticks: { maxTicksLimit: ticks, precision: 0 },
              // The same width in every chart keeps the days lined up.
              afterFit: (axis) => {
                axis.width = 40;
              },
            },
          },
          plugins: {
            tooltip: {
              displayColors: false,
              callbacks: {
                title: ([item]) => {
                  const time = hours[item?.dataIndex ?? 0]!.time;
                  return `${weekday(time, timezone, 'long')} ${clock(time, timezone)}`;
                },
                label: (item) => describe(item.dataIndex),
              },
            },
          },
        },
      }),
  );
  for (const chart of charts) {
    chart.canvas.onpointerleave = () => showSameHour(-1, undefined);
  }
}

/** Marks the hovered hour in the other charts too. */
function showSameHour(source: number, index: number | undefined): void {
  charts.forEach((chart, row) => {
    if (row === source) return;
    chart.setActiveElements(index === undefined ? [] : [{ datasetIndex: 0, index }]);
    chart.draw();
  });
}

/** Positions in `hours` that belong to a day's best hours. */
function bestHourPositions({ days, hours }: Forecast): Set<number> {
  const isBest = (time: number) =>
    days.some(
      ({ best_hours: best }) =>
        best && time >= Date.parse(best.start) && time < Date.parse(best.end),
    );
  return new Set(hours.flatMap((hour, index) => (isBest(Date.parse(hour.time)) ? [index] : [])));
}
