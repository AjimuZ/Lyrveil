# ADR 0057: Obsidian Bloom 2

Status: accepted (2026-12-15), decided by the owner, who approved the look of the redesign prototype on 2026-12-15.
Supersedes, in part: [ADR 0023](0023-obsidian-bloom-accessibility-extensions.md) (its palette and its rule that pixel
fonts stay in titles and labels). Its 3:1 boundary for controls, its rule that status always has words or icons, and
its rule that a check refuses color literals outside the token file stay. Implementation: delivered in the twelve
steps of roadmap phase [P13](../roadmap.md#p13-obsidian-bloom-2-redesign), P13.1 to P13.12: this record and the style
rules, the palette, type, motion and icons, the shared primitives, the settings hub, the shell, the chats layout, the
conversation, its details, the characters list, the other screens, and in P13.12 the removal of the old token names,
the phone e2e spec, the final documents and new screenshots
([evidence](../verification/2026-12-15-p13-obsidian-bloom-2-port.md)).

## Context
- The owner gave a mockup of a night-mood messaging app and asked that Lyrveil be "simile sì, non uguale": similar to
  the mockup, not identical, adapted to Lyrveil, with WhatsApp's structure on phones and the mockup's colors, and with
  no interface for anything Lyrveil does not have or plan.
- A static prototype, "Obsidian Bloom 2" (HTML, CSS and a little JavaScript), was built from that direction in a
  gitignored folder under `test-results/`. It is not part of the repository. The owner approved its look on
  2026-12-15, and the Angular app reproduces it in steps.
- The project rule stays: every control that is drawn has real behavior today. The prototype was drawn from the
  feature map of [Frontend](../frontend.md), and a few of its controls still have no backend.
- The current look, Obsidian Bloom (P01.5 to P08), uses the nine brand colors of the brief, Pixelify Sans in titles,
  2 to 6 px radii, `steps()` easing and 16 x 16 pixel icons drawn as ASCII grids. The mockup has none of these.

## Decision
- **Palette.** The prototype's palette, sampled from the mockup, replaces the nine brand colors and the three semantic
  colors of ADR 0023. Key values: background `#10101B`, list column `#141420`, surfaces `#1C1C27` to `#302C47`,
  character bubble `#282436`, user bubble `#56398E`, primary `#7C4DC0` (send button and FAB `#8650C8`), badge
  `#9656DA`, lavender `#C4ADF3` for links, live hints and the focus ring, pink `#D97CEC` for the relationship bar, green
  `#50D47A` for healthy status, danger `#F07A8A`, amber `#F0B868`, text white and muted text `#B6B0CC`. Text on a
  primary fill is white (`--ob-on-primary`), because dark text on `#7C4DC0` is 3.31:1.
- **Contrast**, computed with the WCAG 2.2 formula on 2026-12-15: white on primary 5.71:1, white on the badge 4.53:1,
  the user bubble's time (`#CDB9F6`) on the user bubble 5.00:1, danger on surface 6.31:1, muted text on surface
  8.09:1. The control boundary `--ob-line-control` (white at 34 % over the surface, each channel rounded as rendered)
  is 3.08:1 on the background `#10101B`, 3.11:1 on the list column `#141420`, 3.10:1 on the surface `#1C1C27`, 3.09:1
  on the second surface `#20202C` and 3.07:1 on the composer field `#242034`, so the 3:1 rule of ADR 0023 still holds
  on those five. It is 3.00:1, at the limit, on the third surface `#2A2640` and 2.93:1 on its stronger variant
  `#302C47`, so no field or switch with that boundary sits on those two surfaces.
- **Tokens.** Every token keeps the `--ob-` prefix and lives in `frontend/src/styles/tokens.scss`. The prefix also keeps
  names such as `--ob-green` and `--ob-lavender` clear of the named-color rule of the style check. The old token names
  stayed as aliases of the new values from P13.2 to P13.11, so screens could move one at a time; P13.12 removed them
  with `--ob-px`, the pixel ornaments' unit.
- **Style check.** `frontend/tools/check-styles.mjs` gets three rules: every `var(--ob-*)` in a stylesheet under
  `frontend/src/` names a custom property that `tokens.scss` declares, which makes removing the aliases safe; and no
  template under `frontend/src/app/`, either a `.html` file or the inline `template` string of a component, holds a
  color literal in a `fill`, `stroke` or `stop-color` attribute, so inline SVG such as the brand mark takes
  `currentColor` or a token set from its stylesheet. Since P13.12 a third rule refuses the retired names (the aliases
  and `--ob-px`) in any stylesheet, `tokens.scss` included, and names the token to use instead, so they cannot come
  back with a new declaration.
- **Type.** Inter for all text, at 400 to 700, at the prototype's sizes calibrated on the mockup. JetBrains Mono only
  for `code`, `kbd` and `samp`. Pixelify Sans leaves the app. All fonts stay bundled; nothing is loaded from the
  network.
- **Icons.** Lucide 1.92.0 (ISC), from the pinned `lucide-static` package, built at build time into the static sprite
  that `ob-icon` already uses: 24-unit view box, stroke `currentColor`, stroke width 2, round caps and joins. The ASCII
  grids go.
- **Shape and motion.** Radii of 6 to 16 px (bubbles 14, cards 12, icon buttons 10, FAB 16). Durations of 120, 160 and
  240 ms with the easing `cubic-bezier(0.2, 0, 0, 1)` instead of `steps()`, and 0 ms under `prefers-reduced-motion`.
- **Breakpoints.** Under 640 px: one pane with WhatsApp's structure and a bottom navigation. 640 to 899 px: a 72 px
  icon rail and one pane. 900 to 1279 px: the rail, the chat list (320 px) and the conversation. 1280 to 1439 px: a
  190 px sidebar with labels, the list (325 px) and the conversation. From 1440 px: the details panel docked on the
  right, `clamp(360px, 26vw, 430px)` wide.
- **Navigation.** Wide layouts: Chat, Personaggi, Scenari, Mondi, Immagini, Impostazioni. Phones: Chat, Personaggi,
  Storie, Immagini, Impostazioni, where Storie opens Scenari, a switch "Scenari / Mondi" sits at the top of both, and
  Storie stays current on both routes. Chat carries the unread total. The notification bell stays one instance, beside
  the brand or in the phone app bar.
- **Settings hub.** `/settings` becomes a hub with the default persona, the interface language (read-only, Italiano),
  the diagnostic mode switch, and links to Le tue persone, Modelli AI, Risorse AI and Dati e backup. Modelli, Risorse
  AI and Le tue persone leave the main navigation only once the hub has landed. The resources store is shared by
  reference count, so the hub, the Risorse AI screen and the status block can each hold it. A status block "Stato
  delle risorse" (everything local, the text and image runtimes in words: Pronto, Si avvia…, In pausa, and the VRAM
  bar) links to Risorse AI; it shows in full from 1280 px and as a cluster in the rail.
