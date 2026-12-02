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
import { coverageStatusColors, sequentialColor } from './chart-theme';
import {
  DAY_MS,
  MIN_BLOCK_PX,
  TimeScale,
  cascade,
  dayMs,
  spanX,
  timeTicks,
  vintageRankMap,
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
  assumed: boolean;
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
let nextId = 0;

const key = (accountUid: string, start: string) => `${accountUid}|${start}`;
const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);

/**
 * Coverage timeline: one row per account, time across, blocks coloured by vintage (assumed ones
 * hatched), gaps and the stretch not yet covered marked. When `selectable`, blocks can be
 * selected by click or keyboard; the selected (or hovered) block and the account's later blocks,
 * which a removal would take with it, are outlined and everything else dims.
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
      <svg [attr.width]="width()" [attr.height]="height()" (click)="clear()" role="presentation">
        <defs>
          <pattern
            [attr.id]="hatchId"
            width="6"
            height="6"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <line x1="0" y1="0" x2="0" y2="6" class="hatch-line" />
          </pattern>
        </defs>
        @for (tick of ticks(); track tick.ms) {
          <line
            class="grid"
            [attr.x1]="tick.x"
            [attr.x2]="tick.x"
            y1="0"
            [attr.y2]="plotHeight()"
          />
          <text class="tick" [attr.x]="tick.x" [attr.y]="plotHeight() + 18" text-anchor="middle">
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
              [class.assumed]="block.assumed"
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
            @if (block.assumed) {
              <rect
                class="hatch"
                [class.dimmed]="active() !== null && !cascadeKeys().has(block.key)"
                [attr.x]="block.x"
                [attr.y]="row.y"
                [attr.width]="block.width"
                [attr.height]="barHeight"
                [attr.fill]="'url(#' + hatchId + ')'"
              />
            }
          }
        }
      </svg>
      @if (tooltip(); as tip) {
        <div class="tooltip" role="tooltip" [style.left.px]="tip.x" [style.top.px]="tip.y">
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
    svg {
      display: block;
      overflow: visible;
    }
    .grid {
      stroke: var(--mat-sys-outline-variant);
      stroke-width: 1;
    }
    .tick {
      fill: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-body-small);
    }
    .hatch-line {
      stroke: var(--mat-sys-surface);
      stroke-width: 2;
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
    rect.hatch {
      pointer-events: none;
    }
    .dimmed {
      opacity: 0.35;
    }
    .tooltip {
      position: absolute;
      transform: translate(-50%, calc(-100% - 6px));
      padding: 4px 8px;
      border-radius: 4px;
      background: var(--mat-sys-inverse-surface);
      color: var(--mat-sys-inverse-on-surface);
      font: var(--mat-sys-body-small);
      white-space: nowrap;
      pointer-events: none;
      z-index: 1;
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoverageTimelineComponent {
  readonly accounts = input.required<AccountCoverage[]>();
  /** The version's end date: the right edge, and the end of the stretch not yet covered. */
  readonly endDate = input.required<string>();
  readonly selectable = input(false);
  readonly selected = model<CoverageSelection | null>(null);

  private readonly theme = inject(ThemeService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly plot = viewChild.required<ElementRef<HTMLDivElement>>('plot');

  protected readonly rowHeight = ROW_HEIGHT;
  protected readonly barHeight = BAR_HEIGHT;
  protected readonly axisHeight = AXIS_HEIGHT;
  protected readonly hatchId = `coverage-hatch-${nextId++}`;

  protected readonly width = signal(FALLBACK_WIDTH);
  private readonly hovered = signal<CoverageSelection | null>(null);
  protected readonly tooltip = signal<{ text: string; x: number; y: number } | null>(null);

  protected readonly plotHeight = computed(() => this.accounts().length * ROW_HEIGHT);
  protected readonly height = computed(() => this.plotHeight() + AXIS_HEIGHT);
  protected readonly status = computed(() => coverageStatusColors(this.theme.mode()));

  private readonly scale = computed<TimeScale>(() => {
    const endMs = dayMs(this.endDate()) + DAY_MS;
    const starts = this.accounts().flatMap((a) => a.blocks.map((b) => dayMs(b.start)));
    const startMs = starts.length ? Math.min(...starts) : endMs - 30 * DAY_MS;
    return { startMs, endMs, width: this.width() };
  });

  protected readonly ticks = computed(() => {
    const scale = this.scale();
    return timeTicks(scale).map((t) => ({ ...t, x: xAt(scale, t.ms) }));
  });

  protected readonly rows = computed<RowView[]>(() => {
    const mode = this.theme.mode();
    const scale = this.scale();
    const accounts = this.accounts();
    const ranks = vintageRankMap(accounts);
    return accounts.map((account, i) => {
      const y = i * ROW_HEIGHT + (ROW_HEIGHT - BAR_HEIGHT) / 2;
      const blocks = [...account.blocks]
        .sort((a, b) => a.start.localeCompare(b.start))
        .map((b) =>
          this.blockView(account, b, scale, sequentialColor(ranks.get(b.vintage) ?? 1, mode)),
        )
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
          this.width.set(width);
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
    const x = Math.min(Math.max(block.x + block.width / 2, 0), this.width());
    this.tooltip.set({ text: block.tooltip, x, y: row.y });
  }

  protected unpoint(): void {
    this.hovered.set(null);
    this.tooltip.set(null);
  }

  private blockView(
    account: AccountCoverage,
    b: CoverageBlock,
    scale: TimeScale,
    fill: string,
  ): BlockView {
    const origin = b.assumed ? 'assumed' : b.vintage ? `added ${formatDmy(b.vintage)}` : 'added';
    const dates = `${formatDmy(b.start)} to ${formatDmy(b.end)}`;
    return {
      key: key(account.uid, b.start),
      accountUid: account.uid,
      start: b.start,
      ...spanX(scale, b.start, b.end),
      fill,
      assumed: b.assumed,
      label: `${account.id}, ${dates}, ${origin}`,
      tooltip: `${dates} (${origin})`,
    };
  }
}
