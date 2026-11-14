import { dateFromSerial, getFormatDateInfo, isDateFormat } from 'numfmt';

/**
 * Builtin numFmtIds 50-58 exist only in the East Asian tables of ECMA-376 Part 4;
 * every entry is a date or time format. There is no en-US meaning, so when a cell
 * carries one of these ids with no resolved format code we still treat it as a
 * date without claiming a locale's display string.
 */
export const LOCALE_DATE_NUMFMT_IDS: ReadonlySet<number> = new Set([
  50, 51, 52, 53, 54, 55, 56, 57, 58,
]);

/**
 * Builtin numFmtIds 27-36 are locale-dependent. BUILTIN_FORMATS maps them to
 * en-US accounting formats; a Japanese producer would mean a date. The file
 * gives no signal which reading is right, so these stay unconverted and the
 * artifact surfaces a warning instead.
 */
export const LOCALE_AMBIGUOUS_NUMFMT_IDS: ReadonlySet<number> = new Set([
  27, 28, 29, 30, 31, 32, 33, 34, 35, 36,
]);

/** Excel 1900-system maximum serial: 9999-12-31. */
export const EXCEL_MAX_SERIAL = 2_958_465;

export type DateIsoShape = 'date' | 'datetime' | 'time';

export type DateFormatInfo = {
  year: boolean;
  month: boolean;
  day: boolean;
  hours: boolean;
  minutes: boolean;
  seconds: boolean;
};

function pad2 (n: number): string {
  return n < 10 ? `0${n}` : String(n | 0);
}

/**
 * Classify the ISO shape from which of year/month/day/time the format shows.
 * Date tokens without time → date; time tokens without date → time; both → datetime.
 */
export function shapeFromDateInfo (info: DateFormatInfo): DateIsoShape {
  const hasDate = !!(info.year || info.month || info.day);
  const hasTime = !!(info.hours || info.minutes || info.seconds);
  if (hasDate && hasTime) {
    return 'datetime';
  }
  if (hasTime && !hasDate) {
    return 'time';
  }
  return 'date';
}

/**
 * Convert a spreadsheet serial via numfmt without constructing a JS Date.
 * Returns null when the value cannot be turned into a wall-clock ISO string
 * (keeps the raw number; never fabricates a default date).
 */
export function serialParts (
  serial: number,
  shape: DateIsoShape,
): [ number, number, number, number, number, number ] | null {
  if (typeof serial !== 'number' || !Number.isFinite(serial)) {
    return null;
  }

  // Time-of-day lives in the fractional day; serial 0.123 is a valid time even
  // though its calendar day (day 0) is not a real date.
  if (shape === 'time') {
    const parts = dateFromSerial(serial) as [ number, number, number, number, number, number ];
    const hh = parts[3];
    const mm = parts[4];
    const ss = parts[5];
    if (hh < 0 || hh > 23 || mm < 0 || mm > 59 || ss < 0 || ss > 59) {
      return null;
    }
    return parts;
  }

  // Date / datetime: reject outside Excel's calendar range and the serial-0
  // "day 0" wall that is not a real calendar day.
  if (serial < 0 || serial > EXCEL_MAX_SERIAL) {
    return null;
  }
  const parts = dateFromSerial(serial) as [ number, number, number, number, number, number ];
  const [ y, m, d ] = parts;
  if (d < 1 || d > 31 || m < 1 || m > 12) {
    return null;
  }
  if (y < 1900 || y > 9999) {
    return null;
  }
  return parts;
}

export function formatIso (
  parts: [ number, number, number, number, number, number ],
  shape: DateIsoShape,
): string {
  const [ y, m, d, hh, mm, ss ] = parts;
  const date = `${y}-${pad2(m)}-${pad2(d)}`;
  const time = `${pad2(hh)}:${pad2(mm)}:${pad2(ss)}`;
  if (shape === 'date') {
    return date;
  }
  if (shape === 'time') {
    return time;
  }
  return `${date}T${time}`;
}

/**
 * Decide whether a cell value should become an ISO string, and emit it.
 *
 * Detection prefers the resolved format code (isDateFormat / getFormatDateInfo).
 * When the code is missing but numFmtId is 50-58, treat as a date without
 * claiming a locale. Ids 27-36 are never converted here.
 */
export function isoFromSerial (
  serial: number,
  numberFormat: string | null | undefined,
  numFmtId: number | null | undefined,
): string | null {
  if (typeof serial !== 'number' || !Number.isFinite(serial)) {
    return null;
  }

  if (numFmtId != null && LOCALE_AMBIGUOUS_NUMFMT_IDS.has(numFmtId)) {
    return null;
  }

  let shape: DateIsoShape;
  if (numberFormat && isDateFormat(numberFormat)) {
    shape = shapeFromDateInfo(getFormatDateInfo(numberFormat) as DateFormatInfo);
  }
  else if (numFmtId != null && LOCALE_DATE_NUMFMT_IDS.has(numFmtId)) {
    // No format code reaches the JSF style for these ids. Prefer date-only when
    // the serial is whole; keep a time part when the value has a fraction.
    const frac = Math.abs(serial % 1);
    shape = frac > 1e-9 ? 'datetime' : 'date';
  }
  else {
    return null;
  }

  const parts = serialParts(serial, shape);
  if (!parts) {
    return null;
  }
  return formatIso(parts, shape);
}

/**
 * Count value cells whose style points at a locale-ambiguous builtin id (27-36).
 * Returns one warning string per distinct id that actually appears.
 */
export function localeAmbiguousWarnings (
  cells: Iterable<{ v?: unknown; s?: number }>,
  styleNumFmtIds: ReadonlyMap<number, number>,
): string[] {
  const counts = new Map<number, number>();
  for (const cell of cells) {
    if (cell.v == null || cell.s == null) {
      continue;
    }
    const id = styleNumFmtIds.get(cell.s);
    if (id == null || !LOCALE_AMBIGUOUS_NUMFMT_IDS.has(id)) {
      continue;
    }
    counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  return [ ...counts.entries() ]
    .sort((a, b) => a[0] - b[0])
    .map(([ id, n ]) => (
      `locale-dependent builtin numFmtId ${id} used by ${n} value cell(s); ` +
      'kept as a number (en-US accounting mapping; may be a date in East Asian locales)'
    ));
}
