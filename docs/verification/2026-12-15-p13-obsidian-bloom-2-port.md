# Obsidian Bloom 2 port, 2026-12-15

Status: recorded 2026-12-15, for phase P13 and [ADR 0057](../decisions/0057-obsidian-bloom-2.md). Each step of the
port adds its section here. Recorded so far: P13.1, the decision, the roadmap phase, the changelog entry and two new
rules of the frontend style check; P13.2, the new tokens, white text on primary fills, Inter titles, Pixelify Sans
removed, the standard easing and the regenerated notices; P13.3, the Lucide icon pipeline and `ob-icon` sized in
pixels; P13.4, the global primitives, the reworked `ob-*` components and the popover and long-press helpers; and
P13.5, the settings hub, the reference-counted resources store and the runtime status in words. Since P13.3 the screens
show the new palette, radii, type, motion and icons with their old layout.

## P13.1: style check rules

Machine: Windows 11 Pro with Docker Desktop and Node.js 24.22.1. Branch `main`, from `ff64263`, with the change in the
working tree.

### What changed

- `frontend/tools/check-styles.mjs` keeps its color-literal rule and adds two: every `var(--ob-*)` in a `.scss` or
  `.css` file under `frontend/src/` names a custom property that `src/styles/tokens.scss` declares, with names compared
  case-sensitively and SCSS-interpolated names skipped; and no template under `frontend/src/app/`, either a `.html`
  file or the inline `template` string of a component (`.ts`, specs excluded), holds a hex color, a color function or
  a CSS named color in a quoted or unquoted `fill`, `stroke` or `stop-color` attribute. `url(...)` references, `none`,
  `currentColor`, `transparent`, Angular bindings and HTML comments pass. A `fill="..."` written as plain text inside
  an element would also be reported; none exists.
- `frontend/tools/tools.test.mjs` has six new tests: the declared tokens, the token references, the SVG attributes,
  the extraction of inline templates, and one run on a temporary tree per new rule (the SVG one with a `.html` file, a
  component with an inline template and a spec that is skipped). The fixture of the existing tree test now declares
  the token its good stylesheet uses, and the test that runs every rule on the real tree is renamed.

### The tree before the change

The new token rule, run on the tree of `ff64263`, reported 16 problems: `--ob-viewport-height` once (`app.scss`, set at
runtime by `followVisualViewport`, with `100dvh` as the fallback) and `--ob-gutter` 15 times (declared in
`styles/global.scss`, not in `tokens.scss`). The rule was kept as it is, and the tree was changed instead:
`--ob-gutter` and its phone value moved from `global.scss` to `tokens.scss` unchanged, and `tokens.scss` declares
`--ob-viewport-height: 100dvh`, the value the fallback already gave. The inline value that `followVisualViewport` sets
on `<html>` still wins over `:root`. No template, in a `.html` file or inline in one of the 17 components that have
one, held a `fill`, `stroke` or `stop-color` attribute, so the SVG rule found nothing.

### What ran

