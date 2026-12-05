import { contrastRatio } from './contrast';
import {
  BANK_PALETTE,
  VINTAGE_FLOOR,
  sequentialColor,
  themedData,
  themedLayout,
  vintageRanks,
} from './chart-theme';

describe('themedLayout', () => {
  const layout = {
    title: { text: 'Server title' },
    height: 500,
    xaxis: { title: { text: 'Date' } },
    yaxis: { tickprefix: '£' },
  };

  it('drops the title and fixed height so the card controls them', () => {
    const themed = themedLayout(layout, 'light');
    expect(themed['title']).toBeUndefined();
    expect(themed['height']).toBeUndefined();
    expect(themed['autosize']).toBe(true);
  });

  it('styles every axis and keeps its settings', () => {
    const light = themedLayout(layout, 'light');
    const dark = themedLayout(layout, 'dark');
    const yaxis = light['yaxis'] as Record<string, unknown>;
    expect(yaxis['tickprefix']).toBe('£');
    expect(yaxis['gridcolor']).toBe('#e1e0d9');
    expect((dark['yaxis'] as Record<string, unknown>)['gridcolor']).toBe('#2c2c2a');
    expect((light['xaxis'] as Record<string, unknown>)['title']).toEqual({
      text: 'Date',
      font: { color: '#52514e' },
    });
  });

  it('adds a range slider on request', () => {
    const themed = themedLayout(layout, 'light', { rangeSlider: true });
    const xaxis = themed['xaxis'] as Record<string, Record<string, unknown>>;
    expect(xaxis['rangeslider']['visible']).toBe(true);
  });

  it('centres a diverging colour scale on zero', () => {
    const themed = themedLayout({ coloraxis: { colorscale: 'RdBu_r' } }, 'dark');
    const coloraxis = themed['coloraxis'] as Record<string, unknown>;
    expect(coloraxis['cmid']).toBe(0);
    expect((coloraxis['colorscale'] as unknown[])[1]).toEqual([0.5, '#383835']);
  });

  it('leaves the input untouched', () => {
    const copy = structuredClone(layout);
    themedLayout(layout, 'dark', { rangeSlider: true });
    expect(layout).toEqual(copy);
  });
});

describe('themedData', () => {
  const data = [
    { type: 'bar', marker: { color: '#2a78d6' }, name: 'Northbank' },
    { type: 'treemap', marker: { colors: ['#eb6834', '#0ca30c', '#898781'] } },
    { type: 'scatter', line: { color: '#e34948', width: 2 } },
  ];

  type Themed = Record<string, Record<string, unknown>>;

  it('keeps the light steps in light mode', () => {
    const [bar, treemap] = themedData(data, 'light') as Themed[];
    expect(bar['marker']['color']).toBe('#2a78d6');
    expect(treemap['marker']['colors']).toEqual(['#eb6834', '#0ca30c', '#898781']);
  });

  it('swaps palette slots for their dark steps and leaves other colours alone', () => {
    const [bar, treemap, line] = themedData(data, 'dark') as Themed[];
    expect(bar['marker']['color']).toBe('#3987e5');
    expect(treemap['marker']['colors']).toEqual(['#d95926', '#0ca30c', '#898781']);
    expect(line['line']).toEqual({ color: '#e66767', width: 2 });
  });

  it('lifts brand colours that lack contrast, but never palette slots', () => {
    const brands = [{ type: 'bar', marker: { color: '#000000' } }, { type: 'bar', marker: { color: '#00afe9' } }];
    const [black, cyan] = themedData(brands, 'dark') as Themed[];
    expect(black['marker']['color']).not.toBe('#000000');
    expect(cyan['marker']['color']).toBe('#00afe9');
    // #1baf7a is a palette slot below 3:1 on the light surface: left as validated.
    const [aqua] = themedData([{ type: 'bar', marker: { color: '#1baf7a' } }], 'light') as Themed[];
    expect(aqua['marker']['color']).toBe('#1baf7a');
  });

  it('shows the ink-coloured total line in the dark-mode text colour', () => {
    const total = [{ type: 'scatter', line: { color: '#0b0b0b', width: 3 } }];
    const [light] = themedData(total, 'light') as Themed[];
    const [dark] = themedData(total, 'dark') as Themed[];
    expect(light['line']['color']).toBe('#0b0b0b');
    expect(dark['line']['color']).toBe('#f0efec');
  });

  it('gives sequential heatmaps the theme scale', () => {
    const heatmap = [{ type: 'heatmap', meta: 'sequential', colorscale: [[0, '#cde2fb'], [1, '#184f95']] }];
    const [light] = themedData(heatmap, 'light');
    const [dark] = themedData(heatmap, 'dark');
    expect(light['colorscale']).toEqual([[0, '#cde2fb'], [1, '#184f95']]);
    expect(dark['colorscale']).toEqual([[0, '#184f95'], [1, '#86b6ef']]);
  });

  it('separates bars and treemap tiles with a surface-coloured outline', () => {
    const [bar, treemap, line] = themedData(data, 'dark') as Themed[];
    expect(bar['marker']['line']).toEqual({ color: '#121316', width: 1 });
    expect(treemap['marker']['line']).toEqual({ color: '#121316', width: 2 });
    expect(line['marker']).toBeUndefined();
  });

  it('leaves the input untouched', () => {
    const copy = structuredClone(data);
    themedData(data, 'dark');
    expect(data).toEqual(copy);
  });

  describe('numeric sequential bars', () => {
    const bars = [
      {
        type: 'bar',
        meta: 'sequential',
        marker: { color: [0.5], cmin: 0, cmax: 1, colorscale: [[0, '#cde2fb'], [1, '#184f95']], pattern: { shape: '/' } },
      },
    ];
    type M = { marker: Record<string, unknown> };

    it('sets the theme scale on the marker and leaves numbers alone', () => {
      const [light] = themedData(bars, 'light') as unknown as M[];
      const [dark] = themedData(bars, 'dark') as unknown as M[];
      expect(light.marker['color']).toEqual([0.5]);
      expect(light.marker['colorscale']).toEqual([[0, '#cde2fb'], [1, '#184f95']]);
      expect(dark.marker['color']).toEqual([0.5]);
      expect(dark.marker['colorscale']).toEqual([[0, '#184f95'], [1, '#86b6ef']]);
    });

    it('draws assumed patterns in the surface colour', () => {
      const [light] = themedData(bars, 'light') as unknown as M[];
      const [dark] = themedData(bars, 'dark') as unknown as M[];
      expect((light.marker['pattern'] as Record<string, unknown>)['fgcolor']).toBe('#faf9fd');
      expect((dark.marker['pattern'] as Record<string, unknown>)['fgcolor']).toBe('#121316');
    });

    it('does not add a pattern to solid blocks', () => {
      const solid = [{ type: 'bar', meta: 'sequential', marker: { color: 0.2 } }];
      const [themed] = themedData(solid, 'light') as unknown as M[];
      expect('pattern' in themed.marker).toBe(false);
      expect(themed.marker['color']).toBe(0.2);
    });
  });
});

