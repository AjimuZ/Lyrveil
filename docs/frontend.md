# Frontend

Status: accepted (2026-11-01). Implementation: partial. P01.5a delivered the zoneless shell, the route table with placeholder screens, the tokens, the bundled fonts, the text catalog with `Translator`, the lint and build gates, and the `Dockerfile` and `nginx.conf` ([evidence](verification/2026-11-06-frontend-shell.md)). P01.5b added the generated API types, the HTTP providers with error mapping and the WebSocket client ([evidence](verification/2026-11-06-api-types-and-socket.md)). P02.6a delivered screen 1, the conversation list, with the minimal character form (`features/chats/`); it uses the HTTP layer. P02.6b delivered screen 2, the conversation (`features/conversation/`), which calls `EventsSocket.connect()` when it opens a chat; the shell does not show connection state yet. P03.2a delivered the Character Creator, screen 3 (`features/characters/`), on Signal Forms. P03.2b delivered the Character Profile, screen 4; the characters list is still a placeholder. Later phases delivered the Memory Studio (P04.9), the Gallery and the image dialog (P05), the Scenarios, **Modelli** and **Risorse AI** screens (P03.7, P06.6), the notification center (P07.5) and the P08 polish (responsive layouts, shortcuts and live regions, the windowed message list). Reconciled on 2026-11-09: every screen listed under [Screens](#screens) is delivered except the general settings (screen 8) and the characters list, which still show the placeholder, and each screen's "Not delivered" note below names what it still lacks. P13.5 delivered screen 8 as the settings hub; the characters list is still the placeholder. P13.6 delivered the new shell: the main navigation as a bottom bar, an icon rail or a labelled sidebar, the brand mark, the status block and the unread total on **Chat** (see [Shell](#shell)). P13.7 delivered the chats layout: the list beside the conversation from 900 px, a placeholder pane while no chat is open, and the redrawn list rows (see [Routes](#routes) and screen 1). P13.8 delivered the redrawn conversation: its header and phone app bar, the wallpaper, the bubbles, the phone selection bar and the composer (screen 2). P13.9 delivered the conversation's details, docked, as a drawer and as a phone page (screen 2). P13.10 delivered the characters list, **Personaggi** (see [Characters list](#characters-list)); since then only `/settings/data` shows the placeholder. P13.11 moved the other screens to the global primitives (screens 3 to 7 and 9 to 12). P13.12 removed the old token names and `--ob-px`, gave the **Nuova conversazione** dialog and the shortcut help the global fields and buttons, removed three unused text keys, and added the phone end-to-end spec `phone.spec.mjs` ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1312-aliases-phone-spec-docs-and-gates)). The end-to-end specs of P08 (`responsive`, `accessibility`, `performance`) and the unit spec `virtual-window.spec.ts` passed in the P08 exit ([evidence](verification/2026-11-10-p08-exit.md)); `responsive` and `accessibility` ran again in P13.7 and P13.8, and `performance` in P13.8 ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md)).

Angular 22 with standalone components, signals, zoneless change detection, SCSS and client-side rendering. The style is [Obsidian Bloom 2](design-system.md). See
[ADR 0015](decisions/0015-angular-22-zoneless-signal-forms.md).

## Structure

File names follow the Angular v20+ style without role suffixes. Interfaces keep `.model.ts`.

```text
frontend/
  angular.json  package.json  package-lock.json  tsconfig*.json  eslint.config.mjs  Dockerfile  nginx.conf
  tools/build-icons.mjs       Builds src/assets/icons/sprite.svg and shared/ui/icon-names.ts from lucide-static; `check` fails on drift
  tools/build-strict.mjs      Production build that fails on a warning or a network reference
  tools/check-styles.mjs      Fails on a color literal outside styles/tokens.scss, an undeclared or retired --ob- token, or a color literal in an SVG fill, stroke or stop-color attribute
  tools/api-types.mjs         Generates the API types and fails when the committed ones are out of date
  tools/eslint/               T-SEC-09 restrictions, their fixtures and test
  src/
    assets/icons/             The built Lucide sprite.svg (design-system.md, Icons)
    assets/images/            wallpaper-wide.webp, the chat wallpaper (licensing.md, Graphic assets)
    i18n/it.json, en.json     Interface text, Italian and English
    styles/                   tokens.scss, reset.scss, typography.scss, global.scss; components/ holds the global ob-* classes (P13.4)
    app/
      app.ts  app.routes.ts  app.config.ts
      core/
        api/                  generated/ (types), api-client.ts, providers.ts (provideApi), api-error.ts
        realtime/             events-socket.ts: WebSocket, reconnect, replay
        audio/                wav-encoder.ts (the one format that is sent), voice-player.ts (the one player),
                              voice-recorder.ts (the one microphone), sound-effects.ts and sound-recipes.ts (the short
                              sounds), see Sound
        i18n/                 translator.ts, translate-pipe.ts
        jobs/                 job-follower.ts: one job of the queue, followed to its end by the screen that waits for it
        text/                 fold.ts: text without case and accents, for the searches and to compare names
        session/              first-start notice, display name
        shell/                Breakpoints (viewport.ts), focus, announcer, shortcuts, runtime-status.ts, and the shell's parts:
                              main-nav.ts (lyr-main-nav), brand-mark.ts (the butterfly), status-block.ts (Stato delle
                              risorse), app-menu.ts (the phone menu of the chat list), rail-tip.ts (rail tooltips),
                              download-status.ts (the line of an open model download); phone.ts tells an iPhone from an
                              Android phone
      shared/
        ui/                   ob-* components, ob-icon, popover.ts and long-press.ts (see design-system.md, Primitives)
        pipes/                relative-time.ts, day-label.ts
      features/
        chats/                chats-layout.ts (the list beside the chat), the list, the placeholder pane, search, the
                              filter by world, character-picker.ts (the characters of a group), the list store,
                              unread-total.ts (the navigation's unread total),
                              arrival-cue.ts (the sound of a message in another chat, ADR 0121)
        conversation/         Messages, composer, variants, chat-photos.ts (the photos full screen), proposal-card.ts
                              (the photo that the character offers, ADR 0117), chat-cues.ts (the sounds of the open
                              chat, ADR 0121), speak-menu.ts (Fai parlare in a group, ADR 0120); details/ holds the
                              details (P13.9)
        characters/           Characters list (characters-screen.ts, P13.10), Creator, profile, versions, avatar tools,
                              the import of a character file or picture (character-import.ts, ADR 0073), the look
                              read in a picture (look-from-picture.ts, look-reading.ts, look-face.ts, ADR 0116),
                              the start from a card of another application (ai-card-*.ts, ADR 0119)
        memory-studio/        Memories, events, relationship, summaries, diagnostics
        gallery/              Gallery, photo-viewer.ts (the photo viewer of the gallery and of a chat, P25.14)
        scenarios/
        settings/             The settings hub (settings-screen.ts) and AppSettingsStore; models/, resources/ and personas/ hold the other settings screens
```

## Routes

All feature routes load lazily.

| Path | Screen |
| --- | --- |
| `/` | Redirects to `/chats` |
| `/chats` | 1. Conversation list, in the chats layout; from 900 px beside an empty pane |
| `/chats/:conversationId` | 2. Conversation, beside the list from 900 px |
| `/chats/:conversationId/details` | 2. Conversation with its details: the page under 640 px, the drawer or the docked column wider (P13.9) |
| `/characters` | Characters list, **Personaggi** (P13.10) |
| `/characters/new` | 3. Character Creator |
| `/characters/:id` | 4. Character Profile |
| `/characters/:id/edit` | 3. Character Creator |
| `/characters/:id/memory` | 5. Character Memory Studio. Query `conversation` filters by chat, `tab` picks the first tab (P13.9), `memory` shows one memory alone (P25.15) |
| `/gallery` | 6. Image gallery. Query `character` filters by character (P13.9), `image` opens that image (P25.14) |
| `/scenarios` | 7. Scenario management |
| `/settings` | 8. General settings: the settings hub (P13.5) |
| `/settings/models` | 9. Model settings |
| `/settings/resources` | 10. AI resource monitoring |
| `/settings/data` | 13. Data and backups (P22.7) |
| `/characters/:id/lore` | 11. the character's own lore book (P12.5a) |
| `/worlds`, `/worlds/:id` | 11. Worlds and lore (P12.5a: list and editor) |
| `/settings/personas` | 12. Personas (P11.4) |
| `/settings/phone` | 8. **Microfono dal telefono**: HTTPS on the home network (P24.1) |

`/chats` loads `lyr-chats-layout` (P13.7), whose child routes are the placeholder pane (`''`, `lyr-chat-placeholder`:
the wallpaper and a hint, no button) and the conversation (`:conversationId`). Since P13.9 the conversation's own child
routes, `''` and `details`, are componentless, so moving between `/chats/:id` and `/chats/:id/details` keeps the same
conversation screen, its messages and its scroll position; `details` carries the screen title "Dettagli della
conversazione".
From 900 px (`LIST_QUERY`) the list stays beside the child, and stays alive while chats open and close; under 900 px
the list and the conversation are separate screens. No chat opens by itself: the placeholder waits for a choice,
because opening a chat marks its replies read. While a chat is open the list's heading is an `h2`, so the screen keeps
one `h1`, the conversation's. The paths of P02.6 keep working.

Technical screens are reached from `/settings`: since P13.5 the hub links to `/settings/models`, `/settings/resources`,
`/settings/personas` and `/settings/data`, which keep their paths, and since P24.1 to `/settings/phone`. Since P13.6 the main navigation no longer links to
**Modelli**, **Risorse AI** and **Le tue persone**; the status block also links to **Risorse AI**. Any other path
redirects to `/chats`.

Every route in the table loads its screen. Until P22.7 a route whose screen was not built loaded a placeholder; the last
one was `/settings/data`, and the placeholder is removed.

## State

| Rule | Detail |
| --- | --- |
| Signals first | Stores expose read-only signals and intent methods. Templates read signals directly. |
| Server state | `httpResource` for simple reads. Feature stores for conversation lists and message pages, which also merge events. |
| Events | `events-socket.ts` is the only WebSocket owner. Stores subscribe by event type. |
| RxJS | Only at the HTTP and WebSocket boundaries. |
| Effects | Only for DOM work and external sync, not for derived state. Derived state uses `computed` or `linkedSignal`. |
| Forms | Signal Forms for the Creator, scenarios, settings and memory editing. |
| Persistence | `localStorage` only for convenience: whether the docked details are collapsed, last settings tab, unsent composer text per conversation (forgotten when the conversation is deleted; an unsent recording is never written there), the size of the messages, the switch and the volume of the sound effects, and the Creator draft. `sessionStorage` for the world that filters the chat list, which ends with the browser tab. All reads and writes tolerate failure. |

The server is the source of truth. A store applies events optimistically and reloads through REST after `resync.required`.

### API types

`@hey-api/openapi-ts` 0.99.0 generates `src/app/core/api/generated/` from `backend/openapi.json`, with the `@hey-api/typescript` plugin only: the types of the schemas and of each operation's request and responses. The HTTP calls are not generated. `ApiClient` wraps Angular's `HttpClient` under `/api/v1` and the caller names the response type from the generated ones. `provideApi()` in `app.config.ts` registers `HttpClient` with an interceptor that rethrows every failure as an `ApiError`. It runs on `XMLHttpRequest`, because `fetch` cannot tell how much of an upload has left; `ApiClient.upload` sends a form and tells it.

- `npm run api:generate` rewrites the generated folder from the committed document. Run it after the backend changes the document ([Backend](backend.md#database-and-health)), and commit the result.
- `npm run lint` ends with `tools/api-types.mjs check`, which generates into a temporary folder and fails when any file differs from the committed one. The document is read from the repository, not from a running backend, so the check needs no Docker.
- ESLint does not lint the generated folder.

### API errors

`toApiError` maps what a request throws to an `ApiError` with `code`, `status`, the server's `detail`, `fieldErrors` and
`textKey`, the catalog key of the Italian message (`translator.t(error.textKey)`). The body's `code` wins when it is one
of the REST codes of [APIs](api.md#errors). Without one, the status decides: 404, 409, 413, 415 and 422 map to their
code; no response and the proxy's 502, 503 and 504 map to `NETWORK`, "Lyrveil non risponde. Controlla che sia avviato e
riprova."; any other 5xx is `INTERNAL`, and the rest is `UNKNOWN`. The server's `detail` is kept for the screen to show,
such as the download command of `MODEL_PROFILE_UNAVAILABLE`. For `REAL_PERSON_REFUSED` and the three codes of a picture
that is read for a look (`LOOK_PICTURE_REFUSED`, `LOOK_MODEL_MISSING`, `LOOK_UNAVAILABLE`) it is dropped, since the
catalog says the same in the language of the interface. The error's `message` never holds server text.

The error interceptor of `provideApi` also reports every failure's code to `LanPairing` (`core/lan/lan-pairing.ts`, [ADR 0053](decisions/0053-lan-access-with-a-pairing-key.md)). A `FORBIDDEN_ORIGIN` on a name other than `localhost`, `127.0.0.1` or `[::1]` means a device on the home network that is not paired, and the root component then shows only `lyr-lan-pairing-screen` in place of the shell: **Abbina questo dispositivo**, one field for the pairing link or the 64-character key alone, and **Abbina**. The screen sends `GET /api/v1/lan/pair/<key>` to its own origin, so the cookie lands in the browser or Home Screen app that asked, then reloads at `/`; a wrong link stays in the field with the reason under it. The key is never stored.

### Realtime handling

`EventsSocket` implements the protocol of [APIs](api.md#event-websocket). A store calls `on('message.created')` for an event type and subscribes to `resync$` to reload through REST. `state` is a signal for the connection notice.

1. Connect to `/ws`, then send `hello` with `last_event_id` and `boot_id`. The `boot_id` comes from the server's `connected` frame.
2. Reconnect with backoff of 1, 2, 5 and 10 seconds. The delay restarts at 1 second once a connection has served a frame.
3. While disconnected, the shell shows "Lyrveil non risponde. Sto riprovando…". Sending stays available only after a REST check succeeds.
4. `message.delta` writes to one signal per streaming message, batched per animation frame, so long replies do not render per token.
5. `message.restarted` clears the streamed text of that message and keeps the typing indicator, so a corrected reply never shows the discarded words.

### Sending

1. Generate `client_message_id` and show the message at once as pending.
2. `POST` it. Retrying with the same identifier is safe.
3. On `202`, replace it with the server's message and show the reply placeholder. A message that joins a waiting reply
   ([ADR 0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)) gets the same reply back with a higher `seq`, so
   the one placeholder moves under it. A page read before that never puts it back.
4. A failure keeps the text with a retry action. Nothing typed is ever lost.

A recording goes the same way through `VoiceOutbox` (`voice-outbox.ts`), which belongs to the whole app and not to a
screen, so leaving the chat neither stops nor loses it. Recordings leave one at a time, in their order, and the bubble
says how much has left. An upload that says nothing for a minute has failed. A failed one stays in its chat with **Riprova
invio**, which uses the same `client_message_id`, and **Scarta**, and does not hold up the others. Recordings are only in
the memory of the page: while there is one that has not arrived, the browser asks before it closes the page.

### Sound

Voice messages ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) use `core/audio/`.

- **The format.** `wav-encoder.ts` turns what the browser can decode into the WAV of [API](api.md#voice-messages): an
  offline audio context decodes and resamples it, the channels become one, and a sample beyond full scale is cut to it. A
  recording longer than 3 minutes is cut there. A chosen file longer than that is refused, because its end would be
  missing without a word. The waveform is computed as the server does, so a note does not change its look once it is sent.
- **The player.** `VoicePlayer` holds one audio element for the whole app, so two notes are never heard together and a
  note goes on when the virtual list takes its row out of the page. It fetches nothing and starts nothing before a tap;
  `prepare` is the tap of a sound that is still being made (**Ascolta**), because an iPhone wants one.
  It keeps the speed (1, 1.5 or 2) in the browser, and it frees the memory of a recording that has not been sent. A
  sound with `ownSpeed`, the sentence of a voice in the profile, plays as it was made, whatever that speed is.
- **The recorder** ([ADR 0113](decisions/0113-recording-a-voice-message-in-the-browser.md)). `VoiceRecorder.record()`
  asks for the microphone and settles once, with the sound, the reason why there is none, or `cancelled`. The microphone,
  the audio context of the meter and the lock of the screen are given back as soon as the recording ends, and a
  microphone that the browser grants after `cancel()` goes back at once. A hidden page, a call, a device that goes away
  and the limit of 3 minutes end the recording and keep what was said. `SECURE_PAGE` (`core/lan/secure-page.ts`) says
  whether the page can have a microphone at all. In tests `FakeMicrophone` stands for the devices.
- **The effects** ([ADR 0121](decisions/0121-sound-effects.md)). `SoundEffects.play(name)` plays one of the five recipes
  of `sound-recipes.ts` ([Sound](design-system.md#sound)), or nothing. It plays nothing while the user keeps the effects
  off, while a note plays or the microphone is asked for or open (the player and the recorder say so with
  `quietWhile`), before the first touch of the page, and when the browser needs more than half a second to start. After
  a reply or a photo the next one is not heard for 2 seconds. A hidden page plays only `arrived`. For 5 seconds after the
  page is shown again no news is heard, and no failure before the user sends something; a page that is hidden again
  before that hears what arrives. Two sounds never overlap: the second one waits for the first. `play` returns whether
  the sound is heard, so a caller that has one sound for a round of replies can try with the next. Who calls it follows
  what the page shows and never a raw event, because an event can come twice, or late.
  The audio context is made at the first touch, since no browser starts it earlier, and sleeps 3 seconds after the last
  sound, so an open page keeps no audio device busy. An iPhone plays the effects as `ambient`: they obey its silent
  switch, which a note does not. The switch and the volume stay in the browser, and other tabs follow them. In tests
  `FakeAudioContext` writes down the notes, and `sounds.spec.mjs` puts one like it in the browser: no test hears a
  sound.

## Shell

Delivered in P13.6 (`app.*`, `core/shell/`), following [ADR 0057](decisions/0057-obsidian-bloom-2.md) (Breakpoints,
Navigation). The shell is as tall as the visible viewport and every screen scrolls inside it.

- **Breakpoints** (`core/shell/viewport.ts`): `NARROW_QUERY` under 640 px, `RAIL_QUERY` from 640 px, `LIST_QUERY` from
  900 px (the list beside the conversation, P13.7), `SIDEBAR_QUERY` from 1280 px, `DOCK_QUERY` from 1440 px (the docked
  details, P13.9). `isChatListUrl` and `isStoriesUrl` tell the chat list and the stories (scenarios and worlds) apart;
  `isDetailsUrl` tells the details page of a chat (P13.9).
- **Layout.** Under 640 px: the screen with the navigation as a bottom bar of five items, each at least 44 px; the chat
  list (`/chats`) adds an app bar with the butterfly, "Lyrveil", the bell and **Altre azioni**; the other screens bring
  their own header; a conversation hides both bars. From 640 to 1279 px: a 72 px icon rail with the butterfly, the
  bell, six icons and the status cluster. From 1280 px: a 190 px sidebar with the brand row (butterfly, "Lyrveil",
  bell), the labelled links and the full status block. The left column scrolls on short windows (the rail at 200 %
  zoom), so every destination stays reachable. Safe-area insets pad the app bar, the bottom bar and the sides
  (`viewport-fit=cover` in `index.html`, which also has the theme color and the SVG favicon).
- **Loaded when needed** (`@defer` in `app.html`): the pairing screen, the first time a call is refused, and the shortcut
  help with `ob-dialog`, the first time it is opened. The line of a model download and its store, which show nothing
  most of the time, load right after the shell is drawn. The store of the chat list comes with the screens that show it,
  or with the first Alt+Up or Alt+Down (`ShortcutService` imports it then). The initial bundle has to stay under the
  500 kB of `angular.json`, and the strict build fails above them, so a part of the shell that few visits use belongs
  here. For the same reason `app.config.ts` loads the [sound effects](#sound) beside the first screen, and nothing waits
  for them.
- **Main navigation** (`lyr-main-nav`): one `<nav>` "Navigazione principale" whose links are not in list items. Phones:
  **Chat**, **Personaggi**, **Storie**, **Immagini**, **Impostazioni**; from 640 px: **Chat**, **Personaggi**,
  **Scenari**, **Mondi**, **Immagini**, **Impostazioni**. **Storie** opens the scenarios and stays current on the
  scenarios and the worlds; each link is current on its own path and below it (`aria-current="page"` and the active
  pill), so **Impostazioni** stays current on Modelli AI, Risorse AI and Le tue persone. In the rail the labels become
  tooltips on hover and keyboard focus and stay the links' names. `RailTip` (`rail-tip.ts`) places the rail's tooltips
  and follows WCAG 1.4.13: Escape hides the tooltip on screen until the pointer and the focus have left its control,
  and the pointer can move onto a tooltip without losing it. A shown tooltip is placed again when the column scrolls
  (P13.7). **Chat** shows the unread total as a badge (digits hidden from assistive technology, "99+" above 99); the
  count in words ("3 messaggi non letti") is the link's description, so its name stays **Chat**. **Personaggi** opens
  `/characters`, the characters list since P13.10.
- **Unread total** (`features/chats/unread-total.ts`, root): the sum of `unread_count` over `GET /conversations` (the
  active chats). The navigation starts it; it reads again 300 ms after a burst of message or image events or a resync,
  and after a view reports a change (the conversation marking a chat read, a chat started, the list archiving a chat or
  bringing one back, a chat or a character deleted). A failed read keeps the last total. `lastRead` has the chats of the
  last read and the time when it was asked for.
- **A message in another chat** (P34, T-SND-03, [ADR 0121](decisions/0121-sound-effects.md)) (`arrival-cue.ts`, root).
  `ArrivalCue` starts with the [sound effects](#sound) and plays `arrived` when the unread replies of a chat grow. The
  chat on screen has its own sounds. With the page hidden every chat is heard on a computer and none on a phone.
  - The first counts are no news. A chat that is in the counts for the first time is news only when its last message is
    later than the counts before: a chat that comes back from the archive with the replies it had, or whose character
    does, is silent. So is one that has only the opening message of its scenario, whose `last_message_at` is the
    `created_at` of the chat. The clocks of the server and of the device are compared for this and for nothing else, and
    a chat started on this device is counted at once, before anything can come in it.
  - A chat whose unread replies have been heard is heard again only when none came for 30 seconds, so a round of a group
    is one sound. A reply whose sound was dropped leaves the next one to be heard.
  - Of several tabs or windows of one browser one is heard: they compete for a Web Lock, which the one that plays keeps
    for 2 seconds. A page that nobody has touched cannot play, so it does not compete. The lock exists only where the
    page is secure (`localhost` and HTTPS); elsewhere each page plays its own.
- **Brand mark** (`lyr-brand-mark`): the butterfly as inline SVG, its gradient stops and rim from the `--ob-brand-*`
  tokens through its stylesheet; decorative, beside the word "Lyrveil" or its visually hidden copy in the rail.
- **Status block** (`lyr-status-block`): the section "Stato delle risorse". From 1280 px: the pill **Tutto in locale**
  with an information button (a popover that says texts and images are generated on the computer that runs Lyrveil and
  nothing goes to outside services, with **Apri Risorse AI**), then one link to **Risorse AI** with **Testo** and
  **Immagini** and the runtime state of each in words (`runtime-status.ts`) beside its dot, and **Scheda video** with
  the memory bar and "5,2 di 12 GB". From 640 to 1279 px: a cluster of the two dots and the information mark in one
  link, with the same facts in a tooltip. The full link is named by its own words after a hidden "Risorse AI: tutto in
  locale." (WCAG 2.5.3); the rail cluster, which shows no words, carries the summary as its `aria-label` ("Risorse AI:
  tutto in locale. Testo: pronto; immagini: in pausa; scheda video: 5,2 di 12 GB."). The active text model's and the
  card's names are only `title` tooltips. The block holds `ResourcesStore` only while the viewport is at least 640 px
  wide. It reuses no region or meter name of the Risorse AI screen.
- **Model download** (`lyr-download-status`, P27.4): nothing while no download is open. Otherwise a link to **Modelli
  AI** from every screen, with **Scarico i modelli**, **Download in pausa**, **Download interrotto**, **Download non
  riuscito** or **Annullo il download…**, the percent and a thin bar, in a region named **Avanzamento del download**, since
  the shell places it between the landmarks. In the sidebar it is a row above the status block;
  in the rail the percent stands under an icon and the words are in a tooltip and in the link's name; on phones it is a
  line above the bottom navigation, hidden with it in a conversation, and `--ob-navline-h` lifts the floating buttons and
  the toasts over it. It keeps `ModelDownloadsStore` following the events, and it is the one place that announces, once,
  that the download stopped or ended.
- **App menu** (`lyr-app-menu`, phones, chat list): **Altre azioni** opens a menu with **Nuovo personaggio** (the
  Creator), **Importa un personaggio** (the file picker; a `.lyrveil-character.json` file or a `.lyrveil.png`
  character picture goes through `features/characters/character-import.ts` to `POST /characters/import`, the new
  character opens in the Creator, as a card of another application does, and a refusal shows the server's reason under
  the app bar) and **Impostazioni**.
  The menu is a native popover with the WAI-ARIA menu keys; the import code loads on first use.
- **Bell:** one `lyr-notification-center`, in the sidebar's brand row, the rail, or the phone app bar of the chat list.
  On the other phone screens the bell is not shown, but its toasts still are. In the rail (640 to 1279 px) its list
  opens to the right of the rail, level with the bell, so it never covers the rail's icons (P13.7).
- Delivered in P13.7: the chat list beside the conversation and the phone FAB (see screen 1). Delivered in P13.8: the
  conversation's phone app bar (see screen 2). Delivered in P13.9: the details docked, as a drawer and as a page (see
  screen 2). After a route change the focus goes to the first `main h1` that is not inside a `[hidden]` or `[inert]`
  part (`focusMainHeading`), so the details page's `h1` takes it and not the hidden chat's.
- **Tests:** `viewport.spec.ts`, `main-nav.spec.ts`, `rail-tip.spec.ts`, `status-block.spec.ts`,
  `download-status.spec.ts`, `unread-total.spec.ts`, `arrival-cue.spec.ts` (T-SND-03) and `character-import.spec.ts`
  (unit); `responsive.spec.mjs` (the bar, rail and sidebar widths and link counts at eight sizes, and the rail
  tooltips' Escape and hover at 1024 px), `resources.spec.mjs` (the status block and the way through
  **Impostazioni**), `notifications.spec.mjs`, `personas.spec.mjs`, `accessibility.spec.mjs` and `smoke.spec.mjs`
  (e2e).

### Installed web app

Delivered in P14.4. Added to a phone's Home Screen, Lyrveil opens as a standalone app, without the browser's bar.

- `src/manifest.webmanifest`: name, `start_url` and `scope` `/`, `display: standalone`, the `--ob-bg` background and
  theme, and the icons `app-icons/icon-192.png` and `icon-512.png` (the latter also `maskable`). nginx serves it with
  `application/manifest+json`, because the image's `mime.types` has no entry for it and `nosniff` would let a browser
  refuse it. The CSP already allows it (`manifest-src 'self'`).
- `index.html` links the manifest and `app-icons/apple-touch-icon.png` (180 px; iOS reads no SVG icon), and sets the
  Apple web app tags with the status bar `black-translucent`: the app draws under the status bar, and the phone layout
  pads its app bars with `--ob-safe-top`. The viewport adds `interactive-widget=resizes-content`, so Android Chrome
  shrinks the page for the keyboard as iOS does through `visualViewport`.
- The icons are drawn from `favicon.svg` by `node tools/build-app-icons.mjs`, with the Chromium of `tests/e2e`, and
  committed; run it again only when the favicon changes. The butterfly fills 62 % of the square, inside the maskable
  safe zone.
- A Home Screen app keeps its own cookies, so a new icon is paired once on **Abbina questo dispositivo** (ADR 0053). An
  icon added before the manifest existed keeps the browser's controls until it is removed and added again.

## Screens

Every screen has loading, empty and error states. Every control has real behavior.

### Notification bell (shell)

Delivered in P07.5 (`features/notifications/`). The shell shows one bell (see [Shell](#shell) for where). Since P13.6
its list opens as a native popover placed beside the bell, which Esc and a press outside close. `NotificationsStore` loads `GET /notifications` when the shell opens, follows `notification.created` through `EventsSocket` and reloads after `resync.required`. The bell shows the unread badge (the server's `unread_count`); its accessible name is **Notifiche**, plus the count when there is one. It opens a list of the newest 50 notices, each with its title, text, time and **Segna come letta**, and **Segna tutte come lette**. A notice that belongs to a chat opens it and counts as read. A new notice shows a toast for 6 seconds in a polite live region. The Browser Notification API is not used. The unread count on the rows of the conversation list (screen 1, P07.6) is a separate count of unread replies.

### 1. Conversation list

Avatar, name, last message (one line), time, unread count, typing indicator, and a pending-image or queue hint. Search covers names, titles and messages. Pinned chats come first, then activity. A context menu offers pin, archive, delete. **+** opens
a picker: choose a character, an optional scenario and a language. The list has a separate tab for archived conversations.

Delivered in P02.6a (`features/chats/chat-list-screen.ts`): search (debounced 250 ms, over `GET /conversations?q=`), the **Attive** and **Archiviate** tabs, a per-row menu with pin, archive or unarchive, and delete, and a **Ripristina** notice after a delete (replaced by a confirmation and a permanent delete, see **Deleting a chat** below). **Nuova conversazione** opens `new-chat-dialog.ts`: a character, a conversation language (or the character's) and **Inizia conversazione**, plus **Nuovo personaggio**, a minimal form (name, optional last name, age 18 to 120, **Come parla di sé**, language, and since P26.3 **Stile delle immagini**) that the Creator replaces in P03. A row links to `/chats/:conversationId`, the conversation screen of P02.6b. Not shown because nothing backs them yet: last-message preview, unread count (P07), typing and queue hints, avatar images (P03). The scenario choice joined the picker in P03.7a (see screen 7). Previews and the avatar take their place when those exist. (Update, P07.6: the preview, unread count and activity hints are delivered, see below.) The row's model types in `chats.model.ts` are written by hand until `backend/openapi.json` includes the conversation and character routes.

Delivered in P07.6 (T-MSG-10, `chat-list-screen.*`, `chats-store.ts`): each row shows the unread count as a badge
(accessible name such as **3 messaggi non letti**), a one-line preview of the newest finished message (the user's own
prefixed with **Tu:**, an image without a caption named **Immagine**, a message with a sound named **Messaggio vocale**,
followed by its text once it is there) and, while the character has a reply in progress,
**Sta scrivendo…**, **Sta registrando un vocale…** (P24.9, when the reply is a voice message), **Sta disegnando…** or
**In coda** in its place. `ChatsStore.follow` (called by the screen, undone on
destroy) keeps the rows live: `message.*`, `typing.*`, `image.completed` and `conversation.updated` events and a resync
reload the list once after 300 ms. The queue hint is the server's `activity`, so it does not say whether a reply waits behind an image (the
conversation screen does).

Redrawn in P13.7 ([ADR 0057](decisions/0057-obsidian-bloom-2.md); `chats-layout.*`, `chat-list-screen.*`,
`chat-placeholder.*`):

- **Layout.** From 900 px the list is a column of `--ob-list-w` (325 px, 320 px under 1280 px) beside the conversation
  or the placeholder pane, with a two-tone divider; under 900 px it is the whole screen. The open chat's row has
  `aria-current="page"` and the violet selection with its ring.
- **Header.** The heading **Chat** (`h1`, or `h2` while a chat is open beside it) and a **+** named **Nuova
  conversazione**. On phones the heading is visually hidden (the app bar shows the brand) and a floating button with
  the same name replaces the **+**, so exactly one of them is shown; it steps aside while a row menu is open.
- **Search and tabs.** The field has a visually hidden label **Cerca nelle conversazioni** and the placeholder "Cerca
  nelle conversazioni…"; the **Attive** and **Archiviate** chips (`aria-pressed`) follow. From 640 px both stay on top
  while the rows scroll.
- **Filter by world** (P31.3, [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)). A native select, label
  **Mondo**, stands beside the chips, or in a row under them where its text does not fit. It offers **Tutti i mondi**
  and the active worlds, and is not there for a user without worlds. The list then holds only the chats whose replies
  read that world (`GET /conversations?world_id=`), in the tab and with the search in force. While it filters it has the
  colours of a pressed chip, and an empty list names the world and offers **Togli il filtro**. The choice is kept in
  `sessionStorage` (`world-filter-storage.ts`): a reload keeps it and a new browser tab does not, because a filter found
  again days later would look like lost chats. `ChatsStore` reads the worlds again after `lore.updated` and after a
  resync, so a world archived or deleted anywhere stops filtering. A new chat has the chosen world already pressed in
  the picker, and a chat that does not read it removes the filter when it starts, from the picker or from a character,
  so the new row is visible. The unread total of the
  navigation never follows it.
- **First start** (`lyr-first-start-card`, P27.4, [ADR 0107](decisions/0107-download-models-from-the-app.md)). While the
  chosen text model or the chosen image model is not there, a card above the rows says **Per iniziare servono due
  modelli**, or **Serve ancora un modello**, with what each is for and what is left to fetch. **Scarica** opens the
  license dialog of **Modelli AI** for all of them, and they are downloaded one after the other. While a download is
  open the button gives way to how far it is and to **Apri Modelli AI**. The card goes when both are there. The other
  models are never in it.
- **Rows** (`ul` "Conversazioni"): the primary avatar (`ob-avatar`, 60 px, 52 px on phones), the title, the
  character's name when it differs, a pin icon for a pinned chat with the hidden word **Fissata**, the time (lavender
  while replies are unread), the preview or the lavender activity hint, and the unread badge.
  A group (P23.10) has the pictures of two characters, its names beside a title that does not say them, and the name
  of who wrote the last message or is doing something: **Dario: Arrivo!**, **Dario sta scrivendo…**. Since P33.6 the
  picture of a larger group says how many characters it does not show (**+4**), and a message keeps the name of a
  character that has left (`memberOf`). The names give way before the title.
- **Row menu.** **Azioni per ‹titolo›** sits at the row's end, revealed by opacity on hover and keyboard focus but
  never removed from the tab order. It opens a native popover inside the row's `li` with **Fissa in alto** or
  **Rimuovi dalla cima**, **Archivia** or **Ripristina dall'archivio**, and **Elimina**; Up, Down, Home and End move
  between them and Esc or a press outside closes it. A long press on the row (`ObLongPress`), a right click or the
  context-menu key opens the same menu; after a long press it opens once the finger is lifted. **Elimina** opens the
  confirmation of **Deleting a chat**; deleting the open chat returns the pane to the placeholder.
- **Live rows.** The list stays alive beside the conversation, so it follows events while a chat is open, and the
  conversation reports its read mark (`ChatsStore.changed()`), which clears the row's badge.
- **Deleting a chat** (`features/chats/delete-chat-dialog.*`, `lyr-delete-chat-dialog`). The list's row menu, the
  conversation header's **Elimina la chat** and the details' **Elimina la chat** open the same modal `ob-dialog`
  (440 px wide through `--dialog-w`): **Eliminare la chat «‹titolo›»?**, "La chat verrà eliminata per sempre e non
  potrai recuperarla.", the checkbox **Elimina anche le foto di questa chat dalla galleria**, checked each time it
  opens, **Annulla** and **Elimina** (`ob-btn--danger`). It is the only step. **Elimina** sends
  `DELETE /conversations/{id}?delete_images=true|false` with the checkbox's value ([API](api.md#conversations));
  `ChatsStore.remove` then drops the row at once, forgets the chat's unsent text (`clearDraft`), asks the navigation's
  unread total to read again and reloads the list. The dialog closes, the shell's live region says **Conversazione
  «‹titolo›» eliminata.**, and a host showing that chat goes to `/chats` (the details page replaces its history
  entry). A refusal, such as the 409 while a reply or a picture of the chat is being made, keeps the dialog open with
  the server's reason under the checkbox. The delete is permanent: no notice offers to restore the chat and no screen
  lists deleted chats.
- **Placeholder** (`lyr-chat-placeholder`): the wallpaper (`assets/images/wallpaper-wide.webp`), dimmed with the
  `--ob-wallpaper-dim` token, and a card that says no chat is open and how to start one. It has no button.
- **Back link.** From 900 px the conversation's header has no **Torna alle conversazioni** (the list is beside it);
  the note of a chat that cannot be opened still offers it as a link.
- Not drawn, because nothing backs them: the prototype's tooltip on **+** and a separate style for **Tu:**.
- **Tests:** `chats-layout.spec.ts` (the heading level and the open row follow the address; the list survives a chat
  opening; a row's delete asks once and closes the open chat; the world select and its empty state),
  `chats-store.spec.ts` (the delete with and without the pictures, the dropped row and draft, a refusal; the filter by
  world), `first-start-card.spec.ts`, `delete-chat-dialog.spec.ts`, `long-press.spec.ts` and `app.routes.spec.ts`
  (unit); `chat-list.spec.mjs` (T-MSG-11 with the delete's confirmation, T-MSG-24), `read-state.spec.mjs`,
  `avatar.spec.mjs`, `responsive.spec.mjs` and `accessibility.spec.mjs` (e2e).

### 2. Conversation

- Header: avatar, name, status (typing, queued, drawing), search, details toggle, menu.
- Messages: virtual scrolling (our own window, [ADR 0043](decisions/0043-windowed-message-list-without-cdk-virtual-scroll.md)), upward paging, day separators in Italian such as `sabato 1 novembre`, and timestamps. User messages show a simulated read state: one check `sent`, two checks `read`.
- Bubble actions, on hover or long press: edit, regenerate (latest reply), alternatives `< 2/3 >` (latest reply), "Perché questa risposta", "Ricorda questo", delete, copy.
- Images: thumbnail in the bubble. A lightbox shows the original full screen, with metadata in a collapsible section and regenerate. Arrow keys move between images.
- Placeholders: typing indicator, queued state, image progress with phase text, and **Ferma** on each.
- Composer: multi-line text, Enter sends, Shift+Enter adds a line, photo button. After a send, a closed edit or a
  closed find bar the caret returns to the composer; on a touch screen it leaves the composer instead, so the
  on-screen keyboard closes (P14.4). The chat stays at its newest message when the scroller's height changes (keyboard,
  rotation) and when a photo finishes loading. Since [ADR 0054](decisions/0054-photos-asked-for-in-words.md) the button writes **Mi mandi una foto?** into an empty composer, and photos are asked for in words; there is no image form. Character counter near the 8000 limit.
- Search: a bar with next and previous match over the whole chat, using `GET /conversations/{id}/search`.
- Editing an older message warns: "I ricordi collegati verranno rivalutati."
- Details (the former context panel): profile summary, relationship in words, recent events, images, scenario, proactive settings and a link to the Memory Studio. Diagnostic mode adds a link per reply, and only when it is on.

Delivered in P02.6b (`features/conversation/`): the route `/chats/:conversationId` loads `conversation-screen.ts`, which
provides its own `ConversationStore` and opens the chat named by the route.

- **Delivered:** the header with the avatar initial, the name and the status (**Sta scrivendo…** or **In coda**);
  messages under day separators and with a `HH:mm` time; one check for a sent message (two since P07.6); the typing
  indicator and the queue note in a reply bubble that has no text yet (the `read` state came in P07.6, below); bubble
  actions **Copia**, **Modifica**, **Elimina** (with an inline confirmation), and on the latest reply **Rigenera** and
  `‹ 2/3 ›` alternatives, shown on hover and keyboard focus and, until P13.8, always shown where there is no hover; the
  composer with Enter to send, Shift+Enter for a line break, a counter from 7000 characters and a refusal over 8000;
  **Mostra messaggi precedenti**, which also loads when the list is scrolled to the top; a failed send that stays with
  **Riprova invio** and **Scarta**.
- **Streaming and recovery:** `message.delta` pieces are batched per animation frame into one signal for all streaming
  replies. The store applies a piece by its `offset` (`applyDelta`): the next piece appends, a repeat changes nothing,
  and a piece that starts beyond the known text waits. That is the page reload during streaming: REST returns the text
  flushed every 2 seconds, the live pieces start beyond it, and the store asks REST for the newest page every 2 seconds
  until the stored text reaches them. The same reload runs while the socket is not open and a reply is still produced,
  and after `resync.required`. `message.completed` replaces the message with its final text. The send, edit, delete,
  regenerate and activate answers are applied from the response, because the REST routes publish no events yet.
- **Images (P05.5b, changed by [ADR 0054](decisions/0054-photos-asked-for-in-words.md))** (`image-request.ts`,
  `conversation-store.ts`). The composer's **Chiedi una foto** writes **Mi mandi una foto?** into an empty composer,
  focused, and keeps text already typed. The message is sent like any other, with `intent: auto`, and the backend's
  request detector turns a photo request into an image reply; the answer adds the user's message and the image
  placeholder (`kind: image`, `queued`) to the list. The image form of P05.5b is removed. The store keeps the latest `image.progress` of each placeholder: its bubble
  shows the phase (**Preparo la scena…**, **Carico il modello per le immagini…**, **Disegno
  l'immagine…**, **Rifinisco i dettagli (seconda passata)…**, **Salvo l'immagine…**), a bar and **14 di 28** while the
  phase counts steps, and the header says **Sta disegnando…**. `message.completed`, `image.completed`, `message.failed` or
  a deleted message drop the progress; a progress event for an image that is already final is ignored. A `message.failed`
  with `MODEL_FILE_MISSING` shows **L'immagine si è fermata: il suo modello non è pronto su questo computer.** with the
  link **Apri Modelli AI** (P26.4); after a reload the bubble has only the general failure text. A finished image
  message shows its thumbnail (`/media/images/{id}/thumbnail`, a button that opens the photo full screen) above the caption.
  The bubble is as wide as the thumbnail, at most 360 by 480 px, and the caption wraps at that width (since
  2026-12-10);
  a failed one says **L'immagine non è riuscita. Puoi chiederla di nuovo.** **Rigenera** and the alternatives are not
  offered on the bubble of an image message: an image is regenerated from the photo viewer. The store drops a
  placeholder on `message.deleted`. Tests:
  `image-request.spec.ts` and the "image requests" block of `conversation-store.spec.ts` (unit), and
  `tests/e2e/specs/image-request.spec.mjs`, which passed in the P05 exit
  ([evidence](verification/2026-11-07-p05-exit.md)).
- **A photo that the character offers** (P30, T-IMG-30,
  [ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)) (`proposal-card.ts`). While an offer waits, the last
  thing in the chat is a card, **{nome} vorrebbe mandarti una foto**, with what the photo would show and **Sì** and
  **No**. It is not a message: it stands after the list, with no time and no tools, and an archived chat does not show
  it.
  - **Where it comes from.** `ConversationStore.proposal` is the `image_proposal` of `GET /conversations/{id}`, so a
    reload and a second device show it, then `image.proposed` and `image.proposal_closed`. After a resync, and after a
    message is edited, deleted, regenerated or shown in another version while the card is there, the store reads the
    chat again, because the server closes an offer whose words have changed. It does
    the same when a photo that the list did not hold comes and no answer to the card is on its way, because a photo
    asked for in words answers the offer or closes it. No event says that an offer has expired, so the store also takes
    it from the answer of the read mark (`POST /conversations/{id}/read`), and an old card leaves a chat that stays open
    after the next reply. An event that comes during a read wins over it, and an answer without the field, from an older
    backend, leaves the card as it is.
  - **The answer** (`ConversationStore.answerProposal`). **Sì** posts `/image-proposals/{id}/accept`, and the photo that
    waits enters the list as after **Chiedi una foto**; **No** posts `/image-proposals/{id}/reject`. While `answering`
    both buttons are `aria-disabled` and nothing is sent twice. A refusal shows its reason in the screen's alert, and
    the offer is read again: with a full queue the card stays and can be pressed again, an offer that has expired
    leaves. The **Ferma** of the photo stands where **Sì** was, so for half a second after a yes every **Ferma** of the
    chat ignores a tap, and a double tap does not stop the photo just accepted. The ignored tap gives the focus back to
    the composer.
  - **Focus and speech.** The card is a group named by its title. An offer that comes is announced once, whole, and one
    that was there when the chat opened is not. It scrolls into view only while the reader follows the bottom, and it
    never takes the focus. After an answer the focus goes to the composer; if the card stays, it stays on the button.
  - Its switch is **Foto proposte dal personaggio**, in [General settings](#8-general-settings). Tests: the blocks "the
    photo that the character offers" of `conversation-store.spec.ts` and `conversation-screen.spec.ts` (unit), and
    `photo-proposal.spec.mjs` (E2E), where the browser's side plays the offer.
- **Ferma (P22.6, T-MSG-15, [ADR 0091](decisions/0091-stopping-a-reply-or-a-drawing-from-the-chat.md)).** A reply or a
  drawing that is queued or running has **Ferma** under its bubble (**Ferma la risposta** or **Ferma il disegno** for a
  screen reader). It needs the message's `job_id`, so it works after a reload too, and it is not drawn while an image is
  being saved, which cannot be stopped. `ConversationStore.stop` calls `POST /jobs/{id}/cancel`. A queued placeholder
  leaves the chat, or the message shows its earlier version again. A running one says **Sto fermando…** until its last
  event: a reply stays with its words as interrupted, a drawing leaves. If the job ended first the store reads the
  newest page and shows the result; the refusal appears only when the message is still being produced. The focus goes
  back to the composer. A screen reader hears that a running one is stopping, and in the end that it was stopped, or
  the reply when it came out whole. Tests: the "stopping a reply or a drawing" blocks of
  `conversation-store.spec.ts` and `conversation-screen.spec.ts`.
- **A reply behind an image (P06.3, T-ORC-13).** A text reply that waits `queued` after an image of the same chat that
  is still being made, or while the latest `gpu.state` carries `gpu.state.waiting` or `gpu.state.drawing`, says **In
  coda: risponderà appena finisce l'immagine.** instead of **In coda: la risposta arriverà a breve.**
  (`ConversationStore.waitingForImage`). Tests: the "image requests" block of `conversation-store.spec.ts` and the
  T-ORC-13 test of `tests/e2e/specs/image-request.spec.mjs`, both written in P06.3 and not run there.
- **A reply without its model (P27.4).** While the chosen text model is not on the computer, a `queued` reply says **Il
  modello che scrive le risposte non c'è ancora: arriveranno appena lo scarichi.** with **Apri Modelli AI**
  (`ModelDownloadsStore.missing`). The reply stays in the queue and is written once the model arrives.
- **Avatar generation (P05.5b)** (`avatar-tools.ts`, in the profile and in the Creator's Images tab). **Genera un
  avatar**, which is **Un altro avatar** once there is one (P28.3), sends `POST /characters/{id}/assets/generate` with `purpose: avatar`, then reads `GET /jobs/{id}` every second
  (the backend publishes no `job.updated` yet) and shows **In coda: posizione N**, then the stage (**Preparo la scena
  dell'avatar…**, **Disegno l'avatar…**, **Salvo l'avatar…**). When the job completes the list is read again; a generated
  variant has a **Generato** mark. The server makes the new avatar primary only when the character had none; otherwise
  **Rendi principale** chooses it. A failed job shows its Italian reason, with **Apri Modelli AI** when the image model
  is not there (P27.4). Leaving the screen stops the polling.
- **Read state and drafts (P07.6, T-MSG-10).** The user's message shows two checks (**Letto**) once a later character
  message is streaming, complete or interrupted, and one (**Inviato**) before; the screen applies the rule to the live
  messages (`MessageRow.read`), the server applies it to a reload. `ConversationStore.markRead` posts
  `POST /conversations/{id}/read` with the newest finished reply (`newestFinishedReply`) when the screen opens, when a reply
  finishes and when a hidden tab is shown again; it sends nothing while the tab is hidden or nothing new finished, and a
  failed mark is retried by the next call. The unsent text of each chat is kept in `localStorage`
  (`lyrveil.chat-draft.<id>`, `draft-storage.ts`) and returns when the chat is opened again; deleting the chat removes
  it.
- **Language notice (P25.8, T-CON-15, [ADR 0099](decisions/0099-the-written-language-is-told-and-the-user-decides.md))**
  (`language-notice.ts`). While `written_language` differs from the language of the chat, one line above the messages says
  so. **Imposta italiano** (with the language's name) sends `PATCH` with `language`; **Lascia così** hides the line for
  that chat and that language (`lyrveil.language-notice.<id>` in `localStorage`, removed with the chat). The focus then
  returns to the composer. Tests: `language-notice.spec.ts` and `conversation-store.spec.ts`.
- **Message text** is bound as text and drawn with `white-space: pre-wrap`; no template uses `innerHTML` (T-SEC-03, T-SEC-09).
- **Context panel (P08.2), replaced in P13.9:** the header button **Dettagli** showed or hid a panel with the
  character's name, the persona and its note, the worlds and the links **Apri il profilo** and **Apri la memoria**;
  docked from 1440 px, a drawer below, and on phones a drawer opened by `/chats/:id/details`, which built the screen
  again on each switch. The details below keep all of it.
- **Groups (P23.10, [ADR 0090](decisions/0090-group-conversations.md)).** A chat with more than one character
  (`groupMembers`, `ConversationStore.group`) shows every reply that a message, a recording or its transcript waits for:
  `others` in the answer holds those after the first. The first bubble of a run has the picture of the character beside
  it (32 px) and its first name above the text, in the colour of its place in the chat; two characters in a row are two
  runs (`startsGroup`). Everywhere else the message is also named after who wrote it: for a screen reader, in the
  announcement of a finished reply, in the photo and in its link to the gallery (`characterOf`). The header has the
  title of the chat and the pictures of two characters, one over the other (`lyr-chat-avatar`), and its line says who
  writes or draws (`busyMember`). In a chat with one character nothing changes.
- **Larger groups (P33.6, [ADR 0120](decisions/0120-larger-groups.md)).** Up to six characters have a colour each:
  `--ob-lavender`, `--ob-teal`, `--ob-blue`, `--ob-amber`, `--ob-green` and `--ob-pink`, all at least 5.7:1 on the
  bubble. The colour follows the `place` that the server gives, so nobody changes it when another character leaves, and
  a seventh one takes the first again (`NAME_COLORS`). The messages of who left keep its name, picture and colour
  (`ConversationStore.everyone`, `past_members`). A character that the chat does not hold, because another device has
  just added it, is shown as **?** and never as somebody else, and the chat is read again for it once. While nobody
  writes, the line under the title has the
  names that the title does not say, or from three characters on how many they are (**3 personaggi**). It is not part
  of the status region, so no screen reader hears it after every reply. Tests: T-GRP-21 in `chats.model.spec.ts`,
  `chat-avatar.spec.ts`, `conversation-store.spec.ts`, `conversation-screen.spec.ts` and `details.spec.ts`.
- **Who came and who left (P33.6)** (`group-history.ts`). A line among the messages says **Hai aggiunto ‹nome›** or
  **Hai rimosso ‹nome›**, in the look of a day separator, which it stands above. Its place comes from `joined_seq` and
  `left_seq` of `members` and `past_members`: before the first loaded message with a higher number, or at the end. While
  older messages are not loaded, a line that may belong among them waits for them. Who came and left while nobody wrote
  has none, and neither has who was there from the start. No time is stored, so none is shown. The next message starts
  a new run. After a removal a new version of the last message moves the line before that message, because who left has
  not read it. No event says so: `ConversationStore` reads the chat again when the version has ended, and until then the
  line stays where it was. Tests: T-GRP-21 in `group-history.spec.ts`, `conversation-store.spec.ts` and
  `conversation-screen.spec.ts`.
- **Fai parlare qualcuno (P33.6, [ADR 0120](decisions/0120-larger-groups.md))** (`speak-menu.ts`). In a group the field
  of the composer has a button (`users-round`) before **Chiedi una foto**. Its menu has the characters that are there,
  under a line that says what a choice does; the chosen one writes now
  (`POST /conversations/{id}/members/{character_id}/speak`, `ConversationStore.letSpeak`).
  - No answer of the server says who can write, so the menu applies the server's rules to the messages on screen
    ([Messages](api.md#messages)). When nobody can, the line says why: the user has written nothing yet, 12 messages of
    characters already follow the last one of the user (`MAX_ROUND_REPLIES`), or the chat is archived. A character that
    is answering says **Sta già rispondendo**, also while the request for it is on its way, so one press asks once. The
    items stay in the menu and are off (`aria-disabled`).
  - While a recording waits for its transcript everybody waits with it, and those that its words do not call leave. A
    choice made then keeps a character there, so those that wait can still be chosen, once.
  - A refusal is the server's own sentence, in the banner of the chat. After a choice the focus goes to the composer.
  - Tests: T-GRP-21 in `speak-menu.spec.ts`, `conversation-store.spec.ts`, `conversation-screen.spec.ts` and
    `chat-cues.spec.ts`.
- **A chat changed elsewhere (P33.6).** After `conversation.updated` for the open chat `ConversationStore` reads
  `GET /conversations/{id}` again: its characters, title, settings and offer follow another device, and the messages,
  which have events of their own, are not read. The page that makes a change receives its event too, mostly before the
  answer, so an event that comes while a change made here is on its way is taken for its own. When more events come than
  changes were accepted, the chat is read once they are all answered. An answer that is older than what is on show, by
  its `updated_at`, is dropped. The chat list follows the same event, and one read of it covers every event before it.
  Tests: T-GRP-21 in `conversation-store.spec.ts` and `chats-store.spec.ts`.
- **The look of ADR 0057 (P13.8)** (`conversation-header.*`, `conversation-composer.*`, `chat-find.*`,
  `conversation-screen.*`, `message-group.ts`, `day-label.ts`), after the prototype's conversation, adapted:
  - **Header** (`lyr-conversation-header`): 72 px with a 56 px avatar (the photo, or the initial on the profile
    gradient), the name as the screen's `h1`, followed while the chat's debug mode is on by a small lavender **Debug**
    pill (`ob-pill`, "Modalità debug attiva" for assistive technology), and a lavender status line (**Sta
    scrivendo…**, **Sta disegnando…**, **In coda**) that stays mounted as `role="status"` and takes no room while
    idle. **Torna alle conversazioni** (`arrow-left`) shows only below 900 px, where the list is not beside the chat
    (the not-found note carries it from 900 px). **Cerca nella chat** opens the find bar (the same as Ctrl+F;
    `aria-expanded`). **Dettagli** (`panel-right`) from 640 px. **Altre azioni** is a WAI-ARIA menu in a native
    popover: **Apri il profilo**, **Memoria** (the Memory Studio), **Fissa in alto** or **Rimuovi dalla cima**,
    **Archivia** or **Ripristina dall'archivio**, since P07.7 **Non scrivermi per primo** while the character may write
    first in this chat, since P25.16 **Scarica la chat**, whose dialog (`lyr-download-chat-dialog`) says what the
    [file](operations.md#downloading-a-chat) holds and that it is not encrypted, then downloads it, and **Elimina la
    chat**, which opens the confirmation of [Deleting a
    chat](#1-conversation-list) and, once the chat is deleted for good, returns to `/chats`. The open chat's copy
    follows pin and archive (`ConversationStore.togglePin`, `toggleArchive`); a refusal of those shows in the screen's
    error banner. Under 640 px the header is the phone app bar: 60 px plus the safe area, a 40 px avatar, flat icon
    buttons.
  - **Find bar** (`lyr-chat-find`): a 56 px row under the header with the search box, **1 di 3**, **Risultato
    precedente** (`chevron-up`), **Risultato successivo** (`chevron-down`) and **Chiudi la ricerca** (`x`). Under 640 px
    it takes the app bar's place and its close button is a back arrow at the start.
  - **Search in the chat (P22.1, [ADR 0087](decisions/0087-the-find-bar-searches-the-whole-chat.md))**
    (`chat-find-store.ts`, `ConversationStore.loadBackTo`): 250 ms after the last key the server is asked for every
    message that holds the text, loaded or not, and the newest one becomes the current match. A match that is not
    loaded is loaded first, with the history between it and the oldest message on screen, and then scrolled to the
    middle. The count says **Cerco…** until the match can be shown and **Ricerca fallita** when the search failed
    (Enter tries again). The search is repeated when the messages change, and the reader stays on the same match.
  - **Wallpaper:** the chat placeholder's picture, dimmed deeper toward the composer, in a layer of the stage that
    stays put while the messages scroll.
  - **Messages:** bubbles with a 14 px radius and the time inline at the bottom right (room is kept on the last line,
    more for **modificato** and the checks); the first bubble of a run by one author under one separator has a tail,
    the character's at the top left and the user's at the top right (`MessageRow.groupStart`, `startsGroup`). The
    separators say **Oggi** and **Ieri** for the last two calendar days in the browser's zone (`relativeDay`), then
    the weekday and date as before, on a glass chip. The read checks are icons (`check`, `check-check` in
    `--ob-tick`) with the names **Inviato** and **Letto**. An image is shown with its time on a glass chip in the
    corner. The typing dots are the prototype's (static text under reduced motion). The alternatives pill
    `‹ 2/3 ›` stays under the latest reply. The tools are icon buttons with the same names (**Copia**, **Modifica**,
    **Rigenera**, **Elimina**): on a small bar at the top of the row, on its empty side (right of the character's
    bubbles, left of the user's), shown while the row is hovered or holds the keyboard focus. Since P25.13
    ([ADR 0101](decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md)) **Rigenera con un'indicazione**
    (`lyr-regenerate-menu`, `chevron-down`) stands beside **Rigenera**: a menu with **Più breve**, **Più lunga**, **Più
    dolce**, **Più ironica**, **Cambia argomento** and **Scrivi un'indicazione…**, which opens a dialog with one line
    (`lyr-direction-dialog`). A refused line stays in the dialog with the reason. There is no avatar beside each bubble
    (the prototype's): the header names the character, and a 760 px column keeps more room for text.
  - **Selection (phones and touch screens, `SELECT_QUERY`):** a long press on a message (`ObLongPress`, 500 ms) selects
    it and its row lights up; the header gives way to a bar with **Chiudi la selezione**, "1" and the message's own
    actions as icons, the menu of directions included. One message at a time: no batch action exists. An action, Esc or
    **Chiudi la selezione** ends the selection; the dialog of a direction ends it once the version is asked for.
    Elsewhere a right click keeps the browser's menu (`[obLongPress]` is
    off). On touch screens the floating tools answer only to focus, so a tap never hits an invisible button.
  - **Composer** (`lyr-conversation-composer`): a band on `--ob-bg-list` with a rounded top; the field (radius 14,
    3:1 boundary, focus ring) holds the textarea, which grows with its text up to 176 px, in a group **Fai parlare
    qualcuno** (above), and **Chiedi una foto** (`image-plus`); **Invia** (`send-horizontal`) is a 48 px round
    gradient button. While the field is blank and voice messages work, the microphone takes its place (P24.8, below).
    The counter appears from 7000 characters on a pill over the field and turns into the refusal over 8000. Under 640
    px the band is transparent over the wallpaper, the field is a 22 px pill, the text is 16 px (no zoom on focus) and
    the buttons are at least 44 px.
  - **Esc** leaves, in order, the selection, the find bar, the editor and a delete confirmation; while a popover menu
    is open the menu takes it.
  - **Not delivered, so no control is drawn:** the per-bubble avatar. **Ricorda questo** came with P25.7.
- **Details (P13.9)** (`details/`, [ADR 0057](decisions/0057-obsidian-bloom-2.md), after the prototype's details,
  adapted). One view, `lyr-conversation-details`, driven by `ConversationDetailsStore` (provided by the screen: open
  state, the chat and the section). It has three forms, by width:
  - **Docked** from 1440 px (`DOCK_QUERY`): an `aside` "Dettagli della conversazione" of `--ob-panel-w` (clamped
    360 to 430 px, 374 px at 1440) beside the chat, shown unless collapsed with **Dettagli**; the choice is kept per
    browser (`lyrveil.context-panel`, the old key).
  - **Drawer** from 640 to 1439 px: an `ob-dialog` drawer (`flush`, at most `--ob-drawer-w`) opened by **Dettagli**
    (`aria-expanded`). The native modal traps focus, which starts on **Chiudi i dettagli**; Esc, the backdrop and that
    button close it, and the focus returns to **Dettagli**. A change of width closes it.
  - **Page** under 640 px at `/chats/:id/details`, opened by the app bar's **Dettagli di ‹nome›**: the chat stays
    mounted and `hidden`, and the page names the character with the screen's `h1`. **Torna alla chat** goes back in
    history when the page was entered from the same chat (`Location.back()`), so Back never meets the chat twice; a
    page loaded directly is replaced by the chat. The details URL on a wider screen opens the drawer or the column and
    gives the URL back to the chat; a page left open while the window widens does the same.
  - **Contents:** a bar with **Apri il profilo** (`maximize-2`) and, in the drawer, **Chiudi i dettagli**; on the page
    **Torna alla chat** and **Modifica il personaggio**. The primary avatar as a blurred hero, the avatar with the
    gradient ring, the name ("21 anni · studentessa d'arte" under it) and, beside it, **Modifica il personaggio**. On
    the page, four quick actions: **Profilo**, **Memoria** (the Memory Studio on this chat), **Immagini** (the gallery
    on this character) and **Cerca**, which returns to the chat and opens its find bar. Then WAI-ARIA tabs (`ob-tabs`,
    sticky): **Profilo** (**Chi è** from the card's narrative identity or biography, **Stato attuale** with the
    familiarity band and bar, the mood, the topic and the first goal, **Eventi recenti** with **Vedi tutti** to the
    Memory Studio's Eventi tab, and **Immagini della chat** whose thumbnails open full screen, with **Vedi tutte** to
    the gallery), **Memoria** (the eight newest active or uncertain memories of the chat, with their kind, a lock when
    locked, and **Apri la memoria**), **Relazione** (the description, the four dimensions in words with gauges, the
    last four applied changes with **Vedi tutti** to the Rapporto tab, and the values under **Valori numerici**) and
    **Chat** (in a group **Personaggi del gruppo** and **Chi risponde**, then scenario, language and persona with
    `data-testid="context-persona"`, the note **Cosa sa di te** with
    **Salva la nota** and **Nota salvata.**, **Mondi di questa chat**, the **Memoria condivisa** switch, **Messaggi
    spontanei**, **Risposte vocali**, the **Modalità debug** switch, and pin, archive and **Elimina la chat**, which
    opens the confirmation of [Deleting a chat](#1-conversation-list)). Each part loads on its own and says **Non è
    stato possibile caricare questa parte.** with **Riprova** when it fails.
  - **Mondi di questa chat** (P31.5, `lyr-details-worlds`,
    [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)), in place of the **Mondi collegati** list: every book
    that the replies of the chat read, from `GET /conversations/{id}/lore`, with its reasons and the number of its
    entries on one line: **Collegato a questa chat**, **Dal profilo di ‹nome›**, or **Libro personale di ‹nome›** as
    the name of the row. The name opens the book. **Scollega** removes the link of this chat and nothing else, so a
    world that a character brings too stays in the list; one that only a character brings has **Cambia nel profilo di
    ‹nome›**. An archived world has the badge **Archiviato: non viene letto**. **Mondo da collegare** and **Collega**
    add a link of this chat, and are not there when no world would add anything; in a group they also offer a world
    that one character brings, because a link of the chat makes everyone read it, and a note says that the worlds of a
    profile and the own book are read by that character alone. After a change the focus goes to the title when its
    control is gone. The list is read again after `lore.updated`, after a resync and when the characters of a group
    change. Tests: T-LOR-12 in
    `details-worlds.spec.ts` and `details.spec.mjs`.
  - **Memoria condivisa** (P21.6, `role="switch"`), with the hint "Le chat con lo stesso personaggio e la stessa
    persona che hanno questa opzione attiva usano i ricordi l'una dell'altra. Vale dalla prossima risposta."
    ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)): it works as the debug switch below, with
    `shares_memory` and `ConversationStore.setSharesMemory`. While it is on, the **Memoria** tab, which still lists
    this chat's memories only, says that replies can also use those of the other chats.
  - **Messaggi spontanei** (P07.7, `lyr-details-proactive`,
    [ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md)): whether the character may write first
    in this chat, off for a new one. While it is on its rules show under it: **Fascia oraria** (**Dalle**, **Alle**, in
    half hours), **Motivi per scriverti** (**Un lungo silenzio**, **Qualcosa rimasto in sospeso**, **Un'iniziativa
    sua**) and one menu each for the silence, the time between two messages, the daily maximum, the messages without an
    answer and what happens to a message that was due while Lyrveil was off. A choice is saved at once with `PATCH
    /conversations/{id}/proactive`; a value only the API can set stays in its menu. Two equal times and no reason at all
    are refused without a request. The two times stay on screen until another choice, because the arrow keys save a
    closed menu at every step and must be able to pass the other end. Any other change that is not saved is put back.
    The reason shows under the control, not in the screen's banner, which the page on phones hides. When the switch of **Impostazioni** is off, a note says
    that nothing arrives, with **Apri le Impostazioni**. `ConversationStore.proactive` holds the settings, so **Non
    scrivermi per primo** in the header's menu, there only while the switch is on, stops the messages and the tab
    follows.
  - **Risposte vocali** (P24.9, `lyr-details-voice`,
    [ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)): when the character answers with its
    voice in this chat. **Come nelle Impostazioni**, the choice of a new chat, **Mai**, **Dopo un vocale** or **Ogni
    tanto**, and a line that says what the rule in force does. A choice is saved at once with `PATCH /conversations/{id}`
    and counts from the next reply; a refused one is put back, with the reason under it. While voice messages are off, or
    the voice is not on this computer, a note says that every reply is written, with the way to change that. A chat in a
    language that no voice speaks does not have the row.
  - **Modalità debug** (`role="switch"`, off for a new chat), with the hint "Il personaggio asseconda ogni tua
    richiesta e fa tutto quello che dici. I limiti di sicurezza restano.": a change is sent at once as
    `PATCH /conversations/{id}` with `debug_mode` (`ConversationStore.setDebugMode`) and the chat takes the answer, so
    the header's **Debug** pill follows; the server applies it from the next reply. A refusal puts the switch back and
    shows in the screen's error banner.
  - **In a group (P23.11)** the details are about one character at a time. A row with the first names, **Di chi sono i
    dettagli**, chooses it, and the first one is chosen when the chat opens (`ConversationDetailsStore.choose`). The
    picture, **Chi è**, the state, the events, the memories, the relationship and every link are of that character. The
    photos are those of the whole chat, each named after who sent it, and the **Chat** tab is the same for everybody,
    without **Messaggi spontanei**, because nobody writes first in a group. The header's **Altre azioni** has **Profilo
    di ‹nome›** and **Memoria di ‹nome›** for each one. From three characters on (P33.6) it has **Personaggi del
    gruppo** instead, which opens the details on **Profilo**, where the row of the names is. When the character on show
    is removed, the first one takes its place on the same tab.
  - **Personaggi del gruppo** (P33.6, `lyr-details-members`, [ADR 0120](decisions/0120-larger-groups.md)), first in the
    **Chat** tab of a group: who is there, in their order, each name with the way to its profile.
    - The first one says that it always stays. Every other one has **Rimuovi**, which asks once: the messages and the
      memories stay, and the removal can be taken back until somebody writes. With two characters there is no
      **Rimuovi**, and a line says why.
    - A removal that can still be taken back has a row with **Annulla**. The app knows it from the number of the last
      message (`left_seq`), so after a message was written and deleted only the server can refuse, and its reason shows.
      Who leaves before anybody has written since it came is forgotten by the server: there is no row and no line, the
      question says that it can be added again, and **Aggiungi personaggi** offers it.
    - **Aggiungi personaggi** opens `lyr-character-picker` with the room that is left. It leaves out who is in the group
      and who left it, and says that these take a new group. The names of all of them and of the persona are taken.
      Before anybody is added a text says that they read the whole chat, and in a chat that shares its memories a second
      one says that they bring those of their other chats. The chosen ones are added one after the other
      (`POST /conversations/{id}/members`); the first that is refused stops the others, which stay chosen.
    - While a message of the chat is still to come (`ConversationStore.producing`), and in an archived chat, the buttons
      are off (`aria-disabled`) and a line says why. Every refusal is the server's own sentence, in the open dialog or
      over the list. What was done is said in a region of the section, because the drawer is a modal dialog and the
      region of the shell is outside of it.
    - A message of a character that has left has no **Rigenera**, in the chat and in the photo viewer; its versions can
      still be compared.
  - **Chi risponde** (P33.6, `lyr-details-answers`), under it: a menu with the automatic rule, which says what it is for
    the characters that are there now (**Automatico: tutti**, **Automatico: due alla volta**), **Tutti** and **Due alla
    volta**, with a line on what the rule in force does. **Possono rispondersi tra loro** is a switch; a line says what
    its automatic value is and why, or that the user chose it, with **Torna all'automatico**. Both are saved at once
    with `PATCH /conversations/{id}` (`group_reply_mode`, `group_cross_replies`, null for automatic), and a refused
    change is put back with the reason under its control. Tests of both: T-GRP-21 in `details-members.spec.ts`,
    `details-answers.spec.ts`, `details.spec.ts` and `conversation-store.spec.ts`.
  - **Loading:** the parts are read when the details are shown and again after each finished reply; the backend
    publishes no `memory.updated`, so nothing refreshes them while the chat is idle. A drawer that stays mounted while
    closed reads nothing.
  - **Not drawn:** the phone hero's **Altre azioni** menu (its items are the **Chat** tab's), and in **Messaggi spontanei** the messages the user plans
    (`scheduled_message`), which nothing creates yet, and adding or removing a time window.
- **Long histories (P08.4)** (`virtual-window.ts`, `virtual-spacer.ts`, `conversation-screen.*`). History loads in
  pages of 50 as the list is scrolled to its top. From 200 rows (messages, day separators and who came or left) the list
  draws only the rows within 800 px of the viewport, between two spacers; a row's height is measured once it has been
  drawn, and a row never drawn is assumed to be 96 px (48 px for a line). While the screen follows the bottom the
  window is the
  bottom, an older page keeps the reader's place, and the chat's find bar (Ctrl+F) moves the window to a match before it
  scrolls there, then scrolls again while the rows around it are measured. A shorter list is drawn whole.
  Formatting the day and clock of a message is cached per message, so a
  streamed piece does not format thousands of dates again. A virtual list leaves the rows outside the window out of the
  DOM, so a screen reader and the browser's own find see only the window. Tests: `virtual-window.spec.ts` (unit) and the
  first test of `tests/e2e/specs/performance.spec.mjs` (10,000 synthetic messages over Playwright routes: the open, 199
  pages, a bounded DOM, scroll frames and a jump to the newest message, with the timings attached). Both passed in the
  P08 exit ([evidence](verification/2026-11-10-p08-exit.md)).
- **Photos full screen (P25.14)** (`chat-photos.ts`, `features/gallery/photo-viewer.ts`, `core/shell/back-step.ts`). A
  thumbnail opens the photo over the whole screen, inside the app: the link of before opened another browser tab, which
  left an app opened from the Home Screen. It closes with **Chiudi**, `Esc`, a tap on the photo or beside it, and the
  back button of a phone, for which it adds a step with the same address to the history and takes it out again.
  **Immagine precedente** and **Immagine successiva**, also `←` and `→`, move among the photos of the loaded messages
  and load no others. The caption stands under the photo. **Salva** downloads the original as
  `lyrveil-<day>-<id>.png`. **Apri in Immagini** opens the same photo in the gallery, with its request and its technical
  data. **Rigenera** draws another version with a new seed (`POST /images/{id}/regenerate`); it is there only for the
  last message of a chat that is not archived, where the server accepts it. The photo then leaves the bubble until the new
  one is ready, so the viewer closes and the bubble shows the progress. The thumbnails of **Immagini della chat** in the
  details open the same viewer with **Salva** and **Apri in Immagini**. Tests: `photo-viewer.spec.ts`,
  `photo.model.spec.ts`, `back-step.spec.ts`, `conversation-screen.spec.ts`, `conversation-store.spec.ts` and
  `details.spec.ts` (unit), `tests/e2e/specs/image-request.spec.mjs` (end to end).
- **Perché questa risposta (P25.15, T-MSG-21)** (`reply-memories.ts`). A finished text of the character has it among its
  actions, and in the selection bar of a phone. It opens a sheet with the memories that were in the prompt of the version on
  screen (`GET /messages/{id}/memories`): the kind, the text as it is now, and **Dalla chat «…»** for one learned in another
  chat. A basic fact about the user, which every reply of the chat has, says **Sempre presente** (P25.4), and a memory
  that brought the user's own words says **Con le tue parole di allora** (P25.5).
  **Apri nella memoria** opens that memory alone in the Memory Studio, whatever its state, or the **Eventi** tab
  for an event. It works without diagnostic mode, and shows no score and no prompt. The text says that the character had
  these memories at hand, not that each one made the reply. A reply without memories says so, and so does a text with
  nothing stored: an old reply, a stopped one or one edited by hand. In a group the memories, the name in the texts and
  the links are those of the character that wrote the reply (P23.11). Tests: `conversation-screen.spec.ts`,
  `memory-store.spec.ts` and `memory-studio-screen.spec.ts` (unit).
- **Ricorda questo (P25.7, T-MEM-34)** (`remember-message.ts`). Every finished text, of the user or of the character, has
  it among its actions (`bookmark`) and in the selection bar of a phone. It opens a sheet with **Testo del ricordo**,
  which starts from the words of the message after the name of who wrote them, cut at the end of a sentence when they are
  too long, and **Tipo di ricordo**, without the kinds about the user for a message of the character. **Ricorda** saves
  (`POST /messages/{id}/remember`), the sheet closes, and a banner says for six seconds what happened, also to a screen
  reader: it is new, it was there and is now certain, or it was there and is in doubt. A refusal stays in the sheet with
  its reason. Under the fields are the memories the message has already given (`GET /memories?message_id=`), each with
  **Tieni questo**, or **Apri nella memoria** when it is in doubt or of a kind the message cannot give; the sheet works
  without them when they cannot be read. The newest reply now has up to eight buttons and the directions in the
  selection bar. In a group (P23.11) a message of a character is remembered by that one alone, and the sheet and the
  banner name it; a message of the user is remembered by everybody that was there when it was written, and they say so,
  also that who was added later will not remember it (P33.6), while the memories under the fields are those of the first
  character. On a phone the buttons stay on one line: the directions are narrower, on the narrowest phones all shrink a
  little in width and none in height, and under 375 px the number beside them is not drawn. Tests:
  `conversation-screen.spec.ts` and `remember-message.spec.ts` (unit), `conversation.spec.mjs` and `phone.spec.mjs` in
  `tests/e2e/specs` (end to end).
- **Voice messages (P24.8, T-VOC-12, [ADR 0094](decisions/0094-voice-notes-in-the-chat.md))** (`voice-note.ts`,
  `voice-message.ts`). A message with a sound shows its player above its text:
  - **The player** (`lyr-voice-note`): **Riproduci** or **Pausa**, the waveform, the speed and the time. Nothing plays by
    itself. The waveform is a drawing with a range over it, **Posizione**, which says "0:05 di 0:18": a tap or a finger that
    slides sideways moves it, the arrow keys move one second and the page keys five. The played part differs in color and
    ends at a line. **Audio non disponibile** takes the place of the time when the sound cannot be had, and the button
    tries again. The height is the same in every state, so a long chat does not move. The sound stops when its message
    leaves the chat.
  - **The text is always there**, under the sound: no button hides it, because it is what a person who does not hear the
    sound reads. **Copia**, **Modifica**, **Ricorda questo** and the search work on it as on any text.
  - **A recording that waits** says **Trascrivo il messaggio…** and has **Ferma**. When the text arrives a screen reader
    hears it once.
  - **A recording without a text** says why (`voice.error_code`) and offers **Trascrivi di nuovo** and **Scrivi il testo**,
    which opens the editor. Either one sends the message again now, so it moves to the end of the chat
    (`ConversationStore.transcribe`). The first is missing where the same sound would fail again: an unreadable file, or a
    photo that the safeguards refuse. Without the model there is **Scarica il modello** too, which opens the dialog of
    [Model settings](#9-model-settings). A recording that is queued with no job left counts as one without a text. It
    shows one check until it has a text, and can be deleted in every state.
  - **Recording** ([ADR 0113](decisions/0113-recording-a-voice-message-in-the-browser.md); `voice-input.ts`,
    `voice-recorder-bar.*`). **Registra un messaggio vocale** is there while `GET /voice` says that voice messages are on
    and that the model that transcribes can work (`voice-abilities.ts`). It is read when a chat opens, when a model has
    arrived and when the page is shown again. One tap starts, and nothing has to be held. The bar takes the place of the
    composer: the bin, a red dot with the time and the level, **Ferma** and **Invia**. **Invia** sends at once; **Ferma**
    shows the recording, to be heard, sent or thrown away. Each button is at least 44 px, and the bar fits 320 px. Under
    reduced motion the dot is still and the level is hidden.
  - **What ends a recording.** Another chat, the details page of a phone, another screen, a note that starts to play, a
    locked phone, another tab, a call and the limit of 3 minutes end it as **Ferma** does, and it waits in its chat. A
    line over the bar says when it ended by itself, and a screen reader hears it, as it hears that 15 seconds are left.
    The microphone ignores a tap within half a second after the composer was emptied, because it stands where **Invia**
    was.
  - **No recording** (`voice-help.*`, `VoiceInput.help`). A dialog says the reason: the page, the browser, the
    permission, the system, the device, or a recording that failed. **Riprova** asks again from the tap. Over HTTP
    **Attiva il microfono su questo dispositivo** opens [Microfono dal telefono](#8-general-settings) instead. **Scegli un
    file audio** is always there: the file, at most 3 minutes and 35 MB, waits in the bar to be heard, and one that cannot
    be used keeps the dialog open with the reason. On an Android phone **Registra con l'app del telefono** opens its
    recorder. An iPhone gets the three steps with Memo Vocali, and a list of formats, because for `audio/*` it offers the
    camera (`core/shell/phone.ts` tells the two apart). A recording under a second says so in the line over the composer.
  - **Keyboard.** The focus goes to **Annulla** while the browser asks, to **Ferma** while it records, to **Invia** once the
    recording can be heard, and to the composer in the end. Esc withdraws the question or stops the recording, and never
    throws it away. A key held down presses nothing more.
  - **A generated voice** always says **Voce generata dall'IA**. While it is made the text is there with **Preparo la
    voce…**, and when it fails the text stays with the reason.
  - **Ascolta** (P24.9, `voice-request.ts`). A finished written message of the character has it among its actions, and
    in the selection bar of a phone, while its chat is active and in Italian or English, voice messages are on and the
    model that speaks can work. It asks for the sound of the version on screen (`POST /messages/{id}/voice`), which is
    made under the text. This is the one sound that starts by itself, because the tap was for it: only within 30
    seconds, and never over another sound, over a recording or in a hidden page. Otherwise it waits in the bubble, and a
    screen reader hears that it is ready. A sound that failed can be asked for again.
  - **The character that records** (P24.9, `ConversationStore.recording`). When the reply is a voice message from the
    start, the header, the bubble and the chat list say **Sta registrando un vocale…** instead of **Sta scrivendo…**. No
    word of it shows before the whole text is there, and its sound follows. `typing.started` says which of the two it is,
    each time: when the voice cannot be had, the same reply starts again as a written one.
  - **One copy in the list.** A recording that moved is shown once, also when a page or the history read earlier still
    holds its old place, and the reply that waited for a recording without a text goes even when no event says so
    (`mergeNewest`, `loadHistory`).
  - Tests: `voice-note.spec.ts`, `voice-message.spec.ts`, `voice-outbox.spec.ts`, `voice-abilities.spec.ts`,
    `voice-input.spec.ts`, `voice-recorder-bar.spec.ts`, `voice-help.spec.ts`, `conversation-composer.spec.ts`, `conversation-store.spec.ts` and
    `conversation-screen.spec.ts` (unit), and `voice-message.spec.mjs` (E2E), with the microphone that Chromium has for
    tests.
- **The sounds of the open chat** (P34, T-SND-02, [ADR 0121](decisions/0121-sound-effects.md)) (`chat-cues.ts`).
  `ChatCues` compares what `ConversationStore` shows with what it showed before, so a repeated event, a reload, an older
  page, an edit and another version that the user looks at are silent.
  - `sent`: a text or a recording leaves, also when it is tried again. `received`: a reply is finished, a message comes
    finished, or the character offers a photo. `photo`: a photo is ready. `alert`: a message did not leave, or a reply,
    a photo or a transcript failed. When several of them happen in one change only one is heard: `alert` before `photo`,
    then `received`, then `sent`.
  - What is there when the chat opens is silent, and so is all that changes while it loads. The recordings are those of
    the whole app (`VoiceOutbox`), so one that waits or has failed is there before the chat is.
  - In a group the first reply to a message of the user is heard, and the others of that round are not. When the first
    one cannot be heard, for example over a voice message, the next one is; not after a reply that came while the page
    was hidden on a computer, where `arrived` has said it. A reply that the user asks to write again is heard, and so is
    one that came from **Fai parlare** (`ConversationStore.askedReplies`). Photos and failures always are.
  - What ends because the user stopped it is silent. A recording that ends by itself plays `alert` (`voice-input.ts`):
    who speaks does not look at the screen. One that is sent while its preview plays stops the preview first, so its
    `sent` is heard.
  - Tests: `chat-cues.spec.ts` and `voice-input.spec.ts` (unit), and `sounds.spec.mjs` (E2E, T-SND-04).
- **Not delivered:** the chat list does not navigate to a new chat after **Inizia conversazione**.
- **Direct visits to a deep route.** `index.html` has no `<base>` element, because the Content-Security-Policy says
  `base-uri 'none'` and the browser refused it, so a reload on `/chats/:conversationId` loaded the assets from
  `/chats/` and showed an empty page. The build now writes absolute asset URLs (`deployUrl: "/"` in `angular.json`) and
  `app.config.ts` provides `APP_BASE_HREF`. `tests/e2e/specs/zz-diagnose.spec.mjs` guards it.
- **Tests:** `conversation-store.spec.ts`, `chat-cues.spec.ts` (T-SND-02), `day-label.spec.ts`, `message-group.spec.ts`,
  `long-press.spec.ts`,
  `conversation-composer.spec.ts` (the empty counter, the count and the refusal), `conversation-screen.spec.ts` (since
  P13.8: the header's search, Esc with and without an open popover, **Oggi** and **Ieri**, the tails of a run and the
  header menu's pin; then the header menu's delete and the **Debug** pill, and since P07.7 **Non scrivermi per
  primo**), `chat-find.spec.ts` and `chat-find-store.spec.ts` (P22.1: the bar's count and keys, and its search),
  `details/details-proactive.spec.ts` (P07.7), `details/details-voice.spec.ts` (P24.9) and `details/details.spec.ts` (P13.9: the
  store's forms, collapse, drawer, history and reads, and the three renderings; then the Chat tab's switches and
  delete) (unit) and, in `tests/e2e/specs/`, `conversation.spec.mjs` (T-SEC-03, T-MSG-05, T-MSG-06, T-MSG-08, T-MSG-14) and `conversation-stream.spec.mjs` (T-MSG-03, T-MSG-04, T-MSG-07, T-MSG-09, T-MSG-12); see
  [Testing](testing.md#messaging). `responsive.spec.mjs` checks the three forms of the details at eight sizes, and
  `details.spec.mjs` the docked column, the drawer's focus, Esc and backdrop, the tabs' keys, the links to the Memory
  Studio and the gallery, and the page's Back. `proactive.spec.mjs` switches **Messaggi spontanei** on and off (P07.7).

### Characters list

Delivered in P13.10 (`features/characters/characters-screen.*`, route `/characters`, [ADR
0057](decisions/0057-obsidian-bloom-2.md); the prototype's Personaggi screen, adapted). The **Personaggi** link of the
main navigation opens it.

- **Data.** `CharactersStore.list(status)` reads `GET /characters` with `status` `active` or `archived`; each item
  carries `occupation` and `avatar_url` since P13.10 ([API](api.md#characters)). Nothing else is requested until an
  action runs.
- **Cards.** A grid of cards (three columns in the 1100 px content, narrower columns below 1280 px, two columns on
  phones). Each card has a band of the avatar's own colors (the thumbnail blurred under a violet veil, or the plain
  band when there is no picture), `ob-avatar` with a ring (88 px, 72 on phones) showing the primary avatar or the
  initial, the name as an `h2` whose link opens the profile and covers the card (named by the name alone since P13.11,
  with "Apri il profilo" as its description), the age ("29 anni") and the job when the card has one, and **Chatta**
  ("Chatta con ‹nome›"). The ring of the focused link is drawn around the whole card; hover raises the card only where a
  pointer hovers and motion is allowed.
- **Delete.** Every card, on **Attivi** and **Archiviati**, has an `x` in the top right corner of its band: a 32 px
  glass icon button (`ob-icon-btn--glass`, 44 px target on touch screens) named **Elimina ‹nome›**, always shown, so a
  touch screen needs no hover, and stacked above the profile link, so it never opens the profile. It opens the modal
  `lyr-delete-character-dialog` (`features/characters/delete-character-dialog.*`, shared with the profile):
  **Eliminare ‹nome completo›?**, "Verranno cancellate per sempre anche tutte le sue chat, foto e ricordi.",
  **Annulla** and **Elimina**, and nothing else to do. **Elimina** sends `POST /characters/{id}/purge` without a body;
  then the dialog closes, the navigation's unread total reads again, the shell's live region says **Hai eliminato
  ‹nome›.** and the card leaves the grid. A refusal (a 409 while a job of the character runs) keeps the dialog open
  with the server's reason.
- **Chatta** opens the character's newest active chat (the first of `GET /conversations?character_id=`, in the chat
  list's order) or, when it has none, starts one with the character's language and opens it. One runs at a time; a
  refusal shows the server's reason above the cards.
- **Attivi** and **Archiviati** (`aria-pressed` chips) switch the list. An archived character has no **Chatta**, as on
  its profile, where **Rimuovi dall'archivio** brings it back.
- **Search.** "Cerca un personaggio…" (label **Cerca tra i personaggi**) filters the loaded cards by name, age and job,
  ignoring case and accents; 400 ms after the last key the shell's live region says how many match ("1 personaggio"),
  or "Nessun personaggio corrisponde alla ricerca.". Esc clears a search that holds text.
- **Nuovo personaggio** opens the Creator. **Importa un personaggio** opens the file picker and sends the file to
  `importCharacterFile` (`character-import.ts`), as the Creator and the phone menu do: a `.lyrveil-character.json` file
  or a `.lyrveil.png` character picture creates the character and opens it in the Creator, and a card of another
  application opens the Creator with it. While it runs a status line says so; a refusal stays on screen with the
  server's reason until **Chiudi**. On phones the header is the sticky app bar with an icon button **Importa un
  personaggio**, and a floating **Nuovo personaggio** replaces the labelled link, so exactly one of each shows; the
  cards' **Chatta** is 44 px tall.
- **States.** `ob-skeleton` while the list loads; a failed read with **Riprova**; `ob-empty-state` for no character
  (with **Nuovo personaggio**), no archived character, and a search that matches nothing.
- **Demo characters (P22.8).** Under the empty **Attivi** list a sentence says that Lyrveil has three invented
  characters ready for a chat, and **Aggiungi i personaggi dimostrativi** adds them (`POST /characters/demo`). When all
  of them are archived already the server adds none and the sentence says where they are. A refusal shows above the list.
- **Not drawn:** a cover picture other than the avatar (characters have no such image), and the prototype's phone
  **Altre azioni** menu with its single item, whose action is the app bar's icon button.
- **Tests:** `characters-screen.spec.ts` (with the `x` and its confirmation),
  `delete-character-dialog.spec.ts` and `app.routes.spec.ts` (unit); `tests/e2e/specs/characters.spec.mjs`, and
  `/characters` in `responsive.spec.mjs` and `accessibility.spec.mjs` (e2e).

### 3. Character Creator

A new character opens on one question, **Descrivi il personaggio**, and shows queue state while the card is written (P28.3). The form follows, with the portrait at the top and the tabs **Identità**, **Personalità**, **Comunicazione**, **Aspetto**. The card fills all the fields and marks them "proposto". Inline validation covers the required fields, including the age rule. Import and export actions are in the header. The primary action is **Salva personaggio**, and leaving with unsaved changes asks for confirmation.

Since P13.11 the Creator uses the global primitives (`ob-btn`, `ob-input`, `ob-textarea`, `ob-select`, `ob-chip`, `ob-card`), with its layout and behavior unchanged: its tabs still wrap onto more lines, so every tab stays in view on a phone.

- **Identità** adds **Come parla di sé**: **Al femminile**, **Al maschile** or **Non indicato**.
- **Comunicazione** adds *tu* or *Lei*, **Narrazione** (**Nessuna**, **Leggera**, **Libera**) and **Emoji**, each with a one-line
  example of its effect. Examples are edited as pairs: **Messaggio di chi scrive**, optional, and **Risposta del personaggio**.
  A counter such as **3 esempi su 5 entrano nel prompt** uses the active profile's tokenizer, or 4 characters per token
  while the text runtime is off.
  **Da evitare** takes up to 8 phrases.
- **Aspetto** starts with **Ricava l'aspetto da un'immagine** (P29.6) and **Stile delle immagini** (**Anime** or
  **Realistico**, P26.3; with **Realistico** a line names the image model and the way to its download while the file is
  not in place, P26.4), and handles upload, generate, regenerate, crop, variants and primary avatar. It also edits the
  identity slots: closed choices for hair color, length, eyes and skin, vocabulary chips with Italian search for the
  other slots, and free extra tags. Below them, the usual outfit and up to 5 named outfits. **Prompt persistente** shows
  the rendered English identity, read-only, with a warning when it would not fit in the first prompt chunk. Lock icons
  sit next to each field.

Delivered in P03.2a (`features/characters/`): the routes `/characters/new` and `/characters/:id/edit` load
`character-creator-screen.ts`, a Signal Forms editor of the whole card.

- **Form.** The form model is one signal (`card-form.ts`: `CreatorModel`, `toModel`, `toCard`, `creatorSchema`). Each rule
  is a pure function in `card-rules.ts` that mirrors `lyrveil.domain.card` and `lyrveil.services.card_rules`; the schema
  attaches them to the fields, and a refusal carries the Italian text of the catalog (`creator.error.*`), so the form
  refuses what the API refuses: an age under 18 or over 120, a name outside 1 to 80 characters, an unknown vocabulary
  tag, a free tag of more than 4 words, a reserved (`usual`, `scene`), malformed or repeated outfit key, an example with
  no answer, a seed policy without a starting seed, and the length and count limits. The server stays the authority and
  its `detail` is shown when it refuses a save. A message shows once its field is touched, and a save with a wrong field
  switches to the first tab with a problem and focuses it. One difference: the starting seed is limited to
  9007199254740991 (a browser number), where the server accepts up to 2^63 - 1.
- **Tabs.** Identità (name, age, **Come parla di sé**, language, narrative identity, occupation, setting, biography,
  background, interests), Personalità (traits by category, each lockable), Comunicazione (register, length, questions,
  initiative, expressiveness, *tu* or *Lei*, narration and emoji with a one-line example, punctuation, colloquial style,
  example pairs in an order the user sets, recurring expressions, **Da evitare**), Aspetto (the eight Italian
  descriptions with their locks, the subject tag, the closed hair color, hair length, eye color and skin, vocabulary
  chips for hairstyle, face, body, marks, accessories and style, free tags, **Prompt persistente**, the usual outfit,
  up to 5 outfits, the persistent negative and **Seed delle foto**, with a line on what each choice does and the starting
  value only where it is used). Choosing **Al femminile**, **Al maschile** or **Non indicato** proposes the subject tag,
  and a formal register proposes *Lei*, until the user chooses either by hand.
- **Vocabulary.** `GET /characters/vocabulary` supplies the tags; `Vocabulary.search` matches the English tag or an
  Italian alias, ignoring case and accents. The chip control (`tag-picker.ts`) is a Signal Forms custom control.
- **The opening question** (P28.3, `describe-character.ts`). `/characters/new` opens on **Descrivi il personaggio**: a
  field of up to 2000 characters, less those that the look of a picture takes, three examples that fill it until the
  user has written something, **Parti da una character card**, the look from a picture, the choice **Anime** or
  **Realistico**, **Crea personaggio** and the quieter **Compila a mano**.
  `POST /characters/drafts` queues the card, and the screen reads `GET /jobs/{id}` every second and shows the two steps,
  **Scrivo la scheda** with the place in the queue, then the portrait. **Annulla** stops the job and keeps the
  description. A refusal shows the server's Italian reason, such as "L'età deve essere almeno 18.".
  **Parti da una descrizione** leads back from the form, which stays until another card takes its place.
- **The look from a picture** (P29.6, [ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)).
  `look-from-picture.ts` is the button **Ricava l'aspetto da un'immagine** with its two notes: what is read and what is
  not, and which pictures may be used (`picture.rights`). It sends a PNG, JPEG or WebP of up to 15 MB to
  `POST /api/v1/look`, without the name of its file, and gets words and tags back. The picture is shown small while it
  is read and while the screen speaks of it, from an object URL that is then let go. The last picture chosen wins:
  another one, **Annulla** and leaving the screen end the request. A picture with nobody, with several people or with
  nothing to write says so and changes nothing, and so does one that the server refuses. When a reading ends while the
  focus is on **Annulla**, the focus goes to the button.
  - **Whether a picture can be read.** The component asks `GET /api/v1/look` when it appears. The button is always
    there. After an answer other than `ready` a press asks again: `missing` names the size of the model and leads to
    **Modelli AI**, `unavailable` says that the service does not answer, and `ready` opens the choice of the file. A
    browser opens it only for a short time after a press, so an answer that comes later asks for another press.
  - **What it fills.** `withLook` (`look-reading.ts`) puts the text and the tags of each field that was read in place of
    those in the form: hair, eyes, skin, freckles, beard, distinctive marks, accessories, clothes. Text and tags always
    come together. A locked field stays, and so do the body, the name, the age, the style and the free tags, which say
    what no other field can.
  - **Hair** is replaced whole, with its length and style, so the line asks for a length that the picture does not show.
    Hair without a colour, as in a drawing in black and white, is written only when the form has none.
  - **The face** (`look-face.ts`) holds several things in one text. It loses only what it said of the kinds that were
    read, skin, freckles or facial hair, with the adjectives that go with it. It works on the pieces between commas and
    conjunctions, so a rare sentence can keep an adjective too many.
  - **A field that is the picture's already** has both its text and its tags, and is not among the filled ones. When
    the user rewrote only the text, the picture writes both, and the next save has the text translated again
    (ADR 0110).
  - **At the opening question** the words stay under the button until **Togli**, and in the draft of the browser. The
    request of the card carries them on a line after the description, so that the model writes the rest of the card
    around them. The description has that much less room, and one that was already longer gets the reason of the server.
    The words then go over the card, before its portrait is asked for: a field with the tags of the picture keeps the
    text that the model wrote with them, also with a length of the hair that the picture does not show, and every other
    field takes the picture's. The fields they fill have no mark **proposto**, except the face, of which a picture tells
    only a part. With **Compila a mano** they go into the empty form. When a card is written already, the words are said to be for the next one. **Cambia questa scheda** does
    not bring them back.
  - **At the top of Aspetto** they go into the form at once. A line says which fields were filled, which were left
    because they are locked, when the hair was left or has no length, what becomes of the clothes when none were read,
    and which free tags stay, or that the card is that of the picture already. **Torna alla scheda di prima** puts the
    form back, with its portrait and the tags of that portrait's job, even when it was still being drawn. Until then the
    portrait on show is said to be the one of the earlier look. The card is neither changed by the model nor saved while
    a picture is being read.
  - **Known limit.** For a card written by hand, the free tags that only the job of its portrait holds are not in the
    form: the line does not name them, and the next portrait and the save still take them.
- **A card of another application** (P32.3, P32.4,
  [ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md)). `AiCardStart` (`ai-card-start.ts`)
  holds it for the Creator, and `ai-card-panel.ts` shows it. **Parti da una character card** sends a PNG or JSON file to
  `POST /characters/ai-card`, without its name, and the last file picked wins. A file that is refused changes nothing
  and says why. JPEG and WebP can be chosen too, because the server then says what to download instead.
  - **The text** that the model will read is under **Il testo che leggerà il modello**, where up to 30,000 characters
    can be corrected. A part that must change first is named, and the text is then already open. The panel also says
    what was cut and what is not used.
  - **The question** becomes **Vuoi qualcosa di diverso dalla card?** and can stay empty. **Crea personaggio** sends the
    text of the card with the language of the interface (`ai_card_text`, `language`), and the answer is shown as that of
    a description. The reason of a refusal stays while the text is corrected, and goes with the card or with another
    one.
  - **The picture** is looked at first by `POST /api/v1/look`, when its model is ready. One that is refused there is not
    offered, and one that nobody could look at says so beside its tick. **Usa l'immagine della card come ritratto** is
    off. When it is on, the picture takes the place of the portrait as a file of the user does, but only for a character
    that kept a word of the card's name (`keepsTheName`). Otherwise the portrait is drawn, and `ai-card-outcome.ts`
    says why above the form. **Ricava l'aspetto dall'immagine della card** keeps the look that the check read, as
    **Ricava l'aspetto da un'immagine** does.
  - **What the form was written from** (`origin`) is not what is at the question: a draft from a description and
    **Compila a mano** clear it, and **Torna alla scheda di prima** puts back the one of that form. A change to the card
    on show leaves the character the same, so to undo it keeps the ticks as they are.
  - **The scenario and the lore** (P32.4). Above the form, **Come può iniziare la chat** shows the beginning that the
    model wrote, with **Salva anche lo scenario** already ticked. The names stand in place of `{{char}}` and `{{user}}`
    (`core/text/placeholders.ts`): the one in the form, and that of the default persona, which a new chat takes. The
    lore of the card has a tick of its own, off, and is offered only to a character that kept the name of the card, as
    long as its file is here: another name, or a reload, takes it away and the page says so. All of this follows the
    name in the form until the save.
  - **After the save** `AiCardExtras` (`ai-card-extras.ts`, one for the whole application) sends `POST /scenarios`, with
    the saved name in the title, and then `POST /characters/{id}/lore/import`. The character is stored already, so one
    that fails loses nothing else. The page of the character opens at once and `ai-card-saved.ts` tells there what runs,
    what was saved, with the way to **Scenari** and to the lore, and what failed and why, with **Riprova**, which moves
    the focus to that notice, because the button goes. The lore of a large card takes a while: it goes on when the user
    leaves the page.
- **The card.** It fills every field and gets its portrait. Nothing is saved: only **Salva personaggio** creates the
  character. A note lists the fields the model wrote (`proposed_fields`), and each has the mark **proposto**.
- **The portrait** (P28.3, `portrait-draft.ts` and `portrait-panel.ts`, the routes of
  [ADR 0109](decisions/0109-a-portrait-before-the-character-is-saved.md)). The panel at the top of the form shows the
  picture, the name and the age. The portrait of a card from a description is asked for at once. For a card filled in by
  hand **Disegna il ritratto** works as soon as the name, the age and the look are valid. **Un altro ritratto** draws one
  with a new seed, and the last six stay as small pictures to go back to. A line says when the look changed after the
  portrait on show. **Carica un'immagine come ritratto** puts a file of the user in its place, which is sent after the
  create, because an avatar needs a stored character. The note below it says which pictures may be used
  (`picture.rights`, also in the avatar tools, P29.2). A portrait that fails says why, and the card goes on without it.
- **The save of a new character** sends `portrait_job_id`, then removes the portraits it did not take. When the only
  portrait is still being drawn, it stops and an avatar is asked for in its place, which the edit screen follows. A
  character saved without the picture chosen for it, one that went with the page included, says so, with **Vai
  all'avatar**. The screen then moves to the character's edit address. The draft in the browser goes as soon as the
  character is stored, before anything else is sent.
- **Draft and leaving.** The browser keeps one new character in `localStorage` (`lyrveil.character-draft`): the form,
  the description, the words and tags read in a picture (never the picture), the corrected text and the scenario of a
  card of another application (never its file, its picture or its lore), the job that writes the card, the ids of the
  portraits and the one being drawn. Reopening `/characters/new`, also after a reload or a locked phone, goes on from
  there. The same card picked again then brings back its picture and leaves the corrected text. A portrait the server no
  longer has is dropped without a word. A file that was the portrait, of the user or of a card, is gone, and the panel
  of the portrait says so until there is another picture. **Scarta la bozza** removes the portraits too. Leaving a form
  with unsaved changes asks for confirmation (`leave-guard.ts`); leaving the question does not. Up to four reads in a
  row without an answer do not end a wait.
- **A change to the card on show** (P28.4). **Cambia con le parole** is there when the form holds something.
  **Cambia questa scheda** sends the text as a change to the form (`card`), or to the stored character while the form
  shows it unchanged (`character_id`). The server keeps the locked traits and fields. A note lists the fields that
  changed, by their labels; an answer that changed none leaves the form as it is and says so.
  **Torna alla scheda di prima** puts back what the last card or picture replaced, with its portrait, until the next
  save.
- **Style of the pictures** (P26.3, [ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)).
  `style-choice.ts` is a Signal Forms custom control with two chips and the line that says what the choice changes, used
  in the opening question, in **Aspetto** and in the new-chat dialog. A draft never changes it. After a save that
  changed it, a notice says that the pictures already made stay, and **Vai all'avatar** opens **Aspetto** at the avatar
  tools. A local draft from before the choice is read as anime.
- **Tags of the look** (P28.1, [ADR 0110](decisions/0110-tags-that-follow-the-written-look.md)). A draft fills the tags of
  **Aspetto** too. When its result has a `tags_error`, a note says that they are missing and **Riprova i tag** asks for
  them alone (`POST /characters/drafts/tags`): the answer changes **Aspetto** and leaves the rest of the form, and it is
  dropped when the user changed the look meanwhile. After a create or a save, the screen reads the `tags_job` of the
  answer every second and says that the model is working, then that the tags are in (**versione N**) or that the model
  could not write them. New tags fill the form when it has no unsaved change. Otherwise the form stays as it is, and the
  next save keeps them, because it sends the version the form was filled from (`base_version`). The create and the save
  send the job that wrote the tags in the form (`draft_job_id`), which the local draft remembers too. A portrait writes
  the tags that are missing, so its job takes that place when it ends.
- **Colours in a photo** (P26.5, [ADR 0105](decisions/0105-the-words-of-a-photograph.md)). With **Realistico**, a hair
  colour that nobody is born with has the note **In una foto questo colore sembra una tinta.** under its choice, and an eye
  colour the note about contact lenses. Nothing is refused.
- **Not delivered, so no control is drawn for it:** the counter of how many examples enter the prompt, the first-chunk warning of
  **Prompt persistente** (the prompt builder arrives with P05, so the text is the plain list of the chosen tags). The
  new-chat dialog and, since P13.10, the characters list link to the Creator.
- **Tests:** `card-rules.spec.ts`, `card-form.spec.ts`, `character-creator-screen.spec.ts` and `portrait-draft.spec.ts`
  (unit), and `tests/e2e/specs/character-creator.spec.mjs` (T-CHR-13, T-CHR-19); see
  [Testing](testing.md#character-creator). The look from a picture (T-CHR-25) has `look-reading.spec.ts`,
  `look-face.spec.ts`, `look-from-picture.spec.ts`, cases in `character-creator-screen.spec.ts` and
  `tests/e2e/specs/look-from-picture.spec.mjs`, which [passed on
  2026-12-26](verification/2026-12-26-look-from-a-picture.md). The card of another application (T-CHR-30) has
  `ai-card.model.spec.ts`, `ai-card-start.spec.ts`, `ai-card-panel.spec.ts`, `ai-card-outcome.spec.ts`,
  `ai-card-extras.spec.ts`, `ai-card-saved.spec.ts`, cases in `character-creator-screen.spec.ts` and
  `tests/e2e/specs/ai-card.spec.mjs`, which wait for GitHub.

Import and export, in the Creator's header (`card-actions.ts`). Delivered in P10.6 with the Character Cards, and
reduced to Lyrveil's own format on 2026-12-17 by
[ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) (P20.1,
[Exchange format](character-system.md#exchange-format)):

- **Importa un personaggio** (the file input `character-import-file`) takes a `.lyrveil-character.json` file or a
  `.lyrveil.png` [character picture](character-system.md#the-character-picture) through `importCharacterFile`
  (`character-import.ts`). The browser does not check the file type: every file goes to `POST /characters/import`,
  which tells the two apart by the PNG signature, so a renamed picture still imports. The new character opens in the
  Creator at once, at `/characters/<id>/edit`. A refusal shows the server's Italian `detail`, or the catalog text of
  its code.
- **The character card of another application** given there (`422 CHARACTER_CARD`, P32.3) leads to `/characters/new`.
  `CharactersStore` holds the file (`offerAiCard`) until the Creator takes it, reads it at the opening question and
  puts the focus on it. The Creator watches for it, because from `/characters/new` to itself the router does nothing: a
  card that was being written stops, and the form stays behind the question. When the user stays on another page with
  unsaved changes, the file is forgotten.
- **Reload on a new id.** Angular reuses the Creator between `/characters/a/edit` and `/characters/b/edit`, and an
  import from an edit screen lands on that pattern, so the Creator loads again whenever its `id` route input changes.
- **Esporta come immagine** (when a character is stored) saves the character picture, the PNG of the primary avatar
  with the character and its other images inside (`format=png`, `include_assets=true`). A character with no primary
  avatar gets the server's `409` reason: the error interceptor of `core/api/providers.ts` reads the body of a failed
  download, so a download error carries the server's `detail` too.
- **Esporta come file JSON** saves the `.lyrveil-character.json` file with all its images.
- The files are read as blobs and saved with the browser's own download (`core/files/downloaded-file.ts`).
- **Removed** with the Character Cards: the import preview, the `/characters/import/:importId` screen, the **dalla
  card** marks, **Struttura con il modello**, **Crea gli scenari dai saluti**, the export panel with its scenarios and
  card formats, and **Scarica la card originale**.
- **Tests:** `card-actions.spec.ts` and `character-import.spec.ts` (unit), and `tests/e2e/specs/character-file.spec.mjs`
  (T-CHR-15: both exports, the picture imported again with one primary avatar, the `409` reason, a foreign file
  refused) and `characters.spec.mjs` (a JSON file through **Importa un personaggio**); see
  [Testing](testing.md#character-creator). The browser spec of the card import, `tests/e2e/specs/card-import.spec.mjs`
  (T-CRD-09), was deleted with it.

Since P13.10 the characters list has **Importa un personaggio** too, through the same `importCharacterFile`. The
profile has no export action of its own: the Creator's are the way out.

### 4. Character Profile

Avatar and variants, identity summary, personality, communication examples, conversation list, **Nuova conversazione**, **Modifica**, **Memoria**, version history with compare and restore, proposals for the profile, duplicate, archive and purge. A clear note states that the character
is simulated.

Since P13.11 the profile uses the global primitives (`ob-btn` and `ob-input`), with its layout and behavior unchanged.

Delivered in P03.2b (`character-profile-screen.*`, route `/characters/:id`):

- **Content.** The identity summary (age, how it speaks of itself, language, and the written fields that are not empty),
  the traits with their lock, the example exchanges, the character's active conversations (a link each) and a note that the
  character is simulated. A route change to another id, as after **Duplica**, loads that character in the same component.
- **Actions.** **Nuova conversazione** starts a chat and opens it (disabled while archived). **Modifica** opens the Creator.
  **Duplica** creates "<name> (copia)" and opens it with a notice that conversations and memories were not copied.
  **Archivia** and **Rimuovi dall'archivio** switch the status and show a note while archived. **Elimina
  definitivamente** opens the confirmation of the characters list (**Eliminare ‹nome completo›?**, **Annulla** and
  **Elimina**; see [Characters list](#characters-list), **Delete**): no preview and no name to type. After the purge the
  screen goes to `/characters`. A refusal shows the server's `detail` in the dialog and changes nothing. One action runs
  at a time.
- **Voce** (P24.9, `lyr-character-voice`, `character-voice.ts`,
  [ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). It reads
  `GET /characters/{id}/voice` and `GET /voice`, again when the card has a new version, and shows the three voices that
  suit the character best, plus the one it has and the one chosen now; **Mostra tutte le voci** shows all ten. Each has
  a name ("Voce femminile 2": the number is the one of the model), how it sounds, what it has in common with the card
  and which characters already use it. A line above says that the character has none yet, that the rules chose it, or
  that the user did.
  - **Ascolta** plays one sentence made for that voice at the chosen speed, and keeps it while the page is open. It uses
    the app's one player, so a note of a chat stops. The last voice asked for is the one that is heard, and leaving the
    page ends it. Without the speech model the buttons are not drawn, and a note leads to **Modelli AI**: a voice can be
    chosen all the same.
  - **Velocità** is **Lenta**, **Normale** or **Svelta** (0.9, 1 and 1.1). A speed of the rules, such as 0.96, shows as
    the nearest of the three and is sent only when the user touches the menu, so choosing a voice does not round it.
  - **Salva la voce** is `aria-disabled` while nothing changed. The choice counts from the next spoken message: the ones
    already received keep their sound. A refusal shows the server's `detail` and keeps the choice.
- **Versions.** The list shows each version with its number, the "Attuale" pill, the actor (Modifica, Ripristino,
  Duplicazione, Importazione, Proposta), the summary and the time. Every version but the current one has **Confronta**,
  which shows a table of the fields that differ from the current version (Italian field names from the Creator's
  labels, `version-diff.ts`), and **Ripristina**, which adds a new version and reads the character again.
- **Avatar tools** (`avatar-tools.ts`, also in the Creator's **Aspetto** tab for a saved character): the drawing of an
  avatar first, then file choice with a preview before sending, crop of a variant by size and position sliders (a new 512 x 512 variant; the original stays),
  variant list and **Rendi principale**. Errors show the catalog text of the code. The conversation list shows the
  primary avatar. Since P22.4 every variant but the primary one has **Elimina**, with a confirmation under it: an
  uploaded image or a crop goes for good, an image that Lyrveil drew stays in **Immagini**. The server refuses to delete
  the primary avatar, so a note says to make another variant the main one first. A refusal shows its error and reads
  the list again. Tests: `avatar-tools.spec.ts` and `avatar.spec.mjs`.
- **Memoria** opens the [Memory Studio](#5-character-memory-studio) of the character.
- **Not delivered, so no control is drawn for it:** generating images other than the avatar (profile image, scenes,
  variants, the gallery: P05.6). The proposals for the profile are the tab **Proposte** of the
  [Memory Studio](#5-character-memory-studio) (P21.8). Avatar generation is described under screen 2.
- **Tests:** `character-profile-screen.spec.ts`, `character-voice.spec.ts` (T-VOC-12),
  `delete-character-dialog.spec.ts` and `version-diff.spec.ts` (unit),
  and `tests/e2e/specs/character-profile.spec.mjs` (T-CHR-04, T-CHR-08). The end-to-end spec, with the
  purge steps of the single confirmation, [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).

### 5. Character Memory Studio

Since P13.11 the Memory Studio uses the global primitives (`ob-btn`, `ob-input`, `ob-textarea`, `ob-select`, `ob-chip`, `ob-card`), with its layout and behavior unchanged: its tabs still wrap onto more lines, so every tab stays in view on a phone.

Tabs:

| Tab | Content |
| --- | --- |
| **Ricordi** | Categories, search, filters (conversation, kind, provenance, status, locked). Each card shows content, a provenance pill, importance, date and source messages with a link. Actions: edit, delete, lock, confirm, share, history. |
| **Conflitti** | The memories that contradict each other, together, with their sources. Action: tick the true ones, or say that none is. Without a choice they stay uncertain. |
| **Eventi** | Episode timeline with links between episodes. |
| **Rapporto** | Narrative description first, then change history with reasons. Numbers are in an advanced section with an explicit label. |
| **Riassunti** | Checkpoints with ranges, status and version. |
| **Proposte** | `identity_candidate` memories, with "Applica al profilo" and "Ignora". |
| **Diagnostica** | Visible only when diagnostic mode is on. For a chosen reply it shows blocks, tokens, memories with score parts, and summaries. |

Delivered in P04.9a (`features/memory/`): the route `/characters/:id/memory` loads `memory-studio-screen.ts`, and the
profile's **Memoria** link goes to it. Six tabs are drawn, **Ricordi**, **Conflitti** (since P21.7), **Eventi**,
**Rapporto**, **Riassunti** and **Proposte** (since P21.8), and **Diagnostica** while diagnostic mode is on (P04.9b,
below). A **Conversazione** choice at the top limits the memories, conflicts, events and proposals to one chat (the
`conversation` query parameter chooses it on entry); **Rapporto** and **Riassunti** need one chat and say so
otherwise. Since P33.6 it also has the groups that the character has left (`include_past=true`), marked **non è più nel
gruppo**, because it still has its memories of them ([ADR 0120](decisions/0120-larger-groups.md)). The state lives in
`memory-store.ts`; every action calls the REST API and reads the list again.

- **Ricordi.** Search (debounced 250 ms, by stem) and the filters **Stato** (default **In uso**, active and uncertain),
  **Tipo**, **Origine** and **Blocco**; pages of 50 with **Mostra altri ricordi**. A card shows the text, pills for the
  kind, origin and any state other than active (**Incerto**, **Sostituito**, **Scaduto**, **Da rivalutare**), **Bloccato**,
  **Da rivedere** and **Temporaneo**, then the importance, the confidence in percent, the number of source messages and the
  time of the last change. A memory in an unresolved contradiction (`uncertain` with a conflict group) also says so in a
  note. **Modifica** opens the text (1 to 280 characters) and the importance in place; **Blocca**/**Sblocca**;
  **Conferma** for an active memory that is not confirmed; **Risolvi** for an uncertain one, which opens **Conflitti**
  with the focus on it. A proposal for the profile has neither: it has **Vai alle proposte**, which opens **Proposte**
  with the focus on it, and once applied the pill **Applicata al profilo**. **Elimina** asks for an inline confirmation
  first.
  **Fonti e cronologia** opens, under the card, the source messages (number, the start of the text read, a flag when the
  message was changed or deleted, and a link to the chat), the memories it contradicts, and its history from the
  revisions (version, who, why, when, and the text it had). A refused action shows the server's reason and changes
  nothing. The `memory` query parameter (P25.15) lists one memory alone, also one no prompt uses any more, until
  **Mostra tutti i ricordi** or a memory added by hand. Not drawn: **Condividi** (sharing is the switch **Memoria condivisa** of each chat, [ADR
  0079](decisions/0079-chats-that-share-their-memories.md)).
  **Aggiungi ricordo** (P21.13), over the list, writes a memory of the chosen chat by hand; with **Tutte le
  conversazioni** at the top it is disabled, and a line says to choose a chat first. The form has the text and the
  importance as **Modifica** has them, and **Tipo di ricordo** without the proposals for the profile. It says that the
  memory is a certain fact for the character, and advises a sentence that names who it is about, because the prompt
  shows the text as it is. Only one form is open at a time, so **Modifica** closes this one, and choosing another chat
  keeps what was written. When the memory is saved the form closes, the list is read again, the focus goes back to
  **Aggiungi ricordo**, and a line, also said in the live region, says that the filters or the search can hide the new
  memory. After a refusal the text has the focus again.
- **Conflitti** (P21.7, [ADR 0080](decisions/0080-the-user-settles-a-contradiction.md)). One card for each contradiction,
  oldest first, with its memories one under the other: text, pills, confidence, time of the last change and source
  messages as in **Ricordi**. Each memory has a checkbox, and **Conferma la scelta** is active when at least one is
  ticked; a line above says that the others become **Smentito** and no longer reach the character. **Nessuno è vero**
  refutes them all. A memory alone in its doubt has **È vero** and **Non è vero**. **Nessuno è vero** and **Non è vero**
  ask for an inline confirmation. After a choice the lists are read again, the live region says **Scelta salvata.** and
  the focus goes to the title of the tab. When the memories changed meanwhile, the server's reason is shown over the new
  contradiction, with nothing ticked; after any refusal the focus goes to the first memory of that contradiction, or to
  the title when it is gone. There is no button to leave a contradiction as it is.
- **Eventi.** The character's episodes, newest first, with the date, participants, importance, links to other episodes
  (**Ha causato**, **Causato da**, **Viene dopo**, **È seguito da**, **Collegato a**) and source messages.
- **Rapporto.** The description in words first (the narrative, or the four bands), then expectations, limits, mood,
  topic, open threads, goals, changes of the story and recent events when they exist, then the change log with each
  reason, kind and source messages. The four numbers are in a `details` section labeled **Valori numerici (avanzato)**.
  A chat whose state was never written says so. Corrections are not drawn (the route is not delivered). In a group
  (P23.11) it is the relationship of this character, and **Aggiungi ricordo** writes for this one alone.
- **Riassunti.** Every checkpoint, oldest range first: message range, level, version, status, text, its lists (events,
  decisions, relationship changes, open questions, key facts) and the messages it rests on.
- **Proposte** (P21.8, [ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md)). One card for each memory that
  asks to change the character, newest first, with its text, pills and source messages, and the form `proposal-form.ts`:
  **Campo della scheda**, on the suggested field or on **Scegli un campo**, with the locked fields disabled and marked;
  **Nuovo valore**, with the text of the card now under it; and **Usa anche nelle foto**, on, only for the suggested
  field when it has a tag. A description starts from the text of the card with the new one after it, and a line under it
  asks the user to remove what no longer holds, because the replies read this text
  ([ADR 0082](decisions/0082-the-character-knows-its-looks.md)). Choosing another field fills the text again.
  **Applica al profilo** needs a field that is not locked and a text. **Apri la
  scheda** goes to the Creator. **Ignora** asks for an inline confirmation and deletes the memory. After either one the
  lists are read again, the title of the tab gets the focus, and a line under it, also said in the live region, gives
  the outcome: the version of the card, that the card said so already, or that the proposal was ignored. A refusal shows
  the server's reason in the card of its proposal, or over the list when that card is gone; when the card of the
  character changed meanwhile the form shows its new text. A line above says that nothing changes before the user
  applies it and that the card is one for all the chats.
- **Diagnostica** (P04.9b). The tab is drawn only while `app.diagnostic_mode` is on, read from `GET /settings` when the
  screen opens (off when the read fails); with the mode off no control or request for it exists. It needs one chosen
  conversation. A **Risposta** choice lists the replies of that chat that have a stored assembly, newest first, each
  with its message number and the start of its text. For the chosen reply the tab shows the tokens of the prompt
  against the window; **Come è stata scritta** (P25.12: the loaded model, the prompt format, the sampler values, the
  tokens written, their speed and the times); the **Budget** (window, space reserved for the reply, safety margin, space for the prompt,
  targets for memories and summaries); the tokens of each block; the active corrective notes, the reductions applied
  and any uncovered message ranges; every memory in the prompt with its text now (or that it was deleted since), its
  label, score, **Dalla chat «…»** when it was learned in another chat (P21.6), and the nine parts of the score in a
  `details`; a fact of the user's profile says **Nel profilo dell'utente** and has no score (P25.4), and a memory with
  the user's own words says **Con le parole dell'utente** (P25.5);
  the summaries used; and **Testo completo del prompt**
  in a `details`, which says so when the text was not kept. The store is `memory-store.ts` (`diagnosticMode`,
  `replies`, `diagnostics`), the data comes from `GET /conversations/{id}/diagnostics` and
  `GET /messages/{id}/diagnostics` ([API](api.md#messages)). The switch for the mode is **Modalità diagnostica** on the
  [settings hub](#8-general-settings) (P13.5). Not drawn: the link per reply in the conversation's details.
- **Tests:** `memory-store.spec.ts` and `memory-studio-screen.spec.ts` (unit), and `tests/e2e/specs/memory-studio.spec.mjs`
  (memories written by hand: list, filter, search, edit with a new revision, lock, delete, and the empty states; and the
  diagnostic mode: off by default, then the assembly of one reply; since P21.13 also the form of a new memory). The
  end-to-end spec was written but not run in this change; the fake runtime never produces extraction output, so sources,
  events, state changes, summaries and a contradiction are covered by the backend integration test (T-MEM-08, T-MEM-11,
  T-MEM-26) and the unit specs. The specs of **Conflitti**, of **Proposte** (`proposal-form.spec.ts` too) and
  of **Aggiungi ricordo** [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).

### 6. Gallery

Grid of thumbnails with virtual scrolling. Filters by character, conversation, purpose and date. The lightbox has metadata (prompt, scene, outfit, aspect, seed, steps, CFG, model, workflow), regenerate with advanced options, a link to the source message, delete and save-as-avatar. The advanced options refuse `embedding:` and weights outside 0.5 to 1.5 with an Italian explanation.

Delivered in P05.6 (`features/gallery/`): the route `/gallery` loads `gallery-screen.ts`. The grid shows thumbnails only
(`/media/images/{id}/thumbnail`, loaded lazily by the browser, with `content-visibility: auto` on each cell), 24 per page,
and **Carica altre** requests the next page by the opaque cursor of `GET /images`. The filters are **Personaggio** and
**Tipo** (the purpose). A thumbnail opens the lightbox, a modal `<dialog>` that closes with Escape: the original, the
character, purpose, request, final prompts, aspect and size, seed, steps, CFG, profile and preset, and workflow; a link to
the source chat; **Rigenera** with **Mantieni il seed** (`POST /images/{id}/regenerate`, a new variant in the source chat,
offered only for an image that has a chat); and **Elimina** with an inline confirmation. The files are read from
`data/media`, so the gallery works with ComfyUI off. A character's primary avatar cannot be deleted (`409`, with the
reason on screen).

Since P13.11 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)) the screen is titled **Immagini** and is an `.ob-page`:
the filters are `ob-field`s with visible labels, and the grid is five columns of square tiles (four under 900 px, three
under 640 px). The lightbox covers the viewport: a top bar with the character's avatar and name, the date and the type
(**Conversazione**, **Avatar**), **Rigenera** (only for an image of a chat), **Elimina** and **Chiudi**; the original in
the middle with **Immagine precedente** and **Immagine successiva**; and below it the request, **Vai alla
conversazione** with **Mantieni il seed**, and a native `<details>` **Dettagli tecnici** that folds the prompts, aspect
and size, seed, steps, CFG, profile and preset, and workflow, the values the API returns and nothing else. **Elimina**
opens a confirmation bar and moves the focus to its **Annulla**. Under 640 px the lightbox's actions are 44 px icon
buttons whose words stay their accessible names. The `character` input (`/characters/:id/gallery`) is kept.
Since P25.14 the lightbox is `lyr-photo-viewer`, the viewer of a chat's photos ([screen 2](#2-conversation)), with the
actions and the text of the gallery inside it. It has **Salva** too, and a tap on the photo or the back button of a phone
closes it. The query `image` opens one image, also one that is not among the loaded ones; when it is gone the screen says so
above the grid.
Not delivered: the conversation and date filters (the route takes `conversation_id`, the screen does not offer it),
virtual scrolling (paging plus lazy thumbnails instead, [ADR 0043](decisions/0043-windowed-message-list-without-cdk-virtual-scroll.md)), the advanced regenerate dialog with editable prompts, and
save-as-avatar (an avatar is chosen from the profile's avatar tools).
- **A gallery of 1,000 images (P08.4):** no change to the screen. The second test of `tests/e2e/specs/performance.spec.mjs`
  loads all 42 pages of 24 over a Playwright fake (`tests/e2e/support/images.mjs`) without scrolling, and checks that the
  browser fetched far fewer than 1,000 thumbnails and no original, then that scrolling to the end fetches the last ones
  (passed in the P08 exit: 15 thumbnails fetched at the top and 55 at the end, [evidence](verification/2026-11-10-p08-exit.md)).
- **Tests:** `gallery-store.spec.ts` and, since P13.11, `gallery-screen.spec.ts` (unit), and
  `tests/e2e/specs/gallery.spec.mjs`. The end-to-end spec drives the real screen over a Playwright fake of the image
  routes, because the number of images the Compose test project draws since P05.7 depends on the earlier specs and the
  mode switch's timing; the real routes, rows and files are covered by
  `test_the_gallery_pages_filters_serves_thumbnails_and_deletes`. The specs were written but not run in P05.6, the
  change that added them; the end-to-end spec ran and passed in the P08 exit, again in P13.9 and P13.11, and in the
  full `e2e` level of P13.12 ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md)).

### 7. Scenarios

List with search, edit form (title, description, setting, opening message, optional character, persona, language) and archive. **Inizia conversazione** opens the new chat picker. A note says that existing conversations keep their copy.

Delivered in P03.7a (`features/scenarios/`): the route `/scenarios` loads `scenarios-screen.ts`. **Nuovo scenario** opens
the form above the list (the title is required; a refusal of the server, such as a text about a minor, stays on the form
with its reason); each card has **Inizia conversazione** (an active scenario only), **Modifica**, **Archivia** or
**Ripristina**, and **Elimina** with an inline confirmation. Search (debounced 250 ms, over `GET /scenarios?q=`) and the
**Attivi** and **Archiviati** tabs work as on the chat list. **Inizia conversazione** goes to `/chats?scenario=<id>`, where
the list opens the new chat picker with that scenario chosen (and its character, when the scenario is for one) and then
drops the parameter. The picker has a **Scenario** choice with the scenarios the chosen character can use. Since
P13.9 the **Chat** tab of the conversation's details names the chat's scenario; its text is not shown there.

Since P13.11 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)) the screen is an `.ob-page` with a grid of `ob-card`s:
a card shows the character's avatar (or a group icon for a scenario open to every character), the title, the
character and language, the setting in an inset, an excerpt of the description and its actions. The form is an
`ob-card` with the `ob-field` primitives. Under 640 px **Nuovo scenario** is a floating button above the bottom bar,
and `lyr-stories-switch` (`core/shell/stories-switch.ts`) sits under the title: a navigation named **Storie** with
**Scenari** and **Mondi**, the two real destinations of the bottom bar's **Storie** item, the current one marked
`aria-current="page"`. Wider layouts list both in the navigation, so the switch is hidden there.

Since P31.2 the form has **Persona**: **Quella predefinita** or one of the active personas, which the new chat picker
then finds already chosen. A scenario that names an archived persona shows **Persona archiviata** and keeps it until
another one is chosen; when the personas cannot be read the choice is left out and a save sends back the persona that
was there. A card shows the names of the character and of the persona in place of `{{char}}` and `{{user}}`; the form
keeps the two, and its hint says what they are. The hint of **Messaggio iniziale** asks for a message written from the
phone ([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)). Tests: `scenarios-screen.spec.ts`.

Since P31.4 the form of a new scenario ends with **Mondi**, the same chips as in the new-chat picker
([Worlds and lore](#11-worlds-and-lore-partly-built)), and creates it with the worlds pressed. The form of a scenario
that exists has **Mondi collegati** under it instead, whose controls act at once. Tests: T-LOR-11 in
`scenarios-screen.spec.ts`, `scenarios-store.spec.ts` and `scenarios.spec.mjs`.

Since P31.6 a card has **Duplica** after **Modifica**: "<title> (copia)", with the same worlds, comes first under
**Attivi**, also when the original is in **Archiviati**, and its title is announced. A refused copy shows the server's
reason above the list. Tests: T-LOR-13 in the same three files.

Written in P31.7 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)), the form of a new or a saved scenario
opens with **Fallo scrivere al modello**, the `lyr-story-writer` of [Worlds and lore](#11-worlds-and-lore-partly-built):

- **Scrivi i campi vuoti** sends the description with the four texts of the form and the chosen character to `POST
  /scenarios/drafts`. The button is off with nothing to start from, neither a description nor a text, and when no field
  is empty: the hint then says to clear the one to write again.
- The texts are asked in the language of the scenario, else in that of its character, else in that of the interface.
- An answer fills the fields that are still empty when it arrives, so a text typed while the model wrote stays. A line
  names the filled fields and takes the focus, unless the user is writing elsewhere.
- Until **Salva scenario**, the texts exist only in the form. Leaving the screen, **Annulla**, another scenario and a
  reload ask first (`leave-guard.ts`, `core/shell/unload-warning.ts`). **Nuovo scenario** on an open form of a new one
  keeps what is there and goes to its title.
- Tests: T-LOR-17 in `story-writer.spec.ts`, `scenarios-screen.spec.ts` and `scenarios.spec.mjs`.

### 8. General settings

Display name, **Come rivolgersi a te** (**Al femminile**, **Al maschile** or **Non indicato**), time zone view, interface language (`it` in 1.0), default language for new characters, first-start notice, global proactive switch, image auto-detect, contextual images, diagnostic mode, and links to the other sections.

From P11 the display name and **Come rivolgersi a te** move to the default persona, and this screen links to
**Le tue persone**.

Delivered in P13.5 (`features/settings/`, [ADR 0057](decisions/0057-obsidian-bloom-2.md)): the route `/settings` loads
`settings-screen.ts`, the settings hub, laid out as a settings list with the global `ob-*` rows, icon tiles and switch.

- A card shows the default persona, read from `GET /personas` (there is always exactly one): its initial in a 64 px
  `ob-avatar`, its name, **Predefinita**, and how the characters address the user ("Si rivolgono a te al maschile",
  "al femminile", or "Come rivolgersi a te: non indicato"). Below it, **Le tue persone** links to `/settings/personas`.
  A failed read says so with **Riprova**.
- **Generali**: **Lingua dell'interfaccia**, a menu with **Italiano** and **English** for this browser (since P14.1,
  [ADR 0059](decisions/0059-italian-and-english-interface.md)): a change stores it and reloads the app in it, and a
  browser that refuses to store it leaves the language as it was with an alert; since P25.17 **Dimensione dei messaggi**,
  a menu with **Piccola**, **Normale**, **Grande** and **Molto grande** and a sample message under it, also for this
  browser (`core/shell/text-size.ts`): it applies at once to the bubbles, the editor of a message and the composer
  ([Typography](design-system.md#typography)), before the first screen at the next start, and a chat measures its rows
  when it opens, so a long one ([ADR 0043](decisions/0043-windowed-message-list-without-cdk-virtual-scroll.md)) holds no
  height of another size; since P34 **Effetti sonori**, a switch for this browser too, on at first ([Sound](#sound)),
  and under it while it is on **Volume degli effetti** (**Basso**, **Normale**, **Alto**) and **Prova i suoni**, which
  plays the sounds of a message that goes and of one that comes. Switching them on and a new volume play the same
  sample; the **Tempo reale** switch,
  `chat.real_time`, on by default ([ADR 0061](decisions/0061-real-time-on-by-default.md)); since P07.7 the
  **Messaggi spontanei** switch, `proactive.enabled`, off by default, and under it while it is on **Massimo al giorno**,
  1 to 24, `proactive.max_per_day_global` ([ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md));
  and the **Modalità diagnostica** switch, `app.diagnostic_mode`. From **Tempo reale** on they are keys of
  `PATCH /settings`.
  `AppSettingsStore`
  (`app-settings-store.ts`) reads `GET /settings`; a change shows at once, the switch is `aria-disabled` and refuses
  another change until the server answers (never natively disabled then, so the keyboard focus stays on it), and a
  refusal puts the switch back with the reason in an alert. While the settings cannot be read the switch is disabled
  and **Riprova** reads them again.
- Since P24.1 **Generali** ends with **Microfono dal telefono**, the link to `/settings/phone`.
- **Messaggi vocali** (P24.9): the switch of the voice messages, `voice.enabled`, on by default, and **Risposte vocali dei
  personaggi**, `voice.replies`: **Mai**, **Dopo un vocale** (the default) or **Ogni tanto**, with a line that says what
  the chosen one does. A refused change shows its reason in the group it belongs to. Under them **Modelli per i vocali**
  leads to **Modelli AI** and says how the two speech models are (`speech-status.ts`): ready, the one that is missing,
  or that the files are there and the speech service does not answer. It joins `GET /voice` with the catalog of
  `ModelDownloadsStore`, which the hub holds while it is open, and asks again when one of the two models arrives.
- **Intelligenza artificiale**: **Modelli AI** (`/settings/models`) with the display names of the active text and image
  profiles from `GET /settings/models`, and **Risorse AI** (`/settings/resources`) with "Tutto in locale · scheda video
  5,2 di 12 GB", the card's memory in GB from `ResourcesStore`, which the hub holds while it is open.
- **Dati**: **Dati e backup** links to `/settings/data`, "Fai un backup e vedi quelli conservati" (P22.7).
- From 960 px of content the groups sit in two columns; the DOM keeps the reading order.

Not drawn, because no API exists for them yet (ADR 0057, Deviations): the time zone, the default language of new
characters, the first-start notice and an Info
section. Since P13.6 the hub is the way to **Modelli AI**, **Risorse AI** and **Le tue persone**; the main navigation
no longer links to them.

Since P22.3 **Generali** also has **Foto su richiesta**, `images.auto_detect_requests`, on by default. It works like the
other switches. Its text says what turning it off leaves: the character answers in words only, also when **Chiedi una
foto** wrote the message, and **Rigenera** in **Immagini** still draws. Until P25.8 the English text added that only
Italian requests are recognized; English ones are too since then
([ADR 0099](decisions/0099-the-written-language-is-told-and-the-user-decides.md)).

Since P30 **Foto proposte dal personaggio** follows it, `images.contextual_enabled`, off by default
([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)). Its text says that the character offers a photo now
and then, only in a chat with one character, and that nothing is drawn before a yes. Each switch
works without the other, but with **Foto su richiesta** off only **Sì** takes the offer: a message that asks for the
photo gets an answer in words, and the card stays.

**Tests:** `app-settings-store.spec.ts` and `settings-screen.spec.ts` (unit), `app.routes.spec.ts` (the hub at
`/settings`, the Dati screen at `/settings/data`), and `/settings` in `accessibility.spec.mjs`,
`responsive.spec.mjs`, for **Messaggi spontanei** `proactive.spec.mjs`, for **Foto proposte dal personaggio**
`photo-proposal.spec.mjs`, and for **Effetti sonori** `sounds.spec.mjs` (T-SND-04).

**Microfono dal telefono**, `/settings/phone` (P24.1, [ADR 0093](decisions/0093-https-on-the-home-network.md)), is
`phone-screen.ts` over `GET /api/v1/lan`.

- **Stato** says whether HTTPS is off and whether the certificate is ready, about to end, ended, for another address or
  missing. It shows the address to open, the SHA-256 fingerprint to compare with the phone, the last day, and under
  **Su questo dispositivo** whether this page is a secure context, where a browser gives the microphone. Unless the
  certificate is ready it shows the command to run on the computer, `scripts\lyrveil.cmd phone`, with a copy button.
  **Controlla di nuovo** reads the state again and keeps the page on screen meanwhile, also when the read fails.
- While the certificate can serve, five more cards follow: **Il certificato**, with the HTTP address where a phone
  downloads it and a plain link, **Scarica il certificato**, for a page opened on the phone; the numbered steps for
  **iPhone e iPad** and for **Android**; **Il link di abbinamento**, with the command that copies it, because the app
  never knows the key; and **Se non funziona**.
- The backend knows the settings and the certificate, not whether `lyrveil-https` runs or whether the phone reaches it.
  The page does not say that the address works, and the last card names the command that repairs it.
- The link has no `download` attribute and no route of the app: Safari must receive the certificate itself to offer to
  install it.
- The steps are short here; the guide with the reason of each step and what to check is in
  [Operations](operations.md#4-turn-on-the-microphone).

**Tests:** `phone-screen.spec.ts` (unit), `lan-https.spec.mjs` (the page shows the certificate that a phone downloads, on
the three addresses), and `/settings/phone` in `accessibility.spec.mjs`, `responsive.spec.mjs` and `phone.spec.mjs`.

### 9. Model settings

Two lists, **Modello di testo** and **Modello per immagini**, show every [profile](models.md) with its short purpose,
size, license, tier and state: **Pronto**, **File non valido** or **Da scaricare**. A text profile that passed the
quality protocols also shows **Qualità verificata**, which links to a short summary of its results. A missing profile has
**Scarica**, which downloads it from the app. Profiles above the machine's tier are listed but disabled, with the memory
they need. Choosing a text profile shows **Applica ora**, which reloads the model after the running reply.

Below the lists: **Qualità immagini** (**Alta** or **Rapida**), and **Aggiungi file locale** for a custom profile,
marked **non verificato**.

Advanced values, per active profile: context, GPU layers, batch, experts in RAM (`MOE_CPU_LAYERS`, for
mixture-of-experts profiles only), temperature and other sampler values, reply length, DRY. Image: default steps, CFG,
sampler, scheduler, CLIP skip, second-pass scale, `denoise` and steps, and seed policy default. Each field shows its
default, and **Ripristina predefiniti** restores them. A note marks values applied at the next load.

Delivered in P06.6b (`features/models/`): the route `/settings/models` loads `model-settings-screen.ts`, over
`GET /settings/models`. **Modello di testo** and **Modello per immagini** list every catalog profile and every
registered custom file with its size in GB, licence, minimum tier (**Completo** or **Ridotto**) and state (**Verificato**,
**Dimensione errata**, **Da scaricare**); the active one is marked **In uso**, a custom one **non verificato**, and a
text profile with `quality_evidence` **Qualità verificata** (a badge only: the evidence is a repository file the
application does not serve). A profile whose file is not verified is downloaded from its row (since P27.4, below).
A text profile above the machine's tier shows the memory it needs (20 GB for **Completo**) and its **Usa questo modello**
button is disabled, as it is for a profile whose file is missing. **Usa questo modello** sends `PATCH /settings/models`;
a refusal (`MODEL_PROFILE_UNAVAILABLE`) shows the server's reason and changes nothing. After a choice, **Applica ora**
sends `POST /settings/models/apply` and the screen follows the reload job with `GET /jobs/{id}` every second, since the
backend publishes no `job.updated` event yet: **In coda** while the running reply finishes, **Sto ricaricando il
modello…**, then **Ricarica avviata: il nuovo modello si sta caricando.** or the failure in the server's words.
**Aggiungi file locale** lists the files of the model folders that no profile names, takes a prompt format for a text
file, and sends `POST /settings/models/custom`; the hash job is followed the same way and the lists reload when it
completes. **Rimuovi** (with a confirmation) removes a custom registration and never the file. The navigation links to
**Modelli** and **Risorse AI**. Not delivered: the short purpose of each profile (the catalog has none), the advanced
values with **Ripristina predefiniti**, and the link from **Qualità verificata** to a summary; the backend has no route
for the first two.

Since P13.11 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)) the screen is titled **Modelli AI**. Each kind is a
column (side by side from 1100 px) that opens with a card of the profile in use: **In uso**, the runtime's state in
words with its status dot (`runtimeStatus` of `core/shell/runtime-status.ts`, over the reference-counted
`ResourcesStore`, which the screen acquires while open), the name, the size and, for text, the context of the loaded
model when `GET /system/resources` reports that profile loaded. The profiles follow as rows; a profile that is
not in use has **Usa**, a short button whose accessible name stays **Usa questo modello** and whose description is the
profile's name, so its behavior is unchanged (`PATCH /settings/models`, then **Applica ora**). **Aggiungi file locale**
is an `ob-card` form. Under 640 px a back link **Torna alle impostazioni** leads to the hub. Not delivered: the VRAM
each model needs (no route reports it per profile).

Since P22.2 ([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)) the image column has the same **Usa** on
its rows, and under its card **Qualità immagini**: two chips, **Alta** and **Rapida**, with a line that says what the
chosen one gives and that **Rigenera** keeps the model and the quality of its image. Both send `PATCH
/settings/models` and hold from the next image, so **Applica ora** appears only after a text profile is chosen. While a
change is sent the chips fade, stay focusable and ignore a click. A reload or the registration of a file, whose job can
wait in the queue for minutes, does not stop them.
Since P26.4 ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)) there are three
lists: **Modello di testo**, **Modello per immagini anime** and **Modello per immagini realistiche**. Each image list has
its own profile in use and its own **Usa**, and holds only the profiles of its style. A line says that the realistic
model is downloaded only on request. While its file is missing, its card says **Scelto** in the place of **In uso** and
shows the state of the file. **Aggiungi file locale** asks **Stile delle immagini** for a checkpoint. **Qualità
immagini** holds for both styles.

Since P24.9 ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) **Modelli per i vocali**, under
the lists, has the two optional speech models of the catalog: what each is for, its size in megabytes, its license and
its state, with **Scarica** while its files are not there. There is one for each task, so nothing is chosen. The rows
come from the download overview, and a missing one does not warn, because nothing else needs it.
Since P29.3 ([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)) **Lettura delle immagini**, below it,
is the same list for the optional model that reads the look of a character in a picture. The template draws both from
one loop, a section for each optional kind that the overview has, and the license of each row is now a link to its text.
Its tests (T-MOD-11) [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md).

Since P27.4 ([ADR 0107](decisions/0107-download-models-from-the-app.md)) a model is downloaded from its row. The states
of a file are **Pronto**, **File non valido** and **Da scaricare**, and the command with **Copia il comando** is gone: it
stays in [Operations](operations.md). A catalog profile whose files are not there has **Scarica** (named **Scarica** and
the profile's name) in the place of **Usa**; one above the machine's tier keeps its disabled **Usa** and is not offered.
The default of the tier, and that of the realistic style, are marked **Consigliato**. A second choice has a line of its
own instead, from `model-note.ts` (P27.2): what its license allows, that it is slower, and that it was not tried on
this computer yet.

- **Scarica** opens `lyr-download-dialog`: **Scaricare da Internet?**, then for each model its name, the bytes that are
  still missing, its license with the link of the catalog, and one line of what the license forbids. That line comes from
  `model-license.ts`, which holds the summaries of [Licensing](licensing.md); a license without one says to read it. Below
  are the bytes to fetch and the space of Docker's disk that a download may use. Without the space **Accetto e scarico**
  does nothing and a line says why. Nothing is fetched and no license is recorded before that button.
- While a download is open, `lyr-model-download-card` stands above the lists: what happens in words, the percent, the
  bytes, the speed and the time left while they are known, each model when there are more, and the reason of a failure in
  the server's words. **Pausa** becomes **Riprendi** after a pause or an interruption and **Riprova** after a failure.
  **Annulla** asks once, because the unfinished files are deleted.
- The row of a model in the open download shows its part of it: **In attesa**, **In download 43%**, **Controllo il
  file…**, **In pausa**, **Interrotto**, **Non riuscito**, **Annullo…**. The other **Scarica** wait, stay focusable and
  point to the line that says why: one download is open at a time.
- `ModelDownloadsStore` holds the overview and the download for every view. It is reference-counted like
  `ResourcesStore`, follows the `model.download` event and never polls. When the file states of the download and of the
  settings differ, the screen reads the settings again, so a model that arrived can be chosen at once.

**Tests:** `model-settings-store.spec.ts`, `model-settings-screen.spec.ts`, `model-downloads-store.spec.ts`,
`download-dialog.spec.ts`, `model-download-card.spec.ts` and `model-license.spec.ts` (unit) and `models.spec.mjs` (e2e).

### 10. AI resources

State in words and code, VRAM gauge, memory and disk gauges, queue by class, job list with cancel and retry, tokens per second, recent transitions and preflight results. Values that are unavailable show as unknown. The screen has a "Riprova" action during `ERROR`.

Delivered in P06.6b (`features/resources/`): the route `/settings/resources` loads `resources-screen.ts`, over
`GET /system/resources` ([API](api.md#system)). It shows the GPU state in words and as its code (**Scheda video**), the
desired mode and a drain, a hold for VRAM with the free and the needed MiB, a **Memoria video (VRAM)** gauge with the
numbers of the whole card and its name, the **Coda** (queued and running jobs, in total and for text, images and jobs
without the GPU), and the **Modello attivo** with its **Livello di avvio** (A, B, C or CUSTOM, in words) and context.
It is live: the `gpu.state` event shows the new state at once and triggers a read after 250 ms, a `resync.required`
triggers a read, and a poll every 3 s keeps the card's memory current, because no event carries it. A part the backend
could not read shows **Non disponibile**. Since P13.5 `ResourcesStore` is reference-counted: each view that shows
resources calls `acquire` when it opens and `release` when it closes (this screen, the settings hub, and since P13.6
the shell's status block while the viewport is at least 640 px wide), the first holder starts the reads, the event
subscription and the poll, and the last release stops them, so closing one view never stops another's updates.
`core/shell/runtime-status.ts` says what a GPU state means for each runtime in words: **Pronto** (its model is loaded,
also while it works), **Si avvia…** (loading, or taking the card back), **In pausa** (the card holds the other model
or none), **Non risponde** (`ERROR`) and **Non disponibile** (no state or one the build does not know), each with a
status dot that repeats the word. Since P13.11 the screen is an `.ob-page` with `ob-card` panels and, under 640 px,
the back link **Torna alle impostazioni**. Not delivered: the memory and disk gauges, the job list with cancel and retry
(the list and retry routes are planned), tokens per second, recent transitions, preflight results and the **Riprova**
action during `ERROR` (the recover route is planned).

### 11. Worlds and lore (partly built)

Version 1.1, P12 ([ADR 0049](decisions/0049-worlds-and-lore-entries.md)). The list, the world editor and the own book
are built (P12.5a), and so are the links and the keyword test (P12.5b, below); the rest of the list is planned.

- **Mondi** (`/worlds`) lists worlds with search, the **Attivi** and **Archiviati** tabs, **Nuovo mondo** and
  **Importa mondo** (built in P22.5).
- A world (`/worlds/:id`) has its name, description, scan depth and budget; its entries with search and an
  **Attiva** switch; and its links to characters, scenarios and conversations.
- The entry form has **Titolo**, **Contenuto**, **Parole chiave**, **Parole secondarie**, **Parole escluse**,
  **Sempre attiva**, **Attiva**, **Priorità**, **Ordine**, **Maiuscole esatte** and **Nota**. It warns when an entry
  is too long to ever enter the prompt.
- **Prova le parole chiave** takes a pasted text and shows which entries would be active, with the key that matched or
  the reason they stayed inactive.
- The character profile opens the own book at `/characters/:id/lore` with the same editor.
- The scenario form and the conversation's details (the context panel until P13.9) get a **Mondi collegati** list (built
  in P12.5b; the details have **Mondi di questa chat** since P31.5).
- Diagnostic mode in the Memory Studio lists **Voci di lore** apart from the memories (built in P12.3): for each entry
  that was active for the reply, its title, its book, whether it was in the prompt or cut, its block and the key that
  matched. The block token counts of that view do not show `lore_constant` and `lore_activated` yet.

Delivered in P12.5a (`features/lore/`, over the routes of [API](api.md#lore-planned)):

- `/worlds` (`worlds-screen.ts`, `worlds-store.ts`) lists the worlds of a tab (**Attivi** or **Archiviati**) with a
  search over name and description that waits 250 ms after typing. A row shows the name, how many entries the world
  holds and an excerpt of the description; its actions are **Apri**, **Inizia conversazione** for an active world
  (P31.4), **Archivia** or **Ripristina**, and **Elimina** with an inline confirmation. **Nuovo mondo** asks for the
  name and the description; a created world opens its page.
- `/worlds/:id` (`world-screen.ts`) and `/characters/:id/lore` (`character-lore-screen.ts`) both show the book editor
  (`book-editor.ts`, with `book-editor-store.ts`). A world has **Nome**, **Descrizione**, **Messaggi da leggere** (1 to
  20) and **Budget di token** (blank, or 50 to 900), and the archive and delete actions; the own book has only the last
  two settings, because it follows its character. Entries have a search over title, content, keys and note, **Nuova
  voce**, and per row **Modifica**, an **Attiva** switch and **Elimina** with a confirmation. A row marks **Sempre
  attiva** and **Disattivata**.
- The entry form (`entry-form.ts`) has the fields listed above. Keys are typed separated by commas. It checks the
  server's limits before it sends (title 80, content 1 to 8,000, note 500, 16 keys of 60 characters, whole numbers up to
  one million for **Priorità** and **Ordine**) and shows each message in Italian next to its field. A refusal of the
  server is placed by the field its detail names (`lore.model.ts`, `entryFieldOf` and `bookFieldOf`); one that names no
  field shows above the form.
- An entry the server flags `never_inserted` (its line is over its block's maximum) shows a warning in the form and in
  its row, and saving one shows a notice, because it is stored but no reply reads it. The editor takes the flag from the
  server and does not estimate tokens itself, so it appears after the entry is saved.
- The own book is read again after a `lore.updated` of that book and after a resync, because the lore of a card of
  another application can arrive while the page is open (P32.4,
  [ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md)). The entry and the settings that the user
  is writing stay as they are. Test: T-CHR-30 in `character-lore-screen.spec.ts`.
- The character profile has a **Lore** button, and the navigation a **Mondi** link.
- Not delivered: the `backend/openapi.json` types (the interfaces are in `lore.model.ts`).
- Since P13.11 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)) **Mondi** is an `.ob-page` with a grid of `ob-card`s:
  a globe tile, the name, **N voci** from the `entry_count` the list already returns, an excerpt and the actions, with
  `lyr-stories-switch` under the title and a floating **Nuovo mondo** on phones, as on the scenarios. The world editor,
  the own book, the entry form, **Collegamenti**, **Mondi collegati** and **Prova le parole chiave** keep their layout
  and use the `ob-btn`, `ob-input`, `ob-textarea`, `ob-select`, `ob-chip` and `ob-card` primitives.

Built in P22.5 (import and export of a world, `features/lore/`); its tests [passed on
2026-12-25](verification/2026-12-25-automated-levels.md):

- **Importa mondo** (`worlds-screen.ts`, a button of the page header, an icon button of the app bar on phones) sends the
  picked file to `POST /lore/worlds/import` and reloads the list. A card then says how many entries came in, how many
  of them are disabled and, entry by entry, what the import changed or left out in the server's words, with **Apri il
  mondo** and **Chiudi**. A refused file shows the server's reason above the list and does not touch an open **Nuovo
  mondo** form.
- **Esporta** (`book-editor.ts`), on worlds and on own books, saves the answer of `GET /lore/books/{id}/export`: the book
  as the server holds it, without settings typed and not yet saved.

Delivered in P12.5b (links and the keyword test, `features/lore/`):

- **Collegamenti** (`world-targets.ts`) closes the world editor: it lists what the world is linked to (a character, a
  scenario or a conversation, by name, with a link to the character or the chat) and has **Scollega** per row. Below,
  **Tipo di destinazione** and **Destinazione** choose one more target and **Collega** links it; a target already linked
  is not offered. A target that is not in the lists the picker reads (archived, for example) is shown as **Non
  elencato**, so its link can still be removed.
- **Mondi collegati** (`world-links.ts`, `lyr-world-links`) is the same list seen from the other side: it lists the
  worlds linked to one target, with **Scollega** and a picker of the active worlds not yet linked with **Collega**. It
  reads `GET /lore/links`. It sits in the character profile under **Mondi** and under the form of an existing scenario
  (a new one is created with its worlds, P31.4). A note says when a change applies: a character's worlds reach all its
  conversations, and a scenario's only the conversations that start afterwards. The details of a chat had it until P31.5
  ([Conversation](#2-conversation)). An archived world stays in the list with the badge
  **Archiviato: non viene letto**, and its editor says the same (P31.1,
  [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)).
- **Prova le parole chiave** (`keyword-test.ts`) is in the editor of every book, a world or an own book. **Testo da
  provare** is sent to `POST /lore/books/{id}/match` with **Prova il testo**; the answer lists every entry with
  **Attiva** or **Non attiva** and one sentence: the key that matched (and the secondary key when the entry needs one),
  that it is always active, disabled, has no keys, that no key appears, or the exclude key that switched it off. It runs
  the matcher alone: no model is loaded and nothing is stored. It tests the entries as they are saved.
- The specs `keyword-test.spec.ts` and `world-links.spec.ts` and the model spec cover the behavior; the browser test
  T-LOR-07 (`tests/e2e/specs/lore.spec.mjs`) drives the whole flow. Neither level was run when this was written.

Written in P31.4 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)):

- **Worlds of a new chat** (`world-picker.ts`, `lyr-world-picker`). The new-chat picker has **Mondi** after
  **Scenario**, once an active world exists: one chip for each world (`aria-pressed`), of which any number can be
  pressed, in a group that the title names and the line under it describes. The chips wrap and, when there are many,
  scroll inside the control; a long name is cut on one line. The chosen worlds are linked to this chat alone, in the
  request that creates it. Those of the character and of the scenario need no choice.
- **Inizia conversazione** stands on the card of an active world, after **Apri**, and in the actions of its editor. It
  goes to `/chats?world=<id>`, where the list opens the picker with the world pressed and with the first character that
  is linked to it, then drops the parameter. A chat started from a list that shows one world has that world pressed,
  unless it starts from a scenario.
- Tests: T-LOR-11 in `new-chat-dialog.spec.ts`, `chats-store.spec.ts`, `worlds-screen.spec.ts`, `book-editor.spec.ts`
  and `lore.spec.mjs`; `responsive.spec.mjs` holds a long name in the picker at every width.

Written in P31.6 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)):

- **Duplica** stands in the actions of the editor of a world, not on its card, with a line that says what the copy has:
  the same entries and no link. It copies the world as the server holds it, without settings typed and not yet saved,
  and opens `/worlds/<copy>`. The route reuses `world-screen.ts`, which builds a new editor for each id, because an
  editor reads its book once.
- Tests: T-LOR-13 in `book-editor.spec.ts`, `world-screen.spec.ts` and `lore.spec.mjs`.

Written in P31.7 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)), a world from a description:

- **Fallo scrivere al modello** (`story-writer.ts`, `lyr-story-writer`) opens the form **Nuovo mondo**: a description of
  up to 2,000 characters and **Proponi il mondo**. It queues `POST /lore/drafts` in the language of the interface, says
  the place in the queue and then **Il modello sta scrivendo…**, and **Ferma** cancels the job, as leaving does. The
  focus goes to **Ferma** during the wait, and back to the description when there is no proposal, unless the user is
  writing elsewhere. `JobFollower` (`core/jobs/job-follower.ts`) reads the job every second; up to four reads in a row
  without an answer do not end the wait, so a phone may be locked meanwhile. When the wait ends without the result, the
  job is cancelled, so that it does not hold back the next one. A cancel that gets no answer is sent again with the next
  request.
- **The proposal** fills **Nome** and **Descrizione**, unless the user wrote them, and its entries stand below them
  (`entry-proposals.ts`, `lyr-entry-proposals`): **Titolo**, **Contenuto**, **Parole chiave** and **Togli** for each,
  then **Aggiungi una voce** and **Scarta la proposta**, which brings the question back with its text. A line counts the
  entries that the server left out and another the keywords that are not allowed; one under **Descrizione** says that
  the model wrote a description that cannot be saved. **Crea mondo** saves the world and the entries in one request.
- **Aggiungi voci da una descrizione** (`more-entries.ts`, `lyr-more-entries`), closed at first, stands above the
  entries of a world, not of an own book. It asks and shows in the same way, and **Salva N voci** saves all of them or
  none.
- The limits are checked before the request, as in the entry form. The server numbers the entry that it refuses
  (`Voce 2: …`), and the reason shows on that entry, at the field that it names, until the next save. In the entry form
  too it stays there while the user corrects a refused keyword. The focus goes to the first thing that is wrong, and to
  the proposal when it arrives, unless the user is writing elsewhere.
- While a save runs, the proposal cannot be changed or discarded, nor the form of the world closed: what is on show is
  what the server gets.
- **A save without an answer** may have been stored, and sent again it would be stored twice (`lost-save.ts`). The app
  reads the world again, or looks for a new one with that name and as many entries. When it finds more entries than
  before, or the world, it says that they may be there already, shows them, and sends nothing until the user presses
  again. When it cannot look, the next press looks first.
- Nothing of a proposal is stored in the browser. Leaving the screen, **Annulla** or a reload asks first while one is on
  show (`leave-guard.ts`, `core/shell/unload-warning.ts`). A phone may close the page without the question.
- Tests: T-LOR-16 in the specs of these parts, `worlds-screen.spec.ts`, `book-editor.spec.ts`, `world-screen.spec.ts`
  and `lore.spec.mjs`.

### 12. Personas

Version 1.1, P11 ([ADR 0048](decisions/0048-user-personas.md)). The screens below are built (P11.4).

- **Le tue persone** (`/settings/personas`) lists personas with **Predefinita**, **Archivia** and **Elimina**, the
  last offered only for a persona with no conversation.
- The form has **Nome**, **Come rivolgersi a te**, **Età** (optional, at least 18), **Aspetto** and **Di te**. It
  shows the note "Ciò che scrivi qui lo sa ogni personaggio che parla con questa persona."
- The new-chat picker gets **Persona**, preselected from the scenario or the default, and **Cosa sa di te all'inizio**.
- The conversation's details show the persona and let the user edit the note.

Delivered in P11.4 (`features/personas/`, the new-chat dialog and the context panel):

- The route `/settings/personas` loads `personas-screen.ts` over `GET /personas`. **Nuova persona** opens the form above
  the list (**Nome** 1 to 40 characters, **Come rivolgersi a te**, **Età (facoltativa)** blank or 18 to 120, **Aspetto**,
  **Di te**); a refusal of the server, such as a text about a minor, stays on the form with its reason. The form shows
  the warning "Ciò che scrivi qui lo sa ogni personaggio che parla con questa persona." and the **Attive** and
  **Archiviate** tabs work as on the scenario screen. Each row shows the name, **Predefinita** on the default, and how
  many conversations use it; its actions are **Modifica**, **Rendi predefinita** (an active persona that is not the
  default), **Archivia** or **Ripristina**, and **Elimina** with an inline confirmation. The default persona offers
  neither archive nor delete, and a persona with a conversation offers no delete. Since P13.5 the **Impostazioni** hub
  shows the default persona and links here; since P13.6 the navigation no longer does. The scenario form has a
  **Persona** choice since P31.2 ([Scenarios](#7-scenarios)).
- The new-chat picker has **Persona** (the active personas only, so an archived one never shows) and **Cosa sa di te
  all'inizio** (up to 600 characters, optional). The persona is the chosen scenario's when that scenario names an
  offered one, otherwise the default; choosing another scenario moves it until the user picks a persona by hand. The
  dialog sends `persona_id` and `persona_note` to `POST /conversations`. If the personas cannot be loaded the two fields
  are left out and the server takes the default persona.
- Since P21.6 the picker ends with the switch **Memoria condivisa**, off each time it opens, sent as `shares_memory`
  ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)). Tests: `new-chat-dialog.spec.ts` and
  `chats-store.spec.ts`.
- Since P23.10 the picker has **Insieme a** once two characters exist
  ([ADR 0090](decisions/0090-group-conversations.md)): other characters make a group of the chat, sent as
  `other_character_ids` in the order they were chosen. **Scenario** offers those for any character and those for one of
  the chosen ones, in any place of the group (P33.6); a chosen scenario leaves with its character.
  - Since P33.6 it takes up to five of them ([ADR 0120](decisions/0120-larger-groups.md)). `lyr-character-picker`
    (`features/chats/character-picker.*`) has a checkbox for each character but the first, with its picture, its name
    and its job. From seven on it has a search by name and job, and repeats those chosen under the list, each with
    **Togli ‹nome›**. The focus then goes to the next one, else to the search.
  - With five chosen the others are disabled and a line says **Il gruppo è al completo.** So is a first name that is
    already in the chat, the persona's included, and its row says why. The server decides all the same, for example when
    the persona changes afterwards, and its reason shows in the dialog.
  - A status line says who will answer: both, or from three characters two at a time, and what a name or "ragazzi"
    changes. The rule itself is the server's ([Groups](prompting.md#groups)).
  - Tests: T-GRP-10 and T-GRP-21 in `new-chat-dialog.spec.ts`, `character-picker.spec.ts` and `chats-store.spec.ts`.
- The context panel (since P13.9 the **Chat** tab of the details) shows the chat's persona name as plain text, the
  only place it appears, so an existing conversation offers no way to change it, and a **Cosa sa di te** field with
  **Salva la nota** (`PATCH /conversations/{id}` with `persona_note`; a blank note clears it). The note applies from
  the next reply, and a refusal appears in the chat's error banner.
- Since P13.11 the screen is an `.ob-page` with the back link **Torna alle impostazioni** under 640 px, the form is an
  `ob-card`, and its buttons, fields and tabs are the global primitives; the layout and the behavior are unchanged.
- **Tests:** `personas-store.spec.ts` (unit) and `tests/e2e/specs/personas.spec.mjs` (T-PSN-06). Both passed in the P11 exit
  run ([evidence](verification/2026-11-27-p11-exit.md)).

### 13. Data and backups

`/settings/data`, delivered in P22.7 ([ADR 0089](decisions/0089-backups-from-the-data-page.md); `features/data/`):

- **Fai un backup adesso** starts a backup (`POST /backups`). While one is being written, also by the daily rule or
  another tab, the button says **Backup in corso…**, is `aria-disabled` and keeps the focus, and the page reads
  `GET /backups` every 2 seconds. Then it says **Backup fatto.** and when the file reaches the Windows folder, or
  why it failed. A refusal shows in an alert.
- **Backup conservati** lists the time, the file name and the size of each backup, newest first. **Superato** marks one
  written before a definitive deletion, and a sentence says what that means.
- **Dove si trovano** says that the backups stay on this PC, that they hold private data and are not encrypted, and
  which Windows folder gets a copy at every start and stop, and how many copies it keeps (P25.18).
- **Ripristinare un backup** shows the restore command for PowerShell, with the newest backup as the example, and says
  that a backup made after the last start needs `stop.cmd` first, which copies it to the folder that the command reads.
  The page has no restore, download or deletion of a backup.
- **Scaricare le chat** (P25.16) saves the text of [every chat](operations.md#downloading-a-chat) in one file with **Scarica
  tutte le chat**, after it said that the file is not encrypted and is not a backup. It downloads once at a time and says
  why it failed. The button stands only on the computer that runs Lyrveil; on another device a sentence says how to
  download one chat.
- **Tests:** `backups-store.spec.ts`, `data-screen.spec.ts` and `app.routes.spec.ts`.

## Keyboard

| Keys | Action |
| --- | --- |
| `Ctrl+K` | Search conversations |
| `Ctrl+N` | New conversation |
| `Alt+↑`, `Alt+↓` | Previous, next conversation |
| `Ctrl+F` inside a chat | Search in the chat |
| `Enter`, `Shift+Enter` | Send, new line |
| `↑` in an empty composer | Edit the last user message |
| `Esc` | Close a dialog or panel, leave search, stop a recording |
| `←`, `→` in a photo full screen | Previous, next photo |
| `←`, `→` on the waveform of a voice message | Back, ahead one second |

A help dialog under `?` lists them. Browser shortcuts stay intact when focus is outside the chat.

Delivered in P08.3. `ShortcutService` (`features/shortcuts/`) listens once on the document, through the root component, and `core/shell/shortcuts.ts` holds the pure rules (`shortcutFor`, `neighbourId`), so a combination with an extra modifier, such as `Ctrl+Shift+N`, is left to the browser.

- `Ctrl+K` (`⌘` on a Mac) opens `/chats` when needed and focuses the search field. `Ctrl+N` opens `/chats` and the new-conversation dialog. A request waits in `ShortcutService.pending` until the list screen is drawn, and is dropped if a guard keeps the user on the current screen. From 900 px the list is already drawn beside a chat; the request still closes the chat first, so the list acts once no chat is open (P13.7).
- `Alt+↑` and `Alt+↓` open the previous or next conversation of the list as `ChatsStore` holds it, so the tab, the search text and the world in use apply. They stop at the ends, and from the list or from a chat that is not in it they open the first (down) or the last (up) row.
- `Ctrl+F` acts only inside a conversation (focus in the screen, or nowhere while a chat is open) and opens a find bar over every message of the chat, ignoring case and accents. `Enter` and `Shift+Enter` go to the next and previous match, which is loaded when it is not on the page yet, outlined and scrolled into view; the count ("1 di 3") is a live region. Elsewhere the browser's own find stays.
- `Enter` sends and `Shift+Enter` adds a line. `↑` in an empty composer opens the editor of the user's latest message, with the caret at its end.
- `Esc` closes a native dialog (the browser does it), leaves the find bar, the message editor and a delete confirmation of the conversation, closes a row menu of the list (the popover's own light dismiss since P13.7), and in the search field of the list clears it and moves focus to the first conversation.
- `←` and `→` move between the loaded photos in the photo viewer of the gallery and of a chat, with two buttons for a pointer, and stop at the ends.
- `?` opens the help dialog (`ShortcutHelp`) unless focus is in a text field. No shortcut acts while a modal dialog is open. The root component loads the help the first time it is opened (see [Shell](#shell)).

Focus and announcements (P08.3), also in [Design system](design-system.md#accessibility): the first Tab stop is a skip link, **Vai al contenuto**; after a navigation to another path focus moves to the screen's `h1` (to `main` when it has none yet), but not on the first load, on a change of query string, or when `Ctrl+K` or `Ctrl+N` is about to place focus itself. The messages of a conversation are a `role="log"` with `aria-live="off"`, so a streaming reply is not read piece by piece; when a reply reaches `complete`, `Announcer` writes "‹nome› ha risposto: ‹testo›" once into the polite region of the shell. The history shown when a chat opens is not announced, and neither is an earlier reply when the last one is deleted or written again: the new version is read when it is done. The header status line (typing, drawing, queued), the typing indicator and the image progress are `role="status"`.

Not matched to the table: the chat list is a plain list of links, not a `listbox` (see [Design system](design-system.md#accessibility)).

## Text and translation

`Translator` is a small signal-based service. `main.ts` loads `i18n/it.json` as a chunk of its own before it starts the app and provides it as `ITALIAN_CATALOG`, so the texts stay out of the 500 kB of the first bundle; the specs get it from `tools/spec-providers.ts`. The compiler derives the key types `TextKey` and `PluralKey` from the catalog, so an unknown key fails the build, and the `t` pipe checks keys in templates the same way. Keys are flat, such as `nav.settings`. An entry is a string or an object of plural forms by `Intl.PluralRules` category, with `other` required. `{name}` placeholders take parameters, numbers are formatted for the locale, and `{count}` receives the count of a plural. All interface strings are in the catalog.

Since P14.1 the interface ships in Italian and English ([ADR 0059](decisions/0059-italian-and-english-interface.md)). `it.json` is the reference; `en.json` has the same keys in the same order, with the same placeholders and kinds of entry, which `tools/check-i18n.mjs` checks in `npm run lint`. English is a lazy chunk (about 57 kB, 13 kB compressed), loaded only when chosen. `core/i18n/language.ts` reads and writes the browser's choice, `lyrveil.language` in `localStorage` (`it` or `en`; anything else means Italian). An app initializer in `app.config.ts` calls `Translator.use` before the first screen draws; it sets the catalog, `Translator.language`, `Translator.locale` (`it-IT` or `en-US`) and the document's `lang`, and a catalog that fails to load leaves Italian. Dates, numbers and plurals use `Translator.locale`. `LanguageSwitch.change` stores a new choice and reloads the page, so the whole app starts again in it. Text the server writes stays Italian: the `detail` that some errors carry.

Conversation language is a separate setting and affects only the characters' text.

## Security in the browser

- Messages render as text through Angular bindings. `innerHTML` and `bypassSecurityTrust*` are forbidden, and a lint rule enforces it: `tools/eslint/unsafe-html.mjs` configures ESLint's `no-restricted-syntax` to report `[innerHTML]` and `[outerHTML]` bindings in templates and in host metadata, `innerHTML`, `outerHTML` and `insertAdjacentHTML` in code, and any `bypassSecurityTrust*` identifier (T-SEC-09).
- `*emphasis*` is parsed into a node list. It produces `<em>`, with no HTML passing through.
- All external links are absent by design. The app makes no third-party request.
- Fonts, icons and scripts are same-origin. See the CSP in [Security](security.md#http-headers).

## Container

Multi-stage `frontend/Dockerfile`:

1. `node:24.22.2-alpine`: `npm ci --ignore-scripts`, then `node tools/build-strict.mjs`, the same strict build as the lint level.
2. `nginxinc/nginx-unprivileged:1.30.6-alpine`: copies `dist/lyrveil/browser` and `nginx.conf`, as `conf.d/default.conf`, port 8080, user `10001:10001` instead of the base image's user 101.

The target `https` of the same file, on the same nginx, holds only `nginx-https.conf`: it is the image of `lyrveil-https`, which ends TLS for the home network and passes every request on unchanged ([ADR 0093](decisions/0093-https-on-the-home-network.md)).

`nginx.conf` serves `index.html` for client routes, caches hashed files for a year, proxies `/api`, `/media` and `/ws` to `lyrveil-backend:8000`, passes the original `Host` and `Origin`, disables proxy buffering on `/ws`, limits bodies to 80 MB, answers `GET /healthz` for the Compose health check, logs requests without their query string, and sets the security headers, dropping the backend's copies so each arrives once ([Security](security.md#http-headers)). The image is built by the `docker` and `e2e` levels, which passed in the phase exits ([P01 exit](verification/2026-11-07-p01-exit.md)); the first build was not run when [the shell](verification/2026-11-06-frontend-shell.md#not-executed) was delivered.

## Tests

- Unit and component: Vitest through `ng test`, with `TestBed` and component harnesses, in jsdom. `npm run test` also runs the Node tests of `tools/`, T-SEC-09 and the API types check among them. The socket tests replace the browser's `WebSocket` through the `EVENTS_SOCKET_FACTORY` token and drive the timers with Vitest's fake timers. `scripts\lyrveil.cmd test unit` runs both.
- End-to-end: Playwright against the fake runtimes. See [Testing](testing.md).
- Accessibility: `@axe-core/playwright` on the ten screens and, since P13.10, the characters list. A box with
  `aria-describedby` takes its name from its `<label>` or its own `aria-label`: axe does not count one that
  `aria-labelledby` takes from a text scrolled out of the screen (`label-title-only`).
- Phones: `tests/e2e/specs/phone.spec.mjs` (P13.12) at 390 x 844 with a touch screen: the bottom bar with five links of at least 44 px and the current one on ten routes, no sideways scroll there, the chat list's app bar and single FAB, list, chat, details page and Back, and a real long press that opens a row's menu and a message's selection bar.
- `ng build` must pass with no warnings before any commit that touches `frontend/`. `scripts\lyrveil.cmd test lint` runs `npm run lint` (ESLint with no warnings allowed, then the style check of `tools/check-styles.mjs`, then the icons check, then the API types check) and `npm run build` (`tools/build-strict.mjs`). The build fails on any line with `WARNING`, on a `url()`, `@import`, `src` or `href` that names another origin, and when a font the CSS names is missing from the output.
