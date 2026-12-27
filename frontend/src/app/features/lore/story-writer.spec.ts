// The question to the text model: what it sends, the wait, the stop and a failure (T-LOR-16).
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { JOB_POLL_MS } from '../../core/jobs/job-follower';
import { StoryProposal } from './lore.model';
import { StoryWriter } from './story-writer';

const PROPOSAL: StoryProposal = {
  task: 'entries',
  entries: [{ title: 'La locanda', content: 'La gestisce Oreste.', keys: ['locanda'] }],
  left_out: { blocked: 0, repeated: 0, unusable: 0, keys: 0 },
};

function job(status: string, overrides: object = {}): object {
  return { id: 'j1', kind: 'story_draft', status, queue_position: 2, error_code: null, error_detail: null, result: null, ...overrides };
}

describe('StoryWriter', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<StoryWriter>;
  let root: HTMLElement;
  let written: StoryProposal[];

  /** Lets `ms` go by, with what arrived in the meantime shown. */
  async function pass(ms: number): Promise<void> {
    await vi.advanceTimersByTimeAsync(ms);
    fixture.detectChanges();
  }

  const field = (): HTMLTextAreaElement | null => root.querySelector('textarea');
  const button = (): HTMLButtonElement | null => root.querySelector('button');
  const progress = (): string | undefined => root.querySelector('[data-testid="story-progress"]')?.textContent?.trim();
  const read = (): TestRequest => backend.expectOne('/api/v1/jobs/j1');

  function write(text: string): void {
    const area = field();
    if (area !== null) {
      area.value = text;
      area.dispatchEvent(new Event('input', { bubbles: true }));
    }
    fixture.detectChanges();
  }

  /** Presses the button and lets the server queue the job. Returns the body of the request. */
  async function ask(): Promise<unknown> {
    button()?.click();
    fixture.detectChanges();
    const request = backend.expectOne((candidate) => candidate.url.endsWith('/drafts'));
    request.flush(job('queued'), { status: 202, statusText: 'Accepted' });
    await pass(0);
    return request.request.body;
  }

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(StoryWriter);
    fixture.componentRef.setInput('idPrefix', 'entries-story');
    fixture.componentRef.setInput('label', 'story.entries.label');
    fixture.componentRef.setInput('hint', 'story.entries.hint');
    fixture.componentRef.setInput('action', 'story.entries.ask');
    fixture.componentRef.setInput('path', '/lore/drafts');
    fixture.componentRef.setInput('details', { book_id: 'w1' });
    fixture.componentRef.setInput('askable', false);
    fixture.componentRef.setInput('text', '');
    written = [];
    fixture.componentInstance.written.subscribe((proposal) => written.push(proposal));
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    backend.verify();
    vi.useRealTimers();
  });

  it('sends the description in the language of the interface, says where the job is and reports the proposal', async () => {
    expect(root.querySelector('label')?.htmlFor).toBe(field()?.id);
    expect(root.querySelector(`#${field()?.getAttribute('aria-describedby') ?? ''}`)?.textContent).toContain('la locanda');
    expect(button()?.disabled).toBe(true);
    write('  La locanda del porto.  ');
    fixture.componentRef.setInput('askable', true);
    fixture.detectChanges();
    expect(button()?.textContent?.trim()).toBe('Proponi le voci');
    expect(await ask()).toEqual({ description: 'La locanda del porto.', language: 'it', book_id: 'w1' });
    expect(progress()).toBe('In coda: posizione 2.');
    expect(field()?.disabled).toBe(true);

    await pass(JOB_POLL_MS);
    read().flush(job('running', { queue_position: 0 }));
    await pass(0);
    expect(progress()).toBe('Il modello sta scrivendo…');

    await pass(JOB_POLL_MS);
    read().flush(job('completed', { result: PROPOSAL }));
    await pass(0);
    expect(written).toEqual([PROPOSAL]);
    expect(progress()).toBeUndefined();
  });

  it('stops the job, and leaves the text and the focus where a new question starts', async () => {
    fixture.componentRef.setInput('askable', true);
    write('La locanda del porto.');
    await ask();
    expect(button()?.textContent?.trim()).toBe('Ferma');
    button()?.click();
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
    await pass(JOB_POLL_MS);

    expect(written).toEqual([]);
    expect(progress()).toBeUndefined();
    expect(field()?.value).toBe('La locanda del porto.');
    expect(document.activeElement).toBe(field());
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('keeps the focus on what takes the place of the pressed button, unless the user is elsewhere', async () => {
    fixture.componentRef.setInput('askable', true);
    fixture.detectChanges();
    const refuse = async (): Promise<void> => {
      await pass(JOB_POLL_MS);
      read().flush(job('failed', { error_code: 'INTERNAL', error_detail: 'Mondo non trovato.' }));
      await pass(0);
    };
    button()?.focus();
    await ask();
    expect(document.activeElement).toBe(button());
    expect(button()?.textContent?.trim()).toBe('Ferma');
    await refuse();
    expect(document.activeElement).toBe(field());

    const elsewhere = document.body.appendChild(document.createElement('input'));
    elsewhere.focus();
    await ask();
    expect(document.activeElement).toBe(elsewhere);
    await refuse();
    expect(document.activeElement).toBe(elsewhere);
    elsewhere.remove();
  });

  it('says that the model could not write, and lets the user ask again', async () => {
    fixture.componentRef.setInput('askable', true);
    // A route may take a request without a description, and the texts in another language.
    fixture.componentRef.setInput('path', '/scenarios/drafts');
    fixture.componentRef.setInput('details', { character_id: null });
    fixture.componentRef.setInput('language', 'fr');
    fixture.detectChanges();
    expect(await ask()).toEqual({ description: '', language: 'fr', character_id: null });
    await pass(JOB_POLL_MS);
    read().flush(job('failed', { error_code: 'STRUCTURED_OUTPUT_INVALID', error_detail: 'Serve almeno una voce.' }));
    await pass(0);
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Il modello non è riuscito a scrivere la proposta.');
    expect(written).toEqual([]);

    await ask();
    expect(root.querySelector('[role="alert"]')).toBeNull();
    fixture.destroy();
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
  });
});
