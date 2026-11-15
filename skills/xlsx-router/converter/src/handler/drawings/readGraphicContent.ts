import type { Element } from '@borgar/simple-xml';
import type { Graphic, GraphicBitmap, GraphicChart, GraphicConnectionShape, GraphicGroup, GraphicShape } from '@jsfkit/types';
import { boolAttr } from '../../utils/attr.ts';
import { readTransforms } from './readTransforms.ts';
import { getFirstChild } from '../../utils/getFirstChild.ts';
import { readShapeProperties } from './readShapeProperties.ts';
// import { readShapeStyle } from './readShapeStyle.ts';
import { readTextBody } from './readTextBody.ts';
import type { ConversionContext } from '../../ConversionContext.ts';
import { addProp } from '../../utils/addProp.ts';
import { readFillBlip } from './readFillBlip.ts';

/** One end of a connector: the shape it attaches to and which site on it. */
type ConnectionEnd = { id: string; idx: string };
type ConnectorEndpoints = { start?: ConnectionEnd; end?: ConnectionEnd };

/**
 * A connection shape plus its endpoint references.
 *
 * `@jsfkit/types` has no field for the endpoints, so the extra property is
 * carried locally rather than by widening the shared type.
 */
type ConnectedShape = GraphicConnectionShape & { connection?: ConnectorEndpoints };

