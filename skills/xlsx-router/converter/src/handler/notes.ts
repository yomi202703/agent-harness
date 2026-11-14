import type { Document } from '@borgar/simple-xml';
import type { Note } from '@jsfkit/types';
import { attr, numAttr } from '../utils/attr.ts';

type TextQueryable = { querySelectorAll: (sel: string) => Iterable<{ textContent: string | null }> };

function textOfComment (commentNode: TextQueryable): string {
  // Extract text content from <text> element. Text may be in <text><t> or <text><r><t> (rich
  // text runs). All the rich text is discarded, only the plain text is stored.
  const textNodes = commentNode.querySelectorAll('text t');
  return Array.from(textNodes)
    .map(t => t.textContent || '')
    .join('');
}

function walkComments (
  dom: Document,
  onNote: (note: Note, isMirror: boolean) => void,
): void {
  const authors: string[] = [];
  dom.querySelectorAll('authors > author')
    .forEach(author => {
      authors.push(author.textContent || '');
    });

  dom.querySelectorAll('commentList > comment')
    .forEach(commentNode => {
      const ref = attr(commentNode, 'ref');
      if (!ref) return;

      const authorId = numAttr(commentNode, 'authorId') ?? -1;
      const author = authors[authorId] || '';
      const text = textOfComment(commentNode);
      const isMirror = author.startsWith('tc={');

      onNote({ ref, author, text }, isMirror);
    });
}

/**
 * Parse notes from xl/comments{n}.xml.
 *
 * Originally known as comments and since replaced by threaded comments.
 *
 * TODO: Currently rich text and the underlying VML drawing object are discarded during import.
 *
 * @param dom Parsed XML document from xl/comments{n}.xml
 */
export function handlerNotes (dom: Document): Note[] {
  const notes: Note[] = [];

  walkComments(dom, (note, isMirror) => {
    // For backwards-compatibility, Excel duplicates threaded comments as notes with
    // author "tc={GUID}". Those are not ordinary notes; the caller decides whether a
    // mirror is the only carrier of the text (see handlerNoteMirrors + convertBinary).
    if (isMirror) return;
    notes.push(note);
  });

  return notes;
}

/**
 * Parse Excel's threaded-comment mirror notes from xl/comments{n}.xml.
 *
 * Excel duplicates each threaded comment as a legacy note whose author is
 * `tc={GUID}`. When the package also carries the real threaded comment, the
 * mirror is redundant and should stay dropped. When it does not (older Excel
 * or export paths that write only the mirror), the mirror is the only carrier
 * of the text. Author is cleared: the mirror body already starts with the
 * display name, and the `tc={...}` token is not a person name.
 *
 * @param dom Parsed XML document from xl/comments{n}.xml
 */
export function handlerNoteMirrors (dom: Document): Note[] {
  const mirrors: Note[] = [];

  walkComments(dom, (note, isMirror) => {
    if (!isMirror) return;
    mirrors.push({ ref: note.ref, author: '', text: note.text });
  });

  return mirrors;
}
