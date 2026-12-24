# ADR 0091: Stopping a reply or a drawing from the chat

Status: accepted (2026-12-24). Amends: the cancellation of an `image_request` job in
[ADR 0039](0039-scheduling-clocks-batches-and-stops.md), when the job draws a new version of an image.

## Context
- `POST /jobs/{id}/cancel` exists since P06.3 and no screen called it.
- The chat did not know which job to stop. The answers of a send and of a regeneration carry the job, but after a
  reload, or in a second tab, a placeholder was only a message.
- A cancelled `image_request` lost its message. That is right for a new drawing. For a regeneration the message
  already shows a picture, so stopping the new version would have taken the old one out of the chat.
- A stopped regeneration leaves its empty variant `failed`. Stopping two in a row would have shown the first one.

## Decision
- **A message names its job.** The message document has `job_id`, the queued or running job of a message that is
  `queued` or `streaming`, else null. It is read with the message, never stored in it, and it is in the REST answers
  and in the `message.*` events, so every tab and every reload can stop what it shows.
- **What stays of a stopped reply.** The user's message always stays.

  | Stopped | What the chat shows |
  | --- | --- |
  | A queued reply or a queued drawing | The placeholder leaves the chat |
  | A running reply | The words written so far, as `interrupted`, with **Rigenera** as for any interrupted reply |
  | A running drawing | The placeholder leaves the chat |
  | A new version of a reply, still queued | The version before it |
  | A new version of a drawing, queued or running | The picture before it |

  "Before it" is the newest earlier version that did not fail.
- **One control.** A message with a `job_id` has **Ferma** under its bubble. A drawing that is being saved has none,
  because that stage cannot be stopped. While a running job stops, the control says **Sto fermando…** and does nothing.
- **A race is not an error.** When the route answers `409`, the chat reads its newest page again. The refusal is shown
  only if the message is still being produced. A stop that reaches a reply whose last word is written comes too late: the
  reply is stored, announced and remembered whole, and its job ends `completed`.

## Alternatives
- A route that finds the job of a message. One more call before each stop, and one more moment for the job to end in.
- Keeping the job only from the answer of the send. A reload would leave a placeholder nobody can stop.
- Removing a reply stopped half way. Rejected: the user has read those words, and the reply after them needs them.
- A stop in the composer in place of the send button. Rejected: a reply and a drawing can wait at the same time, and
  the user may write while they do.

## Consequences
- Each message read has one more subquery, only for messages still being produced.
- A reply stopped before its first word stays as an empty interrupted message, as after a restart.
- An avatar draft or an avatar being drawn still has no control: this record is about the chat.
- Tests: the store, the screen, the message route and the cancellation. They were written and have not run.
