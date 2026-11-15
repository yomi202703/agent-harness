import { describe, it, expect } from 'vitest';
import { parseXML } from '@borgar/simple-xml';
import { readGraphicContent } from './readGraphicContent.js';
import { ConversionContext } from '../../ConversionContext.js';

const read = (xml: string, context = new ConversionContext()) => {
  const dom = parseXML(xml);
  return readGraphicContent(dom.root!, context) as any[];
};

/** A context whose drawing rels resolve `rId1` and `rId2` to image parts. */
const imageContext = () => {
  const context = new ConversionContext();
  context.drawingRels = [
    { id: 'rId1', type: 'image', target: '../media/image1.png' },
    { id: 'rId2', type: 'image', target: '../media/image3.emf' },
  ] as any;
  return context;
};

const pic = (id: string, rId: string) => `<pic><nvPicPr><cNvPr id="${id}" name="図 ${id}"/><cNvPicPr/></nvPicPr>` +
  `<blipFill><blip r:embed="${rId}"/></blipFill><spPr/></pic>`;

describe('readGraphicContent connectors', () => {
  it('reads both endpoints of a connected connector', () => {
    const [ graphic ] = read(
      '<twoCellAnchor><cxnSp><nvCxnSpPr><cNvPr id="7" name="Connector 6"/>' +
      '<cNvCxnSpPr><stCxn id="3" idx="2"/><endCxn id="5" idx="0"/></cNvCxnSpPr>' +
      '</nvCxnSpPr><spPr/></cxnSp></twoCellAnchor>',
    );
    expect(graphic.type).toBe('connectionShape');
    expect(graphic.connection).toEqual({
      start: { id: '3', idx: '2' },
      end: { id: '5', idx: '0' },
    });
  });

  it('keeps a half-connected connector and says which side is missing', () => {
    const [ graphic ] = read(
      '<twoCellAnchor><cxnSp><nvCxnSpPr><cNvPr id="8" name="Connector 7"/>' +
      '<cNvCxnSpPr><stCxn id="3" idx="2"/></cNvCxnSpPr>' +
      '</nvCxnSpPr><spPr/></cxnSp></twoCellAnchor>',
    );
    expect(graphic.connection).toEqual({ start: { id: '3', idx: '2' } });
  });

  it('leaves connection undefined for a free-floating arrow', () => {
    // The shape the real workbooks use: an arrow positioned by coordinates
    // with no logical endpoints at all.
    const [ graphic ] = read(
      '<twoCellAnchor><cxnSp><nvCxnSpPr><cNvPr id="9" name="Arrow 8"/>' +
      '<cNvCxnSpPr/></nvCxnSpPr><spPr/></cxnSp></twoCellAnchor>',
    );
    expect(graphic.connection).toBe(undefined);
  });

  it('does not attach endpoints to a plain shape', () => {
    const [ graphic ] = read(
      '<twoCellAnchor><sp><nvSpPr><cNvPr id="4" name="Oval 3"/></nvSpPr>' +
      '<spPr/></sp></twoCellAnchor>',
    );
    expect(graphic.type).toBe('shape');
    expect(graphic.connection).toBe(undefined);
  });
});

describe('readGraphicContent AlternateContent', () => {
  // Excel wraps a picture carrying 2010-era effects in an AlternateContent whose
  // Choice requires `a14`, and writes an EMPTY Fallback beside it. Only `cx1`-`cx4`
  // were recognised here, so the whole block was dropped: one picture and its media
  // file left no trace in the artifact, which breaks the rule that every graphic is
  // placed. Found by the 2026-08-02 docling comparison, on a workbook whose count
  // gate reported 20 drawings in the package against 19 in the artifact.
  it('reads a picture out of a Choice whose Requires is not a chart extension', () => {
    const context = imageContext();
    const graphics = read(
      '<twoCellAnchor><AlternateContent>' +
      `<Choice Requires="a14">${pic('4', 'rId2')}</Choice>` +
      '<Fallback/>' +
      '</AlternateContent></twoCellAnchor>',
      context,
    );
    expect(graphics).toHaveLength(1);
    expect(graphics[0].type).toBe('bitmap');
    expect(graphics[0].mediaId).toBe('../media/image3.emf');
    // The media must also be queued for extraction, or the file is never written.
    expect(context.images.map(i => i.rel.target)).toEqual([ '../media/image3.emf' ]);
  });

  it('falls back to Fallback when no Choice yields a graphic', () => {
    const graphics = read(
      '<twoCellAnchor><AlternateContent>' +
      '<Choice Requires="a14"/>' +
      `<Fallback>${pic('5', 'rId1')}</Fallback>` +
      '</AlternateContent></twoCellAnchor>',
      imageContext(),
    );
    expect(graphics).toHaveLength(1);
    expect(graphics[0].mediaId).toBe('../media/image1.png');
  });

  it('takes one branch only, so a graphic in both is not counted twice', () => {
    const context = imageContext();
    const graphics = read(
      '<twoCellAnchor><AlternateContent>' +
      `<Choice Requires="a14">${pic('6', 'rId1')}</Choice>` +
      `<Fallback>${pic('6', 'rId1')}</Fallback>` +
      '</AlternateContent></twoCellAnchor>',
      context,
    );
    expect(graphics).toHaveLength(1);
    expect(context.images).toHaveLength(1);
  });

  it('still reads a chart-extension Choice', () => {
    const graphics = read(
      '<twoCellAnchor><AlternateContent>' +
      '<Choice Requires="cx1"><sp><nvSpPr><cNvPr id="7" name="Oval 6"/></nvSpPr><spPr/></sp></Choice>' +
      '<Fallback/>' +
      '</AlternateContent></twoCellAnchor>',
    );
    expect(graphics).toHaveLength(1);
    expect(graphics[0].type).toBe('shape');
  });

  it('drops nothing silently when both branches are empty', () => {
    const graphics = read(
      '<twoCellAnchor><AlternateContent><Choice Requires="a14"/><Fallback/></AlternateContent></twoCellAnchor>',
    );
    expect(graphics).toEqual([]);
  });
});
