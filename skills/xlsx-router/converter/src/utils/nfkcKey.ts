/**
 * Return the NFKC form of `text` only when it differs from the verbatim input.
 *
 * Japanese business sheets keep full-width digits and half-width katakana as
 * written. Searching the artifact for ASCII `2026` or full-width `カタカナ` then
 * misses those cells. A side key makes them findable without rewriting what the
 * workbook said; emit nothing when NFKC is a no-op so the common case is free.
 */
export function nfkcKey (text: string): string | undefined {
  const n = text.normalize('NFKC');
  return n === text ? undefined : n;
}
