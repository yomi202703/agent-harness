import type { Element } from '@borgar/simple-xml';

/** SpreadsheetML phonetic-run element: furigana kept beside the base text. */
const PHONETIC_TAG = 'rPh';

function isPhonetic (node: Element, scope: Element): boolean {
  let el = node.parentNode;
  while (el && el !== scope) {
    if (el.tagName === PHONETIC_TAG) {
      return true;
    }
    el = el.parentNode;
  }
  return false;
}

/**
 * Join the text of every `<t>` run inside a string container (`<si>` in the
 * shared string table, or a cell's `<is>`), skipping runs that belong to a
 * phonetic block.
 *
 * Japanese workbooks store furigana as `<rPh>` siblings of the base text:
 *
 *     <si><t>山田太郎</t><rPh sb="0" eb="2"><t>ヤマダ</t></rPh>…</si>
 *
 * Collecting every descendant `<t>` therefore concatenates the reading onto
 * the value and yields `山田太郎ヤマダタロウ`. Excel does not show that, and
 * neither do other readers; the phonetic runs are metadata about the base
 * text, not part of it. Workbooks authored outside CJK locales carry no
 * `<rPh>` at all, which is why the naive join survived this long.
 *
 * @param scope The string container to read runs from
 * @return The concatenated base text
 */
export function runsText (scope: Element): string {
  return scope
    .querySelectorAll('t')
    .filter(t => !isPhonetic(t, scope))
    .map(t => t.textContent)
    .join('');
}
