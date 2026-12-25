# ADR 0109: A portrait before the character is saved

Status: accepted (2026-12-25). Extends: [ADR 0110](0110-tags-that-follow-the-written-look.md), whose tag record a
portrait now carries too.

## Context
- The owner wants to make a character from a few words and see its picture at once, and to ask for another when the first
  is not right. Until now a picture needed a saved character: the first look at a face came after the save.
- `generated_images` and `character_assets` need a character. A picture of a card that is only in a form has none, and
  the user may throw it away.
- An avatar job starts with the text model, which writes the scene. Each new portrait would then load the text model
  and the image model again, one after the other.
- The card of a form is private text, and so is what a job remembers of it.

## Decision
- **The job.** `POST /characters/portraits` takes the card as the form holds it, checks it as a save would, and queues an
  `image_request` job without a character. No new kind of job: the queue, the retries, the cancellation and the restart
  stay the ones of every image.
- **The scene is fixed.** It is the close-up of [ADR 0073](0073-the-character-picture-replaces-character-cards.md), with
  the model and the quality the user chose for the style. So the job starts at the drawing, and another portrait costs
  only the drawing. Its seed is always new.
- **Tags.** When a text of the look still waits for its English tags, the job translates it first. The tags stay in the
  job, because the user may be writing in the form meanwhile. The next portrait, a second request and the save name the
  portrait as they name a draft (`draft_job_id`), and the server gives its tags to the card wherever the user did not
  choose others. The translation happens once.
- **Where the picture is.** In the staging folder of its job, where the renderer leaves it. It has no row, so it is in no
  gallery and no export. Backups skip that folder already. The event stream tells its progress and never the picture.
  `GET /media/portraits/{job id}/original` and `/thumbnail` serve it with the headers of the other pictures.
- **Keeping it.** `POST /characters?portrait_job_id=ID` creates the character and then stores the portrait as its avatar,
  with the same row as a generated one. The picture's row, the avatar and the job change in one transaction. If that
  fails, the character is saved without a picture, and the portrait stays.
- **Not keeping it.** `DELETE /characters/portraits/{job id}` removes the picture and the job. One that nobody keeps is
  removed 24 hours after it ended, by a pass at the start of the backend and every hour. A portrait that is kept leaves
  no look and no prompt in its job.

## Alternatives
- Save a hidden character first and draw its avatar. A character that the user never saved would then exist in the lists,
  the versions and the backups, unless every query left it out.
- A table for the portraits. It needs a migration and its own cleanup, for rows that live one day and hold what the job
  holds.
- Let the text model write the scene, as for an avatar. It changes little for a close-up of the face and costs a change
  of model for every portrait.
- Put the tags in the form when the portrait is ready. The browser would have to merge them with what the user wrote
  meanwhile, a rule the server has already.
- Store the avatar in the transaction that creates the character. The files would be written under the lock of the
  database, and a full disk would refuse the character.

## Consequences
- A portrait and a later avatar of the same character can differ in the pose: the first has the fixed scene, the second
  the one that the text model writes.
- A character created while its portrait is still being drawn has no avatar. The portrait goes after a day.
- A portrait that is being drawn when the user discards it stops, and its job goes with the hourly pass.
- Looks and prompts of the last day's portraits are in the database, and so in the backups made that day. The pictures
  are not.
- Tests: T-CHR-18. They were written and have not run.
