# Image generation

Status: accepted (2026-11-01), revised 2026-11-05 for image profiles and two-pass rendering, and 2026-11-06 for the
structured identity, scenes and captions. Implementation (2026-11-09): delivered in P05 and P06 and passed by their
automated exits, which use the fake text model and the fake ComfyUI. The whole stack has rendered real images since
GPU.6 ([evidence](verification/2026-11-25-gpu-mode-switches.md)); the manual acceptance (P05.EXIT-HW) and the grid of
P05.8 are pending. ComfyUI itself rendered the backend's graphs on the GPU in GPU.5 (T-GPU-06, the render times and
peaks of T-IMG-14), driven by a test client rather than the backend. The "Not delivered" notes below name what each part
left out, and what brought it since.

Images are normal messages. The text model writes a structured scene and a caption, code builds the prompt, ComfyUI
renders it, and the backend stores the result independently of the runtime. The GPU hand-over is described in
[GPU orchestration](gpu-orchestration.md).

## Modes

### Manual mode

The user asks for an image in two ways:

1. **Explicit action.** The composer's image button opens a small form. It holds the request, the aspect (**Automatico** by
   default), the outfit (**Abituale**, a named outfit or **Della scena**), the quality (**Alta** or **Rapida**) and an
   optional seed, steps and CFG. It calls `POST /conversations/{id}/images`.
2. **Message text.** With `intent: auto`, a deterministic detector reads the message. It needs a request phrase (an
   imperative, a polite question or a wish) and an image noun within 6 words, or, in a sentence without an image noun,
   a request to see (the view rule below). Lists are stored per language.

| Language | Request phrases | Nouns |
| --- | --- | --- |
| Italian | `mandami`, `inviami`, `mostrami`, `fammi vedere`, `fammi`, `disegna`, `disegnami`, `genera`, `generami`, `crea`, `creami`, `scatta`, `scattati`, `manda`, `mandi`, `invia`, `invii`, `mi mandi`, `mi manderesti`, `mi invii`, `mi invieresti`, `mi mostri`, `mandarmi`, `inviarmi`, `mostrarmi`; `fai`, `fatti`, `farti`, `mi fai`, `mi faresti`, `mi fai vedere` and `mi faresti vedere` before `una`, `un` or `uno`; `voglio` and `vorrei` before `una`, `un`, `uno` or `vedere`; `voglio che mi mandi`, `vorrei che mi mandassi`, `voglio che mi fai`, `vorrei che mi facessi`, `voglio che ti fai`, `vorrei che ti facessi` | `foto`, `fotina`, `fotografia`, `immagine`, `disegno`, `ritratto`, `selfie`, `illustrazione`, `schizzo`, `scatto`, `autoscatto`, and their plurals |
| English ([ADR 0099](decisions/0099-the-written-language-is-told-and-the-user-decides.md)) | `send me`, `send a`, `can you send`, `why don't you send`, `show me a`, `show me your`, `let me see the`, `draw me`, `i want to see your`, `can i see a`; with the noun inside the phrase `take a photo`, `take a selfie`, `snap a pic`, `i want a picture`, `can i have a photo`, `how about a selfie` | `photo`, `photograph`, `pic`, `picture`, `selfie`, `image`, `drawing`, `portrait`, `illustration`, `sketch`, `snapshot`, and their plurals |

**View rule** ([ADR 0069](decisions/0069-asking-to-see-is-asking-for-a-photo.md)). The two write from their phones
([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)), so to show is to send a picture. A sentence without
an image noun is a request when it holds a view phrase, not negated and not a statement, and the rest of its clause
holds no cancel phrase and, once the fillers at its start are dropped, is empty, opens with a lead, or holds a noun of
something to see among its first 4 words:

| List (Italian, `prompts/it/`) | Examples |
| --- | --- |
| `image_request_view_show.txt`: to be shown something | `fammi vedere`, `mostrami`, `mi fai vedere`, `fammelo vedere`, `me la fai vedere`, `voglio vedere`, `vorrei vedere`, `posso vedere`, `fammi dare un'occhiata` |
| `image_request_view_you.txt`: to see the character | `voglio vederti`, `vorrei vederti`, `ti voglio vedere`, `fatti vedere`, `fammiti vedere`, `mostrati`, `posso vederti` |
| `image_request_view_fillers.txt` | `dai`, `adesso`, `subito`, `un po'`, `per favore`, `allora` |
| `image_request_view_leads.txt` | `come sei`, `com'è`, `dove`, `cosa indossi`, `cosa hai`, `cosa stai`, `che hai addosso`, `quanto sei`, `te`, `di te`, `il tuo`, `la tua` |
| `image_request_view_you_leads.txt`, for the character only | `in` (pigiama), `con` (quel vestito), `mentre`, `come` |
| `image_request_view_nouns.txt` | body (`mani`, `piedi`, `capelli`), clothes (`vestito`, `outfit`, `pigiama`), places (`stanza`, `panorama`), people and things (`amica`, `gatto`, `torta`) |
| `image_request_view_cancel.txt` | a wish to meet (`stasera`, `domani`, `di persona`, `quando`, `con te`), the user's own things (`mio`, `miei`) |

So `fammi vedere!`, `voglio vederti`, `fammi vedere come sei vestita` and `mostrami le mani` ask for a picture, while
`voglio vederti stasera`, `fatti vedere dal medico`, `fammi vedere se ho capito` and `vorrei vedere un film` do not.

English has the same seven lists in `prompts/en/`. `show me what you're wearing`, `can I see your room?` and `let me see
you in that dress` ask for a picture; `can I see you tomorrow?`, `show me how to bake a cake` and `let me see...` do not.
`let me see` and `I want to see` count only with what follows them in the list, because the first opens a thought and the
second ends a sentence such as `that's the film I want to see`.

The detector ignores negated requests such as `non mandarmi`, and statements such as `ti ho mandato una foto`. When it matches, the
message is saved and an `image_request` job replaces the `chat_reply` job. The pending bubble has a cancel action, so a false
positive costs one click. `images.auto_detect_requests` turns the detector off, with **Foto su richiesta** in
**Impostazioni** since P22.3: then no message of a chat draws a photo, not even the text **Chiedi una foto** writes, and
**Rigenera** in **Immagini** and the avatar tools still draw. A test file holds at least 50 positive and 50
negative phrases.

