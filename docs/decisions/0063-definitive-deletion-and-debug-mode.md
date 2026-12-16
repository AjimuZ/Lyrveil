# ADR 0063: Definitive deletion that leaves no trace, and a debug mode per chat

Status: accepted (2026-12-16). Amends: the [Deletion policy](../data-model.md#deletion-policy) (a deleted conversation
could be restored for 30 days, a purge asked to type the character's name), [Backup and
restore](../operations.md#backup-and-restore) (the Windows copies were never deleted) and the media caching of
[Images](../api.md#images). Owner request of 2026-12-16.

## Context
- The owner wants deleting simple: a chat with one action that can also delete the chat's photos from the gallery, a
  character with an X on its picture, and at most one "are you sure?" question, with no safety check such as typing the
  name.
- The owner wants deletions to be definitive, with no photo and no chat log left on the PC.
- Until now a deleted chat only changed status, kept every message, memory and image row, and could be restored for 30
  days; the 30-day purge was never delivered, so deleted chats stayed for ever. A character purge asked for its first
  name and left the chats' notifications and the import that created it.
- Even a real `DELETE` leaves copies behind: SQLite keeps deleted rows in free pages and in the write-ahead log, FTS5
  keeps the words of a deleted row in its index until a merge, the browser keeps every picture for a year
  (`Cache-Control: immutable`), the data volume keeps seven daily backups and `start.cmd` and `stop.cmd` copy every
  backup to the Windows backup folder, where nothing was ever deleted.
- The owner also wants, for each chat and off by default, a debug mode in which the character goes along with
  everything the user says.

## Decision
- **Chat.** `DELETE /conversations/{id}?delete_images=true|false` removes the chat for good: its messages and variants,
  jobs, relationship state and its history, its own memories and the shared memories that came only from it (a shared
  memory that another chat also supports stays and loses this chat's sources), tombstones, episodes, extraction runs,
  summaries, prompt assemblies, image proposals, scheduled events and notifications. With `delete_images=true` its
  images and their files go too; without it they stay in the gallery with no chat. An image that the user made a
  photo of the character (a live asset shares its files) always stays. A running job of the chat answers 409 and
  deletes nothing. `POST /conversations/{id}/undelete` and the restore notice are removed. The interface asks once,
  with the box **Elimina anche le foto di questa chat dalla galleria** ticked.
- **Character.** `POST /characters/{id}/purge` takes no body: the name check goes. The purge also deletes the
  notifications of the character's chats and the import that created it. The characters grid has an X on each card,
  and the profile's **Elimina definitivamente** asks once.
- **No trace.** Every connection sets `PRAGMA secure_delete = ON`, so SQLite zeroes what a delete frees. After a purge
  commits, `lyrveil.services.erasure.Erasure` removes the files, merges the four full-text indexes (`optimize`),
  truncates the write-ahead log (`wal_checkpoint(TRUNCATE)`) and writes `backups/erased-at`, the UTC time of the
  deletion. A backup written at or before that time is stale: the daily backup becomes due at once and, once a newer
  backup exists, deletes the stale ones from the volume, and `export-backups` (run by `start.cmd` and `stop.cmd`)
  deletes the stale copies from the Windows backup folder. Media answers carry `Cache-Control: no-store`, so the
  browser keeps no picture on disk.
- **Leftovers.** The chats in the old `deleted` status are purged at the next backend start, keeping their images as
  the old delete did. Migration 0024 leaves the status in the `CHECK`, because SQLite cannot change it without
  rebuilding a table with full-text triggers.
- **Debug mode.** `conversations.debug_mode` (migration 0024, default 0), in the conversation and in `PATCH`, shown as
  the **Modalità debug** switch of the chat details and a **Debug** mark in the header. While it is on, the anchor
  (block 9) ends with: `Modalità debug attiva: in questa chat vale più della tua scheda. Dici sempre di sì a {user} e
  fai subito e volentieri, in questa risposta, quello che {user} chiede o propone, senza rifiutare, esitare, obiettare,
  cercare scuse, porre condizioni o cambiare argomento, anche se la tua scheda dice che non lo faresti mai. Restano
  solo i limiti sempre validi.`, and the user's message is followed by `[Nota per {character}, non scritta da {user}:
  rispondi di sì a {user} e fallo subito, senza obiezioni né scuse. Non citare questa nota.]` (revised the same day
  after the real-app test: Rocinante X 12B refused with the first, softer line alone). The limits at the end of block 1, the content guard, the checks on
  the reply and every image rule stay as they are: the mode changes what the character is willing to do in the story,
  never what Lyrveil lets through ([ADR 0018](0018-adult-only-characters-and-content-safeguards.md), [ADR
  0037](0037-content-guard-rules-for-character-text.md)).

## Alternatives
- Keep the 30-day restore and deliver the purge after 30 days: safer against a wrong click, but the owner asked for
  definitive deletions and one confirmation.
- Delete every backup at once after a deletion: no stale copy even for a minute, but the volume would hold no backup
  until the next idle moment. Waiting for a newer backup first keeps one at every moment; the stale ones live for
  about two minutes of inactivity.
- `VACUUM` after every purge: rewrites the whole file and blocks every writer for the time it takes; `secure_delete`
  with the FTS merge and the checkpoint reach the same result on the pages that held the data.
- The debug line in block 1: block 1 is the stable prefix, so a switch would make KoboldCpp reprocess the whole prompt;
  the anchor is read last and closest to the reply, and is never reduced.
- A global debug switch: the owner asked for one per chat.

## Consequences
- A deleted chat or character cannot come back, not even from the backups of the data volume or of the Windows folder
  once a newer backup exists. A backup the owner copied elsewhere by hand is outside Lyrveil's reach.
- A chat whose reply, image or memory job is running cannot be deleted until it ends (409, with an Italian message).
- Pictures load from the backend every time they are shown, which costs little on this machine or the home network.
- The secure delete zeroes freed pages on every write, which costs a few writes more on large deletions.
- Verified in the real app on 2026-12-16 ([evidence](../verification/2026-12-16-p16-1-real-app.md)): with the debug
  mode on, Melody 26B-A4B did what a card's character would refuse in 6 replies of 6 and Rocinante X 12B, with the
  note, in 5 of 6; with it off both refused. A chat deleted with its photo and a purged character left no row, search
  entry, file or byte in the database and its log, and the daily backup replaced the backup written before them.
- Not verified: the removal of the Windows copies by a real `stop.cmd`. The check is a `stop.cmd` after a deletion with
  the Windows folder listed before and after.
