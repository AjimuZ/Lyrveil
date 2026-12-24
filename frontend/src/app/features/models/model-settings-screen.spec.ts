import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { Resources } from '../resources/resources.model';
import { ResourcesStore } from '../resources/resources-store';
import { ModelSettingsScreen } from './model-settings-screen';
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
    active: { text: active, image: 'img' },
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
      profile('img', { file: 'img.safetensors' }),
      profile('disegno', { file: 'disegno.safetensors' }),
      profile('assente', { file: 'assente.safetensors', state: 'missing', selectable: false }),
    ],
    local_files: [{ kind: 'text', file: 'mio.gguf', bytes: 5 }],
    launch: null,
    ...overrides,
  };
}

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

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

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(ModelSettingsScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne('/api/v1/settings/models').flush(settings('piccolo'));
    backend
      .expectOne('/api/v1/system/resources')
      .flush(resources('LLM_READY', { profile_id: 'piccolo', display_name: 'Profilo piccolo', level: 'A', context_size: 8192 }));
    await settle();
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('lists each profile with its size, licence, tier and state, and the download command of a missing one', () => {
    const active = card('Profilo piccolo');
    expect(active.textContent).toContain('In uso');
    expect(active.textContent).toContain('Verificato');
    expect(active.textContent).toContain('6,5 GB');
    expect(active.textContent).toContain('Licenza Apache-2.0');
    expect(active.textContent).toContain('Livello minimo: Ridotto');

    const missing = card('Profilo grande');
    expect(missing.textContent).toContain('Da scaricare');
    expect(missing.textContent).toContain('.\\scripts\\lyrveil.cmd models -Model grande');
    expect(missing.textContent).toContain('Serve un computer di livello Completo');
    expect(button(missing, 'Usa questo modello').disabled).toBe(true);
    expect(root.querySelector('.apply')).toBeNull();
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
    expect(button(card('Profilo assente'), 'Usa questo modello').disabled).toBe(true);
  });

  it('chooses an image profile, which has nothing to apply', async () => {
    button(card('Profilo disegno'), 'Usa questo modello').click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ images_profile_id: 'disegno' });
    patch.flush(settings('piccolo', { active: { text: 'piccolo', image: 'disegno' } }));
    await settle();

    expect(card('Profilo disegno').textContent).toContain('In uso');
    expect(card('Profilo img').textContent).not.toContain('In uso');
    expect(root.querySelector('.apply')).toBeNull();
  });

  it('shows the quality of the next images, changes it and ignores the one already chosen', async () => {
    const group = root.querySelector('[aria-labelledby="models-quality-title"]') as HTMLElement;
    const high = button(group, 'Alta');
    const fast = button(group, 'Rapida');
    const hint = (): string => root.querySelector('#models-quality-hint')?.textContent ?? '';
    expect(root.querySelector('#models-quality-title')?.textContent).toBe('Qualità immagini');
    expect([high.getAttribute('aria-pressed'), fast.getAttribute('aria-pressed')]).toEqual(['true', 'false']);
    expect(hint()).toContain('Due passate');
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
    expect(hint()).toContain('Una passata');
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

  it('releases the resources store when it goes', () => {
    const release = vi.spyOn(TestBed.inject(ResourcesStore), 'release');
    fixture.destroy();
    expect(release).toHaveBeenCalledTimes(1);
  });

  it('chooses a profile, then shows Applica ora, which queues the reload', async () => {
    button(card('Profilo altro'), 'Usa questo modello').click();
    const patch = backend.expectOne('/api/v1/settings/models');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ llm_profile_id: 'altro' });
    patch.flush(settings('altro'));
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
