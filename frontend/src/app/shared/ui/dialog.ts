// ob-dialog: a modal dialog, a right-hand drawer or a full-screen view on the native <dialog> element.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  booleanAttribute,
  effect,
  input,
  model,
  viewChild,
} from '@angular/core';

/** The elements Tab can reach: links, enabled form controls and anything with a tabindex of 0 or more. */
const TABBABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export type DialogVariant = 'modal' | 'drawer' | 'full';

/**
 * `open` is two-way: set it to true to show the dialog and read it to know when the dialog closed by Escape, the close
 * button or a click on the backdrop. Every variant opens with `showModal()`, which makes the rest of the page inert, so
 * Tab stays inside, and a closed dialog leaves the accessibility tree. `label` is the accessible name. Set
 * `dismissable` to false for a dialog that only its own buttons close (it then never closes on a backdrop click).
 *
 * `variant="modal"` is a centered box, 560 px wide unless the host sets `--dialog-w` on the element (a short
 * confirmation does); `variant="drawer"` is anchored to the right edge, full height and at most `--ob-drawer-w`
 * (430 px) wide, over the scrim; `variant="full"` covers the viewport and leaves no backdrop to click (the photo viewer).
 * `flush` drops the padding and lets the content fill the box and scroll itself, for content with a header of its own
 * (the conversation's details). A dialog may open from inside another one. On close, focus goes back to the control that
 * had it when the dialog opened, unless the user already moved it elsewhere.
 */
@Component({
  selector: 'ob-dialog',
  template: `
    <dialog #dialog class="dialog" [attr.aria-label]="label()" (close)="onClose()">
      <div class="body"><ng-content /></div>
    </dialog>
  `,
  styleUrl: './dialog.scss',
  host: {
    '[attr.data-variant]': 'variant()',
    '[attr.data-flush]': "flush() ? '' : null",
    '(click)': 'onClick($event)',
    '(keydown)': 'onKeydown($event)',
  },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObDialog {
  readonly open = model(false);
  readonly label = input.required<string>();
  readonly dismissable = input(true);
  readonly variant = input<DialogVariant>('modal');
  readonly flush = input(false, { transform: booleanAttribute });

  private readonly dialog = viewChild<ElementRef<HTMLDialogElement>>('dialog');
  /** The element that had focus when the dialog opened, to return focus to on close. */
  private opener: HTMLElement | null = null;

  constructor() {
    effect(() => {
      const element = this.dialog()?.nativeElement;
      if (element === undefined) {
        return;
      }
      if (this.open() && !element.open) {
        this.opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        element.showModal();
      } else if (!this.open() && element.open) {
        element.close();
      }
    });
  }

  /**
   * The dialog closed, by any route. Browsers that restore focus themselves leave it on the opener already; otherwise
   * focus is on the body or still inside the closed dialog, and goes back to the opener if it is still on the page.
   *
   * A browser queues the event, so its owner may have opened the dialog again before it arrives. Such an event is about
   * the time before, and changes nothing: otherwise it would close what the user has just been shown.
   */
  protected onClose(): void {
    if (this.dialog()?.nativeElement.open) {
      return;
    }
    this.open.set(false);
    const opener = this.opener;
    this.opener = null;
    const active = document.activeElement;
    const lost = active === null || active === document.body || (this.dialog()?.nativeElement.contains(active) ?? false);
    if (opener?.isConnected && lost) {
      opener.focus();
    }
  }

  /**
   * Keeps Tab and Shift+Tab inside the dialog: from the last control Tab goes to the first, and from the first (or from
   * the dialog box itself) Shift+Tab goes to the last. The native modal already makes the page inert, but it hands focus
   * to the browser's own interface after the last control, which would leave the dialog.
   */
  protected onKeydown(event: KeyboardEvent): void {
    const box = this.dialog()?.nativeElement;
    if (box === undefined || event.key !== 'Tab' || event.ctrlKey || event.altKey || event.metaKey) {
      return;
    }
    // The key of a dialog opened from inside this one bubbles here too, and that dialog has handled it.
    if (event.target instanceof Element && event.target.closest('dialog') !== box) {
      return;
    }
    const controls = Array.from(box.querySelectorAll<HTMLElement>(TABBABLE)).filter((control) => control.getClientRects().length > 0);
    const first = controls.at(0);
    const last = controls.at(-1);
    if (first === undefined || last === undefined) {
      event.preventDefault();
      return;
    }
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === box)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  /** A click whose target is the dialog itself landed on its backdrop, since the content fills the box. */
  protected onClick(event: MouseEvent): void {
    if (this.dismissable() && event.target === this.dialog()?.nativeElement) {
      this.open.set(false);
    }
  }
}
