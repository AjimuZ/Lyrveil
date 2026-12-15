# Obsidian Bloom 2 port, 2026-12-15

Status: recorded 2026-12-15, for phase P13 and [ADR 0057](../decisions/0057-obsidian-bloom-2.md). Each step of the
port adds its section here. Only P13.1 is recorded so far: the decision, the roadmap phase, the changelog entry and two
new rules of the frontend style check. The look of the app has not changed yet.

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
