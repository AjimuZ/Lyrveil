// The full-screen photo viewer (T-IMG-20): what it shows, how it moves, and every way it closes.
import { Location } from '@angular/common';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { PhotoViewer } from './photo-viewer';
import { ViewerPhoto } from './photo.model';

const photo = (id: string): ViewerPhoto => ({
  id,
  url: `/media/images/${id}/original`,
  alt: `foto ${id}`,
  name: 'Alba',
  avatarUrl: null,
  when: 'Oggi, 21:05',
  kind: '',
  fileName: `lyrveil-${id}.png`,
});

describe('PhotoViewer', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<PhotoViewer>;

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
    HTMLDialogElement.prototype.showModal = originalDialog.showModal;
    HTMLDialogElement.prototype.close = originalDialog.close;
  });

  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const isOpen = (): boolean => root().querySelector('dialog')?.hasAttribute('open') ?? false;
  const shown = (): string | null | undefined => root().querySelector('img.original')?.getAttribute('src');
  const button = (name: string): HTMLButtonElement | null => root().querySelector(`button[aria-label="${name}"]`);
  const press = async (key: string): Promise<void> => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
    await fixture.whenStable();
  };

  async function open(id: string, photos: readonly ViewerPhoto[]): Promise<void> {
    fixture = TestBed.createComponent(PhotoViewer);
    fixture.componentRef.setInput('photos', photos);
    fixture.componentRef.setInput('current', id);
    await fixture.whenStable();
  }

  beforeEach(() => {
    const location = TestBed.inject(Location);
    location.go('/chats');
    location.go('/chats/c1');
  });

  it('shows the photo with who and when, and saves the original under its own name', async () => {
    await open('2', [photo('1'), photo('2')]);
    expect(isOpen()).toBe(true);
    expect(shown()).toBe('/media/images/2/original');
    expect(root().querySelector('h2')?.textContent?.trim()).toBe('Alba');
    expect(root().querySelector('.lb-meta')?.textContent?.trim()).toBe('Oggi, 21:05');
    const save = root().querySelector<HTMLAnchorElement>('a[download]');
    expect(save?.getAttribute('aria-label')).toBe('Salva');
    expect(save?.getAttribute('href')).toBe('/media/images/2/original');
    expect(save?.getAttribute('download')).toBe('lyrveil-2.png');
  });

  it('moves with the buttons and the arrows, stops at both ends and says the position', async () => {
    await open('1', [photo('1'), photo('2'), photo('3')]);
    const position = (): string | undefined => root().querySelector('[data-testid="lightbox-position"]')?.textContent?.trim();
    expect(position()).toBe('Immagine 1 di 3');
    expect(button('Immagine precedente')?.disabled).toBe(true);
    await press('ArrowLeft');
    expect(shown()).toBe('/media/images/1/original');

    button('Immagine successiva')?.click();
    await fixture.whenStable();
    await press('ArrowRight');
    expect(position()).toBe('Immagine 3 di 3');
    expect(button('Immagine successiva')?.disabled).toBe(true);
    await press('ArrowRight');
    expect(fixture.componentInstance.current()).toBe('3');
    expect(isOpen()).toBe(true);
  });

  it('draws no previous and next for a single photo', async () => {
    await open('1', [photo('1')]);
    expect(button('Immagine precedente')).toBeNull();
    expect(button('Immagine successiva')).toBeNull();
  });

  it.each([
    ['Chiudi', '.lb-close'],
    ['a tap on the photo', 'img.original'],
    ['a tap beside the photo', '.lb-stage'],
  ])('closes with %s and leaves no step in the history', async (_way, selector) => {
    await open('1', [photo('1'), photo('2')]);
    root().querySelector<HTMLElement>(selector)?.click();
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
    expect(fixture.componentInstance.current()).toBeNull();
    TestBed.inject(Location).back();
    expect(TestBed.inject(Location).path()).toBe('/chats');
  });

  it('closes with Back and stays on the screen', async () => {
    await open('1', [photo('1')]);
    TestBed.inject(Location).back();
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
    expect(TestBed.inject(Location).path()).toBe('/chats/c1');
  });

  it('closes when its photo leaves the list, and stays open when another one does', async () => {
    await open('2', [photo('1'), photo('2')]);
    fixture.componentRef.setInput('photos', [photo('2')]);
    await fixture.whenStable();
    expect(isOpen()).toBe(true);
    fixture.componentRef.setInput('photos', [photo('1')]);
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
    expect(fixture.componentInstance.current()).toBeNull();
  });
});
