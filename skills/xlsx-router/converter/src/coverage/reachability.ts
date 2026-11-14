import type { ZipArchive } from '@borgar/zip';
import { pathBasename, pathDirname, pathJoin } from '../utils/path.ts';

/**
 * Map from a normalised package path to the set of relationship Type last-segments
 * that reached it. Built the same way the reader walks the package: start at
 * `_rels/.rels`, resolve each Target, recurse into that part's own `_rels`.
 */
export type ReachMap = Map<string, Set<string>>;

/** Collapse `.` / `..` and strip a leading slash so ZIP keys match. */
function normalizePackagePath (path: string): string {
  const parts = path.split('/').filter(Boolean);
  const out: string[] = [];
  for (const part of parts) {
    if (part === '.') {
      continue;
    }
    if (part === '..') {
      if (out.length > 0) {
        out.pop();
      }
      continue;
    }
    out.push(part);
  }
  // pathJoin can leave a leading slash when a segment is empty; ZIP keys do not.
  return out.join('/');
}

function attrOf (attrs: string, name: string): string | null {
  const re = new RegExp(`\\b${name}\\s*=\\s*"([^"]*)"`, 'i');
  const m = re.exec(attrs);
  return m ? m[1] : null;
}

type RawRel = {
  typeUri: string;
  target: string;
  targetMode: string | null;
};

function parseRelsXml (text: string): RawRel[] {
  const rels: RawRel[] = [];
  // Self-closing Relationship elements are the only form producers emit.
  const re = /<Relationship\b([^>]*)\/?\s*>/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const attrs = m[1] ?? '';
    const typeUri = attrOf(attrs, 'Type') ?? '';
    const target = attrOf(attrs, 'Target') ?? '';
    const targetMode = attrOf(attrs, 'TargetMode');
    rels.push({ typeUri, target, targetMode });
  }
  return rels;
}

/** Last path segment of a relationship Type URI (the short type name). */
export function typeLastSegment (typeUri: string): string {
  const trimmed = typeUri.replace(/\/+$/, '');
  const i = trimmed.lastIndexOf('/');
  return i < 0 ? trimmed : trimmed.slice(i + 1);
}

/**
 * Resolve a relationship Target against the source part into a package path.
 * External targets and empty targets resolve to nothing inside the package.
 */
export function resolveTarget (
  sourcePart: string,
  target: string,
  targetMode: string | null | undefined,
): string | null {
  if (!target) {
    return null;
  }
  if (targetMode?.toLowerCase() === 'external') {
    return null;
  }
  // Absolute package path: drop the leading slash.
  if (target.startsWith('/')) {
    return normalizePackagePath(target.slice(1));
  }
  const baseDir = pathDirname(sourcePart);
  const joined = pathJoin(baseDir, target);
  return normalizePackagePath(joined);
}

/**
 * Path of the relationships part that belongs to `sourcePart`.
 * Package root (`''`) maps to `_rels/.rels`.
 */
export function relsPathFor (sourcePart: string): string {
  const fDir = pathDirname(sourcePart);
  const fBfn = pathBasename(sourcePart);
  return pathJoin(fDir, '_rels', `${fBfn}.rels`);
}

/**
 * Owner part of a `.rels` file, or null for the package root `_rels/.rels`.
 * `xl/worksheets/_rels/sheet1.xml.rels` → `xl/worksheets/sheet1.xml`.
 */
export function ownerOfRels (relsPath: string): string | null {
  if (/^_rels\/\.rels$/i.test(relsPath)) {
    return null;
  }
  const m = /^(.*)\/_rels\/([^/]+)\.rels$/i.exec(relsPath);
  if (!m) {
    return null;
  }
  const dir = m[1];
  const name = m[2];
  return dir ? `${dir}/${name}` : name;
}

/**
 * Walk every relationship in the package the way the reader does.
 *
 * Starts at `_rels/.rels`, resolves each internal Target, records the Type
 * last-segment on the target path, and recurses into that part's own `_rels`.
 * Cycles are skipped; missing rels parts are silent (no relationships).
 */
export async function walkReachability (zip: ZipArchive): Promise<ReachMap> {
  const map: ReachMap = new Map();
  // Parts whose own `_rels` we have already expanded.
  const expanded = new Set<string>();
  const queue: string[] = [ '' ];

  while (queue.length > 0) {
    const sourcePart = queue.shift()!;
    if (expanded.has(sourcePart)) {
      continue;
    }
    expanded.add(sourcePart);

    const relsPath = relsPathFor(sourcePart);
    const text = (await zip.readText(relsPath)) ?? '';
    if (!text) {
      continue;
    }

    for (const rel of parseRelsXml(text)) {
      const resolved = resolveTarget(sourcePart, rel.target, rel.targetMode);
      if (resolved == null) {
        continue;
      }
      const segment = typeLastSegment(rel.typeUri);
      let set = map.get(resolved);
      if (!set) {
        set = new Set();
        map.set(resolved, set);
      }
      if (segment) {
        set.add(segment);
      }
      if (!expanded.has(resolved)) {
        queue.push(resolved);
      }
    }
  }

  return map;
}

/**
 * Paths reached by any of the given relationship type last-segments.
 */
export function pathsReachedBy (map: ReachMap, ...typeSegments: string[]): string[] {
  const want = new Set(typeSegments.map(s => s.toLowerCase()));
  const out: string[] = [];
  for (const [ path, types ] of map) {
    for (const t of types) {
      if (want.has(t.toLowerCase())) {
        out.push(path);
        break;
      }
    }
  }
  return out;
}
