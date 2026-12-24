// **Messaggi spontanei** of one chat (P07.7, ADR 0086): the rules show only while the switch is on, a choice sends its own
// field and nothing else, a stored value outside the choices stays, and a change that is not saved is put back with the
// reason beside its control, but for two equal times, which the arrow keys must be able to pass.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../../core/realtime/events-socket';
import { Conversation } from '../../chats/chats.model';
import { ConversationStore } from '../conversation-store';
import { ProactiveSettings } from '../proactive-settings.model';
import { DetailsProactive } from './details-proactive';

const chat: Conversation = {
  id: 'c1',
  character_id: 'ch1',
  character_name: 'Alba',
  title: 'Alba',
  language: null,
  effective_language: 'it',
  status: 'active',
  pinned: false,
  pinned_at: null,
  shares_memory: false,
  debug_mode: false,
  unread_count: 0,
  last_message_at: null,
  created_at: '2026-12-01T10:00:00.000Z',
  updated_at: '2026-12-01T10:00:00.000Z',
};

/** The documented defaults, with the switch on. */
const rules: ProactiveSettings = {
  enabled: true,
  min_interval_minutes: 360,
  max_per_day: 2,
  max_unanswered: 2,
  windows: [{ from: '08:30', to: '22:30' }],
  inactivity_hours: 24,
  kinds: ['scheduled_message', 'inactivity_check', 'follow_up', 'contextual_initiative'],
  missed_policy: 'skip',
};

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

const PROACTIVE = '/api/v1/conversations/c1/proactive';

