import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { SoundEffects } from '../../core/audio/sound-effects';
import { LanguageSwitch } from '../../core/i18n/language-switch';
import { TextSize } from '../../core/shell/text-size';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { downloadable, overview } from '../models/model-downloads.testing';
import { ModelDownloadsStore } from '../models/model-downloads-store';
import { ModelProfile, ModelSettings } from '../models/model-settings.model';
import { Persona } from '../personas/persona.model';
import { Resources } from '../resources/resources.model';
import { ResourcesStore } from '../resources/resources-store';
import { SettingsScreen } from './settings-screen';

function persona(id: string, overrides: Partial<Persona> = {}): Persona {
  return {
    id,
    name: `Persona ${id}`,
    grammatical_gender: 'non_indicato',
    age: null,
    appearance: '',
    about: '',
    is_default: false,
    status: 'active',
    conversation_count: 0,
    created_at: '2026-11-27T10:00:00.000Z',
    updated_at: '2026-11-27T10:00:00.000Z',
    ...overrides,
  };
}

function profile(id: string, displayName: string): ModelProfile {
  return {
    id,
    display_name: displayName,
    file: `${id}.gguf`,
    bytes: 1,
    license: null,
    license_url: null,
    min_tier: 'reduced',
    custom: false,
    state: 'verified',
    selectable: true,
    download_command: null,
  };
}

const MODELS: ModelSettings = {
  tier: 'reduced',
  active: { text: 'testo-b', image: 'img-a', realistic_image: 'foto-a' },
  image_quality: 'alta',
  text: [profile('testo-a', 'Testo A'), profile('testo-b', 'Testo B')],
  image: [profile('img-a', 'Immagini A')],
  local_files: [],
  launch: null,
};

const RESOURCES: Resources = {
  gpu: { state: 'LLM_READY', label_key: null, desired_mode: 'llm', draining: false, blocked_reason: null, blocked_vram: null },
  vram: { device_name: 'Fake GPU', total_mib: 12282, used_mib: 5325, free_mib: 6957 },
  queue: {
    queued: 0,
    running: 0,
    by_mode: { llm: { queued: 0, running: 0 }, image: { queued: 0, running: 0 }, none: { queued: 0, running: 0 } },
  },
  model: null,
};

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

const at = (url: string) => (request: { url: string; method: string }) => request.url === `/api/v1${url}`;

