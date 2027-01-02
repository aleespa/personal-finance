import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  computed,
  inject,
  input,
  model,
  signal,
  viewChild,
} from '@angular/core';

import { AccountCoverage, CoverageBlock } from '../core/models';
import { ThemeService } from '../core/theme.service';
import { accountShade, coverageStatusColors } from './chart-theme';
import {
  DAY_MS,
  EDGE_PX,
  MIN_BLOCK_PX,
  TimeScale,
  cascade,
  dayMs,
  spanX,
  timeTicks,
  timelineWidth,
  xAt,
} from './coverage-timeline';
import { formatDmy } from './format';

/** A selected block: the account and the block's start date. */
export interface CoverageSelection {
  accountUid: string;
  start: string;
}

interface BlockView {
  key: string;
  accountUid: string;
  start: string;
  x: number;
  width: number;
  fill: string;
  label: string;
  tooltip: string;
}

interface SpanView {
  x: number;
  width: number;
  title: string;
}

interface RowView {
  uid: string;
  id: string;
  y: number;
  blocks: BlockView[];
  gaps: SpanView[];
  behind: SpanView | null;
}

const ROW_HEIGHT = 40;
const BAR_HEIGHT = 24;
const AXIS_HEIGHT = 28;
const FALLBACK_WIDTH = 800;

const key = (accountUid: string, start: string) => `${accountUid}|${start}`;
const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);

/**
 * Coverage timeline: one row per account, time across, blocks in the account's chart colour, gaps
 * and the stretch not yet covered marked. When `selectable`, blocks can be
 * selected by click or keyboard; the selected (or hovered) block and the account's later blocks,
 * which a removal would take with it, are outlined and everything else dims. At most five years
 * show at once: a longer timeline opens on the latest years and scrolls left to the earlier ones.
 */
