import type { TextBody } from '@jsfkit/types';

/**
 * A shape's text body flattened to the plain string the sidecar declares.
 *
 * `readTextBody` returns the structure `{ p: [{ text }], …bodyPr }`, but
 * `SidecarItem.text` is a string and every consumer — the HTML shape
 * annotation, the JSONL shape record — interpolates it into text. Handing
 * those the object renders `[object Object]`, which is what every text-bearing
 * shape carried until this was flattened here, at the one boundary both
 * renderers read from.
 *
 * Paragraph breaks are kept as `\n`: a callout's second line is content, and
 * joining on a space would silently glue two sentences together. A line break
 * inside a paragraph stays as the workbook wrote it, CR or CRLF included: the
 * verbatim text is never rewritten.
 */
export function shapeText (body: TextBody | undefined): string | undefined {
  if (!body?.p?.length) {
    return undefined;
  }
  const joined = body.p
    .map(p => p.text ?? '')
    .join('\n');
  return joined ? joined : undefined;
}