describe('sequentialColor', () => {
  it('interpolates the theme stops by rank', () => {
    expect(sequentialColor(0, 'light')).toBe('#cde2fb');
    expect(sequentialColor(1, 'light')).toBe('#184f95');
    expect(sequentialColor(0, 'dark')).toBe('#184f95');
    expect(sequentialColor(1, 'dark')).toBe('#86b6ef');
  });
});

describe('vintageRanks', () => {
  it('maps oldest to newest onto 0.35..1', () => {
    expect(vintageRanks(3)).toEqual([0.35, 0.675, 1]);
    expect(vintageRanks(1)).toEqual([1]);
    expect(vintageRanks(0)).toEqual([]);
    expect(VINTAGE_FLOOR).toBe(0.35);
  });
});


describe('account shades', () => {
  const SURFACE = { light: '#faf9fd', dark: '#121316' } as const;
  const DARK_STEPS = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'];
  const rgb = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const distance = (a: string, b: string) =>
    Math.hypot(...rgb(a).map((v, i) => v - rgb(b)[i]));

  const barsOf = (brand: string, count: number) =>
    Array.from({ length: count }, (_, i) => ({
      type: 'bar',
      marker: { color: '#000000' },
      meta: { shade: [brand, i, count] },
    }));

  for (const mode of ['light', 'dark'] as const) {
    BANK_PALETTE.forEach((slot, n) => {
      for (const count of [2, 3, 4]) {
        it(`${mode}: ${count} shades of ${slot} are distinct and readable`, () => {
          const colors = themedData(barsOf(slot, count), mode).map(
            (t) => (t['marker'] as { color: string }).color,
          );
          expect(colors[0]).toBe(mode === 'dark' ? DARK_STEPS[n] : slot);
          // Palette slots are used as they are (some light ones sit below 3:1); every other shade is readable.
          for (const c of colors.slice(1)) {
            expect(contrastRatio(c, SURFACE[mode])).toBeGreaterThanOrEqual(3);
          }
          for (let i = 0; i < count; i++) {
            for (let j = i + 1; j < count; j++) {
              expect(distance(colors[i], colors[j]), `${colors[i]} vs ${colors[j]}`).toBeGreaterThanOrEqual(24);
            }
          }
        });
      }
    });
  }

  it('shades a custom near-white bank colour in light mode', () => {
    const colors = themedData(barsOf('#fafafa', 3), 'light').map(
      (t) => (t['marker'] as { color: string }).color,
    );
    expect(new Set(colors).size).toBe(3);
    colors.forEach((c) => expect(contrastRatio(c, SURFACE.light)).toBeGreaterThanOrEqual(3));
  });

  it('rebuilds treemap account tiles from meta.shades and leaves other tiles alone', () => {
    const [trace] = themedData(
      [
        {
          type: 'treemap',
          marker: { colors: ['#eb6834', '#eb6834', '#000001', '#1baf7a'] },
          meta: { shades: [null, ['#eb6834', 0, 2], ['#eb6834', 1, 2], null] },
        },
      ],
      'light',
    );
    const colors = (trace['marker'] as { colors: string[] }).colors;
    expect(colors[0]).toBe('#eb6834');
    expect(colors[1]).toBe('#eb6834');
    expect(distance(colors[1], colors[2])).toBeGreaterThanOrEqual(24);
    expect(colors[3]).toBe('#1baf7a');
  });
});
