import { Chart } from 'chart.js';

/** Reads the page's colours and font, so the charts match it. */
export function applyChartStyle(): (name: string) => string {
  const style = getComputedStyle(document.documentElement);
  const color = (name: string) => style.getPropertyValue(name).trim();
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 13;
  Chart.defaults.color = color('--muted');
  return color;
}

export function animation(): false | { duration: number } {
  return matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 400 };
}
