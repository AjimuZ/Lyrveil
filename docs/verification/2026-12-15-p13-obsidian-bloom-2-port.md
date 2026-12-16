# Obsidian Bloom 2 port, 2026-12-15

Status: recorded 2026-12-15, for phase P13 and [ADR 0057](../decisions/0057-obsidian-bloom-2.md). Each step of the
port adds its section here. Recorded so far: P13.1, the decision, the roadmap phase, the changelog entry and two new
rules of the frontend style check; P13.2, the new tokens, white text on primary fills, Inter titles, Pixelify Sans
removed, the standard easing and the regenerated notices; P13.3, the Lucide icon pipeline and `ob-icon` sized in
pixels; P13.4, the global primitives, the reworked `ob-*` components and the popover and long-press helpers; and
P13.5, the settings hub, the reference-counted resources store and the runtime status in words; P13.6, the shell with
its navigation, brand mark, status block and unread total; P13.7, the chats layout with the list beside the
conversation and the redrawn list; P13.8, the redrawn conversation; P13.9, the details; P13.10, the **Personaggi**
screen with `avatar_url` and `occupation` in the character summary; P13.11, the other screens; and P13.12, the old
token names removed, the phone spec, the final documents and every gate. Since P13.11 every screen has the new look.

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

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `a6ef495`, with the change
in the working tree.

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
  shows at once as pending, the switch is `aria-disabled` (still focusable) until the server answers, a refusal puts the
  stored value back and sets `actionError`, and a read that was sent before a change cannot undo it. `AppSettings` moved
  from `memory.model.ts` to `features/settings/app-settings.model.ts`; the Memory Studio imports it from there.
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
time zone is out, and the language's note spoke of the characters' default language. The persona card has a violet wash
instead of the prototype's wallpaper strip, which arrives with the conversation in P13.8. **Modelli**, **Risorse AI**
and **Le tue persone** stay in the main navigation until P13.6.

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

## P13.6: shell

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `13845f7`, with the change
in the working tree.

### What changed

- `core/shell/viewport.ts`: `RAIL_QUERY` (640 px), `LIST_QUERY` (900 px), `SIDEBAR_QUERY` (1280 px) and `DOCK_QUERY`
  (1440 px), `NARROW_QUERY` now under 640 px, and `isChatListUrl` and `isStoriesUrl`. `WIDE_QUERY` (1024 px) still
  docks the context panel until P13.9.
- `app.html`, `app.ts`, `app.scss`: the left column holds the brand row (butterfly, "Lyrveil", bell, and on phones
  **Altre azioni**), the navigation and the status block. Under 640 px the brand row is the chat list's app bar and the
  navigation a bottom bar; a conversation hides both. From 640 px the column is a 72 px rail, from 1280 px a 190 px
  sidebar; it scrolls on short windows. Its divider is an inset shadow, so the navigation is exactly 72 or 190 px wide.
- New components in `core/shell/`: `main-nav.ts` (one `nav`, links outside list items; **Storie** on phones, **Scenari**
  and **Mondi** from 640 px; current on a path and below it; the unread badge on **Chat**, hidden from assistive
  technology, with the count in words as the link's description), `brand-mark.ts` (inline SVG with per-instance
  gradient ids, colors from `--ob-brand-*` through its stylesheet), `status-block.ts` (the section "Stato delle
  risorse", holding `ResourcesStore` only while `RAIL_QUERY` matches), `app-menu.ts` (the phone menu, a native popover
  with the menu keys) and `rail-tip.ts` (positions the rail's fixed tooltips and marks a hovered or focused control
  with `data-tip-off` on Escape until the pointer and the focus have left it, WCAG 1.4.13; the tooltips take the
  pointer when shown, and a `::before` bridges the 12 px gap so the pointer can move onto them).
- `features/chats/unread-total.ts`: a root service that sums `unread_count` over `GET /conversations`, reads again
  300 ms after a burst of `message.*` or `image.completed` events or a resync, and after `changed()`, which
  `ConversationStore` calls after a mark read and `ChatsStore` after archiving, deleting or restoring a chat. A failed
  read keeps the last total; an overtaken read is dropped.
- `features/characters/card-import.ts`: the import of a card or a `lyrveil.character` file, taken out of
  `card-actions.ts` so the app menu can load it on first use (planned for P13.10, done here because the menu needs it).
- `features/notifications/`: one bell; the list is a native popover placed beside the bell; icon buttons for mark read
  and dismiss (their names are unchanged); toasts stay visible when the phone app bar is hidden.
- `index.html`: `viewport-fit=cover`, `theme-color` and the SVG favicon (`src/assets/favicon.svg`, copied to the root by
  `angular.json`). The favicon holds the brand colors as literals, because a favicon cannot read the tokens.
- `src/i18n/it.json`: "Lyrveil" instead of "LYRVEIL", **Immagini** instead of **Galleria** in the navigation,
  **Storie**, the status block's and the menu's text; `nav.models` is gone.
- Specs: `main-nav.spec.ts` (7 tests), `rail-tip.spec.ts` (3), `status-block.spec.ts` (3), `unread-total.spec.ts` (4)
  and `card-import.spec.ts` (3) are new; `viewport.spec.ts` has 3 more tests. E2E: `responsive.spec.mjs` adds 390 x 844
  and 1280 x 800 and checks the bar (five links of at least 44 x 44 px, the bell and **Altre azioni**), the 72 px rail
  and the 190 px sidebar (six links, the bell and the status link), and at 1024 px that a rail tooltip shows on keyboard
  focus and hides on Escape, and that the tooltips of a navigation link and of the status cluster stay while the pointer
  moves onto them, hide on Escape and come back after the pointer has left and returned; `resources.spec.mjs` reaches
  both screens through **Impostazioni** and has a new test of the status block (its words, "di 12 GB", the information
  popover, the link and `axe`); `personas.spec.mjs` reaches **Le tue persone** through **Impostazioni** and looks
  **Chat** up by exact name; `accessibility.spec.mjs` opens **Immagini**; `scenarios.spec.mjs` looks **Scenari** up by
  exact name.
- Docs: `frontend.md` (status, Structure, Routes, the new Shell section, the bell, settings, Risorse AI, personas),
  `design-system.md` (implementation notes), `testing.md`, ADR 0057 (status, Deviations), the roadmap and the
  changelog.

### Left out

- The Scenari / Mondi switch at the top of both screens, which ADR 0057 places with **Storie**: it arrives with those
  screens in P13.11.
- The bell on phone screens other than the chat list: they have no app bar until their own steps, and SPEC puts the
  bell in the chat list's app bar. Toasts still show there.
- The image model's name in the status block: the resources response does not carry it. The text model and the card
  are named only as tooltips.
- Rail tooltips for the bell and the status cluster's parts: the bell keeps its accessible name, and the cluster has
  one tooltip with all its facts.
- Nothing is drawn without behavior: the app menu holds only **Nuovo personaggio**, **Importa una card** and
  **Impostazioni**.

### What ran

