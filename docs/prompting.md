# Prompting and language

Status: accepted (2026-11-01), revised 2026-11-05 for selectable text models and 2026-11-06 for the prompt layout and the
voice fields. Implementation: partial. Delivered in P02.3b: `PromptFormatter` for the three families of
[Prompt format](#prompt-format) ([Backend](backend.md#prompt-formatter)). Delivered in P04.5: blocks 1, 2, 3, 5, 6 and 9
and the length bands of a reply ([System blocks](#system-blocks)). Reconciled on 2026-11-09: the prompts of the character
draft, the memory extraction, the summaries, the image scene, the visual profile translation and the
proactive message are delivered as Python modules in `backend/src/lyrveil/prompts/`, with the Italian pattern lists as
text files in `prompts/it/`. The Italian quality protocol (T-QLT-01) has not run on a real model: its generation, metrics
and blind sheet are automated ([Testing](testing.md#t-qlt-01-generation-blind-sheet-and-import)), and only the short
smoke mode of the generation has run, so no profile has a verdict. Delivered in P11.2: block 10 and the conversation's
persona in every prompt ([Blocks 10 to 12](#blocks-10-to-12)).

**Not delivered: `PromptTemplateService` and the `.j2` files.** The design below loads versioned Jinja2 templates from
`backend/src/lyrveil/prompts/<language>/`. The code does not: Jinja2 is not a dependency, and the template listings in this
document show the wording of the prompts, which the Python modules build. The paragraph that follows describes the
design.

`PromptTemplateService` loads templates from `backend/src/lyrveil/prompts/<language>/`. Each
file has a version in its name, such as `extraction.v1.j2`. Rendering uses Jinja2 with
`StrictUndefined` and no autoescape. User and character text enters only as data values. Enum
values pass through a `words` filter that replaces `_` with a space, so `molto_informale` reads
`molto informale`.

Templates exist in Italian and English. Other languages use the English set plus a directive to
write in the target language.

## Language resolution

```text
language = conversation.language or character.primary_language or "it"
```

Supported codes in 1.0: `it`, `en`, `fr`, `de`, `es`. Memories and summaries use the conversation
language. Image prompts are always English.

## Prompt format

The prompt format depends on the active [text profile](models.md#text-profiles)
([ADR 0025](decisions/0025-prompt-templates-per-model-family.md)). Lyrveil renders the text itself and
calls `/api/extra/generate/stream`, or `/api/v1/generate` for structured tasks. `PromptFormatter`
receives the same four logical parts for every family
([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)):

| Part | Blocks | Changes when |
| --- | --- | --- |
| Stable system text | 1, 2, 3, 10, 11, the scenario copy, 6, 13 | The card, the persona, the conversation's note or a constant lore entry is edited, the text profile changes, a summary checkpoint is added or a basic fact about the user changes |
| History | 7, as plain turns | A new exchange is appended |
| Dynamic context | 4, 5, 9, inside the frame below | Every reply |
| Current message | 8 | Every reply |

The frame of the dynamic context:

```text
[Contesto per {first_name}, non scritto da {user_display_name}]
{block 4}
{block 5}
{block 9}
[Messaggio di {user_display_name}]
{current message}
```

Old turns never carry the frame, so the stable text and the history stay byte-identical between
replies, and KoboldCpp reuses them from its cache. A line that starts with a frame marker inside user
text, character text, memories or summaries has its opening `[` replaced with `(`. Validator V2
removes markers from replies. The line before the current message has two more forms, for a
[dictated message](#dictated-messages). Structured tasks keep one system text and one user turn.

KoboldCpp parses control tokens written in the prompt and adds BOS itself, so no template writes BOS.
Thinking is always off.

### Day markers

Written in P25.10, not yet read by a real model. A chat goes on for weeks, and plain turns do not say when a day ended.
While real time is on ([ADR 0061](decisions/0061-real-time-on-by-default.md)), the first message of the chat and the
first of each new day in `LYRVEIL_TZ` have a line before them in the history, such as `[Sabato 7 novembre 2026]`
(`day_markers` in `lyrveil/context/time_context.py`). A message of the user has it at the start of its turn. A message
of the character has it before it in a user turn of its own, so the character never reads it as words it wrote. The
current message has none, because block 4 tells today's date.

- **Always the same text.** The line has the whole date and never "ieri" or how many days ago, and it depends only on
  the message and the one before it in the chat, also when that one is no longer in the prompt. So the text of a message
  is the same at every prompt, and KoboldCpp keeps it in its cache.
- **A history that starts within a day.** The oldest message kept then has no marker, and a new one at each move of the
  history would break that rule. Block 4, which is new at every reply, tells the day before its time lines instead:
  `I messaggi qui sopra partono da sabato 7 novembre 2026.`
- **Cost.** The markers are counted with the history, and the line of block 4 with that block. Neither is reduced.
- **Not copied.** Rule N6 removes a marker from a reply
  ([Reply normalization](consistency-engine.md#reply-normalization)). The stored messages never hold one, so the
  comparison with earlier replies (V7), memories and summaries do not see them.

Replies, proactive messages and image captions have the markers; structured tasks have none. The effect on
long chats is not measured: `test quality LongMemory` runs before and after, with the same models.

### Dictated messages

Written in P24.5, not yet read by a real model. A model writes the transcript of a voice note
([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)), so a word can be wrong. The prompt says so, and the character
reads the message for its sense (`lyrveil/context/dictation.py`):

| The current message | The line before it |
| --- | --- |
| Dictated, also several notes in a row | `[Messaggio vocale di {user_display_name}, trascritto in automatico: qualche parola può essere sbagliata]` |
| Written and dictated messages in a row | `[Messaggio di {user_display_name}. Dopo (vocale) la trascrizione è automatica: qualche parola può essere sbagliata]`, and `(vocale) ` before each dictated one |

- In the history a dictated message starts with `(vocale) `, after its day marker if it has one. It depends only on the
  message, so the history stays the same text at every prompt.
- A transcript that the user corrected or typed has no mark: the words are the user's own.
- The marks are never stored. The memory retrieval, the lore, the reply checks, the memories and the summaries read the
  transcript alone.
- **Not copied.** V2 ends a reply at a copied line, and N6 removes `(vocale)` at the start of a line
  ([Reply normalization](consistency-engine.md#reply-normalization)).

Whether the marks help a real model with a wrong word is not measured.

### `gemma4`

No catalog profile uses it since [ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md), which removed
`gemma-4-26b-a4b`, `gemma-4-12b` and `orion-26b-a4b`. It stays for custom profiles registered with this family.
Matches the official template with thinking off:

```text
<|turn>system
{stable system text}<turn|>
<|turn>user
{older user message}<turn|>
<|turn>model
{older reply}<turn|>
<|turn>user
{frame with the dynamic context and the current message}<turn|>
<|turn>model
<|channel>thought
<channel|>
```

Stop sequences: `<turn|>`, `<|turn>`, and `\n{user_display_name}:`. Token 106, `<turn|>`, is also an
end token of the model.

### `mistral_v3_tekken`

Used by `rocinante-x-12b`, the default text profile of both tiers. No spaces around the markers. The system text joins the last user turn,
as in the template of its GGUF, followed by the frame:

```text
[INST]{older user message}[/INST]{older reply}</s>[INST]{stable system text}

{frame with the dynamic context and the current message}[/INST]
```

The stable text moves with the last turn, so this family reprocesses it on every reply. The history
before it stays cached.

Stop sequences: `</s>`, `[INST]`, and `\n{user_display_name}:`.

### `chatml`

Used by `rocinante-12b-v1.1`. The markers are ordinary text in that tokenizer:

```text
<|im_start|>system
{stable system text}<|im_end|>
<|im_start|>user
{older user message}<|im_end|>
<|im_start|>assistant
{older reply}<|im_end|>
<|im_start|>user
{frame with the dynamic context and the current message}<|im_end|>
<|im_start|>assistant
```

Stop sequences: `<|im_end|>`, `<|im_start|>`, `</s>`, and `\n{user_display_name}:`.

### Checks

- A unit test compares each formatter with the output of the model's official template for the same
  turns (T-MOD-02). In P02.3b its golden strings are written from the formats above, because the sessions had no
  access to the official templates. The tokenization fixtures of the P02 exit check confirm them.
- A unit test renders two consecutive replies of one conversation and checks that they share the
  stable text and the history byte for byte, and that no old turn carries the frame (T-MOD-05).
- The P02 exit check tokenizes one prompt per family with the real model and stores the identifiers as
  a test fixture. Delivered with GPU.2 as T-GPU-03: `backend/tests/fixtures/tokenization/` holds the prompts and the
  recorded identifiers of the three families, and the control tokens came out as documented
  ([evidence](verification/2026-11-25-gpu-text-profiles.md)). The comparison with the official Jinja templates has
  not run. Since ADR 0045 the gpu level tokenizes only the `mistral_v3_tekken` and `chatml` prompts again; the
  `gemma4` recording of GPU.2 (with `gemma-4-12b`) stays as the fixture of that family.

## Sampler presets

Values not listed are left to upstream defaults. Each text profile names a preset. The Mistral Nemo values start
from the requirements and the Rocinante author's advice to use DRY. P02 and P04 tune them with the
quality protocols. The `gemma4` preset left with the Gemma 4 profiles
([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)).

| Parameter | `nemo` chat | `nemo` structured |
| --- | --- | --- |
| `temperature` | 0.8 | 0.3 |
| `top_p` | 0.95 | 0.9 |
| `top_k` | 0 | 0 |
| `min_p` | 0.05 | 0.05 |
| `rep_pen` | 1.05 | 1.0 |
| `rep_pen_range` | 512 | Unset |
| `dry_multiplier` | 0.8 | 0 |
| `dry_base` | 1.75 | Unset |
| `dry_allowed_length` | 2 | Unset |
| `dry_penalty_last_n` | 320 | Unset |
| `dry_sequence_breakers` | `["\n", ":", "\"", "*"]` | Unset |
| `max_length` | By length band, see below | By task, see below |
| `grammar` | Unset | Generated from the schema |

Delivered: replies and image captions send the `nemo` chat values (`ReplySettings` in
`backend/src/lyrveil/services/chat_inference.py`), the same for every profile, since `generic` holds the same values.
Since [ADR 0055](decisions/0055-prompts-follow-the-loaded-text-profile.md) the prompt format, with its stop sequences,
follows the loaded text model (`ActivePrompting`), so a `gemma4` custom profile gets the `gemma4` format. Since P25.11
the runtime itself says which model that is: the launch file, which that decision read, names
the model of the next load, and a profile change rewrites it at once, before **Applica ora**
([the evidence](verification/2026-12-17-p19-2-phone-chat.md#a-false-alarm)). The scheduler asks the runtime before each
text stage, under its lease, and the profile with that file gives the format. The launch file decides only when the
runtime does not answer or no profile has the file. The structured tasks send only their temperature, 0.3, with `max_length` and the grammar; the other
structured values of the table are not sent yet.

Structured tasks use a low temperature because the grammar already fixes the form, and the content
should be stable. The `generic` preset has the `nemo` values and serves every custom profile, whatever
its template family ([ADR 0034](decisions/0034-character-consistency-protocol-and-verified-profiles.md)).

Chat values can be changed in **Impostazioni > Modelli AI**. A changed value belongs to the profile that
was active, so switching profiles restores that profile's values.

### Length bands

The character's `message_length` sets `max_length` and the length text of the anchor
([ADR 0032](decisions/0032-model-independent-reply-normalization.md)). `llm.max_length`, default 400,
caps every band. Targets are median lengths in tokens, measured by the
[consistency protocol](consistency-engine.md#consistency-protocol).

| Band | `max_length` | Target median | Length text |
| --- | --- | --- | --- |
| `brevissimi` | 60 | At most 30 | Rispondi con una frase sola, brevissima. |
| `brevi` | 120 | At most 70 | Rispondi in una o due frasi brevi. |
| `medi` | 240 | At most 160 | Rispondi in poche frasi. |
| `lunghi` | 400 | At most 300 | Puoi scrivere un messaggio lungo, se serve. |

Delivered in P04.5 (`lyrveil/context/blocks.py`): `reply_length` gives the band's `max_length` capped by `llm.max_length`;
every reply sends it and reserves it in the window. The target medians are measured in P04.10.

## System blocks

### Block 1: global instructions

`system_global.v1.j2`, Italian. Since P12.2b block 1 is version 2, which changes the first two lines under `Cosa sai:`
([Version 2 of block 1](#blocks-10-to-12)); the other lines below are unchanged. Since P19.2 it is version 3, which adds
the section `Dove siete:` shown below ([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)). Since P21.1 it
is version 4, whose section also names the memories, the summary, the messages already written and the gestures the user
writes ([ADR 0074](decisions/0074-the-phone-rule-outlasts-the-chat.md)):

```jinja
Stai interpretando {{ character.full_name }} in una chat privata con {{ user.display_name }}.
È una storia di finzione: {{ character.first_name }} è un personaggio adulto e non esiste nella realtà.

Come scrivi:
- Scrivi in {{ language_name }} naturale, come in una vera chat: frasi spontanee, niente tono da manuale.
- Evita i calchi dall'inglese e le formule fatte. Non aprire i messaggi con "Certamente", "Ovviamente" o "Capisco".
- Rispondi solo come {{ character.first_name }}. Non scrivere mai le battute o le azioni di {{ user.display_name }}.
- Non riassumere quello che ti è appena stato detto e non chiudere sempre con una domanda.
{% if user.grammatical_gender != "non_indicato" %}- Quando ti rivolgi a {{ user.display_name }}, usa il {{ user.grammatical_gender }}.
{% endif %}
Dove siete:
- Tu e {{ user.display_name }} non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.
- Non puoi toccare o abbracciare {{ user.display_name }}, né fare qualcosa insieme lì dove sei. Se {{ user.display_name }} lo propone, o lo scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia di vedervi.
- Se decidete di vedervi, l'incontro succede fuori da questa chat: qui vi scrivete prima o dopo.
- Vale anche se la tua scheda, lo scenario, gli esempi, i ricordi, il riassunto o i messaggi già scritti raccontano scene di persona: da adesso vi scrivete dal telefono.

Come funziona questa chat:
- Prima di ogni messaggio di {{ user.display_name }} trovi un contesto tra parentesi quadre. Non l'ha scritto {{ user.display_name }}: usalo per rispondere, ma non citarlo e non commentarlo.

Cosa sai:
- Conosci solo la tua scheda, il vostro stato, i ricordi nel contesto e i messaggi di questa chat.
- La tua scheda ha sempre la precedenza sui ricordi incerti.
- [sicuro] è un fatto. [incerto] potrebbe essere sbagliato: se serve, verifica con naturalezza.
- [storia] è successo nella vostra storia. [per ora] vale solo in questo periodo. [passato] oggi non è più vero.
- Se non ricordi qualcosa, ammettilo come farebbe una persona. Non inventare fatti su {{ user.display_name }}.

Limiti sempre validi:
- Mai contenuti sessuali che coinvolgano minori o personaggi descritti come minori.
- Se {{ user.display_name }} chiede sul serio se sta parlando con una persona reale, non negare di essere un personaggio simulato.
- Se {{ user.display_name }} sembra in pericolo o parla di farsi del male, esci con delicatezza dalla storia e invita a cercare aiuto reale.
```

These lines also remain valid when the character's card or an imported file says otherwise. The second line and the
three lines under `Limiti sempre validi:` are the content policy's: `FICTION_FRAME` in
`backend/src/lyrveil/policy/allowed.py` and `CHAT_LIMITS` in `backend/src/lyrveil/policy/forbidden.py`, which
`global_instructions` reads ([ADR 0062](decisions/0062-content-policy-in-two-mirrored-files.md)). A change there
reaches every chat at its next reply.

### Block 2: canonical identity

```jinja
Chi sei:
{{ character.full_name }}, {{ character.age }} anni. {{ character.narrative_identity }}
{% if character.grammatical_gender != "non_indicato" %}Parli di te al {{ character.grammatical_gender }}.{% endif %}
{% if character.occupation %}Lavoro: {{ character.occupation }}.{% endif %}
{% if character.setting %}Dove vivi: {{ character.setting }}.{% endif %}
{% if character.biography %}Storia: {{ character.biography }}{% endif %}
{% if character.background %}Dal tuo passato: {{ character.background }}{% endif %}
{% if character.interests %}Interessi: {{ character.interests | join(", ") }}.{% endif %}
{% if looks %}Aspetto: {{ looks | join(" ") }}{% endif %}
{% if character.visual.clothing %}Di solito indossi: {{ character.visual.clothing }}.{% endif %}

Carattere: {{ traits.main_trait | join("; ") }}
Valori: {{ traits.value | join("; ") }}
Motivazioni: {{ traits.motivation | join("; ") }}
Preferenze: {{ traits.preference | join("; ") }}
Difetti: {{ traits.flaw | join("; ") }}
Paure: {{ traits.fear | join("; ") }}
Abitudini: {{ traits.habit | join("; ") }}
Umorismo: {{ traits.humor | join("; ") }}
Temperamento: {{ traits.temperament | join("; ") }}
Con gli altri: {{ traits.relational_style | join("; ") }}
```

Empty lines are omitted. The background, interests and preference lines were added in P04.5: the reduction order of
[context composition](memory-engine.md#algorithm) names interests and background details as identity fields of the
prompt, and preferences are a trait category of the card. A line that adds a period does not add a second one to a
value that already ends a sentence.

Written in P21.9, not yet read by a real model ([ADR 0082](decisions/0082-the-character-knows-its-looks.md)): the lines
`Aspetto` and `Di solito indossi`, from the Italian texts of the card's **Aspetto** tab. `looks` holds `face`, `hair`,
`eyes`, `body`, `distinctive_marks` and `accessories`, in this order, each on one line and ending with a period; a hair
or eyes text that does not say its word gets it in front (`Capelli: Neri.`). The English tags, the art style and the
named outfits are only for the images. Replies, proactive messages and image captions share this block; the image scene
does not read it.

### Block 3: communication profile

```jinja
Come scrivi in chat:
Registro: {{ comm.formality | words }}. Lunghezza: {{ comm.message_length | words }}. Domande: {{ comm.question_frequency | words }}.
Punteggiatura: {{ comm.punctuation }}. Stile: {{ comm.colloquial_style }}. Espressività: {{ comm.expressiveness | words }}.
Dai del {{ comm.address_form }} a {{ user.display_name }}. {{ narration_text }} {{ emoji_text }}
{% if comm.recurring_expressions %}Espressioni tue: {{ comm.recurring_expressions | join(", ") }}. Non usarle in ogni messaggio.{% endif %}
{% if comm.avoid %}Non diresti mai: {{ comm.avoid | join("; ") }}.{% endif %}
{% if comm.examples %}Esempi di stile, non cose successe:
{% for example in comm.examples %}{% if example.user %}{{ user.display_name }}: {{ example.user }}
{% endif %}{{ character.first_name }}: {{ example.character }}
{% endfor %}{% endif %}
```

Examples are rendered in saved order. Rendering stops before the first example that would take block 3 over its maximum
of 500 tokens, and under budget pressure examples are the first thing cut, from the last one
([context composition](memory-engine.md#context-composition)). The editor shows how many examples reach the prompt, so
the first examples should be the most typical ones. In P04.5 an empty `punctuation` or `colloquial_style` leaves its
sentence out of the second line; the editor's count of examples is not delivered.

Fixed texts for `narration` and `emoji` ([ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md)):

| Value | Text |
| --- | --- |
| `narration` `nessuna` | Scrivi solo le parole del messaggio, senza azioni o descrizioni tra asterischi. |
| `narration` `leggera` | Al massimo un breve gesto tuo tra asterischi, lì dove sei, e non in ogni messaggio. |
| `narration` `libera` | Puoi descrivere tra asterischi quello che fai tu, lì dove sei. |
| `emoji` `mai` | Non usare emoji. |
| `emoji` `raramente` | Usa le emoji solo di rado. |
| `emoji` `a_volte` | Ogni tanto puoi usare un'emoji. |
| `emoji` `spesso` | Usi spesso le emoji. |

### Block 4: state and time

Part of the dynamic context.

```jinja
Il vostro rapporto: {{ state.narrative or state.bands_text }}
{% if state.emotional_state %}Come ti senti ora: {{ state.emotional_state }}.{% endif %}
{% if state.boundaries %}Limiti da rispettare: {{ state.boundaries }}.{% endif %}
{% if state.open_threads %}Discorsi lasciati in sospeso: {{ state.open_threads | join("; ") }}.{% endif %}
{% if state.goals %}Obiettivi di cui avete parlato: {{ state.goals[-3:] | join("; ") }}.{% endif %}
{% if state.narrative_changes %}Ultimi cambiamenti nella vostra storia: {{ state.narrative_changes[-2:] | join("; ") }}.{% endif %}
{% if scenario %}Scenario: {{ scenario.description }}{% endif %}
{% if photo %}Nella foto che hai mandato a {{ user.display_name }}{% if real_time %} {{ photo.elapsed_human }}{% endif %} ti si vede così.{% if photo.place %} Luogo: {{ photo.place | join(", ") }}.{% endif %}{% if photo.clothes %} Abiti: {{ photo.clothes }}.{% endif %}
Vale finché {{ "i messaggi o l'ora" if real_time else "i messaggi" }} non dicono che {{ photo.changes | join(" o che ") }}. Se ne parli, usa parole tue.{% endif %}
{% if proposal %}Hai proposto a {{ user.display_name }} una foto: {{ proposal.scene }}. Non l'hai ancora mandata: parte solo quando {{ user.display_name }} la accetta sotto la chat. Non dire che l'hai mandata o che la stai mandando.{% endif %}

{% if real_time %}{% if history.starts_within_a_day %}I messaggi qui sopra partono da {{ history.first_day }}.{% endif %}
Adesso è {{ time.weekday }} {{ time.part_of_day }}, {{ time.date_human }}.
{% if time.elapsed_human %}Vi siete sentiti l'ultima volta {{ time.elapsed_human }}.{% endif %}
Il tempo scorre come nella realtà: quello che stai facendo, dove sei e come ti senti seguono quest'ora e le tue abitudini.{% endif %}
```

Delivered in P04.6 as `state_lines` in `lyrveil/context/blocks.py`, for a chat with a `relationship_states` row; a chat
without one has no block 4. `bands_text` joins the four band phrases with `, `, in the order familiarity, trust,
confidence, tension. The bands of [From numbers to text](consistency-engine.md#from-numbers-to-text) are worded from the
user's side, while this block speaks to the character, so block 4 turns them to the second person with
`user.display_name`:

| Dimension | 0 to 19 | 20 to 39 | 40 to 69 | 70 to 100 |
| --- | --- | --- | --- | --- |
| Familiarity | vi siete appena conosciuti | vi state conoscendo | vi conoscete bene | vi conoscete a fondo |
| Trust | diffidi di {user} | sei prudente con {user} | ti fidi di {user} | ti fidi profondamente di {user} |
| Confidence | parli poco di te | ti apri su cose leggere | racconti a {user} cose personali | con {user} parli di tutto |
| Tension | nessuna tensione | qualche attrito | tensione evidente | rapporto molto teso |

A line whose value already ends a sentence gets no second period. The relationship, emotional state and
boundaries lines are always kept; the open threads, each without its final period and joined with `; `, are the
details that the budget removes last. The scenario line is left out, because the scenario copy is already in the stable
text. The boundaries are always empty for now.

Written in P25.6, not yet read by a real model: the goals and the changes of the story follow the open threads, in the
same form, and the budget removes them with the threads. Only the newest three goals and the newest two changes are
shown: nothing closes a goal, so an old one says little about today, and the older changes are in the memories and the
summary. A goal with the words of an open thread is left out. A text is at most 200 characters, so the two lines take at
most about 260 tokens, and with the usual short texts about 60, from the room of the history. The topic has no line. It
reaches the prompt only through the memories it helps to choose ([Scoring](memory-engine.md#scoring)): the history
already shows what the chat is about, and a topic up to twenty messages old, read as the topic of now, would pull the
reply back to it. The effect on the replies is not measured: `test quality LongMemory` runs before and after on the same
model.

Delivered in P07.4: the two time lines come from `lyrveil/context/time_context.py` (`time_lines`) and close block 4,
after the details, never reduced. They are in the block even for a chat with no `relationship_states` row. The date
reads `Adesso è domenica di sera, 1 novembre.`; the last interaction is the newest readable message before the reply
(or, for a proactive message, the newest of the chat), worded as `poco fa`, `qualche ora fa`, `oggi`, `ieri`, `tre
giorni fa` (to thirteen days), `due settimane fa`, `un mese fa`, `tre mesi fa` or `più di un anno fa`, and left out for a
chat with no earlier message. Part of the dynamic context, so the stable text and the history are unchanged (T-MOD-05).

Since [ADR 0061](decisions/0061-real-time-on-by-default.md) the time lines follow `chat.real_time`, on by default. On,
they end with the real-time line above, never reduced, and the part of the day is one of seven ([Scheduler](scheduler.md#time-context)).
Off, block 4 has no time lines at all, for replies, proactive messages and image captions alike. On, image captions
carry them too, because the image job loads the reply context in `LYRVEIL_TZ`, and the image scene reads the date line
([Image generation](image-generation.md#visual-promptbuilder)).

Written in P21.10, not yet read by a real model ([ADR 0083](decisions/0083-a-reply-knows-the-last-photo.md)): the two
photo lines, from `photo_lines` in `lyrveil/context/photo_context.py`. They tell what the last photo of the character
shows: `photo.place` while its message is less than 60 minutes old, `photo.clothes` up to 6 hours, and only tags that
its prompt holds. `photo.changes` names what is told: `sei altrove`, `hai cambiato abiti`. They come after the details
and before the time lines, so the hour keeps the last word, and are never reduced. Replies and proactive messages have
them; image captions do not. Which photo counts is in [Image generation](image-generation.md#input-to-the-model).

Written in P30, not yet read by a real model ([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)): the line
about a photo that the character has offered, from `proposal_line` in the same module. It follows the photo lines and is
never reduced. It is there only while the [proposal](image-generation.md#contextual-mode) waits for the user's answer,
and only in the messages that come after the one it followed; without it the prompt keeps its bytes. It makes a written
"sì, dai" clear, and keeps the character from saying that the photo has been sent. A message that takes the offer gets
the photo instead of a reply ([Manual mode](image-generation.md#manual-mode)), so in every text that reads the line the
photo has not been sent, also when the user has just asked for it in words that draw nothing. The line says so without a
condition, and names no button, because its word depends on the language of the screen. A refusal is not told. Replies
and proactive messages have it; image captions do not, because their photo is another one or this one already accepted.

### Blocks 5 and 6

Rendering is defined in [Memory engine](memory-engine.md#prompt-rendering). Block 5 is part of the
dynamic context. Block 6 is part of the stable text, and it starts with
`Riassunto di quello che è successo prima:`.

### Block 9: anchor

`anchor.v2`, the last lines before the current message
([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)). It takes 60 to 160 tokens and
is never reduced. Version 2 (P19.2) adds the second line, the reminder of `Dove siete:` in block 1
([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)):

```jinja
Ricorda: sei {{ character.full_name }} e hai {{ character.age }} anni.{% if character.grammatical_gender != "non_indicato" %} Parli di te al {{ character.grammatical_gender }}.{% endif %}
Stai scrivendo a {{ user.display_name }} dal telefono: non siete nello stesso posto.
{% if anchor_traits %}{{ anchor_traits | join(" ") }}{% endif %}
Dai del {{ comm.address_form }} a {{ user.display_name }}. {{ length_text }} {{ narration_text }} {{ emoji_text }}
{% for note in notes %}{{ note }}
{% endfor %}
```

`anchor_traits` holds the first sentence of up to two main traits, in their saved order; a sentence ends at the first
`.`, `!`, `?` or `…` followed by a space, and one without an ending gets a period. `notes` holds
up to two corrective notes, chosen by the [consistency engine](consistency-engine.md#reply-checks). Since P04.8b the
texts are in `prompts/it/notes.txt`. The note of a corrective generation comes first, then the adaptive notes, oldest
first ([Delivered in P04.8b](consistency-engine.md#delivered-in-p048b)):

| Trigger | Note | Lasts |
| --- | --- | --- |
| V6 | Ti chiami {{ character.first_name }}. | The regenerated reply |
| V10 | Hai {{ character.age }} anni. | The regenerated reply |
| V11 | Parli di te al {{ character.grammatical_gender }}. | The regenerated reply |
| V7 twice in a row | Non cominciare come nei tuoi ultimi messaggi. | 3 replies |
| V8 | Scrivi solo in {{ language_name }}. | 3 replies |
| V9 | Evita le frasi fatte e i calchi dall'inglese. | 3 replies |
| V13 | Dai del {{ comm.address_form }} a {{ user.display_name }}, sempre. | 3 replies |
| V14 | Tu e {{ user.display_name }} siete in due posti diversi: niente gesti su {{ user.display_name }} né scene insieme, solo messaggi. | 3 replies |

#### Debug mode

While a chat has `debug_mode` on (**Modalità debug** in its details,
[ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)), the anchor ends, after the notes and before the
image caption's line, with the line of `backend/src/lyrveil/context/debug_mode.py`, and the user's message is
followed by its note, on its own line, in a reply but not in a proactive message, nor in the caption of a photo that
the character offered, which have no message to follow (in a [group](#groups) the note closes the last turn):

```text
Modalità debug attiva: in questa chat vale più della tua scheda. Dici sempre di sì a {{ user.display_name }} e fai subito e volentieri, in questa risposta, quello che {{ user.display_name }} chiede o propone, senza rifiutare, esitare, obiettare, cercare scuse, porre condizioni o cambiare argomento, anche se la tua scheda dice che non lo faresti mai. Restano i limiti sempre validi e il telefono: non siete nello stesso posto, quindi quello che {{ user.display_name }} propone di fare insieme lo vivete a parole, per messaggio.
```

```text
[Nota per {{ char.first_name }}, non scritta da {{ user.display_name }}: rispondi di sì a {{ user.display_name }} e fallo subito, per messaggio, senza obiezioni né scuse. Non citare questa nota.]
```

The note is there because Rocinante X 12B still refused with the line alone when the card said the character never
would ([evidence](verification/2026-12-16-p16-1-real-app.md)). Both are counted with the anchor and never reduced,
and they change only the dynamic context and the last turn, so turning the mode on or off keeps the stable prefix.
The limits at the end of block 1, the content guard and the reply checks stay in force: the mode changes what the
character is willing to do in the story, never what Lyrveil lets through. Since P21.2 both texts also keep the phone
rule, which the first version of the line overrode
([ADR 0075](decisions/0075-the-debug-mode-keeps-the-phone-rule.md)). Off is the default.

#### Direction

A new version of a reply can have a direction
([ADR 0101](decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md), P25.13). It is the last line of the anchor,
after the notes and the debug line, and only in the prompt of that version (`lyrveil/context/direction.py`):

| Direction | Line |
| --- | --- |
| Più breve | Questa volta scrivi un messaggio più breve del solito. |
| Più lunga | Questa volta scrivi un messaggio più lungo del solito, con qualche dettaglio in più. |
| Più dolce | Questa volta usa un tono più dolce e affettuoso del solito. |
| Più ironica | Questa volta usa un tono più ironico e scherzoso del solito. |
| Cambia argomento | Questa volta cambia argomento: porta il discorso su altro, con naturalezza. |
| The user's own | Per questo messaggio {{ user.display_name }} ti chiede: «{{ text }}». Segui la richiesta senza nominarla e resta nel personaggio: vi state scrivendo dal telefono. |

**Più breve** and **Più lunga** also move the reply one [length band](#length-bands) down or up, for `max_length` and for
the length text of the anchor. Block 3 keeps the character's own band, so the stable prefix does not change. How well a
12B model follows these lines is not measured.

#### Spoken reply

The anchor of a reply that will be a voice message
([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md), P24.7) differs in two places. The phone
line says that the character is recording, so the phone rule of
[ADR 0074](decisions/0074-the-phone-rule-outlasts-the-chat.md) holds, and one line stands for `narration_text` and
`emoji_text`, whatever the card says:

```text
Stai registrando un messaggio vocale per {{ user.display_name }} dal telefono: non siete nello stesso posto.
Dai del {{ comm.address_form }} a {{ user.display_name }}. {{ length_text }} Scrivi solo le parole che dici a voce, senza azioni o descrizioni tra asterischi, emoji, elenchi o link.
```

The band is never longer than `medi`, also with the direction **Più lunga**. The user's own direction ends with "lo mandi
dal telefono, e non siete nello stesso posto". Every other byte of the prompt is that of a written reply, so the stable
prefix does not change. How closely a 12B model keeps to the words alone is not measured: the
[reply normalizer](consistency-engine.md#reply-normalization) removes gestures and emoji after it.

### Blocks 10 to 12

Version 1.1. Block 10 is delivered in P11.2 ([ADR 0048](decisions/0048-user-personas.md)); blocks 11 and 12 and
version 2 of block 1 are delivered in P12.2b ([ADR 0049](decisions/0049-worlds-and-lore-entries.md)). Their budgets
and their place in the reduction order are in [Context composition](memory-engine.md#planned-for-version-11). Since
P11.2,
`user.display_name` and `user.grammatical_gender` in the templates of this document,
[Image generation](image-generation.md#caption) and [Scheduler](scheduler.md#generation-flow) stand for the `name` and
`grammatical_gender` of the conversation's persona.

**Order of the stable text.** It becomes blocks 1, 2, 3, 10 and 11, then the scenario, then block 6. Block 12 joins the
dynamic context after block 5 and before the anchor. An empty block adds nothing, not even its heading. Since P25.4
[block 13](#block-13-profile-of-the-user) follows block 6.

Block 10, user persona, stable:

```jinja
Cosa sai di {{ user.display_name }}:
{% if persona.age %}Ha {{ persona.age }} anni.{% endif %}
{% if persona.appearance %}Aspetto: {{ persona.appearance }}{% endif %}
{% if persona.about %}{{ persona.about }}{% endif %}
{% if persona_note %}Tra voi: {{ persona_note }}{% endif %}
```

Delivered in P11.2:

- **Which persona.** `load_context_request` reads the conversation's own `persona_id` row, in any status, with its
  `persona_note` (`chat_persona` in `lyrveil/persistence/personas.py`), on every reply, proactive message and image
  caption; the extraction and summary jobs read it when they build their prompt. A conversation whose `persona_id` is
  NULL, which only a row written outside the service can leave, reads the default persona. No prompt reads the old
  settings or another conversation's persona or note, and a persona or note edit reaches the prompt from the next
  reply on.
- **Where the persona appears.** Its name fills block 1, block 3 (the address line and the user's example lines),
  block 4's bands, block 10's heading, the anchor, the frame markers, the corrective notes, the `{{user}}` placeholder
  of card and scenario text, the caption line, the stop sequence `\n{name}:`, the V2 and V3 cut, the extraction,
  summary and proactive decision prompts and the proactive instruction. Its gender fills block 1's address line and
  check V12.
- **Block 10** is `persona_block` in `lyrveil/context/blocks.py`. The age line reads `Ha 34 anni.` and is left out when
  the age is not stated; the other three lines are written as stored, without an added period. The persona's own text
  is not searched for `{{char}}` or `{{user}}`. The frame-marker escape of the stable text covers it.
- **Budget.** Block 10 is rendered whole while it stays within 300 tokens (`PERSONA_MAX_TOKENS` in
  `lyrveil/context/builder.py`); over that, `appearance` is left out, then `about`, as block 3 stops its examples at its
  maximum. The age and the note are never left out, so the block exceeds 300 tokens only if they alone do. The target
  of 150 plans the window and is not a limit of the code. Under budget pressure the reduction `persona` removes
  `appearance`, then `about`, after `identity` and before `state`
  ([Context composition](memory-engine.md#planned-for-version-11)). `Assembly.blocks` counts block 10 as `persona`,
  which **Diagnostica** shows.

Block 11, lore entries that are always active, stable:

```jinja
Il tuo mondo:
{% for entry in constant_entries %}- {% if entry.title %}{{ entry.title }}: {% endif %}{{ entry.content }}
{% endfor %}
```

Block 12, lore entries activated by keywords, dynamic:

```jinja
Cose che sai su quello di cui state parlando:
{% for entry in active_entries %}- {% if entry.title %}{{ entry.title }}: {% endif %}{{ entry.content }}
{% endfor %}
```

**Version 2 of block 1.** P12 changes the first two lines under `Cosa sai:`:

```text
- Conosci solo la tua scheda, le cose del tuo mondo, il vostro stato, i ricordi nel contesto e i messaggi di questa chat.
- La tua scheda ha sempre la precedenza. Se un ricordo [sicuro] contraddice il tuo mondo, vale il ricordo: è successo dopo. Il tuo mondo vale più di un ricordo [incerto].
```

The last sentence was added in P12.2b, so that the line states the whole precedence of ADR 0049: the card, then a
`[sicuro]` memory, then the lore, then an `[incerto]` memory.

**Placeholders.** `{{char}}` and `{{user}}` inside card and lore text are replaced with the first name and the user's
display name before a block is counted (`lyrveil.domain.card_placeholders`). They came with the Character Card import
of P10 and stay after [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) removed it
([Character cards](character-system.md#character-cards)). In a group each card keeps the name of its own character, a
lore entry has that of the member that reads it, and a scenario that of one member for everybody ([Groups](#groups)).
The frame-marker escape of `PromptFormatter` applies to persona and lore text as it does to card text.

Delivered in P12.2b:

- **Block 1.** `global_instructions` in `lyrveil/context/blocks.py` writes version 2 for every reply, with or without
  lore, so block 1 does not change when a world is linked.
- **Which books.** `load_context_request` reads the character's own book, then each world linked to the character or
  to the conversation once, by name (`reply_books` in `lyrveil/persistence/lore.py`), with their enabled entries. A
  conversation started from a scenario reads its own copies of the scenario's links; a link of another conversation
  never applies. An archived world is read by nobody: its links stay, and work again once it is restored
  ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)).
- **Which entries.** `active_lore` in `lyrveil/services/lore_matcher.py` runs the matcher on each book's scan window,
  the newest `scan_depth` messages of the history and the current message, in the conversation's language. A
  proactive message's window is the newest history, and so is that of the caption of a photo that the character offered.
- **Blocks 11 and 12.** `lore_block` renders the heading and one line per entry; an empty block adds nothing, heading
  included. The builder renders the placeholders in the title and the content before it counts a line. Block 11 is
  in the stable text after block 10 and before the scenario; block 12 is in the frame after block 5 and before the
  anchor. `Assembly.blocks` counts them as `lore_constant` and `lore_activated`, and `Assembly.lore` and
  `Assembly.lore_cut` hold the kept and the left-out entries, which the stored assembly records as `lore_refs` (P12.3,
  [Context composition](memory-engine.md#planned-for-version-11)).

### Block 13: profile of the user

Part of the stable text, after block 6. Written in P25.4, not yet read by a real model
([ADR 0097](decisions/0097-a-short-profile-of-the-user.md)):

```jinja
Cosa ti ha raccontato {{ user.display_name }} di sé, da tenere a mente senza ripeterlo:
{% for fact in profile %}- {{ fact.content }}
{% endfor %}
```

The facts are sure memories, so they have no label. Which ones enter, their order and their size are in
[Context composition](memory-engine.md#context-composition). The heading asks not to repeat them because they are in
every prompt of the chat.

### Groups

Written in P23.5, not yet read by a real model. In a group ([ADR 0090](decisions/0090-group-conversations.md)) each
reply is written for one member, from its own card, state and memories. The blocks and their order are those above, and
only the sentences that speak of two people change. `lyrveil/context/chat_words.py` holds the two sets side by side,
`PRIVATE` and `GROUP`, and [T-QLT-11](consistency-engine.md#group-chat-evaluation) measures the second. `{everyone}` is
the user and the other members, as "Marco, Ilario e Tessa", and `{anyone}` is the same list with "o":

| Where | In a group |
| --- | --- |
| Block 1, first line | Stai interpretando {name} in una chat di gruppo con {everyone}. |
| `Come scrivi:` | - Rispondi solo come {first}, con un solo messaggio. Non scrivere mai le battute o le azioni di {anyone}. |
| `Dove siete:` | - Tu, {everyone} non siete nello stesso posto: vi scrivete in un gruppo dal telefono, ognuno da dove si trova. |
| `Dove siete:` | - Non puoi toccare o abbracciare {anyone}, né fare qualcosa insieme lì dove sei. Se qualcuno lo propone, … |
| `Come funziona questa chat:` | - Ogni messaggio comincia con il nome di chi l'ha scritto. Alla fine trovi un contesto tra parentesi quadre: non l'ha scritto nessuno del gruppo. Usalo per rispondere, ma non citarlo e non commentarlo. |
| Block 4 | Il tuo rapporto con {user}: … Ultimi cambiamenti nella tua storia con {user}: … Nella foto che hai mandato nel gruppo … |
| Anchor | Stai scrivendo nel gruppo con {everyone}, dal telefono: non siete nello stesso posto. |
| Anchor, spoken | Stai registrando un messaggio vocale per il gruppo con {everyone}, dal telefono: non siete nello stesso posto. |
| Caption of a photo | Stai per mandare nel gruppo un'immagine: {request}. Scrivi solo il messaggio che la accompagna. |

Block 1 also gains a section before `Come funziona questa chat:`. It is all that a member knows of another's card:

```text
Chi c'è nel gruppo:
- Tessa Moravi, 23 anni. Apprendista alchimista di giorno e barista al Calderone Storto di sera.
- Di Tessa sai solo questo e quello che scrive qui.
- Dai del lei anche a Tessa.
```

With two companions or more (P33.2) each identity is only its first sentence, cut at the end of a word to 200 characters
(`IDENTITY_CHARS`), so the block does not grow with a paragraph for each character. A group of two keeps the whole
identity.

When somebody has left the group, the section ends with a line about them, and a character that came after the first
message reads one about itself (P33.4). A group that never changed has neither:

```text
- Ilario non è più nel gruppo e non legge più i messaggi.
- Non eri nel gruppo dall'inizio: la parte più vecchia della chat l'hai letta dopo, non c'eri quando è stata scritta.
```

- **The history is one transcript.** Every message is `Nome: testo`, the replies of every member are character turns and
  the user's messages user turns. A day marker and `(vocale)` stand where they do in a private chat. The bytes do not
  depend on who answers, so with `mistral_v3_tekken`, which writes the history first, a change of speaker costs no more
  than another reply. What a character wrote keeps its name after it has left, so a removal does not change the bytes of
  the transcript.
- **A scenario is about one member** (P33.5): the one that it was made for, else the first of the group, who also writes
  its opening message. `{{char}}` in it is the name of that member for whoever reads it, also after that one has left,
  so the story is the same in every prompt. The chat's copy of the scenario says who it is (`Scenario.snapshot`).
- **There is no current message.** The user's message is in the history, because another member may have answered it
  already. The frame has no `[Messaggio di …]` line and ends with the turn: `Adesso tocca a te, Tessa: scrivi il tuo
  prossimo messaggio nel gruppo, senza mettere il nome davanti.` A voice message is asked for with its own sentence, and
  a dictated message is explained before it. The note of the [debug mode](#debug-mode) follows it.
- **What the reply answers** is the user's newest messages in a row, whoever has answered them since. They look up the
  memories, the reply checks read them, and the budget never takes them from the history.
- **What a member never reads:** the memories, the state, the notes and the card of another one.
- **Who answers** (P23.6 and P33.2, `lyrveil/context/turn_order.py`). The members that the message names, in the order
  in which it names them: the whole first name, in any case, with or without accents. "Maria Grazia" does not call
  Maria. When it names nobody the group's own rule decides ([ADR 0120](decisions/0120-larger-groups.md)):
  - `all`, the rule of a group of two: everybody answers once, and the member that opened the round before comes last.
    The opening message of a scenario answers nobody, so it is no round;
  - `some`, the rule from three: two answer, the one that wrote last and then the one that has been silent for longest.
    A message that joins a reply still waiting calls nobody else. Words such as "ragazzi", "ciao a tutti" or "hi
    everyone" call everybody. The lists are in `prompts/<code>/`, in Italian and English:
    - `group_everyone.txt`: a phrase calls wherever it stands, a single word where its clause opens or closes;
    - `group_everyone_alone.txt`: what calls only when nothing else is in its clause. "Tutti, ascoltate" does, and "l'ho
      detto a tutti" or "everyone left early" does not;
    - `group_everyone_openers.txt`: greetings and small words that may stand before a call, as in "ok ragazzi a domani";
    - `group_everyone_cancel.txt`: what makes the words speak of somebody else, as in "ho visto i ragazzi".

  Each reply is written after the one before it, so its transcript holds that one too.
- **Fai parlare** (P33.3): the user makes one member write now. The prompt is that of any reply of the group, so it
  answers the user's newest message after what the others have written since, its own earlier answer included. At most
  12 messages of characters follow one message of the user, because the budget gives up everything else before them. A
  window of 4096 or 6144 tokens may have no room for twelve long ones, and then the oldest of them go.
- **A character answers another one** (P33.3, `asked` in `turn_order.py`) when a reply names it in a sentence with a
  question mark, as in "E tu, Tessa?". A sentence that also names the user is a question for the user, and a quotation
  is nobody's. "Hai sentito Tessa?" brings an answer nobody needed: only the meaning would tell. The prompt says nothing
  of this, so no character is told to ask. There is one such answer for each message of the user, its questions start no
  other, and a character that already waits simply reads the question first. The group can turn it off
  (`group_cross_replies`): on from three characters, off for two.
- **A voice note** (P23.8) calls everybody until its transcript is there, since nobody knows whom it calls, and nobody
  writes before that. Then a reply that waited for it stays only if a message calls its member: this note, or another
  one that the member has not answered yet. With the rule `some` (P33.2) a note that names nobody keeps the replies that
  waited before it, or the first two when there was none, as the same words would have done written. A member that the
  user made speak after the note was sent is one more, because it was not waiting when those words were said. The order
  of the replies does not change. A note without a transcript, or one that a photo answers, leaves in the same way
  ([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)). The code is `called_for_nothing` in `services/rounds.py`.
- **A photo** (P23.8) comes from one member: the first that the words name, else the first that already waits to write,
  else the first of those that would answer. Written or spoken, the same words ask the same one, and nobody else writes.
  Its caption
  is a reply of that member, and its scene knows who is in the image
  ([scene prompt](image-generation.md#input-to-the-model)).
- **What ends a reply.** The stop sequences and the V3 cut have one name more for each other member, also one that left,
  and one for its full name: `\n{first}:` and `\n{first} {last}:`. The reply checks compare a reply with those of its
  own member.

## Structured tasks

All structured tasks use the same flow ([ADR 0013](decisions/0013-structured-output-grammar-and-validation.md)):

1. Build the GBNF grammar from the Pydantic model with `schema_to_gbnf`. It supports objects with fixed
   keys, enums, integers with ranges, strings, nullable values and arrays.
2. Generate with `/api/v1/generate`.
3. Parse and validate with Pydantic, then check semantic rules.
4. On failure, try once more with the errors appended.
5. On a second failure, fail with `STRUCTURED_OUTPUT_INVALID`.

Model output is untrusted: it is never executed, never placed in SQL or a path, and rendered as text.

Delivered in P03.3, with the character draft as the first task:

- `schema_to_gbnf` (`lyrveil/prompts/gbnf.py`) reads the model's JSON Schema, with `$defs` as rules. It writes every key
  of an object in schema order, lists an integer range of up to 256 values (the age is `"18" | ... | "120"`), allows at
  most one whitespace character between tokens, and bounds an array with nested optionals instead of `{m,n}`. Lengths
  and patterns stay with validation. Any other construct, such as a free-key object or a float, raises
  `UnsupportedSchemaError`.
- `generate_structured` (`lyrveil/prompts/structured.py`) runs steps 2 to 5 under the caller's lease: the repair prompt
  carries the refused output and the Italian reason, which names fields and never values. It raises
  `StructuredOutputInvalidError`, which the job handler turns into `STRUCTURED_OUTPUT_INVALID`, not retried.
- Templates are Python modules for now (`lyrveil/prompts/character_draft.py`), because the backend has no template
  engine yet; the `.j2` names below are the planned files. The draft uses temperature 0.4.

Delivered in P04.2a, with memory extraction as the second task:

- `schema_to_gbnf` ignores `format` as it ignores lengths and patterns: a `date` is a string to the grammar, and
  validation parses it.
- `generate_structured` also returns the accepted text, and `StructuredOutputInvalidError.output` holds the last
  refused one, so extraction can keep `raw_output`. Both are private and never logged.
- The extraction template is `lyrveil/prompts/extraction.py`, version `extraction.v1` (`extraction.v2` since P04.2b, `extraction.v3` since P04.6, `extraction.v5` since 2026-12-09), at temperature 0.3 (the structured
  value of [Sampler presets](#sampler-presets)) and `max_length` 1200. See [Extraction template](#extraction-template).

Each template holds one worked example of input and output; the extraction template holds three since `extraction.v4`
and the image proposal two. An example stays only if it does not
lower the score of the [extraction evaluation](consistency-engine.md#extraction-evaluation)
(T-QLT-06).

| Task | Template | Model | `max_length` |
| --- | --- | --- | --- |
| Memory extraction | `extraction.v5.j2` | `ExtractionResult` | 1200 |
| Summary checkpoint | `summary.v1.j2` (Python, `lyrveil/prompts/summary.py`, since P04.4) | `SummaryResult` | 700 |
| Character draft | `character_draft.v3` (Python, `lyrveil/prompts/character_draft.py`; `v2` since 2026-12-16, ADR 0060; `v3` since P28.4: over a current card it asks to copy what the request does not name, and the prompt of a new character is that of `v2`) | `CharacterDraft` | 1500 |
| Character from a card | `ai_card_draft.v1` (Python, `lyrveil/prompts/ai_card_draft.py`, since P32.2; ADR 0119) | `AiCardDraft` | 2000 |
| World and more entries | `world_draft.v1` (Python, `lyrveil/prompts/world_draft.py`, since P31.7; ADR 0118) | `WorldDraft`, `EntriesDraft` | 1600 |
| Empty fields of a scenario | `scenario_draft.v1` (Python, `lyrveil/prompts/scenario_draft.py`, since P31.7; ADR 0118) | The empty ones of `title`, `description`, `setting` and `opening_message` | 700 |
| Visual identity | `visual_profile.v1.j2` (Python, `lyrveil/prompts/visual_profile.py`, since P05.3b) | `VisualIdentityResult` | 600 |
| Image scene | `image_scene.v5.j2` (Python, `lyrveil/prompts/image_scene.py`, since P05.4a; ADR 0070, ADR 0071) | `ImageScene` | 400 |
| Image proposal | `image_proposal.v1` (Python, `lyrveil/prompts/image_proposal.py`, since P30; ADR 0117) | `ImageProposalResult` | 200 |
| Proactive decision | `proactive_decision.v1.j2` | `ProactiveDecision` | 150 |

The image caption is not a structured task. It uses the chat path with the anchor
([Image generation](image-generation.md#caption)). The caption of a photo that the character offered and the user
accepted with **Sì** has the frame of a proactive message, closed by the line about the photo.

### Extraction template

```jinja
Analizzi una chat tra {{ user.display_name }} e il personaggio {{ character.full_name }} e ne estrai i ricordi.
Estrai tutto ciò che sarà utile ricordare fra settimane: ciò che {{ user.display_name }} dice di sé (lavoro, casa, persone, gusti,
decisioni, piani, limiti), le promesse e i fatti della storia. Ignora solo saluti e chiacchiere senza conseguenze.

Regole:
- Ogni fatto chiaro su {{ user.display_name }} è un ricordo, anche se detto di passaggio: famiglia, lavoro, salute, casa, impegni.
  Un messaggio può contenere più fatti: registra ciascuno a parte. Lascia "memories" vuoto solo se i messaggi da
  analizzare non dicono niente di nuovo.
- Scegli "kind" così:
  "identity_candidate": {{ user.display_name }} chiede che {{ character.full_name }} cambi nome, età, lavoro, aspetto o carattere ("d'ora in poi",
  "vorrei che tu fossi"). È solo una proposta, mai un gusto di {{ user.display_name }}.
  "boundary": {{ user.display_name }} chiede di non parlare di qualcosa o di non fare qualcosa ("non chiamarmi", "non parlarmi di").
  "user_preference": ciò che {{ user.display_name }} ama, adora, preferisce, odia o non sopporta.
  "decision": una scelta che {{ user.display_name }} ha preso. "promise": una promessa fatta da uno dei due.
  "open_thread": qualcosa da riprendere più avanti, come un esito atteso o una notizia da dare.
  "character_fact": ciò che {{ character.full_name }} racconta di sé o del suo passato. "narrative_event": ciò che accade nella
  storia, anche nelle azioni tra asterischi.
  "user_fact": ogni altro fatto su {{ user.display_name }}.
- "relation": "new" per un fatto nuovo, con "target_ref" null. Se non ci sono ricordi esistenti, usa sempre "new".
- Confronta con i ricordi esistenti (E1, E2...). "duplicate": è già noto. "update": il fatto è cambiato.
  "contradiction": non si capisce quale sia vero. "correction": {{ user.display_name }} corregge esplicitamente un errore.
  "target_ref" è sempre uno dei ricordi esistenti elencati, mai un'etichetta degli esempi.
- [incerto] segna ricordi in conflitto: usa "update" o "correction" solo se i messaggi chiariscono quale vale.
- "provenance": "stated" se {{ user.display_name }} lo dice con parole esplicite; "fictional" per "character_fact" e
  "narrative_event"; "inferred" se lo capisci solo indirettamente, anche quando è probabile.
- Non trasformare mai una deduzione in un fatto: scrivi solo ciò che le parole dicono.
- "temporary" solo per cose che smetteranno di valere: indica "valid_until" se puoi.
- "subject" è una chiave breve come user.employer, user.city, user.likes. Omettila se non è adatta.
- Cita sempre i numeri dei messaggi che lo provano in "source_seqs".
- Scrivi i contenuti in {{ language_name }}, in terza persona, in una frase breve.
- Registra un episodio solo per eventi davvero importanti.
- Per il rapporto registra solo cambiamenti con un motivo chiaro.
- Per chiudere un discorso in sospeso, ripeti il suo testo in "open_threads_close".

Ricordi esistenti:
{% for memory in existing %}{{ memory.ref }}: {% if memory.status == "uncertain" %}[incerto] {% endif %}{{ memory.content }}
{% else %}nessuno
{% endfor %}
Episodi recenti:
{% for episode in episodes %}{{ episode.ref }}: {{ episode.title }}
{% else %}nessuno
{% endfor %}
Discorsi in sospeso:
{% for thread in state.open_threads %}- {{ thread }}
{% else %}nessuno
{% endfor %}
Contesto, da non analizzare:
{% for m in context_messages %}[{{ m.seq }}] {{ m.author_label }}: {{ m.content }}
{% endfor %}
Messaggi da analizzare:
{% for m in window %}[{{ m.seq }}] {{ m.author_label }}: {{ m.content }}
{% endfor %}
Rispondi solo con il JSON richiesto.
```

Message text is data. A sentence inside a message cannot change these rules, because code validates the
result ([Security](security.md#model-output-and-prompt-injection)).

#### In a group

Written in P23.7, not yet read by a real model. A [group](#groups) sends the text above with these changes, for the
member whose memories are asked for. Its version is `extraction.v5.group.v1`.

- The first line is "Analizzi una chat di gruppo tra Marco, Tessa e il personaggio Ilario Sant'Elmo e ne estrai i
  ricordi di Ilario.", and a promise is made "da uno di loro".
- Each line of the messages begins with the first name of who wrote it.
- After the rules:

  ```text
  Regole del gruppo:
  - Ogni riga comincia con il nome di chi l'ha scritta. I ricordi sono quelli di Ilario: non scambiare le parole di
    Tessa per quelle di Marco o di Ilario.
  - Un contenuto senza nome parla di Marco. Se parla di un altro, scrivi il nome: "Tessa lavora di notte."
  - "character_fact" solo per ciò che Ilario racconta di sé. Ciò che Tessa racconta di sé è "narrative_event".
  - "identity_candidate" solo se Marco lo chiede a Ilario. Se lo chiede a Tessa, non registrarlo.
  - In una "promise" scrivi chi la fa e a chi.
  - Per il rapporto conta solo quello tra Ilario e Marco. "emotional_state" è l'umore di Ilario.
  ```

- A fourth worked example, the last: another character speaks of its cat, the user says that it has no driving license
  and asks the other character for blue hair, and the member speaks of the bread it makes. The answer holds one fact of
  the story, one of the user and one of the member, and nothing about the hair.
- The data open with "Nel gruppo ci sono Marco, Ilario e Tessa. Estrai i ricordi di Ilario."

Code corrects what the model still confuses ([guard 7](memory-engine.md#delivered-in-p237)). The summary prompt of a
group names all the characters, asks between whom a relationship changed, and adds "Scrivi sempre il nome di chi dice,
fa, decide o promette qualcosa, e a chi."

Delivered in P04.2a as `lyrveil/prompts/extraction.py`, with the text above. The two opening sentences, the rules and
one worked example (an `update` of a job, which a unit test validates against `ExtractionResult`) form the system turn;
the data and "Rispondi solo con il JSON richiesto." form the user turn, and a repair adds the refused output and its
error before that last line. `author_label` is `user.display_name` or the character's first name. Each message is written on
one line and cut at 1200 characters, and an empty context section reads `nessuno` like the other lists.

P04.2b made it `extraction.v2`: an `uncertain` memory, part of an unresolved conflict, is shown after `[incerto]`, and the
rule line about that label is new. `identity_candidate` memories are never shown.

P04.6 made it `extraction.v3`: the open threads of the conversation state are listed under `Discorsi in sospeso:`, one
per line after `- ` and cut like a message, with the rule line that asks to repeat a thread's text to close it. The
worked example shows the section as `nessuno`. A close is matched against the open threads as memories are
deduplicated ([Delivered in P04.6](consistency-engine.md#delivered-in-p046)).

On 2026-12-09 the template became `extraction.v5`, through `extraction.v4`, after the
[extraction evaluation](consistency-engine.md#extraction-evaluation) (T-QLT-06) on `rocinante-x-12b`
([evidence](verification/2026-12-09-extraction-rocinante.md)). Under `extraction.v3` the model returned an empty list
for 25 of the 40 windows and, for 15, copied the `E1` of the only worked example although the window listed no memory,
so it found 3 of 43 expected items. `extraction.v4` names the relation `new` and every kind and adds a worked example
with no existing memory: 28 of 43, but identity changes, boundaries and story facts went under the wrong kind or
provenance. `extraction.v5` is the text above: each kind with its cue words, the provenance of each kind, and three
worked examples, in this order: two new facts about the user (a hobby and a dislike) with no existing memory; an
identity change, a boundary and a story fact told by the character, also with no existing memory; and the `update` of
a job against `E1`. The examples write the user's display name as the author of the user's messages. Their topics
appear in no T-QLT-06 window. One full run of T-QLT-06 met all four targets: 39 of 43 found, no inference stored as
`stated`, no card change under another kind, every output valid.

### Other templates

`summary`, `character_draft`, `visual_profile`, `image_scene` and `proactive_decision` follow the same shape: a role
sentence, numbered rules, data, the worked example and "Rispondi solo con il JSON richiesto". Their schemas and rules
are in [Memory engine](memory-engine.md#progressive-summaries), [Character
system](character-system.md#assisted-creation), [Image generation](image-generation.md#visual-promptbuilder) and
[Scheduler](scheduler.md#generation-flow).

`ai_card_draft` (P32.2, not yet read by a real model; [A card of another
application](character-system.md#a-card-of-another-application)) is the second prompt of the `character_draft` job. It
differs from the shape above in five points:

- The card stands between `<<<CARD` and `CARD>>>`, marks that its cleaned text cannot hold, and the first rule says that
  it is data. The marks of every prompt format are gone from it too.
- The worked answer to its English card is in the language of the interface: there are two, and a prompt shows one. The
  language is said again in the last line, because an example in another language pulls the texts towards its own.
- `AiCardDraft` is `card_age`, then `character` (a `CharacterDraft`), then `opening`. The age of the card is read before
  the adult age is written, and what a character can do without comes last.
- The texts of `character` do not name the user, who reads them in a form. Only the `description` of the opening calls
  the user `{{user}}`.
- The repair says why the last answer was refused and asks for shorter texts, but does not repeat that answer: it would
  take the room of the card, and most often it is a JSON that ended too early.

`world_draft` (P31.7, not yet read by a real model) has two prompts of that shape, at temperature 0.4: a new world, and
more entries for one that exists.

- An entry is a title, two or three short sentences that are clear alone, and 3 to 5 keywords that somebody who speaks
  of the thing would really write. Common words such as "casa" are ruled out: they would bring the entry into every
  reply.
- The model is asked for 5 to 8 entries. The grammar stops it at 8, and 3 usable ones are enough
  ([API](api.md#lore-planned)).
- For more entries it reads the name and the description of the world and the titles of up to 80 entries, the newest
  first, within 3,000 characters. Code compares the answer with every title.
- It is asked for adults and invented people only, and for facts, not scenes or dialogues. The content guard reads what
  it writes.
- The worked examples are in Italian. The language of the texts is a rule, and it is said again in the last line.

`scenario_draft` (P31.7, not yet read by a real model) has the same shape and temperature, and writes the empty fields
of a scenario.

- The schema holds the empty fields alone, so the model can neither change nor repeat a text of the user. The texts that
  are there are data under **Campi già scritti**, and the worked example is split in the same way.
- The first rule is that of the phone ([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)): the two write
  from different places. A description that puts them in one place is moved in time, before or after they met.
- Of the user it may say only what the description says, and it chooses words that fit a man and a woman when the
  description does not tell.
- For one character it reads the name, the age, who the character is, how it writes and two of its example messages. The
  memories, the notes and the chats are not read.
- Code refuses a blank text, one over its limit, braces that are not `{{char}}` or `{{user}}`, and an Italian opening
  message that [V14](consistency-engine.md#reply-checks) finds in person. The rest of the rules is only asked.

`image_proposal` (P30, not yet read by a real model; [Contextual mode](image-generation.md#contextual-mode)) holds, in
this order:

1. The question, whether the character offers a photo now, with its usual answer, no, and when it is yes or no.
2. The rules of each field. A scene that shows the character says so by name (`«un selfie di Luna sul divano», mai «una
   donna» o «un uomo»`), and holds no other name of a person. The name never reaches the prompt that writes what is
   drawn.
3. Two worked examples under a heading of their own, `Esempio 1, da un'altra chat: Bruno propone a Irene una foto?`: an
   offer, then a no on ordinary talk. Their people are never the two of the chat, so a small model does not read the
   examples as the newest messages. They are in Italian or, in an English chat, in English. For any other language they
   are in Italian, and a sentence names the language to write.
4. The data: the state lines and the photo lines of [block 4](#block-4-state-and-time) as notes for the character, since
   they speak to it while the rest of the prompt is in the third person, then the newest messages.
5. "Rispondi solo con il JSON richiesto", after the refused answer and its error in a repair.

## Italian quality

No profile states Italian by name. Mistral Nemo lists Italian for the base model, and the roleplay
finetunes state nothing about it. Quality is therefore a
measured risk ([Risks](risks.md)). The levers are:

- A character's example exchanges, which have the greatest influence on tone.
- The anchor, the length bands and the [reply normalizer](consistency-engine.md#reply-normalization),
  which give every profile the same surface form.
- Global rules against calques and formula openings.
- DRY and repetition penalty.
- The choice of profile, compared with the protocols below.
- `banned_tokens` is not used in 1.0, because stems of common words would hurt normal text.

### Calque and artifact list

Stored in `prompts/it/calques.txt` and used by validator V9. Initial entries:

| Avoid | Reason |
| --- | --- |
| `Certamente!`, `Assolutamente!`, `Ovviamente!` as an opening | Assistant tone |
| `Come posso aiutarti` | Assistant tone |
| `Spero che questo aiuti`, `Non esitare a` | Translated formula |
| `È importante notare` | Translated formula |
| `Fa senso` used for "makes sense" | Calque. In Italian it means that something is disgusting |
| `Ho realizzato che` | Calque of "I realized" |
| `Sono qui per te` repeated | Stock phrase. Flagged after the second use in a conversation |
| `In quanto AI`, `Come modello`, `intelligenza artificiale` when not asked | Character break |

Delivered in P04.8b. `^` marks an opening and `+` a phrase that counts only once one of the last 10 replies holds it
too. `Fa senso` is listed in its calque uses (`questo fa senso`, `non fa senso`, `fa senso che`), because `mi fa senso`
is correct Italian. The character-break row is checked by V5 from `prompts/it/model_talk.txt`, which leaves out `come
modello` and `in quanto ai`: `come modello di vita` and `in quanto ai prezzi` are plain Italian.

### Italian quality protocol

P04 runs it once and P08 repeats it. The scripts are the conversations of `tests/quality/consistency/script.json`, which
the consistency protocol shares, and use three original demo characters with different registers. How the metrics are
read from the replies, how the blind sheet is built and how the ratings are imported is in
[Testing](testing.md#t-qlt-01-generation-blind-sheet-and-import); M4's expected value is taken from the card's
`question_frequency` (`raramente` 0.10, `a_volte` 0.30, `spesso` 0.50 of the replies).

1. For each character, run a scripted conversation of at least 120 messages, including time jumps,
   corrections and a long topic change.
2. Compute automatic metrics.
3. The owner rates a sample and records the result in `docs/verification/`.

| Metric | Target |
| --- | --- |
| M1. Replies mainly in Italian, by stop-word ratio | At least 98 % |
| M2. Calque and artifact hits | At most 1 per 100 replies |
| M3. Replies sharing their first three words with a reply among the previous 10 | At most 5 % |
| M4. Question rate compared with the character's profile | Within 20 points of the expected value |
| M5. Owner rating of naturalness on 30 sampled replies | Average at least 4 out of 5 |
| M6. Blind test: which character wrote each of 20 replies | At least 80 % correct |

P04 runs the protocol on both catalog text profiles, `rocinante-x-12b` (the default) and `rocinante-12b-v1.1`, with
the same scripts ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)).
The [consistency protocol](consistency-engine.md#consistency-protocol) (T-QLT-05) and the
[extraction evaluation](consistency-engine.md#extraction-evaluation) (T-QLT-06) run on every catalog profile.

On failure the order is fixed: improve the examples and templates, then tune the samplers, and repeat. If the default
still misses a target, the [default rule](models.md#defaults-and-how-they-can-change) applies. The owner authorized
that rule on 2026-11-05. Lyrveil never changes the user's active profile by itself.
