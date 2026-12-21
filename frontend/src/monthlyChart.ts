import { BarController, BarElement, CategoryScale, Chart, LinearScale, Tooltip } from 'chart.js';
import { animation, applyChartStyle } from './chartStyle';
import { about } from './format';

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

export const MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

let chart: Chart | null = null;

export function drawMonthlyChart(canvas: HTMLCanvasElement, monthlyKwh: number[]): void {
  const color = applyChartStyle();
  chart?.destroy();
  chart = new Chart(canvas, {
    type: 'bar',
    data: {
      labels: MONTHS,
      datasets: [
        {
          data: monthlyKwh,
          backgroundColor: color('--step-3'),
          borderRadius: { topLeft: 4, topRight: 4 },
          categoryPercentage: 0.9,
          barPercentage: 0.85,
        },
      ],
    },
    options: {
      maintainAspectRatio: false,
      animation: animation(),
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: {
          ticks: { maxRotation: 0 },
          grid: { display: false },
          border: { color: color('--line') },
        },
        y: {
          beginAtZero: true,
          title: { display: true, text: 'kWh' },
          grid: { color: color('--line') },
          border: { display: false },
          ticks: { maxTicksLimit: 5 },
        },
      },
      plugins: {
        tooltip: {
          displayColors: false,
          callbacks: { label: (item) => `About ${about(item.parsed.y ?? 0)} kWh` },
        },
      },
    },
  });
}