```text
cd frontend
npx ng test --watch=false --include "src/app/core/shell/**/*.spec.ts" --include "src/app/features/chats/**/*.spec.ts" --include "src/app/features/characters/card-import.spec.ts" --include "src/app/features/characters/card-actions.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/responsive.spec.mjs specs/accessibility.spec.mjs specs/smoke.spec.mjs specs/notifications.spec.mjs specs/personas.spec.mjs specs/resources.spec.mjs specs/scenarios.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Targeted specs (shell, chats, card import and actions) | 10 files, 54 tests, 54 passed |
| `npm run lint` | First run: 2 ESLint errors (the menu's `div` had a key handler without being focusable; a `[style.--value]` binding in a template). Both fixed (`tabindex="-1"` on the menu, the value as a host property). Then: ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 436.22 kB (408.67 kB before), and 436.47 kB after the fix below. The card import code stays in a lazy chunk |
| `npx ng test --watch=false` | 57 files, 343 tests, 343 passed (the new `status-block.spec.ts` had first failed on how it read the rows' text, and was fixed before this run) |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `responsive`, `accessibility`, `smoke`, `notifications`, `personas`, `resources` and `scenarios` specs on the `lyrveil-test` stack | First run: 93 tests, 83 passed and 10 failed. Eight failures were one `axe` violation, `label-content-name-mismatch` on the status block's link, whose `aria-label` summary did not start with its visible words; two were the new tests, whose locators found both status links (the hidden cluster is still in the accessibility tree from 1280 px because its `display: none` rule came before the cluster's own rule). The full link is now named by its own text after a hidden "Risorse AI: tutto in locale." (WCAG 2.5.3), the cluster keeps the summary as its label, and the 1280 px rules come last. After the fix, on the rebuilt frontend: 93 tests, 93 passed |
| Visual check on the same stack, before it went down | A Playwright script outside the repository took `/chats` and `/settings` at 1440 x 900, 1024 x 900, 768 x 1024 and 390 x 844, plus the rail tooltip at 1024, the phone menu at 390 and the bell popover at 1440, and they were compared with the prototype's `list/final-1280.png`. The sidebar (brand row with the bell, active pill, labelled links, the status block with "Tutto in locale", the words, the dots and the bar) matches the prototype's look; the rail shows the butterfly, the bell, six icons and the status cluster, with the tooltip beside the icon; the phone shows the app bar and the five-item bottom bar with the active pill |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1692 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 436.47 kB). It ran before this cell held its own result; only the cell's text changed after it |

### Review fixes

An independent review of the change above found that the rail's tooltips (the navigation labels and the status
cluster's tooltip, from 640 to 1279 px) failed WCAG 1.4.13: Escape did not hide them, and they vanished when the
pointer moved onto them (`pointer-events: none` across a 12 px gap), while they cover the screen beside the rail. The
prototype handles both (its `data-tip-off` on Escape and its `::before` hover bridge), and the port had dropped that.
Fixed:

- `rail-tip.ts`: Escape anywhere marks a hovered or focused control with `data-tip-off`; the mark stays until the
  control is neither hovered nor focused. `main-nav.scss` and `status-block.scss` show a tooltip only on a control
  without the mark, give it the pointer while it shows, and bridge the gap with a `::before`.
- `rail-tip.spec.ts` (3 unit tests) and three e2e tests in `responsive.spec.mjs` (at 1024 x 768: keyboard focus and
  Escape on **Impostazioni**; pointer onto the tooltip, Escape, leave and return, for **Immagini** and for the status
  cluster).
- The cluster's summary had agreement errors ("immagini pronto", "immagini non disponibile"). It is now in a
  label-value form: "Risorse AI: tutto in locale. Testo: pronto; immagini: in pausa; scheda video: 5,2 di 12 GB."
- `frontend.md` said that both status links are named by the summary; it now says the full link is named by its own
  words after the hidden prefix and only the cluster carries the summary. The `rail-tip.ts` comment no longer names a
  `rail-tip` class that does not exist.

```text
cd frontend
npx ng test --watch=false --include "src/app/core/shell/**/*.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/responsive.spec.mjs -g "rail tooltips"
npx playwright test specs/responsive.spec.mjs specs/accessibility.spec.mjs specs/smoke.spec.mjs specs/notifications.spec.mjs specs/personas.spec.mjs specs/resources.spec.mjs specs/scenarios.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Shell specs | 7 files, 38 tests, 38 passed |
| `npm run lint` | First run: 1 ESLint error (a non-null assertion in the new `rail-tip.spec.ts`), fixed. Then: ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 437.40 kB |
| `npx ng test --watch=false` | 58 files, 346 tests, 346 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| The three rail tooltip tests | 3 passed |
| `responsive`, `accessibility`, `smoke`, `notifications`, `personas`, `resources` and `scenarios` specs on the `lyrveil-test` stack | 96 tests, 96 passed |
| Visual check on the same stack, before it went down | `/chats` and `/settings` at 1440 x 900, 1024 x 768, 768 x 1024 and 390 x 844 look as in the first check; at 1024 the **Immagini** tooltip stays with the pointer on it and is gone after Escape. The cluster's name read "Risorse AI: tutto in locale. Testo: pronto; immagini: in pausa; scheda video: 1,5 di 12 GB." |
| `scripts\lyrveil.cmd test lint` | Passed (exit 0): 142 Markdown files, 1692 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 171 catalog tests named by an exit, 57 ADRs with 0 incomplete, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 437.40 kB). It ran before this cell held its own result; only the cell's text changed after it |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
frontend only, and the owner's test-focus note of 2026-12-09 asks for targeted runs. The chat list beside the
conversation (P13.7) is not built, so the shell around a conversation from 900 px still shows the old single pane.

## P13.7: chats layout and chat list

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `96b668c`, with the change
in the working tree. Run on 2026-12-16.

### What changed

- `app.routes.ts`: `chats` is a parent route that loads `lyr-chats-layout`, with three children: `''` (the placeholder
  pane), `:conversationId` (the conversation) and `:conversationId/details` (the conversation too, until P13.9). The
  old paths keep working.
- `features/chats/chats-layout.*`: the list and a pane with the child route. From 900 px (`LIST_QUERY`) they stand
  side by side, the list `--ob-list-w` wide with a two-tone divider; under 900 px only one of them shows. The list
  gets the open chat's id from the address and its heading level: `h1` while no chat is open, `h2` while the
  conversation holds the `h1`. Nothing opens a chat by itself.
- `features/chats/chat-placeholder.*`: the wallpaper, dimmed with tokens, and an opaque card "Nessuna chat aperta"
  with a hint; no heading and no button.
- `features/chats/chat-list-screen.*`, redrawn after the prototype's `partials/list.html` and `styles/list.css`: the
  title row with **Chat** and a **+** (**Nuova conversazione**), visually hidden on phones, where a FAB with the same
  name replaces the **+**; the search box with a hidden label and the placeholder "Cerca nelle conversazioni…"; the
  **Attive** and **Archiviate** chips; `ul` "Conversazioni" with rows of an `ob-avatar` (60 px, 52 px on phones), the
  title, the character's name when it differs, a pin icon with the hidden word **Fissata**, the time (lavender while
  unread), the preview or the lavender activity hint, the unread badge, and `aria-current="page"` on the open chat.
  The row menu is a native popover inside the `li`, opened by **Azioni per ‹titolo›** (revealed by opacity on hover
  and keyboard focus), a long press, a right click or the context-menu key; its items keep their names, the arrow
  keys move between them, and **Elimina** keeps the undo notice. Deleting the open chat returns to `/chats`. Ctrl+K
  and Ctrl+N act once no chat is open.
- `features/chats/chats-store.ts`: `changed()` reloads the rows while the list follows; `conversation-store.ts` calls
  it after the read mark, so the list beside the chat clears the badge.
- `features/conversation/conversation-screen.*`: from 900 px the header has no **Torna alle conversazioni**; the note
  of a chat that cannot be opened offers it as a link instead. No style was added to the conversation's stylesheet.
- `shared/ui/long-press.ts`: the event says whether the pointer is still `held`; `afterRelease` runs a callback after
  the release, so a menu opened by a long press is not closed by the light dismiss of that release; the click of a
  release long after the press fired is swallowed too.
- Low notes of P13.6: in the rail (640 to 1279 px) the notification list opens to the right of the rail, level with
  the bell (`besideColumn` in `popover.ts`); a shown rail tooltip is placed again when the column scrolls
  (`rail-tip.ts`).
- `src/assets/images/wallpaper-wide.webp` (53,168 bytes, 1216 x 832): the prototype's `assets/img/wallpaper-wide-alt.png`
  (corrected in P13.8; this line first named `wallpaper-wide.png`), a local NoobAI-XL 1.1 render with no people,
  converted to WebP (quality 85) without metadata; origin in `licensing.md`.
- `src/i18n/it.json`: `screen.chats` is "Chat"; the search placeholder; the list's name and the placeholder's text.
- Specs: `chats-layout.spec.ts` (3 tests) is new; `app.routes.spec.ts` flattens child routes, lists the details path
  and checks the children (1 more test); `chats-store.spec.ts` (1 more), `long-press.spec.ts` (3 more, and `held` in
  the expected events), `popover.spec.ts` (1 more) and `rail-tip.spec.ts` (1 more). E2E: the `h1` "Conversazioni"
  becomes "Chat" (exact) in `smoke`, `chat-list`, `conversation`, `conversation-stream`, `reply-stream`,
  `image-request` and `empty-loading`; `read-state` and `conversation-stream` go back through the navigation's
  **Chat**; rows are looked up in the list "Conversazioni" and bubbles in the list "Messaggi" (`support/chats.mjs`,
  `chat-list`, `read-state`, `avatar`, `conversation`, `conversation-stream`, `responsive`); `avatar` reads the
  picture as `ob-avatar img`.
- Docs: `frontend.md` (status, Structure, Routes, Shell, screen 1, Keyboard), ADR 0057 (Deviations),
  `licensing.md` (the wallpaper), `configuration.md` (how **Le tue persone** is reached), the roadmap and the
  changelog.

### Left out

- The prototype's tooltip on the **+**: the button's name says what it does, and the FAB has the same name.
- A separately styled "Tu:" in the preview: the catalog's single string "Tu: ‹testo›" stays.
- Every control drawn has behavior today; no control of the prototype's list lacks a backend.

