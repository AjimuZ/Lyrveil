# ADR 0110: Tags that follow the written look

Status: accepted (2026-12-24). Amends: [ADR 0035](0035-structured-visual-identity-and-wardrobe.md), which says what
`visual_profile_translate` writes and which slots a lock protects. This one says when it runs and what it leaves alone.

## Context
- Every image takes the character's look from the English tags of the card. The translation from the Italian text exists
  since P05.3b, but nothing ran it. A character made with the assisted draft, or written by hand without choosing tags,
  was drawn from its subject and age alone: a stranger.
- The user can also choose tags by hand, and a lock protects only what the user thought of locking.
- The Creator keeps a card open for minutes. A translation that ends meanwhile must not be undone by the next save, nor
  undo what the user is writing.
- The history of versions allows five actors. A sixth needs a migration.

## Decision
- **The rule.** Each text of the look (the eight lockable fields and each outfit) keeps a digest of the text its tags
  were made for: the tag record. A field waits for new tags when its text is no longer that one.
  - A locked field never waits. A field whose text did not change keeps its tags, also after a change of another field.
  - Tags that a save changed are the user's choice for the text beside them. An emptied slot stays empty.
  - A look with no tag at all waits for all its unlocked fields. A field that a translation or the user left empty does
    not wait only for that: the model may have found nothing to say.
  - `extra` belongs to no field. It is written again only while it is empty or still what a translation wrote.
  - A character without a record, such as one older than it, keeps the tags it has. Its texts without any tag wait once.
- **Where the record is.** In `character_visual_profiles.prompt_source_hash`, a column made for this and never written. It
  is not part of the card, so it is in no version and in no exported file.
- **Who runs it.**
  - The assisted draft translates its card in the same lease, so the user sees the tags before saving. When the tags are
    refused twice the draft still succeeds and says so (`tags_error`), and `POST /characters/drafts/tags` asks for them
    alone. The result keeps the tag record. The create and the save name the draft that the card comes from
    (`draft_job_id`), so a text that the user rewrote after the draft gets new tags too.
  - A create or a save queues `visual_profile_translate` when a field waits. Its class becomes Background: it starts when
    nobody is chatting and gives way to a reply.
  - An image whose character still waits translates first, in its `prompt` stage, with the text model that is loaded
    already. If that fails, a character that has tags is drawn with them, and one that has none is not drawn.
- **The version.** New tags make a version with actor `proposal` and the summary "Tag inglesi ricavati dall'aspetto". The
  actor already means an automatic source that respects the locks. Tags equal to the stored ones make no version, and
  the character does not move in the list. When the look changed while the model was writing, nothing is stored and the
  new look waits for a translation of its own.
- **A save over newer tags.** `PUT /characters/{id}?base_version=N` says which version the user was editing. Tags that the
  body still holds as version N had them take their stored value.

## Alternatives
- Translate only empty slots. The simplest, but a picture would keep the old hair after the description changed.
- Translate every unlocked slot at each change of the look. It loses the tags chosen by hand, unless the user locks them.
- Refuse a save whose base version is old. The user would lose work because of a job they did not start.
- Translate inside the save. The save would wait for the graphics card.
- An actor of its own. It needs a migration of an append-only table, and the summary says as much.

## Consequences
- The first picture of a character without tags takes one more generation, or two after a refusal. The scene prompt,
  `image_scene.v5`, does not change.
- Imported, demo, duplicated and restored characters are not translated at once. Their first picture does it, or their
  next save. A duplicate takes the record of its source. An imported card has none, so its tags count as right and only
  its texts without any tag wait.
- No version holds its record. A restore follows the record again through the history, so a text that waited in the old
  version waits after the restore too, and does not keep the tags of the text before it.
- Free tags that came with a draft or an import count as the user's, because the save cannot tell who wrote them.
- The vocabulary closes the slots, and the free tags pass the card's own checks, among them the list of what
  [no picture draws](0103-nothing-switches-off-an-image-safeguard.md).
- Tests: unit tests of the rule and of the translation, integration tests of the job, of the save, of the draft and of
  the image, and a component test of the Creator. They were written and have not run.
