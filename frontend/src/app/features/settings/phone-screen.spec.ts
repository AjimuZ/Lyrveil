import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { SECURE_PAGE } from '../../core/lan/secure-page';
import { LanStatus } from './lan-status.model';
import { PhoneScreen } from './phone-screen';

const COMMAND = '.\\scripts\\lyrveil.cmd phone';
const FINGERPRINT = Array.from({ length: 32 }, () => 'AB').join(':');

const READY: LanStatus = {
  https: 'ready',
  http_url: 'http://home-pc.local:4200',
  https_url: 'https://home-pc.local:4243',
  fingerprint: FINGERPRINT,
  expires_at: '2029-03-24T10:00:00Z',
};
const OFF: LanStatus = { https: 'off', http_url: null, https_url: null, fingerprint: null, expires_at: null };

describe('PhoneScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<PhoneScreen>;
  let root: HTMLElement;

  const at = (request: { url: string; method: string }): boolean => request.url === '/api/v1/lan' && request.method === 'GET';
  const text = (): string => (root.textContent ?? '').replace(/\s+/g, ' ');
  const card = (id: string): HTMLElement | null => root.querySelector(`section[aria-labelledby="${id}"]`);
  const commands = (): (string | undefined)[] =>
    [...root.querySelectorAll('.command code')].map((code) => code.textContent?.trim());

  function button(name: string, inside: ParentNode = root): HTMLButtonElement {
    const found = [...inside.querySelectorAll<HTMLButtonElement>('button')].find((item) => item.textContent?.trim() === name);
    if (found === undefined) {
      throw new Error(`no button ${name}`);
    }
    return found;
  }

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  /** Opens the page, on a page that is `secure` or not, and answers its read with `status`, unless it is undefined. */
  async function open(status?: LanStatus, secure = true): Promise<void> {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: SECURE_PAGE, useValue: secure },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(PhoneScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    if (status !== undefined) {
      backend.expectOne(at).flush(status);
      await settle();
    }
  }

  /** Replaces the clipboard, which the test browser may not have; `restore` puts the first one back. */
  function clipboard(writeText: (text: string) => Promise<void>): { restore: () => void } {
    const first = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    return {
      restore: () => {
        if (first === undefined) {
          Reflect.deleteProperty(navigator, 'clipboard');
        } else {
          Object.defineProperty(navigator, 'clipboard', first);
        }
      },
    };
  }

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('shows only the command while HTTPS is off, and no step that needs a certificate', async () => {
    await open(OFF);
    expect(root.querySelector('h1')?.textContent).toBe('Microfono dal telefono');
    expect(card('phone-state')?.querySelector('[role="status"]')?.textContent).toContain('Spento');
    expect(commands()).toEqual([COMMAND]);
    expect(text()).not.toContain('installa il certificato nuovo');
    expect(card('phone-certificate')).toBeNull();
    expect(root.querySelector('ol')).toBeNull();
    expect(root.querySelector('a[href="/api/v1/lan/certificate"]')).toBeNull();
  });

  it('shows the address, the fingerprint, the last day and the certificate of a ready address', async () => {
    await open(READY);
    const state = card('phone-state');
    expect(state?.textContent).toContain('Il certificato è pronto');
    expect(state?.textContent).toContain('https://home-pc.local:4243');
    expect(state?.textContent).toContain(FINGERPRINT);
    expect(state?.textContent).toContain('24 marzo 2029');
    expect(state?.querySelector('.command')).toBeNull();

    // The certificate comes from the HTTP address, which a phone without it can open, and the button from this one.
    expect(card('phone-certificate')?.textContent).toContain('http://home-pc.local:4200/api/v1/lan/certificate');
    const download = card('phone-certificate')?.querySelector('a');
    expect(download?.getAttribute('href')).toBe('/api/v1/lan/certificate');
    expect(download?.textContent?.trim()).toBe('Scarica il certificato');
  });

  it('gives the steps of the iPhone and of Android with the secure address in them', async () => {
    await open(READY);
    const steps = (id: string): string[] =>
      [...(card(id)?.querySelectorAll('ol > li') ?? [])].map((item) => item.textContent ?? '');
    const iphone = steps('phone-iphone');
    expect(iphone).toHaveLength(6);
    expect(iphone[0]).toContain('Safari');
    expect(iphone[1]).toContain('8 minuti');
    expect(iphone[2]).toContain('Impostazioni > Generali > Info > Attendibilità certificati');
    expect(iphone[3]).toContain('https://home-pc.local:4243');
    expect(iphone[4]).toContain('Aggiungi alla schermata Home');
    expect(iphone[5]).toContain('link di abbinamento');
    const android = steps('phone-android');
    expect(android).toHaveLength(5);
    expect(android[1]).toContain('Certificato CA');
    expect(android[3]).toContain('https://home-pc.local:4243');
    expect(text()).not.toContain('{address}');
    expect(commands()).toEqual([`${COMMAND} -CopyLink`, COMMAND]);
  });

  it('says that an expiring certificate still works, and asks for a new one', async () => {
    await open({ ...READY, https: 'expiring' });
    expect(card('phone-state')?.textContent).toContain('scade tra meno di 30 giorni');
    expect(card('phone-state')?.textContent).toContain('installa il certificato nuovo su ogni telefono');
    expect(card('phone-state')?.querySelector('.command code')?.textContent).toBe(COMMAND);
    expect(card('phone-iphone')).not.toBeNull();
  });

  it.each([
    ['missing', 'manca il certificato'],
    ['wrong_address', 'vale per un altro indirizzo'],
    ['expired', 'è scaduto'],
  ] as const)('gives the command and no step while the certificate is %s', async (https, reason) => {
    await open({ ...READY, https });
    expect(card('phone-state')?.textContent).toContain(reason);
    expect(card('phone-state')?.textContent).not.toContain(FINGERPRINT);
    expect(commands()).toEqual([COMMAND]);
    expect(card('phone-certificate')).toBeNull();
    expect(card('phone-iphone')).toBeNull();
  });

  it('says whether the browser of this device allows the microphone', async () => {
    await open(READY, false);
    expect(text()).toContain('La pagina è in HTTP: qui il browser non permette di usare il microfono.');
    expect(text()).not.toContain('La pagina è sicura');
  });

  it('reads the state again on Controlla di nuovo, one read at a time, and keeps the page while it reads', async () => {
    await open(OFF);
    const check = button('Controlla di nuovo');
    check.focus();
    check.click();
    fixture.detectChanges();
    expect(check.getAttribute('aria-disabled')).toBe('true');
    expect(card('phone-state')?.textContent).toContain('Spento');
    check.click();
    backend.expectOne(at).flush(READY);
    await settle();
    expect(card('phone-state')?.textContent).toContain('Il certificato è pronto');
    expect(check.hasAttribute('aria-disabled')).toBe(false);
    expect(document.activeElement).toBe(check);
  });

  it('keeps the last state when a new read fails, and says why until one succeeds', async () => {
    await open(OFF);
    button('Controlla di nuovo').click();
    backend.expectOne(at).error(new ProgressEvent('error'));
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Lyrveil non risponde');
    expect(card('phone-state')?.textContent).toContain('Spento');
    button('Controlla di nuovo').click();
    backend.expectOne(at).flush(READY);
    await settle();
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('shows a first read that failed with Riprova', async () => {
    await open();
    expect(root.querySelector('ob-skeleton')?.textContent).toContain('Leggo lo stato');
    backend.expectOne(at).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(root.querySelector('ob-skeleton')).toBeNull();
    expect(root.querySelector('[role="alert"]')?.textContent?.trim()).not.toBe('');
    expect(card('phone-state')).toBeNull();
    button('Riprova').click();
    backend.expectOne(at).flush(OFF);
    await settle();
    expect(card('phone-state')).not.toBeNull();
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('copies a command and confirms only on the button of that command', async () => {
    const writeText = vi.fn(() => Promise.resolve());
    const { restore } = clipboard(writeText);
    try {
      await open(READY);
      const pairing = card('phone-pairing') as HTMLElement;
      button('Copia il comando', pairing).click();
      await settle();
      expect(writeText).toHaveBeenCalledExactlyOnceWith(`${COMMAND} -CopyLink`);
      expect(button('Comando copiato', pairing)).toBeDefined();
      expect(button('Copia il comando', card('phone-help') as HTMLElement)).toBeDefined();
    } finally {
      restore();
    }
  });

  it('confirms nothing when the browser refuses the clipboard', async () => {
    const { restore } = clipboard(() => Promise.reject(new Error('refused')));
    try {
      await open(OFF);
      button('Copia il comando').click();
      await settle();
      expect(text()).not.toContain('Comando copiato');
      expect(commands()).toEqual([COMMAND]);
    } finally {
      restore();
    }
  });
});
