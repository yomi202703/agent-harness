import { parseXML } from '@borgar/simple-xml';
import { ZipArchive } from '@borgar/zip';
import type { Workbook } from '@jsfkit/types';
import { convertBinary } from '../convertBinary.ts';
import { buildSidecar, type Sidecar } from '../geometry/sidecar.ts';
import { pathsReachedBy, walkReachability } from './reachability.ts';

/** One source-vs-artifact count pair. */
export type CountPair = {
  source: number;
  artifact: number;
  match: boolean;
};

/**
 * Result of the coverage count gate.
 *
 * `ok` is true only when every pair matches. Failures name the dimension
 * that diverged rather than filling in a default.
 */
export type CountsReport = {
  ok: boolean;
  cells: CountPair;
  /** Source: pic+sp+cxnSp+grpSp in drawing XML. Artifact: annotation (注記) count. */
  drawings: CountPair;
  /** Source: files under xl/media/. Artifact: extracted media files. */
  media: CountPair;
  /**
   * Notes including orphaned Excel threaded-comment mirrors (`tc={...}` author
   * with no threaded comment at the same ref in the package). Covered mirrors
   * stay excluded: the threaded comment is the carrier there.
   */
  notes: CountPair;
  /** Threaded comments (valid id/ref/personId only). */
  comments: CountPair;
};

/** Counts taken from the original package (ZIP / SpreadsheetML). */
export type SourceCounts = {
  cells: number;
  drawings: number;
  media: number;
  notes: number;
  comments: number;
};

/** Counts taken from the artifact side (converted workbook + extraction). */
export type ArtifactCounts = {
  cells: number;
  /** Shape/image annotations (注記) in the artifact. */
  annotations: number;
  media: number;
  notes: number;
  comments: number;
};

const DRAWING_TAG_RE = /<(?:[\w.]+:)?(pic|cxnSp|grpSp|sp)(?=[\s/>])/g;

function isDirectory (path: string): boolean {
  return path.endsWith('/');
}

function pair (source: number, artifact: number): CountPair {
  return { source, artifact, match: source === artifact };
}

/**
 * Count pic / sp / cxnSp / grpSp start tags in a drawing part.
 * Handles both default-namespace tags and `xdr:pic` style prefixes.
 * Longer names are listed first so `sp` does not steal `spPr`.
 */
export function countDrawingElements (xml: string): number {
  let n = 0;
  DRAWING_TAG_RE.lastIndex = 0;
  while (DRAWING_TAG_RE.exec(xml)) {
    n++;
  }
  return n;
}

/**
 * Count value-bearing cells in one worksheet XML document:
 * `<c>` under `sheetData` that carries a direct child `<v>` or `<is>`.
 */
export function countValueCellsInSheetXml (xml: string): number {
  const dom = parseXML(xml);
  let n = 0;
  for (const c of dom.querySelectorAll('sheetData c')) {
    if (c.children.some(ch => ch.tagName === 'v' || ch.tagName === 'is')) {
      n++;
    }
  }
  return n;
}

/**
 * Collect refs of threaded comments the converter would accept
 * (id, ref, and personId all present).
 */
export function threadedCommentRefsInXml (xml: string): string[] {
  const dom = parseXML(xml);
  const refs: string[] = [];
  for (const node of dom.getElementsByTagName('threadedComment')) {
    const id = node.getAttribute('id');
    const ref = node.getAttribute('ref');
    const personId = node.getAttribute('personId');
    if (id && ref && personId) {
      refs.push(ref);
    }
  }
  return refs;
}

/**
 * Count legacy notes in a comments part.
 *
 * Ordinary notes always count. Excel's `tc={GUID}` mirrors count only when
 * their ref is not covered by any threaded comment in the package: those
 * orphans are the sole carrier of the text (see handler/notes.ts).
 *
 * @param xml Comments part XML.
 * @param threadedCommentRefs Refs of accepted threaded comments in the package.
 */
export function countNotesInCommentsXml (
  xml: string,
  threadedCommentRefs: ReadonlySet<string> = new Set(),
): number {
  const dom = parseXML(xml);
  const authors: string[] = [];
  for (const author of dom.querySelectorAll('authors > author')) {
    authors.push(author.textContent || '');
  }
  let n = 0;
  for (const comment of dom.querySelectorAll('commentList > comment')) {
    const authorId = Number(comment.getAttribute('authorId') ?? -1);
    const author = authors[authorId] || '';
    if (author.startsWith('tc={')) {
      const ref = comment.getAttribute('ref');
      // Orphaned mirror: no threaded comment covers this ref, so the note is the carrier.
      if (ref && !threadedCommentRefs.has(ref)) {
        n++;
      }
      continue;
    }
    n++;
  }
  return n;
}

/**
 * Read every count that can be taken from the package alone.
 *
 * Comments and threaded-comment parts are found by the relationship that
 * reaches them, not by a path pattern: a producer that puts notes at
 * `xl/comments/comment1.xml` still counts.
 */
