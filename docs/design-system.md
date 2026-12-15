# Design system: Obsidian Bloom

Status: accepted (2026-11-01). Implementation: partial. The color and non-color tokens, the bundled font families (three until P13.2, two since) and the color literal check exist since P01.5a ([evidence](verification/2026-11-06-frontend-shell.md)). The icons, the icon build and the `ob-*` primitives exist since P08.1a; their Angular specs (`shared/ui/*-primitives.spec.ts`) were not run in that task, so they are written but not yet shown to pass; the icon build tests (`tools/build-icons.test.mjs`) and the lint level did pass. Reconciled on 2026-11-09: the motion rules and the loading and empty states of four screens (P08.1b), the responsive layouts (P08.2) and the keyboard, focus and live-region rules (P08.3) are delivered, as the implementation notes below say. Their end-to-end specs (`empty-loading`, `responsive`, `accessibility`) and the Angular specs of the primitives are written and have not run, so T-QLT-03 is not shown to pass. The motion of the remaining screens and the P08 exit checks are not delivered. Since P13.2 (2026-12-15) the color tokens, contrast, non-color tokens, typography and motion below follow Obsidian Bloom 2 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)), and since P13.3 the icons do too; the principles, primitives and layout sections still describe the first look until P13.12 rewrites them.

Obsidian Bloom is 80 % modern messaging app and 20 % quiet JRPG identity. The result must feel like a real product used every day. Readability always beats retro
fidelity. It never looks like a dashboard, a terminal or a game menu.

## Principles

| Do | Avoid |
| --- | --- |
| Dark surfaces, layered by contrast | Excessive neon or glow |
| Thin frames and slightly rounded corners | Invasive glassmorphism |
| Small stepped corner marks on main windows | Bulky pixel decoration or sprites |
| A small pixel cursor on the selected item | Arcade effects, scanlines, dithered text |
| Brief, discreet motion in few steps | Continuous animation, except real activity indicators |
| Real values in gauges | Invented numbers or percentages |

## Color tokens

Since P13.2 the palette is Obsidian Bloom 2 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)), sampled from the owner's
mockup. It replaces the nine brand colors of the first look and the semantic extension of
[ADR 0023](decisions/0023-obsidian-bloom-accessibility-extensions.md), whose 3:1 control boundary it keeps.
`frontend/src/styles/tokens.scss` holds every token, ported 1:1 from the prototype's `styles/tokens.css` with the
`--ob-` prefix; the tables below list the ones the roles depend on. Status always uses words as well as color.

| Role | CSS variable | Value | Use |
| --- | --- | --- | --- |
| Background | `--ob-bg` | `#10101B` | Page, sidebar, conversation header |
| List background | `--ob-bg-list` | `#141420` | Chat list column, composer bar |
| Surface | `--ob-surface` | `#1C1C27` | Cards, menus, fields, tab bars |
| Surface 2 and 3 | `--ob-surface-2`, `--ob-surface-3`, `--ob-surface-3-strong` | `#20202C`, `#2A2640`, `#302C47` | Secondary and tonal buttons, tooltips, toasts |
| Character bubble | `--ob-bubble-ai` | `#282436` | Character messages |
| User bubble | `--ob-bubble-user` | `#56398E` | The user's messages |
| Selected | `--ob-selected` | `#302846` | Active row, pressed tab |
| Divider | `--ob-divider` | `#262634` | Decorative separators only |
| Control line | `--ob-line-control` | white at 34 % | The 3:1 boundary of fields and switches |
| Primary | `--ob-primary` | `#7C4DC0` | Primary buttons, active chips and tabs |
| Primary strong | `--ob-primary-strong` | `#8650C8` | Send button, FAB, hover of primary fills |
| Badge | `--ob-badge` | `#9656DA` | Unread badge |
| Lavender | `--ob-lavender` | `#C4ADF3` | Links, the brand, live hints, the focus ring (`--ob-focus`) |
| Lavender 2 | `--ob-lavender-2` | `#CDB9F6` | Secondary text inside the user bubble |
| Tick | `--ob-tick` | `#D1CEFF` | Read ticks on the user bubble |
| Text | `--ob-text` | `#FFFFFF` | Main text |
| Muted text | `--ob-text-muted` | `#B6B0CC` | Times, secondary lines, placeholders |
| On primary | `--ob-on-primary` | `#FFFFFF` | Text and icons on primary, primary-strong and badge fills |
| Danger | `--ob-danger` | `#F07A8A` | Errors, destructive actions |
| Amber | `--ob-amber` | `#F0B868` | Warnings, degraded states |
| Green | `--ob-green` | `#50D47A` | Confirmations, healthy status |

