import { themedData } from './chart-theme';
import { contrastRatio, ensureContrast } from './contrast';

const DARK = '#121316';
const LIGHT = '#faf9fd';

describe('ensureContrast', () => {
  it('lightens near-black brand colours on the dark surface', () => {
    for (const brand of ['#000000', '#24292e', '#192851']) {
      const fixed = ensureContrast(brand, DARK);
      expect(fixed).not.toBe(brand);
      expect(contrastRatio(fixed, DARK)).toBeGreaterThanOrEqual(3);
    }
  });

  it('only goes as far as needed', () => {
    const fixed = ensureContrast('#000000', DARK);
    expect(contrastRatio(fixed, DARK)).toBeLessThan(3.3);
  });

  it('darkens pale colours on the light surface', () => {
    const fixed = ensureContrast('#01d29c', LIGHT);
    expect(contrastRatio(fixed, LIGHT)).toBeGreaterThanOrEqual(3);
  });

  it('keeps colours that already pass, and the gain/loss pair in both themes', () => {
    expect(ensureContrast('#00afe9', DARK)).toBe('#00afe9');
    for (const surface of [DARK, LIGHT]) {
      expect(ensureContrast('#0ca30c', surface)).toBe('#0ca30c');
      expect(ensureContrast('#d03b3b', surface)).toBe('#d03b3b');
    }
  });

  it('leaves colours it cannot parse alone', () => {
    expect(ensureContrast('gray', DARK)).toBe('gray');
    expect(ensureContrast('rgba(0,0,0,0)', DARK)).toBe('rgba(0,0,0,0)');
  });
});

describe('themedData', () => {
  const data = [
    { type: 'bar', marker: { color: '#000000' }, name: 'Revolut' },
    { type: 'treemap', marker: { colors: ['#000000', '#00afe9'] } },
    { type: 'scatter', line: { color: '#24292e', width: 2 } },
  ];

  it('fixes marker, treemap and line colours in dark mode', () => {
    const [bar, treemap, line] = themedData(data, 'dark') as Record<string, Record<string, unknown>>[];
    expect(bar['marker']['color']).not.toBe('#000000');
    expect((treemap['marker']['colors'] as string[])[1]).toBe('#00afe9');
    expect((treemap['marker']['colors'] as string[])[0]).not.toBe('#000000');
    expect(line['line']['color']).not.toBe('#24292e');
    expect(line['line']['width']).toBe(2);
  });

  it('leaves the input untouched', () => {
    const copy = structuredClone(data);
    themedData(data, 'dark');
    expect(data).toEqual(copy);
  });
});
