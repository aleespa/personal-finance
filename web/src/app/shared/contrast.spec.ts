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