export function readGraphicContent (parent: Element, context: ConversionContext): Graphic[] {
  const content: Graphic[] = [];

  parent.children.forEach((d: Element) => {
    // Group Shape
    if (d.tagName === 'grpSp') {
      const out: GraphicGroup = {
        type: 'group',
        id: '',
        name: '',
        // recurse for children, they should be read like other elements in the current list
        content: readGraphicContent(d, context),
      };
      d.children.forEach(child => {
        // Non-Visual Shape Properties
        if (child.tagName === 'nvGrpSpPr') {
          const cNvPr = child.querySelector('>cNvPr');
          if (cNvPr) {
            out.id = cNvPr.getAttribute('id') ?? '';
            out.name = cNvPr.getAttribute('name') ?? '';
          }
        }
        // Group Shape Properties
        else if (child.tagName === 'grpSpPr') {
          const xfrm = readTransforms(child.querySelector('>xfrm'), true);
          if (xfrm) { out.xfrm = xfrm; }
        }
      });
      // if group has no content, we don't need to add it
      if (out.content.length) {
        content.push(out);
      }
    }

    // Connection Shape
    else if (d.tagName === 'cxnSp') {
      const out: ConnectedShape = {
        type: 'connectionShape',
        id: '',
        name: '',
      };
      // Non-Visual Shape Properties
      const cNvPr = d.querySelector('> nvCxnSpPr > cNvPr');
      if (cNvPr) {
        out.id = cNvPr.getAttribute('id') ?? '';
        out.name = cNvPr.getAttribute('name') ?? '';
      }
      // Endpoint references, present only when the connector is logically
      // attached to shapes. An arrow positioned by coordinates alone carries
      // neither, which is the shape real workbooks use, so their absence is
      // normal and is not recorded as an empty object.
      const startCxn = d.querySelector('> nvCxnSpPr > cNvCxnSpPr > stCxn');
      const endCxn = d.querySelector('> nvCxnSpPr > cNvCxnSpPr > endCxn');
      if (startCxn || endCxn) {
        const connection: ConnectorEndpoints = {};
        if (startCxn) {
          connection.start = {
            id: startCxn.getAttribute('id') ?? '',
            idx: startCxn.getAttribute('idx') ?? '',
          };
        }
        if (endCxn) {
          connection.end = {
            id: endCxn.getAttribute('id') ?? '',
            idx: endCxn.getAttribute('idx') ?? '',
          };
        }
        out.connection = connection;
      }
      addProp(out, 'shape', readShapeProperties(getFirstChild(d, 'spPr'), context));
      addProp(out, 'text', readTextBody(getFirstChild(d, 'txBody')));
      // addProp(out, 'style', readShapeStyle(getFirstChild(d, 'style'), context));
      content.push(out);
    }

    // Shape
    else if (d.tagName === 'sp') {
      const out: GraphicShape = {
        type: 'shape',
        id: '',
        name: '',
      };
      // Non-Visual Shape Properties
      const cNvPr = d.querySelector('cNvPr');
      if (cNvPr) {
        out.id = cNvPr.getAttribute('id') ?? '';
        out.name = cNvPr.getAttribute('name') ?? '';
      }
      addProp(out, 'shape', readShapeProperties(getFirstChild(d, 'spPr'), context));
      addProp(out, 'text', readTextBody(getFirstChild(d, 'txBody')));
      // addProp(out, 'style', readShapeStyle(getFirstChild(d, 'style'), context));
      content.push(out);
    }

    // Picture / Bitmap
    else if (d.tagName === 'pic') {
      const out: GraphicBitmap = {
        type: 'bitmap',
        id: '',
        name: '',
        mediaId: '',
        noChangeAspect: false,
      };
      // Non-Visual Properties
      const cNvPr = d.querySelector('cNvPr');
      if (cNvPr) {
        out.id = cNvPr.getAttribute('id') ?? '';
        out.name = cNvPr.getAttribute('name') ?? '';
        const desc = cNvPr.getAttribute('descr');
        if (desc) { out.desc = desc; }
      }
      // Non-Visual Picture Drawing Properties
      //  todo: Support 5.8.2.6: cNvPicPr[preferRelativeResize]
      const picLocks = d.querySelector('cNvPicPr > picLocks');
      if (picLocks) { out.noChangeAspect = boolAttr(picLocks, 'noChangeAspect', false); }

      const blipFillElm = d.querySelector('blipFill');
      const blipFill = readFillBlip(blipFillElm, context);
      if (blipFill) {
        // copy props
        out.mediaId = blipFill.mediaId;
        out.alpha = blipFill.alpha;
        out.stretchRect = blipFill.stretchRect;
        out.srcRect = blipFill.srcRect;
        addProp(out, 'shape', readShapeProperties(getFirstChild(d, 'spPr'), context));
        content.push(out);
      }
    }

    // Charts
    else if (d.tagName === 'graphicFrame') {
      const out: GraphicChart = { type: 'chart', id: '', name: '', chartId: '' };
      // Non-Visual Properties
      const cNvPr = d.querySelector('cNvPr');
      if (cNvPr) {
        out.id = cNvPr.getAttribute('id') ?? '';
        out.name = cNvPr.getAttribute('name') ?? '';
      }
      // const graphicFrameLocks = d.querySelector('graphicFrameLocks');
      // if (graphicFrameLocks) { out.locked = {}; }

      // Specifies a 2D transform to be applied to a Graphic Frame:
      addProp(out, 'xfrm', readTransforms(d.querySelector('xfrm')));
      // XXX: can't we discard ext: { cx:0, cy:0 } here? Charts contain <ext cx="0" cy="0" />, but this seems wrong.

      // Chart data
      const chart = d.querySelector('graphicData > chart');
      if (chart) {
        const rId = chart.getAttribute('r:id');
        if (rId) {
          const rel = context.drawingRels.find(r => r.id === rId);
          if (rel?.type === 'chart' || rel?.type === 'chartEx') {
            out.chartId = rel.target; // or rId?
            context.charts.push({ rel, type: rel?.type });
            content.push(out);
          }
        }
      }
    }
    else if (d.tagName === 'AlternateContent') {
      // Markup Compatibility: read the first branch that yields a graphic,
      // every Choice in document order before the Fallback.
      //
      // Only `cx1`-`cx4` used to be read, so every other Choice was dropped
      // whole. Excel wraps a picture carrying 2010-era effects in a Choice
      // requiring `a14` and writes an EMPTY Fallback beside it, so that
      // picture and its media file left no trace at all: not unrasterised,
      // absent. Taking the Fallback because the Choice's namespace is unknown
      // would be the strict MCE reading and would keep dropping it.
      //
      // Exactly one branch is read. The same picture is usually present in
      // both, and counting it twice is as wrong as dropping it.
      const branches: Element[] = [];
      for (const x of d.children) {
        if (x.tagName === 'Choice') { branches.push(x); }
      }
      for (const x of d.children) {
        if (x.tagName === 'Fallback') { branches.push(x); }
      }
      for (const branch of branches) {
        const graphics = readGraphicContent(branch, context);
        if (graphics.length) {
          content.push(...graphics);
          break;
        }
      }
    }
  });

  return content;
}
