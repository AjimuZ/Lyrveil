# Changelog

All notable user-visible changes are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

Not released. This section records the design documentation and, from phase P01, the application as it is built. Where
an entry says "not yet run", the test was written and had not run then. The automated tests of all these entries passed
on 2026-12-25 with stand-ins for the models
([record](docs/verification/2026-12-25-automated-levels.md)), and those of P29 and P30 on 2026-12-26
([P29](docs/verification/2026-12-26-look-from-a-picture.md),
[P30](docs/verification/2026-12-26-photo-that-the-character-offers.md)). The tests of P34 have not run yet. For P07.7,
P07.8 and P21 to P30, the tests that need Docker on Windows or the graphics card, and the app with the real models, have
still not run.

### Added

- **Ricorda questo** on a message of yours says who will remember it when you have added a character after writing it
  (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)): those who were already in the group. Written, not yet run.
- A measurement for groups of three (P33.7, [ADR 0120](docs/decisions/0120-larger-groups.md)):
  `scripts\lyrveil.cmd test quality GroupChat three` says whether one text model keeps three characters apart in the
  same chat, with the targets of two. Its result decides whether larger groups stay. Written, not yet run.
- The memory of a character still lists the groups that it has left (P33.6, [ADR
  0120](docs/decisions/0120-larger-groups.md)): in **Conversazione** they say **non è più nel gruppo**, and what the
  character remembers of them can be read and corrected as before. Written, not yet run.
- **Fai parlare qualcuno** beside the composer of a group (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)):
  choose a character and it writes now, without a message of yours. The menu says who is already answering, and why
  nobody can write when you have not written yet or when 12 messages of theirs follow your last one. The sound of a
  reply tells you that it has come, also when the others were heard already. Written, not yet run.
- The messages of a group say who came and who left (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)): **Hai
  aggiunto Tessa** and **Hai rimosso Dario** stand where it happened. Written, not yet run.
- An open chat and the chat list follow at once what you change on another device (P33.6, [ADR
  0120](docs/decisions/0120-larger-groups.md)): who is in a group, how the chat works, a pin or an archived chat.
  Written, not yet run.
- Change who is in a group, and who answers (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)). In the details of
  the chat, under **Chat**, **Personaggi del gruppo** adds characters and removes them, after telling you what they
  will read and remember, and takes a removal back until somebody writes. **Chi risponde** lets everybody answer or two
  at a time, and **Possono rispondersi tra loro** lets a character answer another one. Both are automatic until you
  choose. Written, not yet run.
- Start a group with up to six characters (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)). In **Nuova
  conversazione** you tick the others under **Insieme a**, where a long list has a search, and a line says who will
  answer you. A name that is already in the chat, yours included, is not offered. Written, not yet run.
- The app shows groups of up to six characters (P33.6, [ADR 0120](docs/decisions/0120-larger-groups.md)). Each has a
  colour of its own, the picture of the chat says how many are not in it, and the line under the title says who is there
  while nobody writes. Who leaves a group keeps the name on its messages. In the menu of a larger group **Personaggi del
  gruppo** leads to the profile and the memory of each. Written, not yet run.
- The text model can write a scenario from a description in your words (P31.7, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)): **Fallo scrivere al modello**, in the form of a
  scenario. It writes only the empty fields and changes none that you wrote, and for one character it follows who that
  is and how it writes. You correct the texts, and nothing is saved before **Salva scenario**. Written, not yet run.
- The text model can write a world, or more entries for one, from a description in your words (P31.7, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)): **Fallo scrivere al modello** in **Nuovo mondo**, and
  **Aggiungi voci da una descrizione** in the page of a world. It proposes up to 8 entries with their keywords. You
  correct, remove and add them, and nothing is saved before **Crea mondo** or **Salva**. The app asks before a proposal
  is lost. Written, not yet run.
- Start a group from a scenario (P33.5, [ADR 0120](docs/decisions/0120-larger-groups.md)). The character that the
  scenario was made for writes the first message, in any place of the group, or the first character when the scenario is
  for anybody, and all of them know whose story it is. For now only the API does it: the app follows. Written, not yet
  run.
- Add a character to a group, or remove one (P33.4, [ADR 0120](docs/decisions/0120-larger-groups.md)). Who comes later
  has read the chat, but remembers only what is written from then on, also when you correct an older message. Who leaves
  remembers up to its last message and reads and writes nothing more, not even a new version of that message; its
  messages and its memories stay. You can take a removal back until somebody writes, one that was added by mistake
  leaves no trace, and the character that the chat started with always stays. For now only the API does it: the app
  follows. Written, not yet run.
- The text model can write a world, or more entries for one, from a description in your words (P31.7,
  [ADR 0118](docs/decisions/0118-worlds-and-scenarios-together.md)): **Fallo scrivere al modello** in **Nuovo mondo**,
  and **Aggiungi voci da una descrizione** in the page of a world. It proposes up to 8 entries with their keywords, and
  the form says what was left out. You correct, remove and add them, and nothing is saved before **Crea mondo** or
  **Salva**. The app asks before a proposal is lost, and when the answer of a save does not arrive it looks whether the
  entries are already there. Written, not yet run.
- Start a group from a scenario (P33.5, [ADR 0120](docs/decisions/0120-larger-groups.md)). The character that the
  scenario was made for writes the first message, in any place of the group, or the first character when the scenario is
  for anybody, and all of them know whose story it is. In **Nuova conversazione** **Scenario** offers the ones that fit
  the characters you chose. Written, not yet run.
- Add a character to a group, or remove one (P33.4, [ADR 0120](docs/decisions/0120-larger-groups.md)). Who comes later
  has read the chat, but remembers only what is written from then on, also when you correct an older message. Who leaves
  reads nothing more; its messages and its memories stay. You can take a removal back until somebody writes, and the
  character that the chat started with always stays. Written, not yet run.
- Sound effects (P34, [ADR 0121](docs/decisions/0121-sound-effects.md)). In the open chat a short sound says that your
  message left, that a reply or a photo is there, or that something went wrong. A message in another chat has its own
  sound, also while the page is hidden on a computer. In a group a round of replies is one sound. None is heard over a
  voice message, while you record, or for what you have already seen. **Effetti sonori** in **Impostazioni** switches
  them off and sets their volume, for each browser, and **Prova i suoni** plays two of them. Written, not yet run.
- Copy a scenario or a world with **Duplica** (P31.6, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)). The copy of a scenario keeps its persona and its worlds.
  The copy of a world has all its entries and no link, so that no chat reads both, and it opens for you to change it.
  Written, not yet run.
- The details of a chat say which worlds it reads and why (P31.5, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)): **Mondi di questa chat**, in the **Chat** tab, lists
  those linked to the chat, those that come from the profile of a character and its own book, and marks an archived
  world, which nobody reads. You link and unlink the worlds of the chat there. Written, not yet run.
- Choose the worlds of a chat when it starts (P31.4, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)): **Nuova conversazione** lists your worlds under
  **Mondi**, and those that you press are read by this chat alone, from its first message. A world has **Inizia
  conversazione** too: the world is already chosen, and so is a character that is linked to it. A new scenario asks for
  its worlds while you write it, not after you have saved it. Written, not yet run.
- The chat list can show only the chats of one world (P31.3, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)): choose it under **Mondo**, beside **Attive** and
  **Archiviate**. It works together with the search, and **Togli il filtro** brings every chat back. The choice lasts
  until you close the tab, and ends by itself when the world is archived or deleted. Written, not yet run.
- A scenario has a **Persona** (P31.2, [ADR 0118](docs/decisions/0118-worlds-and-scenarios-together.md)): who you are in
  it. **Nuova conversazione** finds it already chosen, and there you can change it. Written, not yet run.
- In a group a character can answer another one (P33.3, [ADR 0120](docs/decisions/0120-larger-groups.md)): when a reply
  asks somebody else something by name, that one answers, once for each message of yours. It happens by itself from
  three characters on. With two it is off until you turn it on in the details of the chat. Written, not yet run.
- Make one character of a group write without sending a message (P33.3,
  [ADR 0120](docs/decisions/0120-larger-groups.md)): it goes on from what the others have just said. At most 12 messages
  of characters follow each of yours. Written, not yet run.
- Groups of up to six characters (P33.2, [ADR 0120](docs/decisions/0120-larger-groups.md)). From three on, two answer
  each message: the one who wrote last and the one silent for longest. Call somebody by name and only they answer; write
  "ragazzi", "ciao a tutti" or "hi everyone" and everybody does, by voice too. For now only the API changes who answers:
  the app follows. Written, not yet run.
- **Scenari** shows the name of the character and yours where a scenario has `{{char}}` and `{{user}}`, and the form
  says what the two mean. Written, not yet run.
  "ragazzi", "ciao a tutti" or "hi everyone" and everybody does, by voice too. The details of the chat change who
  answers. Written, not yet run.
- Start a new character from a character card made for another chat application (P32, [ADR
  0119](docs/decisions/0119-a-character-that-starts-from-a-character-card.md)). In **Nuovo personaggio**, **Parti da una
  character card** reads its PNG or JSON file and shows the text, which you can correct; **Importa un personaggio**
  given such a file opens the same page. The model writes a new character from it in your language, for you to change
  and save, and you can say what you want different. It also writes how the chat can begin, which is saved as a scenario
  unless you say no, with the name that the character has when you save it. The picture and the lore of the card are
  added if you tick them and the character keeps the name, and an open **Lore** page shows the entries as they arrive. A
  character of a film, a game or an anime becomes a new person with a similar nature. A card about a minor or a real
  person is refused, and the file is not saved. Written, not yet run.
- A character can offer you a photo (P30, [ADR 0117](docs/decisions/0117-a-photo-that-the-character-offers.md)). Turn on
  **Foto proposte dal personaggio** in **Impostazioni**: now and then, when you stop writing and there is something to
  see in what you were speaking of, the chat asks whether you want it. Only a yes draws it: **Sì**, or a message that
  asks to send it, such as "sì, mandamela". A bare "sì, dai" draws nothing, but the character knows what it offered. At
  most one an hour, never soon after another photo and never in a group; it leaves after a day, or when the messages it
  came from change. Off until you turn it on.
- Take the look of a character from a picture (P29, [ADR
  0116](docs/decisions/0116-the-look-of-a-character-from-a-picture.md)). **Ricava l'aspetto da un'immagine**, before the
  card is written or in **Aspetto**, reads a drawing and proposes hair, eyes, skin, distinctive marks, accessories and
  clothes in words, which you correct. The model that writes a new card is told the same words. Locked fields stay, and
  **Torna alla scheda di prima** undoes it. The face is not copied, no image model sees the picture, and it is not
  saved. An explicit picture, or one with a sign of a child, is refused. Written, not yet run.
- A third optional model of the speech service, **WD SwinV2 Tagger v3** (467 MB, Apache-2.0), reads that picture on the
  processor (P29.3, P29.4). Download it from **Lettura delle immagini** in **Modelli AI** or with
  `scripts\lyrveil.cmd models -Vision`. Written, not yet run.
- Where you upload a picture for a character, the page says which ones may be used: only those you have the right to
  use, and no photo of a real person without consent (P29.2). Written, not yet run.
- Group chats (P23, [ADR 0090](docs/decisions/0090-group-conversations.md)): in **Nuova conversazione** choose a second
  character under **Insieme a**. Both answer, one after the other, or only the one you call by name; "mandatemi una
  foto" brings one photo, from one of them. A name and a picture tell who writes. Each has its own memories, its own
  relationship with you and its own voice, and the details and the **Memory Studio** show them apart. In a group nobody
  writes to you first. How well the text models keep two characters apart has not been measured yet. Written, not yet
  run.
- `scripts\lyrveil.cmd test quality Extraction group` measures what a group leaves in the memory (T-QLT-06): 18 windows
  of a chat with two characters, with a target for the words of one character kept as a fact about you or about the
  other. Written, not yet run.
- Write "mandami un vocale", "rispondimi a voce" or "send me a voice note" and the character answers with a voice
  message (P24.10, [ADR 0114](docs/decisions/0114-a-voice-message-asked-for-in-words.md)). It is read by lists of words,
  in Italian and in English. Where **Risposte vocali** is **Mai**, every reply stays written. Written, not yet run.
- The chat list says when the last message is a voice message, with its text once it is there (P24.8). Written, not yet
  run.
- When the microphone does not open, the chat says why and what to do (P24.8,
  [ADR 0113](docs/decisions/0113-recording-a-voice-message-in-the-browser.md)): ask again, or open **Microfono dal
  telefono** where the page is not secure. You can also send a sound file made with another app, up to 3 minutes long,
  after you have heard it. Written, not yet run.
- Record a voice message in the chat (P24.8, [ADR 0113](docs/decisions/0113-recording-a-voice-message-in-the-browser.md)),
  also from the phone over HTTPS. While the message is empty the microphone takes the place of **Invia**: one tap
  starts, and your hands are free. Send it at once, or stop, hear it, and send it or throw it away. A call, a locked
  phone, another chat or the limit of 3 minutes ends the recording and keeps it. On a slow network you see how much has
  left, and one that does not arrive can be sent again. It needs the model that transcribes. Written, not yet run.
- A voice message plays in the chat (P24.8, [ADR 0094](docs/decisions/0094-voice-notes-in-the-chat.md)): a button, a
  waveform to jump in, three speeds, and always the text below. Nothing plays by itself, and two are never heard
  together. A recording that got no text says why: ask for it again, or type it. A character's voice says that it is
  generated. Written, not yet run.
