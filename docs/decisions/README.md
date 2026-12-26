# Architecture decisions

One record per material decision. Records are never rewritten. A new record supersedes an old one.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-documentation-language-and-status.md) | English documentation, Italian product, explicit delivery status | Accepted |
| [0002](0002-license-apache-2.md) | Apache License 2.0 for original work | Accepted |
| [0003](0003-service-topology-and-networks.md) | Five services and segmented internal networks | Accepted |
| [0004](0004-single-sqlite-writer.md) | Backend is the only SQLite writer | Accepted |
| [0005](0005-exclusive-gpu-by-container-lifecycle.md) | GPU exclusivity through container stop and start | Accepted |
| [0006](0006-docker-socket-confined-to-orchestrator.md) | Docker socket only in the orchestrator, behind an allowlist | Accepted; its allowlist amended by [0107](0107-download-models-from-the-app.md) |
| [0007](0007-own-runtime-images-pinned.md) | Locally built runtime images from pinned versions | Superseded by [0028](0028-koboldcpp-pin-v1-124-2.md) |
| [0008](0008-persistence-on-wsl2-ext4-bind-mounts.md) | Bind mounts on the WSL2 Linux filesystem | Superseded by [0029](0029-windows-operation-with-docker-volumes.md) |
| [0009](0009-synchronous-sqlalchemy.md) | Synchronous SQLAlchemy behind a thread boundary | Accepted |
| [0010](0010-job-queue-and-scheduling-policy.md) | Durable SQLite job queue with mode batching | Accepted; its single worker amended by [0094](0094-voice-notes-in-the-chat.md) |
| [0011](0011-memory-retrieval-fts5-without-embeddings.md) | FTS5 with Snowball stemming, no embeddings | Accepted |
| [0012](0012-memory-provenance-and-history.md) | Memories with provenance, status and history | Accepted |
| [0013](0013-structured-output-grammar-and-validation.md) | Structured output through grammar, schema and bounded repair | Accepted |
| [0014](0014-chatml-plain-text-template.md) | ChatML as plain text over the native generate API | Superseded by [0025](0025-prompt-templates-per-model-family.md) |
| [0015](0015-angular-22-zoneless-signal-forms.md) | Angular 22, zoneless, Signal Forms, Angular Aria | Accepted |
| [0016](0016-realtime-websocket-channel.md) | One event WebSocket, with REST as the source of truth | Accepted |
| [0017](0017-local-only-security-model.md) | Local-only security model without authentication | Accepted; amended by [0107](0107-download-models-from-the-app.md) (model downloads) |
| [0018](0018-adult-only-characters-and-content-safeguards.md) | Adult-only characters and deterministic content safeguards | Accepted; its image safeguards amended by [0103](0103-nothing-switches-off-an-image-safeguard.md) |
| [0019](0019-hardware-tiers.md) | Target and reduced hardware tiers | Superseded by [0027](0027-hardware-tiers-after-ram-upgrade.md) |
| [0020](0020-proactive-messages-default-off.md) | Proactive messages off by default, missed events skipped | Accepted; a switch-off forgets what waits since [0086](0086-proactive-settings-in-the-api-and-the-screens.md) |
| [0021](0021-character-format-and-card-v2.md) | Own versioned JSON format, Character Card V2 after 1.0 | Accepted; its Character Card part superseded by [0047](0047-character-card-import-and-export.md); amended by [0073](0073-the-character-picture-replaces-character-cards.md) |
| [0022](0022-root-scripts-and-repository-layout.md) | Thin root scripts, implementations in `scripts/` | Superseded by [0029](0029-windows-operation-with-docker-volumes.md) |
| [0023](0023-obsidian-bloom-accessibility-extensions.md) | Control border and semantic tokens added to the palette | Accepted; its palette and pixel-font rule superseded by [0057](0057-obsidian-bloom-2.md) |
| [0024](0024-selectable-model-profiles.md) | Selectable model profiles with tier defaults | Accepted; its Gemma 4 profiles and defaults superseded by [0045](0045-drop-gemma-4-rocinante-x-default.md), its default image profile by [0051](0051-noobai-default-image-profile.md); its image profiles amended by [0104](0104-the-style-of-a-character-and-its-image-model.md); its rule that the app downloads nothing amended by [0107](0107-download-models-from-the-app.md) |
| [0025](0025-prompt-templates-per-model-family.md) | Prompt templates per model family over the native generate API | Accepted |
| [0026](0026-two-pass-image-rendering.md) | Two-pass image rendering with core ComfyUI nodes | Accepted |
| [0027](0027-hardware-tiers-after-ram-upgrade.md) | Hardware tiers after the reference machine's RAM upgrade | Accepted; its default text profiles superseded by [0045](0045-drop-gemma-4-rocinante-x-default.md) |
| [0028](0028-koboldcpp-pin-v1-124-2.md) | Locally built runtime images, with KoboldCpp pinned to v1.124.2 | Accepted |
| [0029](0029-windows-operation-with-docker-volumes.md) | Operation from Windows, with live data and models in Docker volumes | Accepted; its export, which kept every copy, amended by [0102](0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md); its download service amended by [0107](0107-download-models-from-the-app.md) |
| [0030](0030-koboldcpp-efficiency-levers.md) | KoboldCpp efficiency levers measured in P02 | Accepted |
| [0031](0031-stable-prefix-dynamic-context-and-anchor.md) | Stable prompt prefix, dynamic context and a per-reply anchor | Accepted |
| [0032](0032-model-independent-reply-normalization.md) | Reply normalization, length bands and identity checks independent of the model | Accepted; its checks extended by [0076](0076-a-recorded-check-for-replies-in-person.md) |
| [0033](0033-card-fields-for-a-model-independent-voice.md) | Card fields for a model-independent voice | Accepted |
| [0034](0034-character-consistency-protocol-and-verified-profiles.md) | Consistency protocol and verified profiles | Accepted |
| [0035](0035-structured-visual-identity-and-wardrobe.md) | Structured visual identity, wardrobe and tag vocabulary | Accepted; its prompt order superseded in part by [0050](0050-solo-after-the-subject-tag.md) |
| [0036](0036-structured-image-scenes-and-measured-levers.md) | Structured image scenes, sizes, captions and measured image levers | Accepted |
| [0037](0037-content-guard-rules-for-character-text.md) | Content guard rules for character text, with the character's own past allowed | Accepted |
| [0038](0038-vram-hold-in-the-orchestrator-wait-in-the-backend.md) | The orchestrator holds a load back for VRAM, the backend ends the job | Accepted |
| [0039](0039-scheduling-clocks-batches-and-stops.md) | Scheduling clocks, image batches, preemption and cancellation in the worker | Accepted; its cancellation of a new image version amended by [0091](0091-stopping-a-reply-or-a-drawing-from-the-chat.md) |
| [0040](0040-load-failures-launch-levels-and-timed-recovery.md) | Load failures in the state document, launch levels in the backend, timed recovery | Accepted |
| [0041](0041-shutdown-drain-and-stored-lifecycle-events.md) | Shutdown drain through the database, lifecycle events copied at each new GPU state | Accepted |
| [0042](0042-profile-reload-as-a-queued-job-and-name-only-registration.md) | Profile reload as a queued maintenance job, the tier read by the backend, name-only registration | Accepted |
| [0043](0043-windowed-message-list-without-cdk-virtual-scroll.md) | A windowed message list of our own instead of the CDK virtual scroll | Accepted; the reach of its find bar amended by [0087](0087-the-find-bar-searches-the-whole-chat.md) |
| [0044](0044-accept-certifi-pillow-and-tslib-licenses.md) | Accept certifi (MPL-2.0), pillow (MIT-CMU) and tslib (0BSD) | Accepted |
| [0045](0045-drop-gemma-4-rocinante-x-default.md) | Drop the Gemma 4 profiles, Rocinante X 12B the default on every tier | Accepted |
| [0046](0046-test-only-orchestrator-for-the-gpu-level.md) | A test-only orchestrator drives the gpu level's real runtimes | Accepted |
| [0047](0047-character-card-import-and-export.md) | Character Card V1, V2 and V3 import and export, with the Lyrveil card embedded | Superseded by [0073](0073-the-character-picture-replaces-character-cards.md) |
| [0048](0048-user-personas.md) | User personas, one per conversation | Accepted, planned for 1.1 (P11); its shared memory extended by [0079](0079-chats-that-share-their-memories.md) |
| [0049](0049-worlds-and-lore-entries.md) | Worlds and lore entries activated by keywords | Accepted, planned for 1.1 (P12) |
| [0050](0050-solo-after-the-subject-tag.md) | `solo` after the subject tag of every image prompt | Accepted |
| [0051](0051-noobai-default-image-profile.md) | NoobAI-XL 1.1 as the default image profile | Accepted |
| [0052](0052-hand-error-tags-in-the-noobai-negative.md) | `extra digits, fewer digits` in the NoobAI negative | Accepted |
| [0053](0053-lan-access-with-a-pairing-key.md) | Opt-in access from the home network with a pairing key | Accepted; amended by [0093](0093-https-on-the-home-network.md) (HTTPS) |
| [0054](0054-photos-asked-for-in-words.md) | Photos are asked for in words, and the chat holds only ordinary messages | Accepted |
| [0055](0055-prompts-follow-the-loaded-text-profile.md) | Prompts follow the format of the loaded text profile | Accepted |
| [0056](0056-start-the-orchestrator-and-write-the-image-launch-file.md) | `start.cmd` starts the orchestrator, and the backend writes the image launch file | Accepted |
| [0057](0057-obsidian-bloom-2.md) | Obsidian Bloom 2: the mockup's palette, Inter, Lucide icons and WhatsApp's structure on phones | Accepted, delivered (P13.1 to P13.12); the proactive controls it left out added by [0086](0086-proactive-settings-in-the-api-and-the-screens.md), the search on the server added by [0087](0087-the-find-bar-searches-the-whole-chat.md) |
| [0058](0058-showcase-screenshots-from-real-models.md) | README screenshots from the real models, on a separate data volume | Accepted, delivered (P14.2) |
| [0059](0059-italian-and-english-interface.md) | The interface in Italian and English | Accepted, delivered (P14.1) |
| [0060](0060-one-anime-house-style.md) | One anime house style for every image | Accepted; for the anime characters since [0104](0104-the-style-of-a-character-and-its-image-model.md), a photograph has the words of [0105](0105-the-words-of-a-photograph.md); no word for a young look since [0115](0115-no-word-for-a-young-look-in-any-picture.md) |
| [0061](0061-real-time-on-by-default.md) | Real time on by default, with a switch to turn it off | Accepted |
| [0062](0062-content-policy-in-two-mirrored-files.md) | The content policy in two mirrored files: what is forbidden, what is allowed or always added | Accepted; its image lists amended by [0103](0103-nothing-switches-off-an-image-safeguard.md) |
| [0063](0063-definitive-deletion-and-debug-mode.md) | Deleting a chat or a character is definitive and leaves no trace; a per-chat debug mode, off by default | Accepted; its debug texts amended by [0075](0075-the-debug-mode-keeps-the-phone-rule.md) |
| [0065](0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md) | Photo requests read in the user's language, and new characters in the interface language | Accepted; its Italian-only lists amended by [0099](0099-the-written-language-is-told-and-the-user-decides.md) |
| [0066](0066-an-avatar-drawn-for-every-import-without-one.md) | An avatar drawn for every import that brings none | Accepted |
| [0067](0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md) | Keep the CUDA kernel cache of the text runtime, and SmartCache for a gemma4 custom profile | Accepted |
| [0068](0068-the-character-writes-from-the-phone.md) | The character writes from the phone, never in the same place as the user | Accepted; its rule extended by [0074](0074-the-phone-rule-outlasts-the-chat.md) |
| [0069](0069-asking-to-see-is-asking-for-a-photo.md) | Asking to see is asking for a photo: the view rule of the image request detector | Accepted |
| [0070](0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md) | A photo keeps the place and clothes of the chat: the scene reads the caption and the previous photo | Accepted |
| [0071](0071-a-photo-shows-what-was-asked.md) | A photo shows what was asked: its subject (the character, with others, others, no people) and its detail | Accepted; its tags in a photograph are those of [0105](0105-the-words-of-a-photograph.md) |
| [0072](0072-hands-seen-by-the-character-and-toes-in-the-feet.md) | The hands seen by the character, the toes in the feet, `bad feet` in the NoobAI negative | Accepted; its tags in a photograph are those of [0105](0105-the-words-of-a-photograph.md) |
| [0073](0073-the-character-picture-replaces-character-cards.md) | The character picture replaces the Character Cards | Accepted |
| [0074](0074-the-phone-rule-outlasts-the-chat.md) | The phone rule outranks the memories, the summary and the earlier messages, and covers the gestures the user writes | Accepted |
| [0075](0075-the-debug-mode-keeps-the-phone-rule.md) | The debug mode says yes to everything, by message: it keeps the phone rule | Accepted |
| [0076](0076-a-recorded-check-for-replies-in-person.md) | A recorded check, V14, for replies that act as if the two were together, with an adaptive note | Accepted; amended by [0084](0084-the-check-for-replies-in-person-reads-lei.md) |
| [0077](0077-the-old-story-in-the-prompt-of-long-chats.md) | A prompt takes one summary of each level first, so the rollups of a long chat reach the model | Accepted |
| [0078](0078-a-memory-shows-the-day-it-was-said.md) | A memory that says "domani" shows the day it was said | Accepted |
| [0079](0079-chats-that-share-their-memories.md) | The chats of one character and persona that opt in read each other's memories, and a fact they all hold enters the prompt once | Accepted |
| [0080](0080-the-user-settles-a-contradiction.md) | The user says which memories of a contradiction are true, one, some or all, in one request | Accepted |
| [0081](0081-a-proposal-changes-one-card-field.md) | A memory that changes the character is a proposal; the user applies it to one field of the card, or refuses it | Accepted |
| [0082](0082-the-character-knows-its-looks.md) | The character knows its looks: the Italian texts of the Aspetto tab in block 2 | Accepted |
| [0083](0083-a-reply-knows-the-last-photo.md) | A reply knows the place (one hour) and the clothes (six hours) of the last photo of the character | Accepted |
| [0084](0084-the-check-for-replies-in-person-reads-lei.md) | The recorded check V14 also reads the courtesy forms, for a character that says "lei" | Accepted |
| [0085](0085-an-automatic-protocol-for-long-memory-and-phone-chats.md) | An automatic protocol over a chat of 336 or 1,008 messages scores the long memory and the phone rule | Accepted |
| [0086](0086-proactive-settings-in-the-api-and-the-screens.md) | The proactive settings in the API and the screens; a switch-off forgets the events that wait | Accepted |
| [0087](0087-the-find-bar-searches-the-whole-chat.md) | The find bar searches the whole chat on the server, and the page loads back to the match | Accepted |
| [0088](0088-the-user-chooses-the-image-profile.md) | The user chooses the image profile and the quality, and a job keeps the ones it started with | Accepted; one image profile for each style since [0104](0104-the-style-of-a-character-and-its-image-model.md) |
| [0089](0089-backups-from-the-data-page.md) | The **Dati** page lists the backups and starts one, behind one lock with the daily backup; restoring stays a command | Accepted |
| [0090](0090-group-conversations.md) | Group conversations of two or three characters: one prompt for each member over a shared transcript, with memories kept apart | Accepted for building; T-QLT-11 decides whether it stays |
| [0091](0091-stopping-a-reply-or-a-drawing-from-the-chat.md) | A message names the job that produces it, so the chat can stop it; a stopped new version gives the earlier one back | Accepted; its rule for work without a GPU amended by [0094](0094-voice-notes-in-the-chat.md) |
| [0092](0092-voice-messages-with-two-local-speech-models.md) | Voice messages with two local speech models on the CPU | Accepted; its service holds a third model, which reads a picture, since [0116](0116-the-look-of-a-character-from-a-picture.md) |
| [0093](0093-https-on-the-home-network.md) | HTTPS on the home network, with a certificate made on this computer | Accepted |
| [0094](0094-voice-notes-in-the-chat.md) | Voice notes in the chat: a text message with a sound, a reply that waits for the transcripts of its chat, and a second worker for speech | Accepted |
| [0095](0095-one-voice-for-each-character-and-replies-by-voice.md) | One voice for each character, proposed once by rules and changed only by the user; replies by voice as a written text with a sound that can only be added | Accepted; its habits amended by [0114](0114-a-voice-message-asked-for-in-words.md) |
| [0096](0096-no-message-is-forgotten-in-silence.md) | A chat that goes quiet is read after 15 minutes; a message that the last prompt left out gets a summary at once | Accepted |
| [0097](0097-a-short-profile-of-the-user.md) | A short profile of the user, chosen by code from the sure memories, closes the stable text of every prompt | Accepted |
| [0098](0098-the-users-own-words-beside-a-memory.md) | The best recalled memories bring the user's own words, with their day, from messages that the history no longer holds | Accepted |
| [0099](0099-the-written-language-is-told-and-the-user-decides.md) | The chat tells that the user writes in another language than the one it is set to, and the user decides; English lists for photo requests | Accepted |
| [0100](0100-several-messages-in-a-row-get-one-reply.md) | Several messages in a row get one reply, with no fixed wait: a message joins the reply before it while that reply has shown nothing | Accepted; amended by [0094](0094-voice-notes-in-the-chat.md) |
| [0101](0101-a-new-version-of-a-reply-can-have-a-direction.md) | A new version of a reply can have a direction, ready or in the user's words: one line of its anchor, stored with the version and read by no other prompt | Accepted |
| [0102](0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md) | No migration without a backup of the same data; the Windows folder keeps the newest 14 copies | Accepted |
| [0103](0103-nothing-switches-off-an-image-safeguard.md) | Nothing switches off an image safeguard: a lowest CFG, no nudity from a card or a scene, words no negative may hold, a check of requests and of stored prompts | Accepted |
| [0104](0104-the-style-of-a-character-and-its-image-model.md) | The user chooses the style of a character, anime or realistic, and each style has its image model | Accepted |
| [0105](0105-the-words-of-a-photograph.md) | The words of a photograph: the age as a number, clothes always said, its own house style, negative and sampler values; the likeness of a real person is refused | Accepted; its list of words for a young look holds for every picture since [0115](0115-no-word-for-a-young-look-in-any-picture.md) |
| [0106](0106-a-blind-comparison-decides-the-default-image-models.md) | A blind comparison of its two models decides the default image model of each style, by a rule fixed before anybody looks | Accepted |
| [0107](0107-download-models-from-the-app.md) | The app downloads a model through a container of its own, with one lock for the app and the command | Accepted |
| [0108](0108-the-second-image-model-of-each-style.md) | The second image model of each style draws in one pass, with a graph and a prompt of its own; a stored prompt is drawn only by a model of its architecture | Accepted |
| [0109](0109-a-portrait-before-the-character-is-saved.md) | A portrait before the character is saved: drawn from the card in the form with a fixed scene, private to its job, an avatar once the character is saved and gone after a day otherwise | Accepted |
| [0110](0110-tags-that-follow-the-written-look.md) | Tags that follow the written look: when the translation runs, what it leaves to the user, and how a save keeps it | Accepted; a portrait carries tags too since [0109](0109-a-portrait-before-the-character-is-saved.md) |
| [0111](0111-accept-the-licenses-of-numpy-and-sherpa-onnx.md) | The licenses of numpy and sherpa_onnx are accepted in the speech service | Accepted |
| [0113](0113-recording-a-voice-message-in-the-browser.md) | One tap records with free hands; the microphone is on only while the page shows it, and what was said is always kept | Accepted |
| [0114](0114-a-voice-message-asked-for-in-words.md) | A voice message asked for in words: word lists read the request, and every habit but `never` obeys | Accepted |
| [0115](0115-no-word-for-a-young-look-in-any-picture.md) | No word for a young look in a picture of any image model, and nobody loses clothes by it | Accepted |
| [0116](0116-the-look-of-a-character-from-a-picture.md) | The look of a character from a picture: a small model on the processor reads words, never the face, and nothing is kept | Accepted |
| [0117](0117-a-photo-that-the-character-offers.md) | A photo that the character offers: when the question is asked, what closes an offer, and what the character knows of it | Accepted |
| [0118](0118-worlds-and-scenarios-together.md) | Worlds and scenarios used together: an archived world is not read, the chat list has a filter by world, worlds are chosen with the chat, and the text model proposes entries and scenarios | Accepted |
| [0119](0119-a-character-that-starts-from-a-character-card.md) | A Character Card of another application is the starting point of a new character, never an import; a card of a minor is refused in any language | Accepted |
| [0120](0120-larger-groups.md) | Groups of up to six: two answer at a time, one answer between characters, who is added remembers nothing of before | Accepted |
| [0121](0121-sound-effects.md) | Five short sounds made in the browser from recipes, silent over a voice message, with a switch for each browser | Accepted |
