import '@fontsource-variable/commissioner/index.css';
import './style.css';
import {
  ApiError,
  getDefaults,
  getForecast,
  getPlan,
  getRoofComparison,
  waitForServer,
} from './api';
import type { PlanRequest } from './api';
import { createRoofPicker } from './dial';
import { byId } from './dom';
import { roofText } from './format';
import { showForecast } from './forecastView';
import { createRoofOnMap } from './roofOnMap';
import { clearRoofComparison, showPlan, showRoofComparison } from './planView';
import {
  loadSettings,
  saveSettings,
  settingsFromDefaults,
  toPlanRequest,
  type Settings,
} from './settings';
import { createTabs, TABS, tabFromAddress, type Tab } from './tabs';
import { getWeather, type WeatherRequest } from './weather';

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
  'exportPricePerKwh',
  'annualUseKwh',
  'batteryKwh',
  'batteryCostPerKwh',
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
  checkSizeMode(settings.sizeMode);
}

function checkSizeMode(mode: Settings['sizeMode']): void {
  form.querySelector<HTMLInputElement>(`[name=sizeMode][value=${mode}]`)!.checked = true;
}

function setFields({ sizeMode, ...numbers }: Partial<Settings>): void {
  for (const [name, value] of Object.entries(numbers)) field(name).value = `${value}`;
  if (sizeMode) checkSizeMode(sizeMode);
  form.dispatchEvent(new Event('input'));
}

const showWaking = () => {
  byId('progress').textContent =
    'Waking up the server. It sleeps when nobody is using it, and takes about a minute to start.';
};

// Set before anything can be calculated.
let weatherRequest: WeatherRequest;

async function start(): Promise<void> {
  await waitForServer(showWaking);
  const defaults = await getDefaults();
  weatherRequest = defaults.forecast_request;
  const standard = settingsFromDefaults(defaults);
  const saved = loadSettings(localStorage, standard);
  const settings = saved ?? standard;
  fillForm(settings);
  // Someone who saved a system comes back for the answer, not for the form.
  foldForm(saved !== null);

  const cityField = form.elements.namedItem('city') as HTMLSelectElement;
  for (const { name } of defaults.cities) cityField.add(new Option(name, name));
  // 'input' rather than 'change': it gets here before the form's own input handler, which
  // would set the picker back to match the old coordinates.
  cityField.addEventListener('input', () => {
    const city = defaults.cities.find(({ name }) => name === cityField.value);
    if (city) setFields({ latitude: city.latitude, longitude: city.longitude });
  });

  const roof = createRoofOnMap(settings, defaults.roof_coverage, setFields);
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
      const size = now.sizeMode === 'kwp' ? `${now.kwp} kWp` : `${now.panelArea} m² of panels`;
      byId('summary-text').textContent = `${size}, ${text}`;
    }
    if (field('latitude').validity.valid && field('longitude').validity.valid) {
      roof.show(now);
      const city = defaults.cities.find(
        ({ latitude, longitude }) => latitude === now.latitude && longitude === now.longitude,
      );
      cityField.value = city?.name ?? '';
    }
  };
  syncForm();

  form.addEventListener('input', () => {
    syncForm();
    byId('save-status').textContent = '';
    showIfStale();
  });
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    // The button can be a long way from the headline, on phones and desktops alike.
    foldForm(true);
    byId('results').focus({ preventScroll: true });
    byId('results').scrollIntoView();
    void calculate();
  });
  byId('save').addEventListener('click', () => {
    if (!form.reportValidity()) return;
    byId('save-status').textContent = saveSettings(localStorage, readForm())
      ? 'Saved in this browser. It will be here next time.'
      : 'This browser does not allow saving.';
  });
  byId('locate').addEventListener('click', () => locate(roof.zoomIn));
  byId('edit').addEventListener('click', () => {
    foldForm(false);
    form.scrollIntoView();
    (form.elements.namedItem('city') as HTMLSelectElement).focus({ preventScroll: true });
  });

  document.addEventListener('visibilitychange', refreshOldForecast);
  createTabs((tab) => {
    openTab = tab;
    // Answers that still match the form are shown again without asking the server.
    const answered = shownFor[tab] === questionFor(tab) && !isForecastOld();
    if (answered || !form.checkValidity()) {
      dropRunningCalculation();
      showPanels();
      if (shownFor[tab] === undefined) {
        showError(
          new ApiError(
            'Some of the numbers are missing or out of range. Correct them and press Calculate.',
          ),
        );
      }
    } else {
      void calculate();
    }
  });
}

