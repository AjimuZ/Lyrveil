// The confirmation before a character is deleted: one question with no preview and no typed name, the purge without a
// body, what follows it (the unread total, the announcement, `deleted`), and the reason of a refusal.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component, viewChild } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { UnreadTotal } from '../chats/unread-total';
import { CharacterToDelete, DeleteCharacterDialog } from './delete-character-dialog';

const NEREA: CharacterToDelete = { id: 'c1', full_name: 'Nerea Falchi' };

@Component({
  selector: 'lyr-delete-character-host',
  imports: [DeleteCharacterDialog],
  template: `<lyr-delete-character-dialog (deleted)="deleted.push($event)" />`,
})
class Host {
  readonly dialog = viewChild.required(DeleteCharacterDialog);
  readonly deleted: CharacterToDelete[] = [];
}

const isPurge = (request: { method: string; url: string }): boolean =>
  request.method === 'POST' && request.url === '/api/v1/characters/c1/purge';

describe('DeleteCharacterDialog', () => {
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

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const dialog = (): HTMLDialogElement => root.querySelector('dialog') as HTMLDialogElement;

  function button(label: string): HTMLButtonElement {
    const found = [...dialog().querySelectorAll<HTMLButtonElement>('button')].find(
      (item) => item.textContent?.trim() === label,
    );
    if (found === undefined) {
      throw new Error(`no button says ${label}`);
    }
    return found;
  }

  it('asks once and purges without a body, then refreshes the unread total, announces and reports it', async () => {
    const changed = vi.spyOn(TestBed.inject(UnreadTotal), 'changed');
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    fixture.componentInstance.dialog().open(NEREA);
    await settle();
    expect(dialog().open).toBe(true);
    expect(dialog().querySelector('h2')?.textContent?.trim()).toBe('Eliminare Nerea Falchi?');
    expect(dialog().textContent).toContain('Verranno cancellate per sempre anche tutte le sue chat, foto e ricordi.');
    expect(dialog().querySelectorAll('input')).toHaveLength(0);

    button('Elimina').click();
    const purge = backend.expectOne(isPurge);
    expect(purge.request.body).toBeNull();
    purge.flush(null, { status: 204, statusText: 'No Content' });
    await settle();

    expect(dialog().open).toBe(false);
    expect(fixture.componentInstance.deleted).toEqual([NEREA]);
    expect(changed).toHaveBeenCalledTimes(1);
    expect(announce).toHaveBeenCalledWith('Hai eliminato Nerea Falchi.');
  });

  it('stays open with the reason of a refusal and reports nothing', async () => {
    const changed = vi.spyOn(TestBed.inject(UnreadTotal), 'changed');
    fixture.componentInstance.dialog().open(NEREA);
    await settle();
    button('Elimina').click();
    backend
      .expectOne(isPurge)
      .flush({ code: 'NOT_FOUND', detail: 'Il personaggio non esiste.' }, { status: 404, statusText: 'Not Found' });
    await settle();

    expect(dialog().open).toBe(true);
    expect(dialog().querySelector('[role="alert"]')?.textContent?.trim()).toBe('Il personaggio non esiste.');
    expect(fixture.componentInstance.deleted).toEqual([]);
    expect(changed).not.toHaveBeenCalled();
  });
});
