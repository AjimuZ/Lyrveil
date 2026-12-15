# Obsidian Bloom 2 port, 2026-12-15

Status: recorded 2026-12-15, for phase P13 and [ADR 0057](../decisions/0057-obsidian-bloom-2.md). Each step of the
port adds its section here. Recorded so far: P13.1, the decision, the roadmap phase, the changelog entry and two new
rules of the frontend style check; and P13.2, the new tokens, white text on primary fills, Inter titles, Pixelify Sans
removed, the standard easing and the regenerated notices. Since P13.2 the screens show the new palette, radii, type and
motion with their old layout and pixel icons.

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
