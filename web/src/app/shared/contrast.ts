/** WCAG contrast helpers for keeping chart colours visible on either theme. */

type Rgb = [number, number, number];

const HEX = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i;

function parseHex(color: string): Rgb | null {
  if (!HEX.test(color)) {
    return null;
  }
  let hex = color.slice(1);
  if (hex.length === 3) {
    hex = [...hex].map((c) => c + c).join('');
  }
  return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb;
}

function toHex([r, g, b]: Rgb): string {
  return '#' + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
}

function luminance([r, g, b]: Rgb): number {
  const channel = (v: number) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrastRatio(a: string, b: string): number {
  const [la, lb] = [parseHex(a), parseHex(b)].map((rgb) => (rgb ? luminance(rgb) : 0));
  const [hi, lo] = la > lb ? [la, lb] : [lb, la];
  return (hi + 0.05) / (lo + 0.05);
}

function rgbToHsl([r, g, b]: Rgb): [number, number, number] {
  const [rn, gn, bn] = [r / 255, g / 255, b / 255];
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const l = (max + min) / 2;
  if (max === min) {
    return [0, 0, l];
  }
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  const h =
    max === rn ? ((gn - bn) / d + (gn < bn ? 6 : 0)) / 6 : max === gn ? ((bn - rn) / d + 2) / 6 : ((rn - gn) / d + 4) / 6;
  return [h, s, l];
}

function hslToRgb([h, s, l]: [number, number, number]): Rgb {
  if (s === 0) {
    return [l * 255, l * 255, l * 255];
  }
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const channel = (t: number) => {
    const tt = (t + 1) % 1;
    if (tt < 1 / 6) return p + (q - p) * 6 * tt;
    if (tt < 1 / 2) return q;
    if (tt < 2 / 3) return p + (q - p) * (2 / 3 - tt) * 6;
    return p;
  };
  return [channel(h + 1 / 3) * 255, channel(h) * 255, channel(h - 1 / 3) * 255];
}

/**
 * Returns `color` unchanged if it reaches `minRatio` against `surface`;
 * otherwise the same hue made lighter (dark surface) or darker (light surface)
 * just until it does. Non-hex colours are returned as-is.
 */
export function ensureContrast(color: string, surface: string, minRatio = 3): string {
  const rgb = parseHex(color);
  const background = parseHex(surface);
  if (!rgb || !background || contrastRatio(color, surface) >= minRatio) {
    return color;
  }
  const lighten = luminance(background) < 0.5;
  const [h, s, l] = rgbToHsl(rgb);
  for (let step = 1; step <= 50; step++) {
    const next = lighten ? Math.min(1, l + step * 0.02) : Math.max(0, l - step * 0.02);
    const candidate = toHex(hslToRgb([h, s, next]));
    if (contrastRatio(candidate, surface) >= minRatio || next === 0 || next === 1) {
      return candidate;
    }
  }
  return color;
}