### What ran

```text
cd frontend
npx ng test --watch=false --include "src/app/features/chats/**/*.spec.ts" --include "src/app/app.routes.spec.ts" --include "src/app/shared/ui/long-press.spec.ts" --include "src/app/shared/ui/popover.spec.ts" --include "src/app/core/shell/rail-tip.spec.ts" --include "src/app/features/conversation/conversation-store.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/chat-list specs/read-state specs/smoke specs/empty-loading specs/avatar specs/accessibility specs/conversation.spec.mjs specs/conversation-stream specs/reply-stream specs/image-request specs/responsive specs/notifications
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Targeted specs (chats, routes, long press, popover, rail tooltip, conversation store) | First run: 9 files, 66 tests, 64 passed and 2 failed, both in the new `chats-layout.spec.ts`: its heading lookup also matched the new-chat dialog's `h2`, and it read the rows before the store's answer had settled. The spec now looks only in the title row and waits one task after the answer. Then: `chats-layout.spec.ts` 3 tests, 3 passed |
| `npm run lint` | First run: 1 ESLint error (the row menu's `div` had a key handler without being focusable); fixed with `tabindex="-1"`. Then: ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 438.69 kB; the layout and the list are the lazy chunk `chats-layout` (22.57 kB) |
| `npx ng test --watch=false` | 59 files, 356 tests, 356 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| The twelve e2e specs on the `lyrveil-test` stack | 110 tests, 110 passed, on the first run |
| Visual and behavior check on the same stack, before it went down | A Playwright script outside the repository took `/chats` and an open chat at 1440 x 900, 1024 x 900, 768 x 1024 and 390 x 844, and compared them with the prototype's `list/final-1672-aiko.png`, `final-1280.png` and `final-390.png`. From 900 px the list stands beside the placeholder or the chat; the title row, search box, chips, 82 px rows with 60 px avatars, hairlines, lavender unread times and badges, and the violet open row match the prototype; on phones the rows are 72 px with 52 px avatars and the FAB shows. Exactly one **Nuova conversazione** is visible at each size; the `h1` is "Chat" on `/chats` and the chat's title on an open chat; no sideways scroll. The menu opened by **Azioni per…** takes focus on **Fissa in alto**, Down moves to **Archivia**, Esc closes it and returns focus to the button; a right click and a 800 ms mouse hold open it without following the link; a touch hold on the phone opens it after the finger lifts, without navigating, and the FAB steps aside. Ctrl+K from an open chat lands on `/chats` with the search field focused; `/chats/<id>/details` shows the conversation with its row current; the not-found note offers **Torna alle conversazioni**. At 1024 x 420 the bell's list opens 6 px right of the rail; a focused or hovered rail link's tooltip follows a scroll of the column (318 to 278 px, 318 to 310 px) |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1696 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 438.69 kB). It ran before this cell held its own result; only the cell's text changed after it |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
frontend only, and the owner's test-focus note of 2026-12-09 asks for targeted runs. At 1024 to 1439 px the open chat
keeps the old conversation layout with the context panel docked (`WIDE_QUERY`), so beside the list the messages and
the composer have about 310 px; nothing overflows (the `responsive` spec passed), but the composer wraps its buttons
until P13.8 and P13.9 redraw the conversation and the details.

## P13.8: conversation

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `dddadd9`, with the change
in the working tree. Run on 2026-12-16.

### What changed

- `features/conversation/conversation-header.*` (new, `lyr-conversation-header`): the header moved out of the screen
  first, so the screen's stylesheet had room. 72 px with a 56 px `ob-avatar`, the name as the `h1`, and the status
  line kept mounted as `role="status"`, lavender, empty and without height while idle. **Torna alle conversazioni**
  only below 900 px; **Cerca nella chat** (`aria-expanded`) emits `find`; **Dettagli** (`panel-right`,
  `aria-expanded`, hidden under 640 px); **Altre azioni**, a WAI-ARIA menu in a native popover with **Apri il
  profilo**, **Memoria**, **Fissa in alto** / **Rimuovi dalla cima**, **Archivia** / **Ripristina dall'archivio** and
  **Elimina la chat** (deletes, then `/chats`). Under 640 px: the phone app bar, a 40 px avatar, and the avatar and the
  name as one link **Dettagli di ‹nome›** to `/chats/:id/details`. While a message is selected, the selection bar
  (group **Messaggio selezionato**: **Chiudi la selezione**, "1", and the message's icon actions) replaces the bar
  and takes the focus.
- `features/conversation/conversation-composer.*` (new): the field with **Chiedi una foto** (`image-plus`) inside and
  the round 48 px **Invia** (`send-horizontal`); the textarea grows with its text up to 176 px; the counter from 7000
  characters and the refusal over 8000 (`COUNTER_FROM` moved here); Enter, Shift+Enter and ArrowUp keep their
  behavior. On phones the field is a 22 px pill with 16 px text and both buttons are at least 44 px.
- `features/conversation/chat-find.*`: the prototype's find bar, a search box, the count and ghost icon buttons with
  the same names; under 640 px it takes the app bar's place and its close button is a back arrow.
- `features/conversation/conversation-screen.*`: the wallpaper as a layer of a new stage under the scroll box, the
  placeholder's picture and dim; bubbles with a 14 px radius, the time inline and a tail on the first bubble of a run
  (`MessageRow.groupStart`, `message-group.ts`); **Oggi** and **Ieri** separators (`relativeDay` in `day-label.ts`) on
  a glass chip; the read checks as `check` and `check-check` icons named **Inviato** and **Letto**; the image with its
  time on a glass chip, at most 360 px wide; the prototype's typing dots; icon tools at the top of the row on its empty
  side, on hover and focus; a long press selects one message on phones and touch screens (`SELECT_QUERY`); buttons
  and fields are the global `.ob-*` classes. `openFind()` serves Ctrl+F and the header. Esc leaves the selection,
  then the find bar, the editor and a delete confirmation, and does nothing while a popover is open. The context panel
  docks from 1440 px (`DOCK_QUERY`; `WIDE_QUERY` is removed from `viewport.ts`) and is an `ob-dialog` drawer below; the
  new `details` input (route data on `/chats/:id/details`) opens it with the chat and returns to `/chats/:id` when it
  closes. The docked column stays 320 px.
- `features/conversation/conversation-store.ts`: `togglePin`, `toggleArchive` and `removeChat` run the list's actions
  through `ChatsStore` and keep the open chat's copy in step, or copy the list's failure into `actionError`.
- `shared/ui/long-press.ts`: `[obLongPress]` takes a boolean; off, it neither starts a timer nor takes the context
  menu.
- `src/i18n/it.json`: `conv.find.open`, `conv.day.today`, `conv.day.yesterday`, `conv.details.of`, `conv.menu.label`,
  `conv.menu.memory`, `conv.menu.delete`, `conv.selection.label`, `conv.selection.close`.
- Specs: `conversation-screen.spec.ts` (new, 4 tests: the header's search and Esc with and without an open popover,
  which step 4 left open; **Oggi** and **Ieri**; the tails of a run; the header menu's pin), `message-group.spec.ts`
  (new, 2 tests), `day-label.spec.ts` (1 more), `long-press.spec.ts` (1 more), `conversation-store.spec.ts` (2 more),
  `app.routes.spec.ts` (the details route data). E2E: `responsive.spec.mjs` expects the docked panel from 1440 px and
  on phones opens the details through **Dettagli di ‹nome›**; `performance.spec.mjs` looks for the conversation's own
  `.scroller`, since from 900 px the chat list beside it has one too.
- Docs: `frontend.md` (status, Routes, Shell breakpoints and the reflowed **Chat** line, screen 2), `design-system.md`
  (the sidebar note now says the list is the first column of `lyr-chats-layout` since P13.7, and the conversation
  note), ADR 0057 (Deviations), `licensing.md` (where the wallpaper shows), the roadmap and the changelog. In the P13.7
  section above, the wallpaper's source is corrected to `assets/img/wallpaper-wide-alt.png`.

### Left out

- **Ricorda questo** on a message: no route remembers a chosen message.
- Search on the server: the backend route `GET /conversations/{id}/search` exists, but the frontend does not call it
  yet, so **Cerca nella chat** opens the find bar over the loaded messages only.
- Cancelling an image from its bubble: no control, as before.
- The prototype's avatar beside each bubble and its folded "Azioni del messaggio" toolbar: see ADR 0057, Deviations.
- Multi-select: the selection bar acts on one message, because no action works on several.
- The details drawer and page of ADR 0057: P13.9. The context panel stays as it was, docked from 1440 px.

### What ran

```text
cd frontend
npx ng test --watch=false --include src/app/features/conversation/conversation-screen.spec.ts --include src/app/features/conversation/conversation-store.spec.ts --include src/app/app.routes.spec.ts
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/conversation specs/conversation-stream specs/reply-stream specs/image-request specs/performance specs/zz-diagnose specs/read-state specs/chat-list specs/accessibility specs/responsive
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Targeted specs (conversation screen, conversation store, routes) | First run: 3 files, 26 tests, 25 passed and 1 failed, in the new screen spec: it answered the read mark with an empty object, which the store took as the chat. The spec now answers it with the chat. Then: 4 tests, 4 passed |
| Style sizes | Measured by a build with the component style warning lowered to 2 kB for one run, then restored: `conversation-screen.scss` 7.56 kB, `conversation-header.scss` 2.04 kB, `conversation-composer.scss` and `chat-find.scss` under 2 kB. An earlier draft of the screen's stylesheet was 8.11 kB; the alternatives' arrows became `.ob-icon-btn` and the panel styles were merged |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 439.01 kB; the conversation is the lazy chunk `conversation-screen` (77.09 kB) |
| `npx ng test --watch=false` | 61 files, 366 tests, 366 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| The ten e2e specs on the `lyrveil-test` stack | First run: 104 tests, 98 passed, 2 failed and 4 did not run. `performance` found two `.scroller` elements (the chat list's and the conversation's) and now scopes the locator to `lyr-conversation-screen`; `responsive` at 1440 px measured the docked panel at 374 px, because the screen used `--ob-panel-w` (the width of P13.9's details), and the panel is back to 320 px; the 4 tests after it in the serial block did not run. Second run, after rebuilding the frontend: 104 passed. Final run, after the last style changes (the dim of the wallpaper, the tools and the image width) and a rebuild: 104 passed; the 10,000-message timings were open 257 ms, 199 pages with a mean of 67 ms, at most 54 rows drawn, scroll frames of 17 ms on average |
| Visual and behavior check on the same stack, before it went down | A Playwright script outside the repository made a chat with text, an image reply and the find bar, and took it at 1440 x 900, 1024 x 768, 768 x 1024 and 390 x 844, compared with the prototype's `conversation/final-w1440.png`, `final-w1024.png`, `final-w1440-find.png`, `final-p390.png`, `final-p390-find.png` and `final-p390-select.png`. The stack's fake image service draws a 1 px image, so the script served the prototype's sample photo for `/media/images/*`. The header, the dimmed wallpaper, the bubbles with inline times and checks, the **Oggi** chip, the image with its caption, the find bar (**2 di 2**, the current match ringed), the composer and the phone app bar match the prototype's structure; the avatars are initials because the test characters have no picture. A mouse hold of 800 ms at 390 px opened the selection bar with the focus on **Chiudi la selezione**; hovering a reply at 1440 px showed its tools at the row's right; **Altre azioni** opened the menu under its button. No sideways scroll at the four sizes. Two drafts were corrected after this check: the tools first sat over the bubble's corner when the list was narrow, and the image bubble took the caption's width |
| `scripts\lyrveil.cmd test lint` | Passed: 142 Markdown files, 1699 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 57 ADRs with 0 incomplete, 171 catalog tests named by an exit, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 439.01 kB). It ran before this cell held its own result; only the cell's text changed after it |

