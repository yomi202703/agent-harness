import { parseXML } from '@borgar/simple-xml';
import type { ZipArchive } from '@borgar/zip';
import { attr } from '../utils/attr.ts';
import { pathDirname, pathJoin } from '../utils/path.ts';

/**
 * cfRule types the renderer evaluates into `data-cf` / JSONL `cf`.
 * The feature ledger imports this set so represented status cannot drift from
 * what the artifact actually writes.
 */
export const EVALUATED_CF_RULE_TYPES: ReadonlySet<string> = new Set([
  'cellIs',
  'duplicateValues',
]);

/** One SpreadsheetML cfRule, scoped by its parent conditionalFormatting@sqref. */
export type ConditionalFormatRule = {
  type: string;
  operator?: string;
  formulas?: string[];
  /** Space-separated A1 ranges from the parent `sqref`. */
  sqref: string;
  dxfId?: number;
  priority?: number;
  /**
   * Human-readable meaning shown in `data-cf` / JSONL `cf`.
   * When the dxf has a solid rgb fill this is `fill=#RRGGBB` (the colour the
   * reader sees on screen). When the dxf is missing or has no resolvable fill,
   * this is `matched` so a hit is still marked without inventing a colour.
   */
  meaning?: string;
};

/**
 * Match a cfRule element. Self-closing forms must be tried before the open form,
 * otherwise `([^>]*)` swallows the trailing `/` of `/>` and the next rule is
 * absorbed into the body.
 */
const CF_RULE_RE = /<cfRule\b([^>]*?)\s*\/>|<cfRule\b([^>]*)>([\s\S]*?)<\/cfRule>/gi;

const CF_BLOCK_RE =
  /<conditionalFormatting\b([^>]*)>([\s\S]*?)<\/conditionalFormatting>/gi;

function attrFrom (openAttrs: string, name: string): string | undefined {
  const re = new RegExp(`\\b${name}\\s*=\\s*"([^"]*)"`, 'i');
  const m = openAttrs.match(re);
  return m?.[1];
}

function formulasOf (body: string | undefined): string[] {
  if (!body) {
    return [];
  }
  return [ ...body.matchAll(/<formula\b[^>]*>([\s\S]*?)<\/formula>/gi) ].map(m => m[1]);
}

/**
 * Parse cfRule elements from one conditionalFormatting block body.
 * Shared shape with the feature ledger so type/formula extraction cannot diverge.
 */
export function parseCfRulesInBlock (
  blockBody: string,
): { type: string; operator?: string; formulas: string[]; dxfId?: number; priority?: number }[] {
  const out: {
    type: string;
    operator?: string;
    formulas: string[];
    dxfId?: number;
    priority?: number;
  }[] = [];
  CF_RULE_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = CF_RULE_RE.exec(blockBody)) !== null) {
    const openAttrs = m[1] ?? m[2] ?? '';
    const body = m[1] != null ? undefined : m[3];
    const type = attrFrom(openAttrs, 'type') ?? '(missing)';
    const operator = attrFrom(openAttrs, 'operator');
    const formulas = formulasOf(body);
    const dxfRaw = attrFrom(openAttrs, 'dxfId');
    const priRaw = attrFrom(openAttrs, 'priority');
    const rule: {
      type: string;
      operator?: string;
      formulas: string[];
      dxfId?: number;
      priority?: number;
    } = { type, formulas };
    if (operator != null) {
      rule.operator = operator;
    }
    if (dxfRaw != null && dxfRaw !== '' && !Number.isNaN(Number(dxfRaw))) {
      rule.dxfId = Number(dxfRaw);
    }
    if (priRaw != null && priRaw !== '' && !Number.isNaN(Number(priRaw))) {
      rule.priority = Number(priRaw);
    }
    out.push(rule);
  }
  return out;
}

/**
 * Walk every conditionalFormatting block in a worksheet XML string.
 */
export function parseConditionalFormattingBlocks (
  sheetXml: string,
): { sqref: string; rules: ReturnType<typeof parseCfRulesInBlock> }[] {
  const blocks: { sqref: string; rules: ReturnType<typeof parseCfRulesInBlock> }[] = [];
  CF_BLOCK_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = CF_BLOCK_RE.exec(sheetXml)) !== null) {
    const openAttrs = m[1] ?? '';
    const body = m[2] ?? '';
    const sqref = attrFrom(openAttrs, 'sqref') ?? '';
    blocks.push({ sqref, rules: parseCfRulesInBlock(body) });
  }
  return blocks;
}

