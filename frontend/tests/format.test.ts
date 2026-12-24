import { describe, expect, it } from 'vitest';
import {
  assumptionValue,
  batteryText,
  directionName,
  euros,
  paybackText,
  roofsText,
  roundSensibly,
} from '../src/format';

describe('roundSensibly', () => {
  it('drops digits the model cannot back up', () => {
    expect(roundSensibly(7768.8)).toBe(7750);
    expect(roundSensibly(15537)).toBe(15500);
    expect(roundSensibly(152)).toBe(150);
    expect(roundSensibly(0)).toBe(0);
  });
});

describe('directionName', () => {
  it('names the nearest of eight compass points', () => {
    expect(directionName(180)).toBe('south');
    expect(directionName(200)).toBe('south');
    expect(directionName(203)).toBe('south-west');
    expect(directionName(350)).toBe('north');
    expect(directionName(360)).toBe('north');
  });
});

describe('roofsText', () => {
  it('describes one or two sides', () => {
    const east = { tilt: 30, azimuth: 90 };
    expect(roofsText([east])).toBe('facing east, tilted 30°');
    expect(roofsText([east, { tilt: 30, azimuth: 270 }])).toBe('facing east and west, tilted 30°');
    expect(roofsText([east, { tilt: 20, azimuth: 270 }])).toBe(
      'facing east, tilted 30°, and facing west, tilted 20°',
    );
    expect(roofsText([east, { tilt: 30, azimuth: 95 }])).toBe('facing east, tilted 30°');
  });
});

describe('paybackText', () => {
  it('rounds to half years', () => {
    expect(paybackText(7.4)).toBe('about 7½ years');
    expect(paybackText(6.9)).toBe('about 7 years');
    expect(paybackText(1.1)).toBe('about 1 year');
    expect(paybackText(0.2)).toBe('less than a year');
  });
});

describe('batteryText', () => {
  const without = { used_share: 0.2, covered_share: 0.38 };
  const battery = {
    capacity_kwh: 5,
    used_share: 0.39,
    covered_share: 0.76,
    cost: 2500,
    extra_savings: 214,
    payback_years: 11.7,
  };

  it('compares the payback with how long a battery lasts', () => {
    expect(batteryText(battery, without, 15)).toBe(
      'With a 5 kWh battery you would use 39% of your solar energy yourself instead of 20%. It costs about €2,500 and saves about €215 more a year, so it pays for itself in about 11½ years, and should last about 15.',
    );
    expect(batteryText({ ...battery, payback_years: 18 }, without, 15)).toContain(
      'longer than the 15 years it should last',
    );
  });

  it('says when a battery never pays', () => {
    const useless = { ...battery, extra_savings: -20, payback_years: null };
    expect(batteryText(useless, without, 15)).toContain('never pays for itself');
  });
});

it('writes a loss with a minus sign before the currency', () => {
  expect(euros(-20)).toBe('−€20');
});

describe('assumptionValue', () => {
  it('shows fractions as percentages', () => {
    expect(assumptionValue({ value: 0.14, unit: 'fraction' })).toBe('14%');
    expect(assumptionValue({ value: -0.004, unit: '1/°C' })).toBe('-0.4% per °C');
    expect(assumptionValue({ value: 1.526, unit: 'ratio' })).toBe('1.526');
    expect(assumptionValue({ value: 0.2, unit: 'kWp/m²' })).toBe('0.2 kWp/m²');
  });
});
