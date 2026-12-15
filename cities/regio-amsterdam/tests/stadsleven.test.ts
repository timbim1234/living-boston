import { describe, expect, it } from 'vitest';
import { openToday } from '../../_nl/adapters/culture/plekken.ts';
import { wktMiddle } from '../../_nl/adapters/_gemeenten.ts';
import { hours } from '../../_nl/adapters/civic/maps-amsterdam.ts';

// het stadsleven uit cities/_nl: markten op hun dag, en een plek voor een bekendmaking
describe('stadsleven', () => {
  it('reads the plain forms of opening_hours', () => {
    expect(openToday('Mo-Sa 09:00-17:00', 2)).toEqual(['09:00', '17:00']);
    expect(openToday('Mo-Sa 09:00-17:00', 6)).toBeUndefined();
    expect(openToday('Mo-We, Fr 09:00-18:00; Th 09:00-20:00; Sa 09:00-17:00', 3)).toEqual(['09:00', '20:00']);
    expect(openToday('Mo-We, Fr 09:00-18:00; Th 09:00-20:00; Sa 09:00-17:00', 4)).toEqual(['09:00', '18:00']);
    expect(openToday('We,Fr,Sa 09:00-17:00', 1)).toBeUndefined();
    expect(openToday('Mo-Fr 10:00-18:30; Sa 09:00-18:30; Su off', 6)).toBeUndefined();
  });
  it('skips rules it cannot place on a day', () => {
    expect(openToday('Su[3] 12:00-18:00', 6)).toBeUndefined();
    expect(openToday('Mar-Dec Mo 09:00-15:00', 0)).toBeUndefined();
    expect(openToday('', 0)).toBeUndefined();
  });
  it('reads the market hours of the Amsterdam register', () => {
    expect(hours('9.00-18.00 uur')).toEqual(['09:00', '18:00']);
    expect(hours('12.00-18.00 uur')).toEqual(['12:00', '18:00']);
    expect(hours('08:30 - 17:00')).toEqual(['08:30', '17:00']);
    expect(hours('')).toBeUndefined();
  });
  it('puts a pin in the middle of a WKT shape', () => {
    expect(wktMiddle('POINT(4.9 52.37)')).toEqual({ lat: 52.37, lon: 4.9 });
    const p = wktMiddle('POLYGON((6.0 52.5,6.2 52.5,6.2 52.6,6.0 52.6))')!;
    expect(p.lat).toBeCloseTo(52.55); expect(p.lon).toBeCloseTo(6.1);
    expect(wktMiddle('EMPTY')).toBeUndefined();
  });
});