/**
 * rgb attribute is ARGB or RGB; the agent-facing label is #RRGGBB only.
 * Theme / indexed fills are left unresolved so we never invent a colour.
 */
function rgbToLabel (rgb: string | undefined): string | undefined {
  if (!rgb) {
    return undefined;
  }
  const hex = rgb.length === 8 ? rgb.slice(2) : rgb;
  if (!/^[0-9A-Fa-f]{6}$/.test(hex)) {
    return undefined;
  }
  return `#${hex.toUpperCase()}`;
}

/**
 * dxf index → fill label. Only solid rgb fills; anything else is absent so the
 * caller can fall back to `matched` without inventing a colour.
 */
export async function readDxfFillMeanings (
  zip: ZipArchive,
): Promise<Map<number, string>> {
  const map = new Map<number, string>();
  const text = await zip.readText('xl/styles.xml');
  if (!text) {
    return map;
  }
  // Regex over dxf blocks keeps this independent of convertBinary's style reader.
  const dxfRe = /<dxf\b[^>]*>([\s\S]*?)<\/dxf>/gi;
  let i = 0;
  let m: RegExpExecArray | null;
  while ((m = dxfRe.exec(text)) !== null) {
    const body = m[1] ?? '';
    // Prefer fgColor (pattern fill foreground); that is what solid CF fills use.
    const fg = /<fgColor\b([^>]*)\/?>/i.exec(body);
    const attrs = fg?.[1] ?? '';
    const rgb = attrFrom(attrs, 'rgb');
    const label = rgbToLabel(rgb);
    if (label) {
      map.set(i, `fill=${label}`);
    }
    i++;
  }
  return map;
}

function sheetNameToPath (zip: ZipArchive): Promise<Map<string, string>> {
  return (async () => {
    const map = new Map<string, string>();
    const wbText = await zip.readText('xl/workbook.xml');
    const relsText = await zip.readText('xl/_rels/workbook.xml.rels');
    if (!wbText || !relsText) {
      return map;
    }
    const wb = parseXML(wbText);
    const rels = parseXML(relsText);
    const byId = new Map<string, string>();
    const base = pathDirname('xl/workbook.xml');
    for (const d of rels.root?.children ?? []) {
      if (d.tagName !== 'Relationship') {
        continue;
      }
      const id = attr(d, 'Id');
      let target = attr(d, 'Target') || '';
      if (!id || !target) {
        continue;
      }
      target = target.startsWith('/')
        ? target.slice(1)
        : pathJoin(base, target);
      byId.set(id, target);
    }
    for (const d of wb.querySelectorAll('sheets > sheet')) {
      const name = attr(d, 'name');
      const rId = attr(d, 'r:id');
      if (!name || !rId) {
        continue;
      }
      const path = byId.get(rId);
      if (path) {
        map.set(name, path);
      }
    }
    return map;
  })();
}

/**
 * Read conditional formatting rules per sheet name from the package.
 *
 * Kept out of convertBinary so the 99 fixture expectations stay unchanged.
 * Resolves dxf fill colour into `meaning` when styles.xml carries a solid rgb fill.
 */
export async function readConditionalFormatting (
  zip: ZipArchive,
): Promise<Map<string, ConditionalFormatRule[]>> {
  const out = new Map<string, ConditionalFormatRule[]>();
  const dxfMeanings = await readDxfFillMeanings(zip);
  const nameToPath = await sheetNameToPath(zip);

  for (const [ name, path ] of nameToPath) {
    const text = (await zip.readText(path)) ?? '';
    const rules: ConditionalFormatRule[] = [];
    for (const block of parseConditionalFormattingBlocks(text)) {
      for (const raw of block.rules) {
        const rule: ConditionalFormatRule = {
          type: raw.type,
          sqref: block.sqref,
          formulas: raw.formulas,
        };
        if (raw.operator != null) {
          rule.operator = raw.operator;
        }
        if (raw.dxfId != null) {
          rule.dxfId = raw.dxfId;
        }
        if (raw.priority != null) {
          rule.priority = raw.priority;
        }
        // Colour when known; otherwise mark the hit without inventing one.
        rule.meaning = (raw.dxfId != null && dxfMeanings.get(raw.dxfId)) || 'matched';
        rules.push(rule);
      }
    }
    if (rules.length > 0) {
      out.set(name, rules);
    }
  }
  return out;
}
