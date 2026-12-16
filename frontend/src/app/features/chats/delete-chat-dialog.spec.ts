// The confirmation before a chat is deleted: what it asks, the photos checkbox and the request it sends, the reason of a
// refusal, and Annulla, which sends nothing.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component, viewChild } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { Conversation } from './chats.model';
import { DeleteChatDialog } from './delete-chat-dialog';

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

@Component({
  selector: 'lyr-delete-chat-host',
  imports: [DeleteChatDialog],
  template: `<lyr-delete-chat-dialog (deleted)="deleted.push($event)" />`,
})
class Host {
  readonly dialog = viewChild.required(DeleteChatDialog);
  readonly deleted: Conversation[] = [];
}

const isDelete = (request: { method: string; url: string }): boolean =>
  request.method === 'DELETE' && request.url === '/api/v1/conversations/k1';
const isList = (request: { method: string; url: string }): boolean =>
  request.method === 'GET' && request.url === '/api/v1/conversations';

describe('DeleteChatDialog', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<Host>;
  let backend: HttpTestingController;
  let root: HTMLElement;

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
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(Host);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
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

  const dialog = (): HTMLDialogElement => root.querySelector('dialog') as HTMLDialogElement;
  const box = (): HTMLInputElement => dialog().querySelector('input[type="checkbox"]') as HTMLInputElement;

  function button(label: string): HTMLButtonElement {
    const found = [...dialog().querySelectorAll<HTMLButtonElement>('button')].find(
      (item) => item.textContent?.trim() === label,
    );
    if (found === undefined) {
      throw new Error(`no button says ${label}`);
    }
    return found;
  }

  async function open(): Promise<void> {
    fixture.componentInstance.dialog().open(CHAT);
    await settle();
  }

  it('asks once about the chat, with its photos checked, and deletes it with them', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    expect(dialog().open).toBe(false);
    await open();
    expect(dialog().open).toBe(true);
    expect(dialog().getAttribute('aria-label')).toBe('Eliminare la chat «Serata al lago»?');
    expect(dialog().querySelector('h2')?.textContent?.trim()).toBe('Eliminare la chat «Serata al lago»?');
    expect(dialog().textContent).toContain('La chat verrà eliminata per sempre e non potrai recuperarla.');
    expect(box().checked).toBe(true);
    expect(box().closest('label')?.textContent?.trim()).toBe('Elimina anche le foto di questa chat dalla galleria');

    button('Elimina').click();
    const request = backend.expectOne(isDelete);
    expect(request.request.params.get('delete_images')).toBe('true');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(isList).flush({ items: [] });
    await settle();

    expect(fixture.componentInstance.deleted).toEqual([CHAT]);
    expect(dialog().open).toBe(false);
    expect(announce).toHaveBeenCalledWith('Conversazione «Serata al lago» eliminata.');
  });

  it('keeps the photos when the box is unchecked, and checks it again the next time', async () => {
    await open();
    box().click();
    await settle();
    expect(box().checked).toBe(false);

    button('Elimina').click();
    const request = backend.expectOne(isDelete);
    expect(request.request.params.get('delete_images')).toBe('false');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(isList).flush({ items: [] });
    await settle();

    await open();
    expect(box().checked).toBe(true);
  });

  it('shows the reason of a refusal and stays open; Annulla then closes it and sends nothing', async () => {
    await open();
    button('Elimina').click();
    backend
      .expectOne(isDelete)
      .flush(
        { code: 'CONFLICT', detail: 'La chat sta ancora rispondendo. Riprova tra poco.' },
        { status: 409, statusText: 'Conflict' },
      );
    await settle();
    expect(dialog().open).toBe(true);
    expect(dialog().querySelector('[role="alert"]')?.textContent).toContain('La chat sta ancora rispondendo.');
    expect(fixture.componentInstance.deleted).toEqual([]);
    backend.expectNone(isList);

    button('Annulla').click();
    await settle();
    expect(dialog().open).toBe(false);
    expect(fixture.componentInstance.deleted).toEqual([]);

    // Opened again, it starts without the old reason.
    await open();
    expect(dialog().querySelector('[role="alert"]')).toBeNull();
  });
});
