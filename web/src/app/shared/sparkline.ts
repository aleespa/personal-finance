const SVG = 'http://www.w3.org/2000/svg';

export interface SparklineGeometry {
  /** Polyline points, "x,y x,y ...". Empty when there are no values. */
  points: string;
  /** y of the zero line when the values cross zero, else null. */
  zeroY: number | null;
  /** Last point, for the end dot. */
  end: { x: number; y: number } | null;
}

/** Scales `values` into a `width` x `height` box, leaving `pad` px for the end dot. */
export function sparklineGeometry(values: number[], width: number, height: number, pad = 2): SparklineGeometry {
  if (values.length === 0) {
    return { points: '', zeroY: null, end: null };
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min;
  const x = (i: number) => (values.length === 1 ? width / 2 : pad + (i * (width - 2 * pad)) / (values.length - 1));
  // A flat series sits in the middle.
  const y = (v: number) => (span === 0 ? height / 2 : pad + ((max - v) * (height - 2 * pad)) / span);
  const round = (n: number) => Math.round(n * 10) / 10;

  const coords = values.map((v, i) => ({ x: round(x(i)), y: round(y(v)) }));
  return {
    points: coords.map((c) => `${c.x},${c.y}`).join(' '),
    zeroY: min < 0 && max > 0 ? round(y(0)) : null,
    end: coords[coords.length - 1],
  };
}

/** An inline SVG sparkline; the line takes the cell's text colour via `currentColor`. */
export function sparklineElement(values: number[], width = 112, height = 28): SVGSVGElement {
  const geometry = sparklineGeometry(values, width, height);
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('width', String(width));
  svg.setAttribute('height', String(height));
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('class', 'sparkline');
  svg.setAttribute('aria-hidden', 'true');

  if (geometry.zeroY !== null) {
    const zero = document.createElementNS(SVG, 'line');
    zero.setAttribute('x1', '0');
    zero.setAttribute('x2', String(width));
    zero.setAttribute('y1', String(geometry.zeroY));
    zero.setAttribute('y2', String(geometry.zeroY));
    zero.setAttribute('class', 'sparkline-zero');
    svg.append(zero);
  }
  const line = document.createElementNS(SVG, 'polyline');
  line.setAttribute('points', geometry.points);
  line.setAttribute('fill', 'none');
  line.setAttribute('stroke', 'currentColor');
  line.setAttribute('stroke-width', '1.5');
  line.setAttribute('stroke-linejoin', 'round');
  svg.append(line);

  if (geometry.end) {
    const dot = document.createElementNS(SVG, 'circle');
    dot.setAttribute('cx', String(geometry.end.x));
    dot.setAttribute('cy', String(geometry.end.y));
    dot.setAttribute('r', '2');
    dot.setAttribute('fill', 'currentColor');
    svg.append(dot);
  }
  return svg;
}