describe('DetailsProactive', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DetailsProactive>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  function element<T extends Element>(selector: string): T {
    const found = root.querySelector<T>(selector);
    if (found === null) {
      throw new Error(`no ${selector}`);
    }
    return found;
  }

  const toggle = (): HTMLInputElement => element('input[role="switch"]');
  const rule = (field: string): HTMLSelectElement => element(`select#dtl-proactive-${field}`);
  const time = (index: number, end: 'from' | 'to'): HTMLSelectElement =>
    element(`select[aria-labelledby="dtl-proactive-window-${index} dtl-proactive-${end}-${index}"]`);
  const chosen = (menu: HTMLSelectElement): string | undefined => menu.selectedOptions[0]?.textContent?.trim();
  const labels = (): (string | undefined)[] =>
    Array.from(root.querySelectorAll('.ob-list-row__label')).map((label) => label.textContent?.trim());
  const alerts = (): (string | undefined)[] =>
    Array.from(root.querySelectorAll('[role="alert"]')).map((alert) => alert.textContent?.trim());

  function reason(text: string): HTMLInputElement {
    const label = Array.from(root.querySelectorAll('label.reason')).find((item) => item.textContent?.trim() === text);
    const box = label?.querySelector('input');
    if (!box) {
      throw new Error(`no reason ${text}`);
    }
    return box;
  }

  function pick(menu: HTMLSelectElement, value: string): void {
    menu.value = value;
    menu.dispatchEvent(new Event('change'));
  }

  /** The one change sent, which must be a PATCH of the chat's settings. */
  function change(): TestRequest {
    const request = backend.expectOne(PROACTIVE);
    expect(request.request.method).toBe('PATCH');
    return request;
  }

  /** Opens the chat, shows the group and answers its two reads: the application's settings and the chat's. */
  async function show(
    stored: ProactiveSettings | null,
    app: Record<string, unknown> = { 'proactive.enabled': true },
  ): Promise<void> {
    const opened = TestBed.inject(ConversationStore).open('c1');
    backend.expectOne('/api/v1/conversations/c1').flush({ ...chat, proactive_enabled: stored?.enabled ?? false });
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c1/messages')
      .flush({ items: [], next_before_seq: null });
    await opened;
    fixture = TestBed.createComponent(DetailsProactive);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne('/api/v1/settings').flush(app);
    const read = backend.expectOne(PROACTIVE);
    if (stored === null) {
      read.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    } else {
      read.flush(stored);
    }
    await settle();
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        ConversationStore,
        provideRouter([]),
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('shows the rules only once the switch is on', async () => {
    await show({ ...rules, enabled: false });
    expect(labels()).toEqual(['Messaggi spontanei']);
    expect(toggle().checked).toBe(false);
    expect(toggle().getAttribute('aria-describedby')).toBe('dtl-proactive-hint');

    toggle().click();
    const patch = change();
    expect(patch.request.body).toEqual({ enabled: true });
    patch.flush(rules);
    await settle();
    expect(toggle().checked).toBe(true);
    expect(labels()).toEqual([
      'Messaggi spontanei',
      'Fascia oraria',
      'Motivi per scriverti',
      'Silenzio dopo cui può scriverti',
      'Tempo minimo tra due messaggi',
      'Massimo al giorno in questa chat',
      'Messaggi senza risposta',
      'Se Lyrveil era spento',
    ]);
    expect([time(0, 'from').value, time(0, 'to').value]).toEqual(['08:30', '22:30']);
    expect(chosen(rule('inactivity_hours'))).toBe('1 giorno');
    expect(chosen(rule('min_interval_minutes'))).toBe('6 ore');
    expect(chosen(rule('missed_policy'))).toBe('Lascia perdere');
  });

  it('sends only the rule that changed, and the whole list for a window or a reason', async () => {
    await show(rules);

    pick(time(0, 'from'), '10:00');
    const moved = { ...rules, windows: [{ from: '10:00', to: '22:30' }] };
    const windows = change();
    expect(windows.request.body).toEqual({ windows: moved.windows });
    windows.flush(moved);
    await settle();
    expect(time(0, 'from').value).toBe('10:00');

    pick(rule('min_interval_minutes'), '720');
    const interval = change();
    expect(interval.request.body).toEqual({ min_interval_minutes: 720 });
    interval.flush({ ...moved, min_interval_minutes: 720 });
    await settle();
    expect(chosen(rule('min_interval_minutes'))).toBe('12 ore');

    pick(rule('missed_policy'), 'next_window');
    const missed = change();
    expect(missed.request.body).toEqual({ missed_policy: 'next_window' });
    const relaxed: ProactiveSettings = { ...moved, min_interval_minutes: 720, missed_policy: 'next_window' };
    missed.flush(relaxed);
    await settle();
    expect(chosen(rule('missed_policy'))).toBe('Scrive nella prossima fascia oraria');

    // The kind no screen offers stays stored. Without its reason the length of the silence is not a rule.
    reason('Un lungo silenzio').click();
    const kinds = change();
    const left: ProactiveSettings = { ...relaxed, kinds: ['scheduled_message', 'follow_up', 'contextual_initiative'] };
    expect(kinds.request.body).toEqual({ kinds: left.kinds });
    kinds.flush(left);
    await settle();
    expect(reason('Un lungo silenzio').checked).toBe(false);
    expect(root.querySelector('#dtl-proactive-inactivity_hours')).toBeNull();
    expect(alerts()).toEqual([]);
  });

  it('refuses two equal times and the last reason without asking the server', async () => {
    await show({ ...rules, kinds: ['scheduled_message', 'follow_up'] });

    pick(time(0, 'from'), '22:30');
    await settle();
    expect(time(0, 'from').value).toBe('22:30');
    expect(alerts()).toEqual(['I due orari devono essere diversi.']);

    // Another choice gives the window up: the stored times show again.
    reason('Qualcosa rimasto in sospeso').click();
    await settle();
    expect(time(0, 'from').value).toBe('08:30');
    expect(reason('Qualcosa rimasto in sospeso').checked).toBe(true);
    expect(alerts()).toEqual(['Serve almeno un motivo. Per non ricevere messaggi, spegni Messaggi spontanei.']);
  });

  it('lets the arrow keys pass through two equal times, and starts the next choice from them', async () => {
    await show({ ...rules, windows: [{ from: '22:00', to: '22:30' }] });
    // Each press of an arrow key on a closed menu is a change of its own.
    pick(time(0, 'from'), '22:30');
    await settle();
    pick(time(0, 'from'), '23:00');
    const night = [{ from: '23:00', to: '22:30' }];
    const passed = change();
    expect(passed.request.body).toEqual({ windows: night });
    passed.flush({ ...rules, windows: night });
    await settle();
    expect([time(0, 'from').value, time(0, 'to').value]).toEqual(['23:00', '22:30']);
    expect(alerts()).toEqual([]);

    // The other end can be the one that settles it.
    pick(time(0, 'to'), '23:00');
    await settle();
    expect(alerts()).toEqual(['I due orari devono essere diversi.']);
    pick(time(0, 'from'), '21:00');
    const evening = [{ from: '21:00', to: '23:00' }];
    const settled = change();
    expect(settled.request.body).toEqual({ windows: evening });
    settled.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect([time(0, 'from').value, time(0, 'to').value]).toEqual(['23:00', '22:30']);
    expect(alerts()).toEqual(['Errore interno di Lyrveil. I dettagli sono nei log.']);
  });

  it('keeps the values only the API can set, and numbers the windows when there are several', async () => {
    await show({
      ...rules,
      min_interval_minutes: 90,
      windows: [
        { from: '09:15', to: '12:00' },
        { from: '23:00', to: '01:00' },
      ],
    });
    expect(labels().slice(1, 3)).toEqual(['Fascia oraria 1', 'Fascia oraria 2']);
    expect(time(0, 'from').value).toBe('09:15');
    expect(chosen(rule('min_interval_minutes'))).toBe('90 minuti');

    pick(time(1, 'to'), '02:00');
    const patch = change();
    const windows = [
      { from: '09:15', to: '12:00' },
      { from: '23:00', to: '02:00' },
    ];
    expect(patch.request.body).toEqual({ windows });
    patch.flush({ ...rules, min_interval_minutes: 90, windows });
    await settle();
    expect(time(1, 'to').value).toBe('02:00');
  });

  it('puts a choice back and says why beside it when it is not saved', async () => {
    await show(rules);
    pick(rule('max_per_day'), '5');
    change().flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(rule('max_per_day').value).toBe('2');
    expect(rule('max_per_day').closest('li')?.querySelector('[role="alert"]')?.textContent?.trim()).toBe(
      'Errore interno di Lyrveil. I dettagli sono nei log.',
    );

    // The next change that is saved takes the reason away.
    pick(rule('max_per_day'), '1');
    change().flush({ ...rules, max_per_day: 1 });
    await settle();
    expect(rule('max_per_day').value).toBe('1');
    expect(alerts()).toEqual([]);
  });

  it('puts back a second choice made while the first is saving', async () => {
    await show(rules);
    pick(rule('max_per_day'), '3');
    const patch = change();
    pick(rule('max_unanswered'), '4');
    await settle();
    expect(rule('max_unanswered').value).toBe('2');
    expect(rule('max_unanswered').getAttribute('aria-disabled')).toBe('true');
    patch.flush({ ...rules, max_per_day: 3 });
    await settle();
    expect(rule('max_per_day').value).toBe('3');
    expect(rule('max_unanswered').hasAttribute('aria-disabled')).toBe(false);
  });

  it('says nothing in the next chat about a change of the previous one that failed', async () => {
    await show(rules);
    pick(rule('max_per_day'), '5');
    const patch = change();
    const opened = TestBed.inject(ConversationStore).open('c2');
    backend.expectOne('/api/v1/conversations/c2').flush({ ...chat, id: 'c2', proactive_enabled: true });
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c2/messages')
      .flush({ items: [], next_before_seq: null });
    await opened;
    fixture.detectChanges();
    backend.expectOne('/api/v1/settings').flush({ 'proactive.enabled': true });
    backend.expectOne('/api/v1/conversations/c2/proactive').flush({ ...rules, max_per_day: 4 });
    patch.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(rule('max_per_day').value).toBe('4');
    expect(rule('max_per_day').hasAttribute('aria-disabled')).toBe(false);
    expect(alerts()).toEqual([]);
  });

  it('says that nothing arrives while the switch of Impostazioni is off, with the way there', async () => {
    await show(rules, { 'proactive.enabled': false });
    expect(element('#dtl-proactive-global').textContent).toContain('Nelle Impostazioni i messaggi spontanei sono spenti');
    expect(element<HTMLAnchorElement>('a[href="/settings"]').textContent?.trim()).toBe('Apri le Impostazioni');
    expect(toggle().getAttribute('aria-describedby')).toBe('dtl-proactive-hint dtl-proactive-global');
  });

  it('keeps the switch disabled when the settings cannot be read, and reads them again on Riprova', async () => {
    await show(null);
    expect(toggle().disabled).toBe(true);
    expect(alerts()).toEqual(['Errore interno di Lyrveil. I dettagli sono nei log.']);

    element<HTMLButtonElement>('button').click();
    backend.expectOne('/api/v1/settings').flush({ 'proactive.enabled': true });
    backend.expectOne(PROACTIVE).flush(rules);
    await settle();
    expect(toggle().disabled).toBe(false);
    expect(toggle().checked).toBe(true);
    expect(alerts()).toEqual([]);
  });
});
