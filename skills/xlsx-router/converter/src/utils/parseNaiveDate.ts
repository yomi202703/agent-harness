const NAIVE_ISO = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3})\d*)?)?)?$/;

/**
 * Parse an ISO-8601-shaped date(-time) string that carries NO timezone
 * designator into a Date whose LOCAL components match the string.
 *
 * A spreadsheet date serial is a wall-clock value, not an instant: a `t="d"`
 * cell holding `2001-01-01` means that calendar day no matter where the file
 * is read. `Date.parse` disagrees with that: per ECMA-262 it reads a date-only
 * form as UTC while reading a date-time form as local. Feeding its result to
 * `dateToSerial`, which reads LOCAL components by contract, therefore shifted
 * the emitted serial by the reader's UTC offset -- `2001-01-01` converted to
 * 36892 in UTC but 36892.375 in JST (+09:00).
 *
 * Returns null when the string carries an explicit offset or `Z`, or does not
 * match at all, so the caller can fall back to `Date.parse` for a value that
 * really does name an instant.
 *
 * @param value The string to parse
 * @return A Date with matching local components, or null
 */
export function parseNaiveDate (value: string): Date | null {
  const m = NAIVE_ISO.exec(value.trim());
  if (!m) {
    return null;
  }
  const [ , year, month, day, hour, minute, second, ms ] = m;
  const date = new Date(
    +year,
    +month - 1,
    +day,
    hour ? +hour : 0,
    minute ? +minute : 0,
    second ? +second : 0,
    ms ? +ms.padEnd(3, '0') : 0,
  );
  // Years 0-99 are mapped into the 1900s by the Date constructor.
  if (+year < 100) {
    date.setFullYear(+year);
  }
  return isFinite(date.valueOf()) ? date : null;
}