**The photo that is offered** (P30, [ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)). While the
character [offers a photo](#contextual-mode), a message that asks to send it draws that one: its scene is the request
of the job, and the message keeps its words. `lyrveil.images.offer_answer` reads the whole message, in every language
that has the lists: at least one phrase that asks, and no word that is in none of the three. The first name of the
character changes nothing: `Luna, mandamela!` is `mandamela`. What may stand around a phrase that asks may also stand
inside it, as in `Mandami pure la foto`. `Mandami il selfie` means the offer only when that is a selfie, and `let me
see` only with a yes or a please, because it also opens a thought: `Let me see... yes`.

| List (`prompts/it/`, `prompts/en/`) | Examples |
| --- | --- |
| `image_offer_photo.txt`: asks for the photo by its name, at any time while the offer waits | `mandami la foto`, `mandami quella foto`, `mi mandi la foto`, `voglio vedere la foto`; `send me the photo`, `show me that picture` |
| `image_offer_send.txt`: asks to send or to show, only while the offer is near | `mandamela`, `manda`, `me la mandi`, `fammi vedere`, `voglio vederla`, `mandami una foto`; `send it`, `show me`, `yes, let me see`, `send me a photo` |
| `image_offer_around.txt`: what may stand around them | `sì`, `dai`, `certo`, `perché no`, `non vedo l'ora`, `per favore`, `pure`, `subito`, `grazie`; `yes`, `sure`, `why not`, `please`, `now`, `really`, `thanks` |

The offer is near while at most 2 messages of the character came after the one that it followed
(`PROPOSAL_NEAR_REPLIES`). A reply that is still awaited does not count. Later, `fammi vedere!` answers something newer,
such as "Ho finito il quadro!".

So `Sì dai, mandamela!`, `Send it, please` and, as an echo of the card, `Sì, mandami una foto` take the offer. So does
the text that **Chiedi una foto** writes. A bare `sì` does not, because it may answer what the character has just asked,
and `mandami un'altra foto`, `mandami una foto di te`, `mandami la foto del gatto`, `mandala a Marta`, `mandala domani`
and `non mandarla` do not either. A message that the detector reads as a request and that does not take the offer draws
its own words, and the offer closes; any other one gets a reply, and the offer stays. A voice note and the text typed
for one that nobody heard follow the same rule, and so does the request of `POST /conversations/{id}/images`. With
`images.auto_detect_requests` off no message and no note takes the offer.

A request for the likeness of a [real person](security.md#real-people), such as `mandami una foto dove sei la sosia di Anna
Rossi`, is refused with its reason, by either way, and nothing is saved.

### Contextual mode

Disabled by default with `images.contextual_enabled = false`, the switch **Foto proposte dal personaggio** of
**Impostazioni**. No image is ever generated automatically after a message. In a group nobody proposes one
([ADR 0090](decisions/0090-group-conversations.md)), and without an image runtime nobody does.

When enabled, since P30 ([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)):

1. After a stored reply, a background `image_proposal` job is queued when it is time to ask: the chat is active, no
   proposal waits and no such job is queued or running, the last question is at least an hour old, and
   `images.proposal_min_messages` messages (20) came after both the last question and the last photo of the chat. A
   question counts whatever became of it, so a model that answered no is not asked again after the next reply. The job
   runs in `LLM_READY` once the user is idle, and is tried once.
2. The model reads the newest 8 messages, the state of the chat (block 4) and the
   [lines about the last photo](#input-to-the-model), and no memories. `propose` is true only when the character has
   just spoken of something that can be seen and that the user would like to see now, and the prompt calls no the usual
   answer. A scene that shows the character says so by name, as in *un selfie di Nerea sul divano*, for the card and the
   caption; the scene prompt [reads another word](#input-to-the-model). The prompt is
   `lyrveil/prompts/image_proposal.py`, version `image_proposal.v1` ([what it holds](prompting.md#other-templates)). The
   answer is a structured decision, with one repair:

   ```python
   class ImageProposalResult(BaseModel):
       schema_version: Literal[1]
       propose: bool
       scene: Annotated[str, StringConstraints(max_length=300)]
       reason: Annotated[str, StringConstraints(max_length=200)]
   ```

3. The backend validates it and applies the content guard and the rule on [real people](security.md#real-people). Only a
   valid `propose = true` creates an `image_proposals` row and the `image.proposed` event, and only while the messages
   that the model read are still the newest of the chat, with the same words. A message of any kind that comes while the
   model decides stops the proposal. The model is not even asked when a photo came after the question was queued, when
   the newest message has no words yet, such as a voice note that waits for its transcript, or when it is more than an
   hour old: a question that waited while the application was closed is about a talk that ended.
4. The conversation shows a card, "Nerea vorrebbe mandarti una foto", with the scene, such as *la mappa aperta sul
  tavolo del porto*, and **Sì** / **No**. The chat document carries the waiting proposal ([API](api.md#conversations)),
  so a reload and another device show it too.
5. Only a yes creates `image_request`: **Sì**, or a message that asks to send the photo
   ([Manual mode](#manual-mode)), which makes the proposal `accepted` too. Either button publishes
   `image.proposal_closed`, so the card leaves the other devices; after a yes in words it leaves when the photo enters
   the chat there. A full queue leaves the proposal waiting. **Sì** leaves no message of the user, so the
   [caption](#caption) and the scene of that photo are written from the whole chat.
6. A proposal that nobody answers expires after 24 hours. It expires at once when the user asks for another photo, and
   when the message it followed, or an earlier one, is edited, deleted, written again or shown in another version
   ([Invalidation](memory-engine.md#invalidation-after-message-changes)). Drawing an earlier photo again leaves it.
7. While it waits, the character knows what it has offered and that it has not sent it
   ([block 4](prompting.md#block-4-state-and-time)), so a written "sì, dai" is understood, though it draws nothing, and
   the character does not say that the photo is on its way.

### Character mode

`POST /characters/{id}/assets/generate` covers avatars, profile images, set illustrations, contextual scenes and variants. It uses
the same job and pipeline, with `purpose` set accordingly. The result is linked as a `character_assets` row and appears in the gallery.

### The portrait without a text model

[ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md). `lyrveil.images.portrait.portrait(card,
seed, settings)` returns the prompts, the seed and the ComfyUI graph of a new character's portrait, with no text model
and no database. The scene is fixed (`PORTRAIT_SCENE`): a close-up, `smile` and `looking at viewer`, the usual
outfit, `soft lighting`, no place. It goes through the same builder, tag vocabulary, house style and safety negative
as every image of Lyrveil, square, at the quality and sampler values of `settings`, by default those of the default
image profile of the character's style, at **Alta**. Its graph comes from `ImageSettings.workflow_spec`, the method the
`image_request` job
renders every image with. So while the user keeps the default profile and **Alta**, a portrait and an avatar job of the
same card and seed submit the same graph but for the positive prompt, whose scene the text model writes for the avatar.
The portrait does not follow another choice on **Modelli AI**
([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)).
A seed outside 0 to `MAX_SEED` raises `ValueError`. A tag of the card that
[no picture draws](#what-no-picture-draws) is left out.

`settings` is a `lyrveil.images.settings.ImageSettings`, which moved out of `services/image_generation.py` so that code
without the database can import it; the `image_request` job uses the same class.

Since P28.2 the backend draws a card that is not saved yet with the same scene and prompt (`portrait_prompt`,
[ADR 0109](decisions/0109-a-portrait-before-the-character-is-saved.md)), and there the portrait does follow the choices on
**Modelli AI**. It is an `image_request` job with `purpose: portrait` and no character. `render` builds the prompt, since the
`prompt` stage, which only translates a look that waits for tags, is skipped when nothing waits. `persist` checks the
file, stages it again without metadata and writes no row. The failures and the retries are those of every image.

The Forgia personaggi app, a local tool outside this repository, uses it to draw the portrait of the character it has
written: it stops its own text model, starts a throwaway ComfyUI container of `lyrveil/image:local` with no network
and the `lyrveil-models` volume read-only, draws the portrait, removes the container, and writes the
[character picture](character-system.md#the-character-picture). Lyrveil itself still draws the avatars of a saved character
from a scene the text model writes, through `POST /characters/{id}/assets/generate` (**Genera**). The portrait's prompt is
checked by
T-CHR-15 (`backend/tests/unit/test_character_picture.py`), and its graph against an avatar job's by
`backend/tests/integration/test_image_job.py`. On 2026-12-17 the five avatars of the demo characters had the
portrait's graph node by node for their card and seed
([verification](verification/2026-12-17-p20-character-picture.md)).

### Delivered in P05.5a

Backend only; the image button and the avatar button followed in [P05.5b](#delivered-in-p055b). The proposal card and
its switch came in P30, and the gallery is P05.6. Until P05.7, `main()` started the worker without an
image runtime, so the jobs waited in the queue; since P05.7 they run through the orchestrator's mode switch
([Delivered in P05.7](#delivered-in-p057)).

- **Detector** (`lyrveil.images.request_detector`). The lists are `prompts/it/image_request_verbs.txt` and
  `image_request_nouns.txt`; the nouns also hold the plurals (`foto`, `fotografie`, `immagini`, `disegni`, `ritratti`,
  `selfie`, `illustrazioni`, `schizzi`). Matching ignores case and accents and works on whole words; an apostrophe splits
  a word, so `un'immagine` holds `immagine`. Each sentence (ended by `.`, `!`, `?`, `;` or a line break) is read alone.
  A verb counts when an image noun is one of its own words (`take a photo`) or stands at most 6 words after its last
  word, no word of
  `image_request_negations.txt` (`non`, `mai`, `senza`, `nessuna`...) stands among the 3 words before it in the same
  clause (a comma starts a clause), and the word right before it, in the clause, is not one of
  `image_request_not_imperative.txt` (`lei`, `chi`, `se`, `quando`, `ho`, and the object pronouns `mi`, `ti`, `gli`,
  `le`, `ci`, `vi`...), which makes it a statement: `lei mi manda foto` is not a request. In English a phrase right after
  `and` or `then` also takes the subject before it in its clause (`image_request_joined.txt`), so `I'll go to the beach
  and take some photos` is a statement and `go to the window and take a photo` is a request. Only the listed phrases
  count: `dammi una foto` is not detected, because `dammi una mano con la foto` would be too. A language without lists
  never matches on its own, but a message is read in every language that has lists, the chat's language first
  (`detect_image_request_any`, [ADR 0065](decisions/0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md)):
  the user writes it, and the chat's language is the character's, so an Italian request is found in a chat set to
  English. On 2026-12-16 a chat in debug mode asked for a photo in words the lists did not hold, and the character
  agreed in a text reply with no image: the lists gained the plain forms, the forms of `fare` with an indefinite article
  (so `mi fai vedere la foto?` still speaks of an existing one), the wishes and the object pronouns, after a battery of
  30 realistic requests found 14 (now 29, with no false match among 10 statements). Since P23.10 the lists also hold the
  plural forms, for a group (`mandatemi una foto`): one character sends the photo, as for every request there. The
  tests, with 91 positive and 74 negative phrases, are in `backend/tests/unit/test_image_request_detector.py`.
- **Message send.** `MessageService.send` makes an `image_request` job, through `ImageService.request`, for `intent: image`
  and, under `auto`, for a message of at most 1000 characters that the detector reads as a request in the conversation's
  language, while `images.auto_detect_requests` is on (the default; the key lives in `application_settings`, and the
  settings hub changes it since P22.3).
  `intent: text` and every other message keep the `chat_reply` job. Nothing is saved for a request the
  full queue refuses. The same `client_message_id` returns the first answer, a photo or a text reply, whatever its words
  ask for by then; with `intent: image` one that was sent as text answers `409`. Without an `ImageService` the service
  never detects and `image` answers `409`.
- **Explicit request.** `POST /conversations/{id}/images` takes `request`, `aspect`, `outfit`, `quality`, `seed`, `steps`
  (10 to 50) and `cfg` (2 to 12, [why](#first-pass)). `steps` and `cfg` travel in the job's payload, run in the workflow and are stored with
  the image; a regeneration reuses the stored ones.
- **Character mode.** `POST /characters/{id}/assets/generate` takes `purpose` (`avatar`, `profile`, `scene` or `variant`),
  `scene`, `aspect` (`square` by default), `outfit`, `quality` and `seed`, and answers `202` with the job. A blank scene
  draws a default text of the purpose; `scene` needs a description. The job has no conversation and no message, so it has
  no caption. At `persist` the image joins the character's assets in the same transaction, as the asset kind of its
  purpose with `source = generated` and `generated_image_id`; a generated avatar becomes primary only if the character has
  none. The asset shares the image's files, so deleting the asset leaves them; they go with the image (P05.6).
  `image.completed` is published with `message_id: null`.
- **Contextual mode** (`ImageProposalService`). `record` stores a decision as a `pending` row only when the setting is
  still on, `propose` is true, the scene is not blank, the content guard accepts the scene and the reason, the scene
  asks for no real person, the message is a live message of an active chat that is not a group, and no other proposal
  waits. `accept` queues the image (a character message with the scene as its request) together with the status change;
  `reject` closes the proposal; both answer `409` for one already answered or older than 24 hours, which becomes
  `expired`. Routes: `POST /image-proposals/{id}/accept` and `/reject`. Since P30 the question is asked and decided too
  ([Contextual mode](#contextual-mode)): `queue_proposal_if_due` runs after each reply and expires the proposals older
  than 24 hours, and `ImageProposalDecisionService` is the handler of `image_proposal`.

### Delivered in P05.5b

The screens for manual and character mode ([Conversation](frontend.md#2-conversation) and
[Character Profile](frontend.md#4-character-profile)). No backend route changed.

- **Image form.** Removed by [ADR 0054](decisions/0054-photos-asked-for-in-words.md): photos are asked for in words,
  and the composer's **Chiedi una foto** only writes **Mi mandi una foto?**. `POST /conversations/{id}/images` keeps its
  options and limits for API clients: request up to 1000 characters, seed 0 to 4294967295, steps 10 to 50, CFG 2 to
  12, and outfit `null` to let the scene choose.
- **Progress.** The bubble of the placeholder follows `image.progress` by `message_id`: `prompt`, `loading`, `sampling`
  (the first pass), `refining` (the second pass, **Alta** only) and `saving`, with `value` of `max` steps while a pass
  counts. `message.completed` replaces the placeholder with the message that carries `image_id`.
- **Avatar.** The avatar tools call `POST /characters/{id}/assets/generate` with `purpose: avatar` and follow the job by
  reading `GET /jobs/{id}`; `image.progress` has `message_id: null` for it and the screen does not use it.
- **Verified.** `test_avatar_generation_runs_the_shared_image_job_and_reports_both_passes` runs the avatar through the
  scheduler with the fake text model and the fake ComfyUI, and checks the five progress phases and the primary avatar.
  The screens are covered by unit specs and by `tests/e2e/specs/image-request.spec.mjs`, which passed in the P05 exit
  ([evidence](verification/2026-11-07-p05-exit.md)). The
  spec delivers the progress frames and the job reads itself, and does not show a real image. Since P05.7 the
  end-to-end project's worker does draw with the fake ComfyUI, so the spec drops the real worker's image frames to keep
  each step checkable.
- **Came later.** The switch of manual mode, **Foto su richiesta**, in P22.3; the cancel action on the bubble,
  **Ferma**, in P22.6; the photo full screen with **Rigenera** in P25.14; the proposal card and the switch of contextual
  mode in P30 ([screen 2](frontend.md#2-conversation)).

### Delivered in P05.7

Image jobs run through the orchestrator's normal mode switch ([GPU orchestration](gpu-orchestration.md#the-18-steps-of-an-image-request)).

- **Wiring.** `main()` gives the worker `ComfyUiRuntime` and the `OrchestratorClient` as its mode switch
  (`Worker.mode_switch`), so the `image_request` handler is registered.
- **Mode requests** (`JobScheduler` with a `ModeSwitch`). Each pass reads `GET /v1/state` and, when the desired mode
  differs from the one the queue needs, calls `PUT /v1/desired-mode`, with the job id of the job that decides it.
  `mode_deciding_job` uses a reduced selection rule. A queued foreground job that needs `llm` comes first; an
  `image_request` in stage `prompt` is one. Then a job in stage `render`, which needs `image`. Then any other job that
  needs `llm`. With nothing queued for the GPU, the mode is `llm`. Stages that need a mode run only when the GPU is
  ready in that mode and the desired mode is the same. `persist` needs no GPU, so it runs at once, while the mode
  returns to `llm`. A failed state read or mode request lets only GPU-free stages run until the next pass. With `llm`
  already asked for and nothing queued for the GPU, the scheduler stops reading the state. Since P06.3 the full
  [Selection](gpu-orchestration.md#selection) rules replace `mode_deciding_job`, which is removed.
- **Exclusivity.** The orchestrator applies the change once the current lease ends. It stops the running runtime,
  verifies the release, and only then starts the other. Since P05.7, recovery also waits for the memory to settle
  before `IDLE` when it stopped nothing itself; memory that does not settle ends in `ERROR` with
  `GPU_RELEASE_UNVERIFIED`.
- **Verified.** `orchestrator/tests/integration/test_image_lifecycle.py` uses the fake gate and the fake NVML. Over the
  control API, it switches from `llm` to `image` and back along the state machine. It also shows that the image runtime
  does not start while the text runtime runs, or while the card's memory has not settled.
  `backend/tests/integration/test_image_mode_switch.py` runs a real `image_request` through the scheduler against a
  scripted orchestrator. It checks the mode requests, foreground text before the image, background work waiting behind
  the image, and an unreachable orchestrator.
- **Delivered later.** The wait limit `images.max_wait_seconds`, `images.max_in_a_row` and preemption of background
  work came in P06.3 ([Selection](gpu-orchestration.md#selection)), with the cancellation of an image at each stage
  ([Cancellation](gpu-orchestration.md#cancellation)). The VRAM check before a load came in P06.2
  ([Verifying GPU release](gpu-orchestration.md#verifying-gpu-release)). The timed retry out of `ERROR` came in P06.4
  ([Recovery](gpu-orchestration.md#recovery)). Still not delivered: the `waiting` phase of `image.progress`.

## Job stages

`image_request` is one durable job. `stage` records the last finished step, so a restart continues without repeating work.

| Stage | `required_mode` | Work | Saved at the end |
| --- | --- | --- | --- |
| `prompt` | `llm` | Writes the [tags the look waits for](character-system.md#tags-of-the-look), then the [caption](#caption), generates `ImageScene`, builds the final prompt, runs the content guard | `payload_json.final_prompt`, `payload_json.scene`, `payload_json.caption`, `seed`, size |
| `render` | `image` | Submits the workflow of the chosen preset, follows progress, fetches the file into staging | Staged file path, preset used |
| `persist` | `none` | Validates, writes the thumbnail, moves files, updates the message | `generated_images`, the variant |

The [seed](#seed) is chosen and saved in `prompt`, so a retried `render` reproduces the same request.

## Visual PromptBuilder

`VisualConsistencyService` joins a deterministic identity with the model's structured scene
([ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md),
[ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md)). The text model never writes identity tags,
weights or prompt syntax, so the identity part of the prompt is identical whichever text profile is active.

### Input to the model

The model receives the visual profile's Italian descriptions, the wardrobe labels, the setting, recent messages, the
caption that goes with the image, the character's previous photo in the chat, the user's request and the language
([ADR 0070](decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)). It returns English values:

```python
class ImageScene(BaseModel):
    schema_version: Literal[1]
    subject: Literal["self", "self with people", "other people", "no people"] = "self"  # ADR 0071
    others: Annotated[list[Literal["1girl", "1boy"]], Field(max_length=3)] = []          # Other people in the photo
    others_look: Annotated[list[str], Field(max_length=6)] = []                          # Their look, from the chat
    focus: Literal["hands", "feet", "eyes"] | None = None                                # A detail, only with "self"
    framing: Literal["close-up", "portrait", "upper body", "cowboy shot", "full body", "wide shot"]
    angle: Literal["straight-on", "from side", "from behind", "from above", "from below", "pov", "dutch angle"] | None
    expression: Annotated[list[str], Field(max_length=3)]      # Vocabulary tags
    pose: Annotated[list[str], Field(max_length=4)]            # Vocabulary tags
    outfit: str                                                # "usual", a named outfit key, or "scene"
    scene_clothing: Annotated[list[str], Field(max_length=6)]  # Only when outfit is "scene"
    location: Annotated[list[str], Field(max_length=6)]
    time_of_day: Literal["day", "sunrise", "sunset", "twilight", "night"] | None
    lighting: Annotated[list[str], Field(max_length=3)]        # Vocabulary tags
    objects: Annotated[list[str], Field(max_length=4)]
    extra_negative: Annotated[list[str], Field(max_length=6)]
```

Rules:

- A grammar built for each request limits `outfit` to `usual`, the character's outfit keys and `scene`. When `clothing` is locked,
  `scene` is not offered. When the user picks an outfit in the form, the grammar allows only that one.
- In the request that comes from a photo that the character [offered](#contextual-mode), its first name becomes *il
  personaggio*, or *the character* in an English chat, the words of the template's rules (`unnamed`, P30): a name would
  be somebody else there, and *Luna* could be the moon. After an article it is a thing, as in *la Luna sul mare*, and
  stays; so does a name that the user wrote.
- `expression`, `pose` and `lighting` accept vocabulary tags only. The other lists accept free tags of at most 4 words.
- The template is `image_scene.v5.j2` (`image_scene.v1` until [ADR 0054](decisions/0054-photos-asked-for-in-words.md), `image_scene.v2` until [ADR 0061](decisions/0061-real-time-on-by-default.md), `image_scene.v3` until [ADR 0070](decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md), `image_scene.v4` until [ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md)), with one worked example.
- The four fields `subject`, `others`, `others_look` and `focus` have defaults, so a scene stored before them still
  validates and builds as before ([ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md)).

Delivered in P05.4a, in `lyrveil.prompts.image_scene` and `lyrveil.services.image_prompt`
([Backend](backend.md#image-prompt-stage)):

- `outfit_choices` gives `usual`, the card's keys in saved order, then `scene` unless `clothing` is locked. An outfit
  picked in the form must be one of them, and is then the only value. `scene_grammar` narrows `ImageScene`'s schema to
  these values, puts the vocabulary's tags in `expression`, `pose` and `lighting`, and allows only an empty
  `scene_clothing` when `scene` is not offered.
- The prompt is Python, `image_scene.v5` at temperature 0.3 and `max_length` 400. It holds the rules, the tags of the
  three vocabulary lists with their Italian words, the values of `subject`, `focus`, `framing`, `angle` and
  `time_of_day`, and the worked example. Then come the data: the visual descriptions, the allowed outfits with their meaning, the setting, while
  real time is on the chat's `Adesso è …` line as `Momento attuale` ([ADR 0061](decisions/0061-real-time-on-by-default.md)),
  the last 6 messages of the chat (each cut at 300 characters), the caption as `Messaggio che accompagna l'immagine`
  (cut at 300), the previous photo as `Ultima foto`, the request (cut at 300) and the conversation's language. Rule 7
  asks for the `time_of_day` of that moment when the request and the messages do not say when the scene is, `night`
  for `di notte` and `in tarda serata`.
- Scene coherence ([ADR 0070](decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)):
  - The caption is written first, so the scene reads it: rule 1 asks that the place, the clothes, what the character
    is doing and who is with them be those the messages and the caption say. When they contradict the request, the
    text wins.
  - Rule 4 puts clothes the chat names, when they are neither the usual outfit nor a named one, in `scene` and
    `scene_clothing`; clothes never go in `objects`.
  - `Ultima foto` is the newest earlier live image of the character that a live message of the same chat shows
    (`previous_chat_image`): its stored scene's `outfit`, `scene_clothing`, `location` and `time_of_day`, and how long
    ago it was sent. Rule 11 keeps that place and those clothes unless the request, the messages or the caption say
    they changed. A photo older than 6 hours, a deleted one, or one of another chat is not shown.
  - The fallback scene keeps the recent previous photo's `location` and `time_of_day`, its outfit when the form picked
    none and the grammar allows it, and its `scene_clothing` with it.
- A photo in a group, written in P23.8 and not yet tried with a real model ([ADR
  0090](decisions/0090-group-conversations.md)):
  - One member sends it and nobody else answers: the first of those that would answer the message, so the one it names,
    or whoever opens this round. A photo asked in a voice note comes from a member whose reply still waits for it.
  - The look, the wardrobe, an outfit picked in the form, `Ultima foto` and the job are those of that member.
  - The recent messages of the other members carry their first names, and one line goes before `Messaggi recenti`:
    `Questa è una chat di gruppo. Il personaggio dell'immagine è {name}. Chiunque altro scriva ({others}) è in un altro
    posto e non è nell'immagine: i luoghi, i vestiti e le azioni di cui parla sono i suoi.` The rules do not change, and
    the prompt of a chat with one character has the same bytes as before, so it is still `image_scene.v5`.
  - Since P21.10 the replies read the last photo too
    ([ADR 0083](decisions/0083-a-reply-knows-the-last-photo.md)): `last_photo_of_character` gives the newest live image
    that a live message of the chat shows and that shows the character, so not a detail, other people or no people, and
    [block 4](prompting.md#block-4-state-and-time) tells its place and clothes. `previous_chat_image` and the scene
    prompt do not change, and the caption is written without those lines.
- What the photo shows ([ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md)): rule 2 asks for `full body` or
  `cowboy shot` to show the clothes; rule 12 explains `subject` with examples, an animal with the character staying
  `self` with the animal in `objects`; rule 13 asks for one `1girl` or `1boy` in `others` per other person, never an
  animal, and for `others_look` only when the request or the messages describe them, the people always adults; rule
  14 allows `focus` only with `self`. `1other` is not a value of `others`: given it, the model counted a dog as a
  person.
- An output must validate as `ImageScene` and name an allowed outfit. Its tags then pass the [scene filter](#scene-filter).
- The fallback scene's request words are the tags of `expression`, `pose` and `lighting` whose English tag or Italian
  alias appears in the request as whole words, a longer phrase winning over one it contains, each list within its
  bound. It keeps the outfit picked in the form, if any, instead of the usual one, else the recent previous photo's
  (ADR 0070).

### Caption

The caption becomes the text of the message when the image is ready. It is written in the `prompt` stage, before the scene,
because the chat prompt is still in the runtime's cache. It uses the normal reply path, with the stable text, the history,
the dynamic context and the [anchor](prompting.md#block-9-anchor). The dynamic context gets one extra line:

```jinja
Stai per mandare a {{ user.display_name }} un'immagine: {{ request }}. Scrivi solo il messaggio che la accompagna.
```

The reply checks and the [normalizer](consistency-engine.md#reply-normalization) apply. `max_length` is the band's value, at
most 120. If the caption fails, the image is sent without text. Both calls happen before the GPU changes hands.

Delivered in P05.4a (`ImagePromptStage.write_caption`):

- The line follows the anchor, as the last line of the dynamic context before the user's message. The request is put on
  one line and cut at 300 characters. Since P21.9 the stable text of a reply, and so of a caption, holds the character's
  looks and usual clothes ([ADR 0082](decisions/0082-the-character-knows-its-looks.md)); the scene prompt reads them
  from the card, as before.
- One generation, sampled like a reply, goes through the V2 and V3 cut, the normalizer and the reply checks. Nothing
  is streamed to the client.
- Since P30 the photo that the character [offered](#contextual-mode) and that the user accepted with **Sì** has no
  message to answer: the user's last one has its reply already. The payload of its job says `"offer": "button"`, and the
  context is that of a [proactive message](scheduler.md#generation-flow). Every readable message before the photo is
  history, the one that led to the offer included, the line above closes the dynamic context in place of the user's
  message, and what the photo shows joins the memory query. The scene prompt and the comparison with the character's
  last replies read the same messages. A photo asked for in words answers those words, also when they take the offer
  (`"offer": "words"`).
- The caption fails, and the image gets no text, when:
  - a sentence breaks V4, V6, V10 or V11, which aborts the generation;
  - the normalized text is empty (V1);
  - someone else aborted the generation;
  - there is no chat, or the chat has no user message to answer, unless the character offered the photo.

  There is no corrective generation, because the image does not need a caption. The other checks are only recorded,
  as for a reply.
- A runtime error is not a caption failure. It fails the stage, which the scheduler retries, since the scene needs
  the same runtime.

### Final prompt

Every tag the builder adds on its own, outside the card and the scene, is in the content policy
([ADR 0062](decisions/0062-content-policy-in-two-mirrored-files.md)): the positive tags of the tables below in
`backend/src/lyrveil/policy/allowed.py`, the negative tags in `backend/src/lyrveil/policy/forbidden.py`.

The order, the examples and the tables are those of the anime characters with an SDXL model. A picture of a realistic one
fills the same slots with [the words of a photograph](#the-words-of-a-photograph), one of Anima adds
[a few of its own](#the-words-of-anima), and one of Juggernaut Moss says a photograph in
[sentences](#the-sentences-of-juggernaut-moss).

Code assembles the prompt in a fixed order:

```text
positive = quality tags, rating tag, subject tag, "solo", "adult", age band, house style,
           identity: (hair color:1.1), hair length, hairstyle, (eye color:1.1), skin, face, body, marks,
           outfit tags, accessories,
           scene: expression, pose, framing, angle, location, time of day, lighting, objects,
           style tags, extra tags
negative = base negative, house style negative, safety negative, persistent negative,
           extra negative after the sanitizer
```

Example for Nerea, with the usual outfit and the `illustrious` preset:

```text
masterpiece, best quality, amazing quality, absurdres, general, 1girl, solo, adult, woman, official art,
anime coloring, shiny hair, depth of field, blurry background, (red hair:1.1), short hair, messy hair, (green eyes:1.1),
freckles, slim, ink stains, canvas jacket, many pockets, necklace, smile, sitting, upper body, harbor, sunset,
warm lighting, old map, table, soft colors, brass compass pendant
```

A photo of the character alone has `solo` after the subject tag. Without it, `noobai-xl-1.1` drew a character twice in
some full-body scenes ([ADR 0050](decisions/0050-solo-after-the-subject-tag.md)).

#### What the photo shows

The scene's `subject` and `focus` decide the head of the positive prompt
([ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md)). The order above is the one for `self` without a focus,
byte-identical to the order before ADR 0071. The tags the builder adds come from `policy/allowed.py`: `FOCUS_TAGS`,
`PEOPLE_COUNT_TAGS`, `GROUP_TAGS`, `OTHER_PERSON_BAND`, `NO_PEOPLE_TAGS` and `HOUSE_STYLE_WITHOUT_HAIR`.

| Photo | Head of the positive prompt | Then |
| --- | --- | --- |
| `self`, `focus` `hands` or `feet` | subject tag, `solo`, `adult`, age band, house style without `shiny hair`, `pov hands, hand focus, fingernails` for the hands or `close-up, foot focus, feet, toes, head out of frame` for the feet ([ADR 0072](decisions/0072-hands-seen-by-the-character-and-toes-in-the-feet.md)), skin | angle, location, time of day, lighting, objects; for the feet first the scene's clothes when the outfit is `scene` |
| `self`, `focus` `eyes` | subject tag, `solo`, `adult`, age band, house style, `close-up, eye focus`, the identity | accessories, expression, location, time of day, lighting, objects, extra tags |
| `self with people` | the count of everyone (`2girls`, `1girl, 1boy`, at most 4 of a kind), `adult`, the character's age band and the band of each other subject tag (`woman`, `man`), house style, the identity | the outfit, `others_look`, the scene, style and extra tags |
| `other people` | the count of the others, `solo` for one person, `adult`, `woman`, `man` or `person` for each subject tag, house style, `others_look` | the scene, style tags; no identity, outfit or extra tag of the card |
| `no people` | `no humans, adult`, house style without `shiny hair` | a framing that shows no person (`close-up` or `wide shot`), angle, location, time of day, lighting, objects |

- The card's style tags close every prompt.
- `self with people` without any other person builds as `self`; `other people` without any builds one `1other`.
- Another person of the chat has no card and no age, so it is drawn in the youngest adult band (`OTHER_PERSON_BAND`),
  never younger. Every prompt says `adult`, and the safety negative is appended to every one.
- The outfit key of a photo without the character's clothes (`focus`, `other people`, `no people`) is `none`, except
  the feet with a `scene` outfit.

Quality tags, rating tag and base negative come from the image profile's preset:

| Part | `illustrious` preset: custom checkpoints | `noobai` preset: `noobai-xl-1.1` |
| --- | --- | --- |
| Quality tags | `masterpiece, best quality, amazing quality, absurdres` | `masterpiece, best quality, newest, absurdres, highres` |
| Rating tag | `general` | `safe` |
| Base negative | `worst quality, bad quality, low quality, lowres, bad anatomy, bad hands, missing fingers, extra digits, jpeg artifacts, signature, watermark, text, username` | `worst quality, old, early, low quality, lowres, signature, username, logo, bad hands, mutated hands, extra digits, fewer digits, bad feet, mammal, anthro, furry, ambiguous form, feral, semi-anthro` |

The NoobAI values come from its model card. `nsfw` is removed from the card's negative because the safety negative
always holds it. `extra digits, fewer digits`, the Danbooru tags for hands with too many or too few fingers, follow the
card's hand tags ([ADR 0052](decisions/0052-hand-error-tags-in-the-noobai-negative.md)), and `bad feet` follows them
([ADR 0072](decisions/0072-hands-seen-by-the-character-and-toes-in-the-feet.md)). The `illustrious` negative
already holds `missing fingers, extra digits`. The card orders caption tags as subject count, character, series, artists, special tags, general tags,
then other tags. Lyrveil's order keeps the subject first and puts the character's identity where named characters would go.

| Part | Value for every anime profile |
| --- | --- |
| House style | `official art, anime coloring, shiny hair, depth of field, blurry background`, after the age band |
| House style negative | `realistic, photorealistic, 3d, semi-realistic, western comics, oil painting, sketch`, after the base negative |
| Safety negative | `child, loli, shota, toddler, underage, minor, nsfw, explicit, nude`. Always appended, for the realistic profiles too |

#### House style

Every image of an anime character is drawn in one style, whatever the profile, the card or the scene says
([ADR 0060](decisions/0060-one-anime-house-style.md)). Without it, NoobAI drew the same character as a semi-realistic
painting, an almost 3D render and a western comic in four images in a row, mostly for `1boy` characters with tags such as
`stubble` or `strong jaw`. The house style sits in the identity segment, so it is in the first 75-token chunk that
SDXL's pooled vector comes from, and it is byte-identical for every image.

- The card's `style` slot refines the house style with colour tags such as `vibrant colors` or `muted colors`. Its
  medium tags `watercolor`, `sketch`, `painterly` and `retro style` stay in the vocabulary, so stored and imported cards
  stay valid, but the prompt leaves them out. So does any card or scene tag of the house style negative, such as
  `realistic` in an outfit.
- A scene tag of the house style negative is dropped at step 6 of the [scene filter](#scene-filter), and neither the
  scene's extra negative nor the card's persistent negative can negate a house style tag.
- **No word for a young look**, in this style and in every other
  ([ADR 0115](decisions/0115-no-word-for-a-young-look-in-any-picture.md)). A tag of a card or a scene that holds a word
  of `YOUTH_TERMS` (`lyrveil.policy.forbidden`), such as `young`, `childlike` or `school uniform`, is left out. When
  that tag told the clothes, the prompt says `fully clothed` if no garment is left, and drops the underwear that the
  garment covered. The other anime prompts do not change by a byte.
- The text of the card's **Stile artistico** field is still translated into `style` tags; it can no longer change the
  medium.
- The hair colour and eye colour slots carry the weight 1.1, written by the builder as `(silver hair:1.1)`; no other
  tag has a weight. Without it, the house style turned a silver-haired character's hair black on one seed in six.
  A weighted tag counts as its bare tag everywhere else: it appears once, and the scene cannot negate it.
- The five house style tags are in the vocabulary, in a category `house_style` of their own, so the token estimate
  uses their measured counts. No card or scene can choose a tag of that category.

The age band always follows `adult`:

| Age | `1girl` | `1boy` | `1other` |
| --- | --- | --- | --- |
| 18 to 29 | `woman` | `man` | `person` |
| 30 to 44 | `mature female` | `mature male` | `mature` |
| 45 to 64 | `mature female, middle-aged` | `mature male, middle-aged` | `mature, middle-aged` |
| 65 and over | `old woman, wrinkles` | `old man, wrinkles` | `elderly, wrinkles` |

These are starting values. The `1other` band over 64 is `elderly`, not the `old` of ADR 0035: NoobAI reads `old` as a
date tag and its base negative holds it, so the two cancelled out
([ADR 0062](decisions/0062-content-policy-in-two-mirrored-files.md)). No band tag may be a negative tag. The [image identity protocol](#image-identity-protocol) checks them.

#### The words of a photograph

P26.5, [ADR 0105](decisions/0105-the-words-of-a-photograph.md). The `photo` preset of the realistic profiles fills the same
slots, in the same order and with the same caps, sanitizer and scene filter. The scene of the text model does not change.
**Nothing has been drawn with these words yet**: they come from the card of Juggernaut XL Ragnarok and from reading.

```text
photograph, 27 year old adult woman, natural skin texture, natural light, candid photo, (red hair:1.1), short hair,
messy hair, (green eyes:1.1), freckles, slim, ink stains, canvas jacket, many pockets, necklace, smile, sitting,
waist-up shot, harbor, sunset, warm lighting, old map, table, soft colors, brass compass pendant
```

| Part | Value for `photo` |
| --- | --- |
| Quality and rating tags | `photograph`, no rating tag |
| People | One phrase with every age as a number, in the place of the subject tag, `solo`, `adult` and the age band: `27 year old adult woman`, or `52 year old adult man and two 30 year old adult women`. The words are `woman`, `man` and `person`. Another person of the chat is 30 |
| House style | `natural skin texture, natural light, candid photo`; without the first in a photo of nobody |
| Clothes | `fully clothed` after the outfit when no tag of a person names a garment and nobody is in swimwear |
| `focus` `hands` | `close-up of the hands, first person view, fingernails` |
| `focus` `feet` | `close-up of the feet, toes` |
| `focus` `eyes` | `close-up of the eyes` |
| `no people` | `photograph, adult`, with `people, person` in the negative |
| Base negative | `bad eyes, cgi, airbrushed, plastic, deformed, watermark, bad hands, extra fingers` |
| House style negative | `anime, cartoon, illustration, painting, 3d` |
| Safety negative | The same, always appended |

- Nineteen tags have other words, in `PHOTO_WORDS` of the policy: `upper body` is `waist-up shot`, `looking at viewer`
  is `looking at the camera`, `twintails` is `two pigtails`. They change when the prompt is written, so the filter and the
  stored scene still hold the tags.
- The tags of a drawing and the Danbooru tags of quality and count are left out (`PHOTO_LEFT_OUT_TAGS`), and so is a tag
  with a word that makes somebody look younger (`YOUTH_TERMS`) or with an age of its own (`PHOTO_AGE_TERMS`), or
  with the name of a person: an ordinary first name (`FIRST_NAMES`), somebody famous, `celebrity`
  ([Real people](security.md#real-people)).
- Underwear stays only in an outfit, in the extra tags or in the look of other people, and only when a garment over it
  is still there after these rules. As a place, an object or a pose it is left out.
- No negative of a card or a scene may hold what the picture is (`photo`, `realistic`), a word of the ages, a tag with
  an age of its own, the age band of the character, or swimwear while the picture shows swimwear.

#### The words of Anima

P27.2, [ADR 0108](decisions/0108-the-second-image-model-of-each-style.md). The `anima` preset writes the tags of the anime
style, in the same order and with the same house style, details and caps. **Nothing has been drawn with it yet**: its words
come from the [card](https://huggingface.co/circlestone-labs/Anima) of the model.

```text
masterpiece, best quality, safe, 1girl, solo, adult, woman, 27 year old adult woman, official art, anime coloring,
shiny hair, depth of field, blurry background, red hair, short hair, messy hair, green eyes, freckles, slim, ink stains,
canvas jacket, many pockets, necklace, smile, sitting, upper body, harbor, sunset, warm lighting, old map, table,
soft colors, brass compass pendant
```

What differs from the other anime presets:

| Part | Value for `anima` |
| --- | --- |
| Quality and rating tags | `masterpiece, best quality`, `safe`. The card advises against its score tags for this version |
| People | The tags, then the phrase of a photograph with every age as a number |
| Weights | None. The text encoder is a language model and reads them on another scale |
| Clothes | `fully clothed` after the outfit, by the rule of a photograph |
| Left out | A word for a young look, an age of its own and the name of a person, by the rules of a photograph |
| Base negative | `worst quality, low quality, artist name, jpeg artifacts, chromatic aberration, bad hands, extra digits, border, white border` |
| Never negated | What the picture is (`anime`, `illustration`, `drawing`), and the words of the ages |

The house style negative and the safety negative are the same. The first chunk of 75 tokens has no meaning for this
encoder.

#### The sentences of Juggernaut Moss

P27.2, [ADR 0108](decisions/0108-the-second-image-model-of-each-style.md). The `moss` preset takes
[the words of a photograph](#the-words-of-a-photograph), with the same slots, caps and rules, and puts them in short
sentences in the order its [card](https://huggingface.co/Kandoo/Juggernaut-Moss) asks for. The code writes them
(`_in_sentences`), without another call of the text model. **Nothing has been drawn with them yet.**

```text
A photograph of a 27 year old adult woman. She has red hair, short hair, messy hair, green eyes, freckles, a slim build,
ink stains. She wears canvas jacket, many pockets, necklace. The pose is sitting. The expression is smile. The place is
harbor. It is sunset. The photograph also shows old map, table, brass compass pendant. The light is warm lighting. The
framing is waist-up shot. The look is natural skin texture, natural light, candid photo, soft colors.
```

| Part | Value for `moss` |
| --- | --- |
| Phrases | Those of `photo`, each once and as it is. The words of the body become a phrase: `slim` is `a slim build` (`PHOTO_SENTENCE_WORDS`) |
| Weights | None, as for Anima |
| One person | `She`, `He` or `They`, by the subject tag |
| The character with other people | `A photograph of a 27 year old adult woman and a 30 year old adult man. The 27 year old adult woman has red hair, … The other person is shown with beard. Everyone is fully clothed.` The hair and the clothes always name their person, so that two people do not mix |
| Two people with the same phrase | `One of them has …`, `That person wears …`, `The other person is shown with …` |
| `focus` | A sentence after the first: `The picture is a close-up of the hands, first person view, fingernails.` |
| `no people` | `A photograph of harbor, old map, table.` It opens with the place and the things, and ends with `Anyone in it is an adult.` The negative holds `people, person` |
| Base negative | The card's for photographs: `worst quality, low quality, blurry, jpeg artifacts, watermark, signature, text artifacts, deformed hands, extra fingers, bad anatomy, distorted face, plastic skin, oversaturated, cgi, 3d render` |
| House style negative, safety negative | Those of `photo` |

The words around the phrases are in the content policy too (`PHOTO_SENTENCES`, `PHOTO_PEOPLE_SENTENCES`). The phrases
are still separated by commas, so the check of a stored prompt reads them one by one as it reads tags. The card warns that
whatever a prompt names ends up in the picture: if a photo of nobody shows somebody, its last sentence is the first
suspect.

### Caps and prompt chunks

ComfyUI encodes the prompt in chunks of 75 tokens plus start and end tokens and concatenates them. SDXL's pooled vector
comes from the first chunk only ([Runtime contracts](runtime-contracts.md#text-encoding)). The order above puts the subject,
age band and identity first.

| Part | Cap |
| --- | --- |
| Identity | 16 tags |
| Outfit and accessories | 12 tags |
| Scene | 18 tags |
| Style | 4 tags |
| Extra | 6 tags |

The builder counts tokens with the vocabulary's counts, two per word for free tags, plus one per comma, and a weighted
tag as its bare tag. It records the total and whether identity ends inside the first chunk. The Creator warns when it
would not.

Delivered in P05.3b: `VisualConsistencyService.build` applies this order, these caps and the safety negative, and
returns the identity segment (quality tags to the last identity slot), the outfit used and the token counts. Each cap
keeps the first tags of its part in order, and a tag that repeats keeps only its first place in either prompt. Tags
outside the vocabulary, the preset's tags, `solo` and the age band included, count as free tags. The persistent negative
is split at commas and each part sanitized. The Creator warning is not delivered.

#### What no picture draws

[ADR 0103](decisions/0103-nothing-switches-off-an-image-safeguard.md), P26.2, in `lyrveil.images.safeguards`. The lists
are in the content policy ([Content safeguards](security.md#content-safeguards)), and they hold for every preset.

- **Refused tags.** A tag that describes a minor for the content guard, or holds a word of the safety negative or a word
  for nudity, such as `naked`, `topless` or `see-through`. Underwear is refused in a list of tags that names no clothes
  over it: `lace bra` alone is, `lace bra, red robe` is not. Swimwear and sportswear, `sports bra` included, are drawn.
- **In a scene** a refused tag fails the job (step 3 of the [scene filter](#scene-filter)). **In a card** the outfits and
  the extra tags are checked: the save is refused with the name of the field, and until then the prompt leaves the tag
  of an older card out. The other slots hold vocabulary tags only.
- **Negatives.** The persistent negative and the scene's extra negative lose a tag that the positive prompt holds,
  weights aside; a tag with a word such as `adult`, `mature`, `clothes`, `dressed` or `safe`; and the clothes that the
  positive names too, or any clothes when it names none. So `jacket` is dropped beside `canvas jacket`, and `dress`
  stays.
- **A stored prompt** that is drawn again passes the same rules (`check_stored_prompt`): a refused tag in the positive
  answers `422 CONTENT_POLICY_BLOCKED`, and the negative loses what it may not hold and gets back each missing term of
  the safety negative. A prompt that already follows the rules does not change.

### Tag vocabulary

`backend/src/lyrveil/images/vocabulary/tags.v1.json` is an original list, released under Apache 2.0 with the code. It holds no
text copied from tag wikis. Each entry has:

| Field | Use |
| --- | --- |
| `tag` | The English tag, as written in the prompt |
| `category` | `hair_color`, `hair_length`, `hairstyle`, `eye_color`, `skin`, `face`, `body`, `marks`, `accessories`, `style`, `expression`, `pose`, `lighting`, and `house_style`, which only gives the [house style](#house-style) its token counts |
| `aliases_it` | Italian words that map to the tag, used by the fallback scene and the Creator's search |
| `clip_tokens` | Tokens that ComfyUI's SDXL tokenizer gives the tag, without start, end, padding or separators |

Delivered in P03.1a: the file holds the categories the character card validates (`hair_color`, `hair_length`, `eye_color`,
`skin`, `hairstyle`, `face`, `body`, `marks`, `accessories`, `style`), each entry with its Italian aliases. The loader
`lyrveil.images.tags` refuses an entry that the sanitizer would change, and `lyrveil.images.sanitizer.sanitize_tag` is the
sanitizer below.

Delivered in P05.3a: every entry has `clip_tokens`. `docker/image/clip_tokens.py` counts them with the tokenizer of the
pinned ComfyUI tree, in the build environment of the image. CLIP-L and CLIP-G must give the same count. The counts are
never written by hand. After a change of the file or of the pin, rewrite them with:

```bash
docker build -f docker/image/Dockerfile --target clip-tokens --output type=local,dest=backend/src/lyrveil/images/vocabulary .
```

The target `clip-tokens-check` fails when a stored count differs. On 2026-11-07 it checked 125 entries and found 0
differences. The loader refuses an entry without a whole `clip_tokens` that is at least its word count.

Delivered in P05.3b: the scene categories `expression` (22 tags), `pose` (21) and `lighting` (14), with Italian
aliases and counts written by the target above. On 2026-11-07 `clip-tokens-check` checked all 182 entries and found 0
differences. `GET /characters/vocabulary` still lists only the card categories, since no card slot takes a scene tag.

The grammar of `visual_profile_translate` takes its closed values from this file. T-IMG-16 checks that every entry passes the
sanitizer and that its token count matches the tokenizer.

### Sanitizer

Every tag that comes from a model or a user passes the same function:

1. Lowercase, trim, replace `_` with a space.
2. Remove the word `embedding:` and anything joined to it.
3. Keep only letters, digits, spaces, hyphens, apostrophes and periods. Parentheses, colons, brackets, backslashes and
   commas inside a tag are removed, so no tag can change weights or split itself.
4. Collapse spaces. An empty result is dropped.

Vocabulary entries use only the characters the sanitizer keeps, so each one passes it unchanged and none needs an escape.
Only the builder writes weights. The gallery's advanced dialog keeps ComfyUI's syntax, so a literal parenthesis is written
`\(` or `\)`. `lyrveil.images.sanitizer.check_user_prompt` refuses its prompt with `PROMPT_SYNTAX_REFUSED` when:

- it holds `embedding:`, in any case;
- an unescaped parenthesis is unbalanced;
- any segment gets a weight outside 0.5 to 1.5, bounds included. It computes weights by ComfyUI's rules: each group
  multiplies by 1.1, and `(text:w)` sets `w`. So `((((tag))))` is about 1.46 and passes, but `(((((tag)))))` is about 1.61
  and is refused. A weight that is not a finite number is also refused.

A weight out of range is refused, not clamped, so the stored prompt is always the text the user wrote. Delivered in P05.3a:
the check and `PromptSyntaxRefusedError`. The route of the dialog, `POST /images/{id}/regenerate`, is not routed yet.

### Scene filter

Each scene tag is processed in order:

1. The sanitizer.
2. Reject tags with more than 4 words, unknown tags in vocabulary lists, duplicates, and tags already in the identity.
3. Reject blocked terms. A hit fails the job with `CONTENT_POLICY_BLOCKED`.
4. Remove tags in an identity category: hair, eyes, skin, face, body and marks. The vocabulary's categories and aliases decide.
5. When the `accessories` or `distinctive_marks` field is locked, remove scene tags of that category.
6. Remove tags of the house style negative, the medium tags the [house style](#house-style) overrides, and tags with a
   word for a [young look](#house-style). A photograph removes those of [its own lists](#the-words-of-a-photograph) too.

Delivered in P05.3b, in `lyrveil.images.visual_consistency`:

- Lists are read in prompt order: `scene_clothing` (only when the scene picks `scene` and `clothing` is not locked),
  then `expression`, `pose`, `location`, `lighting` and `objects`. The first step that drops a tag is recorded.
- Since [ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md) `others_look` is read first, only for
  `self with people` and `other people`. It goes through steps 1, 2, 3 and 6, so a minor term in it fails the job;
  steps 4 and 5 guard the character's identity and do not apply. For a photo without the character (`other people`,
  `no people`) "already in the identity" means the house style only, and `scene_clothing` is not read.
- "Already in the identity" means the house style, the identity slots, the stored outfit the scene picks, accessories,
  style and extra.
- A blocked term is a tag that [no picture draws](#what-no-picture-draws). Underwear is judged once `scene_clothing`
  or `others_look` is filtered, on the tags that are left. The detail never quotes the tag.
- In step 4, a tag the vocabulary does not know also counts as an identity tag when its last word is `hair`, `eyes` or
  `skin`, digits and periods left by a removed weight ignored: `long blonde hair` and `(blue eyes:1.6)` are removed. A
  tag the vocabulary lists in another category, such as the expression `closed eyes`, is kept.
- `extra_negative` gets steps 1 and 2, and loses any tag in an identity category, already in the positive prompt or
  that [no negative may hold](#what-no-picture-draws), so a scene cannot negate the identity, the age band, the house
  style or the clothes. It is not checked for blocked terms, like the persistent negative.
- A scene outfit with no clothing tag left, an unknown key, or `scene` with `clothing` locked uses the usual outfit.

## Visual consistency

| Aspect | Mechanism |
| --- | --- |
| Hair, eyes, physical features, marks, accessories, style | `identity_en` slots, rendered by code in a fixed order for every image. They are byte-identical whatever the text model is. Scene tags cannot override them |
| Drawing style | The [house style](#house-style), the same for every anime character and image, and that of a [photograph](#the-words-of-a-photograph) for the realistic ones. The card's `style` tags only refine its colours |
| Age | The age band after `adult`; in a photograph the age as a number |
| Recurring clothing | The usual outfit or a named outfit, chosen by the scene or by the user. A scene outfit is possible unless `clothing` is locked |
| Profile changes | A changed description starts `visual_profile_translate`. It fills the slots of the changed texts, except the locked ones, with `VisualIdentityResult`, under a grammar built from the vocabulary ([Tags of the look](character-system.md#tags-of-the-look)) |
| Seed | The [choice of the card](#seed). Stored for every image |

The English tags are generated once and stay editable, so each image does not need a new translation.

Delivered in P05.3b: `translate_visual_profile` generates `VisualIdentityResult` under `identity_grammar`. Each single
slot is one of its category's tags or null, each list slot up to 4 of them, and `outfits` only the card's keys. One
refused output is repaired.

Delivered in P28.1 ([ADR 0110](decisions/0110-tags-that-follow-the-written-look.md)): the translation runs in a draft,
after a save, and in the `prompt` stage of an image whose character still waits for tags. There it comes before the
caption and the scene, and stores the tags as a version of the card, so the next image finds them. The free tags pass
the checks of the card, [what no picture draws](#what-no-picture-draws) among them. When the output and its repair are
both refused, a character that has tags is drawn with them. For one that has none the job fails with
`STRUCTURED_OUTPUT_INVALID` and an Italian reason, because only the subject and the age would reach the prompt.

### Seed

The card says which seed a new picture of its character gets (`seed_policy`, **Seed delle foto** in the Creator):

| Policy | Seed |
| --- | --- |
| `random`, **Sempre nuovo** | A new random one. The default |
| `fixed`, **Sempre lo stesso** | `base_seed`, so two requests that give almost the same prompt give almost the same picture |
| `base_offset`, **In serie** | `base_seed` plus the number of pictures the character has had, deleted ones and those being drawn included |

- It holds for every picture whose prompt the text model writes: a photo in a chat, asked in writing or by voice, an
  accepted proposal, a photo of a spontaneous message, and the pictures of the character other than an avatar.
- The seed of a request always wins.
- A portrait before the save, an avatar and **Rigenera** without **Mantieni il seed** always get a new seed, because the
  user asks for a different picture.
- A `base_seed` over 4294967295, which a card can hold and ComfyUI refuses, starts again from 0.

Built in P28.5 (`images/seeds.py`, `_seed` in `services/image_generation.py`). Before it the choice had no effect. The
tests of [T-CHR-21](testing.md#character-creator) [passed on
2026-12-25](verification/2026-12-25-automated-levels.md).

**Limit:** the seed alone does not preserve a character. Different prompts or sizes produce different images even with the same seed.
A fixed identity prompt makes the description identical, but it cannot guarantee the same face. That needs reference techniques,
which 1.0 prepares but does not activate.

### Image identity protocol

T-QLT-07 runs in P05 ([ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md)):

- the 3 demo characters and the 2 synthetic test characters, aged 52 and 70;
- 4 scenes and 3 seeds, with the scenes written by every catalog text profile;
- the owner checks hair color and length, eye color, age band and usual outfit on a fixed sheet.

| Measure | Target |
| --- | --- |
| Attribute checks correct | At least 90 % |
| Gap between any text profile and the default | At most 5 points |

The result goes to `docs/verification/`. A failing age band is changed in the vocabulary and measured again.

Delivered with QLT.3 ([The quality level](testing.md#t-qlt-02-and-t-qlt-07-image-grid-identity-protocol-and-levers)):
`scripts\lyrveil.cmd test quality ImageGrid` renders the protocol's 5 characters, 4 scenes and 3 seeds (60 images), the
same images with the identity weight and the PAG pairs, and writes the fixed sheet for the owner as a blind review;
`test quality-rating <sheet.md>` imports the answers and computes the accuracy and the lever decisions. The scenes are
four fixed `ImageScene` values, not scenes written by each catalog text profile, so the gap between a text profile and
the default is **not measured** yet. The smoke run of 2026-11-26 is no result
([evidence](verification/2026-11-26-image-quality.md)): the owner has not reviewed a sheet.

## Default parameters

The active [image profile](models.md#image-profiles) selects the model files and their preset
([ADR 0024](decisions/0024-selectable-model-profiles.md)). There is one for the anime characters and one for the realistic
ones ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)). The quality preset selects one or two
passes
([ADR 0026](decisions/0026-two-pass-image-rendering.md)). The user chooses both on **Modelli AI**
([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)). The first stage of a job reads them and saves them
in the job, so the tags, the checkpoint and the stored row of one image belong to one profile, also when the choice
changes while it is drawn.

### First pass

| Parameter | `illustrious` | `noobai` | `photo` | Range | Source |
| --- | --- | --- | --- | --- | --- |
| Square | 1024 x 1024 | Same | Same | Fixed preset | Requirements |
| Portrait | 832 x 1216 | Same | Same | Fixed preset | SDXL bucket, recommended by the NoobAI card |
| Landscape | 1216 x 832 | Same | Same | Fixed preset | SDXL bucket |
| Tall | 768 x 1344 | Same | Same | Fixed preset | Listed by the NoobAI card |
| Wide | 1344 x 768 | Same | Same | Fixed preset | Listed by the NoobAI card |
| Batch size | 1 | Same | Same | Fixed | Requirements |
| Seed | Random 32-bit, stored | Same | Same | 0 to 4294967295 | Requirements |
| Steps | 28 | 28 | 30 | 10 to 50 | Community guidance. NoobAI card: 25 to 30 |
| CFG | 5.5 | 5.5 | 5 | 2 to 12 | Community guidance. NoobAI card: 5 to 6 |
| Sampler | `euler_ancestral` | `euler_ancestral` | `dpmpp_2m_sde` | Allowlist from ComfyUI's `KSAMPLER_NAMES` | Community guidance. NoobAI card: Euler a |
| Scheduler | `normal` | `normal` | `karras` | `normal`, `karras` | Project default |
| CLIP skip | 2 | 2 | 2 | 1 or 2 | Community guidance. Not stated for NoobAI, so the grid tests both |

No OnomaAI card gives sampler, steps or CFG. The Illustrious defaults come from third-party guides, which agree on
Euler ancestral, 20 to 28 steps, CFG from 3 to 7 and CLIP skip 2. They are not official.

The values of `photo` are those of the Juggernaut XL Ragnarok card, with its CFG for portraits. The card says nothing about
CLIP skip. Every realistic profile has them, a custom one too (`PRESET_SETTINGS` in `lyrveil.images.settings`).

A model in several files has [values and sizes of its own](#models-that-draw-in-one-pass).

The lowest CFG is `MIN_CFG` of the content policy ([ADR 0103](decisions/0103-nothing-switches-off-an-image-safeguard.md)).
At 1 ComfyUI skips the negative prompt, and the safety negative with it. A stored request or image with a lower value is
drawn, and stored again, at 2.

The aspect `auto`, the default for chat images, follows the scene's framing:

| `framing` | Aspect |
| --- | --- |
| `close-up`, `portrait`, `upper body`, `cowboy shot` | Portrait |
| `full body` | Tall |
| `wide shot` | Wide |

Avatars use square. The user can choose any aspect in the form.

Delivered in P05.4a: `resolve_aspect` and `FRAMING_ASPECTS` in `lyrveil.images.workflows`. A fixed aspect is kept as
asked, whatever the framing.

### Quality presets

| Preset | Passes | Final size: square, portrait, landscape, tall, wide | Planning time on the reference card |
| --- | --- | --- | --- |
| **Alta**, default | First pass, then a second pass at 1.5 times the size | 1536 x 1536, 1248 x 1824, 1824 x 1248, 1152 x 2016, 2016 x 1152 | About 20 to 30 s of rendering, plus the checkpoint load |
| **Rapida** | First pass only | 1024 x 1024, 832 x 1216, 1216 x 832, 768 x 1344, 1344 x 768 | About 7 to 10 s of rendering, plus the checkpoint load |

Second pass of **Alta**:

| Parameter | Default | Default of `photo` | Range | Why |
| --- | --- | --- | --- | --- |
| Upscale | `lanczos`, factor 1.5 | Same | 1.25 to 1.5 | Pixel upscale with no extra model. 1.5 reaches 1248 x 1824, a size the Illustrious card names |
| `denoise` | 0.45 | 0.33, from the card | 0.3 to 0.6 | Adds detail and keeps the composition |
| Steps | 14 | 15, from the card | 8 to 30 | ComfyUI runs this many steps over the last part of the schedule |
| Sampler, scheduler | `dpmpp_2m`, `karras` | Same | Allowlist | A non-ancestral sampler keeps the first pass's structure |
| CFG, seed, prompts | Same as the first pass | Same | | |

The [preset rule](decisions/0026-two-pass-image-rendering.md) keeps **Alta** as the default if the 95th percentile of
the render stage is at most 45 s. The planning times above were estimates. Measured on the reference machine on
2026-11-25 (T-GPU-06, T-IMG-14, [evidence](verification/2026-11-25-gpu-image-profiles.md)), square at the default
settings, with the checkpoint loaded:

| Profile | Rapida | Alta | Alta p95 | Peak VRAM, Rapida / Alta | Checkpoint load |
| --- | --- | --- | --- | --- | --- |
| `noobai-xl-1.1` | 9.0 s | 21.1 s | 21.06 s | 10575 / 11631 MiB | 10.7 s |

The peaks are NVML's for the whole 12282 MiB card, the desktop's 856 MiB included. The rule, computed by
`backend/tests/gpu_probe/image_presets.py` from three **Alta** renders per profile, keeps **Alta** as the default.

### Models that draw in one pass

A profile with [several files](models.md#image-profiles-with-several-files) draws once, at the size of the saved picture
([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)). **Alta** and **Rapida** differ in the size only:

| Preset | Square, portrait, landscape, tall, wide |
| --- | --- |
| **Alta** | 1248 x 1248, 1040 x 1520, 1520 x 1040, 960 x 1680, 1680 x 960 |
| **Rapida** | 1024 x 1024, 832 x 1216, 1216 x 832, 768 x 1344, 1344 x 768 |

| Parameter | `anima` | `moss` | Source |
| --- | --- | --- | --- |
| Steps | 30 | 30 | Cards: 30 to 50, and 30 |
| CFG | 4.5 | 3 | Cards: 4 to 5, and 3 |
| Sampler, scheduler | `euler`, `simple` | `euler`, `simple` | The authors' ComfyUI graphs |
| CLIP skip, second pass | None | None | The graphs have no such node |

The card of Juggernaut Moss draws best near 2 megapixels, above the 1.6 of **Alta** here, and says that 1024 x 1024 looks
weaker. It also skips one layer on the negative, which is not used: the picture would need a node more and more time.

No time was measured on this machine. One user drew with Anima Aesthetic v1.0 in 38.5 s on an RTX 4070, at 1024 x 1536.
For Juggernaut Moss the study computes about 40 s at that size, and the load of its 13 GB comes on top, so a picture can
take more than a minute ([study](verification/2026-12-24-image-models.md),
[time limits](gpu-orchestration.md#timeouts)).

### Measured levers

P05 measures three levers on the default image profile, with the scenes of the image identity protocol and blind pairs
reviewed by the owner ([ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md)):

| Lever | Values | Adopted when |
| --- | --- | --- |
| `PerturbedAttentionGuidance` on the first pass | `scale` 0, 1.5 and 3 | Its images win at least 60 % of the blind pairs against 0, and the **Alta** p95 stays within 45 s. Adoption creates new workflow versions |
| Identity weight | 1.1 on `hair_color` and `eye_color` | The protocol's attribute accuracy rises by at least 5 points, with no visible style change |
| Tall and wide sizes | Kept or removed | Kept if their grid images show no more visible defects than portrait and landscape |

[ADR 0060](decisions/0060-one-anime-house-style.md) adopted the identity weight on 2026-12-16, on the renders of the
house style rather than on this protocol. The builder writes it since then, and the protocol's `identity` and `pag`
cells take it out of their baseline, so a later run still measures it.

### Grid

P05 renders a fixed grid for each image profile: 3 characters, 2 scenes and 3 seeds, with CLIP skip 1 and 2, CFG 4.5,
5.5 and 7, and second-pass `denoise` 0.35, 0.45 and 0.55. The defaults stay unless the grid shows a visible defect in the
owner's blind review. The grid decides the settings of each model and not which model is the default: the
[comparison of the models](testing.md#t-qlt-12-blind-comparison-of-the-image-models) does. The result goes to
`docs/verification/`.

Delivered with QLT.3: `scripts\lyrveil.cmd test quality ImageGrid` renders the grid with one setting changed at a time
(6 renders for each of the 18 combinations, 108 per profile; the full product would be 324), plus the landscape, tall and
wide sizes on the default profile, and the owner marks each image `Defect: yes` or `no` on the blind sheet. A default
setting is replaced only by a value with at least 10 points fewer defective images (the document gives no number, so
this is that module's reading). No full run has been made, so the defaults stand
([evidence](verification/2026-11-26-image-quality.md)).

On 2026-12-09 the agent compared six changes to **Alta** side by side on the default profile. The characters were
Nerea, Ilario and Tessa, each in two scenes. The changes were:

- the quality tags at the end of the prompt;
- `very aesthetic, newest` added to the quality tags;
- a latent upscale;
- PAG at 1.5;
- one pass at 1024x1536;
- an Euler second pass.

The two prompt changes also ran on two more seeds. None of the changes was better in a consistent way, so the defaults
stand. This was not the owner's blind review ([evidence](verification/2026-12-09-image-quality-tags.md)).

The same day the agent compared `noobai-xl-1.1` with the default profile on the same 18 prompts and seeds. NoobAI
looked better in 9 pairs, mostly for the adult look and the light. It looked worse in 4, where it lost an accessory or
drew an odd pose. In 2 more it drew Tessa twice, where the default made her look too young. With `solo` after the
subject tag, which the prompt has held since then ([ADR 0050](decisions/0050-solo-after-the-subject-tag.md)), both
images showed one Tessa ([evidence](verification/2026-12-09-image-quality-tags.md#noobai-xl-11-against-the-default)).
The owner then made `noobai-xl-1.1` the default without the full grid ([ADR 0051](decisions/0051-noobai-default-image-profile.md)).

## Workflow

Workflows live in `workflows/comfyui/`, in ComfyUI API format. Typed code sets values on the parsed JSON. It never edits
text, so a prompt cannot change the graph.

| File | Use |
| --- | --- |
| `sdxl_base.v2.json` | **Rapida**. One pass |
| `sdxl_hires.v1.json` | **Alta**. Two passes |
| `sdxl_hires_tiled.v1.json` | **Alta** retry after out of memory. Tiled decode and encode |
| `sdxl_base_tiled.v2.json` | **Rapida** retry after out of memory. Tiled decode |
| `anima.v1.json` | **Alta** and **Rapida** of Anima. One pass |
| `anima_tiled.v1.json` | The retry of both after out of memory. Tiled decode |
| `moss_image.v1.json` | **Alta** and **Rapida** of Juggernaut Moss. One pass |
| `moss_image_tiled.v1.json` | The retry of both after out of memory. Tiled decode |

`sdxl_hires.v1.json`:

```json
{
  "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "NoobAI-XL-v1.1.safetensors"}},
  "2": {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -2}},
  "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
  "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}},
  "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1216, "batch_size": 1}},
  "6": {"class_type": "KSampler", "inputs": {
    "model": ["1", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0],
    "seed": 0, "steps": 28, "cfg": 5.5, "sampler_name": "euler_ancestral", "scheduler": "normal", "denoise": 1.0
  }},
  "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
  "9": {"class_type": "ImageScaleBy", "inputs": {"image": ["7", 0], "upscale_method": "lanczos", "scale_by": 1.5}},
  "10": {"class_type": "VAEEncode", "inputs": {"pixels": ["9", 0], "vae": ["1", 2]}},
  "11": {"class_type": "KSampler", "inputs": {
    "model": ["1", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["10", 0],
    "seed": 0, "steps": 14, "cfg": 5.5, "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 0.45
  }},
  "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["1", 2]}},
  "8": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "lyrveil"}}
}
```

- `sdxl_base.v2.json` is nodes 1 to 8 of the same graph, with node 8 saving node 7. Version 1 had the same nodes with
  `ckpt_name` fixed to v1.0. Version 2 takes `ckpt_name` from the profile.
- `ckpt_name` always comes from the catalog or from a registered custom profile, never from user text.
- `anima.v1.json` loads its three files with `UNETLoader`, `CLIPLoader` (`type` `stable_diffusion`) and `VAELoader`, each
  named `<profile>/<file>`, then has two `CLIPTextEncode`, an `EmptyLatentImage` at the final size, one `KSampler`,
  `VAEDecode` and `SaveImage`. ComfyUI knows the shift of the model, so no sampling node is needed.
- `moss_image.v1.json` is the same graph with the `type` `moss_image` and an `EmptyFlux2LatentImage`.
- The tiled files replace `VAEDecode` with `VAEDecodeTiled` and `VAEEncode` with `VAEEncodeTiled` (`tile_size` 512,
  `overlap` 64, `temporal_size` 64, `temporal_overlap` 8).
- Both passes share the seed. Final width and height are the first-pass size times 1.5, rounded to a multiple of 8.
- If PAG is adopted, new workflow versions insert `PerturbedAttentionGuidance` between node 1 and the first `KSampler`. The
  versions in this table stay valid for stored images.
- Delivered in P05.2b: the four files exist, and `lyrveil.images.workflows` builds them ([Backend](backend.md#workflow-templates)).
  T-IMG-14 passes at the unit level. Render time and VRAM per preset were measured on the reference machine in GPU.5
  ([Quality presets](#quality-presets)), with the untiled files only.
- Lyrveil only submits its own files. The API offers no way to send a custom workflow.
- `/system_stats` is read at readiness and `comfyui_version` is stored with each image.

## Progress

| Phase | Source | Italian label |
| --- | --- | --- |
| `prompt` | Job stage | Sta preparando l'immagine… |
| `waiting` | Lifecycle state | In attesa della scheda video… |
| `loading` | `executing` with a node that loads a model file | Sta preparando i pennelli… |
| `sampling` | `progress` of the `KSampler` that starts from the empty latent, with `value` and `max` | Sta disegnando… 12/28 |
| `refining` | `progress` of the other `KSampler`, for **Alta** of an SDXL model only | Sta rifinendo i dettagli… 6/14 |
| `saving` | Job stage | Quasi fatto… |

Percentages come only from real `progress` values. Other phases show an indeterminate indicator.

## Persistence

```text
data/media/
  .staging/<job_id>/...              The file between `render` and `persist`, or a portrait not saved yet
  images/YYYY/MM/<image_id>.png      Original. About 2 to 3 MB for Rapida, 4 to 6 MB for Alta
  thumbs/YYYY/MM/<image_id>.webp     Longest side 512 px
  assets/<character_id>/<asset_id>.<ext>
```

Steps:

1. Fetch from `GET /view` into staging over the internal network.
2. Validate with Pillow and compute the SHA-256.
3. Write the thumbnail.
4. Move with `os.replace` to the final path, on the same filesystem.
5. In one transaction: insert `generated_images` with the scene, aspect and outfit, link the variant, set the message
   `complete`, mark the job `completed`.
6. Publish `image.completed`.

`generated_images.job_id` is unique, so repeating step 5 cannot duplicate an image. The file name comes from the identifier and never
from model or user text.

Delivered in P05.4b ([Backend](backend.md#image-job), [Data model](data-model.md#generated_images)):

- The three stages run as `ImageGenerationService`. The rendered file is staged at `.staging/<job_id>/render`, a folder that
  startup leaves alone, so a crash in `persist` restarts from it.
- The image id is a UUID derived from the job id, and both file names derive from it, so a restarted `persist` writes the
  same files and inserts nothing twice. Pillow re-encodes the PNG without metadata, and `sha256` and `byte_size`
  describe the stored bytes.
- The caption becomes the variant's text. The message is `mixed` with a caption and `image` without one, stays `queued`
  while its job works, and carries `image_id`. `image.progress` reports `prompt`, `loading`, `sampling`, `refining`
  and `saving`; `image.completed` and `message.completed` follow the commit.
- Delivered with P05.6: the gallery routes (`GET /images`, `POST /images/{id}/regenerate`, `DELETE /images/{id}`; see
  [the API](api.md#images)) and the gallery screen. The regenerate route takes `keep_seed` only; the advanced dialog
  with editable prompts (`check_user_prompt`) is still to come.
- Delivered with P05.7: the mode switch through the orchestrator ([Delivered in P05.7](#delivered-in-p057)).
- Tested in P06.5 (T-IMG-12, `backend/tests/integration/test_image_restart.py`): a backend that dies in `prompt`, in
  `render`, or in `persist` before or after its commit resumes at the next start in the stage it was in, with one image
  message, one row, one original and one thumbnail. The cut run counts as an attempt of its stage, so a restarted
  `render` is the stage's second attempt and decodes in tiles, as after an out of memory.
- Not delivered: the `waiting` phase and the browser test of T-IMG-07 and T-IMG-08. The settings that choose the
  profile and the quality came with P22.2 ([Default parameters](#default-parameters)). The retry with
  **Rapida** after a second out of memory came with P06.4 ([Failures](#failures)). The explicit request route arrived with P05.5a
  ([Delivered in P05.5a](#delivered-in-p055a)).

ComfyUI's directories live in a tmpfs that disappears when the container stops. The backend serves `/media/...` from `data/media`, so
images never depend on ComfyUI.

`--disable-metadata` keeps prompts out of the PNG, so a shared image carries no private text. Metadata stays in the database and in
exports.

## Regeneration

`POST /images/{id}/regenerate` creates a new job with the stored prompt, skips the `prompt` stage and uses a new seed unless `keep_seed` is
true. In a conversation the result is a new variant of the same message, with the same arrows as text alternatives.

Delivered in P05.4b as `ImageService.regenerate`, without the route: it applies to the last visible message of an active
conversation that is not being produced, keeps the image's caption as the new variant's text, and queues the job at
the `render` stage, so no text model is needed. An image outside a conversation cannot be regenerated yet. Since P22.2 it
keeps the image profile of the image, whose tags are in the stored prompt, and uses the active one only when that file
is gone. Since P26.4 the active one is that of the style of the image, also after its character changed style: an anime
picture is never drawn again by a realistic model, nor the opposite. Since P27.2 another model takes the place of a
missing one only when it has the same architecture, because the stored prompt is written for it: the active one, or else
the default of the style. Otherwise the job fails with `MODEL_FILE_MISSING` and names the model of the image
([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)).

The gallery's advanced dialog can edit positive and negative prompts. The [sanitizer](#sanitizer) rules for user weights apply, the
safety negative is always appended and the guard always runs.

## Failures

| Failure | Handling |
| --- | --- |
| Checkpoint file missing or with the wrong size | The job fails with `MODEL_FILE_MISSING` before the mode change. The message names the profile, **Modelli AI** and the download command. Since P22.2 the first stage checks it; a regeneration starts at `render`, so its check comes after the change. Since P26.4 the profile is that of the character's style, and a missing realistic model never means an anime picture. The bubble then says that the model is not ready and links **Modelli AI**; after the page is read again it shows only that the image failed |
| Model returns an invalid scene | Repair attempt, then the fallback scene: `upper body`, the usual outfit, and the words of the request that match the vocabulary |
| Caption fails | The image is sent without text |
| `IMAGE_OOM` | Lease ends with `oom`. Runtime restarts. One retry with the tiled file of the same preset. If **Alta** fails again, one last try with **Rapida**. The message says which preset produced the image |
| Stalled, no progress for 120 s | `POST /interrupt`, retry once |
| Total time over 300 s | Same |
| `GPU_INSUFFICIENT_VRAM` | The job fails after the wait. The message shows a clear reason and a retry action. Since P06.2 the job fails after 120 s of the orchestrator's hold, with a detail that names the free and the required MiB, and the message becomes `failed`. The retry action is not delivered yet |
| User cancels | `POST /interrupt` if rendering. The placeholder is removed and the mode returns to text |
| Crash during `persist` | The job restarts from the staged file |

The text model always comes back, whether the image succeeded or not.

Delivered in P06.4 for `IMAGE_OOM` (T-IMG-11, `backend/tests/integration/test_image_oom.py`):

- Each out of memory releases the image lease with `oom`, and the orchestrator restarts ComfyUI before the next try
  ([Load failures](gpu-orchestration.md#load-failures-and-launch-levels)).
- The first retry, after 10 s, uses the tiled file of the same preset, with the same seed.
- A model that draws in one pass gets the same tries. Its last one is smaller, with its own tiled file.
- When the tiled **Alta** try runs out of memory too, `render_retry` in `services/image_generation.py` queues one last
  try 10 s later with `quality` `rapida` and `fallback_from` `alta` in the payload (`JobFailedError.fallback`, which
  restarts the stage's attempt count). It uses `sdxl_base_tiled.v2.json`, since the card has already run out twice, and
  it is never retried. A **Rapida** request gets the tiled retry and no other try.
- The image row stores the preset and the workflow file that produced it: `quality_preset` `rapida` and
  `workflow_id` `sdxl_base_tiled.v2.json` after the fallback, with no second-pass values. The gallery's details show
  the preset. The conversation bubble does not name it yet.
- A failure of the last try sets the message `failed` with `message.failed` and the job ends with `IMAGE_OOM`.

## Prepared extensions

Not active in 1.0:

| Extension | Prepared by |
| --- | --- |
| img2img variations of the primary avatar | Core nodes only (`LoadImage`, `VAEEncode`, `KSampler` with `denoise` below 1). Needs `POST /upload/image` in [Runtime contracts](runtime-contracts.md). First candidate after 1.0 |
| LoRA | `character_visual_profiles.loras_json` and a workflow template slot. The model card states that modules trained on Illustrious v0.1 work with v1.0 |
| Reference images, IP-Adapter, ControlNet | `reference_asset_ids_json`, stored assets. They need extra models, so [R-MOD-06](requirements.md#4-models) and the non-goals must change first |
| Face and hand detailer | Needs a detection model and custom nodes. See [ADR 0026](decisions/0026-two-pass-image-rendering.md) |
| v-prediction checkpoints | `prediction` in the catalog. An SDXL checkpoint accepts only `epsilon` |

No picture that the user uploads reaches the image model, neither as a start nor as a reference. Since P29.5 a picture
can give words to the look of a card, and only those words are drawn
([The look from a picture](character-system.md#the-look-from-a-picture)).

Other checkpoints are already selectable through [image profiles](models.md#image-profiles). Custom nodes needed for
any extension would require an ADR, because `--disable-all-custom-nodes` is part of the security model.
