// The history step of an overlay (T-IMG-20): Back closes the overlay and leaves the screen where it is.
import { Location } from '@angular/common';
import { EnvironmentInjector, createEnvironmentInjector } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { BackStep } from './back-step';

describe('BackStep', () => {
  let location: Location;
  let overlay: EnvironmentInjector;
  let step: BackStep;

  beforeEach(() => {
    location = TestBed.inject(Location);
    location.go('/chats');
    location.go('/chats/c1');
    overlay = createEnvironmentInjector([BackStep], TestBed.inject(EnvironmentInjector));
    step = overlay.get(BackStep);
  });

  it('closes the overlay at the first Back and leaves the screen at the second', () => {
    const closed = vi.fn();
    step.enter(closed);
    expect(location.path()).toBe('/chats/c1');

    location.back();
    expect(closed).toHaveBeenCalledTimes(1);
    expect(location.path()).toBe('/chats/c1');
    // What the overlay does once it is closed must not go back a second time.
    step.leave();
    expect(location.path()).toBe('/chats/c1');

    location.back();
    expect(closed).toHaveBeenCalledTimes(1);
    expect(location.path()).toBe('/chats');
  });

  it('takes its step out when the overlay closes in another way', () => {
    const closed = vi.fn();
    step.enter(closed);
    step.leave();
    expect(closed).not.toHaveBeenCalled();
    expect(location.path()).toBe('/chats/c1');

    location.back();
    expect(location.path()).toBe('/chats');
  });

  it('adds one step however often it is asked, and works again after a close', () => {
    const closed = vi.fn();
    step.enter(closed);
    step.enter(closed);
    location.back();
    step.enter(closed);
    location.back();
    expect(closed).toHaveBeenCalledTimes(2);
    location.back();
    expect(location.path()).toBe('/chats');
  });

  it('keeps an overlay that opens again before the browser has gone back', () => {
    const closed = vi.fn();
    step.enter(closed);
    // A browser goes back a moment after it is asked to; the test location does it at once.
    const back = vi.spyOn(location, 'back').mockImplementation(() => undefined);
    step.leave();
    step.enter(closed);
    back.mockRestore();
    location.back();
    expect(closed).not.toHaveBeenCalled();

    location.back();
    expect(closed).toHaveBeenCalledTimes(1);
    location.back();
    expect(location.path()).toBe('/chats');
  });

  it('uses the step a reload left behind', () => {
    const closed = vi.fn();
    step.enter(closed);
    overlay.destroy();
    const reloaded = createEnvironmentInjector([BackStep], TestBed.inject(EnvironmentInjector));
    reloaded.get(BackStep).enter(closed);

    location.back();
    expect(closed).toHaveBeenCalledTimes(1);
    location.back();
    expect(location.path()).toBe('/chats');
  });

  it('is forgotten with the overlay', () => {
    const closed = vi.fn();
    step.enter(closed);
    overlay.destroy();
    location.back();
    expect(closed).not.toHaveBeenCalled();
  });
});
