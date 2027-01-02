import { ComponentFixture, TestBed } from '@angular/core/testing';

import { AccountCoverage } from '../core/models';
import { ThemeService } from '../core/theme.service';
import { accountShade } from './chart-theme';
import { CoverageTimelineComponent } from './coverage-timeline.component';

const ACCOUNTS: AccountCoverage[] = [
  {
    id: 'Bank A',
    uid: 'u1',
    covered_from: '2025-01-01',
    covered_through: '2025-03-31',
    behind: false,
    shade: ['#2a78d4', 0, 2],
    blocks: [
      { start: '2025-01-01', end: '2025-01-31', update: 1, vintage: '2025-02-01' },
      { start: '2025-02-10', end: '2025-02-28', update: 2, vintage: '2025-03-01' },
      { start: '2025-03-01', end: '2025-03-31', update: 3, vintage: '2025-04-01' },
    ],
    gaps: [{ start: '2025-02-01', end: '2025-02-09', days: 9 }],
  },
  {
    id: 'Bank B',
    uid: 'u2',
    covered_from: '2025-01-01',
    covered_through: '2025-01-31',
    behind: true,
    shade: ['#2a78d4', 1, 2],
    blocks: [{ start: '2025-01-01', end: '2025-01-31', update: 1, vintage: '2025-02-01' }],
    gaps: [],
  },
];

