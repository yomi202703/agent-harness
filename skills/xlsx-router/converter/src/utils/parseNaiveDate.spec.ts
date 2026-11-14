import { describe, it, expect } from 'vitest';
import { parseNaiveDate } from './parseNaiveDate.js';
import { dateToSerial } from './dateToSerial.js';

describe('parseNaiveDate', () => {
  describe('date-only forms', () => {
    it('reads the calendar day into local components', () => {
      const d = parseNaiveDate('2001-01-01')!;
      expect(d.getFullYear()).toBe(2001);
      expect(d.getMonth()).toBe(0);
      expect(d.getDate()).toBe(1);
      expect(d.getHours()).toBe(0);
    });

    it('produces a zone-independent serial through dateToSerial', () => {
      // The regression this exists for: Date.parse('2001-01-01') is UTC
      // midnight, whose LOCAL components in a positive-offset zone are the
      // same day at +offset hours, so the serial gained a fraction.
      expect(dateToSerial(parseNaiveDate('2001-01-01')!)).toBe(36892);
    });
  });

  describe('date-time forms', () => {
    it('accepts both the T and the space separator', () => {
      expect(parseNaiveDate('2001-01-01T12:00:00')!.getHours()).toBe(12);
      expect(parseNaiveDate('2001-01-01 12:00:00')!.getHours()).toBe(12);
    });

    it('carries the time into the serial fraction', () => {
      expect(dateToSerial(parseNaiveDate('2001-01-01T12:00:00')!)).toBe(36892.5);
      expect(dateToSerial(parseNaiveDate('2001-01-01T06:00:00')!)).toBe(36892.25);
    });

    it('accepts optional seconds and milliseconds', () => {
      expect(parseNaiveDate('2001-01-01T12:30')!.getMinutes()).toBe(30);
      expect(parseNaiveDate('2001-01-01T12:30:45')!.getSeconds()).toBe(45);
      expect(parseNaiveDate('2001-01-01T12:30:45.5')!.getMilliseconds()).toBe(500);
      expect(parseNaiveDate('2001-01-01T12:30:45.25')!.getMilliseconds()).toBe(250);
      expect(parseNaiveDate('2001-01-01T12:30:45.125')!.getMilliseconds()).toBe(125);
    });
  });

  describe('values it declines', () => {
    it('returns null when the string names an instant', () => {
      expect(parseNaiveDate('2001-01-01T12:00:00Z')).toBe(null);
      expect(parseNaiveDate('2001-01-01T12:00:00+09:00')).toBe(null);
      expect(parseNaiveDate('2001-01-01T12:00:00-05:00')).toBe(null);
    });

    it('returns null for anything that is not an ISO date', () => {
      expect(parseNaiveDate('')).toBe(null);
      expect(parseNaiveDate('not a date')).toBe(null);
      expect(parseNaiveDate('12:00:00')).toBe(null);
      expect(parseNaiveDate('2001/01/01')).toBe(null);
    });
  });

  describe('edge cases', () => {
    it('keeps two-digit years out of the 1900s remap', () => {
      expect(parseNaiveDate('0099-01-01')!.getFullYear()).toBe(99);
    });

    it('tolerates surrounding whitespace', () => {
      expect(parseNaiveDate('  2001-01-01  ')!.getDate()).toBe(1);
    });
  });
});
