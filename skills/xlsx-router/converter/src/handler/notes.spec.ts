import { describe, it, expect } from 'vitest';
import { parseXML } from '@borgar/simple-xml';
import { handlerNoteMirrors, handlerNotes } from './notes.ts';

/** Minimal comments part: one ordinary note and one tc={GUID} mirror. */
const MIRROR_TEXT = [
  'Display Name',
  '',
  'Body of the substantive comment that must stay whole.',
  '',
  'Reply author:',
  'A reply that must also stay.',
].join('\n');

function commentsDom (opts: {
  ordinary?: boolean;
  mirrorRef?: string;
  mirrorText?: string;
}): ReturnType<typeof parseXML> {
  const authors: string[] = [];
  const comments: string[] = [];

  if (opts.ordinary !== false) {
    authors.push('Ordinary Author');
    comments.push(
      `<comment ref="A1" authorId="${authors.length - 1}">` +
        '<text><t>plain note</t></text>' +
      '</comment>',
    );
  }

  if (opts.mirrorRef) {
    authors.push('tc={CF327984-011D-6749-8C27-A358EC5BE04A}');
    const body = opts.mirrorText ?? MIRROR_TEXT;
    comments.push(
      `<comment ref="${opts.mirrorRef}" authorId="${authors.length - 1}">` +
        `<text><t>${body}</t></text>` +
      '</comment>',
    );
  }

  const xml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <authors>${authors.map(a => `<author>${a}</author>`).join('')}</authors>
      <commentList>${comments.join('')}</commentList>
    </comments>`;
  return parseXML(xml);
}

/**
 * Sheet-level merge used by convertBinary: keep a mirror only when no
 * threaded comment on the sheet covers the same ref.
 */
function mergeNotesAndMirrors (
  notes: ReturnType<typeof handlerNotes>,
  mirrors: ReturnType<typeof handlerNoteMirrors>,
  threadedRefs: string[],
) {
  const covered = new Set(threadedRefs);
  return [
    ...notes,
    ...mirrors.filter(m => !covered.has(m.ref)),
  ];
}

describe('handlerNotes / handlerNoteMirrors', () => {
  it('handlerNotes still returns only ordinary notes', () => {
    const dom = commentsDom({ mirrorRef: 'B2' });
    expect(handlerNotes(dom)).toEqual([
      { ref: 'A1', author: 'Ordinary Author', text: 'plain note' },
    ]);
  });

  it('orphaned mirror: full text preserved, author cleared', () => {
    const dom = commentsDom({ ordinary: false, mirrorRef: 'D13', mirrorText: MIRROR_TEXT });
    const mirrors = handlerNoteMirrors(dom);
    expect(mirrors).toEqual([
      { ref: 'D13', author: '', text: MIRROR_TEXT },
    ]);

    // No threaded comment at that ref: convertBinary keeps the mirror as a note.
    const merged = mergeNotesAndMirrors(handlerNotes(dom), mirrors, []);
    expect(merged).toHaveLength(1);
    expect(merged[0].author).toBe('');
    expect(merged[0].text).toBe(MIRROR_TEXT);
    expect(merged[0].ref).toBe('D13');
  });

  it('covered mirror: dropped when a threaded comment shares the ref', () => {
    const dom = commentsDom({ ordinary: false, mirrorRef: 'D13', mirrorText: MIRROR_TEXT });
    const mirrors = handlerNoteMirrors(dom);
    expect(mirrors).toHaveLength(1);

    // Threaded comment at D13: the original skip still applies.
    const merged = mergeNotesAndMirrors(handlerNotes(dom), mirrors, [ 'D13' ]);
    expect(merged).toEqual([]);
  });
});