describe('CoverageTimelineComponent', () => {
  let fixture: ComponentFixture<CoverageTimelineComponent>;
  let el: HTMLElement;

  function setup(selectable: boolean): void {
    fixture = TestBed.createComponent(CoverageTimelineComponent);
    fixture.componentRef.setInput('accounts', ACCOUNTS);
    fixture.componentRef.setInput('endDate', '2025-04-30');
    fixture.componentRef.setInput('selectable', selectable);
    fixture.detectChanges();
    el = fixture.nativeElement as HTMLElement;
  }

  const blocks = () => Array.from(el.querySelectorAll<SVGRectElement>('rect.block'));
  const bankA = () => blocks().filter((b) => b.dataset['account'] === 'u1');
  const classes = (r: Element) => Array.from(r.classList);

  function render(): void {
    fixture.detectChanges();
  }

  it('draws one row per account and one rect per block', () => {
    setup(true);
    expect(el.querySelectorAll('.label').length).toBe(2);
    expect(blocks().length).toBe(4);
    expect(el.querySelectorAll('rect.gap').length).toBe(1);
    expect(el.querySelectorAll('rect.behind').length).toBe(1);
  });

  it("colours every block with its account's chart shade", () => {
    setup(true);
    const mode = TestBed.inject(ThemeService).mode();
    const fills = (uid: string) =>
      new Set(
        Array.from(el.querySelectorAll(`rect.block[data-account="${uid}"]`)).map((b) =>
          b.getAttribute('fill'),
        ),
      );
    expect(fills('u1')).toEqual(new Set([accountShade(['#2a78d4', 0, 2], mode)]));
    expect(fills('u2')).toEqual(new Set([accountShade(['#2a78d4', 1, 2], mode)]));
    expect(accountShade(['#2a78d4', 0, 2], mode)).not.toBe(accountShade(['#2a78d4', 1, 2], mode));
  });

  it('selects a block on click and marks the cascade', () => {
    setup(true);
    bankA()[1].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    render();
    expect(fixture.componentInstance.selected()).toEqual({ accountUid: 'u1', start: '2025-02-10' });
    const [jan, feb, mar] = bankA();
    expect(classes(feb)).toContain('selected');
    expect(classes(feb)).toContain('in-cascade');
    expect(classes(mar)).toContain('in-cascade');
    expect(classes(jan)).toContain('dimmed');
    expect(classes(blocks()[3])).toContain('dimmed');
  });

  it('previews the cascade on hover without selecting', () => {
    setup(true);
    bankA()[1].dispatchEvent(new MouseEvent('mouseenter'));
    render();
    expect(classes(bankA()[1])).toContain('in-cascade');
    expect(classes(bankA()[2])).toContain('in-cascade');
    expect(classes(bankA()[1])).not.toContain('selected');
    expect(fixture.componentInstance.selected()).toBeNull();
    expect(el.querySelector('[role="tooltip"]')?.textContent).toContain(
      '10/02/2025 to 28/02/2025 (added 01/03/2025)',
    );
  });

  it('selects with Enter and clears with Escape', () => {
    setup(true);
    bankA()[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    render();
    expect(fixture.componentInstance.selected()).toEqual({ accountUid: 'u1', start: '2025-01-01' });
    bankA()[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    render();
    expect(fixture.componentInstance.selected()).toBeNull();
  });

  it('clicking the selected block again clears it', () => {
    setup(true);
    bankA()[0].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    render();
    bankA()[0].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    render();
    expect(fixture.componentInstance.selected()).toBeNull();
  });

  it('ignores a selection that matches no block', () => {
    setup(true);
    fixture.componentInstance.selected.set({ accountUid: 'u1', start: '1999-01-01' });
    render();
    expect(
      blocks().some((b) => b.classList.contains('in-cascade') || b.classList.contains('dimmed')),
    ).toBe(false);
  });

  it('labels blocks for screen readers when selectable', () => {
    setup(true);
    expect(bankA()[0].getAttribute('role')).toBe('button');
    expect(bankA()[0].getAttribute('tabindex')).toBe('0');
    expect(bankA()[0].getAttribute('aria-label')).toBe(
      'Bank A, 01/01/2025 to 31/01/2025, added 01/02/2025',
    );
    expect(bankA()[2].getAttribute('aria-label')).toBe(
      'Bank A, 01/03/2025 to 31/03/2025, added 01/04/2025',
    );
  });

  it('is not interactive when not selectable', () => {
    setup(false);
    expect(bankA()[0].getAttribute('role')).toBeNull();
    expect(bankA()[0].getAttribute('tabindex')).toBeNull();
    bankA()[0].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    render();
    expect(fixture.componentInstance.selected()).toBeNull();
  });

  it('draws a one-day block on top of the block that follows it', () => {
    fixture = TestBed.createComponent(CoverageTimelineComponent);
    fixture.componentRef.setInput('accounts', [
      {
        ...ACCOUNTS[1],
        blocks: [
          { start: '2015-01-01', end: '2015-01-01', update: 1, vintage: null },
          { start: '2015-01-02', end: '2024-12-31', update: 1, vintage: null },
        ],
        behind: false,
      },
    ]);
    fixture.componentRef.setInput('endDate', '2024-12-31');
    fixture.componentRef.setInput('selectable', true);
    fixture.detectChanges();
    el = fixture.nativeElement as HTMLElement;
    expect(blocks().map((b) => b.dataset['start'])).toEqual(['2015-01-02', '2015-01-01']);
  });

  it('shows no selection once it is no longer selectable', () => {
    setup(true);
    bankA()[1].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    render();
    fixture.componentRef.setInput('selectable', false);
    render();
    expect(
      blocks().some((b) =>
        ['in-cascade', 'dimmed', 'selected'].some((c) => b.classList.contains(c)),
      ),
    ).toBe(false);
  });

  function setBlocks(blocks: [string, string][], endDate: string): void {
    fixture = TestBed.createComponent(CoverageTimelineComponent);
    fixture.componentRef.setInput('accounts', [
      {
        ...ACCOUNTS[1],
        blocks: blocks.map(([start, end]) => ({ start, end, update: 1, vintage: null })),
        behind: false,
      },
    ]);
    fixture.componentRef.setInput('endDate', endDate);
    fixture.detectChanges();
    el = fixture.nativeElement as HTMLElement;
  }

  const svgWidth = () => Number(el.querySelector('svg')!.getAttribute('width'));
  const scroller = () => el.querySelector<HTMLElement>('.scroll')!;

  it('fits the view when there are at most five years', () => {
    setBlocks([['2022-01-01', '2024-12-31']], '2024-12-31');
    expect(svgWidth()).toBe(800);
    expect(scroller().getAttribute('tabindex')).toBeNull();
  });

  it('is wider than the view, and can be scrolled by keyboard, beyond five years', () => {
    setBlocks([['2015-01-01', '2024-12-31']], '2024-12-31');
    expect(svgWidth()).toBeGreaterThan(1550);
    expect(scroller().getAttribute('tabindex')).toBe('0');
  });

  it('keeps the tooltip over the visible part of a block', () => {
    setBlocks([['2015-01-01', '2024-12-31']], '2024-12-31');
    blocks()[0].dispatchEvent(new MouseEvent('mouseenter'));
    render();
    const left = () => parseFloat(el.querySelector<HTMLElement>('[role="tooltip"]')!.style.left);
    // At the right end the block runs from the view's left side to the edge on the right.
    expect(left()).toBeCloseTo((800 - 28) / 2, 0);
    Object.defineProperty(scroller(), 'scrollLeft', { value: -100 });
    scroller().dispatchEvent(new Event('scroll'));
    render();
    expect(left()).toBeCloseTo(400, 0);
  });

  it('reaches coverage declared past the end date', () => {
    setBlocks(
      [
        ['2024-01-01', '2024-12-31'],
        ['2025-01-01', '2025-01-31'],
      ],
      '2025-01-02',
    );
    const last = blocks().at(-1)!;
    const right = Number(last.getAttribute('x')) + Number(last.getAttribute('width'));
    expect(right).toBeCloseTo(800 - 2 * 28, 3);
  });
});