```text
cd frontend
node --test tools/tools.test.mjs
npm run lint
cd ..
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| `node --test tools/tools.test.mjs` | 12 tests, 12 passed |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1671 links and anchors with 0 broken, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, PSScriptAnalyzer, ruff and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems |

### What has not run

The `unit`, `integration` and `e2e` levels did not run for this step: it changes no component, and the token move only
changes where two custom properties are declared. The strict build of the `lint` level compiled the moved tokens.

## P13.2: tokens, type and motion

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `d6935e8`, with the change
in the working tree.

### What changed

- `frontend/src/styles/tokens.scss` holds the prototype's `styles/tokens.css` 1:1 with the `--ob-` prefix: surfaces,
  lines, accents, text, `--ob-on-primary`, state layers, shadows, gradients, radii, spacing, the `--ob-fs-*` type
  scale, icon sizes, motion, layout widths, safe-area insets and stacking, with the `--ob-gutter` phone value and the
  reduced-motion durations in media queries. `--ob-font-mono` and `--ob-viewport-height` stay as app tokens. The old
  names are aliases of the new values: the table of PORT-MAP, plus `--ob-shadow-overlay` (to `--ob-shadow-lg`) and
  `--ob-font-ui` (to `--ob-font-sans`), and `--ob-px` stays at 2 px for the pixel ornaments. The margin around a screen
  follows the prototype: 32 px, 16 px under 640 px, instead of 24 and 12.
- Text on primary fills: `color: var(--ob-bg)` became `var(--ob-on-primary)` in 21 declarations of 18 stylesheets
  (the primary buttons of every screen, the unread badge of the chat list, the notification badge, and the disabled
  primary buttons of the world links and targets). The 16 hover rules that turned a primary fill into
  `--ob-primary-hover` now use `--ob-primary-strong`, because the alias points to lavender and white on lavender is
  below 2:1. The avatar initials on the user-bubble violet of the chat list, the conversation header and the profile
  use `--ob-on-primary` too: the old lavender is 4.48:1 there.
- Text colors that the new primary no longer carries: links (`styles/global.scss`) and the brand (`app.scss`) are
  `--ob-lavender`, since `--ob-primary` on the background is 3.31:1; inside the user's bubble the time, the
  "modificato" mark and the hints use `--ob-lavender-2` (5.00:1, the muted gray is 4.25:1 there) and the read ticks
  `--ob-tick` (5.90:1); the empty-state icon is lavender.
- Fonts: `@fontsource/pixelify-sans` is uninstalled (`npm uninstall`, so `package.json` and the lock file lost it) and
  its stylesheet left `angular.json`. `styles/typography.scss` sets Inter for every text: body `--ob-fs-body`, `h1`
  `--ob-fs-display` at 700, `h2` `--ob-fs-lead` at 600, `font-synthesis-weight: none`; JetBrains Mono keeps `code`,
  `kbd` and `samp`. The five stylesheets that named `--ob-font-pixel` (brand, placeholder title, three avatar initials)
  use Inter weights instead. The build output has no Pixelify file.
- Motion: the 46 `steps()` timings of 23 stylesheets became `var(--ob-ease-standard)`, `cubic-bezier(0.2, 0, 0, 1)`.
- `conversation-screen.scss` uses the short new names for its spacing, radii, control line and amber (`--ob-sp-*`,
  `--ob-r-*`, `--ob-line-control`, `--ob-amber`; the same values as the aliases) to stay inside the 8 kB component
  style budget: 7.91 kB after the change, measured by building once with the warning level lowered to 7 kB.
- `frontend/tools/build-strict.mjs` removes terminal color sequences before it looks for `WARNING`. The first build of
  this step printed `▲ [WARNING] ... conversation-screen.scss exceeded maximum budget ... 8.14 kB` in colors, and the
  strict build reported 0 problems, because the escape code before `WARNING` hides the word boundary. A new test in
  `tools/tools.test.mjs` covers a colored warning line.
- `THIRD_PARTY_NOTICES.md`, regenerated with `node scripts/notices/generate.mjs`, lost the `@fontsource/pixelify-sans`
  row; `--check` then passed. Lucide joins in P13.3.

### Contrast of the new palette

Computed with the WCAG 2.2 formula from the hex values of `tokens.scss`, by a small Node script outside the
repository. The pairs and ratios are in the Contrast table of [the design system](../design-system.md#contrast).

### What ran

```text
cd frontend
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/accessibility.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 387.07 kB |
| `npx ng test --watch=false` | 47 files, 279 tests, 279 passed |
| `node --test tools/*.test.mjs` | 23 tests, 23 passed |
| `accessibility.spec.mjs` (T-QLT-03) on the `lyrveil-test` stack | 6 tests, 6 passed: `axe` found no violation on the ten screens |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1678 links and anchors with 0 broken, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, PSScriptAnalyzer, ruff and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems |

### What has not run

The other e2e specs, including `responsive.spec.mjs` with the wider screen margin, and the `unit` and `integration`
levels of the backend did not run for this step: it changes stylesheets, fonts and one build tool, and the owner's
test-focus note of 2026-12-09 asks for targeted runs. The screenshots are taken again in P13.12.

