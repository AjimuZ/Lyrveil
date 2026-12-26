import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY } from '../../core/realtime/events-socket';
import { Resources } from '../resources/resources.model';
import { ResourcesStore } from '../resources/resources-store';
import { ModelDownloadsStore } from './model-downloads-store';
import { DownloadOverview } from './model-downloads.model';
import { TestSocket, download, downloadable, item, overview } from './model-downloads.testing';
import { ModelSettingsScreen } from './model-settings-screen';
import { ModelSettingsStore } from './model-settings-store';
import { ModelProfile, ModelSettings } from './model-settings.model';

function profile(id: string, overrides: Partial<ModelProfile> = {}): ModelProfile {
  return {
    id,
    display_name: `Profilo ${id}`,
    file: `${id}.gguf`,
    bytes: 6975879296,
    license: 'Apache-2.0',
    license_url: 'https://example.test/license',
    min_tier: 'reduced',
    custom: false,
    state: 'verified',
    download_command: null,
    template: 'mistral_v3_tekken',
    selectable: true,
    quality_evidence: null,
    ...overrides,
  };
}

function settings(active: string, overrides: Partial<ModelSettings> = {}): ModelSettings {
  return {
    tier: 'reduced',
    active: { text: active, image: 'img', realistic_image: 'foto' },
    image_quality: 'alta',
    text: [
      profile('piccolo'),
      profile('altro'),
      profile('grande', {
        min_tier: 'target',
        state: 'missing',
        selectable: false,
        download_command: '.\\scripts\\lyrveil.cmd models -Model grande',
      }),
    ],
    image: [
      profile('img', { file: 'img.safetensors', style: 'anime' }),
      profile('disegno', { file: 'disegno.safetensors', style: 'anime' }),
      profile('assente', { file: 'assente.safetensors', style: 'anime', state: 'missing', selectable: false }),
      profile('foto', {
        file: 'foto.safetensors',
        style: 'realistic',
        state: 'missing',
        selectable: false,
        download_command: '.\\scripts\\lyrveil.cmd models -Model foto',
      }),
      profile('ritratti', { file: 'ritratti.safetensors', style: 'realistic' }),
    ],
    local_files: [
      { kind: 'text', file: 'mio.gguf', bytes: 5 },
      { kind: 'image', file: 'mio.safetensors', bytes: 6 },
    ],
    launch: null,
    ...overrides,
  };
}

const DOWNLOAD = '/api/v1/settings/models/download';

/** The same files as `settings`: two text models and two image models are there, `grande` and `assente` are not. */
function files(overrides: Partial<DownloadOverview> = {}): DownloadOverview {
  const ready = { state: 'verified', present_bytes: 4 * 1024 ** 3 } as const;
  return overview({
    profiles: [
      downloadable('piccolo', { ...ready, default: true }),
      downloadable('altro', ready),
      downloadable('grande', { runs_here: false }),
      downloadable('img', { ...ready, kind: 'image' }),
      downloadable('disegno', { ...ready, kind: 'image' }),
      downloadable('assente', { kind: 'image' }),
      downloadable('orecchio', { kind: 'speech', task: 'transcription', bytes: 503 * 1024 ** 2 }),
      downloadable('voce', { ...ready, kind: 'speech', task: 'speech', bytes: 139 * 1024 ** 2 }),
      downloadable('occhio', { kind: 'vision', bytes: 446 * 1024 ** 2 }),
    ],
    ...overrides,
  });
}

function resources(state: string, model: Resources['model']): Resources {
  return {
    gpu: { state, label_key: null, desired_mode: 'llm', draining: false, blocked_reason: null, blocked_vram: null },
    vram: { device_name: 'Fake GPU', total_mib: 12282, used_mib: 5325, free_mib: 6957 },
    queue: {
      queued: 0,
      running: 0,
      by_mode: { llm: { queued: 0, running: 0 }, image: { queued: 0, running: 0 }, none: { queued: 0, running: 0 } },
    },
    model,
  };
}

