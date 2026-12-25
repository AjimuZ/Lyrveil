// Behavior of the overlay primitives: dialog and toast.
import { Component, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { DialogVariant, ObDialog } from './dialog';
import { find, findAll, nth, textOf } from './test-dom';
import { ObToast, TOAST_MS, ToastService } from './toast';

const root = (fixture: ComponentFixture<unknown>): HTMLElement => fixture.nativeElement as HTMLElement;

@Component({
  selector: 'lyr-dialog-host',
  imports: [ObDialog],
  template: `
    <button type="button" class="opener" (click)="open.set(true)">Apri</button>
    <ob-dialog label="Nuova conversazione" [(open)]="open" [dismissable]="dismissable()" [variant]="variant()">
      <button type="button" class="inside">Dentro</button>
    </ob-dialog>
  `,
})
class DialogHost {
  readonly open = signal(false);
  readonly dismissable = signal(true);
  readonly variant = signal<DialogVariant>('modal');
}

describe('ob-dialog', () => {
  const original = {
    showModal: HTMLDialogElement.prototype.showModal,
    close: HTMLDialogElement.prototype.close,
  };

  beforeAll(() => {
    // jsdom does not implement modal dialogs: the stubs keep the attribute and the close event of a browser.
    HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
      this.setAttribute('open', '');
    };
    HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
      this.removeAttribute('open');
      this.dispatchEvent(new Event('close'));
    };
  });

  afterAll(() => {
    HTMLDialogElement.prototype.showModal = original.showModal;
    HTMLDialogElement.prototype.close = original.close;
  });

  function setup(): { fixture: ComponentFixture<DialogHost>; dialog: HTMLDialogElement } {
    const fixture = TestBed.createComponent(DialogHost);
    fixture.detectChanges();
    return { fixture, dialog: find<HTMLDialogElement>(root(fixture), 'dialog') };
  }

  it('is closed at first, named by its label, and opens and closes with the model', () => {
    const { fixture, dialog } = setup();
    expect(dialog.open).toBe(false);
    expect(dialog.getAttribute('aria-label')).toBe('Nuova conversazione');

    fixture.componentInstance.open.set(true);
    fixture.detectChanges();
    expect(dialog.open).toBe(true);

    fixture.componentInstance.open.set(false);
    fixture.detectChanges();
    expect(dialog.open).toBe(false);
  });

  it('reports a close by the browser (Escape) back to its owner', () => {
    const { fixture, dialog } = setup();
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();

    dialog.removeAttribute('open');
    dialog.dispatchEvent(new Event('close'));
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(false);
  });

  it('closes on a click on the backdrop but not on its content', () => {
    const { fixture, dialog } = setup();
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();

    find(root(fixture), '.inside').click();
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(true);

    dialog.click();
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(false);
    expect(dialog.open).toBe(false);
  });

  it('is a centered modal by default, and a drawer or the whole screen on request', () => {
    const { fixture } = setup();
    const host = find(root(fixture), 'ob-dialog');
    expect(host.getAttribute('data-variant')).toBe('modal');
    for (const variant of ['drawer', 'full'] as const) {
      fixture.componentInstance.variant.set(variant);
      fixture.detectChanges();
      expect(host.getAttribute('data-variant')).toBe(variant);
    }
  });

  it('leaves Tab alone when a dialog opened from inside it has the focus', () => {
    const { fixture, dialog } = setup();
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();
    const nested = document.createElement('dialog');
    const inside = document.createElement('button');
    nested.append(inside);
    dialog.append(nested);

    // jsdom lays nothing out, so no control counts as visible and a Tab of the dialog's own is always stopped.
    const tab = (target: Element): KeyboardEvent => {
      const event = new KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true });
      target.dispatchEvent(event);
      return event;
    };
    expect(tab(find(root(fixture), '.inside')).defaultPrevented).toBe(true);
    expect(tab(inside).defaultPrevented).toBe(false);
  });

  it('returns focus to the control that opened it when it closes', () => {
    const { fixture, dialog } = setup();
    const opener = find<HTMLButtonElement>(root(fixture), '.opener');
    opener.focus();
    opener.click();
    fixture.detectChanges();
    expect(dialog.open).toBe(true);
    find<HTMLButtonElement>(root(fixture), '.inside').focus();

    // Escape: the browser closes the dialog and fires close; focus is still on the control inside.
    dialog.removeAttribute('open');
    dialog.dispatchEvent(new Event('close'));
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(false);
    expect(document.activeElement).toBe(opener);
  });

  it('leaves focus where the user put it after the dialog closed', () => {
    const { fixture } = setup();
    const opener = find<HTMLButtonElement>(root(fixture), '.opener');
    opener.focus();
    fixture.componentInstance.variant.set('drawer');
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();

    const elsewhere = document.createElement('button');
    document.body.append(elsewhere);
    elsewhere.focus();
    fixture.componentInstance.open.set(false);
    fixture.detectChanges();
    expect(document.activeElement).toBe(elsewhere);
    elsewhere.remove();
  });

  it('stays open when the browser tells late of a close from before it opened again', () => {
    const { fixture, dialog } = setup();
    const opener = find<HTMLButtonElement>(root(fixture), '.opener');
    opener.focus();
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();
    // A browser queues the event, so for this one close the stub only takes the attribute away.
    vi.spyOn(dialog, 'close').mockImplementationOnce(() => dialog.removeAttribute('open'));
    fixture.componentInstance.open.set(false);
    fixture.detectChanges();
    expect(dialog.open).toBe(false);

    fixture.componentInstance.open.set(true);
    fixture.detectChanges();
    find<HTMLButtonElement>(root(fixture), '.inside').focus();
    dialog.dispatchEvent(new Event('close'));
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(true);
    expect(dialog.open).toBe(true);

    // The next close is its own, and still gives the focus back.
    fixture.componentInstance.open.set(false);
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(false);
    expect(document.activeElement).toBe(opener);
  });

  it('ignores the backdrop when it is not dismissable', () => {
    const { fixture, dialog } = setup();
    fixture.componentInstance.dismissable.set(false);
    fixture.componentInstance.open.set(true);
    fixture.detectChanges();

    dialog.click();
    fixture.detectChanges();
    expect(fixture.componentInstance.open()).toBe(true);
    expect(dialog.open).toBe(true);
  });
});