export async function countSource (zip: ZipArchive): Promise<SourceCounts> {
  let cells = 0;
  let drawings = 0;
  let media = 0;
  let notes = 0;
  let comments = 0;

  const reach = await walkReachability(zip);
  const commentsPaths = new Set(pathsReachedBy(reach, 'comments'));
  const threadedPaths = new Set(pathsReachedBy(reach, 'threadedComment'));

  // Comments parts need the package-wide set of threaded-comment refs so
  // orphaned mirrors are counted and covered mirrors are not. Collect first.
  const commentsXml: string[] = [];
  const threadedRefs = new Set<string>();

  for (const path of threadedPaths) {
    const text = (await zip.readText(path)) ?? '';
    if (!text) {
      continue;
    }
    const refs = threadedCommentRefsInXml(text);
    comments += refs.length;
    for (const ref of refs) {
      threadedRefs.add(ref);
    }
  }

  for (const path of commentsPaths) {
    const text = (await zip.readText(path)) ?? '';
    if (text) {
      commentsXml.push(text);
    }
  }

  for (const text of commentsXml) {
    notes += countNotesInCommentsXml(text, threadedRefs);
  }

  for (const path of zip.files) {
    if (isDirectory(path)) {
      continue;
    }

    if (/^xl\/worksheets\/[^/]+\.xml$/i.test(path)) {
      const text = (await zip.readText(path)) ?? '';
      if (text) {
        cells += countValueCellsInSheetXml(text);
      }
      continue;
    }

    if (/^xl\/drawings\/[^/]+\.xml$/i.test(path)) {
      const text = (await zip.readText(path)) ?? '';
      drawings += countDrawingElements(text);
      continue;
    }

    if (path.startsWith('xl/media/') || path.startsWith('xl\\media\\')) {
      media++;
    }
  }

  return { cells, drawings, media, notes, comments };
}

/**
 * Count value-bearing cells, notes, comments, and (from the sidecar) annotations
 * on the artifact side of a conversion.
 *
 * Prefer the counts the renderer reported as written into the artifact files
 * (`checkCounts` overrides). When those are omitted, this walks the converted
 * workbook - which matches the source only when the renderer did not drop
 * anything, and is the contamination this gate is meant to catch.
 *
 * @param wb Workbook converted with `skipMerged: false` and `skipStyledEmptyCells: false`.
 * @param sidecar Geometry sidecar (annotation count = total items across sheets).
 * @param mediaExtracted Number of unique media files written under the artifact `media/`.
 */
export function countArtifact (
  wb: Workbook,
  sidecar: Sidecar,
  mediaExtracted: number,
): ArtifactCounts {
  let cells = 0;
  let notes = 0;
  let comments = 0;
  for (const sheet of wb.sheets) {
    for (const cell of Object.values(sheet.cells ?? {})) {
      if (cell.v != null) {
        cells++;
      }
    }
    notes += sheet.notes?.length ?? 0;
    comments += sheet.comments?.length ?? 0;
  }
  const annotations = Object.values(sidecar.sheets)
    .reduce((sum, s) => sum + s.items.length, 0);
  return {
    cells,
    annotations,
    media: mediaExtracted,
    notes,
    comments,
  };
}

/**
 * Compare package-side counts with artifact-side counts.
 */
export function compareCounts (
  source: SourceCounts,
  artifact: ArtifactCounts,
): CountsReport {
  const cells = pair(source.cells, artifact.cells);
  const drawings = pair(source.drawings, artifact.annotations);
  const media = pair(source.media, artifact.media);
  const notes = pair(source.notes, artifact.notes);
  const comments = pair(source.comments, artifact.comments);
  return {
    ok: cells.match && drawings.match && media.match && notes.match && comments.match,
    cells,
    drawings,
    media,
    notes,
    comments,
  };
}

function toArrayBuffer (buffer: Buffer | ArrayBuffer): ArrayBuffer {
  if (buffer instanceof ArrayBuffer) {
    return buffer;
  }
  const ab = new ArrayBuffer(buffer.byteLength);
  new Uint8Array(ab).set(new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength));
  return ab;
}

export type CheckCountsOptions = {
  /** Filename passed to convertBinary (warnings / context only). */
  filename?: string;
  /**
   * Number of media files extracted into the artifact directory.
   * Required: the gate does not invent a default when extraction was skipped.
   */
  mediaExtracted: number;
  /**
   * Override for the artifact annotation (注記) count.
   * When omitted, the count is taken from the geometry sidecar built after
   * the count-mode conversion. Prefer the count the renderer reported as
   * written into the artifact files.
   */
  annotations?: number;
  /**
   * Override for notes actually written into the artifact (HTML or meta).
   * When omitted, counted from the converted workbook's `sheet.notes`.
   */
  notes?: number;
  /**
   * Override for threaded comments actually written into the artifact.
   * When omitted, counted from the converted workbook's `sheet.comments`.
   */
  comments?: number;
  /**
   * Override for value-bearing cells actually written into the artifact
   * (HTML `<td>` or JSONL line). When omitted, counted from the converted
   * workbook's cells - which cannot see a renderer that dropped cells.
   */
  cells?: number;
};

/**
 * Re-convert with count-neutral options (`skipMerged: false`,
 * `skipStyledEmptyCells: false`) and compare every gate dimension
 * against the original package.
 *
 * Pass `annotations` / `notes` / `comments` / `cells` from what the renderer
 * emitted so the artifact half of the gate is not the reader's own in-memory
 * structures (which match the source even when nothing was written to disk).
 */
export async function checkCounts (
  buffer: Buffer | ArrayBuffer,
  options: CheckCountsOptions,
): Promise<CountsReport> {
  const ab = toArrayBuffer(buffer);
  const zip = new ZipArchive(ab);
  const source = await countSource(zip);

  const wb = await convertBinary(ab, options.filename ?? 'workbook.xlsx', {
    skipMerged: false,
    skipStyledEmptyCells: false,
  });
  const sidecar = buildSidecar(wb);
  const artifact = countArtifact(wb, sidecar, options.mediaExtracted);
  if (options.annotations != null) {
    artifact.annotations = options.annotations;
  }
  if (options.notes != null) {
    artifact.notes = options.notes;
  }
  if (options.comments != null) {
    artifact.comments = options.comments;
  }
  if (options.cells != null) {
    artifact.cells = options.cells;
  }
  return compareCounts(source, artifact);
}
