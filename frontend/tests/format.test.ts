import { describe, expect, it } from 'vitest';
import { assumptionValue, directionName, paybackText, roundSensibly } from '../src/format';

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

describe('paybackText', () => {
  it('rounds to half years', () => {
    expect(paybackText(7.4)).toBe('about 7½ years');
    expect(paybackText(6.9)).toBe('about 7 years');
    expect(paybackText(1.1)).toBe('about 1 year');
    expect(paybackText(0.2)).toBe('less than a year');
  });
});

describe('assumptionValue', () => {
  it('shows fractions as percentages', () => {
    expect(assumptionValue({ value: 0.14, unit: 'fraction' })).toBe('14%');
    expect(assumptionValue({ value: -0.004, unit: '1/°C' })).toBe('-0.4% per °C');
    expect(assumptionValue({ value: 1.526, unit: 'ratio' })).toBe('1.526');
    expect(assumptionValue({ value: 0.2, unit: 'kWp/m²' })).toBe('0.2 kWp/m²');
  });
});