### Review round 1

An independent review found two medium problems and four low ones; all six are addressed.

- Medium, the counter: the composer drew an empty pill (20 x 6 px) above **Invia** in every chat, because the
  template's `@if`/`@else` left spaces in `p#composer-count`, so `.counter:empty` never matched. The paragraph now holds
  only `{{ counterText() }}`, one computed that returns the refusal, the count or `''`. The new
  `conversation-composer.spec.ts` (2 tests) asserts the empty text and `display: none` below 7000 characters, the count
  from 7000 and the refusal over 8000.
- Medium, the docs: `frontend.md` and the **Left out** list above said `GET /conversations/{id}/search` does not
  exist. It does (`backend/src/lyrveil/api/messages.py`, [API](../api.md)); both now say that the frontend does not
  call it yet, so **Cerca nella chat** searches the loaded messages only.
- Low, focus after a touch long press: with a real touch gesture, the browser's own long-press handling moved the
  focus to `main` after the selection bar took it, so Esc did nothing. `ConversationScreen.select` now gets the
  gesture, and while the finger is still down it calls the header's new `focusSelection()` once the pointer is released
  (`afterRelease`), which puts the focus back on **Chiudi la selezione** if it left the header.
- Low, the details route: `/chats/:id` and `/chats/:id/details` are two routes, so opening or closing the phone details
  builds the screen again and reloads the chat. It stays for now; `frontend.md` (context panel) and the roadmap's P13.9
  item record that P13.9 must keep the chat mounted.
- Low: the P02.6b paragraph of `frontend.md` says the tools were always shown without hover only until P13.8, and is
  reflowed; `conversation-screen.html` is re-indented inside its new wrappers.

| Check after the fixes | Result |
| --- | --- |
| `npx ng test --watch=false --include src/app/features/conversation/conversation-composer.spec.ts` | 1 file, 2 tests, 2 passed |
| `npx ng test --watch=false --include src/app/features/conversation` | 9 files, 43 tests, 43 passed |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 439.01 kB; lazy `conversation-screen` chunk 77.18 kB |
| Style sizes (a copy of `frontend/` outside the repository, built with the component style warning at 0.5 kB) | `conversation-screen.scss` 7.56 kB, `conversation-header.scss` 2.04 kB, `conversation-composer.scss` 1.77 kB, `chat-find.scss` 939 B |
| `npx ng test --watch=false` | 62 files, 368 tests, 368 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| The ten e2e specs on the `lyrveil-test` stack, rebuilt with the fixes | 104 passed (1.3m) |
| `performance.spec.mjs` again, with the JSON reporter for its timings | 2 passed; 10,000 messages: open 249 ms, 199 pages with a mean of 68 ms and a maximum of 134 ms, at most 54 rows drawn, scroll frames 17 ms on average and 19 ms at most, newest in 52 ms; gallery of 1,000 images: first page 156 ms, all pages 1979 ms |
| `personas.spec.mjs` on the same stack | 2 passed |
| Visual and behavior check on the same stack, before it went down | A Playwright script outside the repository made a chat with text, an image reply and the find bar at 1440 x 900, 1024 x 768, 768 x 1024 and 390 x 844, compared with the prototype's `conversation/final-w1024.png`: no sideways scroll, the find bar counted **2 di 2** at every size, and `#composer-count` was empty with `display: none` (no pill). With Pixel 7 emulation and a CDP touch press of 800 ms, the selection bar opened with the focus on **Chiudi la selezione**, Esc closed it and the focus went to **Cerca nella chat**; a second press and **Chiudi la selezione** did the same. At 7000 characters the pill read "7000 / 8000"; at 8001 it read the refusal with `.over` and **Invia** was disabled. **Dettagli di ‹nome›** opened `/chats/:id/details` and closing returned to `/chats/:id`; the menu listed its five items and Esc returned the focus to **Altre azioni**. Phone targets: 44 x 44 px, **Invia** 48 x 48 px. No console error |
| `scripts\lyrveil.cmd test lint` | Passed (exit 0): 142 Markdown files, 1701 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 171 catalog tests named by an exit, 57 ADRs with 0 incomplete, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 439.01 kB). It ran before this cell held its own result; only the cell's text changed after it |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
frontend only, and the owner's test-focus note of 2026-12-09 asks for targeted runs. `personas.spec.mjs` ran only in
review round 1. The long press was checked with a mouse hold and with Chrome's touch emulation, not on a real touch
screen.

## P13.9: details

Machine: Windows 11 Pro with Docker Desktop 29.9.2 and Node.js 24.22.1. Branch `main`, from `9bfee4f`, with the change
in the working tree. Run on 2026-12-16.

### What changed

- `features/conversation/details/` (new): `ConversationDetailsStore`, provided by the conversation screen, holds the
  form (`docked` from 1440 px, `drawer` from 640 px, `page` below), whether the details are shown (the docked column
  unless collapsed, the drawer while open, the page while its URL is current), the chat, the selected section, and
  the parts it reads: the character (`GET /characters/{id}`), the primary avatar (`/assets?kind=avatar`), the
  relationship and its history, the eight newest active or uncertain memories of the chat and the chat's four newest
  images. Each part keeps its own error, and an answer for a chat that is no longer open is dropped. `open()` on a
  phone navigates to `/chats/:id/details`; `close()` from a page entered from the chat calls `Location.back()`,
  otherwise it replaces the URL with the chat. `lyr-conversation-details` renders the bar, the hero, the head, the
  phone quick actions and `ob-tabs` over four sections: `lyr-details-overview`, `lyr-details-memories`,
  `lyr-details-relationship` and `lyr-details-chat` (the persona with `data-testid="context-persona"`, **Cosa sa di
  te** with **Salva la nota** and **Nota salvata.**, the world links, pin, archive and **Elimina la chat**).
  `lyr-details-failure` shows a part's failure with **Riprova**.
