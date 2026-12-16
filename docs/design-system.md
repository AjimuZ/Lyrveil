# Design system: Obsidian Bloom

Status: accepted (2026-11-01). Implementation: partial. The color and non-color tokens, the bundled font families (three until P13.2, two since) and the color literal check exist since P01.5a ([evidence](verification/2026-11-06-frontend-shell.md)). The icons, the icon build and the `ob-*` primitives exist since P08.1a; their Angular specs (`shared/ui/*-primitives.spec.ts`) were not run in that task, so they are written but not yet shown to pass; the icon build tests (`tools/build-icons.test.mjs`) and the lint level did pass. Reconciled on 2026-11-09: the motion rules and the loading and empty states of four screens (P08.1b), the responsive layouts (P08.2) and the keyboard, focus and live-region rules (P08.3) are delivered, as the implementation notes below say. Their end-to-end specs (`empty-loading`, `responsive`, `accessibility`) and the Angular specs of the primitives are written and have not run, so T-QLT-03 is not shown to pass. The motion of the remaining screens and the P08 exit checks are not delivered. Since P13.2 (2026-12-15) the color tokens, contrast, non-color tokens, typography and motion below follow Obsidian Bloom 2 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)), since P13.3 the icons do too, and since P13.4 the primitives and their motion; the principles and layout sections still describe the first look until P13.12 rewrites them. The specs of the reworked primitives (`shared/ui/*-primitives.spec.ts`, `popover.spec.ts`, `long-press.spec.ts`) ran and passed on 2026-12-15 ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p134-primitives-popover-and-long-press)).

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

State layers are translucent white over any fill: `--ob-state-hover` 6 % and `--ob-state-press` 11 %. Since P13.4
they are also tokens as images, `--ob-layer-hover` and `--ob-layer-press`, and every hover and press is drawn as
`background-image` over the control's own fill instead of replacing it, so a filled control keeps its color and the
state stays visible (a primary button: `background: var(--ob-layer-hover) var(--ob-primary)`). Scrims, shadows and
gradients are built from the tokens with `color-mix()`.

### Legacy names

Until P13.12 the old names stay in `tokens.scss` as aliases, so every stylesheet keeps working while the screens are
ported. A new stylesheet uses the new names.