## P13.3: Lucide icons

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `7fd8254`, with the change
in the working tree.

### What changed

- `lucide-static` 1.92.0 is in the frontend's `dependencies`, pinned with `npm install --save-exact`, because the sprite
  built from it ships. npm and the lock file give its license as ISC; its `LICENSE` file adds the MIT License of Feather
  for the icons Lucide derived from it.
- `frontend/tools/build-icons.mjs` is rewritten. `REQUIRED_ICONS` lists 57 Lucide names: the ones in use now and the
  ones the prototype draws for controls that later steps port (navigation, status block, chat list and row menu,
  conversation header, find bar and message tools, details, toasts, settings, models, resources and personas), including
  `check-check` for the existing "Letto" read receipt and `upload` for "Ripristina dall'archivio" in the row menu. Icons
  of the prototype's sprite that have no Lyrveil control stay out: `bookmark` ("Ricorda questo", no route), `bell-ring`
  (spontaneous messages, no per-chat route), `camera` (photo detection, no setting), and the ones the prototype only
  kept for the older spec, such as `mic`, `paperclip`, `sparkles` and `heart`. The prototype's `send` is
  `send-horizontal`, as PORT-MAP asks. `build` writes `src/assets/icons/sprite.svg` (one symbol per icon with
  `viewBox="0 0 24 24"`, no fill, stroke `currentColor`, stroke width 2, round caps and joins, after a comment with the
  package version and its full license text) and `src/app/shared/ui/icon-names.ts` (the `IconName` union only). `check`
  fails on a built file that differs, a listed icon missing from the package, an icon that is not plain shapes on those
  stroke attributes, any paint other than `currentColor` or `none` in an icon or in the committed sprite, and an
  installed `lucide-static` that is not the version `package.json` pins.
- The 32 ASCII grids in `src/assets/icons/*.txt` are deleted. The sprite is 20,072 bytes, copied unchanged to
  `/assets/icons/sprite.svg` by `angular.json` as before; its name has no hash, so nginx serves it through the
  revalidated default location (`Cache-Control: no-cache` on the test stack).
- `ob-icon`: `scale` became `size` in CSS pixels, 20 by default, with the default for a size that is not positive;
  `icon.scss` lost `fill` and `crispEdges`, since the symbols carry their paint.
- Call sites: the composer's "Chiedi una foto" shows `image-plus` and "Invia" `send-horizontal`; `ob-empty-state` draws
  its icon at 48 px, with `message-square-more` from the chat list, the conversation, scenarios, worlds, lore and
  personas, and `image` from the gallery; `ob-toast` shows `circle-alert`, `circle-check` or `bell`. The notification
  bell is still the inline path of `notification-center` until the shell step.
- Tests: `tools/build-icons.test.mjs` has 7 tests instead of 6 (icon parsing, the color rule, the license comment, the
  pinned version and the required set, determinism and the committed files, drift and colors in the sprite and the
  names, and a missing, invalid or wrongly versioned icon, on a temporary copy). `shared/ui/display-primitives.spec.ts`
  checks the 20 px default, the label, `size` and its fallback, and the 48 px empty state.
- `THIRD_PARTY_NOTICES.md`, regenerated with `node scripts/notices/generate.mjs`, lists `lucide-static` 1.92.0 ISC;
  `--check` then passed. `docs/licensing.md`, `docs/technology.md` and the README's acknowledgements name Lucide and its
  Feather part; `docs/design-system.md` (Icons and the `ob-empty-state` row) and `docs/frontend.md` describe the new
  pipeline.

### What ran

