import { sparklineElement, sparklineGeometry } from './sparkline';

describe('sparklineGeometry', () => {
  it('spans the box with the highest value at the top', () => {
    const g = sparklineGeometry([0, 10, 5], 100, 20, 0);
    expect(g.points).toBe('0,20 50,0 100,10');
    expect(g.end).toEqual({ x: 100, y: 10 });
  });

  it('draws a zero line only when the values cross zero', () => {
    expect(sparklineGeometry([-10, 10], 100, 20, 0).zeroY).toBe(10);
    expect(sparklineGeometry([5, 10], 100, 20, 0).zeroY).toBeNull();
    expect(sparklineGeometry([-5, -10], 100, 20, 0).zeroY).toBeNull();
  });

  it('puts a flat series in the middle', () => {
    expect(sparklineGeometry([7, 7, 7], 100, 20, 0).points).toBe('0,10 50,10 100,10');
  });

  it('handles empty and single-value series', () => {
    expect(sparklineGeometry([], 100, 20)).toEqual({ points: '', zeroY: null, end: null });
    expect(sparklineGeometry([3], 100, 20).points).toBe('50,10');
  });
});

describe('sparklineElement', () => {
  it('builds an SVG with a line and an end dot', () => {
    const svg = sparklineElement([1, 2, 3]);
    expect(svg.tagName).toBe('svg');
    expect(svg.querySelector('polyline')?.getAttribute('stroke')).toBe('currentColor');
    expect(svg.querySelector('circle')).not.toBeNull();
    expect(svg.getAttribute('aria-hidden')).toBe('true');
  });
});