State layers are translucent white over any fill: `--ob-state-hover` 6 % and `--ob-state-press` 11 %. Scrims,
shadows and gradients are built from the tokens with `color-mix()`.

### Legacy names

Until P13.12 the old names stay in `tokens.scss` as aliases, so every stylesheet keeps working while the screens are
ported. A new stylesheet uses the new names.

| Old name | Now points to |
| --- | --- |
| `--ob-elevated` | `--ob-surface-2` |
| `--ob-border` | `--ob-divider` |
| `--ob-primary-hover` | `--ob-lavender` (a text color now: a primary fill's hover is `--ob-primary-strong`) |
| `--ob-accent` | `--ob-primary` |
| `--ob-warning`, `--ob-success` | `--ob-amber`, `--ob-green` |
| `--ob-control-border` | `--ob-line-control` |
| `--ob-hover` | `--ob-state-hover` |
| `--ob-radius-sm`, `-md`, `-bubble` | `--ob-r-sm` (8 px), `--ob-r-lg` (12 px), `--ob-r-xl` (14 px) |
| `--ob-space-1` to `--ob-space-6` | `--ob-sp-1`, `-2`, `-3`, `-4`, `-6`, `-8` (4 to 32 px, unchanged) |
| `--ob-quick`, `--ob-panel` | `--ob-dur-fast` (120 ms), `--ob-dur-base` (160 ms) |
| `--ob-shadow-overlay` | `--ob-shadow-lg` |
| `--ob-font-ui`, `--ob-font-pixel` | `--ob-font-sans` |

`--ob-px` (2 px) also stays until P13.12, for the pixel ornaments of `ob-gauge`, `ob-tabs`, `ob-menu-item` and
`ob-window`.

`scripts\lyrveil.cmd test lint` fails when a color literal appears outside the token file, `frontend/src/styles/tokens.scss`. The check, `frontend/tools/check-styles.mjs`, finds hex colors, color functions such as `rgb(` and `oklch(`, and CSS named colors in declaration values, in every `.scss` and `.css` file under `frontend/src/`. `color-mix(` of tokens, `transparent` and `currentColor` are allowed. ESLint forbids inline component `styles` and template style attributes, so every component style is in a file the check reads. Since [ADR 0057](decisions/0057-obsidian-bloom-2.md) the same check has two more rules: every `var(--ob-*)` in those stylesheets must name a custom property that `tokens.scss` declares, so a token is removed only with its last use; and a template under `frontend/src/app/`, either a `.html` file or the inline `template` string of a component, must not hold a color literal in a `fill`, `stroke` or `stop-color` attribute, so inline SVG takes `currentColor` or a token set from its stylesheet. `url(...)` references to a gradient, `none`, `currentColor` and Angular bindings pass. `--ob-gutter` and `--ob-viewport-height` are declared in `tokens.scss` for that reason, and the old token names stay declared there as aliases until P13.12.

### Contrast

Computed with the WCAG 2.2 formula from the values of `tokens.scss` on 2026-12-15; a translucent token is composited
over the surface it sits on. Text needs 4.5:1. Controls, icons and focus rings need 3:1.

| Pair | Ratio | Rule |
| --- | --- | --- |
| Text on background, surface, surface 2, selected | 18.89, 16.87, 16.10, 13.84 | Any text |
| Text on character bubble, user bubble | 15.04, 8.86 | Any text |
| Muted on background, list, surface, surface 2 | 9.06, 8.75, 8.09, 7.72 | Any text |
| Muted on surface 3 strong, selected, character bubble | 6.39, 6.64, 7.22 | Any text |
| Muted on user bubble | 4.25 | **Forbidden for text.** Use `--ob-lavender-2` there |
| Lavender 2 on user bubble | 5.00 | Secondary text in the user bubble |
| Tick on user bubble | 5.90 | Read ticks |
| On-primary (white) on primary, primary strong, badge | 5.71, 5.26, 4.53 | **Text on primary fills** |
| Lavender on background, surface, surface 2, selected | 9.55, 8.53, 8.14, 7.00 | Links, hints, focus ring |
| Primary on background, surface | 3.31, 2.96 | **Never text.** Fills, and graphics on the background only |
| Control line on background, surface, surface 2 | 3.09, 3.11, 3.08 | Boundary of fields and switches |
| Divider on background, surface | 1.27, 1.13 | **Decorative only.** Never the only boundary of a control |
| Focus ring on background, surface, user bubble | 9.55, 8.53, 4.48 | Focus |
| Danger on background, surface, surface 2 | 7.06, 6.31, 6.02 | Text. 3.31 on the user bubble is too low for text |
| Amber on background, surface, user bubble | 10.58, 9.45, 4.96 | Text |
| Green on background, surface | 9.93, 8.87 | Text |

The divider cannot identify an input by itself, so fields use `--ob-line-control`.

## Non-color tokens

`tokens.scss` holds them next to the colors (excerpt):

```scss
:root {
  --ob-r-xs: 6px; --ob-r-sm: 8px; --ob-r-md: 10px; --ob-r-lg: 12px; --ob-r-xl: 14px; --ob-r-2xl: 16px;
  --ob-sp-1: 4px; --ob-sp-2: 8px; --ob-sp-3: 12px; --ob-sp-4: 16px; --ob-sp-6: 24px; --ob-sp-8: 32px;
  --ob-dur-fast: 120ms; --ob-dur-base: 160ms; --ob-dur-slow: 240ms; /* 0ms under prefers-reduced-motion */
  --ob-ease-standard: cubic-bezier(0.2, 0, 0, 1);
  --ob-font-sans: "Inter Variable", "Inter", ui-sans-serif, system-ui, "Segoe UI", /* ... */ sans-serif;
  --ob-font-mono: "JetBrains Mono", ui-monospace, Consolas, monospace;
  --ob-gutter: 32px; /* 16px under 640 px */
  --ob-target: 44px;
}
```

It also holds the type scale (`--ob-fs-*`, `--ob-fw-*`, `--ob-lh-*`), the icon sizes, the layout widths of the
coming shell (`--ob-sidebar-w`, `--ob-rail-w`, `--ob-list-w`, `--ob-panel-w`, `--ob-drawer-w`), the safe-area insets,
the shadows and the stacking order. Depth comes from surfaces and hairlines; shadows belong to floating layers.

## Typography

Since P13.2 every text is Inter Variable (`--ob-font-sans`); Pixelify Sans left the app. `styles/typography.scss` sets
the roles below; the screens restyled in later P13 steps use the rest of the `--ob-fs-*` scale.

| Role | Font | Size and weight |
| --- | --- | --- |
| Body, messages | Inter | `--ob-fs-body` (14.25 px), 400, line height 1.5 |
| Page titles (`h1`) | Inter | `--ob-fs-display` (23.5 px), 700 |
| Section and dialog titles (`h2`) | Inter | `--ob-fs-lead` (17 px), 600 |
| Brand | Inter | `--ob-fs-brand` (25 px), 700, lavender |
| Avatar initials | Inter | 600, white on the user-bubble violet |
| Code, keyboard keys, sample output | JetBrains Mono | `--ob-fs-meta` (12 px), 400 |

JetBrains Mono appears only in `code`, `kbd`, `samp` and the few identifiers, prompts and commands styled as code.
Both families are bundled locally through `@fontsource`, so the app works offline: Inter Variable upright and italic
and JetBrains Mono 400, every subset of each, listed in the `styles` of `frontend/angular.json`. Inter Variable covers
every weight, so 600 and 700 are real faces and `font-synthesis-weight: none` forbids fake bold.

## Icons

- Lucide 1.92.0 (ISC, with a part derived from Feather under MIT), outlined, from the `lucide-static` package that
  `frontend/package.json` pins exactly in `dependencies`, because the sprite built from it ships. Since P13.3; the
  original pixel icons and their ASCII grids are gone ([ADR 0057](decisions/0057-obsidian-bloom-2.md)).
- One static SVG sprite, `frontend/src/assets/icons/sprite.svg`: one `<symbol id="name">` per icon with
  `viewBox="0 0 24 24"`, `fill="none"`, `stroke="currentColor"`, `stroke-width="2"` and round caps and joins, so
  an icon takes the color of its text and scales to any size. The sprite opens with the package's license text in a
  comment, so the license travels with it. No icon JavaScript reaches the bundle.
- `frontend/tools/build-icons.mjs` lists in `REQUIRED_ICONS` the Lucide names the app draws now or in the later P13
  steps, as the approved prototype uses them; only those reach the sprite, 57 today. An icon for a control Lyrveil
  does not have stays out (for example `bookmark` for "Ricorda questo", `bell-ring` for spontaneous messages and
  `camera` for photo detection).
- `node tools/build-icons.mjs build` (in `frontend/`) writes the sprite and `src/app/shared/ui/icon-names.ts`, the
  `IconName` union, so a template cannot name an icon the sprite lacks; `check` writes nothing. The output depends
  on the list and the package only, so a second build is identical. `npm run lint` runs the check, which fails when a
  built file differs, when a listed icon is missing from the package or is not plain shapes on the Lucide stroke
  attributes, when the sprite holds any paint other than `currentColor` (or `none`), and when the installed
  `lucide-static` is not the pinned version.
- `angular.json` copies the sprite to `/assets/icons/sprite.svg`. Its name has no content hash, so nginx serves it
  through the revalidated default location and a new build shows new icons at the next load.
- `ob-icon` (`name`, optional `label`, `size` in CSS pixels, default 20) draws one symbol of the sprite and is
  decorative (`aria-hidden="true"`) unless it has a `label`. Icon-only buttons carry the accessible name on the
  button. Empty states use 48 px.
- Icons in use: `image-plus` ("Chiedi una foto") and `send-horizontal` ("Invia") in the composer;
  `message-square-more` for empty lists and `image` for the empty gallery; `circle-alert`, `circle-check` and
  `bell` for error, success and information toasts.

## Primitives

All are standalone components in `frontend/src/app/shared/ui/`, with the prefix `ob-`.

| Component | Rules |
| --- | --- |
| `ob-window` | Surface, 1 px frame, `--ob-radius-md`. Primary windows have small stepped corner marks made from `--ob-px` squares in `--ob-accent`. Plain cards have no marks. |
| `ob-menu-item` | Used in menus and the chat list. Selected: `--ob-selected`, frame, stepped pixel cursor drawn with `clip-path`. Hover and focus use the same language. |
| `ob-button` | Variants `primary`, `secondary`, `ghost`, `danger`. Primary has `--ob-primary` with `--ob-on-primary` text, and `--ob-primary-strong` on hover. Disabled at 55 % opacity. |
| `ob-field` | Label above, background `--ob-bg`, border `--ob-control-border`. `aria-invalid` uses `--ob-danger` plus a message. |
| `ob-tabs` | `@angular/aria` behavior, pixel cursor on the active tab. |
| `ob-gauge` | Segmented, real values only. Unknown shows a neutral striped track. `role="img"` with a text label. |
| `ob-pill` | Status with a 6 px square and a word. |
| `ob-activity` | Indeterminate line in steps. Only during real work. Never implies a percentage. |
| `ob-avatar` | Square with 4 px radius, sizes 32, 40, 64, 128. Initials on `--ob-elevated` when there is no image. Never a fake image. |
| `ob-bubble` | Character: `--ob-surface`. User: `--ob-bubble-user`. Plain text with line breaks, `*emphasis*` as italics, and no HTML. |
| `ob-dialog` | Native `<dialog>`, focus trap from CDK, overlay shadow. |
| `ob-toast` | Bottom corner, 4 seconds, `aria-live="polite"`, never the only source of an error. |
| `ob-empty-state` | 48 px Lucide icon in lavender, one sentence, one action. |
| `ob-skeleton` | Static stepped blocks for loading. No shimmer. |

Implementation notes (P08.1a):

- `@angular/aria` and `@angular/cdk` are not dependencies of the frontend. `ob-tabs` implements the WAI-ARIA tabs pattern itself (roving tab index, arrow keys, Home and End, automatic activation). `ob-dialog` uses `showModal()`, which makes the rest of the page inert, so Tab stays in the dialog and the browser returns focus when it closes; it has no CDK focus trap. Adding either package is a change of `package.json` and the lock file.
- `ob-menu-item` takes `kind` (`menuitem` or `option`) instead of `role`, so the host element does not also carry the attribute. A selected option has `aria-selected`; a selected menu item has `aria-current`.
- `ob-field` styles the native `input`, `textarea` or `select` projected in it through `styles/global.scss`; the control sets `aria-describedby` to `{fid}-hint` and `{fid}-error`.
- `ob-toast` is the outlet; the `ToastService` queues messages and removes each after 4 seconds. No screen places the outlet: the notification center (P07.5) draws its own toast markup for new notices instead.
- P08.1b: the chat list, conversation, gallery and scenarios screens show `ob-skeleton` while loading and `ob-empty-state` when empty. The conversation's new messages fade in and rise 4 px in 120 ms, and under `prefers-reduced-motion` the typing squares give way to the typing text. The memory, profile, creator, models and resources screens still use plain status and empty notes; no screen places the `ob-toast` outlet. Covered by `tests/e2e/specs/empty-loading.spec.mjs` (passed in the P08 exit, [evidence](verification/2026-11-10-p08-exit.md)).

## Motion

| Case | Motion |
| --- | --- |
| Hover, focus | Background and border, 120 ms, `--ob-ease-standard` |
| Panels, dialogs | Fade and 2 px rise, 160 ms, `--ob-ease-standard` |
| New message | Fade and 4 px rise, 120 ms, `--ob-ease-standard` |
| Typing indicator | Three squares that fade in turn, only during real generation |

`--ob-ease-standard` is `cubic-bezier(0.2, 0, 0, 1)`; it replaced the `steps()` timing of the first look in P13.2.

`prefers-reduced-motion: reduce` removes all nonessential motion. The typing indicator then becomes static text: "sta scrivendo…".

## Layout

### Desktop, at least 1024 px

```text
+------------------+-------------------------------------+-----------------+
| LYRVEIL     [+]  | Nerea Falchi            [cerca] [i] | Profilo         |
| [cerca...]       |                                     | Stato rapporto  |
|                  |            sabato 1 novembre        | Ricordi usati   |
| > Nerea    18:40 |  +-----------------------+          | Scenario        |
|   ok, ammetto... |  | ok, ammetto che...    |          | Immagini        |
| Ilario     ieri  |  +-----------------------+          |                 |
|   Il treno...  2 |          +---------------------+    | Pannello        |
| Tessa      lun   |          | Com'è andata?    vv |    | richiudibile    |
|                  |          +---------------------+    |                 |
| [persone][galleria]  sta scrivendo...                  |                 |
| [impostazioni]   | [img] [ Scrivi un messaggio... ] [>]|                 |
+------------------+-------------------------------------+-----------------+
```

Sidebar 320 px. Context panel 320 px, collapsible, remembered per browser. Conversation area fills the rest, with messages capped at 760 px of width.

### Tablet, 640 to 1023 px

Sidebar and conversation. The context panel opens as a dialog.

### Mobile, under 640 px

```text
+---------------------+      +---------------------+
| LYRVEIL         [+] |      | [<] Nerea       [i] |
| [cerca...]          |      |                     |
| Nerea        18:40  |  ->  | +---------------+   |
| Ilario        ieri  |      | | ok, ammetto   |   |
| Tessa          lun  |      | +---------------+   |
|                     |      |    +-------------+  |
| [chat][pers][impost]|      | [img][ Scrivi ][>]  |
+---------------------+      +---------------------+
```

- Separate chat list and full-width conversation.
- Fixed composer that follows the on-screen keyboard through `100dvh` and `visualViewport`.
- Bottom navigation in the list, none in the conversation.
- Secondary panels open on demand.
- Tap targets of at least 44 x 44 px. No horizontal scrolling at 320 px, or at 200 % zoom.

### Implementation notes (P08.2)

- **Shell** (`app.html`, `app.scss`): a grid of the brand row, the navigation and the screen. It is as tall as the
  visible viewport (`--ob-viewport-height`, set by `followVisualViewport` in `core/shell/viewport.ts` from
  `visualViewport`, with `100dvh` from `styles/tokens.scss` as the fallback), and each screen scrolls inside it. From
  1024 px the sidebar is 320 px; from 640 to 1023 px it is 30 % of the width, between 200 and 320 px; under 640 px the
  navigation is a bar at the bottom that wraps to a second row rather than cut a link off, and a conversation
  (`/chats/:id`) hides the brand row and the bar.
- **Sidebar content:** the sidebar holds the brand, the bell and the navigation links. The chat list of the desktop
  mock-up is not embedded in it: the list stays the routed screen **Conversazioni**, so on desktop it fills the area
  beside the sidebar and a conversation replaces it.
- **Conversation** (`conversation-screen.*`): messages and the composer line up in a 760 px column. The context panel
  is delivered with its reachable part only, links to the profile and to the Memory Studio; the relationship in words,
  recent events, images, scenario and proactive settings of `docs/frontend.md` are not drawn. From 1024 px it is a
  320 px column that the **Dettagli** button collapses (remembered in `localStorage`, `lyrveil.context-panel`); below
  that the button opens the same content in an `ob-dialog`. Under 640 px the avatar is dropped from the header and the
  composer is one row, with icons for the image and send buttons (their words remain the accessible names).
- **Margins:** `--ob-gutter` (`styles/tokens.scss`) is 32 px, and 16 px under 640 px (24 and 12 px before P13.2);
  every screen and dialog pads with it. `body` sets `overflow-wrap: anywhere`, so no long word or identifier widens a screen.
- **Tested by** `core/shell/viewport.spec.ts` and `context-panel-storage.spec.ts` (unit), and
  `tests/e2e/specs/responsive.spec.mjs` (T-QLT-04: seven screens and the conversation at 320, 640, 1024 and 1440 px
  and at 200 % zoom, emulated as a viewport of half the size). Passed in the P08 exit, with the other `e2e` specs
  ([evidence](verification/2026-11-10-p08-exit.md)). The general settings and the data settings are the placeholder
  screen, so the check on them covers the placeholder only.

## Accessibility

| Area | Rule |
| --- | --- |
| Standard | WCAG 2.2 AA |
| Keyboard | All actions work without a pointer. See [Frontend](frontend.md#keyboard) |
| Focus | Always visible: 2 px solid `--ob-focus` with 2 px offset. Dialogs trap and return focus. A route change moves focus to the main heading |
| Lists | Chat list is a `listbox`. Message list is a `log` |
| Live regions | A completed reply is announced once. Streaming text is not announced token by token. Job status uses `polite` |
| Color | Status always has words or icons too |
| Loading | Skeletons and status text. A long operation always says what it waits for |
| Motion | Honors reduced motion |
| Language | `<html lang="it">`. Message text carries the conversation language |

Implementation notes (P08.3):

- **Focus ring:** `:focus-visible` in `styles/global.scss` draws it for every control; no stylesheet removes it. A skip link (**Vai al contenuto**) is the first Tab stop, and a change of path moves focus to the screen's `h1` ([Frontend](frontend.md#keyboard) gives the exceptions).
- **Dialogs:** every dialog is a native `<dialog>` opened with `showModal()` (`ob-dialog`, the new-conversation dialog and the gallery lightbox). The browser makes the page behind it inert, Esc closes it, and focus returns to the control that opened it. `ob-dialog` also wraps Tab from the last control to the first and Shift+Tab the other way, because the browser alone hands focus to its own interface after the last control. The shortcut help (`?`) is one of them.
- **Scrolling screen area:** `main` has `tabindex="0"`, so a keyboard user can scroll a screen whose content has no focusable control (`axe` rule `scrollable-region-focusable`).
- **Live regions:** the shell has one `aria-live="polite"` region (`Announcer`) for a finished reply; toasts are `aria-live="polite"`; the conversation's typing, drawing and queue status, image progress, loading placeholders and the other status lines are `role="status"`, and errors are `role="alert"`. The message list is a `role="log"` with `aria-live="off"`, which is what keeps streaming text from being read token by token.
- **Departure from the table:** the chat list is a list of links with a row menu, not a `listbox`. A `listbox` holds options, not links and buttons, and each row has both, so the list keeps the semantics that match its content.
- **Tested by** `core/shell/shortcuts.spec.ts`, `core/shell/focus.spec.ts` and `features/conversation/chat-find.spec.ts` (unit), and `tests/e2e/specs/accessibility.spec.mjs` (T-QLT-03: `axe` on the ten screens and the keyboard walkthroughs). Passed in the P08 exit ([evidence](verification/2026-11-10-p08-exit.md)); `axe` is run once the entrance animations have finished, because it reads the color of text that is still fading in.

## Interface text

Text is Italian, informal and short. It describes people and actions, not technology. Neutral wording avoids assuming a character's gender.

| Situation | Text |
| --- | --- |
| Empty chat list | Nessuna conversazione. Crea un personaggio per iniziare. |
| Typing | sta scrivendo… |
| Queued during an image | In coda: risponderà appena finisce l'immagine |
| Failed reply | Risposta non riuscita. Riprova |
| Interrupted reply | Risposta interrotta. Puoi rigenerarla |
| Image failed | Immagine non riuscita. Riprova |
| Deleted image | Immagine eliminata |
| Offline backend | Lyrveil non risponde. Sto riprovando… |
| First start notice | I personaggi di Lyrveil sono simulati da modelli di intelligenza artificiale in esecuzione sul tuo computer. |
| Delete memory confirmation | Eliminare questo ricordo? Non verrà ricreato dagli stessi messaggi. |
| Age rule | I personaggi devono essere adulti: indica almeno 18 anni. |

Technical terms appear only in **Impostazioni > Modelli** and **Risorse AI**.

## Verification

P08 checks: no literal colors outside the tokens, automated contrast with `axe` through Playwright, keyboard walkthroughs of all ten screens, reduced motion, widths of 320, 640, 1024 and 1440 px, 200 % zoom, and a visual check of
Pixelify Sans with Italian accents. Since P13.2 the titles are Inter, and `axe` on the ten screens passed again on the new palette ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p132-tokens-type-and-motion)).