```text
cd frontend
node --test tools/build-icons.test.mjs
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
node scripts/notices/generate.mjs --check
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/accessibility.spec.mjs specs/smoke.spec.mjs specs/empty-loading.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| `node --test tools/build-icons.test.mjs` | 7 tests, 7 passed |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 387.07 kB, unchanged; the built `assets/icons/sprite.svg` is byte-identical to the source |
| `npx ng test --watch=false` | 47 files, 279 tests, 279 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `node scripts/notices/generate.mjs --check` | Passed |
| `accessibility.spec.mjs`, `smoke.spec.mjs` and `empty-loading.spec.mjs` on the `lyrveil-test` stack | 10 tests, 10 passed: `axe` found no violation on the ten screens or the empty app |
| Visual check on the `lyrveil-test` stack, before the stack went down | A Playwright script outside the repository loaded `/chats` with a search that matches nothing, `/gallery` and a conversation at 1280 x 800 and 390 x 844. Each `ob-icon` had a non-empty box: `message-square-more` and `image` at 48 px, `image-plus` and `send-horizontal` at 20 px. No request failed and the console had no error; the screenshots showed the outlined icons in the text color. The sprite answered 200 as `image/svg+xml` on the first load and 304 on revalidation, both with `Cache-Control: no-cache`, and the served file has 57 symbols, `check-check` and `upload` among them |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1682 links and anchors with 0 broken, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, PSScriptAnalyzer (55 scripts, 0 findings), ruff and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
icon pipeline, three shared components (`ob-icon`, `ob-empty-state`, `ob-toast`) and seven screen templates, and the
owner's test-focus note of 2026-12-09 asks for targeted runs. The chat list rows have no icon yet, so its visual check
covered the empty state only. The screenshots are taken again in P13.12.

## P13.4: primitives, popover and long press

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `cec29b4`, with the change
in the working tree.

### What changed

- Global primitives: the prototype's `styles/components.css` is ported to five partials in
  `frontend/src/styles/components/` (`_buttons`, `_controls`, `_surfaces`, `_menus`, `_layout`), loaded by
  `styles/global.scss`, with the `ob-` prefix: `.ob-btn`, `.ob-icon-btn`, `.ob-link`, `.ob-fab`, `.ob-chip` and
  `.ob-chip-row`, `.ob-searchbox`, `.ob-field` with `.ob-input`, `.ob-textarea` and `.ob-select`, `.ob-switch`,
  `.ob-card`, `.ob-pill`, `.ob-badge`, `.ob-status-dot`, `.ob-list-group` and `.ob-list-row`, `.ob-icon-tile`,
  `.ob-bar`, `.ob-divider`, `.ob-menu` and `.ob-popover`, `.ob-appbar`, `.ob-page`, and the utilities
  `.ob-hide-phone`, `.ob-only-phone`, `.ob-truncate`, `.ob-tnum` and `.ob-long-press`. The prototype's tooltip,
  segmented control, scrim and bottom navigation stay out until the steps that draw them. No screen uses the classes yet;
  the screens switch to them in P13.6 to P13.11. The old `ob-field :is(input, textarea, select)` rule left
  `global.scss`.
- Hover: `tokens.scss` gains `--ob-layer-hover` and `--ob-layer-press`, the state layers as images. The primitives draw
  hover and press as `background-image` over their fill, hover only under `(hover: hover)`. In the screens, the 15
  hover rules of primary buttons that swapped the fill for `--ob-primary-strong` (the low note of P13.2: #7C4DC0 to
  #8650C8 is hard to see) now read `background: var(--ob-layer-hover) var(--ob-primary)`, and the 27 hover rules in 24
  stylesheets that replaced a fill with `--ob-hover` now set `background-image: var(--ob-layer-hover)`, so a card or a
  surface button no longer turns almost the color of the page on hover. `--ob-px` is no longer used; its comment says
  so. White on primary is 5.71:1, 5.03:1 under the hover layer and
  4.55:1 under the press layer, computed with the WCAG formula from the token values.
- Reworked components in `frontend/src/app/shared/ui/`: `ob-avatar` (a circle from 32 to 96 px, 48 by default, the
  picture or the first letter in white on the profile gradient, `ring`); `ob-tabs` (a segmented track, an optional
  icon above each label, a single row of text otherwise, a focusable panel; same keys as before); `ob-gauge`
  (`role="meter"` with its range and `valueText`, the fill cut at the exact proportion and patterned in tiles, tones,
  and a named striped image for an unknown value; `filledSegments` became `gaugeFraction`); `ob-pill` (renders the
  global `.ob-pill` with a tone and `small`; its stylesheet is gone); `ob-dialog` (`variant="drawer"`: anchored right,
  full height, `min(--ob-drawer-w, 100vw)`, sliding in; both variants put focus back on the opener when the browser
  leaves it on the body or inside the closed dialog); `ob-toast` (bottom center, the new surface and icon colors);
  `ob-empty-state` (a 24 px icon on a 48 px tile); `ob-skeleton` (still rounded bars).
- Deleted, after a search of `frontend/src` found no use outside `shared/ui` and its specs: `ob-window`,
  `ob-menu-item`, `ob-bubble`, `ob-button`, `ob-field` and `ob-activity`, with their stylesheets. Their tests left
  `display-primitives.spec.ts` and `control-primitives.spec.ts`; the empty-state test projects a `.ob-btn` instead.
- New helpers: `shared/ui/popover.ts` (`popoverPosition`, `placePopover`, `pointAnchor`, `hasOpenPopover`,
  `menuItemAfterKey`) and `shared/ui/long-press.ts` (the `obLongPress` directive with its `longPress` output). Neither
  has a call site yet: the row menu of the chat list (P13.7) and the message menu (P13.8) use them.
- `ShortcutService.handle` and the conversation's Esc handler return early while `hasOpenPopover()` is true.
- Specs: `popover.spec.ts` (12 tests), `long-press.spec.ts` (9 tests) and `features/shortcuts/shortcut-service.spec.ts`
  (2 tests) are new; `display-primitives.spec.ts`, `control-primitives.spec.ts` and `overlay-primitives.spec.ts` cover
  the reworked components (pill classes, gauge meter and unknown value, avatar initial, size, ring and picture, tabs
  with icons and the focusable panel, the drawer variant and the focus return).
- Docs: `design-system.md` (Primitives rewritten, state layers, Motion, Icons, the dialog note), `frontend.md`
  (Structure), `licensing.md` (the icons keep their drawing; the build re-serializes them) and the P13.3 section above,
  reflowed to 120 columns without other changes.

### What ran

```text
cd frontend
npx ng test --watch=false --include "src/app/shared/ui/**/*.spec.ts" --include "src/app/features/shortcuts/**/*.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/accessibility.spec.mjs specs/smoke.spec.mjs specs/responsive.spec.mjs specs/chat-list.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

