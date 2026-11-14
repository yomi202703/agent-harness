import { describe, it, expect } from 'vitest';
import { spawnSync } from 'node:child_process';
import { resolve } from 'node:path';
import {
  EXCEL_MAX_SERIAL,
  formatIso,
  isoFromSerial,
  localeAmbiguousWarnings,
  serialParts,
  shapeFromDateInfo,
} from './dateIso.ts';

describe('dateIso shapes', () => {
  it('emits date only when the format shows a date and no time', () => {
    expect(isoFromSerial(32100, 'm/d/yy', null)).toBe('1987-11-19');
    expect(isoFromSerial(32100, 'yyyy\\-mm\\-dd;@', null)).toBe('1987-11-19');
  });

  it('emits date and time when the format shows both', () => {
    expect(isoFromSerial(32100.5, 'yyyy-mm-dd hh:mm:ss', null))
      .toBe('1987-11-19T12:00:00');
  });

  it('emits time only when the format shows no date part', () => {
    expect(isoFromSerial(0.123, 'h:mm:ss', null)).toBe('02:57:07');
    expect(isoFromSerial(0.5, '[$-F400]h:mm:ss\\ AM/PM', null)).toBe('12:00:00');
  });

  it('classifies format date info into the three shapes', () => {
    expect(shapeFromDateInfo({
      year: true,
      month: true,
      day: true,
      hours: false,
      minutes: false,
      seconds: false,
    })).toBe('date');
    expect(shapeFromDateInfo({
      year: true,
      month: true,
      day: true,
      hours: true,
      minutes: true,
      seconds: true,
    })).toBe('datetime');
    expect(shapeFromDateInfo({
      year: false,
      month: false,
      day: false,
      hours: true,
      minutes: true,
      seconds: true,
    })).toBe('time');
  });
});

describe('dateIso edges', () => {
  it('keeps serial 0 as unconverted (day 0 is not a calendar day)', () => {
    expect(isoFromSerial(0, 'm/d/yy', null)).toBeNull();
    expect(serialParts(0, 'date')).toBeNull();
  });

  it('emits the 1900 leap-year artefact for serial 60', () => {
    // Excel displays 1900-02-29; dateFromSerial returns that wall date.
    expect(isoFromSerial(60, 'm/d/yy', null)).toBe('1900-02-29');
  });

  it('keeps a negative serial as unconverted', () => {
    expect(isoFromSerial(-1, 'm/d/yy', null)).toBeNull();
    expect(serialParts(-1, 'date')).toBeNull();
  });

  it('keeps a serial past the Excel maximum as unconverted', () => {
    expect(isoFromSerial(EXCEL_MAX_SERIAL + 1, 'm/d/yy', null)).toBeNull();
    expect(isoFromSerial(100_000_000, 'm/d/yy', null)).toBeNull();
    expect(serialParts(EXCEL_MAX_SERIAL + 1, 'date')).toBeNull();
  });

  it('does not fill a failed conversion with a default date', () => {
    // Non-date format stays null rather than inventing an ISO string.
    expect(isoFromSerial(32100, '0.00', null)).toBeNull();
    expect(isoFromSerial(32100, 'General', null)).toBeNull();
    expect(isoFromSerial(32100, undefined, null)).toBeNull();
  });

  it('treats locale-only builtins 50-58 as dates without a format code', () => {
    expect(isoFromSerial(32100, undefined, 56)).toBe('1987-11-19');
    expect(isoFromSerial(32100.5, null, 56)).toBe('1987-11-19T12:00:00');
  });

  it('does not convert locale-ambiguous builtins 27-36', () => {
    expect(isoFromSerial(32100, '#,##0_);(#,##0)', 27)).toBeNull();
    expect(isoFromSerial(32100, undefined, 27)).toBeNull();
  });

  it('warns once per ambiguous id with the cell count', () => {
    const map = new Map<number, number>([ [ 1, 27 ], [ 2, 27 ], [ 3, 30 ] ]);
    const warnings = localeAmbiguousWarnings(
      [
        { v: 1, s: 1 },
        { v: 2, s: 1 },
        { v: 3, s: 2 },
        { v: 4, s: 3 },
        { v: null, s: 1 },
      ],
      map,
    );
    expect(warnings).toHaveLength(2);
    expect(warnings[0]).toMatch(/numFmtId 27/);
    expect(warnings[0]).toMatch(/3 value cell/);
    expect(warnings[1]).toMatch(/numFmtId 30/);
    expect(warnings[1]).toMatch(/1 value cell/);
  });
});

describe('dateIso timezone independence', () => {
  it('emits identical ISO under UTC, Asia/Tokyo, and Pacific/Kiritimati', () => {
    // The conversion path must not construct a JS Date; a TZ-dependent path
    // would shift wall-clock components across these zones.
    const script = `
      import { isoFromSerial } from ${JSON.stringify(resolve('src/render/dateIso.ts'))};
      const a = isoFromSerial(32100, 'm/d/yy', null);
      const b = isoFromSerial(32100.5, 'yyyy-mm-dd hh:mm:ss', null);
      const c = isoFromSerial(0.123, 'h:mm:ss', null);
      const d = isoFromSerial(60, 'm/d/yy', null);
      process.stdout.write(JSON.stringify({ a, b, c, d }));
    `;
    const zones = [ 'UTC', 'Asia/Tokyo', 'Pacific/Kiritimati' ] as const;
    const results = zones.map(tz => {
      const r = spawnSync(
        process.execPath,
        [ '--experimental-transform-types', '--input-type=module', '-e', script ],
        {
          cwd: resolve('.'),
          env: { ...process.env, TZ: tz },
          encoding: 'utf8',
        },
      );
      expect(r.status, `TZ=${tz} stderr=${r.stderr}`).toBe(0);
      return JSON.parse(r.stdout) as { a: string; b: string; c: string; d: string };
    });
    expect(results[0]).toEqual({
      a: '1987-11-19',
      b: '1987-11-19T12:00:00',
      c: '02:57:07',
      d: '1900-02-29',
    });
    expect(results[1]).toEqual(results[0]);
    expect(results[2]).toEqual(results[0]);
  });
});

describe('formatIso', () => {
  it('pads components to two digits', () => {
    expect(formatIso([ 1987, 1, 2, 3, 4, 5 ], 'datetime')).toBe('1987-01-02T03:04:05');
    expect(formatIso([ 1987, 11, 19, 0, 0, 0 ], 'date')).toBe('1987-11-19');
    expect(formatIso([ 1900, 1, 0, 2, 57, 7 ], 'time')).toBe('02:57:07');
  });
});
