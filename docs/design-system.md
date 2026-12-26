# Design system: Obsidian Bloom 2

Status: accepted (2026-11-01), redesigned as Obsidian Bloom 2 by [ADR 0057](decisions/0057-obsidian-bloom-2.md) on
2026-12-15. Implementation: delivered in roadmap phase [P13](roadmap.md#p13-obsidian-bloom-2-redesign), steps P13.1 to
P13.12; this document describes the app as it is after P13.12. Each step's checks are recorded in the
[P13 verification note](verification/2026-12-15-p13-obsidian-bloom-2-port.md), and the full gates of the last step in
[its P13.12 section](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1312-aliases-phone-spec-docs-and-gates).
The first look, Obsidian Bloom (P01.5 to P08: nine brand colors, Pixelify Sans titles, pixel icons, 2 to 6 px radii,
`steps()` motion), is gone; [ADR 0023](decisions/0023-obsidian-bloom-accessibility-extensions.md) keeps its 3:1 control
boundary and its rule that status always has words.

Obsidian Bloom 2 is a night-mood messaging app: the owner's mockup, adapted to Lyrveil, "similar, not identical", with
WhatsApp's structure on phones. It must feel like a real product used every day. It never looks like a dashboard, a
terminal or a game menu, and it draws no control for a feature Lyrveil does not have.

## Principles

| Do | Avoid |
| --- | --- |
| Dark violet surfaces, layered by lightness, with faint hairlines | Excessive neon or glow |
| Soft radii of 10 to 16 px, round avatars and pills | Pixel art, pixel fonts, sprites, stepped corners |
| One violet accent for the primary action, lavender for links and live hints | Several competing accent colors |
| Short eased motion (120 to 240 ms) | Continuous animation, except real activity indicators |
| Real values in meters and bars, said in words too | Invented numbers or percentages |
| Glass only over photos (`--ob-glass`) | Invasive glassmorphism |

## Color tokens

The palette is the prototype's, sampled from the owner's mockup ([ADR 0057](decisions/0057-obsidian-bloom-2.md)).
`frontend/src/styles/tokens.scss` holds every token, ported 1:1 from the prototype's `styles/tokens.css` with the
`--ob-` prefix; the tables below list the ones the roles depend on. The palette is the owner's: a value changes only
with the owner's agreement. Status always uses words as well as color.

| Role | CSS variable | Value | Use |
| --- | --- | --- | --- |
| Background | `--ob-bg` | `#10101B` | Page, sidebar, rail, conversation header, details |
| List background | `--ob-bg-list` | `#141420` | Chat list column, composer bar |
| Surface | `--ob-surface` | `#1C1C27` | Cards, menus, fields, tab bars, dialogs |
| Surface 2 and 3 | `--ob-surface-2`, `--ob-surface-3`, `--ob-surface-3-strong` | `#20202C`, `#2A2640`, `#302C47` | Secondary and tonal buttons, key caps, tooltips, toasts |
| Character bubble | `--ob-bubble-ai` | `#282436` | Character messages |
| User bubble | `--ob-bubble-user` | `#56398E` | The user's messages |
| Selected | `--ob-selected`, `--ob-selected-border` | `#302846`, `#8E70BC` | The open chat's row |
| Navigation pill | `--ob-nav-active` | `#3C2C56` | The current item of the sidebar, rail and bottom bar |
| Divider | `--ob-divider` | `#262634` | Decorative separators only |
| Control line | `--ob-line-control` | white at 34 % | The 3:1 boundary of fields, switches and key caps |
| Primary | `--ob-primary` | `#7C4DC0` | Primary buttons, active chips and tabs |
| Primary strong | `--ob-primary-strong` | `#8650C8` | Send button, FAB |
| Badge | `--ob-badge` | `#9656DA` | Unread badge |
| Lavender | `--ob-lavender` | `#C4ADF3` | Links, the brand, live hints, the focus ring (`--ob-focus`) |
| Lavender 2 | `--ob-lavender-2` | `#CDB9F6` | Secondary text inside the user bubble |
| Tick | `--ob-tick` | `#D1CEFF` | Read ticks on the user bubble |
| Pink | `--ob-pink` and its gradient ends | `#D97CEC` | The relationship bar and heart |
| Text | `--ob-text`, `--ob-text-2` | `#FFFFFF`, `#DDDAE6` | Main text, list previews |
| Muted text | `--ob-text-muted` | `#B6B0CC` | Times, secondary lines, placeholders |
| On primary | `--ob-on-primary` | `#FFFFFF` | Text and icons on primary, primary-strong and badge fills |
| Danger | `--ob-danger` | `#F07A8A` | Errors, destructive actions |
| Amber | `--ob-amber` | `#F0B868` | Warnings, "Si avvia…" |
| Green | `--ob-green` | `#50D47A` | Healthy status ("Pronto", "Tutto in locale") |

State layers are translucent white over any fill: `--ob-state-hover` 6 % and `--ob-state-press` 11 %, also as images,
`--ob-layer-hover` and `--ob-layer-press`. Every hover and press is drawn as `background-image` over the control's own
fill instead of replacing it, so a filled control keeps its color and the state stays visible (a primary button:
`background: var(--ob-layer-hover) var(--ob-primary)`). Scrims (`--ob-scrim`, `--ob-scrim-strong`), the wallpaper dim,
`--ob-glass`, shadows and gradients are built from the tokens with `color-mix()`.

`scripts\lyrveil.cmd test lint` runs `frontend/tools/check-styles.mjs`, which has four rules, each reported as
`file:line: problem`:

1. No color literal outside `frontend/src/styles/tokens.scss`: hex colors, color functions such as `rgb(` and
   `oklch(`, and CSS named colors in declaration values, in every `.scss` and `.css` file under `frontend/src/`.
   `color-mix(` of tokens, `transparent` and `currentColor` are allowed. ESLint forbids inline component `styles` and
   template style attributes, so every component style is in a file the check reads.
2. Every `var(--ob-*)` in those stylesheets names a custom property that `tokens.scss` declares, so a token is removed
   only with its last use.
3. No template under `frontend/src/app/`, either a `.html` file or the inline `template` string of a component, holds a
   color literal in a `fill`, `stroke` or `stop-color` attribute: inline SVG such as the brand mark takes
   `currentColor` or a token set from its stylesheet. `url(...)`, `none`, `currentColor` and bindings pass.
4. No stylesheet, `tokens.scss` included, declares or uses a retired name: the first look's names that stayed as
   aliases from P13.2 to P13.11 (`--ob-elevated`, `--ob-border`, `--ob-primary-hover`, `--ob-accent`, `--ob-warning`,
   `--ob-success`, `--ob-control-border`, `--ob-hover`, `--ob-radius-sm`, `-md` and `-bubble`, `--ob-space-1` to
   `-6`, `--ob-quick`, `--ob-panel`, `--ob-shadow-overlay`, `--ob-font-ui`, `--ob-font-pixel`) and `--ob-px`, the pixel
   ornaments' unit. Each report names the token to use instead. P13.12 removed them; this rule keeps them out, because
   rule 2 alone would accept one declared again in `tokens.scss`.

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
| Control line on background, list, surface, surface 2 | 3.08, 3.11, 3.10, 3.09 | Boundary of fields, switches and key caps |
| Control line on surface 3, surface 3 strong | 3.00, 2.93 | **No field or switch** on these two surfaces |
| Divider on background, surface | 1.27, 1.13 | **Decorative only.** Never the only boundary of a control |
| Focus ring on background, surface, user bubble | 9.55, 8.53, 4.48 | Focus |
| Danger on background, surface, surface 2 | 7.06, 6.31, 6.02 | Text. 3.31 on the user bubble is too low for text |
| Amber on background, surface, user bubble | 10.58, 9.45, 4.96 | Text |
| Green on background, surface | 9.93, 8.87 | Text |

The hover of a primary fill is the hover layer over it (white text stays above 5:1), never a swap to lavender, because
white on lavender is below 2:1. The divider cannot identify an input by itself, so fields use `--ob-line-control`.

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

| Group | Tokens | Values |
| --- | --- | --- |
| Radii | `--ob-r-*` | Icon buttons and image tiles 10, cards, menus and the search field 12, bubbles and the composer field 14, the FAB and dialogs 16, pills and avatars full |
| Spacing | `--ob-sp-0-5` to `--ob-sp-16` | 2 to 64 px on a 4 px grid, with 2, 6, 10 and 14 px steps |
| Type | `--ob-fs-*`, `--ob-fw-*`, `--ob-lh-*` | See Typography |
| Icons | `--ob-icon-14` to `--ob-icon-28` | Icon sizes in pixels |
| Motion | `--ob-dur-*`, `--ob-ease-*` | See Motion |
| Layout | `--ob-sidebar-w` 190, `--ob-rail-w` 72, `--ob-list-w` 325 (320 under 1280 px), `--ob-panel-w` `clamp(360px, 26vw, 430px)`, `--ob-drawer-w` 430, `--ob-header-h` 72, `--ob-appbar-h` 56, `--ob-appbar-chat-h` 60, `--ob-bottomnav-h` 68, `--ob-navline-h` 0 (44 while a model download shows its line over the phone navigation), `--ob-content-max` 1100, `--ob-target` 44 | See Layout |
| Safe area | `--ob-safe-top`, `-right`, `-bottom`, `-left` | `env(safe-area-inset-*)`, for phones with rounded corners and notches |
| Shadows | `--ob-shadow-sm`, `-md`, `-lg`, `-drawer`, `-popover`, `-fab` | Floating layers only; depth elsewhere comes from surfaces and hairlines |
| Stacking | `--ob-z-*` | Raised, sticky, FAB, navigation, scrim, drawer, popover, toast, skip link |
| App | `--ob-viewport-height` | The visible viewport height, set by `followVisualViewport`; `100dvh` without a `visualViewport` |

## Typography

Every text is Inter Variable (`--ob-font-sans`), bundled from `@fontsource-variable/inter`. The desktop sizes are the
mockup's sizes times 0.91, because Inter runs about 9 % wider than the mockup's typeface; phones have their own scale
(`--ob-fs-phone-*`). `styles/typography.scss` sets the base roles; screens use the rest of the scale.

| Role | Size and weight |
| --- | --- |
| Body | `--ob-fs-body` (14.25 px), 400; 15 px on phones |
| Messages and composer | `--ob-fs-message` and, on phones, `--ob-fs-phone-message`: the body size times `--ob-text-scale`, which **Impostazioni > Dimensione dei messaggi** sets on the root: 0.9, 1, 1.15 or 1.3 (P25.17). On a touch screen the composer never goes under 16 px |
| Page titles (`h1`) | `--ob-fs-display` (23.5 px), 700; the phone app bar's title 22 px |
| Conversation and details names | `--ob-fs-title` (22 px), 700; 17 px in the phone chat app bar |
| Section and dialog titles (`h2`) | `--ob-fs-lead` (17 px), 600 |
| Chat-row names, card titles, sidebar labels | `--ob-fs-heading` (15.5 px), 600 |
| Buttons, chips, search, status lines | `--ob-fs-ui` (13.75 px), 500 to 600 |
| Previews, card body, pills, links | `--ob-fs-small` (12.75 px) |
| Times, dates | `--ob-fs-meta` (12 px), tabular figures (`.ob-tnum`) |
| Brand | `--ob-fs-brand` (25 px), 700, lavender |
| Avatar initials | 600, white on the profile gradient |
| Code, keyboard keys, sample output | JetBrains Mono, `--ob-fs-meta` (12 px), 400 |

JetBrains Mono appears only in `code`, `kbd`, `samp` and the few identifiers, prompts and commands styled as code.
Both families are bundled locally through `@fontsource`, so the app works offline: Inter Variable upright and italic
and JetBrains Mono 400, every subset of each, listed in the `styles` of `frontend/angular.json`. Inter Variable covers
every weight, so 600 and 700 are real faces and `font-synthesis-weight: none` forbids fake bold. No font is loaded
from the network; the strict build fails when a font the CSS names is missing from the output.

## Icons

- Lucide 1.92.0 (ISC, with a part derived from Feather under MIT), outlined, from the `lucide-static` package that
  `frontend/package.json` pins exactly in `dependencies`, because the sprite built from it ships.
- One static SVG sprite, `frontend/src/assets/icons/sprite.svg`: one `<symbol id="name">` per icon with
  `viewBox="0 0 24 24"`, `fill="none"`, `stroke="currentColor"`, `stroke-width="2"` and round caps and joins, so an
  icon takes the color of its text and scales to any size. The sprite opens with the package's license text in a
  comment, so the license travels with it. No icon JavaScript reaches the bundle.
- `frontend/tools/build-icons.mjs` lists in `REQUIRED_ICONS` the Lucide names the app draws; only those reach the
  sprite. An icon for a control Lyrveil does not have stays out (for example `bell-ring`).
- `node tools/build-icons.mjs build` (in `frontend/`) writes the sprite and `src/app/shared/ui/icon-names.ts`, the
  `IconName` union, so a template cannot name an icon the sprite lacks; `check` writes nothing. The output depends on
  the list and the package only, so a second build is identical. `npm run lint` runs the check, which fails when a
  built file differs, when a listed icon is missing from the package or is not plain shapes on the Lucide stroke
  attributes, when the sprite holds any paint other than `currentColor` (or `none`), and when the installed
  `lucide-static` is not the pinned version.
- `angular.json` copies the sprite to `/assets/icons/sprite.svg`. Its name has no content hash, so nginx serves it
  through the revalidated default location and a new build shows new icons at the next load.
- `ob-icon` (`name`, optional `label`, `size` in CSS pixels, default 20) draws one symbol of the sprite and is
  decorative (`aria-hidden="true"`) unless it has a `label`. Icon-only buttons carry the accessible name on the
  button, and a button whose word became an icon keeps the word as its name ("Invia", "Chiedi una foto", "Copia").
- The brand mark is an inline SVG butterfly (`core/shell/brand-mark.*`) filled from the brand tokens.

## Primitives

The primitives follow the prototype's `styles/components.css`. They come in two kinds. Controls and surfaces that are
plain HTML with a look are **global classes** with the `ob-` prefix, in `frontend/src/styles/components/_*.scss`,
loaded once by `styles/global.scss`: they count against the initial bundle budget only, never against the 8 kB budget
of a component stylesheet, and every screen uses them instead of its own `.button`, `.control` or `.card`. Parts with
behavior or markup of their own are **standalone components** in `frontend/src/app/shared/ui/`, with the same prefix,
plus two helpers.

Every hover and press is the state layer over the fill, and hover layers apply only under `(hover: hover)`, so a
tapped control on a touch screen does not keep its hover. Small controls keep a 44 px hit area on touch screens
(`pointer: coarse`) through an invisible `::after` box.

| Global class | Rules |
| --- | --- |
| `.ob-btn` | Labelled button, 40 px (44 on touch), radius 10, `--ob-fs-ui` semibold. Variants `--primary` (`--ob-primary`, white text, 5.71:1, 5.03:1 under the hover layer), `--secondary`, `--tonal`, `--ghost` (lavender text), `--danger` (danger text on a 14 % danger tint, 4.81:1); sizes `--sm`, `--lg`, `--block`; `--collapse` shows only the icon under 640 px. Disabled at 45 % opacity. |
| `.ob-icon-btn` | Icon-only button, 44 px, radius 10, its name in `aria-label`. Sizes `--xs` 32, `--sm` 36, `--md` 40, `--lg` 48; fills `--ghost`, `--round`, `--tonal`, `--soft`, `--glass`, `--danger`, and `--primary` (the violet gradient, for send). `aria-expanded="true"` keeps the hover layer; `aria-pressed="true"` turns the icon lavender. `.ob-icon-btn__badge` places a count. |
| `.ob-link` | Text link or text-only button in lavender, underlined on hover. |
| `.ob-fab` | Floating action button for phones: 56 px, radius 16, the violet gradient and `--ob-shadow-fab`. |
| `.ob-chip`, `.ob-chip-row` | Filter chip, 32 px, full radius; filled `--ob-primary` with white text when `aria-pressed`, `aria-selected` or `aria-checked` is true, at 45 % opacity while `aria-disabled`. The row scrolls sideways instead of wrapping. |
| `.ob-searchbox` | Search field, 38 px (44 on touch), radius 12, with a leading icon (`__icon`, `__input`); the focus ring goes around the box. Its label may be hidden but must exist. |
| `.ob-field`, `.ob-input`, `.ob-textarea`, `.ob-select` | Label above (`__label`), hint and error below (`__hint`, `__error`). The control boundary is `--ob-line-control` (3:1) and turns `--ob-danger` with `aria-invalid="true"`; the error text is referenced by `aria-describedby`. 16 px text on touch screens, so mobile browsers do not zoom. `.ob-select` wraps a native `<select>` and a chevron icon. |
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
| `.ob-sr-only`, `.ob-truncate`, `.ob-tnum` | Text for assistive technology only; one line with an ellipsis; tabular figures. |

| Component or helper | Rules |
| --- | --- |
| `ob-icon` | See Icons. |
| `ob-avatar` | Circle, sizes 28 (inside the picture of a group), 32, 36, 40, 44, 48, 52, 56, 60, 64, 72, 80, 88 and 96 px (48 by default). The picture when it loads, otherwise the first letter of the name in white on the profile gradient (4.53:1 at its lightest end). Never a made-up picture. Decorative unless it has `alt`. `ring` adds 3 px of `--ob-bg` around it. |
| `ob-tabs` | WAI-ARIA tabs: a segmented track whose active tab is filled `--ob-primary` with white text, an optional icon above each label. Roving tab index, arrows, Home and End with automatic activation; the panel is focusable. `sticky` keeps the track at the top of its scroll box, at `--tabs-top`. |
| `ob-gauge` | Segmented meter of a real value: `role="meter"` with its range and `valueText`, the fill cut at the exact proportion. Tones violet, pink, green, amber. An unknown value is a named image with a striped track, never zero. |
| `ob-pill` | Renders `.ob-pill` with a `tone` and `small`. |
| `ob-dialog` | Native `<dialog>` opened with `showModal()`. `variant="modal"`: centered, radius 16, on `--ob-scrim`, 560 px wide unless the host sets `--dialog-w` (the delete confirmations of a chat and a character use 440 px). `variant="drawer"`: anchored to the right edge, full height, at most `--ob-drawer-w` (430 px) and the full width on narrow screens, sliding in from the right. `variant="full"`: the whole viewport, for a photo. All return focus to the control that opened them on close or Esc. `flush` drops the padding so content with its own bar fills the box and scrolls itself (the conversation's details). |
| `ob-toast` | Bottom center above the safe area, `--ob-surface-3-strong`, 4 seconds, `aria-live="polite"`, never the only source of an error; the icon names the kind in shape and color. |
| `ob-empty-state` | A 24 px Lucide icon on a 48 px lavender tile, one sentence in muted text, one action. |
| `ob-skeleton` | Still rounded bars for loading, with a status text for assistive technology. No shimmer. |
| `popover.ts` | `placePopover` puts an open `popover` element below its anchor (an element or a point), aligned toward the middle of the screen, flips it above at the bottom edge and keeps it 8 px inside the viewport; `hasOpenPopover` tells the Esc and shortcut handlers to stand aside; `menuItemAfterKey` gives the arrow, Home and End moves of a menu. |
| `long-press.ts` | `obLongPress` emits `longPress` after a 500 ms press that moves less than 10 px, on a right click and on the context-menu key, and swallows the click that ends a press. A move, a scroll, a cancelled pointer or leaving the element cancels it. It is a shortcut only: the element keeps a visible button for the same menu. |

Implementation notes:

- `@angular/aria` and `@angular/cdk` are not dependencies. `ob-tabs` implements the WAI-ARIA tabs pattern itself,
  menus use the native popover API, and `ob-dialog` relies on `showModal()` for the inert page, plus its own Tab wrap,
  because the browser alone hands focus to its own interface after the last control.
- While a `:popover-open` element exists, `ShortcutService` and the conversation's Esc handler do nothing, so Esc
  closes the menu and nothing behind it.
- The **Nuova conversazione** dialog (`features/chats/new-chat-dialog.*`) is its own native `<dialog>` with the look
  of `ob-dialog` (surface, radius 16, scrim) and the global field and button classes; under 640 px it fills the
  screen, as the prototype's sheet does. The shortcut help (`?`) is an `ob-dialog` whose key caps are `kbd` on
  `--ob-surface-2` with the control line.
- `ob-toast` is the outlet and `ToastService` the queue; no screen places the outlet yet, and the notification center
  draws its own toast. The chat list, conversation, gallery, scenarios, worlds, lore and personas screens show
  `ob-skeleton` while loading and `ob-empty-state` when empty.

## Motion

| Case | Motion |
| --- | --- |
| Hover, press | The state layer over the fill, background and border, 120 ms, `--ob-ease-standard` |
| Dialogs, menus, popovers | Fade, 4 px rise and 98 % scale, 160 ms, `--ob-ease-out` |
| Drawer | Slides in from the right edge, 160 ms, `--ob-ease-out` |
| Toast | Fade, 8 px rise and 98 % scale, 240 ms, `--ob-ease-out` |
| New message | Fade and 4 px rise, 120 ms, `--ob-ease-standard` |
| FAB press | 96 % scale, 120 ms |
| Typing indicator | Three dots that fade in turn, only during real generation |

`--ob-ease-standard` is `cubic-bezier(0.2, 0, 0, 1)`. `prefers-reduced-motion: reduce` sets every duration to 0 ms and
removes all nonessential motion. The typing indicator then becomes static text: "sta scrivendo…".

## Sound

Five short sounds ([ADR 0121](decisions/0121-sound-effects.md)) that the browser makes from the recipes of
`frontend/src/app/core/audio/sound-recipes.ts`. They are small glass bells: each note is a pure tone with its octave,
which is quieter and gone in half the time.

| Sound | Notes | Length | It says |
| --- | --- | --- | --- |
| `sent` | C5 that slides up to G5 | 140 ms | Something of the user leaves |
| `received` | E5, B5 | 350 ms | A reply, or the offer of a photo, in the chat on screen |
| `photo` | E5, A5, C#6 | 390 ms | A photo in the chat on screen |
| `arrived` | B5, E6 | 380 ms | A message in another chat |
| `alert` | B4, F#4 | 380 ms | Something went wrong |

- What comes rises, and only what goes wrong falls. A new sound lasts less than 400 ms and stays between 300 and 2000 Hz,
  where the speaker of a phone works.
- The loudest moment of the loudest sound is 23, 16 and 10 dB under full scale at the three volumes **Basso**,
  **Normale** and **Alto** (computed from the recipes).
- A sound never says something alone: the bubble, the badge or the text of the failure is on the screen. Buttons, typing
  and moving through the app have no sound.

## Layout

Five breakpoints ([ADR 0057](decisions/0057-obsidian-bloom-2.md)), in `core/shell/viewport.ts`:

| Width | Navigation | Chats | Details |
| --- | --- | --- | --- |
| Under 640 px | Bottom bar of five items (**Chat**, **Personaggi**, **Storie**, **Immagini**, **Impostazioni**), 68 px plus the safe area, hidden inside a chat | The list or the chat, one at a time; the list has an app bar and a FAB | A page, `/chats/:id/details` |
| 640 to 899 px | A 72 px icon rail whose labels are tooltips (six items: **Scenari** and **Mondi** instead of **Storie**) | The list or the chat, one at a time | A drawer, at most 430 px |
| 900 to 1279 px | The rail | The list (320 px) beside the chat | A drawer |
| 1280 to 1439 px | A 190 px sidebar with labels and the status block "Stato delle risorse" | The list (325 px) beside the chat | A drawer |
| From 1440 px | The sidebar | The list beside the chat | Docked, `clamp(360px, 26vw, 430px)` (374 px at 1440 px), collapsible |

### Desktop, from 1440 px

```text
+-------------+----------------+--------------------------------+--------------+
| Lyrveil     | Chat       [+] | (o) Nerea Falchi    [q][i][:]  |      (o)     |
| [] Chat    3| [cerca...]     |                                | Nerea Falchi |
| [] Personag.| (o) Nerea 18:40|             Oggi               | [Profilo][..]|
| [] Scenari  |   ok, ammetto  |   +------------------------+   | Rapporto     |
| [] Mondi    | (o) Ilario ieri|   | ok, ammetto...   18:40 |   | Ricordi      |
| [] Immagini |   Il treno... 2|   +------------------------+   | Immagini     |
| [] Impost.  |                |        +-------------------+   |              |
|             |                |        | Com'è andata?  vv |   |              |
| Stato delle |                |        +-------------------+   |              |
| risorse     |                | ([img] Scrivi un messaggio) (>)|              |
+-------------+----------------+--------------------------------+--------------+
```

The conversation's messages and composer line up in a 760 px column over the dimmed wallpaper. While no chat is open,
a placeholder pane with the wallpaper and a hint stands beside the list; nothing opens a chat by itself. The other
screens are an `.ob-page` up to 1100 px wide, padded by `--ob-gutter` (32 px, 16 px on phones).

### Phone, under 640 px

```text
+---------------------+      +---------------------+      +---------------------+
| Lyrveil   [bell] [:]|      | [<] (o) Nerea   [:] |      | [<]  Nerea Falchi   |
| [cerca...]          |      |                     |      |         (o)         |
| (Attive)(Archiviate)|      | +---------------+   |      | [Prof][Mem][Img][Q] |
| (o) Nerea     18:40 |  ->  | | ok, ammetto   |   |  ->  | [Profilo][Memoria]..|
| (o) Ilario     ieri |      | +---------------+   |      | Rapporto            |
|                  [+]|      |     +-------------+ |      | Ricordi             |
| [Chat][Pers.][Stor.]|      | ([img] Scrivi.. )(>)|      |                     |
+---------------------+      +---------------------+      +---------------------+
```

- WhatsApp's structure: the chat list, then the full-width chat, then its details as a page; Back walks the same way.
- The bottom bar shows on every screen but a chat and its details. The current item has `aria-current="page"` and the
  violet pill; **Storie** is current on the scenarios and on the worlds, which switch between them with
  `lyr-stories-switch` under their `h1`.
- A long press opens a row's menu in the chat list and selects one message in a chat, whose app bar then shows the
  selection bar (copy, edit, regenerate, delete as the message allows). Both are shortcuts: the row keeps its
  **Azioni per…** button and the message its tools.
- The composer is one row with icon buttons for the photo and send (48 px) and follows the on-screen keyboard through
  `--ob-viewport-height`, `--ob-viewport-top` and `visualViewport`. On a touch screen (`TOUCH_QUERY`, no hover and a
  coarse pointer) sending closes the keyboard, as the caret leaves the composer; a tap on the field opens it again.
- The page never scrolls or bounces (`overflow: hidden` and `overscroll-behavior: none` on `html`); every screen
  scrolls inside the fixed shell. Taps show no browser highlight. Fields on a touch screen have text of at least 16 px,
  in any orientation, so iOS does not zoom into a focused field.
- Installed from the browser to the Home Screen, the app is standalone (`manifest.webmanifest`) and draws under the
  status bar, which the phone layout already pads with `--ob-safe-top` ([Frontend](frontend.md#installed-web-app)).
- Touch targets of at least 44 x 44 px. No horizontal scrolling at 320 px, or at 200 % zoom.

### Implementation notes (P08.2)

The heading keeps its P08.2 name, which other documents link to; the notes describe the layout as delivered in P13.

- **Shell** (`app.html`, `app.scss`): the left column and the screen. It is fixed over the visible viewport: as tall as
  it (`--ob-viewport-height`) and as far down the page as iOS scrolled it for the keyboard (`--ob-viewport-top`), both
  set by `followVisualViewport` in `core/shell/viewport.ts` from `visualViewport`, with `100dvh` and `0px` from
  `styles/tokens.scss` as the fallbacks; each screen scrolls inside it (P14.4). The column holds the brand
  row (butterfly, "Lyrveil", bell), `lyr-main-nav`, `lyr-download-status` while models are downloaded, and
  `lyr-status-block`; under 640 px its parts are placed on their
  own: the app bar on top of the chat list only, the navigation at the bottom. There is one bell at every size. See
  [Frontend](frontend.md#shell) and [Routes](frontend.md#routes).
- **Chats** (`features/chats/chats-layout.*`): the list is the first column, headed **Chat** (an `h2` while a chat is
  open beside it, so the screen has one `h1`; visually hidden on phones, where the app bar shows the brand), beside
  the conversation from 900 px. From 900 px the conversation's **Torna alle conversazioni** gives way to the list.
- **Conversation** (`conversation-screen.*`, `conversation-header.*`, `conversation-composer.*`, `chat-find.*`): a
  72 px header (the phone app bar under 640 px, whose avatar and name link to the details), the wallpaper, bubbles
  with the time inline and a tail on the first bubble of a run, day separators, and the composer. The details
  (`details/`) are docked from 1440 px (**Dettagli** collapses them, remembered in `localStorage`,
  `lyrveil.context-panel`), an `ob-dialog` drawer (`flush`) from 640 to 1439 px that traps focus and returns it to
  **Dettagli**, and under 640 px a page at `/chats/:id/details` with the character's name as its `h1`, while the chat
  stays mounted and hidden. See [Frontend](frontend.md#2-conversation).
- **Other screens**: `.ob-page` with card grids that fill the 1100 px content and narrow to fewer columns on smaller
  screens (**Personaggi** keeps two columns on phones; **Scenari** and **Mondi** one), the five-column **Immagini**
  grid (four under 900 px, three under 640 px), the settings hub's grouped rows, and on phones a sticky app bar and a
  FAB for the screen's main action.
- **Margins:** `--ob-gutter` is 32 px, and 16 px under 640 px; every screen and dialog pads with it. `body` sets
  `overflow-wrap: anywhere`, so no long word or identifier widens a screen.
- **Tested by** `core/shell/viewport.spec.ts`, `main-nav.spec.ts` and `context-panel-storage.spec.ts` (unit), and
  `tests/e2e/specs/responsive.spec.mjs` (T-QLT-04: eight screens and the conversation at 320, 390, 640, 1024, 1280 and
  1440 px and at 200 % zoom, emulated as a viewport of half the size, with the bottom bar, the 72 px rail and the
  190 px sidebar), `details.spec.mjs` (the three forms of the details) and `phone.spec.mjs` (390 x 844 with touch: the
  bottom bar on ten routes, the app bar and FAB, list, chat, details page and Back, and the long presses).

## Accessibility

| Area | Rule |
| --- | --- |
| Standard | WCAG 2.2 AA |
| Keyboard | All actions work without a pointer. See [Frontend](frontend.md#keyboard) |
| Focus | Always visible: 2 px solid `--ob-focus` with 2 px offset. Dialogs trap and return focus. A route change moves focus to the main heading |
| Lists | The chat list is a named list of links with a row menu. The message list is a `log` |
| Live regions | A completed reply is announced once. Streaming text is not announced token by token. Job status uses `polite` |
| Color | Status always has words or icons too |
| Loading | Skeletons and status text. A long operation always says what it waits for |
| Touch | Targets of at least 44 x 44 px on touch screens; a long press always has a visible button for the same thing |
| Motion | Honors reduced motion |
| Sound | Never alone: words or a sign on the screen say the same. Never over a voice message. One switch turns them off |
| Language | `<html lang="it">`. Message text carries the conversation language |

Implementation notes (P08.3, kept in P13):

- **Focus ring:** `:focus-visible` in `styles/global.scss` draws it for every control; no stylesheet removes it. A skip
  link (**Vai al contenuto**) is the first Tab stop, and a change of path moves focus to the screen's `h1`
  ([Frontend](frontend.md#keyboard) gives the exceptions).
- **Dialogs:** every dialog is a native `<dialog>` opened with `showModal()` (`ob-dialog` as a box, a drawer or, for a
  photo, the whole screen, and the new-conversation dialog). The browser makes the page behind it inert, Esc closes it, and
  focus returns to the control that opened it; `ob-dialog` also puts it back itself when the browser leaves it on the
  page body, and wraps Tab from the last control to the first and Shift+Tab the other way. The shortcut help (`?`) is
  one of them. A closed dialog leaves the accessibility tree.
- **Scrolling screen area:** `main` has `tabindex="0"`, so a keyboard user can scroll a screen whose content has no
  focusable control (`axe` rule `scrollable-region-focusable`).
- **Live regions:** the shell has one `aria-live="polite"` region (`Announcer`) for a finished reply and for a
  model download that stops or ends; toasts are
  `aria-live="polite"`; the conversation's typing, drawing and queue status, image progress, loading placeholders and
  the other status lines are `role="status"`, and errors are `role="alert"`. The message list is a `role="log"` with
  `aria-live="off"`, which is what keeps streaming text from being read token by token.
- **Text over the wallpaper:** bubbles are opaque and chips sit on `--ob-surface` or `--ob-glass`, so every text has a
  known background.
- **Departure from the first table:** the chat list is a list of links with a row menu, not a `listbox`. A `listbox`
  holds options, not links and buttons, and each row has both.
- **Tested by** `core/shell/shortcuts.spec.ts`, `core/shell/focus.spec.ts` and `features/conversation/chat-find.spec.ts`
  (unit), and `tests/e2e/specs/accessibility.spec.mjs` (T-QLT-03: `axe` on twelve screens: the ten of P08, the
  characters list and **Microfono dal telefono**; and the keyboard walkthroughs). `axe` runs once the entrance animations have finished, because it
  reads the color of text that is still fading in.

## Interface text

Text is Italian, informal and short. It describes people and actions, not technology. Neutral wording avoids assuming
a character's gender. A button whose word became an icon keeps the word as its accessible name.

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
| Runtime states | Pronto, Si avvia…, In pausa, Non risponde |

Technical terms appear only in **Impostazioni > Modelli AI**, **Risorse AI** and the folded **Dettagli tecnici** of the
gallery's lightbox.

## Verification

The P08 checks still apply to the new look: no literal colors outside the tokens (now with the undeclared-token,
SVG-attribute and retired-token rules), automated contrast with `axe` through Playwright, keyboard walkthroughs of the
screens, reduced motion, widths of 320, 390, 640, 1024, 1280 and 1440 px and 200 % zoom. Each P13 step ran its
targeted checks, and P13.12 ran every level and the screenshots; the exact results are in the
[P13 verification note](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1312-aliases-phone-spec-docs-and-gates).
