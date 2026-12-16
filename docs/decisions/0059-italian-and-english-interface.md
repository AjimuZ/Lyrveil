# ADR 0059: The interface in Italian and English

Status: accepted (2026-12-16), decided by the owner, who asked for the interface in Italian and English before the
README screenshots were taken again in English. Implementation: delivered in roadmap item P14.1.

## Context
- The interface shipped only in Italian (R-LNG-01). `Translator` already read one catalog, `i18n/it.json`, with typed
  keys, `{name}` placeholders and `Intl` plural forms, and every interface string was in that catalog; templates read
  it through the impure `t` pipe. A few formatters still named the locale `it-IT` directly.
- The settings hub (screen 8) showed **Lingua dell'interfaccia** as text only, "Italiano".
- The public README is in English, and its screenshots show the interface.
- The language of the characters' text is a different setting: per character and per conversation (R-LNG-05).

## Decision
- The interface ships in Italian and English. Italian stays the default (R-LNG-01) and the reference catalog;
  `i18n/en.json` holds the same keys in the same order, with the same placeholders and the same kind of entry (text or
  plural forms). `tools/check-i18n.mjs`, run by `npm run lint`, refuses any difference.
- The choice is per browser: **Impostazioni**, **Generali**, **Lingua dell'interfaccia** is a menu with **Italiano** and
  **English**, each written in its own language. It stores `lyrveil.language` in `localStorage`; an unknown or
  unreadable value means Italian.
- A change reloads the app. An app initializer reads the preference and loads the catalog before the first screen draws,
  so every screen, store and formatter starts in one language, and nothing has to follow a change at run time.
- The English catalog is a lazy chunk, so the Italian interface downloads nothing more. If it cannot load, the app
  starts in Italian.
- `Translator.language` and `Translator.locale` (`it-IT` or `en-US`) drive `Intl` formatting; the formatters that named
  `it-IT` read the locale instead. `Translator.use` sets the catalog, the locale and the document's `lang` together.
- The characters' replies follow the conversation's language, not the interface's. The two settings stay separate.

## Alternatives
- Keep the choice on the server, in `PATCH /settings`: one language for every device of an installation, but a backend
  change and a read before the first screen. A browser preference is enough for one user and matches the device's own
  language.
- Switch at run time without a reload: the pipe would follow, but formatters and texts that screens computed once
  would stay in the old language until they are rebuilt.
- Follow the browser's language by default: R-LNG-01 makes Italian the default, and an Italian user with an English
  browser would get English without asking.
- Angular's own i18n with one build per language: two builds, two images and a language in the URL, for an app served
  from one place offline.

## Consequences
- An English user sees the whole interface in English, including dates, numbers and plurals.
- Text that the server writes stays Italian: the `detail` that some errors carry (validation messages) and the lines
  of the card import report. Translating them is a backend change.
- A new key needs both catalogs, or `npm run lint` fails.
- Keys whose text describes Italian-only behavior (Italian sample phrases for the address form, the Creator's note that
  free text is read in Italian) keep that meaning in English.
