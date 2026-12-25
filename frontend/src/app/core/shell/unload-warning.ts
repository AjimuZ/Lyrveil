// The browser's own question before the page closes, while something would be lost with it.
import { Injector, Signal, effect } from '@angular/core';

/** Asks before the page is closed or loaded again for as long as `active` is true. Phones may close it all the same. */
export function warnBeforeUnload(active: Signal<boolean>, injector: Injector): void {
  const ask = (event: BeforeUnloadEvent): void => event.preventDefault();
  effect(
    (onCleanup) => {
      if (active()) {
        window.addEventListener('beforeunload', ask);
        onCleanup(() => window.removeEventListener('beforeunload', ask));
      }
    },
    { injector },
  );
}