/** An installed app can stay open for days, and "today" must not mean yesterday. */
function isForecastOld(): boolean {
  return openTab === 'forecast' && Date.now() - forecastFetchedAt > weatherRequest.max_age_s * 1000;
}

function refreshOldForecast(): void {
  const busy = byId('results').hasAttribute('aria-busy');
  if (document.hidden || busy || !navigator.onLine || !isForecastOld()) return;
  // With other inputs in the form, the page already asks to calculate again.
  if (shownFor.forecast === questionFor('forecast')) void calculate();
}

/** Folds the form into one line. Only has an effect on narrow screens (see style.css). */
function foldForm(folded: boolean): void {
  form.classList.toggle('folded', folded);
}

let openTab: Tab = tabFromAddress();
let forecastFetchedAt = 0;
/** The question each tab's visible answer belongs to; missing when it has no answer. */
const shownFor: Partial<Record<Tab, string>> = {};

/** Everything a tab's answer depends on. Prices do not affect the forecast. */
function questionFor(tab: Tab): string {
  const request = toPlanRequest(readForm());
  return JSON.stringify(tab === 'plan' ? request : request.system);
}

function showPanels(): void {
  for (const tab of TABS) {
    byId(`panel-${tab}`).hidden = tab !== openTab || shownFor[tab] === undefined;
  }
  showIfStale();
}

function showIfStale(): void {
  const answered = shownFor[openTab];
  byId('stale').hidden = answered === undefined || answered === questionFor(openTab);
}

let latestRun = 0;

/** Its answer, or its error, would otherwise turn up on the wrong tab. */
function dropRunningCalculation(): void {
  latestRun++;
  byId('error').hidden = true;
  finishProgress();
}

function finishProgress(): void {
  byId('progress').textContent = '';
  byId('results').removeAttribute('aria-busy');
}

async function calculate(): Promise<void> {
  const tab = openTab;
  const settings = readForm();
  const question = questionFor(tab);
  // A newer calculation makes the answers of an older one irrelevant.
  const run = ++latestRun;
  const outdated = () => run !== latestRun;

  showPanels();
  byId('error').hidden = true;
  byId('stale').hidden = true;
  const showFetching = () => {
    byId('progress').textContent =
      tab === 'plan'
        ? 'Fetching weather data for this spot. The first time takes a few seconds.'
        : 'Fetching the latest forecast for this spot.';
  };
  showFetching();
  byId('results').setAttribute('aria-busy', 'true');
  // The panel has to be visible before its charts are drawn, or they get no size.
  const reveal = () => {
    shownFor[tab] = question;
    showPanels();
  };
  try {
    await waitForServer(() => {
      if (!outdated()) showWaking();
    });
    if (outdated()) return;
    showFetching();
    if (tab === 'plan') await calculatePlan(settings, outdated, reveal);
    else await calculateForecast(settings, outdated, reveal);
  } catch (error) {
    if (outdated()) return;
    delete shownFor[tab];
    showPanels();
    showError(error);
  } finally {
    if (!outdated()) finishProgress();
  }
}

async function calculatePlan(
  settings: Settings,
  outdated: () => boolean,
  reveal: () => void,
): Promise<void> {
  const request = toPlanRequest(settings);
  const plan = await getPlan(request);
  if (outdated()) return;
  reveal();
  showPlan(plan, settings.batteryKwh);
  clearRoofComparison('Comparing every direction and tilt…');
  // Asked second on purpose: it reuses the weather data the plan just fetched.
  // Finished even if the other tab is opened meanwhile, because the plan stays valid.
  try {
    const comparison = await getRoofComparison(request);
    if (isCurrentPlan(request)) showRoofComparison(comparison, settings);
  } catch (error) {
    if (isCurrentPlan(request)) clearRoofComparison(messageOf(error));
  }
}

function isCurrentPlan(request: PlanRequest): boolean {
  return shownFor.plan === JSON.stringify(request);
}

async function calculateForecast(
  settings: Settings,
  outdated: () => boolean,
  reveal: () => void,
): Promise<void> {
  const weather = await getWeather(weatherRequest, settings);
  if (outdated()) return;
  const forecast = await getForecast(toPlanRequest(settings), weather);
  if (outdated()) return;
  forecastFetchedAt = Date.parse(weather.retrieved_at);
  reveal();
  showForecast(forecast);
}

function locate(found: () => void): void {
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
        latitude: Number(coords.latitude.toFixed(5)),
        longitude: Number(coords.longitude.toFixed(5)),
      });
      found();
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
  byId('retry').hidden = false;
});
byId('retry').addEventListener('click', () => location.reload());

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  // The app works without it, so a failure is not worth telling the user about.
  navigator.serviceWorker.register('/sw.js').catch(console.error);
}
