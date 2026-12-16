import { ComponentFixture, TestBed } from '@angular/core/testing';

import { LanPairing, PairingResult } from './lan-pairing';
import { LanPairingScreen } from './lan-pairing-screen';

describe('LanPairingScreen', () => {
  let fixture: ComponentFixture<LanPairingScreen>;
  let root: HTMLElement;
  const pairing = { pair: vi.fn<(text: string) => Promise<PairingResult>>(), restart: vi.fn() };

  beforeEach(async () => {
    pairing.pair.mockReset();
    pairing.restart.mockReset();
    TestBed.configureTestingModule({ providers: [{ provide: LanPairing, useValue: pairing }] });
    fixture = TestBed.createComponent(LanPairingScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    await fixture.whenStable();
  });

  function one<T extends Element>(selector: string): T {
    const found = root.querySelector<T>(selector);
    if (found === null) {
      throw new Error(`no ${selector}`);
    }
    return found;
  }

  const field = (): HTMLInputElement => one<HTMLInputElement>('input');
  const button = (): HTMLButtonElement => one<HTMLButtonElement>('button[type="submit"]');

  async function paste(text: string): Promise<void> {
    field().value = text;
    field().dispatchEvent(new Event('input'));
    fixture.detectChanges();
    await fixture.whenStable();
  }

  async function send(): Promise<void> {
    one('form').dispatchEvent(new Event('submit', { cancelable: true }));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  it('asks for the link with a labelled field and a button that waits for text', async () => {
    expect(root.querySelector('h1')?.textContent?.trim()).toBe('Abbina questo dispositivo');
    expect(root.querySelector('label[for="lan-link"]')?.textContent?.trim()).toBe('Link di abbinamento');
    expect(field().getAttribute('aria-describedby')).toBe('lan-hint');
    expect(button().disabled).toBe(true);
    await paste('http://home-pc.local:4200/api/v1/lan/pair/x');
    expect(button().disabled).toBe(false);
  });

  it('restarts the app when the pairing succeeds', async () => {
    pairing.pair.mockResolvedValue('paired');
    await paste('the link');
    await send();
    expect(pairing.pair).toHaveBeenCalledWith('the link');
    expect(pairing.restart).toHaveBeenCalledOnce();
  });

  it('says why a pairing failed under the field, and clears the reason on the next edit', async () => {
    pairing.pair.mockResolvedValue('refused');
    await paste('the link');
    await send();
    expect(pairing.restart).not.toHaveBeenCalled();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Abbinamento rifiutato');
    expect(field().getAttribute('aria-invalid')).toBe('true');
    expect(field().getAttribute('aria-errormessage')).toBe('lan-error');
    expect(field().value).toBe('the link');

    await paste('another link');
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(field().hasAttribute('aria-invalid')).toBe(false);

    pairing.pair.mockResolvedValue('invalid');
    await send();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('chiave di 64 caratteri');
  });
});
