import '@fontsource-variable/commissioner/index.css';
import './style.css';
import { ApiError, getDefaults, getPlan, getRoofComparison } from './api';
import { createRoofPicker } from './dial';
import { byId } from './dom';
import { roofText } from './format';
import { createMap } from './map';
import { clearRoofComparison, showPlan, showRoofComparison } from './results';
import {
  loadSettings,
  saveSettings,
  settingsFromDefaults,
  toPlanRequest,
  type Settings,
} from './settings';

const form = byId<HTMLFormElement>('setup');
const field = (name: string) => form.elements.namedItem(name) as HTMLInputElement;
const NUMBER_FIELDS = [
  'latitude',
  'longitude',
  'tilt',
  'azimuth',
  'kwp',
  'panelArea',
  'systemLossPct',
  'tempCoeffPct',
  'costPerKwp',
  'pricePerKwh',
  'selfConsumptionPct',
  'exportPricePerKwh',
] as const satisfies readonly (keyof Settings)[];

// The form fields are the single source of truth; the map and the dial only write to them.
function readForm(): Settings {
  const numbers = Object.fromEntries(
    NUMBER_FIELDS.map((name) => [name, field(name).valueAsNumber]),
  ) as Omit<Settings, 'sizeMode'>;
  return { ...numbers, sizeMode: new FormData(form).get('sizeMode') === 'area' ? 'area' : 'kwp' };
}

function fillForm(settings: Settings): void {
  for (const name of NUMBER_FIELDS) field(name).value = `${settings[name]}`;
  form.querySelector<HTMLInputElement>(`[name=sizeMode][value=${settings.sizeMode}]`)!.checked =
    true;
}

function setFields(values: Partial<Record<(typeof NUMBER_FIELDS)[number], number>>): void {
  for (const [name, value] of Object.entries(values)) field(name).value = `${value}`;
  form.dispatchEvent(new Event('input'));
}

async function start(): Promise<void> {
  const defaults = await getDefaults();
  const settings = loadSettings(localStorage) ?? settingsFromDefaults(defaults);
  fillForm(settings);

  const map = createMap(byId('map'), settings, (latitude, longitude) =>
    setFields({ latitude, longitude }),
  );
  const picker = createRoofPicker(byId('picker'), (tilt, azimuth) => setFields({ tilt, azimuth }));

  const syncForm = () => {
    const now = readForm();
    for (const element of form.querySelectorAll<HTMLElement>('[data-size]')) {
      const active = element.dataset.size === now.sizeMode;
      element.hidden = !active;
      // A disabled field is skipped by the browser's validation.
      const input = element.querySelector('input');
      if (input) input.disabled = !active;
    }
    byId('area-text').textContent = `Room for about ${Number(
      ((now.panelArea || 0) * defaults.kwp_per_m2).toFixed(1),
    )} kWp.`;
    if (field('tilt').validity.valid && field('azimuth').validity.valid) {
      picker.show(now.tilt, now.azimuth);
      const text = roofText(now.tilt, now.azimuth);
      byId('roof-text').textContent = text.charAt(0).toUpperCase() + text.slice(1);
    }
    if (field('latitude').validity.valid && field('longitude').validity.valid) {
      map.show(now.latitude, now.longitude);
    }
  };
  syncForm();

  form.addEventListener('input', () => {
    syncForm();
    byId('save-status').textContent = '';
    byId('stale').hidden = byId('plan').hidden;
  });
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    // The button can be a long way from the headline, on phones and desktops alike.
    byId('results').scrollIntoView();
    void calculate();
  });
  byId('save').addEventListener('click', () => {
    if (!form.reportValidity()) return;
    byId('save-status').textContent = saveSettings(localStorage, readForm())
      ? 'Saved in this browser. It will be here next time.'
      : 'This browser does not allow saving.';
  });
  byId('locate').addEventListener('click', locate);

  await calculate();
}

let latestRun = 0;

async function calculate(): Promise<void> {
  const settings = readForm();
  const request = toPlanRequest(settings);
  // A newer calculation makes the answers of an older one irrelevant.
  const run = ++latestRun;
  const outdated = () => run !== latestRun;

  byId('error').hidden = true;
  byId('stale').hidden = true;
  byId('progress').textContent =
    'Fetching weather data for this spot. The first time takes a few seconds.';
  byId('results').setAttribute('aria-busy', 'true');
  try {
    const plan = await getPlan(request);
    if (outdated()) return;
    showPlan(plan);
    clearRoofComparison('Comparing every direction and tilt…');
    // Asked second on purpose: it reuses the weather data the plan just fetched.
    const comparison = await getRoofComparison(request).catch((error: unknown) => {
      if (!outdated()) clearRoofComparison(messageOf(error));
      return null;
    });
    if (comparison && !outdated()) showRoofComparison(comparison, settings);
  } catch (error) {
    if (outdated()) return;
    byId('plan').hidden = true;
    showError(error);
  } finally {
    if (!outdated()) {
      byId('progress').textContent = '';
      byId('results').removeAttribute('aria-busy');
    }
  }
}

function locate(): void {
  const status = byId('locate-status');
  if (!('geolocation' in navigator)) {
    status.textContent = 'This browser cannot share a location. Use the map instead.';
    return;
  }
  status.textContent = 'Finding your location…';
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      status.textContent = '';
      setFields({
        latitude: Number(coords.latitude.toFixed(3)),
        longitude: Number(coords.longitude.toFixed(3)),
      });
    },
    () => {
      status.textContent = 'Could not get your location. Use the map instead.';
    },
    { timeout: 10_000 },
  );
}

function messageOf(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  console.error(error);
  return 'Something went wrong on this page. Reload it and try again.';
}

function showError(error: unknown): void {
  byId('error').textContent = messageOf(error);
  byId('error').hidden = false;
}

start().catch((error: unknown) => {
  byId('progress').textContent = '';
  showError(error);
});
