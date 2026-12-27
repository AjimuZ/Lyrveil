// lyr-app-menu: the phone app bar's "Altre azioni" menu on the chat list.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../api/api-error';
import { TranslatePipe } from '../i18n/translate-pipe';
import { ObIcon } from '../../shared/ui/icon';
import { menuItemAfterKey, placePopover } from '../../shared/ui/popover';

/**
 * The WAI-ARIA menu of the phone app bar (ADR 0057; the prototype's menu of the chat list): **Nuovo personaggio** opens
 * the Creator, **Importa un personaggio** opens the file picker and sends the file to the same import as the
 * Creator's (`importCharacterFile`: a `.lyrveil-character.json` file or a `.lyrveil.png` picture creates the character
 * and opens it, and the character card of another application opens the Creator with it), and **Impostazioni** opens the
 * settings hub. The menu is a native `popover` placed under its button;
 * opening it focuses the first item, the arrows, Home and End move between the items, Esc and a press outside close it
 * (and Esc then belongs to the menu, see `hasOpenPopover`), and Tab closes it. The import code loads on first use, so it
 * stays out of the initial bundle. A refused import shows the server's reason under the app bar until it is closed.
 */
@Component({
  selector: 'lyr-app-menu',
  imports: [RouterLink, TranslatePipe, ObIcon],
  templateUrl: './app-menu.html',
  styleUrl: './app-menu.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AppMenu {
  private readonly router = inject(Router);
  private readonly injector = inject(Injector);
  private readonly trigger = viewChild.required<ElementRef<HTMLButtonElement>>('trigger');
  private readonly menu = viewChild.required<ElementRef<HTMLElement>>('menu');
  private readonly file = viewChild.required<ElementRef<HTMLInputElement>>('file');

  protected readonly open = signal(false);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);

  /** The menu opened or closed: on open it is placed under the button and its first item takes the focus. */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.open.set(open);
    if (open) {
      placePopover(this.menu().nativeElement, this.trigger().nativeElement, 'end');
      this.items()[0]?.focus();
    }
  }

  protected onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Tab') {
      this.close(false);
      return;
    }
    const items = this.items();
    const index = items.findIndex((item) => item === document.activeElement);
    const next = menuItemAfterKey(event.key, index, items.length);
    if (next !== null) {
      event.preventDefault();
      items[next]?.focus();
    }
  }

  /** Closes the menu; `refocus` puts the focus back on the button, as after Esc. */
  protected close(refocus = true): void {
    const menu = this.menu().nativeElement;
    if (menu.matches(':popover-open')) {
      menu.hidePopover();
    }
    if (refocus) {
      this.trigger().nativeElement.focus();
    }
  }

  /** **Importa un personaggio**: closes the menu and opens the file picker inside the same click. */
  protected pickFile(): void {
    if (this.busy()) {
      return;
    }
    this.close(false);
    this.file().nativeElement.click();
  }

  /** Imports the picked file and opens the Creator; a refusal stays on screen with its reason. */
  protected async picked(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    input.value = '';
    if (file === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      const [{ importCharacterFile }, { CharactersStore }] = await Promise.all([
        import('../../features/characters/character-import'),
        import('../../features/characters/characters-store'),
      ]);
      await importCharacterFile(this.injector.get(CharactersStore), this.router, file);
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  private items(): HTMLElement[] {
    return Array.from(this.menu().nativeElement.querySelectorAll<HTMLElement>('[role="menuitem"]'));
  }
}