- **Chat list and conversation.** The list sits beside the conversation from 900 px, through a parent route `chats`
  with the list, a placeholder pane and the conversation as children. The conversation gets the mockup's header,
  wallpaper (a local render, WebP of at most 250 KB), bubbles with the time inline, day separators and composer.
- **Details.** The conversation's context panel becomes the details: docked from 1440 px, a drawer (a native `dialog`
  opened with `showModal()`) from 640 to 1439 px, and its own page `/chats/:conversationId/details` on phones. Tabs
  Profilo, Memoria, Relazione and Chat show what the API already returns: the card, the relationship, its history,
  episodes, memories and the chat's images.
- **Personaggi.** `/characters` becomes a grid of character cards. `avatar_url` and `occupation` are added to the
  character list response as an additive API change.

## Deviations
Where the port departs from the prototype, on purpose:
- No chat opens by itself on wide layouts. Opening one would mark it read and add a second `h1`. A placeholder pane
  shows instead, and the list's heading becomes an `h2` while a chat is open. On phones the list's `h1` "Chat" is
  visually hidden, because the app bar shows only the brand.
- Labels the tests and users rely on stay: "Fissa in alto" and "Rimuovi dalla cima" instead of "Fissa",
  "Torna alle conversazioni" instead of "Indietro", and the accessible name "Usa questo modello" on the "Usa" button.
  The tool buttons of a message become icons but keep the names Copia, Modifica, Rigenera and Elimina.
