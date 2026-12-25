// The choice between anime and realistic pictures: it works whatever the models on disk are, and leads to the download of
// the realistic one when it is not in place.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { StyleChoice } from './style-choice';

const MODELS = '/api/v1/settings/models';

describe('StyleChoice', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<StyleChoice>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  async function press(text: string): Promise<void> {
    [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === text)?.click();
    await settle();
  }

  /** Answers the state of the models with the realistic one in use in `state`. */
  async function answer(state: string): Promise<void> {
    const used = { id: 'foto', display_name: 'Fotografie', style: 'realistic', state };
    backend.expectOne(MODELS).flush({ active: { text: 't', image: 'a', realistic_image: 'foto' }, image: [used] });
    await settle();
  }

  const line = (): string => (root.querySelector('[role="status"]')?.textContent ?? '').replace(/\s+/g, ' ').trim();

  beforeEach(async () => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(StyleChoice);
    fixture.componentRef.setInput('idPrefix', 'prova');
    root = fixture.nativeElement as HTMLElement;
    await settle();
  });

  afterEach(() => {
    backend.verify();
  });

  it('asks for no model while the style is anime', () => {
    backend.expectNone(MODELS);
    expect(fixture.componentInstance.value()).toBe('anime');
    expect(root.querySelector('[role="status"]')).toBeNull();
  });

  it('takes the realistic style, names the model to download and leads to Modelli AI', async () => {
    await press('Realistico');
    expect(fixture.componentInstance.value()).toBe('realistic');
    await answer('missing');
    expect(line()).toBe(
      'Le sue immagini usano il modello «Fotografie», che non è pronto su questo computer. Apri Modelli AI',
    );
    expect(root.querySelector('[role="status"] a')?.getAttribute('href')).toBe('/settings/models');

    await press('Anime');
    expect(root.querySelector('[role="status"]')).toBeNull();
    // The state is read again at each choice: the file may have arrived meanwhile.
    await press('Realistico');
    await answer('verified');
    expect(root.querySelector('[role="status"]')).toBeNull();
  });

  it('keeps the choice when the models cannot be read', async () => {
    await press('Realistico');
    backend.expectOne(MODELS).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(fixture.componentInstance.value()).toBe('realistic');
    expect(root.querySelector('[role="status"]')).toBeNull();
  });
});
