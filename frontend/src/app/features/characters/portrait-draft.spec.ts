import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { MAX_LOST_READS } from '../../core/jobs/job-follower';
import { Character } from '../chats/chats.model';
import { MAX_UPLOAD_BYTES } from './asset.model';
import { emptyModel } from './card-form';
import { CharactersStore } from './characters-store';
import {
  MAX_PORTRAITS,
  NO_PORTRAITS,
  OWN_IMAGE,
  PORTRAIT_POLL_MS,
  PortraitDraft,
  portraitLook,
} from './portrait-draft';

const CARD = { identity: { first_name: 'Dario', age: 34 } };
const CREATED = { id: 'c1', avatar_url: null } as unknown as Character;

/** The job `id` of a portrait, in `status`. */
function job(id: string, status: string, overrides: object = {}) {
  return { id, kind: 'image_request', status, stage: 'render', queue_position: 1, error_detail: null, ...overrides };
}

describe('PortraitDraft (T-CHR-19)', () => {
  let backend: HttpTestingController;
  let portraits: PortraitDraft;

  const read = (id: string): TestRequest => backend.expectOne(`/api/v1/jobs/${id}`);
  const removed = (id: string): TestRequest =>
    backend.expectOne((r) => r.method === 'DELETE' && r.url === `/api/v1/characters/portraits/${id}`);
  /** Lets the pending promises finish, without a poll. */
  const arrive = (): Promise<unknown> => vi.advanceTimersByTimeAsync(0);
  const poll = (): Promise<unknown> => vi.advanceTimersByTimeAsync(PORTRAIT_POLL_MS);

  /** Draws the portrait `id` of the look `look` and returns what `draw` answered. */
  async function drawn(id: string, look = 'rosso', from: string | null = null) {
    const answer = portraits.draw(CARD, look, from);
    backend.expectOne('/api/v1/characters/portraits').flush(job(id, 'queued'));
    await poll();
    read(id).flush(job(id, 'completed'));
    return answer;
  }

  beforeEach(() => {
    vi.useFakeTimers();
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:own') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    TestBed.configureTestingModule({
      providers: [PortraitDraft, provideApi(), provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
    portraits = TestBed.inject(PortraitDraft);
  });

  afterEach(() => {
    backend.verify();
    vi.useRealTimers();
  });

  it('follows a portrait to its end and chooses it', async () => {
    const answer = portraits.draw(CARD, 'rosso', 'j1');
    const asked = backend.expectOne('/api/v1/characters/portraits');
    expect(asked.request.body).toEqual({ card: CARD, draft_job_id: 'j1' });
    expect(portraits.busy()).toBe(true);
    // One portrait at a time.
    expect(await portraits.draw(CARD, 'rosso', 'j1')).toBeNull();
    asked.flush(job('p1', 'queued'));
    await poll();
    read('p1').flush(job('p1', 'running'));
    await arrive();
    expect(portraits.progress()).toMatchObject({ status: 'running', stage: 'render' });
    expect(portraits.state().running).toEqual({ jobId: 'p1', look: 'rosso', from: 'j1' });
    await poll();
    read('p1').flush(job('p1', 'completed'));

    expect(await answer).toEqual({ jobId: 'p1', look: 'rosso', from: 'j1' });
    expect(portraits.state()).toEqual({ ...NO_PORTRAITS, drawn: [{ jobId: 'p1', look: 'rosso' }], chosen: 'p1' });
    expect(portraits.chosenLook()).toBe('rosso');
    expect(portraits.busy()).toBe(false);
  });

  it('waits through a few reads without an answer, and gives up when they go on', async () => {
    const answer = portraits.draw(CARD, 'rosso', null);
    backend.expectOne('/api/v1/characters/portraits').flush(job('p1', 'queued'));
    for (let lost = 1; lost < MAX_LOST_READS; lost++) {
      await poll();
      read('p1').error(new ProgressEvent('error'));
      await arrive();
      expect(portraits.busy()).toBe(true);
    }
    // An answer starts the count again.
    await poll();
    read('p1').flush(job('p1', 'running'));
    for (let lost = 1; lost <= MAX_LOST_READS; lost++) {
      await arrive();
      await poll();
      read('p1').error(new ProgressEvent('error'));
    }
    expect(await answer).toBeNull();
    expect(portraits.failure()).not.toBeNull();
    expect(portraits.busy()).toBe(false);
  });

  it('keeps the six newest and the one on show', async () => {
    for (let n = 1; n <= MAX_PORTRAITS; n++) {
      await drawn(`p${n}`);
    }
    portraits.choose('p1');
    await drawn('p7');
    removed('p2').flush(null);
    expect(portraits.state().drawn.map(({ jobId }) => jobId)).toEqual(['p1', 'p3', 'p4', 'p5', 'p6', 'p7']);
    expect(portraits.state().chosen).toBe('p7');
  });

  it('removes on the server a portrait that was cancelled, also while its request is on the way', async () => {
    const first = portraits.draw(CARD, 'rosso', null);
    const asked = backend.expectOne('/api/v1/characters/portraits');
    portraits.cancel();
    asked.flush(job('p1', 'queued'));
    expect(await first).toBeNull();
    removed('p1').flush(null);

    void portraits.draw(CARD, 'rosso', null);
    backend.expectOne('/api/v1/characters/portraits').flush(job('p2', 'queued'));
    await arrive();
    portraits.cancel();
    removed('p2').flush(null);
    await poll();
    expect(portraits.busy()).toBe(false);
    expect(portraits.failure()).toBeNull();
  });

  it('takes an image of the user in place of a portrait and sends it once the character exists', async () => {
    await drawn('p1');
    portraits.takeFile(new File(['x'], 'note.txt', { type: 'text/plain' }));
    expect(portraits.failure()).toContain('PNG');
    expect(portraits.chosenJob()).toBe('p1');
    const large = new File(['x'], 'foto.png', { type: 'image/png' });
    Object.defineProperty(large, 'size', { value: MAX_UPLOAD_BYTES + 1 });
    portraits.takeFile(large);
    expect(portraits.state().chosen).toBe('p1');

    portraits.takeFile(new File(['x'], 'foto.png', { type: 'image/png' }));
    expect(portraits.failure()).toBeNull();
    expect(portraits.state().chosen).toBe(OWN_IMAGE);
    expect(portraits.chosenJob()).toBeNull();
    const done = portraits.handOver(CREATED);
    removed('p1').flush(null);
    const sent = backend.expectOne('/api/v1/characters/c1/assets');
    sent.flush({ code: 'UNSUPPORTED_MEDIA' }, { status: 415, statusText: 'Unsupported Media Type' });
    await done;
    expect(portraits.own()).toBeNull();
    // The character is saved all the same, and its screen says that the picture is missing.
    const store = TestBed.inject(CharactersStore);
    expect(store.takeMissingPicture('c1')).toBe(true);
    expect(store.takeMissingPicture('c1')).toBe(false);
  });

  it('asks for an avatar when the character is saved before its only portrait is ready', async () => {
    void portraits.draw(CARD, 'rosso', null);
    backend.expectOne('/api/v1/characters/portraits').flush(job('p1', 'queued'));
    await arrive();
    const done = portraits.handOver(CREATED);
    removed('p1').flush(null);
    backend.expectOne('/api/v1/characters/c1/assets/generate').flush({ job: job('a1', 'queued') });
    await done;
    expect(TestBed.inject(CharactersStore).avatarJob('c1')).toBe('a1');
  });

  it('says so when the server no longer had the chosen portrait', async () => {
    await drawn('p1');
    await portraits.handOver(CREATED);
    expect(TestBed.inject(CharactersStore).takeMissingPicture('c1')).toBe(true);
  });

  it('takes back what the browser kept, with the newest portrait in place of an image it could not keep', async () => {
    const kept = [
      { jobId: 'p1', look: 'rosso' },
      { jobId: 'p2', look: 'nero' },
      { jobId: 'p3', look: 'nero' },
    ];
    const restored = portraits.restore({ ...NO_PORTRAITS, drawn: kept, chosen: OWN_IMAGE });
    read('p1').flush(job('p1', 'completed'));
    // One that cannot be asked about stays; one that is gone goes.
    read('p2').error(new ProgressEvent('error'));
    read('p3').flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await restored;
    expect(portraits.state()).toEqual({ drawn: kept.slice(0, 2), chosen: 'p2', running: null, ownLost: true });
    expect(await portraits.resume()).toBeNull();
  });

  it('remembers that the image of the user went with the page, until there is another picture', async () => {
    await portraits.restore({ ...NO_PORTRAITS, chosen: OWN_IMAGE });
    expect(portraits.state()).toEqual({ ...NO_PORTRAITS, ownLost: true });
    // The page is left once more.
    await portraits.restore(portraits.state());
    expect(portraits.state().ownLost).toBe(true);
    await portraits.handOver(CREATED);
    expect(TestBed.inject(CharactersStore).takeMissingPicture('c1')).toBe(true);

    await portraits.restore({ ...NO_PORTRAITS, chosen: OWN_IMAGE });
    portraits.takeFile(new File(['x'], 'foto.png', { type: 'image/png' }));
    expect(portraits.state().ownLost).toBe(false);
    await portraits.restore({ ...NO_PORTRAITS, chosen: OWN_IMAGE });
    await drawn('p1');
    expect(portraits.state().ownLost).toBe(false);
  });

  it('compares the looks by what a portrait shows', () => {
    const model = emptyModel();
    const look = portraitLook(model);
    const { visual } = model;
    expect(portraitLook({ ...model, visual: { ...visual, lockedFields: ['hair'], baseSeed: '7' } })).toBe(look);
    expect(portraitLook({ ...model, visual: { ...visual, hair: 'Capelli neri.' } })).not.toBe(look);
    expect(portraitLook({ ...model, identity: { ...model.identity, age: '60' } })).not.toBe(look);
  });
});
