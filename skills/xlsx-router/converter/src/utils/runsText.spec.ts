import { describe, it, expect } from 'vitest';
import { parseXML } from '@borgar/simple-xml';
import { runsText } from './runsText.js';

const si = (xml: string) => parseXML(`<si>${xml}</si>`).root!;

describe('runsText', () => {
  it('reads a plain string', () => {
    expect(runsText(si('<t>備考</t>'))).toBe('備考');
  });

  it('concatenates rich-text runs', () => {
    expect(runsText(si('<r><t>a</t></r><r><t>b</t></r>'))).toBe('ab');
  });

  it('skips phonetic runs', () => {
    const el = si(
      '<t>山田太郎</t>' +
      '<rPh sb="0" eb="2"><t>ヤマダ</t></rPh>' +
      '<rPh sb="2" eb="4"><t>タロウ</t></rPh>' +
      '<phoneticPr fontId="1"/>',
    );
    expect(runsText(el)).toBe('山田太郎');
  });

  it('skips phonetic runs nested inside rich-text runs', () => {
    const el = si('<r><t>山田</t><rPh sb="0" eb="2"><t>ヤマダ</t></rPh></r><r><t>様</t></r>');
    expect(runsText(el)).toBe('山田様');
  });

  it('returns an empty string when there is no text', () => {
    expect(runsText(si(''))).toBe('');
    expect(runsText(si('<rPh sb="0" eb="2"><t>ヤマダ</t></rPh>'))).toBe('');
  });
});
