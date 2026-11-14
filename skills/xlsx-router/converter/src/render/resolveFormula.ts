import type { Cell, Worksheet } from '@jsfkit/types';

function resolveFField (
  f: string | number,
  formulas: readonly string[] | null | undefined,
): string {
  if (typeof f === 'string') {
    // cellFormulas mode already stores A1 text on the cell.
    return f === '' ? 'unresolved formula (empty string)' : f;
  }
  if (typeof f !== 'number' || !Number.isFinite(f)) {
    return `unresolved formula (bad index ${String(f)})`;
  }
  const text = formulas?.[f];
  if (text == null || text === '') {
    return `unresolved formula (index ${f})`;
  }
  return text;
}

/** Cell in `range` that owns the formula text (has `f`). */
function findFormulaAnchor (sheet: Worksheet, range: string): Cell | undefined {
  const cells = sheet.cells ?? {};
  for (const cell of Object.values(cells)) {
    if (cell.F === range && cell.f !== undefined) {
      return cell;
    }
  }
  return undefined;
}

/**
 * Resolve a JSF cell's formula to text a reader can use without `wb.formulas`.
 *
 * In the default conversion, `cell.f` is an index into the workbook formula
 * list (R1C1). Array-formula dependents carry only `F` (the range) and take
 * their text from the anchor cell that has both `F` and `f`.
 *
 * Returns `null` when the cell has no formula association. When it does, always
 * returns a string: the formula text, or an explicit unresolved marker. Never
 * returns a bare index or an empty string.
 */
export function resolveCellFormula (
  cell: Cell | undefined,
  sheet: Worksheet,
  formulas: readonly string[] | null | undefined,
): string | null {
  if (!cell) {
    return null;
  }

  if (cell.f !== undefined) {
    return resolveFField(cell.f, formulas);
  }

  // Array / shared range: dependents keep F but not f; take the anchor's text.
  if (cell.F != null && cell.F !== '') {
    const anchor = findFormulaAnchor(sheet, cell.F);
    if (anchor?.f !== undefined) {
      return resolveFField(anchor.f, formulas);
    }
    return `unresolved formula (range ${cell.F})`;
  }

  return null;
}