| Old name | Now points to |
| --- | --- |
| `--ob-elevated` | `--ob-surface-2` |
| `--ob-border` | `--ob-divider` |
| `--ob-primary-hover` | `--ob-lavender` (a text color now: a primary fill's hover is the hover layer over it) |
| `--ob-accent` | `--ob-primary` |
| `--ob-warning`, `--ob-success` | `--ob-amber`, `--ob-green` |
| `--ob-control-border` | `--ob-line-control` |
| `--ob-hover` | `--ob-state-hover` |
| `--ob-radius-sm`, `-md`, `-bubble` | `--ob-r-sm` (8 px), `--ob-r-lg` (12 px), `--ob-r-xl` (14 px) |
| `--ob-space-1` to `--ob-space-6` | `--ob-sp-1`, `-2`, `-3`, `-4`, `-6`, `-8` (4 to 32 px, unchanged) |
| `--ob-quick`, `--ob-panel` | `--ob-dur-fast` (120 ms), `--ob-dur-base` (160 ms) |
| `--ob-shadow-overlay` | `--ob-shadow-lg` |
| `--ob-font-ui`, `--ob-font-pixel` | `--ob-font-sans` |

`--ob-px` (2 px) also stays declared until P13.12. Since P13.4 no stylesheet uses it: the pixel ornaments of
`ob-gauge`, `ob-tabs`, `ob-menu-item` and `ob-window` are gone.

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
  steps, as the approved prototype uses them; only those reach the sprite, 58 today. An icon for a control Lyrveil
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
  button. Since P13.4 an empty state draws its icon at 24 px on a 48 px tile.
- Icons in use: `image-plus` ("Chiedi una foto") and `send-horizontal` ("Invia") in the composer;
  `message-square-more` for empty lists and `image` for the empty gallery; `circle-alert`, `circle-check` and
  `bell` for error, success and information toasts; a tab's optional icon in `ob-tabs`.

## Primitives

Since P13.4 the primitives follow the prototype's `styles/components.css` ([ADR 0057](decisions/0057-obsidian-bloom-2.md)).
They come in two kinds. Controls and surfaces that are plain HTML with a look are **global classes** with the `ob-`
prefix, in `frontend/src/styles/components/_*.scss`, loaded once by `styles/global.scss`: they count against the initial
bundle budget only, never against the 8 kB budget of a component stylesheet, so a screen that uses them drops its own
`.button`, `.control` or `.card` and frees component budget. Parts with behavior or markup of their own are
**standalone components** in `frontend/src/app/shared/ui/`, with the same prefix, plus two helpers.

Every hover and press is the state layer over the fill (`--ob-layer-hover`, `--ob-layer-press`), and hover layers apply
only under `(hover: hover)`, so a tapped control on a touch screen does not keep its hover. Small controls keep a 44 px
hit area on touch screens (`pointer: coarse`) through an invisible `::after` box.

| Global class | Rules |
| --- | --- |
| `.ob-btn` | Labelled button, 40 px (44 on touch), radius 10, `--ob-fs-ui` semibold. Variants `--primary` (`--ob-primary`, white text, 5.71:1, 5.03:1 under the hover layer), `--secondary`, `--tonal`, `--ghost` (lavender text), `--danger` (danger text on a 14 % danger tint, 4.81:1); sizes `--sm`, `--lg`, `--block`. Disabled at 45 % opacity. |
| `.ob-icon-btn` | Icon-only button, 44 px, radius 10, its name in `aria-label`. Sizes `--xs` 32, `--sm` 36, `--md` 40, `--lg` 48; fills `--ghost`, `--round`, `--tonal`, `--soft`, `--glass`, `--danger`, and `--primary` (the violet gradient, for send). `aria-expanded="true"` keeps the hover layer; `aria-pressed="true"` turns the icon lavender. `.ob-icon-btn__badge` places a count. |
| `.ob-link` | Text link or text-only button in lavender, underlined on hover. |
| `.ob-fab` | Floating action button for phones: 56 px, radius 16, the violet gradient and `--ob-shadow-fab`. |
| `.ob-chip`, `.ob-chip-row` | Filter chip, 32 px, full radius; filled `--ob-primary` with white text when `aria-pressed`, `aria-selected` or `aria-checked` is true. The row scrolls sideways instead of wrapping. |
| `.ob-searchbox` | Search field, 38 px (44 on touch), radius 12, with a leading icon (`__icon`, `__input`); the focus ring goes around the box. Its label may be hidden but must exist. |
| `.ob-field`, `.ob-input`, `.ob-textarea`, `.ob-select` | Label above (`__label`), hint and error below (`__hint`, `__error`). The control boundary is `--ob-line-control` (3:1) and turns `--ob-danger` with `aria-invalid="true"`; the error text is referenced by `aria-describedby`. 16 px text on touch screens, so mobile browsers do not zoom. |
| `.ob-switch` | A native checkbox with `role="switch"`: 44 x 26 track with a 3:1 boundary while off, violet and the knob on the right while on. |
| `.ob-card` | Surface, radius 12, faint hairline; `__header`, `__title`, `__link` (at least 24 px, 44 on touch), `__body`; `--flush`, `--interactive`. |
| `.ob-pill` | Label, radius 12, tones `--green`, `--violet`, `--neutral`, `--lavender`, `--danger`; `--sm`, `--outline`. The text is the label; every tone is at least 4.89:1 over `--ob-bg` or `--ob-surface`. |
| `.ob-badge` | Unread count: white on `--ob-badge` (4.53:1), full radius; the digits are `aria-hidden` next to a text that says the count. |
| `.ob-status-dot` | 8 px dot next to a status word, for AI resources only, never for presence: ready (green), `--paused`, `--error`, `--starting` (pulses during real work only), `--unread`. |
| `.ob-list-group`, `.ob-list-row` | Settings-style list: rows of at least 60 px with a label, a sublabel and a trailing part, a separator from the label's start, the focus ring drawn inside. |
| `.ob-icon-tile` | A tinted rounded square behind an icon, 36 px (`--sm` 30, `--lg` 48), in lavender or `--pink`, `--green`, `--blue`, `--amber`, `--teal`, `--danger`, `--neutral`. |
| `.ob-bar` | Continuous meter (`role="meter"` with `aria-valuetext`), its fill width from `--value`; `--relation` (pink) and `--vram` (green). |
| `.ob-menu`, `.ob-popover` | Native `popover` in the top layer: surface, radius 12, `--ob-shadow-popover`, opening with a 160 ms rise. Menu items (`.ob-menu__item`, 40 px, 44 on touch) show the focus ring as an inset line; `--danger` keeps its word; `.ob-menu__sep` separates groups. |
| `.ob-appbar` | Phone app bar, 56 px (60 in a chat) below the safe area, with brand, title and actions of 44 px. |
| `.ob-page` | A routed screen: a title row of 72 px with one `h1.ob-page__title`, actions and body, up to `--ob-content-max`; under 640 px the title row is a sticky app bar. `.ob-hide-phone` and `.ob-only-phone` pick one control of a pair, such as a labelled button and a FAB with the same name. |

| Component or helper | Rules |
| --- | --- |
| `ob-icon` | See Icons. |
| `ob-avatar` | Circle, sizes 32, 36, 40, 44, 48, 52, 56, 60, 64, 72, 80, 88 and 96 px (48 by default). The picture when it loads, otherwise the first letter of the name in white on the profile gradient (4.53:1 at its lightest end). Never a made-up picture. Decorative unless it has `alt`. `ring` adds 3 px of `--ob-bg` around it. |
| `ob-tabs` | WAI-ARIA tabs: a segmented track whose active tab is filled `--ob-primary` with white text, an optional icon above each label (a single row of text when no tab has one). Roving tab index, arrows, Home and End with automatic activation; the panel is focusable. `sticky` keeps the track at the top of its scroll box, at `--tabs-top` (P13.9). |
| `ob-gauge` | Segmented meter of a real value: `role="meter"` with its range and `valueText`, the fill cut at the exact proportion and patterned in tiles. Tones violet, pink, green, amber. An unknown value is a named image with a striped track, never zero. |
| `ob-pill` | Renders `.ob-pill` with a `tone` and `small`. |
| `ob-dialog` | Native `<dialog>` opened with `showModal()`. `variant="modal"`: centered, radius 16, on `--ob-scrim`. `variant="drawer"`: anchored to the right edge, full height, at most `--ob-drawer-w` (430 px) and the full width on narrow screens, sliding in from the right. Both return focus to the control that opened them on close or Esc. `flush` drops the padding so content with its own bar fills the box and scrolls itself (the conversation's details, P13.9). |
| `ob-toast` | Bottom center above the safe area, `--ob-surface-3-strong`, 4 seconds, `aria-live="polite"`, never the only source of an error; the icon names the kind in shape and color. |
| `ob-empty-state` | A 24 px Lucide icon on a 48 px lavender tile, one sentence in muted text, one action. |
| `ob-skeleton` | Still rounded bars for loading, with a status text for assistive technology. No shimmer. |
| `popover.ts` | `placePopover` puts an open `popover` element below its anchor (an element or a point), aligned toward the middle of the screen, flips it above at the bottom edge and keeps it 8 px inside the viewport; `hasOpenPopover` tells the Esc and shortcut handlers to stand aside; `menuItemAfterKey` gives the arrow, Home and End moves of a menu. |
| `long-press.ts` | `obLongPress` emits `longPress` after a 500 ms press that moves less than 10 px, on a right click and on the context-menu key, and swallows the click that ends a press. A move, a scroll, a cancelled pointer or leaving the element cancels it. It is a shortcut only: the element keeps a visible button for the same menu. |

Implementation notes (P13.4):

- `ob-window`, `ob-menu-item`, `ob-bubble`, `ob-button`, `ob-field` and `ob-activity` were deleted: no screen used them.
  Their roles go to `.ob-card`, `.ob-menu__item`, the conversation's own bubbles, `.ob-btn`, `.ob-field` and
  `.ob-status-dot--starting`.
- `@angular/aria` and `@angular/cdk` are not dependencies. `ob-tabs` implements the WAI-ARIA tabs pattern itself, and
  `ob-dialog` relies on `showModal()` for the inert page, plus its own Tab wrap, because the browser alone hands focus
  to its own interface after the last control.
- While a `:popover-open` element exists, `ShortcutService` and the conversation's Esc handler do nothing, so Esc
  closes the menu and nothing behind it.
- `ob-toast` is the outlet and `ToastService` the queue; no screen places the outlet yet, and the notification center
  draws its own toast. The chat list, conversation, gallery, scenarios, worlds, lore and personas screens
  show `ob-skeleton` while loading and `ob-empty-state` when empty.
- Until the screens are ported (P13.6 to P13.11) they keep their own controls; P13.4 only changed their hover rules to
  the state layer.

## Motion

| Case | Motion |
| --- | --- |
| Hover, press | The state layer over the fill, background and border, 120 ms, `--ob-ease-standard` |
| Dialogs, menus, popovers | Fade, 4 px rise and 98 % scale, 160 ms, `--ob-ease-out` |
| Drawer | Slides in from the right edge, 160 ms, `--ob-ease-out` |
| Toast | Fade, 8 px rise and 98 % scale, 240 ms, `--ob-ease-out` |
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

- **Shell** (`app.html`, `app.scss`; since P13.6, [ADR 0057](decisions/0057-obsidian-bloom-2.md)): the left column
  and the screen. It is as tall as the visible viewport (`--ob-viewport-height`, set by `followVisualViewport` in
  `core/shell/viewport.ts` from `visualViewport`, with `100dvh` from `styles/tokens.scss` as the fallback), and each
  screen scrolls inside it. From 1280 px the column is a 190 px sidebar (`--ob-sidebar-w`) with labelled links; from
  640 to 1279 px a 72 px icon rail (`--ob-rail-w`) whose labels show as tooltips; under 640 px the navigation is a
  bottom bar of five items, at least 44 px each, with safe-area padding, and a conversation (`/chats/:id`) hides it.
  The sections above that draw a 320 px sidebar and a three-item bottom bar show the P08 layout; P13.12 rewrites them.
- **Sidebar content:** the brand row (butterfly, "Lyrveil", bell), the navigation and the status block "Stato delle
  risorse". Since P13.7 the chat list is the first column of `lyr-chats-layout`, headed **Chat**, beside the
  conversation from 900 px. Details in [Frontend](frontend.md#shell) and [Routes](frontend.md#routes).
- **Conversation** (`conversation-screen.*` and, since P13.8, `conversation-header.*`, `conversation-composer.*`,
  `chat-find.*`): messages and the composer line up in a 760 px column over the dimmed wallpaper. Since P13.9 the
  context panel is the conversation's details (`details/`): from 1440 px a column of `--ob-panel-w` that **Dettagli**
  collapses (remembered in `localStorage`, `lyrveil.context-panel`); from 640 to 1439 px an `ob-dialog` drawer
  (`flush`) that traps focus and returns it to **Dettagli**; under 640 px a page at `/chats/:id/details` with the
  character's name as its `h1`, while the chat stays mounted and hidden. The tabs are `ob-tabs` with the new `sticky`
  option, which keeps the track under the details' bar (`--tabs-top`). Under 640 px the header is the phone app bar
  with a 40 px avatar, whose avatar and name link to the details, and the composer is one row with icon buttons for
  the photo and send (their words remain the accessible names). See [Frontend](frontend.md#2-conversation).
- **Personaggi** (`characters-screen.*`, since P13.10): an `.ob-page` with a grid of cards, three columns in the
  1100 px content, narrower columns below 1280 px and two on phones. A card has a band of the avatar's colors, a
  ringed `ob-avatar` (88 px, 72 on phones) and **Chatta**, pinned to the foot so a row's buttons line up; its name link
  covers the card, so the focus ring is drawn around the card. On phones the page header is the sticky app bar and a FAB
  sits above the bottom bar. See [Frontend](frontend.md#characters-list).
- **Margins:** `--ob-gutter` (`styles/tokens.scss`) is 32 px, and 16 px under 640 px (24 and 12 px before P13.2);
  every screen and dialog pads with it. `body` sets `overflow-wrap: anywhere`, so no long word or identifier widens a screen.
- **Tested by** `core/shell/viewport.spec.ts` and `context-panel-storage.spec.ts` (unit), and
  `tests/e2e/specs/responsive.spec.mjs` (T-QLT-04: seven screens, eight since P13.10, and the conversation at 320, 640,
  1024 and 1440 px and at 200 % zoom, emulated as a viewport of half the size). Passed in the P08 exit, with the other
  `e2e` specs ([evidence](verification/2026-11-10-p08-exit.md)). Since P13.5 only `/settings/data` is still the
  placeholder screen, so the check on it covers the placeholder only. Since P13.6 the spec also runs at 390 and 1280 px
  and checks the bottom bar, the 72 px rail and the 190 px sidebar.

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
- **Dialogs:** every dialog is a native `<dialog>` opened with `showModal()` (`ob-dialog` in both variants, the new-conversation dialog and the gallery lightbox). The browser makes the page behind it inert, Esc closes it, and focus returns to the control that opened it; since P13.4 `ob-dialog` also puts it back itself when the browser leaves it on the page body. `ob-dialog` also wraps Tab from the last control to the first and Shift+Tab the other way, because the browser alone hands focus to its own interface after the last control. The shortcut help (`?`) is one of them.
- **Scrolling screen area:** `main` has `tabindex="0"`, so a keyboard user can scroll a screen whose content has no focusable control (`axe` rule `scrollable-region-focusable`).
- **Live regions:** the shell has one `aria-live="polite"` region (`Announcer`) for a finished reply; toasts are `aria-live="polite"`; the conversation's typing, drawing and queue status, image progress, loading placeholders and the other status lines are `role="status"`, and errors are `role="alert"`. The message list is a `role="log"` with `aria-live="off"`, which is what keeps streaming text from being read token by token.
- **Departure from the table:** the chat list is a list of links with a row menu, not a `listbox`. A `listbox` holds options, not links and buttons, and each row has both, so the list keeps the semantics that match its content.
- **Tested by** `core/shell/shortcuts.spec.ts`, `core/shell/focus.spec.ts` and `features/conversation/chat-find.spec.ts` (unit), and `tests/e2e/specs/accessibility.spec.mjs` (T-QLT-03: `axe` on the ten screens (eleven since P13.10, with the characters list) and the keyboard walkthroughs). Passed in the P08 exit ([evidence](verification/2026-11-10-p08-exit.md)); `axe` is run once the entrance animations have finished, because it reads the color of text that is still fading in.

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

Technical terms appear only in **Impostazioni > Modelli AI**, **Risorse AI** and the folded **Dettagli tecnici** of the
gallery's lightbox.

## Verification

P08 checks: no literal colors outside the tokens, automated contrast with `axe` through Playwright, keyboard walkthroughs of all ten screens, reduced motion, widths of 320, 640, 1024 and 1440 px, 200 % zoom, and a visual check of
Pixelify Sans with Italian accents. Since P13.2 the titles are Inter, and `axe` on the ten screens passed again on the new palette ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p132-tokens-type-and-motion)).