The size of each component stylesheet was read by building once with the component style warning lowered to 6 kB
(`angular.json` restored right after).

| Check | Result |
| --- | --- |
| Targeted specs (`shared/ui`, `features/shortcuts`) | 6 files, 55 tests, 55 passed |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 407.36 kB (387.07 kB before), of which the global styles are 33.99 kB; the largest component stylesheet is `conversation-screen.scss` at 7.96 kB (7.91 kB before), every other one under 6 kB |
| `npx ng test --watch=false` | 50 files, 299 tests, 299 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `accessibility`, `smoke`, `responsive` and `chat-list` specs on the `lyrveil-test` stack | 66 tests, 66 passed |
| Visual check on the `lyrveil-test` stack, before the stack went down | A Playwright script outside the repository loaded `/chats` and a conversation at 1280 x 800 and 390 x 844. The screenshots showed both screens readable and laid out as before. Hovering "Nuova conversazione" kept its fill `rgb(124, 77, 192)` with the hover layer over it, and hovering a chat row kept `rgb(28, 28, 39)` with the layer. At 390 px the "Dettagli" dialog opened, and Esc closed it with focus back on "Dettagli". No console error and no failed request |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1683 links and anchors with 0 broken, ruff, mypy, ESLint, the style check and the strict build clean. A first run, before this section existed, failed on the one anchor the roadmap points to here |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes
shared frontend components, global styles and screen hover rules, and the owner's test-focus note of 2026-12-09 asks
for targeted runs. The drawer variant, the popover placement and the long press have unit tests only: no screen uses
them yet, so they get their browser checks with the details (P13.9), chat list (P13.7) and conversation (P13.8) steps.
The screenshots are taken again in P13.12.

