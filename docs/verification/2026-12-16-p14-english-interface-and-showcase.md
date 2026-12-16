# English interface and showcase screenshots, 2026-12-16

Status: recorded 2026-12-16, for phase P14, [ADR 0059](../decisions/0059-italian-and-english-interface.md) and
[ADR 0058](../decisions/0058-showcase-screenshots-from-real-models.md).

Machine: Windows 11 Pro with Docker Desktop, Node.js 24.22.1 and an RTX 4070 with 12 GB. Branch `main`, from
`1cf5714`, with the change in the working tree.

## P14.1: English interface

### What changed
- `frontend/src/i18n/en.json`, 1187 keys, the same as `it.json` in the same order.
- `core/i18n/language.ts` (the stored choice), `core/i18n/language-switch.ts` (store and reload), `Translator.use`,
  `Translator.language` and `Translator.locale`, and an app initializer in `app.config.ts`.
- **Impostazioni**, **Generali**, **Lingua dell'interfaccia** is a menu with **Italiano** and **English**.
- The gallery, the model settings, the runtime status and the settings hub format dates and numbers with
  `Translator.locale` instead of `it-IT`.
- The conversation keeps 24 px more room for the clock in English, where "07:35 PM" is wider than "19:35"; without it
  the clock overlapped the last words of a short message, as the first English shots showed.
- `frontend/tools/check-i18n.mjs` in `npm run lint`, and `tests/e2e/specs/language.spec.mjs`.

### Checks

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm run lint` in `frontend` | pass: ESLint, style check 0, catalog check 0, icons 0, API types 0 differences |
| Strict build | `npm run build` in `frontend` | pass: initial total 439.31 kB (116.38 kB compressed), `en-json` a lazy chunk of 56.74 kB (13.25 kB), strict build 0 problems |
| Unit tests | `npx ng test` in `frontend` | 67 files, 409 tests passed |
| Tool tests | `node --test tools/tools.test.mjs` in `frontend` | 18 passed, with the two catalog check tests |
| E2E, first run | `npx playwright test` on `language`, `smoke`, `accessibility`, `responsive` and `phone` against the test project | 108 passed, 1 failed: `language.spec.mjs` looked for a **Stories** link, which the 1280 px navigation shows as **Scenarios** and **Worlds**; the spec was corrected and passed alone |
| E2E, after the clock fix | the same five specs, with the test project's frontend rebuilt | 109 passed |
| Repository lint | `scripts\lyrveil.cmd test lint` | first run failed: T-QLT-08 was not named by a roadmap `Exit:` line; with the P14 exit, passed (19 checks ok) |

## P14.2: showcase screenshots

`npm run screenshots:showcase` ran against the `lyrveil` project started with `compose.showcase.yaml`, on the volume
`lyrveil-data-demo`, with Rocinante X 12B and NoobAI-XL 1.1.

- The first run stopped at the content guard: three biographies named children, as pupils or readers. The cards were
  rewritten without them.
- The second run created the five characters, their avatars, the scenario and the ten chat lines, and Kaede's cake
  picture. Its shots were in Italian and were not kept.
- A later run with a script bug sent the chat lines a second time; the repeated messages were deleted through
  `DELETE /messages/{id}`, and the script now matches the user's lines by `author`.
- The first English shots named a model file outside the catalog in **Add local file**. The script now sets that form
  to a file type with no file to offer, and refuses the shot otherwise.
- The final run took all eleven files. Every avatar, the cake picture and every shot were opened and reviewed: adult
  characters, no nudity, no real person, no private file name, path or address.
