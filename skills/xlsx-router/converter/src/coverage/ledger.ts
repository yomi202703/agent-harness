import type { ZipArchive } from '@borgar/zip';
import { EVALUATED_CF_RULE_TYPES } from '../render/conditionalFormatting.ts';
import { ownerOfRels, walkReachability, type ReachMap } from './reachability.ts';

/** Part-axis status for one ZIP entry. */
export type PartStatus = 'consumed' | 'no_information' | 'unsupported';

/** One classified ZIP part. `reason` is required for no_information and unsupported. */
export type PartEntry = {
  path: string;
  status: PartStatus;
  reason?: string;
};

/** Part-axis ledger: every non-directory ZIP entry is classified exactly once. */
export type PartLedger = {
  entries: PartEntry[];
  consumed: PartEntry[];
  no_information: PartEntry[];
  unsupported: PartEntry[];
};

/** Feature-axis status. */
export type FeatureStatus = 'represented' | 'inert' | 'unrepresented';

/**
 * One classified feature (or one (type, status) bucket for conditional formatting).
 * `reason` is set for inert and unrepresented.
 */
export type FeatureEntry = {
  feature: string;
  status: FeatureStatus;
  reason?: string;
  /** Present for conditionalFormatting entries: the cfRule type attribute. */
  type?: string;
  /** Number of matching items (cfRule count, table count, etc.). */
  count?: number;
};

/**
 * Feature-axis ledger. Unlike the part axis, the feature set is hand-enumerated
 * and is not a complete inventory of everything inside consumed parts.
 */
export type FeatureLedger = {
  /** One-line statement of the hand-enumeration limit. */
  limitation: string;
  entries: FeatureEntry[];
};

const FEATURE_LIMITATION =
  'Feature axis is not exhaustive: the set of features is hand-enumerated and may miss capabilities that exist only as content inside consumed parts.';

/**
 * Classification keyed by the last segment of the relationship Type URI.
 *
 * This is the axis the reader uses: it opens `_rels/.rels` and follows
 * relationships. Classifying by path mislabels any producer that names a
 * part differently (comments under `xl/comments/`, metadata without `.xml`,
 * `commentsDrawingN.vml`).
 */
type RelClass =
  | { status: 'consumed' } |
  { status: 'no_information'; reason: string } |
  { status: 'unsupported'; reason: string } |
  /** Content decides; not a path rule. */
  { status: 'vml' } |
  /** Content decides; a p:properties item carries values and must stay unsupported. */
  { status: 'custom_xml' };

