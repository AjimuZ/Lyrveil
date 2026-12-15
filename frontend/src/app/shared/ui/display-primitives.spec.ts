// Behavior of the display primitives: icon, pill, gauge, avatar, skeleton and empty state.
import { Component, Type, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ObAvatar, initialOf } from './avatar';
import { ObEmptyState } from './empty-state';
import { ObGauge, gaugeFraction } from './gauge';
import { DEFAULT_ICON_SIZE, ObIcon, SPRITE_URL } from './icon';
import { ObPill, PillTone } from './pill';
import { ObSkeleton } from './skeleton';
import { find, findAll, textOf } from './test-dom';

function render<T>(type: Type<T>, inputs: Record<string, unknown>): ComponentFixture<T> {
  const fixture = TestBed.createComponent(type);
  for (const [name, value] of Object.entries(inputs)) {
    fixture.componentRef.setInput(name, value);
  }
  fixture.detectChanges();
  return fixture;
}

const root = (fixture: ComponentFixture<unknown>): HTMLElement => fixture.nativeElement as HTMLElement;

/** The width attribute of the svg of an icon rendered with these inputs. */
const iconWidth = (inputs: Record<string, unknown>): string | null =>
  find(root(render(ObIcon, inputs)), 'svg').getAttribute('width');

describe('ob-icon', () => {
  it('points at its symbol of the sprite, is 20 px by default and is decorative without a label', () => {
    const svg = find(root(render(ObIcon, { name: 'message-square-more' })), 'svg');
    expect(find(svg, 'use').getAttribute('href')).toBe(`${SPRITE_URL}#message-square-more`);
    expect(svg.getAttribute('width')).toBe(String(DEFAULT_ICON_SIZE));
    expect(svg.getAttribute('height')).toBe('20');
    expect(svg.getAttribute('aria-hidden')).toBe('true');
    expect(svg.getAttribute('role')).toBeNull();
    expect(svg.getAttribute('focusable')).toBe('false');
  });

  it('is an image with an accessible name when it has a label', () => {
    const svg = find(root(render(ObIcon, { name: 'trash-2', label: 'Elimina' })), 'svg');
    expect(svg.getAttribute('role')).toBe('img');
    expect(svg.getAttribute('aria-label')).toBe('Elimina');
    expect(svg.getAttribute('aria-hidden')).toBeNull();
  });

  it('takes its size in CSS pixels and falls back to the default for a size that is not positive', () => {
    expect(iconWidth({ name: 'image', size: 48 })).toBe('48');
    expect(iconWidth({ name: 'image', size: 18 })).toBe('18');
    expect(iconWidth({ name: 'image', size: 0 })).toBe('20');
    expect(iconWidth({ name: 'image', size: Number.NaN })).toBe('20');
  });
});

@Component({
  selector: 'lyr-pill-host',
  imports: [ObPill],
  template: `<ob-pill [tone]="tone()" [small]="small()">Pronto</ob-pill>`,
})
class PillHost {
  readonly tone = signal<PillTone>('green');
  readonly small = signal(false);
}

describe('ob-pill', () => {
  it('shows its word and takes the global pill classes for its tone and size', () => {
    const fixture = TestBed.createComponent(PillHost);
    fixture.detectChanges();
    const pill = find(root(fixture), 'ob-pill');
    expect(textOf(pill).trim()).toBe('Pronto');
    expect([...pill.classList].sort()).toEqual(['ob-pill', 'ob-pill--green']);

    fixture.componentInstance.tone.set('danger');
    fixture.componentInstance.small.set(true);
    fixture.detectChanges();
    expect([...pill.classList].sort()).toEqual(['ob-pill', 'ob-pill--danger', 'ob-pill--sm']);
  });
});

describe('ob-gauge', () => {
  it('fills the real proportion, clamped to the track', () => {
    expect(gaugeFraction(0, 100)).toBe(0);
    expect(gaugeFraction(50, 100)).toBe(0.5);
    expect(gaugeFraction(12, 12)).toBe(1);
    expect(gaugeFraction(30, 12)).toBe(1);
    expect(gaugeFraction(6.2, 12)).toBeCloseTo(0.5167, 4);
  });

  it('is unknown, never zero, for a missing or impossible value', () => {
    expect(gaugeFraction(null, 100)).toBeNull();
    expect(gaugeFraction(Number.NaN, 100)).toBeNull();
    expect(gaugeFraction(-1, 100)).toBeNull();
    expect(gaugeFraction(5, 0)).toBeNull();
  });

  it('is a meter with its range and value in words, filled up to the value', () => {
    const fixture = render(ObGauge, { value: 72, label: 'Fiducia', valueText: 'Alta', tone: 'pink' });
    const meter = find(root(fixture), '.track');
    expect(meter.getAttribute('role')).toBe('meter');
    expect(meter.getAttribute('aria-label')).toBe('Fiducia');
    expect(meter.getAttribute('aria-valuemin')).toBe('0');
    expect(meter.getAttribute('aria-valuemax')).toBe('100');
    expect(meter.getAttribute('aria-valuenow')).toBe('72');
    expect(meter.getAttribute('aria-valuetext')).toBe('Alta');
    expect(root(fixture).style.getPropertyValue('--value')).toBe('72%');
    expect(root(fixture).style.getPropertyValue('--segments')).toBe('10');
    expect(root(fixture).getAttribute('data-tone')).toBe('pink');
  });

  it('clamps the announced value to the range and leaves out an empty value text', () => {
    const fixture = render(ObGauge, { value: 30, max: 12, label: 'VRAM' });
    const meter = find(root(fixture), '.track');
    expect(meter.getAttribute('aria-valuenow')).toBe('12');
    expect(meter.hasAttribute('aria-valuetext')).toBe(false);
    expect(root(fixture).style.getPropertyValue('--value')).toBe('100%');
  });

  it('is a named image with a striped track when the value is unknown', () => {
    const track = find(root(render(ObGauge, { value: null, label: 'VRAM: non disponibile' })), '.track');
    expect(track.getAttribute('role')).toBe('img');
    expect(track.getAttribute('aria-label')).toBe('VRAM: non disponibile');
    expect(track.classList.contains('unknown')).toBe(true);
    expect(track.hasAttribute('aria-valuenow')).toBe(false);
  });
});