describe('SettingsScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<SettingsScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const text = (): string => (root.textContent ?? '').replace(/\s+/g, ' ');
  const link = (href: string): HTMLAnchorElement | null => root.querySelector(`a[href="${href}"]`);
  const switchNamed = (labelId: string): HTMLInputElement => {
    const found = root.querySelector<HTMLInputElement>(`input[role="switch"][aria-labelledby="${labelId}"]`);
    if (found === null) {
      throw new Error(`no switch ${labelId}`);
    }
    return found;
  };
  const diagnosticSwitch = (): HTMLInputElement => switchNamed('settings-diagnostic');
  const realTimeSwitch = (): HTMLInputElement => switchNamed('settings-real-time');
  const proactiveSwitch = (): HTMLInputElement => switchNamed('settings-proactive');
  const capMenu = (): HTMLSelectElement => {
    const found = root.querySelector<HTMLSelectElement>('select#settings-proactive-cap');
    if (found === null) {
      throw new Error('no daily maximum');
    }
    return found;
  };
  const photoSwitch = (): HTMLInputElement => switchNamed('settings-photo-requests');

  const VOICE = { enabled: true, replies: 'mirror', transcription_ready: false, speech_ready: false };
  const SPEECH = [
    downloadable('ascolta', { kind: 'speech', task: 'transcription' }),
    downloadable('parla', { kind: 'speech', task: 'speech' }),
  ];

  /** Starts the screen and answers its six reads; `answers` replaces the default answer of a read. */
  async function open(answers: { settings?: (request: TestRequest) => void; personas?: (request: TestRequest) => void } = {}) {
    fixture = TestBed.createComponent(SettingsScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    const settings = backend.expectOne(at('/settings'));
    (answers.settings ?? ((request) => request.flush({ 'app.diagnostic_mode': false })))(settings);
    backend.expectOne(at('/settings/models')).flush(MODELS);
    const personas = backend.expectOne(at('/personas'));
    expect(personas.request.params.get('status')).toBe('active');
    (
      answers.personas ??
      ((request) =>
        request.flush({ items: [persona('a', { name: 'Ben', is_default: true, grammatical_gender: 'maschile' }), persona('b')] }))
    )(personas);
    backend.expectOne(at('/system/resources')).flush(RESOURCES);
    backend.expectOne(at('/settings/models/download')).flush(overview({ profiles: [] }));
    backend.expectOne(at('/voice')).flush(VOICE);
    await settle();
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('shows the default persona and links to Le tue persone', async () => {
    await open();
    const card = root.querySelector('section[aria-label="Persona predefinita"]');
    expect(card?.textContent).toContain('Ben');
    expect(card?.textContent).toContain('Predefinita');
    expect(card?.textContent).toContain('Si rivolgono a te al maschile');
    expect(card?.textContent).not.toContain('Persona b');
    expect(card?.querySelector('ob-avatar')?.textContent?.trim()).toBe('B');
    expect(link('/settings/personas')?.textContent).toContain('Le tue persone');
  });

  it('links to Microfono dal telefono without reading its state', async () => {
    await open();
    expect(link('/settings/phone')?.textContent).toContain('Microfono dal telefono');
    expect(link('/settings/phone')?.textContent).toContain('Indirizzo sicuro e certificato');
    backend.expectNone(at('/lan'));
  });

  it('links to Modelli AI with the active models, to Risorse AI with the card memory, and to Dati e backup', async () => {
    await open();
    // **Messaggi vocali** has a link to the same page.
    const models = root.querySelector('section[aria-labelledby="settings-ai"] a[href="/settings/models"]');
    expect(models?.textContent).toContain('Modelli AI');
    expect(models?.textContent).toContain('Testo B · Immagini A');
    expect(link('/settings/resources')?.textContent).toContain('Risorse AI');
    expect(link('/settings/resources')?.textContent).toContain('Tutto in locale · scheda video');
    expect(link('/settings/resources')?.querySelector('.nowrap')?.textContent).toBe('5,2 di 12 GB');
    expect(link('/settings/data')?.textContent).toContain('Dati e backup');
    expect(link('/settings/data')?.textContent).toContain('Fai un backup e vedi quelli conservati');
  });

  it('offers Italiano and English for the interface language and draws no setting the API lacks', async () => {
    await open();
    const menu = root.querySelector<HTMLSelectElement>('select#settings-language');
    expect(root.querySelector('label[for="settings-language"]')?.textContent?.trim()).toBe("Lingua dell'interfaccia");
    expect(menu?.getAttribute('aria-describedby')).toBe('settings-language-hint');
    expect([...(menu?.options ?? [])].map((option) => [option.value, option.lang, option.textContent?.trim()])).toEqual([
      ['it', 'it', 'Italiano'],
      ['en', 'en', 'English'],
    ]);
    expect(menu?.value).toBe('it');
    expect(root.querySelectorAll('input, select, textarea')).toHaveLength(11);
    for (const missing of ['Fuso orario', 'Lingua predefinita dei personaggi', 'Avviso iniziale', 'Info']) {
      expect(text()).not.toContain(missing);
    }
  });

  it('hands a new language to LanguageSwitch, and ignores choosing the language in use', async () => {
    const change = vi.spyOn(TestBed.inject(LanguageSwitch), 'change').mockReturnValue(true);
    await open();
    const menu = root.querySelector<HTMLSelectElement>('select#settings-language');
    if (menu === null) {
      throw new Error('no language menu');
    }
    menu.value = 'it';
    menu.dispatchEvent(new Event('change'));
    expect(change).not.toHaveBeenCalled();
    menu.value = 'en';
    menu.dispatchEvent(new Event('change'));
    expect(change).toHaveBeenCalledWith('en');
    await settle();
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('puts the menu back and says so when the browser refuses to store the language', async () => {
    vi.spyOn(TestBed.inject(LanguageSwitch), 'change').mockReturnValue(false);
    await open();
    const menu = root.querySelector<HTMLSelectElement>('select#settings-language');
    if (menu === null) {
      throw new Error('no language menu');
    }
    menu.value = 'en';
    menu.dispatchEvent(new Event('change'));
    await settle();
    expect(menu.value).toBe('it');
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Il browser non ha salvato la scelta');
  });

  it('changes the size of the messages at once, and says when the browser does not keep it (P25.17)', async () => {
    const choose = vi.spyOn(TestBed.inject(TextSize), 'choose').mockReturnValueOnce(true).mockReturnValueOnce(false);
    await open();
    const menu = root.querySelector<HTMLSelectElement>('select#settings-text-size');
    if (menu === null) {
      throw new Error('no text size menu');
    }
    expect(root.querySelector('label[for="settings-text-size"]')?.textContent?.trim()).toBe('Dimensione dei messaggi');
    expect([...menu.options].map((option) => option.textContent?.trim())).toEqual(['Piccola', 'Normale', 'Grande', 'Molto grande']);
    expect(menu.value).toBe('normal');
    expect(root.querySelector('.sample')?.textContent).toContain('Ci sentiamo stasera?');

    menu.value = 'larger';
    menu.dispatchEvent(new Event('change'));
    await settle();
    expect(choose).toHaveBeenLastCalledWith('larger');
    expect(root.querySelector('[role="alert"]')).toBeNull();

    menu.value = 'small';
    menu.dispatchEvent(new Event('change'));
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('vale finché non ricarichi la pagina');
  });

  it('switches the sound effects of this browser and lets the user hear them, without a request (T-SND-04)', async () => {
    const effects = TestBed.inject(SoundEffects);
    const sample = vi.spyOn(effects, 'sample');
    await open();
    const volumeMenu = (): HTMLSelectElement | null => root.querySelector('select#settings-sound-volume');
    const button = (): HTMLButtonElement | undefined =>
      [...root.querySelectorAll('button')].find((found) => found.textContent?.trim() === 'Prova i suoni');
    const toggle = switchNamed('settings-sounds');
    expect(root.querySelector('#settings-sounds')?.textContent).toBe('Effetti sonori');
    expect([toggle.checked, toggle.disabled, volumeMenu()?.value]).toEqual([true, false, 'normal']);
    button()?.click();
    expect(sample).toHaveBeenCalledOnce();

    toggle.click();
    await settle();
    expect([effects.on(), volumeMenu(), button()]).toEqual([false, null, undefined]);
    expect(sample).toHaveBeenCalledOnce();
    toggle.click();
    await settle();
    expect(sample).toHaveBeenCalledTimes(2);

    const menu = volumeMenu();
    if (menu === null) {
      throw new Error('no volume menu');
    }
    expect([...menu.options].map((option) => option.textContent?.trim())).toEqual(['Basso', 'Normale', 'Alto']);
    menu.value = 'low';
    menu.dispatchEvent(new Event('change'));
    await settle();
    expect([effects.volume(), sample.mock.calls.length, root.querySelector('[role="alert"]')]).toEqual(['low', 3, null]);

    vi.spyOn(effects, 'turn').mockReturnValue(false);
    toggle.click();
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('vale finché non ricarichi la pagina');
  });

  it('shows real time on by default and turns it off with PATCH /settings (ADR 0061)', async () => {
    await open();
    const toggle = realTimeSwitch();
    expect(root.querySelector('#settings-real-time')?.textContent).toBe('Tempo reale');
    expect(toggle.checked).toBe(true);
    expect(toggle.disabled).toBe(false);

    toggle.click();
    fixture.detectChanges();
    const patch = backend.expectOne(at('/settings'));
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'chat.real_time': false });
    patch.flush({ 'app.diagnostic_mode': false, 'chat.real_time': false });
    await settle();
    expect(toggle.checked).toBe(false);
    expect(diagnosticSwitch().checked).toBe(false);
  });

  it('lets characters write first with PATCH /settings, and offers the daily maximum only while they may (ADR 0086)', async () => {
    await open();
    const toggle = proactiveSwitch();
    expect(root.querySelector('#settings-proactive')?.textContent).toBe('Messaggi spontanei');
    expect(toggle.checked).toBe(false);
    expect(toggle.disabled).toBe(false);
    expect(root.querySelector('#settings-proactive-cap')).toBeNull();

    toggle.click();
    const patch = backend.expectOne(at('/settings'));
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'proactive.enabled': true });
    patch.flush({ 'app.diagnostic_mode': false, 'proactive.enabled': true, 'proactive.max_per_day_global': 6 });
    await settle();
    expect(toggle.checked).toBe(true);

    expect(root.querySelector('label[for="settings-proactive-cap"]')?.textContent?.trim()).toBe('Massimo al giorno');
    expect([...capMenu().options].map((option) => option.value)).toEqual(
      Array.from({ length: 24 }, (_, index) => String(index + 1)),
    );
    expect(capMenu().value).toBe('6');
    capMenu().value = '2';
    capMenu().dispatchEvent(new Event('change'));
    const change = backend.expectOne(at('/settings'));
    expect(change.request.body).toEqual({ 'proactive.max_per_day_global': 2 });
    change.flush({ 'app.diagnostic_mode': false, 'proactive.enabled': true, 'proactive.max_per_day_global': 2 });
    await settle();
    expect(capMenu().value).toBe('2');
  });

  it('puts the daily maximum back and says why when the change fails', async () => {
    await open({
      settings: (request) =>
        request.flush({ 'app.diagnostic_mode': false, 'proactive.enabled': true, 'proactive.max_per_day_global': 4 }),
    });
    expect(proactiveSwitch().checked).toBe(true);
    expect(capMenu().value).toBe('4');
    capMenu().value = '9';
    capMenu().dispatchEvent(new Event('change'));
    backend.expectOne(at('/settings')).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(capMenu().value).toBe('4');
    expect(root.querySelector('[role="alert"]')).not.toBeNull();
  });

  it('shows photo requests on by default, says what turning them off does, and turns them off', async () => {
    await open();
    const toggle = photoSwitch();
    expect(root.querySelector('#settings-photo-requests')?.textContent).toBe('Foto su richiesta');
    const hint = root.querySelector(`#${toggle.getAttribute('aria-describedby') ?? 'none'}`)?.textContent;
    expect(hint).toContain('risponde solo a parole');
    expect(hint).toContain('Rigenera');
    expect(toggle.checked).toBe(true);

    toggle.click();
    fixture.detectChanges();
    const patch = backend.expectOne(at('/settings'));
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'images.auto_detect_requests': false });
    patch.flush({ 'app.diagnostic_mode': false, 'chat.real_time': true, 'images.auto_detect_requests': false });
    await settle();
    expect(toggle.checked).toBe(false);
    expect(realTimeSwitch().checked).toBe(true);
  });

  describe('Foto proposte dal personaggio (T-IMG-30)', () => {
    const offered = (): HTMLInputElement => switchNamed('settings-contextual-photos');

    it('comes right after Foto su richiesta, off by default, and says when a photo is drawn', async () => {
      await open();
      const switches = root.querySelectorAll('section[aria-labelledby="settings-general"] input[role="switch"]');
      expect(Array.from(switches).map((item) => item.getAttribute('aria-labelledby'))).toEqual([
        'settings-sounds',
        'settings-real-time',
        'settings-proactive',
        'settings-photo-requests',
        'settings-contextual-photos',
        'settings-diagnostic',
      ]);
      expect(root.querySelector('#settings-contextual-photos')?.textContent).toBe('Foto proposte dal personaggio');
      const hint = root.querySelector(`#${offered().getAttribute('aria-describedby') ?? 'none'}`)?.textContent;
      expect(hint).toContain('Viene disegnata solo se dici di sì.');
      expect(offered().checked).toBe(false);
      expect(offered().disabled).toBe(false);
    });

    it('is turned on with PATCH /settings, and leaves the photos on request as they are', async () => {
      await open();
      offered().click();
      const patch = backend.expectOne(at('/settings'));
      expect(patch.request.method).toBe('PATCH');
      expect(patch.request.body).toEqual({ 'images.contextual_enabled': true });
      patch.flush({ 'app.diagnostic_mode': false, 'images.auto_detect_requests': true, 'images.contextual_enabled': true });
      await settle();
      expect(offered().checked).toBe(true);
      expect(photoSwitch().checked).toBe(true);
    });

    it('goes back and says why when the change fails', async () => {
      await open();
      offered().click();
      backend.expectOne(at('/settings')).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
      await settle();
      expect(offered().checked).toBe(false);
      expect(root.querySelector('section[aria-labelledby="settings-general"] [role="alert"]')).not.toBeNull();
    });
  });

  it('turns the voice messages off, and says what each choice of the voice replies does (P24.9)', async () => {
    await open();
    const toggle = switchNamed('settings-voice-messages');
    expect(toggle.checked).toBe(true);
    toggle.click();
    const patch = backend.expectOne(at('/settings'));
    expect(patch.request.body).toEqual({ 'voice.enabled': false });
    patch.flush({ 'app.diagnostic_mode': false, 'voice.enabled': false, 'voice.replies': 'mirror' });
    await settle();
    expect(toggle.checked).toBe(false);

    const menu = root.querySelector<HTMLSelectElement>('select#settings-voice-replies');
    if (menu === null) {
      throw new Error('no voice replies');
    }
    const hint = () => root.querySelector('#settings-voice-replies-hint')?.textContent?.trim();
    expect(root.querySelector('label[for="settings-voice-replies"]')?.textContent).toBe('Risposte vocali dei personaggi');
    expect([...menu.options].map((option) => [option.value, option.textContent?.trim()])).toEqual([
      ['never', 'Mai'],
      ['mirror', 'Dopo un vocale'],
      ['sometimes', 'Ogni tanto'],
    ]);
    expect(menu.value).toBe('mirror');
    expect(hint()).toBe('Quando mandi un vocale, o ne chiedi uno, il personaggio ti risponde con la sua voce.');

    menu.value = 'never';
    menu.dispatchEvent(new Event('change'));
    const change = backend.expectOne(at('/settings'));
    expect(change.request.body).toEqual({ 'voice.replies': 'never' });
    change.flush({ 'app.diagnostic_mode': false, 'voice.enabled': false, 'voice.replies': 'never' });
    await settle();
    expect(hint()).toBe('I personaggi rispondono sempre per iscritto.');

    menu.value = 'sometimes';
    menu.dispatchEvent(new Event('change'));
    backend.expectOne(at('/settings')).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(menu.value).toBe('never');
    expect(root.querySelector('section[aria-labelledby="settings-voice"] [role="alert"]')).not.toBeNull();
    expect(root.querySelectorAll('[role="alert"]')).toHaveLength(1);
  });

  it('says how the two speech models are, and asks again when one of them comes (P24.9)', async () => {
    await open();
    const row = (): HTMLAnchorElement | null => root.querySelector('section[aria-labelledby="settings-voice"] a');
    const line = (): string | undefined => row()?.querySelector('.ob-list-row__sublabel')?.textContent?.trim();
    expect(row()?.getAttribute('href')).toBe('/settings/models');
    expect(line()).toBe("Uno trascrive i tuoi vocali, l'altro dà la voce ai personaggi.");

    const downloads = TestBed.inject(ModelDownloadsStore);
    const read = async (profiles: typeof SPEECH, can: object): Promise<void> => {
      void downloads.refresh();
      backend.expectOne(at('/settings/models/download')).flush(overview({ profiles }));
      await settle();
      backend.expectOne(at('/voice')).flush({ ...VOICE, ...can });
      await settle();
    };
    await read(SPEECH, {});
    expect(line()).toBe('Da scaricare. Senza, qui non ci sono messaggi vocali.');
    const here = (task: 'transcription' | 'speech' | null): typeof SPEECH =>
      SPEECH.map((model) => (task === null || model.task === task ? { ...model, state: 'verified' } : model));
    await read(here('transcription'), { transcription_ready: true });
    expect(line()).toBe('Manca quello che dà la voce ai personaggi.');
    await read(here(null), { transcription_ready: true, speech_ready: true });
    expect(line()).toBe('Pronti tutti e due.');
  });

  it('puts the photo switch back when the change fails', async () => {
    await open();
    const toggle = photoSwitch();
    toggle.click();
    backend.expectOne(at('/settings')).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(toggle.checked).toBe(true);
    expect(root.querySelector('[role="alert"]')?.textContent?.trim()).not.toBe('');
  });

  it('turns the diagnostic mode on with PATCH /settings', async () => {
    await open();
    const toggle = diagnosticSwitch();
    expect(toggle.getAttribute('aria-labelledby')).toBe('settings-diagnostic');
    expect(root.querySelector('#settings-diagnostic')?.textContent).toBe('Modalità diagnostica');
    expect(toggle.checked).toBe(false);
    expect(toggle.disabled).toBe(false);
    expect(toggle.hasAttribute('aria-disabled')).toBe(false);

    toggle.click();
    fixture.detectChanges();
    expect(toggle.getAttribute('aria-disabled')).toBe('true');
    const patch = backend.expectOne(at('/settings'));
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'app.diagnostic_mode': true });
    patch.flush({ 'app.diagnostic_mode': true });
    await settle();
    expect(toggle.checked).toBe(true);
    expect(toggle.hasAttribute('aria-disabled')).toBe(false);
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('keeps the keyboard focus on the switch while it saves and refuses a second change meanwhile', async () => {
    await open();
    const toggle = diagnosticSwitch();
    toggle.focus();
    expect(document.activeElement).toBe(toggle);

    toggle.click();
    fixture.detectChanges();
    expect(toggle.disabled).toBe(false);
    expect(toggle.getAttribute('aria-disabled')).toBe('true');
    const patch = backend.expectOne(at('/settings'));

    toggle.click();
    await settle();
    expect(toggle.checked).toBe(true);
    backend.expectNone(at('/settings'));

    patch.flush({ 'app.diagnostic_mode': true });
    await settle();
    expect(document.activeElement).toBe(toggle);
    expect(toggle.hasAttribute('aria-disabled')).toBe(false);

    toggle.click();
    const next = backend.expectOne(at('/settings'));
    expect(next.request.body).toEqual({ 'app.diagnostic_mode': false });
    next.flush({ 'app.diagnostic_mode': false });
    await settle();
    expect(toggle.checked).toBe(false);
    expect(document.activeElement).toBe(toggle);
  });

  it('puts the switch back and says why when the change fails', async () => {
    await open();
    const toggle = diagnosticSwitch();
    toggle.click();
    backend.expectOne(at('/settings')).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(toggle.checked).toBe(false);
    expect(root.querySelector('[role="alert"]')?.textContent?.trim()).not.toBe('');
  });

  it('keeps the switch disabled when the settings cannot be read, and reads them again on Riprova', async () => {
    await open({ settings: (request) => request.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' }) });
    expect(diagnosticSwitch().disabled).toBe(true);
    const retry = [...root.querySelectorAll<HTMLButtonElement>('button')].find((item) => item.textContent?.trim() === 'Riprova');
    retry?.click();
    backend.expectOne(at('/settings')).flush({ 'app.diagnostic_mode': true });
    await settle();
    expect(diagnosticSwitch().disabled).toBe(false);
    expect(diagnosticSwitch().checked).toBe(true);
  });

  it('reports a failed persona read and reads it again on Riprova', async () => {
    await open({ personas: (request) => request.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' }) });
    const card = root.querySelector('section[aria-label="Persona predefinita"]');
    expect(card?.querySelector('[role="alert"]')).not.toBeNull();
    card?.querySelector<HTMLButtonElement>('button')?.click();
    backend.expectOne(at('/personas')).flush({ items: [persona('a', { name: 'Giulia', is_default: true })] });
    await settle();
    expect(card?.textContent).toContain('Giulia');
    expect(card?.textContent).toContain('Come rivolgersi a te: non indicato');
    expect(card?.querySelector('[role="alert"]')).toBeNull();
  });

  it.each([ResourcesStore, ModelDownloadsStore])('holds the store of what changes while it is open', async (type) => {
    const store = TestBed.inject<ResourcesStore | ModelDownloadsStore>(type);
    const acquire = vi.spyOn(store, 'acquire');
    const release = vi.spyOn(store, 'release');
    await open();
    expect(acquire).toHaveBeenCalledTimes(1);
    expect(release).not.toHaveBeenCalled();
    fixture.destroy();
    expect(release).toHaveBeenCalledTimes(1);
  });
});