const REL_TYPE_TABLE: Record<string, RelClass> = {
  // Package / workbook structure the converter opens via relationships.
  'officeDocument': { status: 'consumed' },
  'core-properties': { status: 'consumed' },
  'extended-properties': { status: 'consumed' },
  // Occasional producers drop the hyphen in the last segment.
  'extendedProperties': { status: 'consumed' },
  'worksheet': { status: 'consumed' },
  'sharedStrings': { status: 'consumed' },
  'styles': { status: 'consumed' },
  'theme': { status: 'consumed' },
  'table': { status: 'consumed' },
  'comments': { status: 'consumed' },
  'threadedComment': { status: 'consumed' },
  'person': { status: 'consumed' },
  'drawing': { status: 'consumed' },
  'image': { status: 'consumed' },
  'hdphoto': { status: 'consumed' },
  'chart': { status: 'consumed' },
  'chartEx': { status: 'consumed' },
  'chartColorStyle': { status: 'consumed' },
  'chartStyle': { status: 'consumed' },
  'externalLink': { status: 'consumed' },
  // External targets resolve to nothing inside the package; listed so a rare
  // internal target is not reported as an unknown type.
  'externalLinkPath': { status: 'consumed' },
  'xlPathMissing': { status: 'consumed' },
  'pivotTable': { status: 'consumed' },
  'pivotCacheDefinition': { status: 'consumed' },
  'pivotCacheRecords': { status: 'consumed' },
  'sheetMetadata': { status: 'consumed' },
  // Google Sheets uses this type for the same cell-metadata payload Excel
  // reaches with sheetMetadata. handlerMetaData can read the part either way.
  'workbookmetadata': { status: 'consumed' },
  'rdRichValue': { status: 'consumed' },
  'rdRichValueStructure': { status: 'consumed' },
  'rdRichValueTypes': { status: 'consumed' },
  'rdRichValueWebImage': { status: 'consumed' },
  'richValueRel': { status: 'consumed' },

  'calcChain': {
    status: 'no_information',
    reason: 'calcChain records formula calculation order only; cell values live in worksheets',
  },
  'printerSettings': {
    status: 'no_information',
    reason: 'printer settings affect print layout only',
  },
  'thumbnail': {
    status: 'no_information',
    reason: 'package thumbnail is a preview image, not workbook content',
  },
  // Hyperlinks are URI references; when one points inside the package it still
  // carries no separate content part the artifact needs.
  'hyperlink': {
    status: 'no_information',
    reason: 'hyperlink target is a URI reference, not workbook content',
  },
  'customXmlProps': {
    status: 'no_information',
    reason: 'customXml item properties describe schema refs, not workbook values',
  },

  // Deliberately unsupported: both can carry values, and calling them
  // no-information without reading those values would be a false claim.
  'custom-properties': {
    status: 'unsupported',
    reason: 'custom document properties can carry values and are not read into the artifact',
  },

  'vmlDrawing': { status: 'vml' },
  'customXml': { status: 'custom_xml' },
};

function basename (path: string): string {
  const i = path.lastIndexOf('/');
  return i < 0 ? path : path.slice(i + 1);
}

function isDirectory (path: string): boolean {
  return path.endsWith('/');
}

function isVmlDrawing (path: string): boolean {
  return /\.vml$/i.test(basename(path));
}

function isRelsPart (path: string): boolean {
  return /\.rels$/i.test(path);
}

/**
 * SharePoint content-type plumbing carries no workbook information.
 *
 * The classification is made by reading the part, not by assuming what a
 * `customXml/` entry holds: an item in the SharePoint content-type form
 * namespace is scaffolding, and anything else stays unsupported because its
 * contents are unknown.
 */
async function customXmlStatus (zip: ZipArchive, path: string): Promise<string | null> {
  if (/^customXml\/(_rels\/)?item(Props)?\d*(\.xml(\.rels)?)?$/i.test(path)) {
    const text = (await zip.readText(path)) ?? '';
    if (/\.rels$/i.test(path)) {
      return 'relationship part of a customXml item';
    }
    if (/schemas\.microsoft\.com\/sharepoint\/v3\/contenttype/i.test(text) ||
        /mso-contentType/i.test(text)) {
      return 'SharePoint content-type form scaffolding; carries no workbook information';
    }
    if (/<ds:datastoreItem/i.test(text)) {
      return 'customXml datastore pointer; holds an item id and schema refs only';
    }
    if (/<ct:contentTypeSchema/i.test(text)) {
      return 'SharePoint content-type schema definition; describes columns rather than values';
    }
    // Anything else under customXml stays unsupported. A SharePoint properties
    // part (p:properties) does carry column values, and calling that "no
    // information" without reading the values would be a false claim.
    return null;
  }
  return null;
}

async function classifyVml (zip: ZipArchive, path: string): Promise<PartEntry> {
  const text = (await zip.readText(path)) ?? '';
  const types = [ ...text.matchAll(/ObjectType\s*=\s*"([^"]+)"/gi) ].map(m => m[1]);
  const nonNote = types.filter(t => t.toLowerCase() !== 'note');
  if (nonNote.length === 0) {
    return {
      path,
      status: 'no_information',
      reason: 'VML drawing holds only Note chrome; note body lives in comments XML',
    };
  }
  return {
    path,
    status: 'unsupported',
    reason: `VML ObjectType not limited to Note: ${[ ...new Set(nonNote) ].join(', ')}`,
  };
}