## P13.5: settings hub and shared resources

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `a6ef495`, with the change in the
working tree.

### What changed

- `/settings` loads the new `features/settings/settings-screen.ts` instead of the placeholder. The hub uses the global
  `ob-page`, `ob-list-group`, `ob-list-row`, `ob-icon-tile` and `ob-switch` classes, `ob-avatar`, `ob-pill` and
  `ob-icon`: a card with the default persona (read with `PersonasStore.listActive`), its initial, name, **Predefinita**
  and how the characters address the user, then **Le tue persone**; **Generali** with **Lingua dell'interfaccia**
  "Italiano" as text and the **Modalità diagnostica** switch; **Intelligenza artificiale** with **Modelli AI** (the
  active text and image profiles' names from `GET /settings/models`) and **Risorse AI** ("Tutto in locale · scheda
  video" and the card's memory in GB); **Dati** with **Dati e backup**, which links to the `/settings/data`
  placeholder and says "Non ancora disponibile". The persona and settings reads each show a failure with **Riprova**.
- `features/settings/app-settings-store.ts`: `AppSettingsStore` over `GET /settings` and `PATCH /settings`. A change
  shows at once as pending, the switch is disabled until the server answers, a refusal puts the stored value back and
  sets `actionError`, and a read that was sent before a change cannot undo it. `AppSettings` moved from
  `memory.model.ts` to `features/settings/app-settings.model.ts`; the Memory Studio imports it from there.
- `ResourcesStore` is reference-counted: `acquire` and `release` replace the public `start` and `stop`. The first
  holder starts the read, the `gpu.state` subscription and the 3 s poll; the last release stops them; a release
  without a holder does nothing. A new `gpuState` signal gives the newest event's state, else the read's.
  `resources-screen.ts` uses both.
- `core/shell/runtime-status.ts`: `runtimeStatus` maps the eleven GPU states to a state per runtime (`ready`,
  `starting`, `paused`, `error`, and `unknown` for no state or a name the build does not know), `RUNTIME_WORDS` gives
  **Pronto**, **Si avvia…**, **In pausa**, **Non risponde** and **Non disponibile**, `RUNTIME_DOTS` the
  `.ob-status-dot` modifier, and `vramInGigabytes` the card's memory in GB in Italian. The hub uses the last one; the
  status block of P13.6 will use the rest.
- `src/i18n/it.json` gains the hub's text and the four runtime words.
- Specs: `runtime-status.spec.ts` (5 tests), `app-settings-store.spec.ts` (6) and `settings-screen.spec.ts` (9) are new;
  `resources-store.spec.ts` uses `acquire` and `release` and has 3 more tests (`gpuState`, two holders and the last
  release, a release without a holder and a new start); `app.routes.spec.ts` checks the placeholder at `/settings/data`
  and the hub at `/settings`.
- Docs: `frontend.md` (status, Structure, Routes, screens 5, 8, 10 and 12), `configuration.md` (General),
  `testing.md`, ADR 0057 (status, Settings hub), the roadmap and the changelog.

### Left out

As ADR 0057 lists, because no API exists for them: the time zone, the characters' default language, the first-start
notice, the global proactive, photo detection and contextual image switches, and an Info section. As its Deviations
record, the prototype's information buttons beside the interface language and the time zone are not drawn either: the
time zone is out, and the language's note spoke of the characters' default language. The persona card has a violet
wash instead of the prototype's wallpaper strip, which arrives with the conversation in P13.8. **Modelli**, **Risorse AI** and **Le tue
persone** stay in the main navigation until P13.6.

### What ran

```text
cd frontend
npx ng test --watch=false --include "src/app/features/settings/**/*.spec.ts" --include "src/app/features/resources/**/*.spec.ts" --include "src/app/core/shell/runtime-status.spec.ts" --include "src/app/app.routes.spec.ts" --include "src/app/features/memory/**/*.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/accessibility.spec.mjs specs/models.spec.mjs specs/resources.spec.mjs specs/personas.spec.mjs specs/responsive.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Targeted specs (settings, resources, runtime status, routes, Memory Studio) | First run: 7 files, 46 tests, 45 passed and 1 failed (a `settings-screen.spec.ts` test expected a space between the language row's label and value, which Angular strips). The test now reads the row's sublabel; the two settings spec files then passed, 14 tests, and so did the full suite below |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 408.64 kB (407.36 kB before); the lazy `settings-screen` chunk is 13.92 kB |
| `npx ng test --watch=false` | 53 files, 322 tests, 322 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `accessibility`, `models`, `resources`, `personas` and `responsive` specs on the `lyrveil-test` stack | 69 tests, 69 passed, on the stack rebuilt with the final code: `axe` found no violation on the ten screens, `/settings` among them, and `/settings` has one `h1` and no sideways scroll at every size of the responsive spec |
| Visual and behavior check on the `lyrveil-test` stack, before the stack went down | A Playwright script outside the repository loaded `/settings` at 1280 x 800 and 390 x 844 and took full-page screenshots. The switch "Modalità diagnostica" (found by role and name) turned on, `GET /settings` then answered `true`, and turning it off stored `false` again. The link rows are 60 px tall (75 px for **Risorse AI** on the phone, where its sublabel wraps), the page has no sideways scroll, **Modelli AI** opened `/settings/models` and **Dati e backup** the "Dati" placeholder. No console error and no failed request. The first run showed "GB" alone on a line at 390 px; the figure now stays on one line |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1686 links and anchors with 0 broken, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, PSScriptAnalyzer (55 scripts, 0 findings), ruff and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems. It ran before this cell held its own result; only the cell's text changed after it |

### Review round 1

An independent review found one medium problem and three low ones; all four are fixed.
- Medium, keyboard focus: the **Modalità diagnostica** switch was natively `disabled` while its `PATCH` was pending,
  so Chrome moved the focus to the page once the server answered and a second Space did nothing (the reviewer saw
  `document.activeElement` go from the switch to `body`). The switch now stays enabled and focusable while saving, with
  `aria-disabled="true"` and the dimmed look (`.ob-switch[aria-disabled="true"]` in `_controls.scss`); the store
  already refuses an overlapping change, and `toggleDiagnosticMode` puts the switch back to the value shown. It is
  natively disabled only while the settings cannot be read. `settings-screen.spec.ts` asserts `aria-disabled` while
  saving and has a new test: the focus stays on the switch after the answer, a second click while saving sends no
  request, and the next change is sent.
- Low: the neutral icon tile is fixed in the global primitive (`.ob-icon-tile--neutral` now uses `--ob-row-2`, as the
  prototype's settings screen does) instead of a local `.tile-neutral` class; no other screen used the primitive.
- Low: a paragraph of `configuration.md` and two lines of ADR 0057 are rewrapped.
- Low: ADR 0057's Deviations now list the left-out information buttons and the wallpaper strip.

| Check after the fixes | Result |
| --- | --- |
| `npx ng test --watch=false --include "src/app/features/settings/**/*.spec.ts"` | 2 files, 15 tests, 15 passed |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 408.67 kB; the lazy `settings-screen` chunk is 13.87 kB |
| `npx ng test --watch=false` | 53 files, 323 tests, 323 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `accessibility`, `models`, `resources`, `personas` and `responsive` specs on the `lyrveil-test` stack, rebuilt with the fixes | 69 tests, 69 passed |
| Keyboard and visual check on the same stack, before it went down | A Playwright script outside the repository loaded `/settings` at 1280 x 800 and 390 x 844, took full-page screenshots (the neutral tile of **Modalità diagnostica** is visible on its group), reached the switch with Tab and pressed Space twice. At both sizes the focus was still on the switch after each answer, `GET /settings` read `true` after the first Space and `false` after the second, the page had no sideways scroll and the console showed no error |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1686 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems. It ran before this cell held its own result; only the cell's text changed after it |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
frontend only, and the owner's test-focus note of 2026-12-09 asks for targeted runs. The status block that will use
`runtimeStatus` and hold the resources store arrives in P13.6. The screenshots of the demo are taken again in P13.12.