- A switch for the image runtime (P27.5): `FAST_DISK=1` in `runtime/image-launch.env` starts ComfyUI with `--fast-disk`
  ([Launch files](docs/configuration.md#launch-files)). It may save RAM and time, and nobody has measured it here, so it is
  off. `scripts\lyrveil.cmd test gpu ImageProfiles noobai-xl-1.1 fast-disk` takes the numbers. A launch file from an
  earlier version stays valid. Written, not yet run.
- A second model for the realistic characters, **Juggernaut Moss V1**, in **Modelli AI** (P27.2,
  [ADR 0108](docs/decisions/0108-the-second-image-model-of-each-style.md)). Juggernaut XL Ragnarok stays the default. Moss
  is 13.01 GB, comes only when you download it, reads the photo as sentences, and is slower. It has not been tried on a
  computer yet, and its row says so. Written, not yet run.
- A second model for the anime characters, **Anima Aesthetic v1.1**, in **Modelli AI** (P27.2,
  [ADR 0108](docs/decisions/0108-the-second-image-model-of-each-style.md)). NoobAI-XL 1.1 stays the default. Anima is 5.63 GB,
  comes only when you download it, and its license allows private use only. It draws once at both qualities, so **Alta**
  gives a larger picture and not a second pass. **Rigenera** on a picture of Anima uses Anima again, or says that it is
  missing. It has not been tried on a computer yet, and its row says so. Written, not yet run.
- A character can answer with a voice message (P24.7,
  [ADR 0095](docs/decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). As the first choice it does so
  when you send it one; it can also do so now and then, or never: **Messaggi vocali** in **Impostazioni** says it for all
  chats, and **Risposte vocali** in the details of a chat for that one (P24.9). The chat says that it is recording, then
  the text arrives, and its sound after it. When the voice is not available the reply is written as always, and no text
  is ever lost. Written, not yet run.
- **Ascolta** on a message of a character lets you hear it in its voice (P24.7, P24.9,
  [ADR 0095](docs/decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). The text stays as it is, and the
  sound is made under it and starts once it is ready: prices, times, dates and short forms are said in words, emoji and
  gestures are not. A sound that fails can be asked for again, and every version of a reply has its own. Written, not
  yet run.
- Each character can have its own voice (P24.6,
  [ADR 0095](docs/decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)): one of ten, chosen by its gender,
  its character and its age, and not shared while a free one fits. Once a character has it, only you change it: an
  edited card, an update or a restored backup do not. **Voce**, in the profile of the character (P24.9), shows the
  voices that suit it best and why, plays a sentence of each, and saves the one you choose with its speed. Written, not
  yet run.
- **Ricorda questo** (P25.7), among the actions of a message, makes a memory of it at once. You see the text first and can
  correct it. The memory is certain, stays even if you later edit or delete the message, and asking twice does not
  store it twice. The sheet also shows what the character already remembers from that message. A message of the
  character can become a memory about the character or the story, never about you. Written, not yet run.
- What you say again stays fresh in the character's memory (P25.3). A fact repeated days later now counts as said now
  and weighs a little more, instead of fading like one said once. It is not stored twice, and the **Cronologia** of the
  memory says **Ripetuto da te**. Only your own words count, not the character's: a fact about you that you deleted or
  corrected does not come back because the character says it again. Written, not yet run.
- With long messages, a character no longer forgets the middle of the chat (P25.2,
  [ADR 0096](docs/decisions/0096-no-message-is-forgotten-in-silence.md)). Before, when long messages filled the prompt,
  the ones between the last summary and the visible part were in neither. Now they are summarized as soon as a reply
  leaves them out. Written, not yet run.
- A chat left for 15 minutes becomes memory (P25.1,
  [ADR 0096](docs/decisions/0096-no-message-is-forgotten-in-silence.md)). Before, its last messages were read only when
  you wrote again, so the character's other chats did not know them. It needs at least 4 messages not read yet, works
  also with proactive messages off, and waits while the text model is not loaded or a photo is being made. Written, not
  yet run.
- Lyrveil can take a voice note ([ADR 0094](docs/decisions/0094-voice-notes-in-the-chat.md), P24.5): the computer writes what
  it hears, on the processor and without the internet, and the character answers it like any message. The note keeps its
  sound, also when nothing could be understood: then it can be transcribed again, or typed. A photo can be asked by
  voice, and a downloaded chat shows each note with its length. It needs the speech service and its model. Written, not
  yet run.
- **Modelli AI** lists the two optional models of the voice messages (P24.9), says what each is for and downloads it.
  Before, only a PowerShell command could. Written, not yet run.
- **Impostazioni** has **Messaggi vocali** (P24.9): a switch, and when the characters answer with their voice: never, after
  a voice message of yours, or now and then too. A line says whether the two models are ready, which one is missing, or
  that the voice service does not answer. Written, not yet run.
- A new version that changes the database makes a backup first
  ([ADR 0102](docs/decisions/0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md), P25.18). When it
  cannot, for example for lack of space, Lyrveil does not start, says why and leaves the data as it was. The first start
  after such an update can take some minutes with many photos, and `start.cmd` waits for it. The Windows backup folder
  now keeps the newest 14 copies: **the older ones are deleted when the next backup is copied**. `LYRVEIL_BACKUP_KEEP` in
  `.env` changes the number, and `0` keeps every copy. Written, not yet run.
- **Impostazioni** has **Dimensione dei messaggi** (P25.17): **Piccola**, **Normale**, **Grande** or **Molto grande**, with
  a sample message. It changes the messages of the chats and the field where you write, at once and only in this browser,
  so a phone and a PC can differ. On a phone the field never goes under 16 px, or the page would zoom when it is
  touched. Written, not yet run.
- A chat can be saved as a file to read (P25.16). **Scarica la chat**, in the chat's menu, saves its messages as Markdown,
  with the days, who wrote them and the captions of the photos. **Impostazioni > Dati** saves every chat in one file, on
  the computer only: a paired phone downloads one chat at a time. Both say first that the file is not encrypted. It holds
  no memory and no photo, and Lyrveil cannot read it back. Written, not yet run.
- **Perché questa risposta** (P25.15), among the actions of a character's message, names the memories the character had at
  hand for that version of the reply, in plain words, with the text they have now. **Apri nella memoria** opens each one in
  the Memory Studio. It needs no diagnostic mode, shows no score and no prompt, and says so when nothing is stored: the
  oldest replies, the stopped ones and those edited by hand. Written, not yet run.
- A photo opens full screen inside the app (P25.14). In a chat and in its details it was a link to another browser tab,
  which left the app when it was opened from the Home Screen. It closes with **Chiudi**, `Esc`, a tap or the back button
  of the phone, and steps to the previous and next photo among the loaded ones. **Salva** downloads it, **Apri in
  Immagini** shows it in the gallery, and the photo of the last message has **Rigenera**. The gallery uses the same
  viewer. Written, not yet run.
- The user can write a memory by hand (P21.13): in the Memory Studio, once a chat is chosen, **Aggiungi ricordo** takes a
  short text, its kind and its importance. For the character it is a certain fact, in that chat and in those it shares
  memories with. The text of a memory that the user writes or corrects now passes the content safeguards of a
  character's card, so a text that mentions a minor is refused. Written, not yet run.
- The Memory Studio has the tab **Proposte** ([ADR 0081](docs/decisions/0081-a-proposal-changes-one-card-field.md),
  P21.8): when a chat says that the character is different from now on, such as a new age or a beard, the user chooses
  the field of the card, reviews the text and applies it, or ignores it. Nothing changes the card before that, a locked
  field stays as it is, and the change is a version like the others, so it can be restored. **Usa anche nelle foto**
  gives the photos the same detail when Lyrveil knows its tag. An ignored proposal does not come back from the same
  messages. Written, not yet run.
- A blind comparison of the image models
  ([ADR 0106](docs/decisions/0106-a-blind-comparison-decides-the-default-image-models.md), P26.7):
  `scripts\lyrveil.cmd test quality ImageModels` draws the same invented adults with the two models of each style, NoobAI-XL
  1.1 and Anima Aesthetic v1.1 for anime, Juggernaut XL Ragnarok and Juggernaut Moss V1 for realistic people. It
  downloads nothing: it says where each missing file comes from. It writes a page on which the owner chooses the better
  picture without knowing the model, and `test quality-rating` turns the answers into a verdict, which only proposes: no
  default changes by itself. Written, not yet run.
- A reply can be written again with a direction
  ([ADR 0101](docs/decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md), P25.13): beside **Rigenera**, which
  stays one tap, a menu offers **Più breve**, **Più lunga**, **Più dolce**, **Più ironica** and **Cambia argomento**, or a
  line of at most 200 characters. It holds for that version only: later replies, memories and summaries never read it.
  How closely the model follows it is not measured. Written, not yet run.
- **Diagnostica** shows how each reply was written ([Data model](docs/data-model.md#message_variants), P25.12): the model
  that was loaded, its sampler values, the tokens, the speed, and how long the reply waited, read the prompt and wrote.
  It holds no word of the chat. Replies written before have no record. Written, not yet run.
- The character sees when the day changes between the messages it reads
  ([Day markers](docs/prompting.md#day-markers), P25.10): each new day of the chat starts with its date, so "domani" said
  on Friday is not read as said today. With **Tempo reale** off nothing is added. Its effect on long chats is not measured
  yet. Written, not yet run.
- Several messages in a row get one reply
  ([ADR 0100](docs/decisions/0100-several-messages-in-a-row-get-one-reply.md), P25.9): a message sent before the character
  has shown a word of its answer joins that answer, which then comes after the last message and reads them all. Nothing
  waits for a fixed time, and a reply that has started to show is never thrown away. Written, not yet run.
- A chat says when the user writes in another language than the one it is set to
  ([ADR 0099](docs/decisions/0099-the-written-language-is-told-and-the-user-decides.md), P25.8): one line offers to set
  the chat's language, which decides how memories, summaries and reply checks read the messages, and **Lascia così** hides
  it for that chat. The language never changes alone. A photo can also be asked for in English ("send me a pic", "show me
  your outfit"), as in Italian. Written, not yet run.
- Lyrveil refuses the likeness of a real person
  ([ADR 0105](docs/decisions/0105-the-words-of-a-photograph.md), P26.6): "sosia di", "identica a" or "looks like" before a
  full name, and the name of somebody famous, in the looks and tags of a character, in the description of a new one and in
  the request of a picture. The message says why, in Italian or in English. A comparison without a name, such as "simile a
  sua madre", still passes. No list of names is complete, so this is best effort. Written, not yet run.
- A realistic character is drawn with the words of a photograph
  ([ADR 0105](docs/decisions/0105-the-words-of-a-photograph.md), P26.5): the prompt says the age of everybody as a number,
  that they are adults and dressed, and asks for natural skin and light. A tag that makes somebody look younger is left
  out. In **Aspetto** a note says that pink hair looks dyed in a photo and purple eyes like contact lenses. The pictures of
  the anime characters do not change. Lyrveil has drawn no photograph yet. Written, not yet run.
- Each style has its image model ([ADR 0104](docs/decisions/0104-the-style-of-a-character-and-its-image-model.md), P26.4).
  **Modelli AI** has a list for the anime characters, with NoobAI-XL 1.1, and one for the realistic ones, with
  Juggernaut XL Ragnarok, a photographic model of 7.11 GB that is downloaded only if you ask for it, with
  `scripts\lyrveil.cmd models -Model juggernaut-xl-ragnarok`. Without its file a picture of a realistic character stops
  and says why; it never becomes an anime picture. A checkpoint of your own says its style when it is registered.
  Lyrveil has drawn nothing with the new model yet. Written, not yet run.
- A character has a style, **Anime** or **Realistico**
  ([ADR 0104](docs/decisions/0104-the-style-of-a-character-and-its-image-model.md), P26.3), chosen at the top
  of **Aspetto** and when a new character is made from a chat. Characters made before are anime. The pictures already
  made stay as they are, and a change of style suggests a new avatar. Files exported from now on need this version of
  Lyrveil to be imported; older files are still read. Written, not yet run.
- **Nuovo personaggio** starts from a few words (P28.2, P28.3,
  [ADR 0109](docs/decisions/0109-a-portrait-before-the-character-is-saved.md)). Describe the character, choose **Anime**
  or **Realistico** and press **Crea personaggio**: the model writes the card, then its portrait is drawn while you read.
  **Un altro ritratto** draws another without loading the text model again, the last six stay to choose from, and
  **Carica un'immagine come ritratto** takes a picture of yours instead. The one on show becomes the avatar with
  **Salva personaggio**; the others go. **Compila a mano** opens the empty form as before, and its portrait can be drawn
  too. A page that is closed or a phone that is locked goes on where it was. The words **Bozza assistita** are gone, and
  the drawing comes first in the avatar tools, where it is **Un altro avatar** once there is one. Written, not yet run.
- A description can change a card instead of writing it again (P28.4). With **Cambia questa scheda** a request such
  as "falla più ironica, con i capelli corti" starts from what the form shows, saved or not. The Creator lists the fields
  that changed, and **Torna alla scheda di prima** puts the previous card back. Written, not yet run.
- The pictures of a character follow the look written in its card
  ([ADR 0110](docs/decisions/0110-tags-that-follow-the-written-look.md), P28.1). The image model reads English tags, which
  until now stayed empty unless the user chose them one by one in **Aspetto**. A card from a description now has them
  too, and **Riprova i tag** asks again when the model could not write them. After a save the model writes the tags of the texts
  that changed, when nobody is chatting; the history shows it as a version of its own. A character that lacks some gets
  them before its first picture. Locked fields and tags chosen by hand stay as they are. Written, not yet run.
- **Modelli AI** downloads a missing model with one button, **Scarica**
  ([ADR 0107](docs/decisions/0107-download-models-from-the-app.md), P27.4). Before the first byte a dialog shows the size,
  the free space, the license with its link and what it forbids. A card then shows the percent, the speed and the time
  left, with **Pausa**, **Riprendi** and **Annulla**, and a line with the percent shows on every screen. At the first
  start the chat list says **Per iniziare servono due modelli** and downloads both with one button, and a reply or an
  avatar that needs a missing model leads there. The states of a model are now **Pronto**, **Da scaricare** and
  **File non valido**, and the default one is marked **Consigliato**. Written, not yet run.
- The app can download the models itself ([ADR 0107](docs/decisions/0107-download-models-from-the-app.md), P27.3): one
  download at a time, of one or more models of the catalog, after their licenses are accepted. It can be paused, resumed
  after a restart of the computer, and cancelled, which deletes what is unfinished. A lost connection or an error of the
  site keeps what arrived, also for `scripts\lyrveil.cmd models`. The chats go on meanwhile, and they
  still have no way to the Internet: a container apart downloads, and it sees only the models. Written, not yet run.
- Chats can share their memories ([ADR 0079](docs/decisions/0079-chats-that-share-their-memories.md), P21.6): with
  **Memoria condivisa** on, in the chat details or when a chat starts, the chats of one character with the same
  persona use each other's memories, so what was said in one is known in the others. It is off by default and needs
  the option on in both chats. A fact known in several chats counts once, and of two values the last one the user
  said wins. **Diagnostica** says which chat a memory comes from. Written, not yet run.
- The Memory Studio has the tab **Conflitti** ([ADR 0080](docs/decisions/0080-the-user-settles-a-contradiction.md),
  P21.7): the memories that contradict each other stand together with the messages they come from, and the user ticks the
  true ones, even all of them, or says that none is. The true ones are certain for the character from then on; the
  others become **Smentito** and no longer reach it, and the same messages cannot bring them back. With **Memoria
  condivisa** the choice counts in all the chats that share. In **Ricordi** an uncertain memory has **Risolvi**, which
  goes there, in the place of **Conferma**. Written, not yet run.
- Spontaneous messages can be switched on
  ([ADR 0086](docs/decisions/0086-proactive-settings-in-the-api-and-the-screens.md), P07.7). **Impostazioni** has
  **Messaggi spontanei**, off as before, with **Massimo al giorno** for all chats together. The **Chat** tab of a
  chat's details has the same switch for that chat, with the hours in which the character may write, its reasons to
  write, the pauses and the limits. Both switches must be on. **Non scrivermi per primo** in the chat's menu stops them
  at once. Switching off forgets the messages that were waiting. No spontaneous message of a real model has been read
  yet, so how good they are is not known. Written, not yet run.
- An avatar can be deleted (P22.4): in the avatar tools of the profile and of the Creator every variant but the main one
  has **Elimina**, with a confirmation. An uploaded image or a crop is lost for good; an image that Lyrveil drew stays in
  **Immagini**. To delete the main avatar, another variant must become the main one first. Written, not yet run.
- **Foto su richiesta** in **Impostazioni** (P22.3): a switch, on by default, for the photos asked for in a message. With
  it off a character answers "mandami una foto" in words only, also after **Chiedi una foto**; **Rigenera** in
  **Immagini** and the avatars still draw. Written, not yet run.
- The image model and the image quality can be chosen
  ([ADR 0088](docs/decisions/0088-the-user-chooses-the-image-profile.md), P22.2): **Modelli AI** has **Usa** on the image
  profiles and on registered checkpoints, and **Qualità immagini** with **Alta** and **Rapida**, which takes less than
  half the time and draws a smaller picture. The choice holds from the next image, avatars included, with nothing to
  reload. An image being drawn is not affected, and **Rigenera** keeps the model and the quality of its image. Written,
  not yet run.
- A measurement for group chats ([ADR 0090](docs/decisions/0090-group-conversations.md), P23.2):
  `scripts\lyrveil.cmd test quality GroupChat` measures, on each catalog text profile, whether one text model
  keeps two characters apart in the same chat and what a change of speaker costs. Its result decides whether group chats
  stay as they are. Written, not yet run.
- `scripts\lyrveil.cmd test quality LongMemory` measures long chats
  ([ADR 0085](docs/decisions/0085-an-automatic-protocol-for-long-memory-and-phone-chats.md), P21.12). An invented person
  writes 168 messages to a character, or 504 with `long`, and asks about old facts, changed facts, dates and things
  never told. The result says how many answers were right, where each lost fact was lost, and how often the character
  acts as if the two were together. It needs about half an hour for each text model (an estimate), so a plain
  `test quality` leaves it out. Written, not yet run.
- An empty **Personaggi** list offers the demo characters (P22.8): **Aggiungi i personaggi dimostrativi** adds three
  invented characters, ready for a chat. Written, not yet run.
- **Impostazioni > Dati** works (P22.7, [ADR 0089](docs/decisions/0089-backups-from-the-data-page.md)): it lists the
  backups with their time and size, marks the ones made before a definitive deletion, and makes a backup now with
  **Fai un backup adesso**. It says where the files are and shows the command that restores one; nothing is restored,
  downloaded or deleted from the browser. Written, not yet run.
- A reply or a drawing can be stopped (P22.6, [ADR 0091](docs/decisions/0091-stopping-a-reply-or-a-drawing-from-the-chat.md)):
  **Ferma** under a message that is waiting or being written. A reply keeps the words it had written, a drawing and a
  reply that had not started leave the chat, and a new version that is stopped gives the earlier one back. Before, a
  stopped new version of a picture would have removed the picture from the chat. Written, not yet run.
- A world can be imported and exported (P22.5): **Importa mondo** in **Mondi** makes a new world from a `lorebook_v3`
  file and says how many entries came in, how many are disabled and what the import changed or left out, entry by
  entry. **Esporta**, in the editor of a world or of a character's own book, saves the book as such a file. Written,
  not yet run.
  at once. Switching off forgets the messages that were waiting. What you choose also holds for a message that is
  already being written: none arrives after a switch-off or outside the hours. No spontaneous message of a real model
  has been read yet, so how good they are is not known. Written, not yet run.
- Lyrveil can be opened from the phone over HTTPS, which a phone's browser asks for before it gives the microphone
  ([ADR 0093](docs/decisions/0093-https-on-the-home-network.md), P24.1). `scripts\lyrveil.cmd phone` shows what it will
  do, asks once, makes a certificate on this computer, writes only what is missing in `.env`, restarts Lyrveil, and prints
  the address, the fingerprint and the steps on the phone. `-CopyLink` copies the pairing link, `-Renew` makes a new
  certificate, `-Status` tells the state and `-Off` turns it off. The address over HTTP stays, and so do the phones paired
  there. Start warns 30 days before the certificate ends. The new page **Microfono dal telefono** in **Impostazioni** shows the
  state, the address, the fingerprint, the certificate to download and the steps for iPhone and Android; the longer guide,
  with what to check when it does not work, is in [Operations](docs/operations.md#4-turn-on-the-microphone). Written,
  not yet run.
- An optional speech service comes with Lyrveil ([ADR 0092](docs/decisions/0092-voice-messages-with-two-local-speech-models.md),
  P24.2): `setup.cmd` builds its image after the others and `start.cmd` starts it after Lyrveil answers. It runs the two
  speech models on the processor, without the graphics card, with at most 4 processors and 3 GB of memory, and frees a
  model after 5 minutes without use. Lyrveil works without it: after an update without `setup.cmd`, or when it does not
  start, `start.cmd` prints a warning and goes on. `status.cmd` shows it as optional.
  Written, not yet run.
- The two speech models can be downloaded ([ADR 0092](docs/decisions/0092-voice-messages-with-two-local-speech-models.md),
  P24.3): `scripts\lyrveil.cmd models -Speech` shows the licenses of Cohere Transcribe 2 Nano and Supertonic 3, 0.67 GB
  together, and downloads them after a yes. They are optional: without `-Speech` the command downloads what it did
  before, and `-All` now includes them. Lyrveil does not use them yet. Written, not yet run.
- Characters travel as pictures ([ADR 0073](docs/decisions/0073-the-character-picture-replaces-character-cards.md),
  P20.1): a character can be saved as a `.lyrveil.png`, its main avatar with the whole character inside, and opened
  again with **Importa un personaggio**, which takes this picture or a `.lyrveil-character.json` file. The Creator has
  **Esporta come immagine** for the picture and **Esporta come file JSON** for the file; a character without a main
  avatar can only be saved as the file. An imported picture becomes the character's main avatar, so nothing is drawn
  after the import. The Forgia personaggi app now draws the portrait itself and writes such a picture, so its
  characters arrive with their profile picture. **Genera** still draws more avatars. The portrait is drawn with
  Lyrveil's own prompt rules and the same ComfyUI graph as an avatar; only its scene is fixed, where Lyrveil asks its
  text model. Tried in the real app on the demo data with a real portrait of the app (drawn in 43 s), which imported as
  the main avatar, exported with the same pixels and imported again.
- A photo shows what was asked ([ADR 0071](docs/decisions/0071-a-photo-shows-what-was-asked.md)): "una foto delle tue
  mani", "fammi vedere i piedi" or "gli occhi" now draw that detail, "una foto di Giulia" or "fammi vedere tuo fratello"
  draw that person without the character, "un selfie con Giulia" draws the two together, and "la torta" or "il panorama"
  draw no person. The scene says who or what the photo shows, and the prompt follows it; a plain photo of the character
  is unchanged. Every prompt still says `adult`, other people are drawn as adults, and a minor term in their description
  fails the photo. Measured on the scene step with the owner's text model: from 4 of 36 prompts that match the request
  to 36 of 36 on the cases used to write the rules, and 32 of 36 on cases written afterwards. A photo of the character
  with a dog still often adds a person.
- Photos keep the place and clothes of the chat ([ADR 0070](docs/decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)):
  the scene of a photo now reads the message that goes with it and the chat's previous photo, so a second photo stays
  where the first was and in the same clothes, unless the chat says the character moved or changed. Clothes the
  character names are drawn, and when its message refuses the request ("non posso, sono al lavoro") the photo shows
  what the message says. Measured on the scene step with the owner's text model: from 10 of 30 coherent scenes to 30
  of 30 on the cases used to write the rules, and from 10 of 30 to 25 of 30 on cases written afterwards, 40 of 40
  after the one fix they showed.
- Asking to see is asking for a photo ([ADR 0069](docs/decisions/0069-asking-to-see-is-asking-for-a-photo.md)): "fammi
  vedere!", "voglio vederti", "fatti vedere", "fammi vedere come sei vestita", "mostrami le mani" and the like now start
  a picture without naming one, while "voglio vederti stasera", "fatti vedere dal medico" or "fammi vedere se ho
  capito" still get a text reply. Measured on everyday phrases: from 1 of 45 such requests recognized to 45 of 45, and
  24 of 25 on phrases written afterwards, with no false positive.
- Characters write as on the phone ([ADR 0068](docs/decisions/0068-the-character-writes-from-the-phone.md)): the
  reply prompt now says that the two are not in the same place and write from their phones, so a hug, a hand or a walk
  is answered as by message, and a meeting is set for outside the chat. It holds also for an imported card or a
  scenario written as an in-person scene. Gestures between asterisks are the character's own, where it is. Measured on
  the owner's text model with two invented characters: in-person replies to five contact lines from 18 of 20 to 0 of 20.
- The text model loads in about 17 s instead of about 75 s, also after every photo, and the first reply after a load
  takes under a second instead of 14 s ([ADR 0067](docs/decisions/0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md)):
  the CUDA kernels KoboldCpp compiles on its first load are now kept in `cache/cuda-llm` of the data volume, where
  before they were lost with `/tmp` at every stop. A custom `gemma4` text profile on the target tier also keeps two
  SmartCache slots, so a reply after a memory extraction or a photo no longer reads the whole chat again. Measured by
  hand on the reference machine; an installation gets the new mount with `setup.cmd -Rebuild`.
- An imported character without an avatar gets one drawn by itself ([ADR
  0066](docs/decisions/0066-an-avatar-drawn-for-every-import-without-one.md), P18.1): a `.lyrveil-character.json`
  without images, such as the files of the Forgia personaggi app, and a Character Card without its picture queue the
  drawing of an avatar right after the import, from the card's appearance in the house style. The Images tab of the
  Creator and the profile show its queue place and stage as soon as they open, and the avatar becomes the main one when
  it is ready. A drawing started with **Genera un avatar** now survives leaving the screen too. Not yet tried in the
  real app.
- `launch.cmd`, a one-click start: it rebuilds the images from Docker's cache, starts Lyrveil (and Docker Desktop
  when it is not running), opens the app in a window of its own, and runs `stop.cmd` when that window or the console is
  closed, then stops Docker Desktop again if it started it. A hidden guard does the stop when the console is closed
  first. Tried on Windows 11 against a test folder; the flow is covered by `tests/scripts/Launch.Tests.ps1`.
- Characters live in real time by default ([ADR 0061](docs/decisions/0061-real-time-on-by-default.md), P15.1): the
  prompt tells the character the day and the part of the day, now one of seven (`di prima mattina` and `in tarda
  serata` are new), and asks that what it is doing, where it is and how it feels fit this hour and its own habits.
  Photos follow the same moment, so a selfie asked for at night is a night picture unless the chat says otherwise, and
  their captions read the time too. **Impostazioni** has a **Tempo reale** switch (`chat.real_time`, also in `GET` and
  `PATCH /settings`); off, prompts carry no date, part of the day or time since the last message, and the story keeps
  its own time. Not yet tried with a real model.
- Deleting a chat or a character is definitive, with one plain confirmation ([ADR
  0063](docs/decisions/0063-definitive-deletion-and-debug-mode.md), P16.1). A chat's delete dialog has **Elimina anche
  le foto di questa chat dalla galleria**, checked by default; each character card has an X in its top corner, and the
  typed name is no longer asked. The delete removes the messages, memories, summaries, events, notifications and, when
  chosen, the photos and their files at once; freed database pages are zeroed, the search indexes and the WAL are
  cleaned, pictures are no longer cached by the browser, and the backups written before the delete, in the volume and
  in the Windows backup folder, are removed once a newer backup exists. A picture that is a character's avatar or
  gallery image stays. The 30-day restore and `POST /conversations/{id}/undelete` are gone, and a chat that Lyrveil is
  still answering or drawing for asks to wait. Tried in the real app with a test character; the removal of the
  Windows copies by `stop.cmd` is not yet tried.
- **Modalità debug** in a chat's details (ADR 0063, `PATCH /conversations/{id}` `debug_mode`), off by default: while it
  is on, the character goes along with whatever the user says or asks, at once, and the header shows **Debug**. The
  limits that always apply, the content guard and the reply checks stay. Tried with Melody 26B-A4B and Rocinante X
  12B, which needed a short note after the user's message as well (`docs/verification/2026-12-16-p16-1-real-app.md`).

### Changed

- In a group of two, a voice message that you ask of one character by name comes from that one alone (P33.3,
  [ADR 0120](docs/decisions/0120-larger-groups.md)). Before, when both still had to answer you, both recorded one.
  Written, not yet run.
- No character reads an archived world any more (P31.1,
  [ADR 0118](docs/decisions/0118-worlds-and-scenarios-together.md)). Its entries and its links stay, and work again when
  you restore it. Before, **Archivia** only hid the world from the list, so chats linked to a world that is already
  archived stop reading it with this version. Written, not yet run.
- The description of a world follows the same content rules as its name and its entries (P31.7, [ADR
  0118](docs/decisions/0118-worlds-and-scenarios-together.md)), because the text model can now read it. Written, not yet
  run.
- No word that makes a person look younger reaches a picture of an anime character any more, as for the realistic ones
  (P29.1, [ADR 0115](docs/decisions/0115-no-word-for-a-young-look-in-any-picture.md)): `young`, `childlike`, `school
  uniform` and others are left out of the prompt, and the character is drawn dressed all the same. The card keeps them.
  Written, not yet run.
- Documentation matched to what has run: the README, the documentation index, the roadmap and the status lines no longer
  say that no real model has run or that `start.cmd` does not start the orchestrator. The roadmap table lists phases P14
  to P19 and says which phases are written and not yet run, the index lists every verification record, and the API page says why the OpenAPI document holds two routes and
  what publishing the others takes.
- **Seed delle foto**, in the **Aspetto** tab of a character, now does what it says (P28.5): a new seed for each photo,
  always the same one, or a series that starts from your value. Before, the choice was saved and never used. A line
  explains each choice. Avatars, portraits and **Rigenera** always take a new seed. Written, not yet run.
- Illustrious XL v2.0 and v1.0 are no longer offered
  ([ADR 0104](docs/decisions/0104-the-style-of-a-character-and-its-image-model.md), P26.4). Who had chosen one of
  them draws with NoobAI-XL 1.1, the default. The files stay on disk: they can be registered as custom models, and
  [Operations](docs/operations.md#a-model-that-left-the-catalog) says how to delete them. The pictures already made stay.
  Written, not yet run.
- When a memory comes back, the character can also read the words you wrote then, with their day (P25.5): at most two
  short passages, only from messages that it no longer has in front of it, and never from one you edited or deleted.
  **Perché questa risposta** marks those memories **Con le tue parole di allora**
  ([ADR 0098](docs/decisions/0098-the-users-own-words-beside-a-memory.md)). Written, not yet run.
- The character always knows the basic facts you told it (P25.4): work, home, family, animals, health and what you love,
  also when your message does not recall them. They are at most 150 tokens, chosen from the memories that are sure; a
  guess, a contradiction or a story never enters. **Perché questa risposta** marks them **Sempre presente**
  ([ADR 0097](docs/decisions/0097-a-short-profile-of-the-user.md)). Written, not yet run.
- The character keeps in mind the goals you talked about and the last changes of your story (P25.6): the newest three
  goals and the newest two changes reach every reply, after the talks left open. The topic of the last messages now helps
  to choose which memories come to mind, and the chat's details and the Memory Studio show it. All of this was read from
  the messages before, and no reply used it. Written, not yet run.
- A download that loses its connection keeps what arrived
  ([ADR 0107](docs/decisions/0107-download-models-from-the-app.md), P27.3): the next `scripts\lyrveil.cmd models` goes on
  from there instead of starting the file again, and `-List` says how much of a model an unfinished download holds.
  Only one download, check or removal works on the models at a time; a second one says so and stops. Setup creates a
  third container, `lyrveil-downloader`, which stays stopped. An installation from before gets it with the next start,
  which runs setup by itself. Written, not yet run.
- Pictures keep their safeguards in every case
  ([ADR 0103](docs/decisions/0103-nothing-switches-off-an-image-safeguard.md), P26.2). An outfit or an extra tag for
  nudity, or for underwear worn alone, is refused when a character is saved, copied or imported, with the name of the
  field; swimwear stays allowed. A character that already has such a tag keeps working, and its pictures leave the tag
  out. The negative prompt of a character can no longer take away the adult look or the clothes it wears. A request for a
  picture that describes a minor is refused before it is saved. The CFG of an image starts at 2, because at 1 the
  negative prompt does nothing. **Rigenera** applies all of this to older pictures too. Written, not yet run.
- A photo drawn again hours later no longer counts as just sent: the next photo starts from its place and clothes only
  within 6 hours of the message ([ADR 0070](docs/decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)).
  Written, not yet run.
- A screen reader no longer hears an earlier reply again when the last one is deleted, or when a new version of it is
  asked for or stopped. Written, not yet run.
- A text model chosen in **Modelli AI** changes how the prompts are written only once it is loaded (P25.11). Before, the
  replies between the choice and **Applica ora** went to the old model in the format of the new one, and could come out
  with stray markers. Written, not yet run.
- Deleting one of two memories that contradict each other frees the other: it is no longer **Incerto**, unless it is
  locked or another memory still says something different (P21.7). Written, not yet run.
- A character that says "lei" is also noticed when it acts as if it were with the user (`*Le prende la mano*`), check V14
  ([ADR 0084](docs/decisions/0084-the-check-for-replies-in-person-reads-lei.md), P21.11), and its next 3 replies are
  reminded of the distance. Before, the check knew only the "tu" forms. Italian only. Written, not yet run or measured.
- After a photo the character knows what it showed
  ([ADR 0083](docs/decisions/0083-a-reply-knows-the-last-photo.md), P21.10): asked where it is or what it wears, it can
  answer from its last photo in the chat, the place for an hour and the clothes for six, unless the messages say that it
  moved or changed. Before, it knew only the words sent with the photo. Written, not yet run or measured.
- Characters know how they look ([ADR 0082](docs/decisions/0082-the-character-knows-its-looks.md), P21.9): the texts of
  the **Aspetto** tab, face, hair, eyes, body, marks, accessories and usual clothes, now reach the chat too, so "di che
  colore hai i capelli?" gets the answer the photos show. Before, only the images read them and the character made the
  answer up. Written, not yet run or measured.
- A spontaneous message about a long silence is no longer sent when someone wrote in the meantime (P07.8). Quiet hours
  could hold it back until the next morning, and it arrived even if you had written during the night. Written, not yet
  run.
- **Cerca nella chat** searches the whole chat ([ADR 0087](docs/decisions/0087-the-find-bar-searches-the-whole-chat.md),
  P22.1): it counts every message that holds the text, also those that are not loaded, and stepping to one of them loads
  the history back to it. A part of a word, a phrase or an emoji is found as before. The bar says **Cerco…** while it
  works and **Ricerca fallita** when the search failed. Written, not yet run.
- The log of the frontend container no longer holds what is typed in a search: nginx writes each request without its
  query string, and leaves failed requests out of its error log, whose lines quote the whole address. Written, not yet
  run.
  could hold it back until the next morning, and it arrived even if you had written during the night. After weeks
  without an answer a character's own initiatives no longer arrive one after another when you write again, and a
  restored chat does not send what waited before it was archived. Written, not yet run.
- The app's own pages may ask for the microphone and play a recording that is not sent yet: the two security headers that
  refused both now allow them to Lyrveil and to nobody else. It prepares the voice messages of P24, and nothing records
  yet. Written, not yet run.
- Characters stay on the phone in long chats too
  ([ADR 0074](docs/decisions/0074-the-phone-rule-outlasts-the-chat.md), P21.1): the rule that the two write from their
  phones now also outranks the memories, the summary and the messages already written, and a gesture the user writes as
  if it were happening ("\*ti abbraccio\*") is answered by message, like one the user proposes. Written, not yet run
  or measured.
- **Modalità debug** keeps the character on the phone
  ([ADR 0075](docs/decisions/0075-the-debug-mode-keeps-the-phone-rule.md), P21.2): it still says yes to everything, but what the
  user proposes to do together happens by message, where before the mode overrode the rule. Written, not yet run.
- A reply that acts as if the two were together (`*ti prende la mano*`) is recognized and counted, check V14, and the
  next 3 replies are reminded of the distance ([ADR
  0076](docs/decisions/0076-a-recorded-check-for-replies-in-person.md), P21.3). The reply itself is delivered as it is.
  Italian only. Written, not yet run or measured.
- In a long chat the character also gets the summary of the old story
  ([ADR 0077](docs/decisions/0077-the-old-story-in-the-prompt-of-long-chats.md), P21.4), where before only the last two
  or three summaries fitted and the merged ones were never read. Written, not yet run or measured.
- A memory that says "domani" or "sabato" reaches the character with the day it was said
  ([ADR 0078](docs/decisions/0078-a-memory-shows-the-day-it-was-said.md), P21.5), so an old plan no longer reads as a
  plan for tomorrow. Only while real time is on, in Italian. Written, not yet run or measured.
- Better hands and bare feet in photos of a detail
  ([ADR 0072](docs/decisions/0072-hands-seen-by-the-character-and-toes-in-the-feet.md)): "una foto delle tue mani" now
  shows the hands as the character sees them, where before half the photos were a close-up of skin with no hand to see;
  "fammi vedere i piedi" draws the toes in view, and the NoobAI negative names badly drawn feet. Judged blind on 60
  photos: a readable hand in nearly every photo, and the toes countable on almost twice as many feet. About half of the
  hands are still drawn with a wrong finger; fixing those needs a hand detailer, not added.
- Every new image is drawn in one anime style ([ADR 0060](docs/decisions/0060-one-anime-house-style.md), P17.1):
  glossy, polished anime with a soft background, the style the owner chose on 2026-12-16 from renders on the same
  seeds. Before, the look of one character changed from image to image, from semi-realistic to a western comic. The
  prompt always holds `official art, anime coloring, shiny hair, depth of field, blurry background` after the age band
  and `realistic, photorealistic, 3d, semi-realistic, western comics, oil painting, sketch` in the negative, and the
  hair and eye colour weigh 1.1, so the style does not wash them out. A card's **Stile artistico** still sets colours
  and mood, but no longer the medium: `watercolor`, `sketch`, `painterly` and `retro style` are left out of the prompt,
  and a scene can neither add nor negate the style. New character drafts get an anime art style
  (`character_draft.v2`). Images that exist keep their prompt, also when regenerated. Tried on a playground ComfyUI
  with NoobAI-XL 1.1; not yet in the real app.
- Every content rule is in one of two mirrored files of the backend ([ADR
  0062](docs/decisions/0062-content-policy-in-two-mirrored-files.md)): `backend/src/lyrveil/policy/forbidden.py` holds
  what is never allowed (the age floor of 18, the chat limits every character reads, the words the content guard
  refuses and every negative image tag, the safety negative included), and `backend/src/lyrveil/policy/allowed.py`
  what is let through or always added (the fiction frame, the guard's exceptions and every positive image tag,
  `adult` included). Nothing changes in what Lyrveil allows or refuses: every prompt and tag is byte-identical.
- The README and docs screenshots come from the real models (ADR 0058, P14.2): five original adult characters on anime
  archetypes, with avatars from NoobAI-XL 1.1, short English chats answered by Rocinante X 12B and one picture sent in
  a chat, in the English interface. `npm run screenshots:showcase` in `tests/e2e` takes them on the separate data volume
  `lyrveil-data-demo`, and never names a model file outside the catalog.
- The interface is redesigned as Obsidian Bloom 2, from a prototype whose look the owner approved on 2026-12-15 ([ADR
  0057](docs/decisions/0057-obsidian-bloom-2.md), roadmap phase P13, delivered in twelve steps, P13.1 to P13.12): the
  mockup's night palette, Inter for all text, Lucide icons, softer radii, a list beside the conversation on wide
  screens and WhatsApp's structure on phones. Every screen has the new palette, radii, type, motion, icons and layout.
  Among them, **Immagini** (the gallery, renamed, with a five-column grid and a full-screen lightbox whose technical
  data folds under **Dettagli tecnici**), **Scenari** and **Mondi** as card grids (a world shows its number of entries)
  with a **Storie** switch between them on phones, **Modelli AI** (renamed from **Modelli**) with a card for the
  profile in use, its runtime state and context, and a short **Usa** button per profile, and the global buttons,
  fields, chips and cards on **Risorse AI**, **Le tue persone**, the profile, the Creator, the Memory Studio and the
  lore editors. The name link of a character card is now named by the name alone, and the list's search reads the age
  in the catalog's words. The frontend style check has three new rules: every `var(--ob-*)` in a stylesheet must be
  declared in `tokens.scss`; no template, in a `.html` file or inline in a component, may hold a color literal in an
  SVG `fill`, `stroke` or `stop-color` attribute; and no stylesheet may declare or use a retired token name, so the old
  names cannot come back. `tokens.scss` now holds the prototype's tokens with the `--ob-` prefix; the old names were
  aliases of the new values while the screens moved, and they are gone, with the unused `--ob-px`. Text on violet fills
  is white (`--ob-on-primary`, 5.71:1) and their hover is a deeper violet; links and the brand are lavender; the time,
  hints and read ticks inside the user's bubbles use lighter lavender, because the muted gray is 4.25:1 there. Titles
  use Inter 600 and 700 instead of Pixelify Sans, which leaves the dependencies, the bundle and the third-party
  notices; JetBrains Mono stays for code and keys. Hover, dialog and new-message motion eases with `cubic-bezier(0.2,
  0, 0, 1)` instead of `steps()`. The margin around a screen is 32 px, 16 px on phones, instead of 24 and 12. The
  strict frontend build now also catches a warning that the builder prints in terminal colors; before, such a warning
  passed unseen. The icons are Lucide 1.92.0 (ISC, with its Feather part under MIT) from the exactly pinned
  `lucide-static` package instead of the original pixel icons, whose 32 ASCII grids are gone: `tools/build-icons.mjs`
  copies only the 58 icons the app and the later port steps use into the static sprite, with the package's license
  text, and its lint check also fails on a missing icon, a color other than `currentColor` or another installed
  version; no icon JavaScript ships. `ob-icon` takes a `size` in pixels (20 by default) instead of a whole-number
  `scale`. The composer shows `image-plus` and `send-horizontal`, empty states `message-square-more` or `image` (on a
  48 px tile since P13.4), and toasts `circle-alert`, `circle-check` or `bell`. The third-party notices list
  `lucide-static`. The shared primitives follow the prototype: global `ob-` classes in
  `frontend/src/styles/components/` for buttons, icon buttons, chips, the search box, fields, the switch, cards, pills,
  the unread badge, status dots, settings rows, icon tiles, bars, menus and popovers, the phone app bar, the FAB and
  the screen page, which every screen now uses. `ob-avatar` is a circle from 32 to 96 px with the picture or the first
  letter and an optional ring; `ob-tabs` is a segmented track with an icon above each label; `ob-gauge` is a meter with
  its value in words, filled to the exact proportion; `ob-dialog` gains a drawer anchored to the right, at most 430 px
  wide, and returns focus to the control that opened it; `ob-toast`, `ob-empty-state` and `ob-skeleton` have the new
  look. The unused `ob-window`, `ob-menu-item`, `ob-bubble`, `ob-button`, `ob-field` and `ob-activity` are gone. Two
  helpers: popover menus placed next to their control and flipped at the screen edges, and a long press (500 ms, a
  right click or the context-menu key) that opens a row's menu. While a menu is open, the keyboard shortcuts and the
  conversation's Esc stand aside. Hover on a filled button or card is now visible: the hover tint lies over the fill
  instead of replacing it, so a violet button stays violet and lightens, and a card row lightens instead of turning
  almost the color of the page. **Impostazioni** (`/settings`) is no longer a "not available" placeholder but the
  settings hub: a card with the default persona (initial, name, **Predefinita** and how the characters address you) and
  the link to **Le tue persone**; **Lingua dell'interfaccia** "Italiano", read-only; the **Modalità diagnostica**
  switch, which turns the Memory Studio's Diagnostica tab on and off through `PATCH /settings` and goes back with the
  reason if the server refuses; links to **Modelli AI**, with the active text and image models, and to **Risorse AI**,
  with the card's memory in use ("Tutto in locale · scheda video 1,5 di 12 GB"); and **Dati e backup**, which still
  opens its placeholder and says it is not available yet. The settings that have no API yet (time zone, the characters'
  default language, the first-start notice, spontaneous messages, photo detection, contextual images) and an Info
  section are not drawn. The resources data is now shared: closing the Risorse AI screen no longer stops the updates
  that another view still shows, and a new helper says what the GPU state means for the text and image models in words
  (**Pronto**, **Si avvia…**, **In pausa**, **Non risponde**). The shell is new: on phones a bottom bar of five items
  (**Chat**, **Personaggi**, **Storie**, **Immagini**, **Impostazioni**, each at least 44 px, with room for the phone's
  rounded corners), from 640 px a 72 px icon rail whose labels show as tooltips (Escape hides the one on screen, and
  the pointer can move onto it without losing it), and from 1280 px a 190 px sidebar with labels; the wide layouts list
  **Scenari** and **Mondi** apart, and **Storie** opens the scenarios and stays current on the worlds. **Galleria** is
  now **Immagini** in the navigation, and the brand reads "Lyrveil" beside a butterfly mark drawn from the brand
  tokens. **Modelli**, **Risorse AI** and **Le tue persone** left the navigation: **Impostazioni** reaches them and
  stays current on them. **Chat** shows how many replies are unread across the active chats (up to "99+"), updated as
  replies arrive and as chats are read, archived, deleted or restored; its name stays "Chat" and the count is its
  description. A status block "Stato delle risorse" at the foot of the sidebar says **Tutto in locale** (an information
  button explains it), the text and image models' state in words and the card's memory, and opens Risorse AI; the rail
  shows it as two dots with a tooltip. On phones the chat list has an app bar with the brand, the bell and **Altre
  azioni** (**Nuovo personaggio**, **Importa una card**, **Impostazioni**). The notification list opens as a popover
  beside the bell, and there is one bell at every size. The page has an SVG favicon, the theme color of the background
  and `viewport-fit=cover`. The chat list stands beside the open chat from 900 px, with a quiet placeholder (the
  wallpaper and a hint) while no chat is open; nothing opens a chat by itself, and below 900 px the list and the chat
  stay separate screens. The heading reads **Chat** (it was **Conversazioni**, which now names the list itself); rows
  show the 60 px avatar, a pin for pinned chats, the unread badge and the lavender typing hints, and the open chat is
  highlighted. The row menu opens from **Azioni per…**, which appears on hover and focus, from a long press on phones
  or from a right click, and keeps its items; **Elimina** still offers **Ripristina** instead of a confirmation. A
  **+** beside the title starts a chat, and on phones a floating button does. From 900 px the conversation's back link
  gives way to the list beside it. In the rail, the notification list now opens to the right of the rail instead of
  over its icons, and a tooltip shown while the rail scrolls stays beside its icon. The conversation is redrawn: a 72
  px header with the character's photo, the name and a lavender status line only while something happens, **Cerca nella
  chat** (the same find bar as Ctrl+F, restyled), **Dettagli** and **Altre azioni** (**Apri il profilo**, **Memoria**,
  pin, archive and **Elimina la chat**, which returns to the list with its **Ripristina**); on phones a WhatsApp-style
  app bar whose avatar and name open the details. The messages sit over the dimmed wallpaper in bubbles with the time
  inline and a tail on the first bubble of a run; separators say **Oggi** and **Ieri**; the read checks and the message
  tools are icons with the same names; an image carries its time on a chip. On phones and touch screens a long press
  selects one message and the header shows its actions. The composer is a rounded field with **Chiedi una foto** inside
  and a round **Invia**. The context panel gives way to the conversation's details, which stand beside the chat from
  1440 px (it was 1024 px), open as a drawer from **Dettagli** between 640 and 1439 px (Esc, the backdrop or **Chiudi i
  dettagli** close it and the focus returns to **Dettagli**), and on phones are a page of their own whose **Torna alla
  chat**, like the browser's Back, returns to the chat without reloading it. Under the character's picture, name, age
  and job, four tabs: **Profilo** (who the character is, the relationship, mood, topic and goal, the recent events and
  the chat's images), **Memoria** (the newest memories of the chat), **Relazione** (the relationship in words with
  gauges and its latest changes) and **Chat** (scenario, language, the persona and its note **Cosa sa di te**, the
  linked worlds, pin, archive and delete). Their **Vedi tutti** links open the Memory Studio on the Eventi or Rapporto
  tab, and **Vedi tutte** the gallery on the character; the phone page adds **Profilo**, **Memoria**, **Immagini** and
  **Cerca**. The details read again after each reply. **Personaggi** (`/characters`) is no longer a "not available"
  placeholder but the characters list: a grid of cards (three columns on wide screens, two on phones) with the
  character's avatar, or its initial, ringed over a band of the picture's own colors, the name, which opens the
  profile, the age and the job when the card has one, and **Chatta**, which opens the character's newest chat or starts
  one when there is none. **Attivi** and **Archiviati** switch the list, and an archived character has no **Chatta**.
  The search filters by name, age and job, ignoring case and accents, says how many characters match, and Esc clears
  it. **Nuovo personaggio** opens the Creator and **Importa una card** sends the file to the same import as the
  Creator; on phones the import is an icon button in the app bar and **Nuovo personaggio** a floating button. For this,
  `GET /characters` and the other answers that carry a character summary gain `occupation` (the card's job, or null)
  and `avatar_url` (the thumbnail of the primary avatar, the same as a chat row's, or null); nothing new is stored. The
  details' **Relazione** tab now shows a heart instead of the activity line. The **Nuova conversazione** dialog has the
  new look, with the shared fields and buttons, and fills the screen on phones; the shortcut help's key caps and button
  follow. Three unused interface texts are gone. A phone end-to-end spec checks the bottom bar, the chat list's app bar
  and floating button, the way from the list to a chat, its details and back, and the long presses on a row and on a
  message, and the README and docs screenshots are taken again at 1440, 1024, 768 and 390 px.
- Prompts follow the format of the text profile that the runtime loads (ADR 0055). Before, every prompt used the
  `mistral_v3_tekken` format of Rocinante, so a custom Gemma 4 profile got a format it was not trained on. The backend
  now reads the launch file's `MODEL_PROFILE` for each job; Rocinante's prompts do not change.
- Photos are asked for in words (ADR 0054). The composer's **Chiedi una foto** writes **Mi mandi una foto?** into the
  composer instead of opening the image form, which is removed, so the chat shows only ordinary messages. The request
  detector also reads the question forms `mi mandi`, `mi mandresti`, `mi invii`, `mi inviresti`, `mandarmi`, `inviarmi`
  and `scattati`. The scene prompt becomes `image_scene.v2`: Italian places and objects become English tags, and a
  selfie gets the new pose tag `selfie`. Checked in the app with Rocinante X 12B and NoobAI-XL 1.1: "Nerea, per favore
  mandami un tuo selfie" came back as a photo with a caption that followed the chat.
- `noobai-xl-1.1` is the default image profile on both tiers, by the owner's decision of 2026-12-09 ([ADR
  0051](docs/decisions/0051-noobai-default-image-profile.md)). New images use it with the `noobai` preset: quality tags
  `masterpiece, best quality, newest, absurdres, highres`, rating `safe` and the NoobAI negative. Setup downloads it
  instead of `illustrious-xl-v2.0`, 7.11 GB under the Fair AI Public License 1.0-SD, so the default profiles total 14.58
  GB. The two Illustrious profiles stay in the catalog. The worker's built-in image settings now name the same profile,
  checkpoint and preset as the catalog's default, and a unit test keeps them equal. The owner chose without the full
  image grid that rule 4 of the model catalog asks for. The image, catalog and model profile tests pass (248, unit and
  integration) and Ruff passes on the 9 changed Python files; the full `unit`, `integration` and `lint` levels have not
  run.
- The `noobai` negative holds `extra digits, fewer digits`, the Danbooru tags for too many or too few fingers, after
  `mutated hands` ([ADR 0052](docs/decisions/0052-hand-error-tags-in-the-noobai-negative.md)). Extra fingers were the
  defect the owner saw most. On the 18 NoobAI images of the 2026-12-09 comparison, rendered again with the tags and
  reviewed blind by two agents, the hands counted the same with and without them: 23 correct, 1 with an extra finger on
  the same seed, 1 unclear. Too few defects to show a gain. See
  [docs/verification/2026-12-09-image-quality-tags.md](docs/verification/2026-12-09-image-quality-tags.md#hand-error-tags-in-the-noobai-negative).
- Image prompts hold `solo` right after the subject tag (`1girl`, `1boy` or `1other`), on every image profile ([ADR
  0050](docs/decisions/0050-solo-after-the-subject-tag.md)). Every image shows one character, and without the tag
  `noobai-xl-1.1` drew Tessa twice in 2 of the 3 Tessa street images of the 2026-12-09 comparison. With it, both showed
  one Tessa, 3 more NoobAI images got better, and none of the 18 got worse. On the default profile, 14 of 18 images were
  about the same, 1 better, 2 worse and 1 mixed, the drift any prompt change brings to a seed. Background people are
  rarer. The agent judged the images; this is not the owner's blind review. The image prompt tests pass (139, unit and
  integration) and Ruff passes on the two changed Python files; the full `unit`, `integration` and `lint` levels have
  not run. See
  [docs/verification/2026-12-09-image-quality-tags.md](docs/verification/2026-12-09-image-quality-tags.md#solo-after-the-subject-tag).
- The memory extraction prompt is `extraction.v5`. Under `extraction.v3` the default text profile, Rocinante X 12B,
  found 3 of the 43 items of the extraction evaluation (T-QLT-06): it returned nothing for most windows and copied the
  `E1` of the only worked example for the others. The rules now name the relation `new` and tell each kind by its cue
  words and provenance, and the prompt holds three worked examples. One full run of T-QLT-06 on Rocinante X 12B then
  met all four targets: 39 of 43 items found, no inference stored as stated, no card change under another kind, every
  output valid. `rocinante-12b-v1.1` has not run. See
  [docs/verification/2026-12-09-extraction-rocinante.md](docs/verification/2026-12-09-extraction-rocinante.md).
- Automated exit of the worlds and lore phase (P12.EXIT). T-LOR-01 to T-LOR-08 pass with the `unit`, `integration`,
  `e2e` and `lint` levels, so the "not yet run" and "have not run" notes of the P12 entries below no longer apply to
  them. The run found one defect: an empty world name was refused by the server but shown on no field, and the book
  form now shows it next to **Nome**. T-QLT-05 with lore active (P12.6) and AC-24 in a manual run (P12.EXIT-HW) have
  not run. See [docs/verification/2026-11-27-p12-exit.md](docs/verification/2026-11-27-p12-exit.md).
- World links and **Prova le parole chiave** (P12.5b, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). A
  world's page has **Collegamenti**: it lists the characters, scenarios and conversations the world is linked to, and
  **Collega** and **Scollega** change them. The character profile (**Mondi**), the form of an existing scenario and the
  conversation's context panel have **Mondi collegati**, with the same two actions, and a note that says when a change
  applies (a scenario's links reach only the chats that start afterwards). **Prova le parole chiave**, in the editor of
  every book, takes a pasted text and shows each entry as active or not, with the key that matched or the reason it did
  not; it uses no model. The new route `GET /lore/links` lists the worlds linked to one target. The new frontend specs,
  the route test and the browser test T-LOR-07 have not run, and the full test levels have not run.
- **Mondi** and the lore book editor (P12.5a, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). The new
  **Mondi** screen (`/worlds`) lists worlds with a search and the **Attivi** and **Archiviati** tabs, and creates,
  archives, restores and deletes them. A world's page (`/worlds/:id`) edits its name, description, **Messaggi da
  leggere** and **Budget di token**, and its entries: **Titolo**, **Contenuto**, **Parole chiave**, **Parole
  secondarie**, **Parole escluse**, **Sempre attiva**, **Attiva**, **Maiuscole esatte**, **Priorità**, **Ordine** and
  **Nota**, with a search and an **Attiva** switch on each row. Each error appears in Italian next to its field, and an
  entry too long to ever enter a prompt is marked and announced when saved. The character profile has a **Lore** button
  that opens the character's own book at `/characters/:id/lore` with the same editor. Two new routes,
  `POST /lore/books/{id}/archive` and `/unarchive`, serve the archive button. Not built yet in that change: the import and export
  buttons (the links and **Prova le parole chiave** follow in P12.5b, above). The new frontend specs and
  the archive route test have not run, and the full test levels have not run.
- Lorebooks in and out of cards (P12.4, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). Saving a card
  import now turns the card's `character_book` into the character's own lore book, and the import report has a `lore`
  section that lists what will be disabled or left out. `POST /lore/worlds/import` reads a `lorebook_v3` file as a new
  world, and `GET /lore/books/{id}/export` writes a world or an own book as `lorebook_v3`. The card export carries the
  own book as `character_book` when it has entries. `name` becomes the title and `comment` the note, `secondary_keys`
  apply only with `selective`, and `@@activate`, `@@dont_activate`, `@@additional_keys` and `@@exclude_keys` are
  applied. Entries with `use_regex`, and entries with no usable key that are not constant, are imported disabled and
  reported. Everything Lyrveil does not use is kept and written back on export, the other decorators as lines at the
  start of the content. Migration 0023 converts the books of characters imported before. The new tests (T-LOR-05,
  T-LOR-08) and the card export, round-trip, import, save and migration tests passed in targeted runs; the full test
  levels have not run. There are no lore screens yet.
- Lore in diagnostic mode (P12.3, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). Each stored assembly now
  records `lore_refs`: for every entry that was active for the reply, its book, a hash of its content, the key that
  matched, its block, and whether it was kept or cut. `GET /messages/{id}/diagnostics` returns them apart from the
  memories, and the Memory Studio lists them under **Voci di lore** with the entry's title and book. Migration 0022 adds
  the column; assemblies stored earlier show an empty list. Memory extraction never reads lore. The new backend tests
  (T-LOR-06) and the migration tests passed in targeted runs; the frontend spec and the full test levels have not run.
- Replies read lore (P12.2b, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). A reply, a proactive message
  and an image caption read the character's own book, the worlds linked to the character and the worlds linked to
  their own conversation, never another conversation's. Entries that are always active go in a new block **Il tuo
  mondo** of the stable text, after the persona, so the cached prefix stays the same between replies; entries that the
  last messages activate go in **Cose che sai su quello di cui state parlando**, in the context before the reminder.
  Entries are kept by priority, own book first, then by order, within 300 and 500 tokens and each book's budget, and
  `{{char}}` and `{{user}}` are replaced as in cards. When the prompt is too long, activated entries are cut after the
  oldest summaries and before the memories, and constant entries after the persona details. The global instructions
  are now version 2: the card comes first, then a `[sicuro]` memory, then the world, then an `[incerto]` memory. The
  new tests (T-LOR-02, T-LOR-03) and the existing prompt tests, T-MOD-05 included, passed in targeted runs; the full
  test levels have not run. There are no lore screens yet.
- The lore matcher and `POST /lore/books/{id}/match` (P12.2a, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)).
  Sending `{"text", "language"}` to a book answers each entry with the key that matched or the reason it stayed
  inactive, with no model loaded. Keys match by stem sequence in Italian and English, a case-sensitive entry matches its
  exact text at word boundaries, secondary keys must also match, exclude keys deactivate, disabled entries stay off and
  constant entries are always on. There are no screens yet and no prompt reads lore. The unit tests (T-LOR-01) passed;
  the API tests in `test_lore_api.py` have not run.
- Lore routes and links (P12.1b, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). The API now lists,
  creates, edits and deletes worlds and entries, opens a character's own book (`GET /characters/{id}/lore`, created
  empty on first use) and links a world to exactly one character, scenario or conversation. An invalid entry is refused
  with its field and limit, and `DELETE /lore/books/{id}` is refused for an own book. A conversation that starts from a
  scenario copies the scenario's world links, and later changes to the scenario's links leave it unchanged. There are
  no screens yet and no prompt reads lore. The new tests (`test_lore_api.py`) have not run.
- Lore books, entries and links in the database (P12.1a, [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)).
  Migration 0021 adds `lore_books`, `lore_entries` and `lore_links`, with the field limits, one own book per character
  and at most 500 entries in a book. `LoreService` stores worlds, own books and entries: titles, contents and world
  names pass the content guard, keys are stemmed on save, and a key with no stem left, such as `lui`, is refused. An
  entry whose rendered text is over its block's maximum is stored and flagged as never inserted. There are no routes or
  screens yet and no prompt reads lore. The tests (T-LOR-04) have not run.
- Automated exit of the personas phase (P11.EXIT). T-PSN-01 to T-PSN-06 and the stable-prefix test T-MOD-05 with
  block 10 pass with the `unit`, `integration`, `e2e` and `lint` levels, so the "written and not run" notes of the P11
  entries no longer apply. The manual part (AC-23 on the real application, P11.EXIT-HW) has not run. See
  [docs/verification/2026-11-27-p11-exit.md](docs/verification/2026-11-27-p11-exit.md).
- Memory retrieval reads the shared memories of the conversation's own persona only (P11.3, ADR 0048). Test
  `test_shared_memories_are_read_by_persona` (T-PSN-05) passes in the P11 exit run. "Condividi" is not built yet.
- The VRAM tuning procedure ran on the reference machine (P02.7). `vram_preferred_mib` of both Rocinante profiles in
  `config/model-catalog.json` is now 9678, the measured level-A peak of `rocinante-x-12b` (9217 MiB) plus 5 %;
  `vram_required_mib` keeps 6000. The launch values stay as they were (level A, context 12288, batch 512, no mmap,
  `f16`), and `rocinante-x-12b` stays the default after meeting the speed rule at 53.1 tokens per second with a first
  token in 2.22 s
  ([docs/verification/2026-11-25-p02-7-vram-tuning.md](docs/verification/2026-11-25-p02-7-vram-tuning.md)).
- The Gemma 4 text profiles are gone, and `rocinante-x-12b` is the default text model on both tiers (owner decision
  of 2026-11-25, [ADR 0045](docs/decisions/0045-drop-gemma-4-rocinante-x-default.md)). `config/model-catalog.json`
  no longer lists `gemma-4-26b-a4b`, `gemma-4-12b` or `orion-26b-a4b`; it holds `rocinante-x-12b` and
  `rocinante-12b-v1.1`, both at the values GPU.3 measured for `rocinante-x-12b`: context 12288 (was 8192), batch 512,
  no mmap, `f16` KV cache. A fresh setup downloads 14.42 GB on either tier. Replies, drafts, memories and summaries
  are now prompted in the `mistral_v3_tekken` format, and replies use the `nemo` sampler values (temperature 0.8,
  `top_k` 0, `min_p` 0.05, repetition penalty 1.05 over 512 tokens). The `gemma4` sampler preset is removed; the
  `gemma4` prompt format stays for custom profiles, and **Aggiungi file locale** now proposes the Mistral format
  first. The `gpu` level loads both Rocinante profiles and tunes `rocinante-x-12b` only, with no `MOE_CPU_LAYERS`
  trial; its procedure version is 2, so earlier tuning results are not reused. On the reference machine both
  profiles load at 12288 with about 2.2 GiB of VRAM to spare, and the default meets the speed rule at 53.0 tokens per
  second ([docs/verification/2026-11-25-rocinante-default-gpu.md](docs/verification/2026-11-25-rocinante-default-gpu.md)).
- Automated exit of the polish phase (P08.EXIT). The end-to-end specs of P08 and the unit specs written in P08.1 to
  P08.4 now run and pass with the `unit`, `e2e` and `lint` levels (`axe` on the ten screens, the keyboard walkthroughs,
  the layouts at 320, 640, 1024 and 1440 px and at 200 % zoom, the 10,000-message conversation and the 1,000-image
  gallery), so the "written but not run" notes of the entries below no longer apply. Running them found and fixed
  three defects: the screen area (`main`) did not take keyboard focus, so a screen without a control could not be
  scrolled from the keyboard; Tab in a dialog could leave it for the browser's own interface, and now wraps inside it;
  and the strict build refused the conversation stylesheet (7.61 kB against a 6 kB warning budget), so the
  per-component style budget is now 8 kB (warning) and 10 kB (error). The hardware and quality part of the exit
  (T-QLT-01, T-QLT-05, T-GPU-13 and `quality_evidence` on the default profiles) has not run. See
  [docs/verification/2026-11-10-p08-exit.md](docs/verification/2026-11-10-p08-exit.md).
- Documentation matched to the delivered code (P08.6). The README, the documentation index, the roadmap and the status
  line of each design document no longer say that no code exists or that built features are planned. Statements that
  were not true are corrected: `start.cmd` does not start the orchestrator (so no real model reply yet), `setup.cmd`
  does not download models (use `scripts\lyrveil.cmd models`), the committed OpenAPI document holds only the health
  routes, Jinja2 and `PromptTemplateService` are not in the code, and the Memory Studio has no **Conflitti** or
  **Proposte** tab. The check is recorded in
  [docs/verification/2026-11-09-documentation-reconciliation.md](docs/verification/2026-11-09-documentation-reconciliation.md).

### Removed

- Character Cards ([ADR 0073](docs/decisions/0073-the-character-picture-replaces-character-cards.md), P20.1): Lyrveil
  no longer imports or exports the character files of SillyTavern and similar apps (Character Card V1, V2 and V3, as
  JSON or PNG). The card preview, **Struttura con il modello**, **Scarica la card originale** and the card export panel
  are gone. A character made from such a card has to be written again, for example with the Forgia personaggi app from
  its text. Characters imported from a card earlier stay, with their own lore book, but the upgrade deletes the stored
  copy of their original card, so they can be saved only in Lyrveil's own format.

### Fixed

- A chat that you gave no title follows its characters when you change the name of one (P33.4). Before, it kept the old
  name. Written, not yet run.
- The check for minors reads a world and a scenario proposed by the text model with their line breaks too (P31.7). An age
  alone on its line passed, because the lines were joined before the check. The same holds for the direction that you
  write for a new version, for the text of **Ricorda questo** and for the photo that a character offers. Written, not yet
  run.
- When the text model writes a scenario for one character, the card of the character is checked again before the model
  reads it (P31.7). Written, not yet run.
- When a keyword of a lore entry is refused, the reason stays under its field while you correct it. Before, it moved
  above the form at the first change. Written, not yet run.
- The first message of a chat that starts from a scenario holds the names, yours and the character's, where the scenario
  says `{{user}}` and `{{char}}` (P31.2). Before, the chat showed those words. Messages already there stay as they are.
  Written, not yet run.
- Saving the form of a scenario no longer removes the persona it was made for (P31.2). Written, not yet run.
- When you leave or reload the page of a new character, the image that you had chosen for its portrait is lost. The page
  now says so when you come back, and again after the save. Before, the image went without a word. Written, not yet run.
- In a group, a second voice message sent while the reply to the first one still waited could also be answered by a
  character that it did not call. Written, not yet run.
- A voice message that asked for a photo could also get a written reply, when you sent a second one before the first had
  its words. Written, not yet run.
- In a group, a photo that you ask for without a name comes from the same character whether you write or speak: the one
  that is about to answer you, when there is one. Written, not yet run.
- With the log level `DEBUG`, the backend no longer writes the text inside an uploaded picture (EXIF) in its log.
  Written, not yet run.
- A grey picture with 16 bits a pixel is no longer uploaded as an almost white one. Written, not yet run.
- A sound file that cannot be sent as a voice message always says why. When the file was refused at once, the reason
  could close by itself before you read it, because the browser tells of the close of a dialog a moment late. This holds
  for every dialog that opens again right after it closed. Written, and its new unit test has not run on this computer.
- A reply that begins by writing your own message for you is discarded and written again also when the model puts a
  space before your name, and a reply that is tried again after an error comes before the answer to a later message of
  the same chat. Written, not yet run.
- `.env`, which holds the keys of this installation, is now readable by your Windows user only in every folder. Where a
  folder passes no access on, the system could read it too. To renew the access of a file that is there, run
  `icacls .env /reset` and then `icacls .env /inheritance:r /grant:r "%USERNAME%:(F)"`.
- **Diagnostica** in the Memory Studio shows how many tokens your persona and the lore take in a prompt, and names them in
  Italian when they were shortened. Before, those rows were missing and the reductions showed an internal code. Written,
  not yet run.
- A photo with a caption that is drawn again shows the progress of the drawing in its chat, instead of the typing dots of
  a reply, and when it fails the chat says so of the photo, not of a reply. Written, not yet run.
- A restore no longer deletes the backup it is about to read. It stops Lyrveil first, and that stop could remove the
  chosen file from the Windows folder: a copy from before a definitive deletion, or the oldest copy when the folder is
  full. Written, not yet run.
- A character drawn as `1other` and older than 64 is tagged `elderly, wrinkles` instead of `old, wrinkles` ([ADR
  0062](docs/decisions/0062-content-policy-in-two-mirrored-files.md)): with NoobAI-XL, `old` is a date tag that the
  preset's negative also holds, so the age tag cancelled itself. On NoobAI every render is now older, and one of three
  reads as seventy ([evidence](docs/verification/2026-12-16-elderly-age-band.md)); Illustrious was not rendered.
- Phones (P14.4): the keyboard no longer pushes the whole app up. iOS scrolls the visible area down to the focused
  field; the shell now stays fixed over the visible area (`--ob-viewport-top` with `--ob-viewport-height`), so the
  chat's header stays at the top and the composer sits on the keyboard. On a touch screen a sent message, a closed
  edit or a closed find bar takes the caret out of the composer, so the keyboard closes and the reply has the whole
  screen; with a mouse and keyboard the caret stays in the composer as before. A chat stays at its newest message when
  the keyboard opens or closes, on a rotation, and when a photo finishes loading after the chat has opened, which on a
  phone used to leave it halfway up. The page itself no longer bounces or scrolls behind the app, a tap shows no grey
  flash, and every field on a touch screen has text of at least 16 px, so iOS does not zoom into it in landscape either.
- A photo asked in Italian is drawn whatever the character's language. The request detector read a message only with
  the lists of the chat's language, and only Italian has lists, so in a chat with a character set to English every
  request got a text reply ([ADR 0065](docs/decisions/0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md)).
  It now reads a message in every language that has lists, the chat's first.
- A new character starts in the interface language, in the Creator and in the new chat dialog, instead of always in
  Italian. Imported cards and existing characters keep their language.
- A photo asked for in everyday words is drawn. The request detector knew only some imperatives, so "voglio una foto di
  te", "mi manderesti un selfie?", "fatti una foto" or "mi fai una foto?" got a text reply, and with the debug mode on
  the character said yes without sending anything. The Italian lists now hold the plain forms, the forms of "fare" with
  an indefinite article, the wishes ("voglio", "vorrei"), "fotina" and "scatto", and two misspelled forms are
  corrected; "lei mi manda foto" and "mi fai vedere la foto di ieri?" are still not requests. Tried in the real app:
  three such requests in a debug chat each gave a photo.
- The favicon shows again: a comment in `favicon.svg` held two hyphens in a row, which XML forbids, so browsers refused
  the whole file.
- `start.cmd` starts the orchestrator with the backend and the frontend, and waits for the three to be healthy ([ADR
  0056](docs/decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md)). Before, it left the
  orchestrator stopped with a warning that blamed P02, so no reply and no image was generated until someone started it
  by hand. The orchestrator now waits for a healthy backend in `compose.yaml`, so both launch files exist before it
  loads the text model. `status.cmd` reports Lyrveil ready only with the orchestrator healthy, and marks the runtimes as
  started by the orchestrator. The warnings of start, status and setup that blamed P02 or the catalog now give their
  real reason: start has no model file check and does not wait for the text model, status does not read the GPU,
  queue and model state yet, and setup does not download or verify models.
- On a new installation the image runtime finds its launch file. The backend writes `runtime/image-launch.env` at
  startup when it is missing or unreadable, with the default `RESERVE_VRAM_GB=1.5`, also when the model catalog does
  not load. Before, only the `gpu` test level wrote it, into its own volume, so the image runtime exited at once and
  every image job failed with `IMAGE_LOAD_FAILED`. A readable file is kept as it is, and an image profile change does
  not rewrite it, because the file names no checkpoint. A backup now also holds this file. The `lint`, `unit` and
  `integration` levels and the `docker` level's lifecycle and data tests passed, and the real image runtime's
  entrypoint accepted the file; `start.cmd` has not run on a real installation yet. The checks are recorded in
  [docs/verification/2026-12-15-start-orchestrator-and-image-launch.md](docs/verification/2026-12-15-start-orchestrator-and-image-launch.md).
- The page no longer grows past the window and scrolls away under a long chat. The hidden texts for screen readers
  inside each message are placed absolutely, and without a positioned `main` they were placed against the page, which
  grew to twice the window's height, so a black band showed under the app. `main` is now their containing block.
- Gallery thumbnails are squares again. The `height` attribute, which holds the original's height (1824 px for a
  portrait), overrode `aspect-ratio: 1`, so each thumbnail was as tall as the original and the grid showed two huge
  crops.
- A chat message with an image is now as wide as the image. Before, a long caption widened the bubble to 640 px, and a
  portrait image, shown at most 360 by 480 px, sat in its left half with empty space beside it. The caption and the time
  now wrap at the image's width.
- The `gpu` and `quality` test levels now work in a console that uses code page 65001 (UTF-8). There, Windows
  PowerShell 5.1 started the JSON it pipes to a probe or to KoboldCpp with a UTF-8 byte order mark, and `json.loads`
  rejected it: `scripts\lyrveil.cmd test quality ImageGrid short noobai-xl-1.1` stopped with "Unexpected UTF-8 BOM"
  before it rendered anything. `Invoke-GpuNative` and `Invoke-GpuTextStream` now set the console input encoding to
  UTF-8 without a byte order mark while they pipe, and restore it afterwards. Found on the reference machine on
  2026-12-09. From the same console, the same run then passed with 6 of 6 cells rendered, and PSScriptAnalyzer
  reports nothing on the module. `Invoke-GpuTextStream`, which only the streaming tests of `TextProfiles` use, has not
  run since the change, and neither have the `unit` and `lint` levels.
- `setup.cmd` now creates the folders `llm`, `image` and `image/checkpoints` of the models volume as UID 10001 before it
  creates the runtime containers, and gives an existing one owned by someone else, such as root, back to UID 10001.
  `compose.yaml` mounts `image/checkpoints` as a volume subpath, and Docker created that folder as root when it was
  missing, so on a new or emptied models volume `scripts\lyrveil.cmd models` stopped with "Permission denied" on the
  image checkpoint. Found and checked on the reference machine on 2026-12-09, on the real volume and on a scratch one;
  the `lint` and `docker` levels have not run on the change.
- The Models step of `setup.cmd` no longer says the model catalog is not in the image yet (P02.1a). It now points to
  `scripts\lyrveil.cmd models` to accept the licenses and download the models, and to `scripts\lyrveil.cmd models -List`
  to see the catalog. `tests/docker/Setup.Tests.ps1` checks the new message (written, not run by me).
- Images after the first one no longer fail. The orchestrator starts the same `lyrveil-image` container for every
  image job, and from its second start the container could not write its tmpfs `/tmp/comfy`: ComfyUI exited at once,
  and after three tries the job ended with `IMAGE_LOAD_FAILED` and the GPU went back to text. The image runtime's
  image now holds the mount point `/tmp/comfy` with the mode of `/tmp` (1777), so every start gets a writable tmpfs.
  T-GPU-07 found it on the reference machine, where the switches then passed; `tests/docker/ImageRuntime.Tests.ps1`
  now starts one container twice (written, not run yet). See
  [docs/verification/2026-11-25-gpu-mode-switches.md](docs/verification/2026-11-25-gpu-mode-switches.md).

### Added

- A step-by-step guide to using Lyrveil from a phone: [Use from a phone](docs/operations.md#use-from-a-phone) turns
  on access from the home network (host name, key and firewall commands), adds the app to the Home Screen on an iPhone
  or Android, and pairs it. The README links it, and no longer says there is no LAN access.
- Lyrveil installs as a standalone app from a phone's browser (P14.4): a web app manifest (`manifest.webmanifest`,
  `display: standalone`), PNG icons drawn from the favicon's butterfly (`tools/build-app-icons.mjs`, committed as
  `src/assets/app-icons/`), and the Apple web app tags. Added to an iPhone's Home Screen, from Safari or Chrome, it opens
  full screen under the status bar, with no browser bar or back arrow when moving between screens. An icon added
  before this change keeps the browser's controls: remove it and add it again, then pair it once on **Abbina questo
  dispositivo**. nginx serves the manifest as `application/manifest+json`.
- Pairing from inside the app on the home network ([ADR 0053](docs/decisions/0053-lan-access-with-a-pairing-key.md),
  amended 2026-12-16, P14.3). Lyrveil added to an iPhone's Home Screen keeps its own cookies, apart from Safari's, so a
  paired Safari left the icon refused with **Richiesta rifiutata: l'indirizzo di origine non è consentito.** An
  unpaired device on the home network now sees **Abbina questo dispositivo**, with one field for the pairing link or
  the 64-character key alone; the right one pairs that browser or app and opens the chats, a wrong one is refused
  under the field. `localhost` never shows the screen.
- The interface in English as well as Italian ([ADR 0059](docs/decisions/0059-italian-and-english-interface.md), P14.1).
  **Impostazioni**, **Lingua dell'interfaccia** is now a menu with **Italiano** and **English**; the choice belongs to
  the browser, and a change reloads the app in the new language. Italian stays the default. Dates, numbers and plurals
  follow the language, the English text loads only when chosen, and `npm run lint` checks that both catalogs have the
  same keys and placeholders. Characters still reply in the language of the chat; error details written by the server
  stay Italian.

- Opt-in access from a phone or tablet on the home network (ADR 0053). With `LYRVEIL_LAN_ADDRESS` and `LYRVEIL_LAN_KEY`
  set in `.env` and the port published on `0.0.0.0`, a device opens the pairing link `http://<LAN
  address>:4200/api/v1/lan/pair/<key>` once and gets a one-year `HttpOnly` cookie; without it every request to the LAN
  address gets `403 FORBIDDEN_ORIGIN`. The link is kept out of the logs, and `localhost` works as before. Message ids no
  longer need `crypto.randomUUID`, which plain HTTP on a LAN address lacks. `LYRVEIL_LAN_ADDRESS` also takes a host
  name such as `home-pc.local`, so the URL stays the same when the router hands out a new address. Checked from the
  computer through its LAN address; a phone reached a test page on port 4200 through the address, not yet the app
  itself.
- **Le tue persone** (`/settings/personas`, P11.4, [ADR 0048](docs/decisions/0048-user-personas.md)): create, edit,
  archive, restore, delete and set the default persona, with a warning that every character who talks with a persona
  knows what is written in it. A new chat asks **Persona** (archived ones hidden, the scenario's or the default
  preselected) and **Cosa sa di te all'inizio**, and the conversation's context panel shows the persona and edits the
  note. The persona of an existing chat cannot be changed. The link is in the main navigation, because **Impostazioni**
  is not built yet. The unit spec `personas-store.spec.ts` and the end-to-end spec `personas.spec.mjs` (T-PSN-06) pass
  in the P11 exit run.
- Characters now know who they are talking to (P11.2, [ADR 0048](docs/decisions/0048-user-personas.md)). Every prompt
  of a conversation names its own persona: the instructions, the style lines and examples, the relationship lines, the
  closing reminder, the `{{user}}` placeholder of cards and scenarios, the image caption, the stop sequence that ends a
  reply at the user's turn, the extraction, summary and proactive prompts, and the gender check V12. A new block in the
  stable part of the prompt, after the style lines, tells the character the persona's age, appearance and description
  and the conversation's note, in up to 300 tokens: when it is longer, or the context runs short, the appearance goes
  first and then the description, while the name, gender, age and note stay. An edit of the persona or the note
  applies from the next reply. The diagnostic record counts the block as `persona`; the Memory Studio does not show
  that count yet. The tests pass in the P11 exit run.
- Persona routes and the persona of a conversation (P11.1b, [ADR 0048](docs/decisions/0048-user-personas.md)).
  `GET` and `POST /personas`, `GET`, `PUT` and `DELETE /personas/{id}`, `POST /personas/{id}/default`, `/archive` and
  `/unarchive` manage the user's personas. Every text passes the content guard, the age is empty or 18 to 120, exactly
  one persona is the default and is never archived or deleted, a persona that a conversation uses can only be archived,
  and an unused one can be deleted. `POST /conversations` takes `persona_id` and `persona_note` (up to 600
  characters): without a `persona_id` the chat takes the scenario's persona, else the default one, and an archived
  persona is refused for new chats while its chats keep working. `PATCH /conversations/{id}` edits the note and
  refuses `persona_id`, which never changes. Scenarios take an optional `persona_id`. Prompts still read the default
  name and gender at that step. The tests pass in the P11 exit run.
- User personas in the database (P11.1a, [ADR 0048](docs/decisions/0048-user-personas.md)). Migration 0020 adds
  `user_personas` and creates the default persona from the settings `user.display_name` and
  `user.grammatical_gender`, or from `Utente` and `non_indicato` when they were never set. Every existing conversation
  and shared memory gets that persona, and the two keys are removed. New conversations take the default persona. The
  database refuses an age outside 18 to 120, a name over 40 characters, a second default persona, an archived default,
  a change of a conversation's persona and the deletion of a persona that a conversation uses. Prompts still read the
  user's name from the defaults at that step. The tests pass in the P11 exit run.
- The Creator imports and exports Character Cards (P10.6,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). **Importa una card** takes a JSON or PNG card
  and opens `/characters/import/:importId`: a preview with the card's facts, the import report, the fields marked
  **dalla card** or **proposto**, and a token figure that is labelled as an estimate (the runtime's own count is not
  available to the browser). The age stays empty and required unless the card stated an adult one. **Usa i testi
  modificati** switches an edited Lyrveil card to the direct reading, **Struttura con il modello** has the model
  structure the card, **Crea gli scenari dai saluti** is on by default, and **Salva personaggio** creates the
  character from the import. **Esporta** gives the card as V3 JSON, V2 JSON or PNG with the scenarios to include, the
  native format, and **Scarica la card originale** for an imported character. A native file is imported from the same
  action. A refused file shows its Italian reason with the card path. The E2E spec (T-CRD-09) and the unit specs are
  written and not yet run. The characters list and the profile do not have these actions yet.
- Import of an embedded Lyrveil card, in the backend only (P10.5b,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). A card with `extensions.lyrveil` now answers
  `embedded_lyrveil` with the native card, validated like any native import, `text_matches`, and `changed_fields`
  when the description, personality or examples were edited elsewhere. The direct draft stays in the answer, which
  the screen will offer as **Usa i testi modificati**. A card whose hash matches but whose embedded card breaks a card
  rule or the content guard is refused as a whole. No screen shows it yet.
- Card export, in the backend only (P10.5a,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). `GET /characters/{id}/card?format=&scenario_ids=`
  writes a character as Character Card V3 JSON (the default), V2 JSON or a PNG of its primary avatar with a `ccv3` and a
  `chara` chunk. The free text is rendered from the current card, `extensions.lyrveil` holds the complete native card
  and the hash of the rendered text, and the scenarios picked give `scenario`, `first_mes` and the alternate greetings.
  An imported character keeps its source's unknown `extensions` keys, tags, creator, creator notes, source, version and
  creation date. A character without an avatar answers `409 CONFLICT` for `png` and still exports JSON. No screen calls
  it yet, and the import side of the round trip (P10.5b) is not built.
- Saving an imported card, in the backend only (P10.4,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). `POST /characters` takes `import_id` and
  `create_scenarios` (default `true`) beside the reviewed card. One transaction writes the character at version 1 with
  the actor `import`, its `character_sources` row, the avatar and the scenarios, and sets the import `saved`. Every
  card rule applies, so a missing or under-18 age is `422 VALIDATION_ERROR` and nothing is written. The avatar is the
  staged image of a PNG card, with no chunk, or the V3 `icon` asset `main` of a JSON card when it is a data URI that
  decodes. `first_mes` and each alternate greeting become scenarios, `group_only_greetings` never does. A saved or
  expired import answers `409 CONFLICT`, so an import is saved once. No screen sends it yet.
- The structured conversion of an imported card, in the backend only (P10.3,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). `POST /characters/imports/{id}/conversion`
  queues the new `card_conversion` job (migration 0019), which has the text model rewrite the card as a draft in
  Italian, keeping proper names, with the grammar, validation and single repair of assisted creation. The card text
  reaches the prompt only as delimited data. `GET /characters/imports/{id}` shows the job's state and result under
  `conversion`. The age that the model writes is never used: the draft keeps the age of the direct mapping. A card that
  leaves too little room in the context fails the job with `CARD_TOO_LONG` before any generation. No screen starts
  it yet.
- The direct mapping of an imported card, in the backend only (P10.2b,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). The import answer now carries `direct_draft`,
  a draft with the fields it took from the card (marked **dalla card**) and the scenarios offered from the greetings,
  and `report`. Traits come from the paragraphs of `personality` and examples from the `<START>` blocks of
  `mes_example`. Texts over the card's limits are left out and reported. The age stays empty unless the card states
  an adult age as `27 years old`, `27 anni` or `age: 27`. On import, `<BOT>`, `<USER>` and `<char>` become
  `{{char}}` and `{{user}}`. Comment and hidden-key macros, `roll` and unknown macros are removed, `random` and `pick`
  keep their first option, and `reverse` is evaluated. The report lists each one. Reply, proactive and caption
  prompts now render `{{char}}` and `{{user}}` in the card and the scenario with the character's first name and the
  user's display name. `system_prompt`, `post_history_instructions` and `creator_notes` never reach a prompt.
- Card imports, in the backend only (P10.2a, [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)).
  `POST /characters/imports` reads a V1, V2 or V3 card and stores it in the new `card_imports` table (migration 0018)
  unchanged, with the file's SHA-256, its format and the time. `GET /characters/imports/{id}` answers the import with a
  preview, `GET .../imports/{id}/source` returns the stored card, and `DELETE .../imports/{id}` discards it with its
  staged avatar. The avatar of a PNG card goes through the upload path, so the staged image holds no chunk. A refusal
  (a parser error or `422 CONTENT_POLICY_BLOCKED` with the source path) stores no row and no file. An import that is
  not saved expires after 7 days, at startup and after each daily backup. Remote `uri` values are never fetched, and no
  character is written yet. `character_sources` (migration 0018) and `GET /characters/{id}/source` exist, but nothing
  writes that table before the save step (P10.4).
- The Character Card parser, in the backend only and not yet reachable from the API (P10.1,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md)). `lyrveil.domain.tavern_card` reads V1, V2 and V3
  cards from JSON, and from the `ccv3` or `chara` `tEXt` chunk of a PNG or APNG (`ccv3` wins). It detects the format
  from the content and uses its own chunk reader, which checks each chunk's length and CRC, so no Pillow limit changes.
  A file over 64 MB, a CHARX archive, a broken chunk, bad base64 or JSON, nesting over 64 levels, and a missing or
  unknown `spec` each get their own refusal reason. Every string of the card except base64 data URIs passes the
  content guard, which reports the source path, such as `data.character_book.entries[3].content`. The synthetic
  fixtures are in `backend/tests/fixtures/tavern_cards`, and the tests are in `tests/unit/test_tavern_card.py`.
- Design of version 1.1, planned and not built: Character Card V1, V2 and V3 import and export as JSON and PNG, with
  the Lyrveil card embedded so that a round trip loses nothing (P10,
  [ADR 0047](docs/decisions/0047-character-card-import-and-export.md), which replaces the Character Card part of
  ADR 0021); several user personas, one per conversation (P11, [ADR 0048](docs/decisions/0048-user-personas.md));
  and worlds with lore entries that enter a reply by keyword (P12,
  [ADR 0049](docs/decisions/0049-worlds-and-lore-entries.md)). The requirements R-CRD, R-PSN and R-LOR, the acceptance
  criteria AC-21 to AC-24, the roadmap phases P10 to P12 and the tests T-CRD, T-PSN and T-LOR are documented, and none
  of them is written yet.
- T-QLT-02 and T-QLT-07, the image default grid and the image identity protocol with its measured levers, as a
  generation and an import (QLT.3). `scripts\lyrveil.cmd test quality ImageGrid` renders, for each catalog image
  profile, the grid (3 characters, 2 scenes, 3 seeds, with CLIP skip 1, CFG 4.5 and 7 and second-pass denoise 0.35 and
  0.55 changed one at a time) and, on the default image profile, the tall, wide and landscape sizes, the protocol's 5
  characters in 4 scenes and 3 seeds with and without weight 1.1 on the hair and eye color, and PAG at scale 1.5 and 3.
  It writes `test-results/quality/image-<mode>-<time>/`: `sheet.md`, a blind review sheet of images under opaque ids (a
  defect yes or no, five attribute checks, which of two images is better, whether the style changed), `images/`, and
  `key.json`, which says what each image is. `scripts\lyrveil.cmd test quality-rating <sheet.md>` imports the filled
  sheet and computes the default image profile rule, the parameter decisions, the tall and wide sizes, the attribute
  accuracy, the identity weight and the PAG scale (`met`, `missed` or `incomplete`, never a guessed answer). The text
  profile gap of T-QLT-07 is not measured, since the scenes are fixed. Only the short mode of the generation has run,
  on `illustrious-xl-v2.0`, and the unit tests have not run yet; no owner has reviewed a sheet, so T-QLT-02 and
  T-QLT-07 have no verdict (see [docs/verification/2026-11-26-image-quality.md](docs/verification/2026-11-26-image-quality.md)).
- T-QLT-01, the Italian quality protocol, as a generation and an import (QLT.2). The conversations of T-QLT-05 are its
  scripts, so `scripts\lyrveil.cmd test quality` (or `test quality Consistency`) now also writes
  `test-results/quality/italian-<mode>-<time>/`: `metrics.json` with the automatic metrics M1 to M4 for each profile,
  `sheet.md`, a blind rating sheet that mixes 30 replies to rate for naturalness (M5) and 20 whose author the owner names
  (M6) per profile under opaque ids, and `key.json`, which says which profile wrote each id.
  `scripts\lyrveil.cmd test quality-rating <sheet.md>` imports the filled sheet, applies the targets per profile
  (`met`, `missed` or `incomplete`, never a guessed rating), writes `verdict.json` and exits 0 only when every profile is
  met. The import and the verdict are covered by unit tests on synthetic ratings, which have not run yet. Only the short
  mode of the generation has run, on `rocinante-x-12b`; no owner has rated a sheet, so T-QLT-01 has no verdict (see
  [docs/testing.md](docs/testing.md#t-qlt-01-generation-blind-sheet-and-import)).
- The `quality` level (QLT.1). `scripts\lyrveil.cmd test quality` no longer exits with "no tests yet". It runs T-QLT-05
  (`tests/quality/Consistency.Tests.ps1`) and T-QLT-06 (`tests/quality/Extraction.Tests.ps1`) on every catalog text
  profile, or on the profiles named, as in `test quality rocinante-x-12b`, with the gpu level's preparation, skip and
  cleanup. A file name runs that file alone, and `short` runs a smoke mode of about ten minutes.
  - T-QLT-05 drives one scripted 120-message conversation per demo character through the backend, then the C6
    profile change. It scores C1 to C6 against their targets and fails on a missed hard target.
  - The same file measures SmartCache 0 and 2 on the protocol's own chat prompts and decides it by the rule of
    ADR 0031. It records SWA padding as not applicable, since no catalog profile uses sliding-window attention.
  - T-QLT-06 evaluates the memory extraction job's own prompt, grammar and validation on 40 synthetic windows.
  - Every score goes to `test-results/quality/`.
  - Only the short mode has run, on `rocinante-x-12b`. T-QLT-05 passed once, and missed C1 at 11 of 12 probes on a
    second run. T-QLT-06 found 0 of 5 expected items, with every output valid. The full protocols have not run, and the new Pester unit tests have not run yet (see
    [docs/verification/2026-11-26-quality-level.md](docs/verification/2026-11-26-quality-level.md)).
- T-GPU-13, the two-hour session, as an opt-in test of the `gpu` level (GPU.8), in `tests/gpu/Session.Tests.ps1`.
  `scripts\lyrveil.cmd test gpu Session` drives 3 conversations and 20 images over 7200 s by itself, and
  `scripts\lyrveil.cmd test gpu Session short` runs the same driver for 150 s with 2 images; a plain `test gpu` leaves
  the test out. It records VRAM, host RAM, container memory, errors and latency, writes every sample, event and its
  verdict to `test-results/gpu/session-<mode>-<time>.json`, and judges errors, completion, free RAM and a rising VRAM
  floor. The short mode passed once on the reference machine (7 events, 0 errors); the unit cases on a virtual clock are
  written and have not run yet; the two-hour run has not been made (see
  [docs/testing.md](docs/testing.md#the-gpu-level)).
- T-GPU-11 and T-GPU-12 in the `gpu` level (GPU.7), in `tests/gpu/Resilience.Tests.ps1`
  (`scripts\lyrveil.cmd test gpu Resilience`). T-GPU-12 checks that the backend, the orchestrator and both runtimes
  join only internal networks and publish no port. In each container a probe finds no default route, no connection
  to `1.1.1.1:443` and no public name. The stack then answers a text, renders an image and answers again on the real
  GPU. T-GPU-11 runs the code of `stop.cmd` on the test project. The GPU is drained with its release verified, every
  container exits with status 143, the Docker VM's process table keeps none of their processes, and NVML returns to
  the desktop's baseline. Both passed on the reference machine. The frontend, the browser and a start with the
  host's network disconnected still need one manual check. T-GPU-10 (a real out-of-memory at load) is written in the
  same file but cannot pass on Windows yet: the NVIDIA driver falls back to shared system memory, so no allocation
  fails. Until the owner decides (GPU.7b), its cases are reported as skipped with that reason and never as passed. See
  [docs/verification/2026-11-26-gpu-resilience.md](docs/verification/2026-11-26-gpu-resilience.md).
- T-GPU-07 to T-GPU-09 in the `gpu` level (GPU.6). `tests/gpu/ModeSwitch.Tests.ps1` lets the real orchestrator move
  the GPU between the real runtimes, through a test-only orchestrator image whose container gate acts only on the test
  project's runtimes ([ADR 0046](docs/decisions/0046-test-only-orchestrator-for-the-gpu-level.md)), and adds the real
  backend for T-GPU-08. T-GPU-09 starts its own container that holds VRAM: the orchestrator holds the text and the
  image load in `IDLE` with `GPU_INSUFFICIENT_VRAM`, touches nothing, and loads the text model once the test removes
  that container. T-GPU-07 runs round trips through the control API, each with a render and a reply, while NVML and
  the container states are sampled. No sample showed both runtimes, and every model phase ended in a full release.
  T-GPU-08 sends a text while a real image renders, and the backend answers it after the switch back. On the
  reference machine all three passed, with ten round trips in two runs of five (`scripts\lyrveil.cmd test gpu
  ModeSwitch t-gpu-07 rounds-5`, since ten take about 11 minutes): a full switch took 41.7 to 43.7 s against the
  150 s target, 30 to 32 s of it the text model's load. The `gpu` level now also refuses to run while an
  installation's orchestrator runs, and checks the orchestrator and the backend of its configuration. See
  [docs/verification/2026-11-25-gpu-mode-switches.md](docs/verification/2026-11-25-gpu-mode-switches.md).
- T-GPU-06 and the real-GPU part of T-IMG-14 in the `gpu` level (GPU.5). `tests/gpu/ImageProfiles.Tests.ps1` starts
  ComfyUI for each catalog image profile. It renders three **Rapida** and three **Alta** square images with the graphs
  that the backend's `render` stage builds, and measures the checkpoint load, the render time and the peak VRAM of
  each preset. `backend/tests/gpu_probe/image_presets.py` gives the graphs and computes the preset rule of ADR 0026
  from the times, with unit tests. `scripts\lyrveil.cmd test gpu ImageProfiles <profile id>...` runs it for some
  profiles only. On the reference machine every render succeeded at its final size. **Rapida** took 9.0 s and
  **Alta** 21.1 s for each profile, the checkpoint load 7.0 to 10.7 s, and the **Alta** peak was 11631 of
  12282 MiB. **Alta** stays the default quality preset. See
  [docs/verification/2026-11-25-gpu-image-profiles.md](docs/verification/2026-11-25-gpu-image-profiles.md).
- T-GPU-05 in the `gpu` level (GPU.4). `tests/gpu/StructuredOutput.Tests.ps1` loads the default text profile,
  `rocinante-x-12b`, at launch level A on the real GPU. It generates three character drafts with the `character_draft`
  job's prompt, GBNF grammar and request values, and judges each output with the job's own validation. The prompt,
  grammar and checks come from the backend's test stage through `backend/tests/gpu_probe/structured_task.py`, so the
  test copies none of them. A refused draft would get the job's one repair. The draft is then generated once without
  the grammar, to measure the grammar's speed cost. `scripts\lyrveil.cmd test gpu <file name>`, such as
  `test gpu StructuredOutput`, now runs only that test file of `tests/gpu`. On the reference machine every draft was
  valid JSON with the schema's keys, and the job accepted each at the first attempt, in 10.3 to 11.3 s. The grammar
  cost 3.3 % of the generation speed (49.4 against 51.1 tokens per second). Without the grammar the model added a
  sentence after the JSON, so the output did not parse. The draft check that the job runs is now a function of its
  own, `check_draft`, with no change in behavior. See
  [docs/verification/2026-11-25-gpu-structured-output.md](docs/verification/2026-11-25-gpu-structured-output.md).
- T-GPU-14 and the measuring and tuning procedure in the `gpu` level (GPU.3). `tests/gpu/Tuning.Tests.ps1` runs
  steps 1 to 9 on the real GPU for `gemma-4-12b`, `gemma-4-26b-a4b` and `rocinante-x-12b`: the margin rule, the
  context step, batch 256 to 2048, the speed rule comparing AutoFit with `MOE_CPU_LAYERS` 8, 12 and 16, `USE_MMAP` 0
  and 1 after an image job, and `KV_QUANT` `f16` and `q8_0`. `scripts/lib/GpuTuning.psm1` computes every decision
  from the measurements and is unit-tested. `scripts\lyrveil.cmd test gpu <profile>/<trial> ...` runs only the
  selected trials and reuses earlier results for the rest, so the hour-long procedure can run in parts. Every run
  writes its commands and numbers to `test-results/gpu/tuning-<time>.json`. On the reference machine the speed rule
  holds for the 26B default with AutoFit (42.6 tokens per second, first token in 9.04 s), so it stays the default. The
  computed values (context 24576 for the Gemma 4 profiles and 12288 for `rocinante-x-12b`, batch 2048 and
  `USE_MMAP=1` for the 26B profile) are not applied to the catalog yet. See
  [docs/verification/2026-11-25-gpu-tuning.md](docs/verification/2026-11-25-gpu-tuning.md).
- T-GPU-02 to T-GPU-04 in the `gpu` level (GPU.2). `tests/gpu/TextProfiles.Tests.ps1` loads `gemma-4-12b`,
  `gemma-4-26b-a4b`, `rocinante-x-12b` and `rocinante-12b-v1.1` one at a time at launch level A on the real GPU,
  measures VRAM, the VRAM peak and the container's RAM and applies the margin rule, tokenizes one chat prompt per
  template family, streams a reply and aborts a long generation. The tokenizations are committed as fixtures in
  `backend/tests/fixtures/tokenization/`, and a backend unit test ties them to the prompt formatter. Every run writes
  its numbers to `test-results/gpu/`. All 33 cases passed on the reference machine; the 26B profile kept 885 MiB of
  VRAM free at its peak, so it stays at level A. See
  [docs/verification/2026-11-25-gpu-text-profiles.md](docs/verification/2026-11-25-gpu-text-profiles.md).
- The `gpu` test level and T-GPU-01 (GPU.1). `scripts\lyrveil.cmd test gpu` builds the real text and image runtimes of
  `compose.yaml` with `:gpu-test` tags, starts them one after the other with the GPU in the project
  `lyrveil-gpu-test`, with its own data volume and the models volume read-only, samples VRAM with `nvidia-smi` and
  checks their HTTP APIs, then removes the project and its volume, also on failure. It refuses to start while an
  installation's runtime runs. Without a GPU it prints a skip message and exits 1, so a skip never reads as a pass.
  T-GPU-01 passed for `lyrveil-llm` and `lyrveil-image` on the reference machine. See
  [docs/verification/2026-11-25-gpu-level.md](docs/verification/2026-11-25-gpu-level.md).
- Demo screenshot script (P08.5). `npm run screenshots` in `tests/e2e` regenerates the README screenshots from the demo
  characters and synthetic data, and refuses to save a screen that shows a home path, an e-mail address or a token.
  See [Demo screenshots](docs/screenshots.md).
- README screenshots and status (P09.4). Five generated screenshots (conversations, character profile, scenarios,
  models, gallery) are committed under `docs/images/screenshots/` and shown in the README, which states the current
  status: software delivered, hardware acceptance (P09.5) pending, not released as 1.0.
- Long histories and large galleries (P08.4). A conversation of thousands of messages now keeps only the messages near
  the screen in the page (from 200 rows on), so it opens, scrolls and loads older pages without slowing down; a shorter
  chat is unchanged. Formatting the dates of a long chat is cached, so a streaming reply no longer reformats them. The
  gallery already loaded thumbnails lazily and in pages, and is now checked with 1,000 images. A backend test reports
  that the stable prompt prefix stays byte-identical over a scripted conversation of twelve replies for each template
  family (it passes). The end-to-end spec `tests/e2e/specs/performance.spec.mjs` (10,000 messages and 1,000 images, with
  recorded timings) and the unit spec `virtual-window.spec.ts` are written but have not been run yet
  ([ADR 0043](docs/decisions/0043-windowed-message-list-without-cdk-virtual-scroll.md)).
- Keyboard, focus and live regions (P08.3). `Ctrl+K` searches the conversations, `Ctrl+N` starts a new one,
  `Alt+↑` and `Alt+↓` move to the previous or next conversation, `Ctrl+F` inside a chat finds text in the loaded
  messages, `↑` in an empty composer edits your last message, `Esc` leaves the find bar, the editor and a confirmation,
  and `←` and `→` move between images in the gallery lightbox. `?` shows the list. A skip link starts the Tab order, a
  change of screen moves focus to its heading, and a finished reply is announced once to screen readers while its
  streaming text is not read piece by piece. The conversation list stays a list of links rather than a `listbox`. The
  end-to-end spec `tests/e2e/specs/accessibility.spec.mjs` (`axe` on the ten screens and the keyboard walkthroughs) and
  the unit specs of the shortcut rules are written but have not been run yet.
- Responsive layouts (P08.2). From 1024 px the shell is a 320 px sidebar beside the screen, and the conversation has a
  collapsible 320 px **Dettagli** panel (links to the character's profile and Memory Studio; the choice is remembered
  per browser) with messages capped at 760 px. From 640 to 1023 px the sidebar narrows and **Dettagli** opens as a
  dialog. Under 640 px the navigation is a bar at the bottom, a conversation fills the screen without it, and its
  composer is one row (image, field, send) that follows the on-screen keyboard. Screens use smaller margins on a
  phone, and no screen scrolls sideways at 320 px or at 200 % zoom. The end-to-end spec
  `tests/e2e/specs/responsive.spec.mjs` is written but has not been run yet.
- Loading and empty states, and message motion (P08.1b). The chat list, conversation, gallery and scenarios screens
  show skeleton placeholders while they load and an empty-state message with its next action when there is nothing to
  show. New messages fade in and rise 4 px in 120 ms; under `prefers-reduced-motion` the motion stops and the typing
  squares give way to the typing text. The end-to-end spec is written but has not been run yet.
- Read state and unread counts (P07.6). Each row of the chat list now shows the number of unread replies, a one-line
  preview of the newest message (the user's own prefixed with **Tu:**) and, while the character types, draws or waits
  in the queue, **Sta scrivendo…**, **Sta disegnando…** or **In coda** instead of the preview. Rows update live while the
  list is open. Opening a chat reads it: the unread count clears once the newest reply is on screen, and a reply that
  arrives in a hidden tab is read when the tab is shown. The user's messages show two checks (**Letto**) as soon as the
  character starts answering. The text typed in a chat and not sent is kept per chat and survives a reload. The backend
  gains `POST /conversations/{id}/read`, and a conversation now carries `last_message` and `activity`; its
  `unread_count` counts only finished replies of the character, not the user's own messages. Not delivered yet: the
  context panel, the image lightbox, search inside a chat, **Ricorda questo** and virtual scrolling, which the
  interface still does not draw.
- In-app notifications (P07.5). A bell icon next to the brand shows the number of unread notices, opens a list of the
  newest 50 (title, text, time, **Segna come letta**, **Segna tutte come lette**) and shows a brief toast when a new
  notice arrives. A notice that belongs to a chat opens it. A delivered proactive message now writes a notice with the
  character's name and the start of the message, and the `missed_events` notice written at startup shows in the list.
  The backend gains `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all` and the
  `notification.created` event. Notices are in-app only: the browser's Notification API is not used. Proactive messages
  are still off by default and nothing in the interface switches them on yet, so a notice appears only once they are on.
- Time context in prompts (P07.4). Block 4 of a reply or proactive message now ends with the local date and part of the
  day in Italian (`Adesso è domenica di sera, 1 novembre.`) and, when the chat has an earlier message, how long ago it
  was (`Vi siete sentiti l'ultima volta tre giorni fa.`). Values are coarse and follow `LYRVEIL_TZ`.
- The missed-event policies of proactive messages, in the backend only (P07.3). When the backend starts, a scheduled
  event that is more than 10 minutes overdue counts as missed, and its policy decides: `skip` marks it `missed`,
  `deliver_once` keeps only the newest one of the chat for the next allowed moment and marks the others `missed`,
  `next_window` moves it to the start of the next allowed window. Nothing is written at startup, so no message ever
  carries an earlier time than the one it was written at. When events were overdue, one `missed_events` notification
  stores their count and no invented content; the list and the toast that show it come with the notifications step
  (P07.5). A proactive event left `running` with no job to finish it is now ended `failed` at startup.

- The writing of proactive messages, in the backend only (P07.2). A queued proactive job now asks the model whether the
  character has a real reason to write (`send: false` ends the event `skipped` and creates no message), then writes a short
  message without replying to anything: the normal prompt without a current message, `brevi` length, the same normalizer
  and reply checks as a reply, and one corrective generation. A message at least 80% similar to one of the last 20
  proactive messages of the chat is discarded and written once more; a second similar one skips the event. The message
  is stored with its event and the chat's unread count grows. Still off by default and not switchable from the
  interface; notifications and the missed-event policies come later.

- The scheduler of proactive messages, in the backend only (P07.1). Every minute it creates the inactivity, follow-up and
  contextual-initiative events and queues a job for the one the limits allow: quiet hours, minimum interval, daily caps
  and the unanswered limit. Proactive messages stay off by default, globally and per conversation, and nothing in the
  interface switches them on yet; no message is written until the generation stages (P07.2). Deleting a chat cancels its
  pending events.

- The **Modelli** and **Risorse AI** screens (`/settings/models`, `/settings/resources`), with links in the navigation.
  **Modelli** lists the text and image profiles with size, license, minimum tier and local state (**Verificato**,
  **Dimensione errata**, **Da scaricare**, with the download command and a copy button), marks the active and custom
  ones, disables a profile the machine cannot run, chooses the text profile with **Usa questo modello**, reloads it with
  **Applica ora** (the reload is followed until it ends), and registers a file already in a model folder with
  **Aggiungi file locale**, marked **non verificato**. **Risorse AI** shows the GPU state in words and code, the card's
  VRAM gauge, the queue by class, the active model and its launch level, and updates live. New route
  `GET /api/v1/system/resources`. Not delivered: choosing the image profile, **Qualità immagini**, the advanced values,
  the memory and disk gauges, the job list, tokens per second, recent transitions and the **Riprova** action. Not
  verified yet: the new end-to-end specs and the model-seeding service of `compose.test.yaml` against Docker.

- Text profile changes and custom model files, in the backend (the **Impostazioni > Modelli** screen is P06.6b).
  `GET /api/v1/settings/models` lists every catalog profile with its tier, license, size and local state (present,
  wrong size or missing, with the download command), the registered custom profiles, the unregistered files in the two
  model folders and the launch values. `PATCH /api/v1/settings/models` with `llm_profile_id` changes the text profile:
  a profile above the machine's tier (from the memory Docker sees, 20 GiB for the target tier) or whose file is missing
  or of the wrong size is refused with `MODEL_PROFILE_UNAVAILABLE`, changing nothing; otherwise the whole
  `runtime/llm-launch.env` is written at level A, which is also the way back to A after a lowering.
  `POST /api/v1/settings/models/apply` (**Applica ora**) queues the reload ahead of replies: once the running job ends,
  the text model stops, the GPU release is verified, and the new file loads. `POST /api/v1/settings/models/custom`
  registers a file already imported with `import-model`, by name only: only `.gguf` in `llm/` and `.safetensors` in
  `image/checkpoints/`, never a path, a link, `.ckpt` or `.pt`; a background job computes its SHA-256 and stores it as
  `custom-<12 hex>`, marked not verified. `DELETE /api/v1/settings/models/custom/{id}` removes a registration, never
  the file. A first start writes the launch file of the active profile when none exists. Not delivered yet: choosing
  the image profile and the quality preset, and the prompt template and sampler preset following the active text
  profile, which stay those of Gemma 4 (so a Mistral Nemo or ChatML profile is not yet prompted in its own format).
  Not verified yet: a reload against the real runtime and GPU.

- A safer `stop.cmd`. Before it stops the containers, it pauses the job queue and lets a running reply or image step
  finish, for up to 60 s, then asks the orchestrator to stop the model and verify that the GPU memory is free. A job
  still running after 60 s is cut by the stop: a reply keeps the text written so far as interrupted, and an image picks
  up again after the next start from the step it was in, without a second image or message. Messages sent meanwhile
  are saved and answered after the next start, which resumes the queue by itself. Each step prints a warning instead
  of failing the stop; if the stop fails, the queue is resumed. New maintenance commands in the backend image:
  `python -m lyrveil.cli drain`, `drain-gpu` and `resume`. The orchestrator's state changes are now stored in the
  database (`model_lifecycle_events`, the newest 50,000), also across backend restarts and without duplicates, for
  the **Risorse AI** screen of P06.6. Not verified yet: the stop against the real runtimes and GPU, because
  `start.cmd` does not start the orchestrator yet.

- Recovery from GPU out-of-memory and failed loads. An image that runs out of memory is retried with the tiled
  workflow of the same preset, and an **Alta** image that runs out again gets one last try with **Rapida**; the image
  is stored, and shown in the gallery, with the preset that actually produced it. When the text model runs out of
  memory while loading or replying, the next load uses a lower launch level (B, then C: three quarters, then half of the
  profile's context, and a smaller batch at C) written to `runtime/llm-launch.env`, and the reply is retried. A model
  that ran out of memory is restarted before the retry. When ComfyUI fails to start three times in a row, the image
  fails with `IMAGE_LOAD_FAILED` and chat comes back; the next image request tries again. The GPU's error state now
  retries by itself every 5 minutes, at most three times an hour, except when a runtime container is missing, which
  still waits for `.\setup.cmd` and the user's action. Recovery after a restart keeps a runtime that is still starting
  once it turns healthy. Not delivered yet: showing the launch level in the settings and returning to level A (P06.6), and the
  real-GPU check of the out-of-memory log patterns.

- Fair scheduling between replies and images, and cancellation. Replies still go first, but an image that has waited
  60 s while the text model was ready takes its turn, and images run in batches of at most 4 while other text work
  waits. Memory extraction, summaries and other background work wait until the user has been idle for 20 s, and a new
  reply or image request stops a background generation, which runs again later at no cost to its attempts. A text
  message sent while an image is being made is saved at once and its bubble says **In coda: risponderà appena finisce
  l'immagine.** until the text model is back and answers. New route `POST /jobs/{id}/cancel`: a queued job is
  cancelled at once and its placeholder removed; a running reply stops and keeps the text written so far as
  interrupted; a running image is interrupted in ComfyUI and its placeholder removed. Saving a finished image is not
  cancelled. Not delivered yet: a cancel button in the conversation, the drain limit of a long reply, and reading the
  three new settings from the settings store.

- A model no longer starts on a card that other programs have filled. Before a load, the orchestrator checks the free
  VRAM: 6500 MiB for images, and 6000 MiB for text whichever profile is active, until profiles send their own value.
  With less free, the GPU waits idle, checks again every 5 s, and reports the reason `GPU_INSUFFICIENT_VRAM`, which the
  `gpu.state` event shows as **Altri programmi stanno usando la scheda video. Chiudili e riprova**. Other programs are
  never stopped. After 120 s the reply or image that waits fails: its message becomes failed, and the job's error
  detail says how much memory is free and how much is needed. The next request gets its own wait. A release also records how far the memory drop fell short of the
  model's footprint, when another program took memory meanwhile. Not delivered yet: the retry action, the preferred-VRAM
  warning and reading `vram.wait_seconds` from the settings.

- The GPU state on the event WebSocket, backend only. The backend follows the orchestrator and publishes `gpu.state`
  with the state, the key of its Italian label (such as **In attesa della scheda video…** while the text model makes
  room for an image, or **Sta tornando in chat…** on the way back), the number of queued and running jobs, and the
  reason a load is held back. The labels are in the interface catalog, but no screen shows them yet. The orchestrator's
  event log now names the job that asked for a mode change on each step of the switch.

- Images are drawn. The job worker now asks the orchestrator for image mode when an image waits and no reply or other
  foreground text work is queued. The orchestrator stops the text model, verifies that the GPU memory was released,
  starts ComfyUI, and returns to the text model once no image is left. The two models never run at the same time: a
  start is refused while the other runtime runs, and the GPU counts as free only after its memory has settled. Memory
  that does not settle leaves the orchestrator in an error state that `POST /v1/recover` leaves. Not delivered yet
  (P06): the timed retry out of that error state. The VRAM check before a load, the image wait limit and the cap on
  images in a row came later, see above. Requests made before this change start drawing too, since they are still in the queue.

- The gallery (`/gallery`): a grid of thumbnails in pages, filtered by character and purpose, with a lightbox that shows
  the metadata, links to the source chat, regenerates (with or without the seed) and deletes an image. New routes:
  `GET /images`, `POST /images/{id}/regenerate` and `DELETE /images/{id}`.

- Image requests on the conversation screen and avatar generation. The composer has **Chiedi un'immagine**, which opens
  a form with the request (the text already typed fills it), the aspect (**Automatico** by default), the outfit
  (**Lascia decidere alla scena**, **Abituale** or one of the character's named outfits), **Alta** or **Rapida**, and,
  under **Impostazioni avanzate**, a seed (0 to 4294967295), steps (10 to 50) and CFG (1 to 12); a value outside its
  limit is refused in the form before anything is sent. The character's reply to the request shows the thumbnail when
  the image is ready; while it is drawn the bubble says which phase runs and counts the steps of the first and the second
  pass, and the header says **Sta disegnando…**. In the character's profile and in the Creator, **Genera un avatar**
  queues an avatar, shows the queue place and the stage, and lists the result with a **Generato** mark: the first avatar
  becomes the primary one, and with one already chosen the new one waits for **Rendi principale**. Requests are drawn
  through the mode switch described above. There is no cancel
  action, no lightbox and no regenerate for images, and the contextual proposal card is not delivered.
- Image request modes, backend only. A message sent with `intent: image` becomes an image request, and with the
  default `intent: auto` a short message that asks for a picture in Italian, such as "mandami una foto di te sul
  balcone", does too, while "non mandarmi foto" and "ti ho mandato una foto" stay ordinary text; the check is a fixed
  list of verbs and image nouns, not the model, and `images.auto_detect_requests` turns it off. `POST
  /api/v1/conversations/{id}/images` asks for an image explicitly (aspect, outfit, quality, seed, steps, cfg), and
  `POST /api/v1/characters/{id}/assets/generate` generates an avatar, profile image, scene or variant for a character,
  which joins its pictures when finished. Contextual mode, where the character may propose an image, is off by default
  (`images.contextual_enabled`); a proposal is stored only with a valid decision and becomes an image only after
  `POST /api/v1/image-proposals/{id}/accept`, and `.../reject` closes it. Migration `0014` adds the proposals table.
  The routes are not in `backend/openapi.json`. The model step that writes proposals, the proposal card and the
  settings screen are not delivered.
- The image runtime image, `lyrveil/image:local`, built from ComfyUI `v0.43.0` at its pinned commit, with PyTorch
  `2.14.1` for CUDA 13.0 and every other package installed only from `docker/image/requirements.lock`, each with its
  SHA-256. It is the `lyrveil-image` service of the `ai` profile in `compose.yaml`: user `10001:10001`, a read-only
  root with only the tmpfs `/tmp/comfy`, the internal runtime network, and settings from `runtime/image-launch.env`.
  Setup now builds it, which downloads about 4 GB once (the image is about 11.6 GB), and creates its container; setup
  has not yet run this way on a real installation. The image has started in CPU mode; it has not yet generated an
  image on a GPU, and nothing in the app uses it yet.
- The Memory Studio. A character's profile has a **Memoria** link to a screen with four tabs. **Ricordi** lists what the
  character remembers, with search and filters (chat, status, type, origin, locked). Each memory shows its text, where
  it came from (stated, inferred, narrative or confirmed), its importance and confidence, and when it changed; you can
  edit it (the earlier text is kept in its history), lock or unlock it, confirm it, or delete it after a confirmation,
  and open its source messages, the memory it contradicts and its history. Two memories in an unresolved contradiction
  are both labeled "Incerto" with a note. You can also add a memory by hand through the API. **Eventi** shows the
  remembered events with the people involved, their links and the messages they rest on. **Rapporto** describes the
  relationship in words, with the change log (reason and source messages) and the numbers only in an advanced section.
  **Riassunti** shows the summary checkpoints with their message range, version, status and source messages. Not yet:
  resolving a contradiction, sharing a memory, applying a proposal to the profile, correcting events or the
  relationship.
- Diagnostic mode for the Memory Studio. It is off by default. While `app.diagnostic_mode` is on (until a settings
  screen exists, `PATCH /api/v1/settings` with `{"app.diagnostic_mode": true}`), the Studio has a **Diagnostica** tab:
  for a chosen reply of a chat it shows how many tokens the prompt used against the model's window, the budgets, the
  tokens of each block, the memories that entered the prompt with their text and score parts, the summaries used, the
  corrective notes and, for replies written while the mode was on, the complete prompt. Each reply stores this record
  (the newest 200 per chat); with the mode off nothing is shown and the full prompt is not kept. No message text is
  written to the logs.
- Replies are now checked as they stream. If the character gives itself another name, states another age, or speaks
  of itself in the wrong grammatical gender (Italian), the reply stops, the bubble clears, and the reply is written
  once more with a reminder in its prompt; if the second reply makes the same mistake, it is kept. Text the model
  writes past its turn, such as template control text or a line for the user, is cut off. An empty reply is retried
  once and otherwise fails with a retry offered. A sentence that puts a minor next to sexual content stops the reply,
  which is replaced by a notice and marked failed. Other slips are recorded without stopping the reply: talking about
  being an AI unprompted, repeating how recent replies opened, the wrong language, stock phrases and calques (Italian),
  the user's gender (Italian) and the wrong address form (Italian). A wrong language, a stock phrase or the wrong
  address form, or two repeated openings in a row, add a short reminder to the next 3 replies, at most two reminders
  at a time. Each reply records the checks that fired and how many times it was rewritten.
- Replies now look the same whatever model wrote them. Before a reply is shown or saved, a leading speaker label
  ("Nerea:") and quotes around the whole reply are removed; Markdown headings, rules, tables and code fences become
  plain text and bold loses its asterisks; narration between asterisks follows the character's narration setting (none,
  only the first, or all; one- and two-word emphasis always stays); emoji go when the character never uses them; and
  extra blank lines and spaces are tidied. A reply cut by the length limit ends on its last full sentence, or with
  "…" when that would drop more than half of it; the words after the cut can show for a moment while the reply
  streams. A reply can start appearing a little later, up to 40 characters, when it opens with something that may be
  a label or a quote.
- Editing, deleting or regenerating a message now updates what the character remembers from it. In the same save, the
  memories, events, relationship and mood changes and summaries that rested on the old text stop being used: a memory
  that another message also supports stays, with a little less confidence, and a memory you locked is never changed,
  only marked for your review. The messages around the change are then read again in the background, so what still
  holds comes back on its original memory, and a relationship change is never counted twice. Deleting the message
  where you said something changed (for example a new job) brings the earlier fact back. The summaries covering the
  message are written again. Re-reading old messages never lets an old message undo a newer fact. The Memory Studio
  shows the memories marked for review.
- Relationship state per chat. Each memory extraction now also records how the relationship moved (familiarity, trust,
  confidence and tension), the character's current mood, the topics left open and closed, goals and changes in the
  story, each with the reason and the messages it came from. Changes are small and bounded: at most 8 points per
  dimension per extraction, 15 per day (in the configured time zone), always between 0 and 100, and a big jump needs an
  important event in the same messages. The values stay internal; once a chat has a state, each reply's prompt describes
  it in words ("vi state conoscendo, sei prudente con…", the mood, the open topics), never as numbers. A state change
  in one chat never affects another chat. The extraction prompt now lists the open topics so the model can close
  them. Not yet: the current topic, a scenario's starting relationship, the user's corrections and the Memory Studio
  view. Since the invalidation step, the state is recomputed when a message is edited or deleted.
- Replies now use the chat's memory and the whole character card. Each reply's prompt holds the global rules, the full
  identity with its traits, interests and background, the communication style with the example exchanges (in saved
  order, as many as fit about 500 tokens), the chat's summaries of older messages, the memories most relevant to the
  last messages, and a short reminder just before the user's message with the name, age, the first sentence of two
  main traits, the address form, the length of the character's replies and the asterisk and emoji rules. The
  character's message length now sets how long a reply may be: about 60, 120, 240 or 400 tokens for "brevissimi",
  "brevi", "medi" and "lunghi", never above the 400-token ceiling. Everything is sized with the loaded model's own
  token counts. When the model's window is small, the extras are cut in a fixed order (examples, older summaries,
  less relevant memories, older messages down to a floor, optional card details) and the essentials of the card, the
  reminder and the user's message always stay. A message longer than about 2048 tokens is cut in the prompt only, with
  no note in the interface yet. The memories a reply used are marked as used. Time of day is not in the prompt yet
  (the relationship state is, see above), and the per-reply record for the Memory Studio is not stored yet.
- Progressive summaries, backend only. Once a chat has 40 older messages (or enough to reach about 2400 tokens) that
  are not among the newest 30, a background job summarizes them with the loaded text model and stores the summary as a
  checkpoint over that range of messages, with the events, decisions, relationship changes, open points and key facts.
  When six consecutive checkpoints exist, the oldest four are merged into one longer-range checkpoint; the originals and
  the merged checkpoints are kept. A range summarized again gets a new version and the old one is marked superseded,
  never overwritten. The job runs only while the text model is loaded and retries after 1 and 5 minutes when the model's
  answer is invalid. Replies use them (see above); nothing shows them, and checkpoints are not yet invalidated when a
  message is edited or deleted.
- Memory extraction, backend only. Once a chat has 10 messages not yet analyzed, or 2 when the user wrote a phrase
  such as "ricordati", "ho cambiato" or "ti prometto", the reply that follows queues a background job. The job reads
  up to 12 of those messages with the loaded text model and stores the facts and events worth remembering, each with
  the messages it came from. It runs only while the text model is loaded, retries after 1 and 5 minutes when the
  model's answer is invalid, and never analyzes the same messages twice. Replies use these memories (see above);
  nothing shows them. Relationship changes and the chat state are stored too (see above).
- Memory consistency rules, backend only. Code, not the model, now decides what extraction stores. A fact that
  changed ("ho cambiato lavoro, ora sono da Verdi") replaces the old one, which is kept as history with its source
  messages. Two facts that disagree with no clear change are both kept as uncertain, and a conflict that matters raises
  a `memory.conflict` event. An explicit correction by the user wins and is stored as confirmed. Something true only
  for now ("questa settimana sono a Roma") expires after its date, or after 7 days, without replacing the lasting
  fact. A guess never overrides what the user said, and a fact about the user that only the character said is stored
  as a guess. A repeated or near-identical fact adds its sources to the one already stored. Locked memories never
  change, and proposals to change the character's profile are kept aside and never applied. Every change to a memory
  keeps the earlier version. Resolving conflicts and the Memory Studio are not delivered yet.
- Memory edits and deletions, backend only. Correcting a memory keeps its earlier text as a revision. Deleting a memory
  removes its text, history and sources and leaves only hashes, so analyzing the same messages again cannot bring it
  back, while a later message that states the fact again can. Nothing in the app calls this yet.
- Memory retrieval, backend only. For each reply it can pick the few memories and events of this chat that matter
  most, by the words of the last messages, importance, how recent they are, the current topic and the kind of memory,
  with rules, promises and locked memories always considered. It fits them into a token budget, keeps both sides of a
  conflict together and marks each one as sure, uncertain, story, for now, past or event. A memory of one chat never
  reaches another chat or another character; memories shared across chats are read only when the chat has sharing on.
  On a synthetic set of 60 questions it finds 58 of the 61 expected memories within the first 8. Each reply now uses
  it.
- Daily backups. The backend writes one backup of all application data a day, at its first idle moment (no running
  job and no write for a minute), in the same format as `scripts\lyrveil.cmd backup`, and keeps the newest 7 in the
  data volume; the backup command prunes the same way. `start.cmd` and `stop.cmd` now copy every backup missing from
  the Windows backup folder (`LYRVEIL_BACKUP_DIR`), which is never pruned; a failed copy prints a warning and never
  fails the start or the stop. A restore of a copy from that folder brings back characters, conversations, assets,
  settings and launch files. **Impostazioni > Dati** and the backup before migrations are not delivered yet.
- Scenarios. The **Scenari** screen creates, edits, searches, archives and deletes scenarios (title, description,
  setting, opening message, an optional character and a language), and **Inizia conversazione** on a scenario opens the
  new-chat picker with it chosen; the picker also has an optional **Scenario** choice. A chat started from a scenario
  keeps its own copy: its opening message becomes the first message of the character, its description and setting reach
  the reply prompt of that chat only, and editing, archiving or deleting the scenario afterwards changes nothing in it.
  A scenario text that describes a minor is refused with `CONTENT_POLICY_BLOCKED`. A character can have any number of
  conversations, each with its own history and context. The routes are `GET`, `POST /api/v1/scenarios`, `GET`, `PUT`,
  `DELETE /api/v1/scenarios/{id}` and `POST /api/v1/scenarios/{id}/archive` and `.../unarchive`; they are not in
  `backend/openapi.json` yet.
- Three original demo characters (Nerea Falchi, Ilario Sant'Elmo and Tessa Moravi), adults with Italian voices in
  three registers, can be added on request with `POST /api/v1/characters/demo`. Nothing is loaded by default, loading
  twice adds nothing, and an existing character is never changed. The first-start question and the screen button are
  not delivered yet.
- Characters must be adults in their text too: creating, saving, importing, duplicating or restoring a character whose
  text names a minor (such as "bambina", "adolescente", "teenager"), states an age under 18 ("ha 16 anni",
  "sedicenne", "16 years old") or puts childhood next to sexual content is refused with `CONTENT_POLICY_BLOCKED`, and
  the message names the field. The character's own past in a fixed form, such as "Da bambina sognava il mare", is
  accepted. **Bozza assistita** refuses such a description before the model runs, and a draft whose text describes a
  minor is corrected once, then fails. The checks are fixed Italian and English word lists that no setting can turn
  off. They are best-effort: they can refuse an innocent sentence, such as a teacher writing about "i bambini", or miss
  a phrase.
- Character export and import, backend only: `GET /api/v1/characters/{id}/export` downloads a character as a
  `.lyrveil-character.json` file with its card and the type and SHA-256 of each image (`include_assets=true` also embeds
  the images), and `POST /api/v1/characters/import` creates a new character from such a file, never overwriting one.
  The file is checked in full before anything is written: a newer format, an unknown field, an age under 18, a wrong
  image hash or an image that is not a real PNG, JPEG or WebP are refused with `IMPORT_INVALID`; files over 64 MB with
  `413`. `GET /api/v1/characters/format-schema` publishes the JSON Schema of the format. There is no button for it in
  the Creator yet.
- Avatar tools in the Character Creator (Images tab, for a saved character) and in the profile: choose an image and
  see a preview before it is sent, crop a variant to a square (saved as a new variant, the original stays), choose the
  primary avatar among the variants. A refused upload shows the Italian message of its error code. The conversation list
  now shows the primary avatar instead of the initial (`avatar_url` on conversations). Deleting a variant from the
  screen is not offered yet.
- Character avatars and pictures, backend only: `POST /api/v1/characters/{id}/assets` uploads a PNG, JPEG or WebP image
  (`avatar`, `profile` or `reference`) up to 15 MB and 8192 x 8192 pixels. Every upload is decoded and re-encoded, so
  location, camera and editor metadata never reach the stored file, and gets a WebP thumbnail. The first avatar becomes
  the primary one; `POST .../{asset_id}/primary` switches it, `POST .../{asset_id}/crop` saves a 512 x 512 crop as a new
  picture and keeps the original, `GET .../assets` lists them and `DELETE` removes one, except the primary avatar. Files
  are served at `/media/assets/{id}` and `/media/assets/{id}/thumbnail`. Oversized images and decompression bombs are
  refused with `413`, files that are not real images or whose type is disguised with `415`. Purging a character now
  removes its pictures too. The routes are not in `backend/openapi.json`; the upload and crop screens, generated
  avatars and the avatar of a duplicate are not delivered yet.
- **Bozza assistita** in the Character Creator: describe a character in Italian and the text model drafts every field of
  the card, which the form then shows for review. The draft is never saved by itself: the form stays unsaved, a note
  lists the fields the model proposed, and only **Salva personaggio** creates or changes the character. On the edit
  screen the draft rewrites the card but keeps the locked traits and appearance fields. The model writes under a
  grammar generated from the card schema, its answer is validated, and an invalid answer is corrected once; a second
  failure shows the reason, such as "L'età deve essere almeno 18.". While it waits, the panel shows the queue position.
  The routes `POST /api/v1/characters/drafts` and `GET /api/v1/jobs/{id}` are new and not in `backend/openapi.json`. The
  content check on the description is not delivered yet (P03.6).
- The character profile at `/characters/:id`: identity summary, personality, example exchanges, the character's active
  conversations, a note that the character is simulated, and the version history with **Confronta** (field-by-field
  comparison with the current version) and **Ripristina** (adds a new version, nothing is rewritten). **Duplica**
  copies the card into a new character called "<name> (copia)" without conversations or memories. **Archivia** hides the
  character and its conversations from the lists and **Rimuovi dall'archivio** brings them back. **Elimina
  definitivamente** shows how many conversations, messages and versions will go and needs the first name typed before it
  deletes them all for good. The routes `POST /api/v1/characters/{id}/duplicate`, `/archive`, `/unarchive`, `GET
  .../purge-preview` and `POST .../purge` are new and not in `backend/openapi.json`. The avatar, the memory studio and
  the proposals are not delivered yet, and the end-to-end test for the profile was written but not run.
- The Character Creator at `/characters/new` and `/characters/:id/edit`, in four tabs: **Identità**, **Personalità**,
  **Comunicazione** and **Aspetto**. It edits the whole card: how the character speaks of itself, traits with locks,
  *tu* or *Lei*, narration and emoji with a one-line example, example exchanges, phrases to avoid, the Italian
  appearance descriptions with locks, the English identity slots chosen from the tag vocabulary (searchable by Italian
  words), the usual outfit and up to 5 named outfits. Fields refuse an age under 18, a reserved or repeated outfit key
  and a tag outside the vocabulary with Italian messages before anything is sent. A new character keeps a draft in
  the browser, and leaving with unsaved changes asks first. The new-chat dialog links to it. `GET
  /api/v1/characters/vocabulary` supplies the tags. The assist panel, import and export, avatar actions, the
  characters list and the profile are not delivered yet. The end-to-end test for the flow was written but not run.
- Saving a character card and its history in the backend: `PUT /api/v1/characters/{id}` saves the whole card and
  records a version only when something changed, `GET .../versions` lists the versions, `GET .../versions/{n}` returns
  one, `GET .../versions/{a}/diff/{b}` compares two field by field, and `POST .../versions/{n}/restore` adds a new
  version holding the old content without rewriting history. Locked traits and locked visual fields are kept when an
  automatic proposal is applied; the user's own save can still change them. Migration `0007` adds `character_versions`
  and gives every existing character its version 1. The Creator screens, duplicate, archive, purge and export are not
  delivered yet, and the new routes are not in `backend/openapi.json`.
- The character card in the backend: `POST /api/v1/characters` now takes the whole card (identity, personality traits,
  communication with *tu* or *Lei*, narration, emoji, example exchanges and phrases to avoid, and the visual profile
  with its English identity slots, usual outfit and up to 5 named outfits), and `GET /api/v1/characters/{id}` returns
  it. Ages under 18 are refused by the API and by a database CHECK; slot tags must come from the new tag vocabulary
  (`backend/src/lyrveil/images/vocabulary/tags.v1.json`) and free tags are sanitized. Migration `0006` adds
  `character_traits` and `character_visual_profiles`. Saving changes, versions and the Creator screens are not
  delivered yet, and the new routes are not in `backend/openapi.json`.
- The orchestrator service now runs: `python -m lyrveil_orchestrator.main` serves the control API on port 8100 over
  the Docker socket and NVML, so its Compose health check can pass. The backend image gains the `websockets` library,
  so `/ws` accepts connections and a reply streams to the browser. In the Compose test project a sent message gets a
  lease and a streamed, stored reply from the fake KoboldCpp. `start.cmd` does not start the orchestrator yet. Not yet
  tried with a real GPU and Docker socket.
- The conversation screen at `/chats/:conversationId`: messages under day separators such as `sabato 1 novembre`, a
  composer (Enter sends, Shift+Enter adds a line, a counter near the 8000-character limit), a typing indicator and
  the reply text as it streams in, **Modifica** (with the warning about linked memories on an older message),
  **Elimina** with a confirmation, **Copia**, **Rigenera** and `‹ 2/3 ›` alternatives on the latest reply, one check
  on sent messages, older history on **Mostra messaggi precedenti**, and recovery of a reply after a page reload. A
  message that fails to send stays on screen with **Riprova invio**. Message text always renders as text, never as
  markup. The context panel, images, search in a chat, "Ricorda questo" and virtual scrolling are not part of it yet.
  Opening or reloading a chat by its address now works: the page used to stay empty because a `<base>` element was
  refused by the security policy.
- The chat list screen at `/chats`: search over names, titles and messages, an **Attive** and an **Archiviate** tab,
  and a menu on each chat to pin, archive or unarchive, and delete, with a **Ripristina** notice after a delete. **Nuova
  conversazione** opens a dialog that picks a character and a language, or creates a character with a minimal form
  (name, optional last name, age of at least 18, how it speaks of itself, language) until the Creator arrives in P03.
  A chat opens a placeholder until the conversation screen is delivered (P02.6b). Previews, unread counts, avatars and
  scenarios are not shown, because nothing behind them exists yet. The backend gains `GET` and `POST /api/v1/characters`
  for the form.
- Search in the backend: `GET /api/v1/conversations/{id}/search?q=` over message text and `q` on the chat list over
  titles and messages, with FTS5 (migration `0005`). Accents are ignored ("perche" finds "perché"); search text is
  plain words, so operators, quotes and parentheses never raise or change a query. No stemming yet.
- Conversations in the backend: create a chat for a character, list (pinned first, then by activity), pin, archive,
  soft-delete and restore within 30 days, through `/api/v1/conversations`. Migration `0003` adds the `conversations`
  table and the minimal `characters` table it refers to. The routes are not in `backend/openapi.json` yet.
- Messages in the backend: send with a `client_message_id` that makes retries return the first result, saved before
  its `chat_reply` job is queued; edit, soft-delete, regenerate the last reply into variants and switch between them,
  and page through history, through `/api/v1/conversations/{id}/messages` and `/api/v1/messages/{id}`. Migration `0004`
  adds `messages` and `message_variants`. The routes are not in `backend/openapi.json` yet.
- Streaming replies in the backend: the job worker now runs with the application and answers each queued reply or
  regeneration through KoboldCpp, one at a time in queue order, with a prompt made of the character's name, age and
  basic card fields and the recent chat. The text is saved every 2 seconds and at the end; a runtime failure is
  retried once from a clean reply, and a reply cut by a crash or a shutdown is shown as interrupted with what it had
  written. The event WebSocket `/ws` now sends the reply's typing, token, completion and failure events, replays what a
  reconnecting tab missed from the newest 2000 events, or asks it to reload. Not yet usable end to end: the chat
  screens come with P02.6.
  Replies are not yet normalized or checked (P04.8), and sampling uses the `gemma4` defaults whatever the profile.
- The model catalog, `config/model-catalog.json`, with the five text and three image
  profiles, each pinned to a revision with its size and SHA-256 as `docs/models.md`
  lists them, and the backend validator that refuses a bad catalog. The tier defaults
  are Gemma 4 26B-A4B on the 32 GB tier, Gemma 4 12B on the 16 GB tier and Illustrious
  XL v2.0 for images. The catalog is in the backend image, so `scripts\lyrveil.cmd
  models` can now read it; no model has been downloaded or loaded yet, and nothing
  starts the validator at startup yet.
- The text runtime image, `lyrveil/llm:local`, built from the pinned KoboldCpp
  `v1.124.2` binary, whose size and SHA-256 the build checks. Setup now builds it,
  which downloads 629 MB from GitHub once, and creates its container; setup has not
  yet run this way on a real installation. The image has not yet loaded a model on
  a GPU.
- A GitHub Actions workflow that, on every push, runs lint, type checks, unit and
  integration tests, the end-to-end tests with fakes, the image builds of the
  frontend, backend and orchestrator, a gitleaks scan of the pushed commits, and a
  parse of every Mermaid diagram. It has not run yet, and it never runs the GPU tests.
- Schemathesis contract tests of the backend's OpenAPI document, in the backend's
  integration tests. They ran and passed locally; the CI job has not run them.
- Product requirements with stable identifiers and acceptance criteria.
- Architecture for the five Docker services, the data model, the REST, WebSocket
  and control APIs, and the verified contracts of the two runtimes.
- Design of the Lyrveil Memory Engine, the Character Consistency Engine, the Model
  Lifecycle Manager, image generation, proactive messages and the Character Creator.
- The Obsidian Bloom design system and the specification of the ten screens.
- Operations, security, licensing, testing and publication guides, a phased
  roadmap with exit checks, a risk register and 36 architecture decision records.
- Repository hygiene files that keep model weights, user data and secrets out of
  Git and Docker images.
- A model catalog: the user chooses the active text and image models from verified
  profiles, and can register local files as unverified custom profiles.
- Two image quality presets: **Alta**, a two-pass render up to 1248 x 1824, and
  **Rapida**, a single pass.
- A short reminder of the character before each reply, with the changing context
  placed after the history, so long chats keep the identity and reuse the cache.
- The same reply rules for every text model: no speaker labels or Markdown, the
  character's narration and emoji style, length bands, and one corrected
  regeneration when a reply gets the name, age or grammatical gender wrong.
- Card fields for grammatical gender, `tu` or `lei`, narration, emoji, example
  lines and phrases to avoid, and a setting for how characters address the user.
- A consistency protocol and an extraction evaluation that every catalog text
  profile must pass, shown as **Qualità verificata**.
- Structured visual identity, a wardrobe of outfits, age bands, an original tag
  vocabulary and a sanitizer for image prompts.
- Structured image scenes, automatic portrait or landscape sizes, image captions in
  the character's voice, and measured image quality levers.
- `scripts\lyrveil.cmd test lint` checks the documentation's links, anchors,
  traceability and test catalog, and analyzes every PowerShell script with a pinned
  PSScriptAnalyzer. `test unit` runs the Pester tests of the scripts. Levels that
  have no tests yet exit with an error instead of reporting a pass.
- A backend skeleton built in Docker: typed deployment settings that stop startup
  with a message naming any invalid variable, JSON logs that keep only allowlisted
  fields so no message text or prompt is logged, and a locked set of dependencies.
  `test lint` also runs ruff and `mypy --strict` on the backend, and `test unit`
  runs its pytest unit tests; arguments after `test unit` go to pytest, so one
  test can run alone.
- Backend persistence: a SQLite database in the data volume that the backend
  checks at startup. It refuses to start unless WAL mode and FTS5 really work,
  applies the Alembic migrations, and exposes `GET /api/v1/health/live` and
  `GET /api/v1/health/ready`. The ready report lists the database, the
  migrations and FTS5, and shows the control API on its own line.
  `scripts\lyrveil.cmd test integration` runs the backend integration tests.
- An orchestrator package with the GPU state machine as a table: only the moves
  of the documented diagram are accepted, and every other one is refused. `test
  lint` and `test unit` also run the orchestrator's gates and tests. A test named
  after `test unit` runs only in the component that holds it, and `test
  integration` skips a component that has no integration tests.
- The orchestrator's container gate, the only code that talks to Docker. It can
  inspect, start, stop and read the logs and processes of the two runtime
  containers and nothing else. It refuses any other container, including one
  with the same name that the Lyrveil Compose project did not create, and it has
  no way to create, run commands in or remove containers, or to touch images,
  volumes or networks.
- The orchestrator's GPU preflight, `python -m lyrveil_orchestrator.preflight`:
  it reads the card through NVML and reports NVML, the CUDA driver version, total
  VRAM and free VRAM as pass, warning or failure at the documented thresholds,
  with `--json` for scripts. It exits 1 only when a row fails.
- The orchestrator's control API with its token: every request except
  `GET /v1/health` needs `Authorization: Bearer` with `LYRVEIL_CONTROL_TOKEN`,
  compared in constant time, and anything else gets `401`. `GET /v1/preflight`
  returns the GPU preflight. `test integration` now runs the orchestrator's
  integration tests too.
- A first web interface in `frontend/`: an Italian shell with the Obsidian Bloom
  colors, bundled fonts that need no network, a navigation bar and every
  documented screen address, each saying that the screen is not available yet.
  `test lint` also runs ESLint, which forbids rendering HTML from strings or
  bypassing Angular's sanitizer, a check that styles use only the design tokens,
  and a production build that fails on any warning or network reference. `test
  unit` also runs the frontend's Vitest tests. The image's `Dockerfile` and
  `nginx.conf` are written but not built yet.
- The web interface can now talk to the backend: TypeScript types generated from the
  backend's OpenAPI document, which is committed and checked by a backend test,
  failed requests turned into errors with Italian messages, and a client of the
  event WebSocket that reconnects with backoff, replays from the last event and
  reloads from the REST API when the server reports a gap. No screen uses them yet.
  `test lint` fails when the generated types are out of date.
- `setup.cmd` prepares an installation. It checks Git, Docker, Compose, the Engine
  API, the memory Docker sees and the free disk, and exits 2 with advice for each
  failure, such as the `.wslconfig` values for the machine's RAM. It then creates
  `.env` with a new control token, readable only by the current Windows user and
  never overwritten. It creates the volumes `lyrveil-data` and `lyrveil-models`
  with their label and owner, builds the images and creates the runtime containers
  without starting them. A second run repeats nothing. Model downloads are not part
  of it yet, and `-AcceptModelLicenses` and `-VerifyModels` exit 1 until they are.
  `scripts\lyrveil.cmd test docker` runs setup twice against a separate test
  project.
- `start.cmd` runs setup when something is missing, checks Docker and the two
  volumes, runs the GPU checks, starts the backend and the frontend, waits up to
  120 s for their health checks and ends with `Lyrveil è pronto:
  http://localhost:4200`. It exits 2 when a check fails and 3 with the last logs
  when a service does not become healthy. The model catalog, the text model, the
  orchestrator and the backup copy are not available yet: `start.cmd` warns about
  each one and does not fail.
- `stop.cmd` stops the services and keeps containers, volumes and data, also when
  they are already stopped; it never runs `docker compose down`. `restart.cmd`
  runs both. `status.cmd` shows each service, its health, the URL and the free
  disk, and `status.cmd -Json` gives the same report as JSON. `logs.cmd` shows the
  logs, with `-Follow`, `-Since` and `-Tail`.
- `scripts\lyrveil.cmd models` downloads the model files of the catalog in the
  one-shot `lyrveil-models` container: the default profiles of the machine's
  tier, `-Model <id>` or `-All`. It shows each license and asks first, or takes
  `-AcceptModelLicenses`; with no answer it downloads nothing and exits 5.
  Downloads use HTTPS only, resume with range requests, and keep nothing whose
  size or SHA-256 differs from the catalog (exit 4); verified files are skipped.
  `-List`, `-Verify` and `-Remove <id>` list, re-hash and delete files, and
  `-Remove` refuses an active profile and asks first. The catalog arrives with a
  later release, so until then the command only reports that it is missing.
- `scripts\lyrveil.cmd import-model <file>` copies a `.gguf` into the text model
  folder or a `.safetensors` into the image checkpoints of the models volume, in
  a container with no network that reads the file's folder read-only. It refuses
  other extensions, names outside `^[A-Za-z0-9._-]{1,128}\.(gguf|safetensors)$`
  and names already present, and never replaces a file.
- `scripts\lyrveil.cmd backup` writes `lyrveil-<UTC time>.tar` with the database,
  media, launch files and a manifest of SHA-256 hashes into the data volume, then
  copies every backup missing from the Windows backup folder
  (`LYRVEIL_BACKUP_DIR`, by default `Documents\Lyrveil\backups`).
- `scripts\lyrveil.cmd restore <file>` checks the backup first and refuses a
  damaged one or one from a newer version without stopping anything. After a
  confirmation it stops Lyrveil, keeps the current data in
  `pre-restore-<time>`, puts the backup's data in place and starts again.
- The backend answers only the local app. A request whose `Host` is not
  `localhost` or `127.0.0.1` on `LYRVEIL_HTTP_PORT`, which blocks DNS rebinding,
  and a write or WebSocket handshake from another `Origin`, get `403` with the
  code `FORBIDDEN_ORIGIN`. The backend and `nginx.conf` both send the documented
  security headers on every answer, each header once, errors included, and an
  unexpected failure answers a generic `500 INTERNAL`. The event WebSocket `/ws`
  now accepts connections and sends its `connected` frame; events come later, and
  the image cannot open it yet because the WebSocket library is not installed.

### Changed

- In the Memory Studio's **Diagnostica** tab, the stored prompt text can be reached and scrolled with the keyboard.
- The web interface's container now runs as UID and GID 10001, like every other
  service, instead of the nginx image's own user. Docker tests check that
  only `127.0.0.1:4200` is published, that the backend and the runtimes have no
  route to the Internet, and that the images hold no data, weights, `.env` or
  test fakes.

- The default text model is Gemma 4 26B-A4B on 32 GB machines and Gemma 4 12B on
  16 GB machines, instead of Rocinante 12B v1.1, which stays selectable.
- The default image model is Illustrious XL v2.0 instead of v1.0, which stays
  selectable. NoobAI-XL 1.1 is also offered.
- Prompts follow the official template of each model family.
- Image prompts are built from a structured scene and a fixed identity, instead of
  a free English prompt written by the text model.
- The 32 GB machine is the target tier, and KoboldCpp is pinned to `v1.124.2`
  because `v1.124.1` was withdrawn upstream.
- Lyrveil is installed and run from Windows: `.cmd` entry points replace the Bash
  scripts, live data and models live in Docker volumes, and a daily backup is
  copied to a Windows folder. No Linux distribution is needed.