/**
 * Merge several relationship-type classifications for one part.
 * Unknown types and explicit unsupported win over consumed: a part reached
 * only by an unlisted type must not silently look consumed.
 */
function classifyFromTypes (
  path: string,
  typeSegments: ReadonlySet<string>,
): { status: PartStatus; reason?: string; special?: 'vml' | 'custom_xml' } {
  let sawConsumed = false;
  let noInfo: { reason: string } | null = null;
  let unsupported: { reason: string } | null = null;
  let special: 'vml' | 'custom_xml' | undefined;

  for (const segment of typeSegments) {
    const entry = REL_TYPE_TABLE[segment];
    if (!entry) {
      unsupported = {
        reason: `relationship type "${segment}" is not in the known set`,
      };
      continue;
    }
    if (entry.status === 'vml') {
      special = 'vml';
      continue;
    }
    if (entry.status === 'custom_xml') {
      special = 'custom_xml';
      continue;
    }
    if (entry.status === 'consumed') {
      sawConsumed = true;
      continue;
    }
    if (entry.status === 'no_information') {
      noInfo = { reason: entry.reason };
      continue;
    }
    if (entry.status === 'unsupported') {
      unsupported = { reason: entry.reason };
    }
  }

  if (special === 'vml' || special === 'custom_xml') {
    return { status: 'unsupported', special };
  }
  if (unsupported) {
    return { status: 'unsupported', reason: unsupported.reason };
  }
  if (sawConsumed) {
    return { status: 'consumed' };
  }
  if (noInfo) {
    return { status: 'no_information', reason: noInfo.reason };
  }
  // Reached with empty type set should not happen; treat as unknown.
  return {
    status: 'unsupported',
    reason: `part reached by relationship but no usable type: ${path}`,
  };
}

/**
 * Classify every non-directory ZIP entry as consumed, no_information, or unsupported.
 *
 * Classification follows the relationship that reached the part, not the part's
 * path. VML drawings and customXml items are still decided by reading content,
 * which is deliberate and not path matching. Package roots that no relationship
 * can reach (`[Content_Types].xml`, `_rels/.rels`) are named. A `.rels` part is
 * consumed when the part it belongs to is consumed.
 */