- `app.routes.ts`: the conversation route has the componentless children `''` and `details`, so the screen stays
  mounted between `/chats/:id` and `/chats/:id/details`; the `details` input and route data of P13.8 are gone, and
  `details` carries the title key `screen.conversationDetails`.
- `features/conversation/conversation-screen.*`: the old context panel and its note, docked state and dialog are
  removed; the screen follows the chat and every `NavigationEnd` into the store, renders the details as an `aside`, an
  `ob-dialog` drawer or the page, and hides (`hidden`) the chat while the page shows. **Cerca** on the page returns to
  the chat and opens the find bar.
- `core/shell/viewport.ts`: `isDetailsUrl`. `core/shell/focus.ts`: the heading that takes the focus after a navigation
  is the first `main h1` outside a `[hidden]` or `[inert]` part.
- `shared/ui/dialog.*`: a `flush` option. `shared/ui/tabs.*`: a `sticky` option with `--tabs-top`.
- `features/memory/memory-studio-screen.*`: a `tab` input (query `tab`: `memories`, `events`, `relationship` or
  `summaries`) that picks the first tab; the tab signal is now `activeTab`. `features/gallery/gallery-screen.ts`: a
  `character` input (query `character`) that loads the gallery filtered on that character.
- `context-panel-storage.ts`: its comment; the key `lyrveil.context-panel` stays, so an earlier choice holds.
- `src/i18n/it.json`: `screen.conversationDetails` and the `conv.details.*` texts of the details.
- Specs: `details/details.spec.ts` (new, 12 tests: the form per width, collapse and its memory, the drawer and a width
  change, `Location.back()` from a page entered from the chat, the replace of a page loaded directly, the details URL
  on a wider screen, a page that widens, the reads with one failing part, a dropped answer, and the docked, drawer and
  page renderings in the screen), `focus.spec.ts` and `viewport.spec.ts` (1 more each), `app.routes.spec.ts`
  (componentless children inherit their parent's screen). E2E: `details.spec.mjs` (new, 6 tests), `responsive.spec.mjs`
  (the docked column at `--ob-panel-w`, the drawer from 640 to 1439 px, the phone page with its `h1` and **Torna alla
  chat**), `personas.spec.mjs` (opens the **Chat** tab).
- Docs: `frontend.md` (the status paragraph now says when the P08 specs ran, Routes, Persistence, Shell, screen 2 with
  the details section and the Tests bullet with `conversation-composer.spec.ts`, and the panel mentions in screens 5,
  7, 11 and 12), `design-system.md` (the conversation note, `ob-tabs` and `ob-dialog`), ADR 0057 (Deviations), the
  roadmap and the changelog. The requirements R-UI-07 and R-UI-08 still hold as written (a collapsible panel on the
  desktop, secondary panels on request on phones); P13.12 rewords them.

### Left out

- **Messaggi spontanei** and its frequency in the **Chat** tab: no route stores proactive settings per chat.
- The phone hero's **Altre azioni** menu: its items (pin, archive, delete) are already in the **Chat** tab.
- A lightbox for the chat's images: the thumbnails open the original in a new tab, as in the conversation.
- A live refresh when memories change: the backend publishes no `memory.updated`; the details read again when shown
  and after each finished reply.
- The optional low note of P13.8, the user message's tools anchored next to its bubble: not done in this step.

### What ran

```text
cd frontend
npx ng test --watch=false --include "src/app/features/conversation/details/**/*.spec.ts"
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/conversation.spec.mjs specs/conversation-stream specs/read-state specs/chat-list specs/accessibility specs/responsive specs/avatar specs/personas specs/memory-studio specs/gallery specs/details
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| `npm run build` before the specs | Strict build 0 problems on the first run |
| `npm run lint`, first run | 2 ESLint errors: `autofocus` on the drawer's close button (`no-autofocus`) and an aliased input on the Memory Studio (`no-input-rename`). The drawer now focuses **Chiudi i dettagli** after it opens, and the studio's input is named `tab` with the signal renamed `activeTab`. Then: ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npx ng test --watch=false`, first run | The build failed in `app.routes.spec.ts` (TS2345: the flattened routes kept `children: undefined`, refused under `exactOptionalPropertyTypes`); the spec now drops `children` before it returns a route. Then: 62 files, 370 tests, 370 passed |
| `details.spec.ts` | 1 file, 12 tests, 12 passed on the first run |
| `details`, `personas` and `responsive` specs on the `lyrveil-test` stack, first run | 86 tests, 74 passed, 5 failed, 7 did not run. The drawer was measured while it slid in (now after `settleAnimations`, and its width rounded: it was 430.00006 px); `axe` found `heading-order` on the phone page, whose `h1` was followed by the cards' `h3` (the page now has a hidden `h2` with the selected tab's name); `personas` found two elements named **Cosa sa di te** (the note card was a `section` labelled by its title, now a plain card). After a rebuild: 85 passed and 1 failed, a locator that matched the find bar's `search` region and its field; it now asks for the `searchbox`. Then `details.spec.mjs`: 6 passed |
| The eleven e2e specs on the `lyrveil-test` stack | 110 tests, 110 passed (1.3m). After the last changes (long lines reflowed, line endings back to LF) and a rebuild of the stack: 110 passed (1.1m) |
| `npm run lint` (final) | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` (final) | Strict build 0 problems, no budget warning; initial total 438.93 kB; the lazy chunk `conversation-screen` 126.67 kB (it holds the details), `memory-studio-screen` 56.45 kB, `gallery-screen` 16.89 kB |
| Style sizes (each stylesheet compiled alone with `sass`, compressed; Angular's encapsulated output is slightly larger) | `conversation-screen.scss` 6.60 kB, `conversation-details.scss` 3.74 kB, `details-relationship.scss` 2.57 kB, `details-overview.scss` 2.13 kB, the other details sheets under 1 kB, `dialog.scss` 1.06 kB, `tabs.scss` 1.26 kB; the build's 8 kB component budget printed no warning |
| `npx ng test --watch=false` (final) | 63 files, 382 tests, 382 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| Visual and behavior check on the same stack, before it went down | A Playwright script outside the repository made a character with an age, a job and a narrative identity, sent one message, and took the open chat with its details at 1440 x 900 (docked), 1024 x 768 and 768 x 1024 (drawer) and 390 x 844 (page), each on the four tabs, compared with the prototype's `details/1440-docked.png`, `1024-drawer.png` and `390-profile.png`. The bar with **Apri il profilo** and **Chiudi i dettagli**, the head with the ringed avatar, the name and "24 anni · fotografa", **Modifica il personaggio**, the tab track, the cards **Chi è**, **Stato attuale**, **Eventi recenti** and **Immagini della chat**, the drawer at the right edge over the dimmed chat, and on the phone the back and edit buttons, the centered head, the four quick actions and the tabs match the prototype's structure. The test character has no picture, so the hero is the dark gradient and the avatar the initial; the fake runtimes write no relationship, so **Stato attuale** shows the not-yet-written note (the unit spec covers a written one). No sideways scroll at the four sizes; one visible `h1` at each |
| `scripts\lyrveil.cmd test lint` | Passed (exit 0): 142 Markdown files, 1704 links and anchors with 0 broken, 195 requirements and 24 acceptance criteria traced, 171 catalog tests named by an exit, 57 ADRs with 0 incomplete, 11 Dockerfiles pinned, PSScriptAnalyzer (55 scripts, 0 findings), ruff, ruff format and `mypy --strict` for the backend and the orchestrator, `npm run lint`, and `npm run build` with 0 problems (initial total 438.93 kB). It ran before this cell held its own result; only the cell's text changed after it |

### What has not run

The other e2e specs and the `unit` and `integration` levels of the backend did not run for this step: it changes the
frontend only, and the owner's test-focus note of 2026-12-09 asks for targeted runs. The details were not checked with
a real relationship, memories or images from the language model: the test stack's fake runtimes do not write them, so
those cards were checked by `details.spec.ts` with fixed answers.

## P13.10: Personaggi

Machine: Windows 11 Pro with Docker Desktop and Node.js 24. Branch `main`, from `eacdaed`, with the change in the
working tree. Run on 2026-12-16.

### What changed

- Backend: `CharacterSummary` (`domain/characters.py`) gains `occupation` (the stored `characters.occupation`, empty
  when the card has none) and `avatar_asset_id` (the live primary avatar, read with the same subquery as the
  conversation list). `persistence/characters.py` reads both in `get` and `list_all`. In `api/characters.py`,
  `CharacterOut` gains `occupation` (null when empty) and `avatar_url` (`/media/assets/{id}/thumbnail`, null without an
  avatar), so the list, create, duplicate, archive, unarchive, the native import and the demo load answer them. No
  migration, no new storage. The character routes are still outside `backend/openapi.json`, so `npm run api:generate`
  changes nothing.
- Backend tests: `test_the_list_carries_the_occupation_of_the_card_or_null` (`test_characters.py`) and
  `test_the_character_list_carries_the_thumbnail_of_the_primary_avatar` (`test_avatars.py`).
- Frontend: `features/characters/characters-screen.*` (new) on route `/characters`, replacing the placeholder;
  `CharactersStore.list(status)`; `Character` gains the optional `occupation` and `avatar_url`; the `characters.*`
  texts in `it.json`. **Chatta** opens the newest active chat or starts one; **Attivi** and **Archiviati**; a search on
  the loaded cards (name, age, job; no case or accents), announced after 400 ms; **Nuovo personaggio**; **Importa una
  card** through `importCharacterFile`; on phones an icon button in the app bar and a FAB above the bottom bar.
- Notes left from P13.9: the unused `conversationId` of `ConversationDetailsStore` is removed; the import of
  `shared/ui/dialog.ts` and the Memory Studio's class comment are wrapped; the Conversation bullet of
  `design-system.md` and the "Not delivered" bullet of the conversation in `frontend.md` are reflowed. `heart` joins
  the sprite (58 icons; `node tools/build-icons.mjs build`, then `check` with 0 problems) and marks the details'
  **Relazione** tab instead of `activity`.
- Specs: `characters-screen.spec.ts` (new, 11 tests), `app.routes.spec.ts` (the screen at `/characters`). E2E:
  `characters.spec.mjs` (new, 5 tests); `/characters` added to `responsive.spec.mjs` and to the `axe` screens of
  `accessibility.spec.mjs`, whose test is now named "the eleven screens".
- Docs: `api.md` (the summary fields), `frontend.md` (status, Structure, Routes, the placeholder note, Shell, the new
  [Characters list](../frontend.md#characters-list) section, screen 3, Tests), `design-system.md` (Personaggi,
  T-QLT-04), `character-system.md`, `testing.md` (T-CHR-11, T-QLT-03, T-QLT-04 and the P13.10 paragraph), ADR 0057
  (Deviations), the roadmap and the changelog.

### Left out

- The prototype's phone **Altre azioni** menu with its one item, **Importa una card**: the app bar shows that action as
  an icon button instead.
- A cover picture other than the avatar: characters have no such image; the band is the avatar blurred, or plain.
- Nothing else of the prototype's screen lacks a backend: every drawn control works today.

### What ran

```text
scripts\lyrveil.cmd test unit tests/integration/test_characters.py tests/integration/test_avatars.py tests/integration/test_card_save.py tests/integration/test_character_exchange.py tests/integration/test_demo_characters.py
cd frontend
npx ng test --watch=false --include "src/app/features/characters/characters-screen.spec.ts" --include "src/app/app.routes.spec.ts"
npm run api:generate
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/characters.spec.mjs
npx playwright test specs/characters.spec.mjs specs/card-import specs/character-creator specs/character-profile specs/avatar specs/smoke specs/accessibility specs/responsive specs/chat-list specs/scenarios specs/personas specs/gallery specs/lore specs/details specs/empty-loading
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
scripts\lyrveil.cmd test unit
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| Backend, the five character files through `test unit` with paths | 98 passed (1 warning: Starlette's `httpx` deprecation) |
| `characters-screen.spec.ts` and `app.routes.spec.ts`, first run | 11 failed, 6 passed: the pure search test had no component, and the shared `afterEach` destroyed a fixture that did not exist, which broke the tests after it. The search test moved to its own `describe`. Then: 11 passed |
| `npm run api:generate` | Nothing changed in `src/app/core/api/generated` |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 439.81 kB (438.93 kB at P13.9); the lazy chunk `characters-screen` 15.19 kB; `characters-screen.scss` compiled alone with `sass`, compressed: 3.92 kB |
| `npx ng test --watch=false` | 64 files, 394 tests, 394 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `characters.spec.mjs` on the `lyrveil-test` stack, first runs | 4 passed, 1 failed twice: the profile link's accessible name is "‹nome› , apri il profilo" in Chromium (the hidden suffix is its own box), and the profile's `h1` is "Profilo del personaggio", not the name. The spec now allows the space and checks that heading. Then: 5 passed |
| Fifteen e2e specs on the `lyrveil-test` stack (`characters`, `card-import`, `character-creator`, `character-profile`, `avatar`, `smoke`, `accessibility`, `responsive`, `chat-list`, `scenarios`, `personas`, `gallery`, `lore`, `details`, `empty-loading`) | 121 passed (1.2m) |
| Visual check on the same stack, before it went down | A Playwright script outside the repository made six characters (five with a generated avatar, one with no job and no avatar), kept only them in the list, and took `/characters` at 1440 x 900, 1024 x 768, 768 x 1024 and 390 x 844 beside the prototype (served read-only from its folder) at the same sizes. Three columns at 1440 and 1024 px, two at 768 and 390 px; the 88 px ringed avatar (72 px on the phone) over the blurred band, the name, "21 anni · Studentessa d'arte", **Chatta**, the header buttons and the search match the prototype's structure; the app adds the **Attivi** / **Archiviati** chips, the import's `upload` icon (the prototype draws `download`) and, on the phone, the app bar's import button instead of the menu, and its **Chatta** is 44 px tall instead of 32. One visible `h1` and no sideways scroll at each size; the keyboard focus on a card's name draws the ring around the whole card |
| `scripts\lyrveil.cmd test unit`, first run | Started; it had not finished when the first draft of this note was written. The review then ran it and the level passed; the run after the review's fixes is below |
| `scripts\lyrveil.cmd test lint`, first run | Not run before the review; the review ran it and the level passed; the run after the review's fixes is below |

### After the review

An independent review found the evidence above unfinished and a few lines over 120 columns. Fixed: the rows above and
the roadmap; the reflowed paragraphs of `CHANGELOG.md` (the sprite count now says 58), `character-system.md` (its
stale "planned, not built" clause for card import and export and the own lore book, both delivered, is gone),
`frontend.md`, `design-system.md` (also "58 today") and this note; three template lines of `characters-screen.html`
and five lines and a stray blank line of its spec, wrapped. **Chatta** is now pinned to the foot of its card
(`margin-top: auto`, the space above it on the description), so the buttons of one row line up when one card has no
job; before, on phones, they did not.

```text
cd frontend
npm run lint
npx ng test --watch=false
npm run build
node --test tools/*.test.mjs
cd ..
scripts\lyrveil.cmd test lint
scripts\lyrveil.cmd test unit
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/characters.spec.mjs specs/card-import.spec.mjs specs/character-creator.spec.mjs specs/character-profile.spec.mjs specs/avatar.spec.mjs specs/smoke.spec.mjs specs/accessibility.spec.mjs specs/responsive.spec.mjs specs/chat-list.spec.mjs specs/empty-loading.spec.mjs specs/details.spec.mjs specs/personas.spec.mjs specs/scenarios.spec.mjs specs/lore.spec.mjs specs/memory-studio.spec.mjs specs/image-request.spec.mjs specs/gallery.spec.mjs specs/reply-stream.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
```

| Check | Result |
| --- | --- |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npx ng test --watch=false` | 64 files, 394 tests, 394 passed |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 439.81 kB; the lazy chunk `characters-screen` 15.32 kB |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `scripts\lyrveil.cmd test lint` | Passed: Markdown 142 files, 1711 links and anchors, 0 broken; 57 ADRs complete; ruff, ruff format and mypy `--strict` exit 0 for the backend and the orchestrator; `npm run lint` and `npm run build` exit 0 |
| `scripts\lyrveil.cmd test unit` | Passed: Pester 271 passed, 0 failed; backend pytest 1289 passed, 1 warning; orchestrator pytest 592 passed; frontend Vitest 64 files, 394 passed; the tools' node tests (`tools/**`) 26 passed |
| Eighteen e2e specs on the `lyrveil-test` stack (the fifteen above plus `memory-studio`, `image-request` and `reply-stream`) | 128 passed (1.4m) |
| Visual check on the same stack, before it went down | The same script with four characters (three with a generated avatar and a job, one with neither), at 1440 x 900, 1024 x 768, 768 x 1024 and 390 x 844 beside the prototype: one visible `h1` and no sideways scroll at each size; three columns at 1440 and 1024 px, two at 768 and 390 px; the cards of a row are equally tall and their **Chatta** buttons start at the same height at every size, at 390 px too where one card of the first row has no job |

### What has not run

The `integration` level in full and the other e2e specs did not run for this step; the owner's test-focus note of
2026-12-09 asks for targeted runs. The backend's character, avatar, card save, exchange and demo integration files ran
through `test unit` with their paths, as listed above.

## P13.11: other screens

Machine: Windows 11 Pro with Docker Desktop and Node.js 24. Branch `main`, from `02db16a`, with the change in the
working tree. Run on 2026-12-16.

### What changed

- **Immagini** (`features/gallery/`): the title (`screen.gallery`) is **Immagini**; an `.ob-page` with labelled
  `ob-field` filters and a grid of square tiles, five columns, four under 900 px and three under 640 px. The lightbox
  covers the viewport: a top bar with the character's `ob-avatar`, name, date ("Oggi, 21:40") and type, **Rigenera**
  (only for a chat's image), **Elimina** (a toggle with `aria-expanded`) and **Chiudi**; the original with
  **Immagine precedente** and **Immagine successiva**; below it the request, **Vai alla conversazione**, **Mantieni il
  seed** and a native `<details>` **Dettagli tecnici** with the values the API returns. **Elimina** opens a
  confirmation bar and focuses its **Annulla**. Under 640 px the actions are 44 px icon buttons. The `character`
  input is kept.
- **Scenari** and **Mondi** (`features/scenarios/`, `features/lore/worlds-screen.*`): `.ob-page` with `ob-card` grids,
  the form as an `ob-card`, a FAB on phones, and the new `lyr-stories-switch` (`core/shell/stories-switch.*`): a
  navigation named **Storie** with **Scenari** and **Mondi**, shown only under 640 px, 44 px links,
  `aria-current="page"` on the current one. A world card shows **N voci** from `entry_count`.
- **Modelli AI** (`features/models/`): renamed from **Modelli**; one column per kind with a card for the profile in
  use (**In uso**, the runtime state in words with its dot from `runtimeStatus`, the name, the size and, for text, the
  context of the loaded model), then the profile rows. A text profile not in use has **Usa** (accessible name **Usa
  questo modello**, described by the profile's name), which still sends `PATCH /settings/models`; **Applica ora** is
  unchanged. The screen acquires `ResourcesStore` while open. Under 640 px a back link **Torna alle impostazioni**.
- **Risorse AI** and **Le tue persone**: `.ob-page`, `ob-card` panels and form, the phone back link.
- Profile, Creator, Memory Studio and the lore editors (book editor, entry form, keyword test, world links, world
  targets, own book): the legacy `.button`, `.control`, `.tab` and `.card` classes became `ob-btn`, `ob-input`,
  `ob-textarea`, `ob-select`, `ob-chip` and `ob-card`, and their stylesheets lost the duplicated rules and use the new
  token names. No layout change; the Creator's and Memory Studio's tabs wrap as before.
- Notes from P13.10: `design-system.md` says "ten screens (eleven since P13.10, with the characters list)"; a
  characters card's `h2` link is named by the name alone, with "Apri il profilo" as its `aria-describedby`; the
  list's search builds the age with `translator.t('characters.age', { age })` (`matchesCharacter` takes it).
- Specs: `gallery-screen.spec.ts` (new, 4 tests), `stories-switch.spec.ts` (new, 2 tests),
  `model-settings-screen.spec.ts` (the card in use, **Usa**, the release), `characters-screen.spec.ts`,
  `book-editor.spec.ts` and `character-lore-screen.spec.ts` (class names). E2E: a new phone test in
  `scenarios.spec.mjs`; `gallery` (the fold, `img.original`, **Elimina** matched exactly), `models` (heading, **Usa**),
  `resources`, `accessibility` (**Immagini**) and `characters` (the link's name and description).
- Docs: `frontend.md` (screens 6, 7, 9, 10, 11, 12 and the characters list), `design-system.md`, `testing.md`, ADR
  0057 (Deviations), the roadmap and the changelog.

### Left out

- The VRAM each model needs on the **Modelli AI** card: no route reports it per profile.
- The prototype's avatar chips for the gallery's **Personaggio** filter (a select stays), its phone **Storie** title
  (each page keeps its own `h1`) and the **Impostazioni >** breadcrumb on wide screens.
- Nothing else drawn lacks a backend.

### What ran

```text
cd frontend
npx ng test --watch=false
npx ng test --watch=false --include "src/app/features/lore/**/*.spec.ts" --include "src/app/features/models/**/*.spec.ts"
npx ng test --watch=false --include "src/app/features/gallery/**/*.spec.ts" --include "src/app/core/shell/stories-switch.spec.ts"
npm run lint
npm run build
cd ..
docker compose -p lyrveil-test -f compose.test.yaml up --build --detach --wait lyrveil-frontend lyrveil-orchestrator lyrveil-llm lyrveil-image
cd tests\e2e
npx playwright test specs/gallery.spec.mjs specs/image-request.spec.mjs specs/scenarios.spec.mjs specs/lore.spec.mjs specs/models.spec.mjs specs/resources.spec.mjs specs/personas.spec.mjs specs/character-creator.spec.mjs specs/character-profile.spec.mjs specs/memory-studio.spec.mjs specs/characters.spec.mjs specs/smoke.spec.mjs specs/accessibility.spec.mjs specs/responsive.spec.mjs specs/avatar.spec.mjs specs/card-import.spec.mjs specs/details.spec.mjs specs/empty-loading.spec.mjs
cd ..\..
docker compose -p lyrveil-test -f compose.test.yaml down --volumes --remove-orphans
cd frontend
npm run lint
npm run build
npx ng test --watch=false
node --test tools/*.test.mjs
cd ..
scripts\lyrveil.cmd test lint
```

| Check | Result |
| --- | --- |
| `npx ng test --watch=false`, first run | 64 files, 397 tests: 395 passed, 2 failed: `book-editor.spec.ts` still looked for `.card .button.danger`, and the models spec expected "8.192 token" where the screen formats 8192 without a separator. The spec selectors were updated; then the lore and models specs: 10 files, 48 passed |
| Gallery and stories switch specs | 3 files, 11 tests, 11 passed |
| 18 e2e specs on `lyrveil-test`, first run | 126 passed, 5 failed: `character-creator` (`axe` color contrast on the red "da correggere" mark inside the pressed violet tab), `gallery` (strict mode: **Elimina** also matched **Sì, elimina**) and `responsive` at 320, 390 and 200 % of 640 px on `/characters/new` (the Creator's tabs in the chip row scrolled sideways, so **Comunicazione** and **Aspetto** were outside the viewport). Fixed: the mark takes the chip's text color on the pressed tab, the Creator's and Memory Studio's tabs wrap, and the gallery spec matches **Elimina** exactly and waits for the confirmation to close |
| The five specs again after a rebuild (`gallery`, `character-creator`, `responsive`, `memory-studio`, `personas`) | 94 passed (42.2s) |
| The same 18 e2e specs | 131 passed (1.5m) |
| Visual check on the same stack, before it went down | A Playwright script outside the repository took **Immagini** (grid, lightbox with **Dettagli tecnici** open and closed; the image list and files faked with the prototype's own pictures), **Scenari**, **Mondi** and **Modelli AI** at 1440 x 900 and 390 x 844 beside the prototype served read-only from its folder. Same five-column grid; the lightbox's top bar, stage and arrows match, with the request, links and fold below the stage; the phone **Storie** switch, card grids and FAB match; **Modelli AI** shows the two columns with the card in use, **Pronto** / **In pausa** and **Usa**. The app keeps its select filters and the open local-file form (see Left out) |
| `npm run lint` | ESLint clean; style check 0 problems; icons 0 problems; API types 0 differences |
| `npm run build` | Strict build 0 problems, no budget warning; initial total 439.36 kB; lazy `gallery-screen` 24.43 kB, `model-settings-screen` 22.27 kB, `scenarios-screen` 18.72 kB, `worlds-screen` 14.28 kB |
| `npx ng test --watch=false` | 66 files, 403 tests, 403 passed |
| `node --test tools/*.test.mjs` | 24 tests, 24 passed |
| `scripts\lyrveil.cmd test lint` (run again after the last doc edits) | Passed: Markdown 142 files, 1717 links and anchors, 0 broken; 171 catalog tests named; 57 ADRs complete; ruff, ruff format and mypy `--strict` exit 0 for the backend and the orchestrator; `npm run lint` and `npm run build` exit 0 |

### What has not run

The `unit` level (`scripts\lyrveil.cmd test unit`): the backend and the orchestrator did not change, and the frontend
unit suite and the tool tests ran on their own above. The `integration` level and the other e2e specs (among them
`chat-list`, `conversation`, `notifications`, `performance`) did not run for this step; the owner's test-focus note of
2026-12-09 asks for targeted runs.

## P13.12: aliases, phone spec, docs and gates

Machine: Windows 11 Pro with Docker Desktop and Node.js 24.22.1. Branch `main`, from `3abde60`, with the change in the
working tree. Run on 2026-12-16.

### What changed

- `frontend/src/styles/tokens.scss`: the block of the first look's names (`--ob-elevated`, `--ob-border`,
  `--ob-primary-hover`, `--ob-accent`, `--ob-warning`, `--ob-success`, `--ob-control-border`, `--ob-hover`,
  `--ob-radius-sm`, `-md`, `-bubble`, `--ob-space-1` to `-6`, `--ob-quick`, `--ob-panel`, `--ob-shadow-overlay`,
  `--ob-font-ui`, `--ob-font-pixel`) and `--ob-px` are gone. Three stylesheets still used them, 42 uses in all:
  `core/shell/unavailable-screen.scss`, `features/chats/new-chat-dialog.scss` and
  `features/shortcuts/shortcut-help.scss`. Each use took its `--ob-` token (`--ob-sp-*`, `--ob-r-*`, `--ob-divider`
  or `--ob-line-soft`, `--ob-line-control`, `--ob-shadow-lg`, `--ob-dur-fast`).
- The last old component styles went with them. The **Nuova conversazione** dialog uses `ob-field`, `ob-input`,
  `ob-select` (with its chevron), `ob-textarea` and `ob-btn` (`--secondary`, `--primary`) instead of its own
  `.control` and `.button`, has the look of `ob-dialog` (surface, radius 16, `--ob-scrim`) and fills the screen under
  640 px with the safe-area insets. The shortcut help's **Chiudi** is an `ob-btn--secondary`, and its key caps are on
  `--ob-surface-2` with the 3:1 control line. Labels, ids and accessible names did not change.
- `frontend/tools/check-styles.mjs` has a fourth rule: `RETIRED_TOKENS` maps each removed name to its replacement, and
  any declaration or `var()` use of one in a stylesheet, `tokens.scss` included, fails with "token X was retired in
  P13.12; use Y". `tools.test.mjs` has three new tests: the finder (longer names such as `--ob-panel-w`, comments and
  strings pass), a temporary tree where `tokens.scss` declares a retired name again and a component uses another, and
  the real token file.
- `frontend/src/i18n/it.json`: `gallery.meta.character`, `gallery.meta.purpose` (unused since P13.11) and
  `memory.diag.noRecord` (never used) are gone. A scan of every key against the app's sources found no other unused
  key; the `gpu.state.*` and `memory.link.*` keys are built at run time.
- `features/scenarios/scenarios-screen.ts`: the class comment says the h1 stays **Scenari** at every width, with
  `lyr-stories-switch` under it on phones (a note of the P13.11 review).
- `tests/e2e/specs/phone.spec.mjs` (new, 15 tests) at 390 x 844 with `hasTouch`, without a change to the Playwright
  config; see [Testing](../testing.md).
- `tests/e2e/screenshots/capture.mjs` shoots the new routes at four sizes from synthetic data only: the demo
  characters, one made-up scenario for Nerea and two short chats whose replies are the fake runtime's text. It also
  refuses a screen that shows a private network address.
- Docs: `design-system.md` rewritten for Obsidian Bloom 2 as delivered; R-UI-01, R-UI-03, R-UI-04 and R-UI-06 to
  R-UI-08 in `requirements.md` and their rows in `traceability.md`; `frontend.md` (status, structure, screens 3, 4, 5
  and 6, tests); `testing.md`; `screenshots.md` and the README; `technology.md`, the glossary and the docs index; ADR
  0057 (status, decision, deviations, consequences) and its index row; the roadmap and the changelog.

### Left out

- The prototype's new-chat sheet picks the character from a grid of avatars and closes from a button in a fixed
  header. The dialog keeps the **Personaggio** select, **Annulla** and Esc, as listed in
  [ADR 0057](../decisions/0057-obsidian-bloom-2.md#deviations): the same choice with a native, labeled control, and
  no second close control.
- No control was added in this step. Every control of the prototype without a backend stays left out as ADR 0057
  lists it.

### What ran

Run in this order on 2026-12-16, each with `scripts\lyrveil.cmd` or from `frontend` as named. The real `lyrveil`
project kept running and was not touched; every run of the test project used `lyrveil-test`.

- `scripts\lyrveil.cmd test lint`: passed, run first and again after the last document edit; the numbers are the
  second run's. Documentation checks: 142 Markdown files, 1736 links and anchors with 0 broken, 0 unfinished-work
  markers, 195 requirements and 24 acceptance criteria with 0 untraced, 171 test ids with 0 missing and 0 unnamed by a
  roadmap exit, 57 ADRs with 0 incomplete, 12 JSON samples with 0 invalid, 11 Dockerfile bases with 0 unpinned, 55
  PowerShell scripts with 0 findings. Backend and orchestrator: `ruff check`, `ruff format --check` and `mypy
  --strict` (309 and 32 source files) with no issue. Frontend `npm run lint`: ESLint clean, style check 0 problems,
  Icons 0 problems, API types 0 differences; `npm run build` exit 0 with "Strict build: 0 problem(s)".
- `scripts\lyrveil.cmd test unit`: passed. Pester 271 passed, 0 failed. Backend pytest 1289 passed, 1 warning.
  Orchestrator pytest 592 passed. Frontend Vitest 66 files, 403 tests passed; the Node tool tests 29 of 29.
- `scripts\lyrveil.cmd test integration`: passed. Backend 570 passed, 1 warning, in 238.23 s; orchestrator 209 passed,
  1 warning.
- `scripts\lyrveil.cmd test e2e`, first run: 161 passed, 10 failed. All ten were the route test of
  `phone.spec.mjs`: it compared the bottom bar's link text, and **Chat** read "Chat18" because the unread badge's
  digits are part of the text once the earlier specs leave replies unread. The test now checks each link's accessible
  name, which the badge does not change. Second run of the whole suite: 171 passed (2.7 min), then "no container or
  volume of the test project is left".
- `npm run build` in `frontend`, inside the `lint` level and again on its own after the e2e runs, "Strict build: 0
  problem(s)" both times: initial total 438.19 kB raw, 116.09 kB estimated
  transfer, under the 500 kB warning budget; styles 33.30 kB; no component style budget warning. Lazy chunks:
  `conversation-screen` 125.48 kB, `gallery-screen` 24.43 kB, `scenarios-screen` 18.72 kB.
- `node scripts/notices/generate.mjs --check`: exit 0, the notices are current (Inter, JetBrains Mono and
  `lucide-static` listed); `node --test scripts/notices/generate.test.mjs`: 5 of 5 passed.
- `node --test tools/tools.test.mjs` in `frontend`: 16 of 16 passed, with the three new tests.
- The grep for the old names, `--ob-(elevated|border|primary-hover|accent|warning|success|control-border|hover|`
  `radius-sm|radius-md|radius-bubble|space-[1-6]|quick|panel|shadow-overlay|font-ui|font-pixel|px)` not followed by
  a name character, over `frontend/src` (`tokens.scss` included): no match. Under `frontend/tools` it matches only the
  `RETIRED_TOKENS` map of `check-styles.mjs` and the tests that feed it the old names.
- Screenshots: a fresh test project, `npm run screenshots` in `tests/e2e`, twelve files written. In the first run the
  wide chat still showed the open chat's unread badge and the phone details were drawn before their text arrived; the
  script now waits for the replies, the read state and the details text, and the second run's files are the ones
  kept. Each file was opened. The 1440 chats shot matches the prototype's three columns and docked details; 1024 shows
  the rail with list and chat, 768 the rail and the chat with a back arrow, and the 390 shots the app bar, chips, rows,
  floating button and five-item bottom bar, the chat with its header and composer, and the details page with the
  four quick actions and tabs, as in the prototype's phone shots. They show only the demo characters, the synthetic
  scenario, the fake runtime's reply and the `e2e-custom` fixture file name on **Modelli AI**; no path, address or
  private name. The test project was then taken down with `docker compose -p lyrveil-test -f compose.test.yaml down
  --volumes --remove-orphans`, and no `lyrveil-test` container or volume was left.

### What has not run

- No real model: the screenshots and every spec use the fake runtimes, as in the earlier steps.
- No physical phone: the phone spec and shots use Chromium at 390 x 844 with touch emulation.
