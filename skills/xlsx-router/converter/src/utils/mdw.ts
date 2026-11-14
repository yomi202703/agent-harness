/**
 * Maximum Digit Width (MDW) for a workbook's Normal font.
 *
 * Excel records every column width in character units of the workbook Normal font's MDW — the pixel
 * advance of its widest digit, rounded. Converting those widths to pixels therefore needs the Normal
 * font's true MDW, not a fixed constant. `MDW = round(digitAdvance / unitsPerEm * pointSize)`, with
 * `pointSize` used directly as the em size (no 96/72 DPI factor) — the coordinate convention in which
 * Aptos Narrow 12 yields MDW 6.
 *
 * Metrics below are the digit advance / unitsPerEm read from the font files Excel for Mac renders
 * with — its bundled DFonts, except Georgia, which is not Office-bundled and comes from the macOS
 * system copy. Regenerate with `scripts/extract-digit-metrics.py`. Unknown fonts fall back to
 * {@link DEFAULT_MDW}; supply a resolver to cover arbitrary fonts.
 */

/** Resolve an MDW for an arbitrary font. Returning null/undefined defers to the built-in table. */
export type MdwResolver = (fontFamily: string, fontSizePt: number) => number | null | undefined;

type DigitMetric = {
  advance: number;
  upm: number;
};

const DIGIT_METRICS: Record<string, DigitMetric> = {
  aptosnarrow: { advance: 1038, upm: 2048 },
  aptos: { advance: 1094, upm: 2048 },
  calibri: { advance: 1038, upm: 2048 },
  calibrilight: { advance: 1038, upm: 2048 },
  arial: { advance: 1139, upm: 2048 },
  timesnewroman: { advance: 1024, upm: 2048 },
  verdana: { advance: 1302, upm: 2048 },
  georgia: { advance: 1257, upm: 2048 },
  tahoma: { advance: 1118, upm: 2048 },
  // The Japanese families Excel for Mac ships, measured from its TrueType
  // collections; see _dev/measure/digit-metrics-cjk.json and
  // scripts/extract-digit-metrics.py. A Japanese workbook names its Normal
  // font with the family string the font file itself carries, which is why
  // these keys are Japanese.
  msゴシック: { advance: 128, upm: 256 },
  msuigothic: { advance: 128, upm: 256 },
  mspゴシック: { advance: 128, upm: 256 },
  メイリオ: { advance: 1272, upm: 2048 },
  meiryoui: { advance: 1272, upm: 2048 },
  游ゴシック: { advance: 1139, upm: 2048 },
  yugothicui: { advance: 1104, upm: 2048 },
  // The same families under their Latin names: a workbook may carry either.
  msgothic: { advance: 128, upm: 256 },
  mspgothic: { advance: 128, upm: 256 },
  meiryo: { advance: 1272, upm: 2048 },
  yugothic: { advance: 1139, upm: 2048 },
};

/**
 * Normalise a font family into a lookup key.
 *
 * Real workbooks name one family several ways: the full-width ＭＳ Ｐゴシック,
 * the half-width and space-separated MS P ゴシック, and the Latin MS PGothic all
 * occur. NFKC folds the width difference and dropping whitespace folds the
 * spacing, so the first two land on one key; the Latin name is a separate key
 * carrying the same metric.
 */
function metricKey (fontFamily: string): string {
  return fontFamily.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
}

/** Fallback MDW (Aptos Narrow / Calibri 11–12), used when the Normal font is unknown. */
export const DEFAULT_MDW = 6;

/**
 * MDW for a known font at a given point size, or `undefined` if the font has no metrics and no
 * resolver supplies one.
 */
export function maxDigitWidth (fontFamily: string, fontSizePt: number, resolve?: MdwResolver): number | undefined {
  const override = resolve?.(fontFamily, fontSizePt);
  if (override != null) {
    return override;
  }
  const metric = DIGIT_METRICS[metricKey(fontFamily)];
  if (metric === undefined) {
    return undefined;
  }
  return Math.round((metric.advance / metric.upm) * fontSizePt);
}

/**
 * MDW for the Normal font, falling back to {@link DEFAULT_MDW} (with a warning) when the font is
 * unknown and no resolver covers it.
 */
export function resolveColumnMdw (
  fontFamily: string,
  fontSizePt: number,
  options: { resolveMdw?: MdwResolver; warn?: (message: string) => void } = {},
): number {
  const mdw = maxDigitWidth(fontFamily, fontSizePt, options.resolveMdw);
  if (mdw === undefined) {
    options.warn?.(
      `No digit-width metrics for Normal font "${fontFamily}" at ${fontSizePt}pt; column widths fall ` +
      `back to MDW=${DEFAULT_MDW} and may be mis-scaled. Supply options.resolveMdw to handle this font.`,
    );
    return DEFAULT_MDW;
  }
  return mdw;
}
