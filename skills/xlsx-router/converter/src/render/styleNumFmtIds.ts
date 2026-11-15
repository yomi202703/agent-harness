import { parseXML } from '@borgar/simple-xml';
import type { ZipArchive } from '@borgar/zip';
import { numAttr } from '../utils/attr.ts';

/**
 * Read style-index → numFmtId from xl/styles.xml cellXfs.
 *
 * The JSF style list only carries the resolved format code, not the raw id.
 * Locale-dependent builtins 50-58 have no en-US code in BUILTIN_FORMATS, so
 * detection of those cells needs the id. Kept out of convertBinary so the
 * 99 fixture expectations stay unchanged.
 */
export async function readStyleNumFmtIds (
  zip: ZipArchive,
): Promise<Map<number, number>> {
  const map = new Map<number, number>();
  const text = await zip.readText('xl/styles.xml');
  if (!text) {
    return map;
  }
  const dom = parseXML(text);
  const xfs = dom.querySelectorAll('cellXfs > xf');
  xfs.forEach((xf, i) => {
    const id = numAttr(xf, 'numFmtId');
    if (id != null) {
      map.set(i, id);
    }
  });
  return map;
}