- Left out, because no backend exists for them: "Ricorda questo" on a message (no route), search on the server (the
  header's search button opens the existing find bar), cancelling an image, the per-chat proactive messages switch,
  the per-model VRAM on Modelli AI, and on the settings hub the time zone, the characters' default language, the
  first-start notice, the global proactive, photo detection and contextual image switches, and Info. Dati e backup
  stays the placeholder it is today. The mockup's microphone, attachments, reply suggestions, Energia, presence dot,
  hearts and mute bell were never drawn.
- The settings hub draws no information buttons beside the interface language and the time zone: the time zone is
  left out, and the language's note spoke of the characters' default language. Its persona card has a violet wash
  instead of the prototype's wallpaper strip until the wallpaper arrives with the conversation (P13.8). The switch
  **Modalità diagnostica** sits in **Generali**, because the other switches of the prototype's "Chat e immagini" group
  are left out and a group of one would be empty of purpose.
- The shell: the Scenari / Mondi switch of the phone Storie item arrives with those screens (P13.11); until then Storie
  opens the scenarios and stays current on the worlds. The phone app bar shows only on the chat list, so on other
  phone screens the bell is not reachable, though its toasts still show. The status block names the active text model
  and the card only as tooltips, and draws no image model name, which the resources response does not carry. Its full
  link is named by its own words (WCAG 2.5.3, label in name) after a hidden "Risorse AI: tutto in locale.", so the
  rows read "Testo Pronto, Immagini In pausa, Scheda video …"; the rail's cluster, which shows no words, carries the
  same facts as its label. The phone **Altre azioni** menu holds only actions that exist: Nuovo personaggio, Importa
  una card and Impostazioni.
- The chat list (P13.7): the **+** has no tooltip, because its accessible name **Nuova conversazione** already says
  what it does and the phone FAB carries the same name; the preview keeps the single string "Tu: ‹testo›" instead of
  a separately styled "Tu:"; the row menu's **Elimina** keeps the undo notice instead of a confirmation. From 900 px
  the conversation's header drops **Torna alle conversazioni**, which the list beside it makes redundant, and the note
  of a chat that cannot be opened keeps it as a link. Since P13.9 `/chats/:conversationId/details` is a componentless
  child of the conversation's route, so the chat stays mounted while its details open and close.
- The phone selection bar selects one message only, because no action works on several.
- The conversation (P13.8): no avatar beside each bubble, since the header names the character and the 760 px column
  keeps the room for text; the tail sits on the first bubble of a run for both authors (the character's at the top
  left, the user's at the top right) rather than on the user's last bubble; the message tools sit at the top of the
  row on its empty side, shown while the row is hovered or focused, with no folded "Azioni del messaggio" menu, and
  on touch screens they answer only to focus because a long press selects; the alternatives pill stays under the
  latest reply.
- The gallery's lightbox folds the generation metadata into a collapsed "Dettagli tecnici" section, and the gallery's
  Tipo filter keeps the real image purposes. Worlds show their number of entries, which the data has, not a count of
  books.
- The Chat tab of the details keeps the persona note and the links to worlds, which the prototype does not show.
- Personaggi (P13.10): **Chatta** opens the character's newest active chat and starts one only when there is none,
  because starting a new chat on every press would pile up empty chats; the profile's **Nuova conversazione** still
  starts a new one. The screen adds the chips **Attivi** and **Archiviati**, which the list route already serves, so
  an archived character can be found again (without **Chatta**). On phones the app bar shows **Importa una card** as
  an icon button instead of an **Altre azioni** menu with that single item. The name that opens the profile is a link,
  not a button. A character with no avatar shows the initial on a plain band.
- The other screens (P13.11): on phones the scenarios and worlds keep their own `h1`, **Scenari** and **Mondi**, with
  the **Storie** switch under it, instead of the prototype's single **Storie** title, so each page is named by what it
  lists. The gallery's **Personaggio** filter stays a labelled select instead of a row of avatar chips, because the
  list of characters has no upper bound; the lightbox keeps the request, **Vai alla conversazione**, **Mantieni il
  seed** and **Rigenera** (only for an image of a chat) beside **Elimina**, and **Elimina** opens a confirmation bar
  whose **Annulla** takes the focus. **Modelli AI** keeps two steps, **Usa** and then **Applica ora**, because the
  reload waits for the running reply; the card of the profile in use shows the size and, for text, the context of the
  loaded model when the resources report that profile loaded, and leaves out the VRAM in use and the prompt format of
  the prototype's facts (no route gives the VRAM per model; the format is on the profile's row). **Aggiungi file
  locale** stays an open form instead of a row that opens a page. Settings sub-pages have a back link on phones and no
  breadcrumb title on wide screens, where the navigation already marks **Impostazioni**. The Creator's and the Memory
  Studio's tabs wrap onto more lines instead of scrolling sideways, as before, so every tab stays in view on a phone.
  The characters card's name link is named by the name alone, with "Apri il profilo" as its description.
- The last step (P13.12): the **Nuova conversazione** dialog takes the global fields and buttons and fills the screen
  on phones, as the prototype's sheet does, but keeps its labelled **Personaggio** select instead of the prototype's
  grid of avatars, keeps **Annulla** and Esc instead of a close button in a fixed header, and keeps its minimal
  character form and **Apri il Creatore completo**. Its body scrolls as one, with no fixed header and footer.
- The details (P13.9): the **Chat** tab shows the scenario, the language and the persona as read-only rows, because
  they are chosen when a chat starts, with a note that says so; the prototype's **Messaggi spontanei** row and its
  frequency are left out (no per-chat route). The phone hero draws no **Altre azioni** menu, because its items (pin,
  archive, delete) are already in the **Chat** tab; the bar's **Modifica il personaggio** takes its place. The chat's
  images open the original in a new tab, as in the conversation, instead of a lightbox. Memories show their kind and
  a lock, and the **Relazione** tab keeps the numeric values under a closed "Valori numerici (avanzato)", as in the
  Memory Studio. The details do not refresh while the chat is idle, because the backend publishes no `memory.updated`
  event; they read again when shown and after each reply. The docked column is `--ob-panel-w` wide (374 px at 1440 px)
  instead of the 320 px of P08.2. On the phone page the selected tab's name is a hidden `h2` between the page's `h1`
  and the cards' `h3` titles, so the heading levels do not skip.

## Alternatives
- `lucide-angular`: it puts icon JavaScript into the initial bundle. A static sprite adds no JavaScript;
  `lucide-static` is large, but only in `node_modules`, and only the icons in use reach the sprite.
- Keep the pixel icons: their 16 px grids cannot draw Lucide's outlined shapes, and the owner asked for the mockup's
  look.
- Take the prototype's token names without the prefix: `--green`, `--lavender` and `--pink` are CSS color words, so
  the style check would flag every use, and the old and new tokens could not coexist during the port.
- A drawer driven by the URL: every open and close would add a history entry and the Back button would close panels.
  The drawer is component state; only the phone page has a URL.
- Multi-select of messages, as WhatsApp has: no batch action exists, so it would draw controls without behavior.

## Consequences
- The e2e specs changed with the port: the h1 "Conversazioni" became "Chat", "Galleria" became "Immagini", the
  responsive spec checks the new widths and panel sizes, and locators are scoped to named lists because the list and
  the conversation share the screen from 900 px. New specs cover the details in their three forms
  (`details.spec.mjs`), the characters list (`characters.spec.mjs`) and the phone layout at 390 x 844 with touch
  (`phone.spec.mjs`: the bottom bar, the app bar and FAB, list, chat, details page and Back, and the long presses).
- The CSS budgets bind: the shared primitives are global styles, which count against the initial budget, and the
  conversation's header left the conversation's stylesheet, which is close to the 8 kB component limit.
- `@fontsource/pixelify-sans` left the dependencies and `lucide-static` 1.92.0 joined them; `THIRD_PARTY_NOTICES.md`,
  [Licensing](../licensing.md) and [Technology choices](../technology.md) changed with them.
- The old token names and `--ob-px` are gone from `tokens.scss`, and the style check refuses them.
- [Design system](../design-system.md) describes Obsidian Bloom 2 as delivered, and the requirements R-UI-01, R-UI-03,
  R-UI-04 and R-UI-06 to R-UI-08 are reworded to match (night mood and no pixel art, 10 to 16 px radii, Inter and a
  mono font, the status summary linking to Risorse AI, the docked details from 1440 px, the bottom navigation and the
  details page), with their rows in [Traceability](../traceability.md).
- The demo screenshots are taken again by `tests/e2e/screenshots/capture.mjs`, at 1440, 1024, 768 and 390 px, with
  phone shots added.
