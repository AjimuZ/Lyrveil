// The question before a chat is downloaded: what it says, the file it asks for in the language of the interface, and the
// reason of a failure.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { Conversation } from './chats.model';
import { DownloadChatDialog } from './download-chat-dialog';

const CHAT: Conversation = {
  id: 'k1',
  character_id: 'c1',
  character_name: 'Alba',
  title: 'Serata al lago',
  language: null,
  effective_language: 'it',
  status: 'active',
  pinned: false,
  pinned_at: null,
  shares_memory: false,
  debug_mode: false,
  unread_count: 0,
  last_message_at: null,
  created_at: '2026-12-16T10:00:00.000Z',
  updated_at: '2026-12-16T10:00:00.000Z',
};
const URL_OF_CHAT = '/api/v1/conversations/k1/export?language=it';

describe('DownloadChatDialog (T-MSG-22)', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<DownloadChatDialog>;
  let backend: HttpTestingController;
  let saved: string[];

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

  beforeEach(() => {
    saved = [];
    // jsdom has no object URLs and would only log a refused navigation.
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(this.download);
    });
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(DownloadChatDialog);
    fixture.detectChanges();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    backend.verify();
  });

  /** Lets the pending promises finish (a macrotask flushes the chain of a request) and renders. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const dialog = (): HTMLDialogElement => (fixture.nativeElement as HTMLElement).querySelector('dialog') as HTMLDialogElement;
  const press = (label: string): void =>
    Array.from(dialog().querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === label)
      ?.click();

  async function open(): Promise<void> {
    fixture.componentInstance.open(CHAT);
    await settle();
  }

  it('says what the file holds and that it is not encrypted, then downloads it once', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    await open();
    expect(dialog().getAttribute('aria-label')).toBe('Scaricare la chat «Serata al lago»?');
    expect(dialog().textContent).toContain('Le foto e i ricordi non ne fanno parte.');
    expect(dialog().textContent).toContain('Il file non è cifrato: chi lo apre può leggere tutto.');
    backend.expectNone(URL_OF_CHAT);

    press('Scarica');
    press('Scarica');
    backend.expectOne(URL_OF_CHAT).flush(new Blob(['# Serata al lago']), {
      headers: { 'Content-Disposition': 'attachment; filename="chat-alba-20261224.md"' },
    });
    await settle();
    expect(saved).toEqual(['chat-alba-20261224.md']);
    expect(dialog().open).toBe(false);
    expect(announce).toHaveBeenCalledWith('Chat scaricata.');
  });

  it('stays open with the reason of a failure, saves nothing, and Annulla sends nothing', async () => {
    await open();
    press('Scarica');
    backend.expectOne(URL_OF_CHAT).flush(new Blob(['']), { status: 502, statusText: 'Bad Gateway' });
    // The body of a failed download is a blob, which is read before the failure is known.
    await vi.waitFor(async () => {
      await settle();
      expect(dialog().querySelector('[role="alert"]')).not.toBeNull();
    });
    expect(dialog().open).toBe(true);
    expect(saved).toEqual([]);

    press('Annulla');
    await settle();
    expect(dialog().open).toBe(false);
  });
});
