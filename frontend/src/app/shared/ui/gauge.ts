// ob-gauge: a segmented meter of a real measured value, or a neutral striped track when the value is unknown.
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** Number of segments of the track, unless the `segments` input says otherwise. */
export const GAUGE_SEGMENTS = 10;

export type GaugeTone = 'violet' | 'pink' | 'green' | 'amber';

/**
 * The share of the track that `value` out of `max` fills, from 0 to 1, clamped. Returns null when the value is unknown
 * (null, not finite, negative) or `max` is not positive, so a gauge never draws a measurement that does not exist.
 */
export function gaugeFraction(value: number | null, max: number): number | null {
  if (value === null || !Number.isFinite(value) || value < 0 || !Number.isFinite(max) || max <= 0) {
    return null;
  }
  return Math.min(value / max, 1);
}

/**
 * A known value is a `role="meter"` named by `label` ("Fiducia"), with the value and `max` as its range and
 * `valueText` as the words a screen reader says ("Alta", "6,2 di 12 GB"); the fill stops at the exact proportion and
 * the segment gaps only pattern it. An unknown value (null) is an image whose `label` must say so ("VRAM: non
 * disponibile"), drawn as a striped track with nothing lit.
 */
@Component({
  selector: 'ob-gauge',
  template: `
    @if (fraction() !== null) {
      <div
        class="track"
        role="meter"
        [attr.aria-label]="label()"
        aria-valuemin="0"
        [attr.aria-valuemax]="max()"
        [attr.aria-valuenow]="clampedValue()"
        [attr.aria-valuetext]="valueText() || null"
      ></div>
    } @else {
      <div class="track unknown" role="img" [attr.aria-label]="label()"></div>
    }
  `,
  styleUrl: './gauge.scss',
  // The fill and the tiles come from custom properties on the host, which the track inherits.
  host: { '[attr.data-tone]': 'tone()', '[style.--value]': 'percent()', '[style.--segments]': 'segments()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObGauge {
  readonly value = input.required<number | null>();
  readonly max = input(100);
  readonly label = input.required<string>();
  /** The value in words, when the number alone would not say it (a band, a unit). */
  readonly valueText = input('');
  readonly segments = input(GAUGE_SEGMENTS);
  readonly tone = input<GaugeTone>('violet');

  protected readonly fraction = computed(() => gaugeFraction(this.value(), this.max()));
  protected readonly percent = computed(() => `${(this.fraction() ?? 0) * 100}%`);
  protected readonly clampedValue = computed(() => Math.min(this.value() ?? 0, this.max()));
}