@Component({
  selector: 'app-coverage-timeline',
  template: `
    <div class="labels" [style.padding-bottom.px]="axisHeight">
      @for (row of rows(); track row.uid) {
        <div class="label" [style.height.px]="rowHeight" [title]="row.id">{{ row.id }}</div>
      }
    </div>
    <div class="plot" #plot>
      <div
        class="scroll"
        [attr.tabindex]="scrollable() && !selectable() ? 0 : null"
        (scroll)="scrolled($event)"
      >
        <svg
          [attr.width]="contentWidth()"
          [attr.height]="height()"
          (click)="clear()"
          role="presentation"
        >
          <g [attr.transform]="edgeShift">
            @for (tick of ticks(); track tick.ms) {
              <line
                class="grid"
                [attr.x1]="tick.x"
                [attr.x2]="tick.x"
                y1="0"
                [attr.y2]="plotHeight()"
              />
              <text
                class="tick"
                [attr.x]="tick.x"
                [attr.y]="plotHeight() + 18"
                text-anchor="middle"
              >
                {{ tick.label }}
              </text>
            }
            @for (row of rows(); track row.uid) {
              @for (gap of row.gaps; track gap.x) {
                <rect
                  class="gap"
                  [attr.x]="gap.x"
                  [attr.y]="row.y"
                  [attr.width]="gap.width"
                  [attr.height]="barHeight"
                  [attr.fill]="status().gap"
                >
                  <title>{{ gap.title }}</title>
                </rect>
              }
              @if (row.behind; as behind) {
                <rect
                  class="behind"
                  [attr.x]="behind.x"
                  [attr.y]="row.y"
                  [attr.width]="behind.width"
                  [attr.height]="barHeight"
                  [attr.fill]="status().behind"
                >
                  <title>{{ behind.title }}</title>
                </rect>
              }
              @for (block of row.blocks; track block.key) {
                <rect
                  class="block"
                  [class.selected]="selectedKey() === block.key"
                  [class.in-cascade]="cascadeKeys().has(block.key)"
                  [class.dimmed]="active() !== null && !cascadeKeys().has(block.key)"
                  [class.interactive]="selectable()"
                  [attr.data-account]="block.accountUid"
                  [attr.data-start]="block.start"
                  [attr.x]="block.x"
                  [attr.y]="row.y"
                  [attr.width]="block.width"
                  [attr.height]="barHeight"
                  [attr.fill]="block.fill"
                  [attr.role]="selectable() ? 'button' : null"
                  [attr.tabindex]="selectable() ? 0 : null"
                  [attr.aria-label]="selectable() ? block.label : null"
                  [attr.aria-pressed]="selectable() ? selectedKey() === block.key : null"
                  (click)="toggle(block, $event)"
                  (keydown)="onKey(block, $event)"
                  (mouseenter)="point(block, row)"
                  (mouseleave)="unpoint()"
                  (focus)="point(block, row)"
                  (blur)="unpoint()"
                />
              }
            }
          </g>
        </svg>
      </div>
      @if (tooltip(); as tip) {
        <div
          class="tooltip"
          role="tooltip"
          [style.left.px]="tip.x"
          [style.top.px]="tip.y"
          [style.transform]="tip.transform"
        >
          {{ tip.text }}
        </div>
      }
    </div>
  `,
  styles: `
    :host {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      font: var(--mat-sys-body-small);
    }
    .labels {
      flex: none;
      width: 160px;
      padding-top: 0;
    }
    .label {
      display: flex;
      align-items: center;
      overflow: hidden;
      white-space: nowrap;
      text-overflow: ellipsis;
      color: var(--mat-sys-on-surface);
      font: var(--mat-sys-body-medium);
    }
    .plot {
      position: relative;
      flex: 1;
      min-width: 0;
    }
    /* Right to left, so it opens on, and when resized keeps to, the latest years. */
    .scroll {
      direction: rtl;
      overflow-x: auto;
      overflow-y: hidden;
    }
    svg {
      display: block;
      direction: ltr;
    }
    .grid {
      stroke: var(--mat-sys-outline-variant);
      stroke-width: 1;
    }
    .tick {
      fill: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-body-small);
    }
    rect.block {
      stroke: var(--mat-sys-surface);
      stroke-width: 1;
      transition: opacity 120ms;
    }
    rect.block.interactive {
      cursor: pointer;
    }
    rect.block:focus {
      outline: none;
    }
    rect.block.in-cascade {
      stroke: var(--mat-sys-error);
      stroke-width: 2;
    }
    rect.block.selected {
      stroke-width: 3;
    }
    rect.block:focus-visible {
      stroke: var(--mat-sys-primary);
      stroke-width: 3;
    }
    .dimmed {
      opacity: 0.35;
    }
    .tooltip {
      position: absolute;
      padding: 4px 8px;
      border-radius: 4px;
      background: var(--mat-sys-inverse-surface);
      color: var(--mat-sys-inverse-on-surface);
      font: var(--mat-sys-body-small);
      white-space: nowrap;
      pointer-events: none;
      z-index: 2;
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoverageTimelineComponent {
  readonly accounts = input.required<AccountCoverage[]>();
  /** The version's end date: where the stretch not yet covered ends. */
  readonly endDate = input.required<string>();
  readonly selectable = input(false);
  readonly selected = model<CoverageSelection | null>(null);

  private readonly theme = inject(ThemeService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly plot = viewChild.required<ElementRef<HTMLDivElement>>('plot');

  protected readonly rowHeight = ROW_HEIGHT;
  protected readonly barHeight = BAR_HEIGHT;
  protected readonly axisHeight = AXIS_HEIGHT;

  protected readonly edgeShift = `translate(${EDGE_PX} 0)`;

  private readonly viewWidth = signal(FALLBACK_WIDTH);
  /** How far the view is scrolled left from the right end. */
  private readonly scrolledLeft = signal(0);
  private readonly hovered = signal<CoverageSelection | null>(null);
  private readonly pointed = signal<{ block: BlockView; y: number } | null>(null);

  protected readonly plotHeight = computed(() => this.accounts().length * ROW_HEIGHT);
  protected readonly height = computed(() => this.plotHeight() + AXIS_HEIGHT);
  protected readonly status = computed(() => coverageStatusColors(this.theme.mode()));

  private readonly scale = computed<TimeScale>(() => {
    const blocks = this.accounts().flatMap((a) => a.blocks);
    // Coverage can be declared past the version's date; the axis reaches it.
    const endMs = Math.max(dayMs(this.endDate()), ...blocks.map((b) => dayMs(b.end))) + DAY_MS;
    const startMs = blocks.length
      ? Math.min(...blocks.map((b) => dayMs(b.start)))
      : endMs - 30 * DAY_MS;
    return { startMs, endMs, width: timelineWidth(startMs, endMs, this.viewWidth()) };
  });

  protected readonly contentWidth = computed(() => this.scale().width + 2 * EDGE_PX);
  protected readonly scrollable = computed(() => this.contentWidth() > this.viewWidth() + 1);

  /** Over the middle of the part of the pointed block that is in view. */
  protected readonly tooltip = computed(() => {
    const pointed = this.pointed();
    if (!pointed) {
      return null;
    }
    const { block, y } = pointed;
    const viewStart = this.contentWidth() - this.viewWidth() - this.scrolledLeft();
    const left = Math.max(block.x + EDGE_PX - viewStart, 0);
    const right = Math.min(block.x + EDGE_PX - viewStart + block.width, this.viewWidth());
    if (right < left) {
      return null;
    }
    const x = (left + right) / 2;
    // Centred in the middle of the view, and against its sides at the sides, so it isn't cut off.
    const shift = (-100 * x) / this.viewWidth();
    return { text: block.tooltip, x, y, transform: `translate(${shift}%, calc(-100% - 6px))` };
  });

  protected readonly ticks = computed(() => {
    const scale = this.scale();
    return timeTicks(scale).map((t) => ({ ...t, x: xAt(scale, t.ms) }));
  });

  protected readonly rows = computed<RowView[]>(() => {
    const mode = this.theme.mode();
    const scale = this.scale();
    const accounts = this.accounts();
    return accounts.map((account, i) => {
      const y = i * ROW_HEIGHT + (ROW_HEIGHT - BAR_HEIGHT) / 2;
      const fill = accountShade(account.shade, mode);
      const blocks = [...account.blocks]
        .sort((a, b) => a.start.localeCompare(b.start))
        .map((b) => this.blockView(account, b, scale, fill))
        // Blocks widened to MIN_BLOCK_PX overlap their neighbour; draw them last so they stay
        // on top and clickable. Keyboard order follows, which keeps them reachable either way.
        .sort((a, b) => Number(a.width <= MIN_BLOCK_PX) - Number(b.width <= MIN_BLOCK_PX));
      const gaps = account.gaps.map((g) => ({
        ...spanX(scale, g.start, g.end),
        title: `Gap ${formatDmy(g.start)} to ${formatDmy(g.end)} (${g.days} ${g.days === 1 ? 'day' : 'days'})`,
      }));
      let behind: SpanView | null = null;
      if (account.behind && account.covered_through) {
        behind = {
          ...spanX(scale, isoDay(dayMs(account.covered_through) + DAY_MS), this.endDate()),
          title: `Not covered since ${formatDmy(account.covered_through)}`,
        };
      }
      return { uid: account.uid, id: account.id, y, blocks, gaps, behind };
    });
  });

  /** The selection when it matches a block, else the hovered or focused block. */
  protected readonly active = computed<CoverageSelection | null>(() => {
    const exists = (s: CoverageSelection | null) =>
      s !== null &&
      this.accounts().some(
        (a) => a.uid === s.accountUid && a.blocks.some((b) => b.start === s.start),
      );
    const selected = this.selectable() ? this.selected() : null;
    if (exists(selected)) {
      return selected;
    }
    const hovered = this.hovered();
    return exists(hovered) ? hovered : null;
  });

  protected readonly selectedKey = computed(() => {
    const s = this.selected();
    return s && this.active() === s ? key(s.accountUid, s.start) : null;
  });

  protected readonly cascadeKeys = computed(() => {
    const active = this.active();
    const account = active && this.accounts().find((a) => a.uid === active.accountUid);
    if (!active || !account) {
      return new Set<string>();
    }
    return new Set(cascade(account, active.start).map((b) => key(account.uid, b.start)));
  });

  constructor() {
    afterNextRender(() => {
      if (typeof ResizeObserver === 'undefined') {
        return;
      }
      const element = this.plot().nativeElement;
      const observer = new ResizeObserver(() => {
        const width = element.clientWidth;
        if (width > 0) {
          this.viewWidth.set(width);
        }
      });
      observer.observe(element);
      this.destroyRef.onDestroy(() => observer.disconnect());
    });
  }

  protected toggle(block: BlockView, event: Event): void {
    event.stopPropagation();
    if (!this.selectable()) {
      return;
    }
    const current = this.selected();
    const same = current?.accountUid === block.accountUid && current.start === block.start;
    this.selected.set(same ? null : { accountUid: block.accountUid, start: block.start });
  }

  protected onKey(block: BlockView, event: KeyboardEvent): void {
    if (!this.selectable()) {
      return;
    }
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.toggle(block, event);
    } else if (event.key === 'Escape') {
      this.selected.set(null);
    }
  }

  protected clear(): void {
    if (this.selectable()) {
      this.selected.set(null);
    }
  }

  protected point(block: BlockView, row: RowView): void {
    if (this.selectable()) {
      this.hovered.set({ accountUid: block.accountUid, start: block.start });
    }
    this.pointed.set({ block, y: row.y });
  }

  protected scrolled(event: Event): void {
    // Right to left, `scrollLeft` is 0 at the right end and negative to the left of it.
    this.scrolledLeft.set(-(event.target as HTMLElement).scrollLeft);
  }

  protected unpoint(): void {
    this.hovered.set(null);
    this.pointed.set(null);
  }

  private blockView(
    account: AccountCoverage,
    b: CoverageBlock,
    scale: TimeScale,
    fill: string,
  ): BlockView {
    const origin = b.vintage ? `added ${formatDmy(b.vintage)}` : 'added';
    const dates = `${formatDmy(b.start)} to ${formatDmy(b.end)}`;
    return {
      key: key(account.uid, b.start),
      accountUid: account.uid,
      start: b.start,
      ...spanX(scale, b.start, b.end),
      fill,
      label: `${account.id}, ${dates}, ${origin}`,
      tooltip: `${dates} (${origin})`,
    };
  }
}
