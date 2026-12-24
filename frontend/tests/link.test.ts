import { describe, expect, it } from 'vitest';
import defaults from '../e2e/defaults.json';
import { fromLinkPart, linkPartOf, toLinkPart } from '../src/link';
import { settingsFromDefaults, toPlanRequest, type Settings } from '../src/settings';

const STANDARD = settingsFromDefaults(defaults);
const reopened = (settings: Settings) => fromLinkPart(toLinkPart(settings), STANDARD);

describe('link to a system', () => {
  it('asks the same question after opening it', () => {
    for (const changes of [
      { tilt: 12.5, longitude: -3.7 },
      { sizeMode: 'area', panelArea: 38.6 },
      { twoSides: true, secondAzimuth: 270, secondTilt: 0, secondKwp: 2 },
      { twoSides: true, sizeMode: 'area', panelArea: 20, secondPanelArea: 10 },
    ] as Partial<Settings>[]) {
      const settings = { ...STANDARD, ...changes };
      expect(toPlanRequest(reopened(settings)!)).toEqual(toPlanRequest(settings));
    }
  });

  it('leaves out what does not count', () => {
    const part = toLinkPart({ ...STANDARD, kwp: 6 });

    expect(part).toContain('kwp=6');
    expect(part).not.toMatch(/second|panelArea/);
  });

  it('does not carry over an unfinished field that does not count', () => {
    expect(reopened({ ...STANDARD, panelArea: NaN, secondTilt: NaN })).toEqual(STANDARD);
  });

  it('refuses a damaged link', () => {
    const good = toLinkPart(STANDARD);
    for (const bad of [
      '',
      'nonsense',
      good.slice(0, 20),
      good.replace('tilt=30', 'tilt='),
      good.replace('tilt=30', 'tilt=steep'),
      good.replace('twoSides=false', 'twoSides=maybe'),
      good.replace('sizeMode=kwp', 'sizeMode=huge'),
    ]) {
      expect(fromLinkPart(bad, STANDARD), bad).toBeNull();
    }
  });

  it('ignores names it does not know', () => {
    const part = `${toLinkPart(STANDARD)}&constructor=1&utm_source=chat`;
    expect(fromLinkPart(part, STANDARD)).toEqual(STANDARD);
  });

  it('finds the system in an address', () => {
    expect(linkPartOf('#forecast?tilt=30')).toBe('tilt=30');
    expect(linkPartOf('#forecast')).toBeNull();
    expect(linkPartOf('')).toBeNull();
  });
});
