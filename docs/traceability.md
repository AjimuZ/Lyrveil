# Traceability

Maps each [requirement](requirements.md) group to its design, phase and tests. The phase column says where a group is built, not whether it is: phases P01 to P07 are built and their automated exits passed, P08 waits for its hardware and quality part, and P09 for its acceptance run and the release. A group that needs the real GPU or a real model is not shown to hold until its hardware or quality item in the [roadmap](roadmap.md) runs. The version 1.1 groups R-PSN, R-LOR, AC-23 and AC-24 belong to P11 and P12, whose automated exits passed and whose manual parts are pending. R-CRD-01 to R-CRD-06, AC-21 and AC-22 were retired on 2026-12-17 by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md); their rows stay so that the identifiers still resolve, and they name the retired tests.

| Requirements | Topic | Design | Phase | Tests |
| --- | --- | --- | --- | --- |
| R-PRD-01 to R-PRD-06 | Product | [Architecture](architecture.md), [Frontend](frontend.md) | P01 to P09 | AC-01 to AC-20 |
| R-HW-01 to R-HW-05 | Hardware | [Operations](operations.md#requirements), [ADR 0027](decisions/0027-hardware-tiers-after-ram-upgrade.md), [ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md) | P01 | T-DCK-04, T-DCK-07, T-DCK-08, T-DCK-13, T-GPU-12 |
| R-STK-01 | Frontend stack | [Frontend](frontend.md), [Technology](technology.md#frontend), [ADR 0015](decisions/0015-angular-22-zoneless-signal-forms.md) | P01 | Frontend unit tests, T-QLT-04 |
| R-STK-02 | Backend stack | [Backend](backend.md), [Technology](technology.md#backend-and-orchestrator), [ADR 0009](decisions/0009-synchronous-sqlalchemy.md) | P01 | Backend unit and integration tests |
| R-STK-03 to R-STK-05 | Infrastructure, runtimes | [Operations](operations.md#reference-compose-file), [ADR 0003](decisions/0003-service-topology-and-networks.md), [ADR 0007](decisions/0007-own-runtime-images-pinned.md), [ADR 0028](decisions/0028-koboldcpp-pin-v1-124-2.md) | P01, P02, P05 | T-DCK-01 to T-DCK-05 |
| R-MOD-01 to R-MOD-03 | Text model | [Model catalog](models.md), [Runtime contracts](runtime-contracts.md), [Tuning](gpu-orchestration.md#measuring-and-tuning), [ADR 0030](decisions/0030-koboldcpp-efficiency-levers.md), [ADR 0024](decisions/0024-selectable-model-profiles.md), [ADR 0025](decisions/0025-prompt-templates-per-model-family.md), [ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md) | P02 | T-MOD-01, T-MOD-02, T-MOD-05, T-GPU-02 to T-GPU-04, T-GPU-14 |
| R-MOD-04, R-MOD-05 | Image model | [Model catalog](models.md#image-profiles), [Image generation](image-generation.md#default-parameters) | P05 | T-GPU-06, T-IMG-14, T-QLT-02 |
| R-MOD-06, R-MOD-07 | One active model per kind, adapters | [Backend ports](backend.md#ports), [Model catalog](models.md), [Risks](risks.md) | P02, P05 | Dependency review, T-DCK-10, T-MOD-01 |
| R-MOD-08 | Profile selection and custom files | [Model catalog](models.md#selecting-a-profile), [Security](security.md#model-files), [Frontend](frontend.md#9-model-settings), [API](api.md#jobs-scheduling-notifications-settings-data), [ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md), [Downloads from the app](operations.md#downloads-from-the-app), [ADR 0107](decisions/0107-download-models-from-the-app.md) | P06, P22, P27 | T-MOD-03, T-MOD-04, T-MOD-06, T-MOD-09, T-DCK-14 |
| R-MOD-09 | Quality presets | [Image generation](image-generation.md#default-parameters), [ADR 0026](decisions/0026-two-pass-image-rendering.md), [ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md) | P05, P06, P22 | T-IMG-11, T-IMG-14, T-MOD-06 |
| R-LNG-01 to R-LNG-05 | Italian | [Prompting](prompting.md), [Design text](design-system.md#interface-text), [Frontend](frontend.md#text-and-translation) | P02, P04, P08 | T-QLT-01 |
| R-LNG-06 | Italian image requests | [Image generation](image-generation.md#visual-promptbuilder) | P05 | T-IMG-01, T-IMG-03, T-GPU-06 |
| R-LNG-07 | Long conversation checks | [Quality protocol](prompting.md#italian-quality-protocol), [Consistency protocol](consistency-engine.md#consistency-protocol), [Long-memory and phone-chat protocol](consistency-engine.md#long-memory-and-phone-chat-protocol) | P04, P08, P21 | T-QLT-01, T-QLT-05, T-QLT-09 |
| R-LNG-09 | Interface in Italian and English | [ADR 0059](decisions/0059-italian-and-english-interface.md), [Frontend](frontend.md#text-and-translation) | P14 | T-QLT-08 |
| R-LNG-08 | Grammatical gender | [Card schema](character-system.md#card-schema), [Corrected checks](consistency-engine.md#corrected), [ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md) | P03, P04 | T-CHR-14, T-CON-08, T-QLT-05 |
| R-MSG-01 to R-MSG-03 | Chat list | [Frontend screen 1](frontend.md#1-conversation-list), [API](api.md#conversations) | P02, P07 | T-MSG-01, T-MSG-10, T-MSG-11 |
| R-MSG-04 to R-MSG-07 | Conversation | [Frontend screen 2](frontend.md#2-conversation), [API](api.md#messages), [Data model](data-model.md#messages) | P02, P05, P07, P22 | T-MSG-02 to T-MSG-09, T-MSG-13 to T-MSG-15 |
| R-MSG-08 | Images as messages | [Image persistence](image-generation.md#persistence) | P05 | T-IMG-06 to T-IMG-08 |
| R-MSG-09 to R-MSG-11 | Independent conversations | [Data model](data-model.md#conversations), [Memory](memory-engine.md#retrieval-contract), [Consistency](consistency-engine.md) | P03, P04, P21 | T-MSG-09, T-CON-02, T-CON-03, T-MEM-15, T-MEM-24 |
| R-MSG-12 | Chats of one world | [ADR 0118](decisions/0118-worlds-and-scenarios-together.md), [Frontend screen 1](frontend.md#1-conversation-list), [API](api.md#conversations) | P31 | T-MSG-23, T-MSG-24 |
| R-CHR-01 to R-CHR-06 | Card | [Character system](character-system.md#card-schema), [Frontend screen 3](frontend.md#3-character-creator), [ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md), [ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md) | P03 | T-CHR-01 to T-CHR-04, T-CHR-07, T-CHR-13, T-CHR-14 |
| R-CHR-07, R-CHR-08 | Assisted creation | [Character system](character-system.md#assisted-creation) | P03 | T-CHR-10, T-GPU-05 |
| R-CHR-09, R-CHR-10 | Avatars | [Character system](character-system.md#avatars-and-images) | P03, P05 | T-CHR-11, T-CHR-12 |
| R-CHR-11, R-CHR-12 | Exchange | [Format](character-system.md#exchange-format), [ADR 0021](decisions/0021-character-format-and-card-v2.md), [ADR 0047](decisions/0047-character-card-import-and-export.md), [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) | P03, P10, P20 | T-CHR-05, T-CHR-06, T-CHR-15 |
| R-CHR-13 | Character picture | [The character picture](character-system.md#the-character-picture), [API](api.md#characters), [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) | P20 | T-CHR-15 |
| R-CHR-14, R-CHR-15 | A character from a few words | [Character system](character-system.md#assisted-creation) | P28 | T-CHR-17 to T-CHR-21 |
| R-CHR-16 | The look from a picture | [Character system](character-system.md), [Speech service](runtime-contracts.md#speech-service), [ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md) | P29 | T-MOD-11, T-CHR-23 to T-CHR-25 |
| R-CHR-17 | A character from a Character Card | [ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md) | P32 | T-CHR-26 to T-CHR-30 |
| R-MEM-01 to R-MEM-09 | Layers | [Memory layers](memory-engine.md#memory-layers), [ADR 0012](decisions/0012-memory-provenance-and-history.md), [ADR 0079](decisions/0079-chats-that-share-their-memories.md) | P04, P21 | T-MEM-15, T-MEM-18, T-MEM-24, T-MEM-25, T-CON-04, T-CON-12 |
| R-MEM-10 to R-MEM-14 | Extraction | [Pipeline](memory-engine.md#extraction-pipeline), [ADR 0013](decisions/0013-structured-output-grammar-and-validation.md) | P04 | T-MEM-01 to T-MEM-04, T-MEM-14 |
| R-MEM-15 to R-MEM-17 | Retrieval | [Retrieval](memory-engine.md#retrieval), [ADR 0011](decisions/0011-memory-retrieval-fts5-without-embeddings.md) | P04, P21 | T-MEM-05 to T-MEM-07, T-MEM-22, T-QLT-09 |
| R-MEM-18 to R-MEM-20 | Contradictions | [Contradictions](memory-engine.md#contradictions), [ADR 0080](decisions/0080-the-user-settles-a-contradiction.md) | P04, P21 | T-MEM-10 to T-MEM-13, T-MEM-26, T-QLT-09 |
| R-MEM-21 to R-MEM-23 | Summaries | [Summaries](memory-engine.md#progressive-summaries) | P04, P21 | T-MEM-16, T-MEM-17, T-QLT-09 |
| R-MEM-24 to R-MEM-27 | Context | [Context composition](memory-engine.md#context-composition) | P04 | T-MEM-21 |
| R-CON-01 to R-CON-06 | Consistency rules | [Rules](consistency-engine.md#rules-and-enforcement) | P04, P05 | T-CON-01 to T-CON-11 |
| R-CON-07 to R-CON-09 | State manager | [State manager](consistency-engine.md#character-state-manager) | P04 | T-CON-03, T-CON-06, T-MEM-23 |
| R-CON-10 | Versioning | [Versioning](consistency-engine.md#versioning), [ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md) | P03, P21 | T-CHR-03, T-CHR-08, T-CHR-09, T-MEM-27, T-CON-12 |
| R-CON-11, R-CON-12 | Consistency on every profile | [Prompt format](prompting.md#prompt-format), [Reply normalization](consistency-engine.md#reply-normalization), [Consistency protocol](consistency-engine.md#consistency-protocol), [Extraction evaluation](consistency-engine.md#extraction-evaluation), ADRs [0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md), [0032](decisions/0032-model-independent-reply-normalization.md) and [0034](decisions/0034-character-consistency-protocol-and-verified-profiles.md) | P02, P04, P08, P21 | T-MOD-05, T-CON-09 to T-CON-11, T-QLT-05, T-QLT-06, T-QLT-09, T-QLT-10 |
| R-STU-01 | Memory Studio | [Frontend screen 5](frontend.md#5-character-memory-studio), [API](api.md#memory) | P04, P21 | T-MEM-08, T-MEM-11, T-MEM-26, T-CON-12 |
| R-STU-02 | No recreation | [Tombstones](memory-engine.md#deletion-and-tombstones) | P04 | T-MEM-09 |
| R-STU-03 | Invalidation | [Invalidation](memory-engine.md#invalidation-after-message-changes) | P04 | T-MEM-19, T-MEM-20 |
| R-STU-04 | Diagnostics | [Data model](data-model.md#prompt_assemblies), [API](api.md#messages) | P04, P25 | T-MEM-21, T-MSG-21 |
| R-IMG-01 to R-IMG-04 | Modes | [Modes](image-generation.md#modes), [ADR 0117](decisions/0117-a-photo-that-the-character-offers.md) | P05, P30 | T-IMG-03, T-IMG-07, T-IMG-13, T-IMG-28 to T-IMG-30 |
| R-IMG-05 to R-IMG-08 | Prompt and consistency | [PromptBuilder](image-generation.md#visual-promptbuilder), [Consistency](image-generation.md#visual-consistency) | P05 | T-IMG-01, T-IMG-02, T-IMG-15, T-CON-07, T-QLT-02, T-QLT-07 |
| R-IMG-09, R-IMG-10 | Persistence | [Persistence](image-generation.md#persistence) | P05, P22 | T-IMG-06, T-IMG-08, T-MOD-06 |
| R-IMG-11 to R-IMG-13 | Identity independent of the text model | [Final prompt](image-generation.md#final-prompt), [Sanitizer](image-generation.md#sanitizer), [Caption](image-generation.md#caption), [ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md), [ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md) | P05 | T-IMG-15 to T-IMG-18, T-QLT-07 |
| R-IMG-14, R-IMG-15 | Realistic characters | [Image generation](image-generation.md) | P26 | T-IMG-21 to T-IMG-26, T-CHR-16, T-QLT-12 |
| R-GPU-01 to R-GPU-04 | Exclusive GPU | [State machine](gpu-orchestration.md#state-machine), [18 steps](gpu-orchestration.md#the-18-steps-of-an-image-request), [ADR 0005](decisions/0005-exclusive-gpu-by-container-lifecycle.md) | P01, P06 | T-ORC-01, T-ORC-02, T-IMG-04, T-GPU-07 |
| R-GPU-05 | Reliability | [Leases](gpu-orchestration.md#leases-and-the-global-lock), [Scheduling](gpu-orchestration.md#scheduling-rules), [Recovery](gpu-orchestration.md#recovery), [ADR 0010](decisions/0010-job-queue-and-scheduling-policy.md) | P06 | T-ORC-03 to T-ORC-12, T-GPU-10, T-GPU-11 |
| R-GPU-06, R-GPU-07 | Release, external programs | [Verification](gpu-orchestration.md#verifying-gpu-release) | P06 | T-ORC-04, T-ORC-05, T-GPU-09 |
| R-GPU-08 | No `down` | [Operations](operations.md#scripts), [ADR 0005](decisions/0005-exclusive-gpu-by-container-lifecycle.md) | P06 | T-GPU-07 |
| R-GPU-09, R-GPU-10 | Concurrency | [Scheduling](gpu-orchestration.md#selection) | P06 | T-ORC-12, T-ORC-13, T-MSG-09, T-GPU-08 |
| R-SCH-01 to R-SCH-04 | Proactive | [Scheduler](scheduler.md), [ADR 0020](decisions/0020-proactive-messages-default-off.md), [ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md) | P07 | T-SCH-01, T-SCH-02, T-SCH-04, T-SCH-05, T-SCH-08, T-SCH-09 |
| R-SCH-05 | Time context | [Time context](scheduler.md#time-context) | P07 | T-SCH-07 |
| R-SCH-06, R-SCH-07 | Missed events | [Missed events](scheduler.md#missed-events) | P07 | T-SCH-03 |
| R-SCH-08 | Real time | [Time context](scheduler.md#time-context), [ADR 0061](decisions/0061-real-time-on-by-default.md) | P15 | T-SCH-07 |
| R-UI-01 to R-UI-04 | Style | [Design system](design-system.md), [ADR 0057](decisions/0057-obsidian-bloom-2.md), [ADR 0023](decisions/0023-obsidian-bloom-accessibility-extensions.md) | P08, P13 | Style check (color literals, undeclared and retired tokens, SVG color attributes), strict build (bundled fonts), T-QLT-03 |
| R-UI-05, R-UI-06 | Screens | [Screens](frontend.md#screens), [Shell](frontend.md#shell) | P02 to P08, P13 | T-QLT-03, `resources.spec.mjs` (the status block) |
| R-UI-07, R-UI-08 | Responsive | [Layout](design-system.md#layout), [ADR 0057](decisions/0057-obsidian-bloom-2.md) | P08, P13 | T-QLT-04, `details.spec.mjs`, `phone.spec.mjs` |
| R-UI-09 | Accessibility | [Accessibility](design-system.md#accessibility), [Keyboard](frontend.md#keyboard) | P08 | T-QLT-03 |
| R-BE-01 to R-BE-03 | Modules | [Services](backend.md#services), [Layers](architecture.md#layers) | P01 to P07 | Import-rule test |
| R-BE-04 to R-BE-06 | Schema | [Data model](data-model.md), [Deletion](data-model.md#deletion-policy), [Migrations](data-model.md#migrations) | P01 to P07 | Migration test, T-DCK-04 |
| R-BE-07 | Backup, export, restore | [Backup](operations.md#backup-and-restore), [ADR 0089](decisions/0089-backups-from-the-data-page.md), [ADR 0102](decisions/0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md) | P03, P22, P25 | T-DCK-12, T-DCK-15, T-CHR-05, T-MSG-22, `test_backups.py`, `test_backups_api.py` |
| R-OPS-01, R-OPS-02 | Services | [Components](architecture.md#components), [Compose](operations.md#reference-compose-file) | P01 | T-DCK-05 |
| R-OPS-03, R-OPS-04 | Docker security | [Docker socket](security.md#docker-socket), [ADR 0006](decisions/0006-docker-socket-confined-to-orchestrator.md) | P01 | T-ORC-07, T-ORC-10, T-DCK-09 |
| R-OPS-05 to R-OPS-07 | Scripts | [Scripts](operations.md#scripts), [ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md) | P01 | T-DCK-01 to T-DCK-07, T-DCK-13 |
| R-OPS-08 | Model download | [Download](operations.md#model-downloads) | P01 | T-DCK-11 |
| R-PUB-01 to R-PUB-03, R-PUB-09 | Repository | [Publishing](publishing.md#never-commit), `.gitignore`, `.dockerignore` | P00, P09 | [Documentation checks](verification/2026-11-01-documentation.md), audit |
| R-PUB-04 | Licenses | [Licensing](licensing.md), [ADR 0002](decisions/0002-license-apache-2.md) | P00, P09 | Audit |
| R-PUB-05, R-PUB-06 | README, demo data | [README](../README.md), [Demo characters](character-system.md#demo-characters) | P00, P08 | Audit |
| R-PUB-07, R-PUB-08 | Git process | [Publishing](publishing.md), [CONTRIBUTING](../CONTRIBUTING.md#commits) | All | Audit |
| R-TST-01 to R-TST-08 | Tests | [Testing](testing.md) | All | The catalog itself |
| R-ENG-01 to R-ENG-04 | Delivery | [Roadmap](roadmap.md), [CONTRIBUTING](../CONTRIBUTING.md), [ADRs](decisions/README.md) | All | Review |
| R-SAF-01 to R-SAF-03 | Content safeguards | [Security](security.md#content-safeguards), [ADR 0018](decisions/0018-adult-only-characters-and-content-safeguards.md) | P03, P05, P29 | T-CHR-02, T-CHR-22, T-SEC-07, T-IMG-01, T-IMG-27 |
| R-SAF-04, R-SAF-06 | Simulation, wellbeing | [Prompting](prompting.md#block-1-global-instructions), [Interface text](design-system.md#interface-text) | P02, P08 | T-QLT-01 |
| R-SAF-05 | No pressure | [Scheduler safety](scheduler.md#safety) | P07 | T-SCH-05, T-QLT-01 |
| R-CRD-01, R-CRD-02 | Retired by ADR 0073: card import and source | [Character cards](character-system.md#character-cards), [ADR 0047](decisions/0047-character-card-import-and-export.md), [Data model](data-model.md#version-11-tables-planned) | P10 | T-CRD-01, T-CRD-02 |
| R-CRD-03, R-CRD-04 | Retired by ADR 0073: reviewed draft, age, safeguards | [Character cards](character-system.md#character-cards), [Security](security.md#version-11-inputs-planned), [ADR 0037](decisions/0037-content-guard-rules-for-character-text.md) | P10 | T-CRD-03 to T-CRD-06, T-CRD-09 |
| R-CRD-05 | Retired by ADR 0073: card export and round trip | [Character cards](character-system.md#character-cards), [API](api.md#character-cards-removed) | P10 | T-CRD-07, T-CRD-08 |
| R-CRD-06 | Retired by ADR 0073: greetings and lorebook | [Character cards](character-system.md#character-cards), [ADR 0049](decisions/0049-worlds-and-lore-entries.md) | P10, P12 | T-CRD-03, T-LOR-05 |
| R-PSN-01, R-PSN-04 | Personas | [ADR 0048](decisions/0048-user-personas.md), [Frontend](frontend.md#12-personas) | P11 | T-PSN-01, T-PSN-02, T-PSN-06 |
| R-PSN-02, R-PSN-03 | Persona per conversation, knowledge | [ADR 0048](decisions/0048-user-personas.md), [Prompting](prompting.md#blocks-10-to-12), [Memory](memory-engine.md#shared-memory) | P11, P21 | T-PSN-03 to T-PSN-05, T-PSN-07 |
| R-LOR-01, R-LOR-02 | Lore books, entries and links | [ADR 0049](decisions/0049-worlds-and-lore-entries.md), [Data model](data-model.md#version-11-tables-planned), [Frontend](frontend.md#11-worlds-and-lore-partly-built) | P12 | T-LOR-02, T-LOR-04, T-LOR-07 |
| R-LOR-03, R-LOR-04 | Activation, budget, prefix, diagnostics | [Prompting](prompting.md#blocks-10-to-12), [Context composition](memory-engine.md#planned-for-version-11) | P12 | T-LOR-01, T-LOR-03, T-LOR-06, T-QLT-05 |
| R-LOR-05 | Lorebook exchange | [ADR 0049](decisions/0049-worlds-and-lore-entries.md), [API](api.md#lore-planned) | P12, P22 | T-LOR-05, T-LOR-08, T-LOR-09 |
| R-LOR-06 to R-LOR-08 | Worlds and scenarios together | [ADR 0118](decisions/0118-worlds-and-scenarios-together.md) | P31 | T-LOR-10 to T-LOR-17 |
| R-VOC-01 | Recording, HTTPS on the home network | [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md) | P24 | T-VOC-01, T-VOC-12 |
| R-VOC-02, R-VOC-05 | Transcription on this computer | [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md) | P24 | T-VOC-02 to T-VOC-07 |
| R-VOC-03, R-VOC-04, R-VOC-06 | The voice of a character | [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md), [ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md), [ADR 0114](decisions/0114-a-voice-message-asked-for-in-words.md) | P24 | T-VOC-08 to T-VOC-11, T-VOC-13 |
| R-GRP-01, R-GRP-02 | Who is in a group and who answers | [ADR 0090](decisions/0090-group-conversations.md), [API](api.md#conversations) | P23, P33 | T-GRP-01, T-GRP-05, T-GRP-07 to T-GRP-09, T-GRP-12, T-GRP-13, T-GRP-16, T-GRP-19, T-GRP-21 |
| R-GRP-03, R-GRP-04 | Each character apart | [ADR 0090](decisions/0090-group-conversations.md), [Prompting](prompting.md#groups), [Memory](memory-engine.md#delivered-in-p234), [Frontend](frontend.md#2-conversation), [ADR 0120](decisions/0120-larger-groups.md) | P23, P33 | T-GRP-02 to T-GRP-04, T-GRP-06, T-GRP-07, T-GRP-10, T-GRP-11, T-GRP-17, T-GRP-21, T-QLT-11 |
| R-GRP-05, R-GRP-06 | Who answers, who comes and who leaves | [ADR 0120](decisions/0120-larger-groups.md) | P33 | T-GRP-14, T-GRP-15, T-GRP-17, T-GRP-18, T-GRP-20, T-GRP-21 |
| R-SND-01 to R-SND-03 | Sound effects | [ADR 0121](decisions/0121-sound-effects.md) | P34 | T-SND-01 to T-SND-04 |

## Acceptance criteria

| Criterion | Verified by |
| --- | --- |
| AC-01 to AC-04 | T-DCK-01, T-DCK-11, clean-clone run |
| AC-05, AC-06 | T-CHR-01, T-CHR-13 |
| AC-07 | T-CHR-11, T-CHR-12 |
| AC-08, AC-09 | T-MSG-01 to T-MSG-03, T-QLT-01, T-QLT-05 |
| AC-10 | T-MSG-09, T-CON-01 |
| AC-11 | T-MEM-18, T-CON-02 |
| AC-12 | T-MEM-08 to T-MEM-13 |
| AC-13, AC-14 | T-IMG-07, T-GPU-06 |
| AC-15 | T-IMG-04, T-GPU-07 |
| AC-16 | T-DCK-04, T-CHR-07, T-MEM-18 |
| AC-17 | T-SCH-01 to T-SCH-03, T-SCH-08 |
| AC-18 | T-DCK-08, T-GPU-12 |
| AC-19 | T-ORC-02, T-GPU-07 |
| AC-20 | Pre-publication audit, T-DCK-10 |
| AC-21, AC-22 | Retired by ADR 0073 (were: T-CRD-08, T-CRD-09, a manual run in P10) |
| AC-23 | T-PSN-05, T-PSN-06, manual run in P11 |
| AC-24 | T-LOR-06, T-LOR-07, manual run in P12 |