describe('ModelSettingsScreen', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let socket: TestSocket;
  let backend: HttpTestingController;
  let fixture: ComponentFixture<ModelSettingsScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const card = (name: string): HTMLElement => {
    const found = [...root.querySelectorAll<HTMLElement>('li.profile')].find((item) =>
      item.querySelector('h3')?.textContent?.includes(name),
    );
    if (found === undefined) {
      throw new Error(`no card for ${name}`);
    }
    return found;
  };

  /** The button whose accessible name is `name`: its aria-label, or its text when it has none. */
  const button = (scope: Element, name: string): HTMLButtonElement => {
    const found = [...scope.querySelectorAll<HTMLButtonElement>('button')].find(
      (item) => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === name,
    );
    if (found === undefined) {
      throw new Error(`no button named ${name}`);
    }
    return found;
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

  beforeEach(async () => {
    socket = new TestSocket();
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => socket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(ModelSettingsScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne('/api/v1/settings/models').flush(settings('piccolo'));
    backend.expectOne(DOWNLOAD).flush(files());
    backend
      .expectOne('/api/v1/system/resources')
      .flush(resources('LLM_READY', { profile_id: 'piccolo', display_name: 'Profilo piccolo', level: 'A', context_size: 8192 }));
    await settle();
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('lists each profile with its size, licence, tier and state, and marks the recommended one', () => {
    const active = card('Profilo piccolo');
    expect(active.textContent).toContain('In uso');
    expect(active.textContent).toContain('Pronto');
    expect(active.textContent).toContain('Consigliato');
    expect(active.textContent).toContain('6,5 GB');
    expect(active.textContent).toContain('Licenza Apache-2.0');
    expect(active.textContent).toContain('Livello minimo: Ridotto');

    const missing = card('Profilo grande');
    expect(missing.textContent).toContain('Da scaricare');
    expect(missing.textContent).not.toContain('Consigliato');
    expect(missing.textContent).toContain('Serve un computer di livello Completo');
    // A model this computer cannot run is not offered for download either.
    expect(missing.querySelector('[aria-label^="Scarica"]')).toBeNull();
    expect(button(missing, 'Usa questo modello').disabled).toBe(true);
    expect(root.querySelector('.apply')).toBeNull();
  });

  it('says of a second image model what the size and the license do not say, and nothing of the others', async () => {
    void TestBed.inject(ModelSettingsStore).load();
    const second = profile('anima-aesthetic-v1.1', { display_name: 'Profilo Anima', file: null, style: 'anime' });
    backend
      .expectOne('/api/v1/settings/models')
      .flush(settings('piccolo', { image: [...settings('piccolo').image, second] }));
    await settle();

    expect(card('Profilo Anima').textContent).toContain('Solo per uso privato, non commerciale.');
    expect(card('Profilo Anima').textContent).toContain('Non è ancora stato provato su questo computer.');
    expect(card('Profilo Anima').textContent).not.toContain('Consigliato');
    expect(card('Profilo img').textContent).not.toContain('Non è ancora stato provato');
  });

  it('shows the profile in use with the runtime state in words and the context of the loaded model', () => {
    const hero = root.querySelector<HTMLElement>('.hero');
    const text = (hero?.textContent ?? '').replace(/\s+/g, ' ');
    expect(text).toContain('Profilo piccolo');
    expect(text).toContain('Pronto');
    expect(text).toContain('8192 token');
    const image = root.querySelectorAll<HTMLElement>('.hero')[1];
    expect(image?.textContent).toContain('Profilo img');
    expect(image?.textContent).toContain('In pausa');
    expect(image?.textContent).not.toContain('token');
  });

  it('labels Usa with the full action and the profile it chooses, and offers it only on profiles not in use', () => {
    const use = button(card('Profilo altro'), 'Usa questo modello');
    expect(use.textContent?.trim()).toBe('Usa');
    const described = root.querySelector(`#${use.getAttribute('aria-describedby') ?? 'none'}`);
    expect(described?.textContent?.trim()).toBe('Profilo altro');
    expect(card('Profilo piccolo').querySelector('button')).toBeNull();
    expect(card('Profilo img').querySelector('button')).toBeNull();
    const useImage = button(card('Profilo disegno'), 'Usa questo modello');
    const describedImage = root.querySelector(`#${useImage.getAttribute('aria-describedby') ?? 'none'}`);
    expect(describedImage?.textContent?.trim()).toBe('Profilo disegno');
    expect(useImage.disabled).toBe(false);
  });

  it('downloads a missing model: the license dialog, then the card and the state of the row', async () => {
    const offered = button(card('Profilo assente'), 'Scarica Profilo assente');
    expect(card('Profilo assente').querySelectorAll('.profile-actions button')).toHaveLength(1);
    offered.click();
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();
    expect(root.querySelector('dialog')?.open).toBe(true);
    expect(root.querySelector('dialog')?.textContent).toContain('Scaricare da Internet?');
    button(root, 'Accetto e scarico').click();
    const post = backend.expectOne(DOWNLOAD);
    expect(post.request.body).toEqual({ profiles: ['assente'], accept_licenses: true });
    const part = item('assente', { state: 'waiting' });
    post.flush(files({ download: download({ state: 'starting', profiles: [part] }) }));
    await settle();

    expect(root.querySelector('dialog')?.open).toBe(false);
    expect(document.activeElement?.id).toBe('models-download-title');
    expect(card('Profilo assente').textContent).toContain('In attesa');
    socket.tell(download({ profiles: [item('assente')] }));
    await settle();
    expect(card('Profilo assente').textContent).toContain('In download 25%');
    // The row waits with **Usa**, which the server does not accept yet.
    expect(button(card('Profilo assente'), 'Usa questo modello').disabled).toBe(true);
  });

  it('offers the two speech models with what each is for, and nothing to choose', async () => {
    const hearing = card('Profilo orecchio');
    expect(hearing.closest('section')?.textContent).toContain('Modelli per i vocali');
    expect(hearing.textContent).toContain('Capisce i tuoi messaggi vocali');
    expect(hearing.textContent).toContain('503 MB');
    expect(hearing.textContent).toContain('Licenza Apache-2.0');
    // Optional, so it does not warn.
    expect(hearing.querySelector('.state')?.classList).toContain('moving');
    const voice = card('Profilo voce');
    expect(voice.textContent).toContain('Dà ai personaggi una voce');
    expect(voice.textContent).toContain('Pronto');
    expect(voice.querySelector('button')).toBeNull();

    const buttons = [...hearing.querySelectorAll('button')];
    expect(buttons.map((one) => one.getAttribute('aria-label'))).toEqual(['Scarica Profilo orecchio']);
    buttons[0]?.click();
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();
    button(root, 'Accetto e scarico').click();
    const post = backend.expectOne(DOWNLOAD);
    expect(post.request.body).toEqual({ profiles: ['orecchio'], accept_licenses: true });
    post.flush(files({ download: download({ profiles: [item('orecchio')] }) }));
    await settle();
    expect(card('Profilo orecchio').textContent).toContain('In download 25%');
    expect(card('Profilo orecchio').querySelector('button')).toBeNull();
  });

  it('offers the model that reads pictures in a list of its own, with its license and download (T-MOD-11)', async () => {
    const reader = card('Profilo occhio');
    const section = reader.closest('section');
    expect(section?.querySelector('h2')?.textContent).toBe('Lettura delle immagini');
    const hint = section?.querySelector('.muted')?.textContent;
    expect(hint).toMatch(/^Facoltativo\. .+aspetto di un personaggio.+ sul processore/);
    expect([...(section?.querySelectorAll('h3') ?? [])].map((one) => one.textContent)).toEqual(['Profilo occhio']);
    expect(reader.textContent).toContain('446 MB');
    expect(reader.textContent).toContain('Da scaricare');
    const license = reader.querySelector('a');
    expect(license?.textContent).toBe('Licenza Apache-2.0');
    expect(license?.getAttribute('href')).toBe('https://example.test/occhio');
    // Optional, so it does not warn.
    expect(reader.querySelector('.state')?.classList).toContain('moving');
    // The voice list has the two speech models alone.
    expect(root.querySelectorAll('[aria-labelledby="models-speech-title"] li.profile')).toHaveLength(2);

    const buttons = [...reader.querySelectorAll('button')];
    expect(buttons.map((one) => one.getAttribute('aria-label'))).toEqual(['Scarica Profilo occhio']);
    buttons[0]?.click();
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();
    button(root, 'Accetto e scarico').click();
    const post = backend.expectOne(DOWNLOAD);
    expect(post.request.body).toEqual({ profiles: ['occhio'], accept_licenses: true });
    post.flush(files({ download: download({ profiles: [item('occhio')] }) }));
    await settle();
    expect(card('Profilo occhio').textContent).toContain('In download 25%');
    expect(card('Profilo occhio').querySelector('button')).toBeNull();
  });

  it('reads the settings again when a model arrives, so it can be chosen', async () => {
    socket.tell(download({ profiles: [item('assente')] }));
    backend.expectOne(DOWNLOAD).flush(files({ download: download({ profiles: [item('assente')] }) }));
    await settle();
    socket.tell(download({ state: 'completed', profiles: [item('assente', { state: 'ready' })] }));
    const arrived = files();
    backend.expectOne(DOWNLOAD).flush({
      ...arrived,
      profiles: arrived.profiles.map((one) => (one.id === 'assente' ? { ...one, state: 'verified' } : one)),
    });
    await settle();
    const now = settings('piccolo');
    backend.expectOne('/api/v1/settings/models').flush({
      ...now,
      image: now.image.map((one) => (one.id === 'assente' ? { ...one, state: 'verified', selectable: true } : one)),
    });
    await settle();
    expect(card('Profilo assente').textContent).toContain('Pronto');
    expect(button(card('Profilo assente'), 'Usa questo modello').disabled).toBe(false);
  });

  it('asks for the settings once when the two reads keep telling different states', async () => {
    socket.resync();
    // The memory of the card is read again too.
    backend
      .expectOne('/api/v1/system/resources')
      .flush(resources('LLM_READY', { profile_id: 'piccolo', display_name: 'Profilo piccolo', level: 'A', context_size: 8192 }));
    backend.expectOne(DOWNLOAD).flush(files({ profiles: [downloadable('altro')] }));
    await settle();
    backend.expectOne('/api/v1/settings/models').flush(settings('piccolo'));
    await settle();
    backend.expectNone('/api/v1/settings/models');
  });

  it('holds the other downloads while one is open, and says why', async () => {
    socket.tell(download({ profiles: [item('disegno')] }));
    backend.expectOne(DOWNLOAD).flush(files({ download: download({ profiles: [item('disegno')] }) }));
    await settle();
    const other = button(card('Profilo assente'), 'Scarica Profilo assente');
    expect(other.getAttribute('aria-disabled')).toBe('true');
    const reason = root.querySelector(`#${other.getAttribute('aria-describedby') ?? 'none'}`);
    expect(reason?.textContent).toContain('aspetta la fine di questo download');
    other.click();
    backend.expectNone(DOWNLOAD);
    expect(root.querySelector('dialog')?.open).toBe(false);
  });

  it('chooses an image profile, which has nothing to apply', async () => {
    button(card('Profilo disegno'), 'Usa questo modello').click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ images_profile_id: 'disegno' });
    patch.flush(settings('piccolo', { active: { text: 'piccolo', image: 'disegno', realistic_image: 'foto' } }));
    await settle();
    // Another model is needed now, so what the app offers to download is read again.
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();

    expect(card('Profilo disegno').textContent).toContain('In uso');
    expect(card('Profilo img').textContent).not.toContain('In uso');
    expect(root.querySelector('.apply')).toBeNull();
  });

  it('lists the models of each style apart, and says that the realistic one in use still needs its file', async () => {
    const list = (slot: string): string[] =>
      [...root.querySelectorAll(`[aria-labelledby="models-${slot}-title"] .profile-name`)].map((item) => item.textContent ?? '');
    expect(root.querySelector('#models-anime-title')?.textContent).toBe('Modello per immagini anime');
    expect(root.querySelector('#models-realistic-title')?.textContent).toBe('Modello per immagini realistiche');
    expect(list('anime')).toEqual(['Profilo img', 'Profilo disegno', 'Profilo assente']);
    expect(list('realistic')).toEqual(['Profilo foto', 'Profilo ritratti']);

    const hero = root.querySelectorAll<HTMLElement>('.hero')[2];
    expect(hero?.textContent).toContain('Profilo foto');
    expect(hero?.textContent).toContain('Scelto');
    expect(hero?.textContent).toContain('Da scaricare');
    expect(hero?.textContent).not.toContain('In uso');
    const missing = card('Profilo foto');
    expect(missing.textContent).toContain('Scelto');
    expect(button(missing, 'Scarica Profilo foto').textContent).toContain('Scarica');

    button(card('Profilo ritratti'), 'Usa questo modello').click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.body).toEqual({ images_realistic_profile_id: 'ritratti' });
    patch.flush(settings('piccolo', { active: { text: 'piccolo', image: 'img', realistic_image: 'ritratti' } }));
    await settle();
    // Another model is needed now, so what is offered for download is read again.
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();
    expect(card('Profilo ritratti').textContent).toContain('In uso');
    expect(card('Profilo img').textContent).toContain('In uso');
    expect(card('Profilo foto').textContent).not.toContain('Scelto');
  });

  it('shows the quality of the next images, changes it and ignores the one already chosen', async () => {
    const group = root.querySelector('[aria-labelledby="models-quality-title"]') as HTMLElement;
    const high = button(group, 'Alta');
    const fast = button(group, 'Rapida');
    const hint = (): string => root.querySelector('#models-quality-hint')?.textContent ?? '';
    expect(root.querySelector('#models-quality-title')?.textContent).toBe('Qualità immagini');
    expect([high.getAttribute('aria-pressed'), fast.getAttribute('aria-pressed')]).toEqual(['true', 'false']);
    expect(hint()).toContain('più grande e con più dettagli');
    expect(hint()).toContain('Rigenera tiene il modello e la qualità');

    high.click();
    backend.expectNone('/api/v1/settings/models');

    fast.click();
    fast.click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ images_quality: 'rapida' });
    patch.flush(settings('piccolo', { image_quality: 'rapida' }));
    await settle();

    expect([high.getAttribute('aria-pressed'), fast.getAttribute('aria-pressed')]).toEqual(['false', 'true']);
    expect(hint()).toContain('più piccola, in meno tempo');
    expect(root.querySelector('.apply')).toBeNull();
  });

  it('changes the quality while a file is being registered, which goes on holding the other actions', async () => {
    const form = root.querySelector('form') as HTMLFormElement;
    button(form, 'Registra file').click();
    await settle();
    backend
      .expectOne('/api/v1/settings/models/custom')
      .flush({ id: 'j2', kind: 'maintenance', status: 'queued', queue_position: 3 });
    await settle();
    backend.expectOne('/api/v1/jobs/j2').flush({ id: 'j2', status: 'queued', error_code: null, error_detail: null });
    await settle();

    const fast = button(root, 'Rapida');
    expect(fast.hasAttribute('aria-disabled')).toBe(false);
    fast.click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.body).toEqual({ images_quality: 'rapida' });
    fixture.detectChanges();
    expect(fast.getAttribute('aria-disabled')).toBe('true');
    patch.flush(settings('piccolo', { image_quality: 'rapida' }));
    await settle();

    expect(fast.getAttribute('aria-pressed')).toBe('true');
    expect(fast.hasAttribute('aria-disabled')).toBe(false);
    expect(button(form, 'Registra file').disabled).toBe(true);
    expect(button(card('Profilo disegno'), 'Usa questo modello').disabled).toBe(true);
  });

  it('releases the shared stores when it goes', () => {
    const release = vi.spyOn(TestBed.inject(ResourcesStore), 'release');
    const releaseDownloads = vi.spyOn(TestBed.inject(ModelDownloadsStore), 'release');
    fixture.destroy();
    expect(release).toHaveBeenCalledTimes(1);
    expect(releaseDownloads).toHaveBeenCalledTimes(1);
  });

  it('chooses a profile, then shows Applica ora, which queues the reload', async () => {
    button(card('Profilo altro'), 'Usa questo modello').click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ llm_profile_id: 'altro' });
    patch.flush(settings('altro'));
    await settle();
    backend.expectOne(DOWNLOAD).flush(files());
    await settle();

    expect(card('Profilo altro').textContent).toContain('In uso');
    button(root, 'Applica ora').click();
    await settle();
    const apply = backend.expectOne('/api/v1/settings/models/apply');
    expect(apply.request.method).toBe('POST');
    apply.flush({ id: 'j1', kind: 'maintenance', status: 'queued', queue_position: 1 });
    await settle();
    backend.expectOne('/api/v1/jobs/j1').flush({ id: 'j1', status: 'queued', error_code: null, error_detail: null });
    await settle();

    expect(root.textContent).toContain('In coda: il modello si ricarica dopo la risposta in corso.');
  });

  it('registers a checkpoint with the style it draws', async () => {
    const form = root.querySelector('form') as HTMLFormElement;
    const pick = (id: string, value: string): void => {
      const select = form.querySelector(`#${id}`) as HTMLSelectElement;
      select.value = value;
      select.dispatchEvent(new Event('change'));
    };
    expect(form.querySelector('#models-local-style')).toBeNull();
    pick('models-local-kind', 'image');
    await settle();
    expect(form.querySelector('#models-local-template')).toBeNull();
    pick('models-local-style', 'realistic');
    button(form, 'Registra file').click();
    await settle();

    const request = backend.expectOne('/api/v1/settings/models/custom');
    expect(request.request.body).toEqual({ kind: 'image', file: 'mio.safetensors', style: 'realistic' });
    request.flush({ code: 'CONFLICT', detail: 'Già registrato.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Già registrato.');
  });

  it('registers an unregistered file of the text folder with the chosen prompt format', async () => {
    const form = root.querySelector('form') as HTMLFormElement;
    (form.querySelector('#models-local-template') as HTMLSelectElement).value = 'chatml';
    form.querySelector('#models-local-template')?.dispatchEvent(new Event('change'));
    button(form, 'Registra file').click();
    await settle();

    const request = backend.expectOne('/api/v1/settings/models/custom');
    expect(request.request.body).toEqual({ kind: 'text', file: 'mio.gguf', template: 'chatml' });
    request.flush({ id: 'j2', kind: 'maintenance', status: 'queued', queue_position: 1 });
    await settle();
    backend.expectOne('/api/v1/jobs/j2').flush({ id: 'j2', status: 'running', error_code: null, error_detail: null });
    await settle();
    expect(root.textContent).toContain('Sto controllando il file…');
  });
});