describe('ob-avatar', () => {
  it('takes one initial from the name', () => {
    expect(initialOf('Nerea Falchi')).toBe('N');
    expect(initialOf('  èlia ')).toBe('È');
    expect(initialOf('   ')).toBe('');
  });

  it('is a decorative circle with the initial without a picture, sized in pixels', () => {
    const fixture = render(ObAvatar, { name: 'Nerea Falchi' });
    const host = root(fixture);
    expect(textOf(find(host, '.initial'))).toBe('N');
    expect(findAll(host, 'img').length).toBe(0);
    expect(host.getAttribute('aria-hidden')).toBe('true');
    expect(host.getAttribute('data-size')).toBe('48');
    expect(host.style.getPropertyValue('--size')).toBe('48px');
    expect(host.classList.contains('ring')).toBe(false);
  });

  it('shows the picture as a named image, with a ring when asked', () => {
    const host = root(render(ObAvatar, { name: 'Nerea Falchi', src: '/media/nerea.png', size: 96, alt: 'Nerea', ring: true }));
    expect(find(host, 'img').getAttribute('src')).toBe('/media/nerea.png');
    expect(find(host, 'img').getAttribute('alt')).toBe('');
    expect(host.getAttribute('role')).toBe('img');
    expect(host.getAttribute('aria-label')).toBe('Nerea');
    expect(host.hasAttribute('aria-hidden')).toBe(false);
    expect(host.style.getPropertyValue('--size')).toBe('96px');
    expect(host.classList.contains('ring')).toBe(true);
  });

  it('falls back to the initial when the picture fails, and tries again for a new picture', () => {
    const fixture = render(ObAvatar, { name: 'Ilario Bassi', src: '/media/broken.png' });
    find(root(fixture), 'img').dispatchEvent(new Event('error'));
    fixture.detectChanges();
    expect(findAll(root(fixture), 'img').length).toBe(0);
    expect(textOf(find(root(fixture), '.initial'))).toBe('I');

    fixture.componentRef.setInput('src', '/media/other.png');
    fixture.detectChanges();
    expect(find(root(fixture), 'img').getAttribute('src')).toBe('/media/other.png');
  });
});

describe('ob-skeleton', () => {
  it('shows still bars and says what is loading', () => {
    const fixture = render(ObSkeleton, { label: 'Carico le conversazioni' });
    expect(findAll(root(fixture), '.block').length).toBe(3);
    expect(find(root(fixture), '.blocks').getAttribute('aria-hidden')).toBe('true');
    expect(textOf(find(root(fixture), '[role="status"]'))).toBe('Carico le conversazioni');

    fixture.componentRef.setInput('lines', 5);
    fixture.detectChanges();
    expect(findAll(root(fixture), '.block').length).toBe(5);
  });
});

@Component({
  selector: 'lyr-empty-host',
  imports: [ObEmptyState],
  template: `
    <ob-empty-state icon="message-square-more" message="Nessuna conversazione.">
      <button type="button" class="ob-btn ob-btn--primary">Crea un personaggio</button>
    </ob-empty-state>
  `,
})
class EmptyHost {}

describe('ob-empty-state', () => {
  it('shows its icon at 24 px on a large tile, one sentence and the projected action', () => {
    const fixture = TestBed.createComponent(EmptyHost);
    fixture.detectChanges();
    const element = root(fixture);
    const tile = find(element, '.ob-icon-tile.ob-icon-tile--lg');
    expect(find(tile, 'svg').getAttribute('width')).toBe('24');
    expect(find(tile, 'svg').getAttribute('aria-hidden')).toBe('true');
    expect(textOf(find(element, '.message'))).toBe('Nessuna conversazione.');
    expect(textOf(find(element, 'button.ob-btn')).trim()).toBe('Crea un personaggio');
  });
});