describe('ob-toast', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('keeps a toast for four seconds and then removes it', () => {
    vi.useFakeTimers();
    const service = TestBed.inject(ToastService);
    service.show('Salvato', 'success');
    service.show('Qualcosa non va', 'error');
    expect(service.toasts().map((toast) => toast.text)).toEqual(['Salvato', 'Qualcosa non va']);
    expect(TOAST_MS).toBe(4000);

    vi.advanceTimersByTime(TOAST_MS - 1);
    expect(service.toasts().length).toBe(2);
    vi.advanceTimersByTime(1);
    expect(service.toasts().length).toBe(0);
  });

  it('can be dismissed early, one toast at a time', () => {
    vi.useFakeTimers();
    const service = TestBed.inject(ToastService);
    service.show('Uno');
    service.show('Due');
    service.dismiss(nth(service.toasts(), 0).id);
    expect(service.toasts().map((toast) => toast.text)).toEqual(['Due']);
  });

  it('renders the toasts in a polite live region that exists before the first one', () => {
    vi.useFakeTimers();
    const fixture = TestBed.createComponent(ObToast);
    fixture.detectChanges();
    const region = find(root(fixture), '.region');
    expect(region.getAttribute('aria-live')).toBe('polite');
    expect(findAll(region, '.toast').length).toBe(0);

    TestBed.inject(ToastService).show('Immagine salvata', 'success');
    fixture.detectChanges();
    expect(findAll(region, '.toast').length).toBe(1);
    expect(textOf(find(region, '.toast'))).toContain('Immagine salvata');
    expect(find(region, '.toast').classList.contains('success')).toBe(true);
  });
});