export async function partLedger (zip: ZipArchive): Promise<PartLedger> {
  const reach: ReachMap = await walkReachability(zip);
  const byPath = new Map<string, PartEntry>();
  const pendingRels: string[] = [];

  for (const path of zip.files) {
    if (isDirectory(path)) {
      continue;
    }

    // Package roots: no relationship points at them.
    if (/^\[Content_Types\]\.xml$/i.test(path) || /^_rels\/\.rels$/i.test(path)) {
      byPath.set(path, { path, status: 'consumed' });
      continue;
    }

    // Defer non-root .rels until the owner part has a status.
    if (isRelsPart(path)) {
      pendingRels.push(path);
      continue;
    }

    // VML: content decides, independent of the producer name.
    if (isVmlDrawing(path)) {
      byPath.set(path, await classifyVml(zip, path));
      continue;
    }

    // customXml content rules run before the type table so a p:properties
    // item cannot be waved through as no_information.
    const customXml = await customXmlStatus(zip, path);
    if (customXml) {
      byPath.set(path, { path, status: 'no_information', reason: customXml });
      continue;
    }

    const types = reach.get(path);
    if (!types || types.size === 0) {
      byPath.set(path, {
        path,
        status: 'unsupported',
        reason: 'no relationship reaches this part',
      });
      continue;
    }

    const classified = classifyFromTypes(path, types);
    if (classified.special === 'vml') {
      byPath.set(path, await classifyVml(zip, path));
      continue;
    }
    if (classified.special === 'custom_xml') {
      // Path did not match the known customXml item shape, or content was not
      // recognised as scaffolding: values may be present.
      byPath.set(path, {
        path,
        status: 'unsupported',
        reason: 'customXml part may carry values and is not read into the artifact',
      });
      continue;
    }

    const entry: PartEntry = { path, status: classified.status };
    if (classified.reason) {
      entry.reason = classified.reason;
    }
    byPath.set(path, entry);
  }

  for (const path of pendingRels) {
    // customXml item rels stay no_information (scaffolding around the item).
    const customXml = await customXmlStatus(zip, path);
    if (customXml) {
      byPath.set(path, { path, status: 'no_information', reason: customXml });
      continue;
    }

    const owner = ownerOfRels(path);
    if (owner == null) {
      // Package root already handled; anything else unmatched is unsupported.
      byPath.set(path, {
        path,
        status: 'unsupported',
        reason: 'relationship part with no resolvable owner',
      });
      continue;
    }

    const ownerEntry = byPath.get(owner);
    if (!ownerEntry) {
      byPath.set(path, {
        path,
        status: 'unsupported',
        reason: `relationship part of unreachable owner ${owner}`,
      });
      continue;
    }

    if (ownerEntry.status === 'consumed') {
      byPath.set(path, { path, status: 'consumed' });
      continue;
    }
    if (ownerEntry.status === 'no_information') {
      byPath.set(path, {
        path,
        status: 'no_information',
        reason: `relationship part of no_information owner ${owner}`,
      });
      continue;
    }
    byPath.set(path, {
      path,
      status: 'unsupported',
      reason: `relationship part of unsupported owner ${owner}`,
    });
  }

  // Preserve ZIP order for stable output.
  const entries: PartEntry[] = [];
  for (const path of zip.files) {
    if (isDirectory(path)) {
      continue;
    }
    const entry = byPath.get(path);
    if (entry) {
      entries.push(entry);
    }
  }

  return {
    entries,
    consumed: entries.filter(e => e.status === 'consumed'),
    no_information: entries.filter(e => e.status === 'no_information'),
    unsupported: entries.filter(e => e.status === 'unsupported'),
  };
}

type CfBucketKey = string;

function cfBucketKey (type: string, status: FeatureStatus): CfBucketKey {
  return `${type}\0${status}`;
}

/**
 * Match a cfRule element. Self-closing forms must be tried before the open form,
 * otherwise `([^>]*)` swallows the trailing `/` of `/>` and the next rule is
 * absorbed into the body.
 */
const CF_RULE_RE = /<cfRule\b([^>]*?)\s*\/>|<cfRule\b([^>]*)>([\s\S]*?)<\/cfRule>/gi;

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
 * Enumerate selected features inside consumed parts and classify each as
 * represented, inert, or unrepresented. Not a complete feature inventory.
 */
