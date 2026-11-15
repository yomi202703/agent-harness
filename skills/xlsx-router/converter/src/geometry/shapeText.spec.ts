import { describe, it, expect } from 'vitest';
import { readFile } from 'fs/promises';
import { convertBinary } from '../index.js';
import { buildSidecar } from './sidecar.js';
import { shapeText } from './shapeText.js';

describe('shapeText', () => {
  it('flattens a single paragraph to its text', () => {
    expect(shapeText({ p: [ { text: 'クリックで遷移' } ] })).toBe('クリックで遷移');
  });

  it('keeps a paragraph break rather than gluing two lines together', () => {
    expect(shapeText({ p: [ { text: '件数を表示' }, { text: '(イメージ)' } ] }))
      .toBe('件数を表示\n(イメージ)');
  });

  it('keeps a line break inside a paragraph as the workbook wrote it', () => {
    expect(shapeText({ p: [ { text: '一行目\r\n二行目' }, { text: '次\r段落' } ] }))
      .toBe('一行目\r\n二行目\n次\r段落');
  });

  it('reports nothing for a body with no paragraphs', () => {
    expect(shapeText(undefined)).toBeUndefined();
    expect(shapeText({ p: [] })).toBeUndefined();
    expect(shapeText({ p: [ { text: '' } ] })).toBeUndefined();
  });
});

describe('buildSidecar shape text', () => {
  it('carries a shape\'s text as a string, not as the parsed body object', async () => {
    const src = await readFile('tests/excel/charts-and-images.xlsx');
    const sidecar = buildSidecar(await convertBinary(src, 'charts-and-images.xlsx'));
    const texts = Object.values(sidecar.sheets)
      .flatMap(s => s.items)
      .map(i => i.text)
      .filter(t => t != null);

    expect(texts).toContain('Image in a cell');
    // The regression this guards: an object here reaches the HTML annotation
    // as `テキスト=[object Object]`, losing the shape's words entirely.
    expect(texts.every(t => typeof t === 'string')).toBe(true);
  });
});