export async function featureLedger (zip: ZipArchive): Promise<FeatureLedger> {
  const entries: FeatureEntry[] = [];
  const files = zip.files.filter(p => !isDirectory(p));

  // --- Conditional formatting: per-type counts with inert/#REF! split ---
  // Represented types come from EVALUATED_CF_RULE_TYPES so the ledger cannot
  // claim a type the renderer does not evaluate.
  const cfBuckets = new Map<CfBucketKey, { type: string; status: FeatureStatus; count: number; reason?: string }>();

  for (const path of files) {
    if (!/^xl\/worksheets\/[^/]+\.xml$/i.test(path)) {
      continue;
    }
    const text = (await zip.readText(path)) ?? '';
    CF_RULE_RE.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = CF_RULE_RE.exec(text)) !== null) {
      // Group 1: self-closing attrs. Groups 2+3: open-tag attrs and body.
      const openAttrs = m[1] ?? m[2] ?? '';
      const body = m[1] != null ? undefined : m[3];
      const type = attrFrom(openAttrs, 'type') ?? '(missing)';
      const formulas = formulasOf(body);
      const hasRef = formulas.some(f => f.includes('#REF!'));

      let status: FeatureStatus;
      let reason: string | undefined;
      if (hasRef) {
        status = 'inert';
        reason = 'cfRule formula contains #REF!; rule cannot evaluate';
      }
      else if (EVALUATED_CF_RULE_TYPES.has(type)) {
        status = 'represented';
      }
      else {
        status = 'unrepresented';
        reason = `cfRule type "${type}" is not evaluated in the artifact HTML`;
      }

      const key = cfBucketKey(type, status);
      const prev = cfBuckets.get(key);
      if (prev) {
        prev.count += 1;
      }
      else {
        cfBuckets.set(key, { type, status, count: 1, reason });
      }
    }
  }

  for (const bucket of cfBuckets.values()) {
    const entry: FeatureEntry = {
      feature: 'conditionalFormatting',
      type: bucket.type,
      status: bucket.status,
      count: bucket.count,
    };
    if (bucket.reason) {
      entry.reason = bucket.reason;
    }
    entries.push(entry);
  }

  // --- Pivot tables ---
  const pivotPaths = files.filter(p => /^xl\/pivotTables\/[^/]+\.xml$/i.test(p));
  if (pivotPaths.length > 0) {
    entries.push({
      feature: 'pivotTables',
      status: 'unrepresented',
      reason: 'pivot tables are parsed into JSF but not rendered into the artifact HTML',
      count: pivotPaths.length,
    });
  }

  // --- Defined names (workbook.xml) ---
  const wbPath = files.find(p => /^xl\/workbook\.xml$/i.test(p));
  if (wbPath) {
    const wb = (await zip.readText(wbPath)) ?? '';
    const nameCount = (wb.match(/<definedName\b/gi) ?? []).length;
    if (nameCount > 0) {
      entries.push({
        feature: 'definedNames',
        status: 'represented',
        count: nameCount,
      });
    }
  }

  // --- Tables (ListObject parts) ---
  const tablePaths = files.filter(p => /^xl\/tables\/[^/]+\.xml$/i.test(p));
  if (tablePaths.length > 0) {
    entries.push({
      feature: 'tables',
      status: 'represented',
      count: tablePaths.length,
    });
  }

  // --- Data validation (worksheet-level) ---
  let dataValidationCount = 0;
  for (const path of files) {
    if (!/^xl\/worksheets\/[^/]+\.xml$/i.test(path)) {
      continue;
    }
    const text = (await zip.readText(path)) ?? '';
    dataValidationCount += (text.match(/<dataValidation\b/gi) ?? []).length;
  }
  if (dataValidationCount > 0) {
    entries.push({
      feature: 'dataValidation',
      status: 'unrepresented',
      reason: 'data validation rules are not evaluated or listed in the artifact',
      count: dataValidationCount,
    });
  }

  // --- Autofilter (worksheet-level only; table autoFilter is covered by tables) ---
  let autoFilterCount = 0;
  for (const path of files) {
    if (!/^xl\/worksheets\/[^/]+\.xml$/i.test(path)) {
      continue;
    }
    const text = (await zip.readText(path)) ?? '';
    autoFilterCount += (text.match(/<autoFilter\b/gi) ?? []).length;
  }
  if (autoFilterCount > 0) {
    entries.push({
      feature: 'autoFilter',
      status: 'unrepresented',
      reason: 'worksheet autoFilter state is not shown in the artifact',
      count: autoFilterCount,
    });
  }

  // --- External links ---
  const extPaths = files.filter(p => /^xl\/externalLinks\/[^/]+\.xml$/i.test(p) && !p.includes('/_rels/'));
  if (extPaths.length > 0) {
    entries.push({
      feature: 'externalLinks',
      status: 'unrepresented',
      reason: 'external workbook links are parsed into JSF but not expanded in the artifact',
      count: extPaths.length,
    });
  }

  return {
    limitation: FEATURE_LIMITATION,
    entries,
  };
}
