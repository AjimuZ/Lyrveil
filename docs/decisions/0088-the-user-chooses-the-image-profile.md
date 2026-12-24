# ADR 0088: The user chooses the image profile, and a job keeps the one it started with

Status: accepted (2026-12-24). Completes [ADR 0024](0024-selectable-model-profiles.md) for images. Follows
[ADR 0026](0026-two-pass-image-rendering.md) (**Alta** and **Rapida**) and
[ADR 0051](0051-noobai-default-image-profile.md) (the default profile, which stays).

## Context
- The requirements promise a choice of image model and of quality (R-MOD-08, R-MOD-09). The catalog holds three image
  profiles and a checkpoint can be registered, but every image used `noobai-xl-1.1` at **Alta**, fixed in the code.
- An image job runs in three stages, `prompt`, `render` and `persist`, with a change of the GPU's mode between them.
  Each stage read the settings again. With a choice that can change at any time, one image could get the tags of a
  profile, the checkpoint of another and the name of a third in the gallery.
- ComfyUI loads the checkpoint that each workflow names, so a change needs no restart.

## Decision
- **Modelli AI** offers **Usa** on the image profiles, custom checkpoints included, and **Qualità immagini** with
  **Alta** and **Rapida**. `PATCH /settings/models` stores `images.profile_id` and `images.quality`. A profile whose
  file is missing or of another size is refused, as for text. There is nothing to apply: the next image uses the choice.
- A job reads the settings when its drawing starts, not when it is queued, and saves them in its payload. Its later
  stages, its retries and a restart use the saved ones.
- **Rigenera** draws the stored prompt again, whose tags belong to the profile of the image. So it keeps that profile
  and its quality, whatever is active. When that file is gone it uses the active profile.
- The quality is for every image whose request names none: photos in a chat, avatars and the other images of a
  character. Only the API can name one per request; the form that asked for it was removed by
  [ADR 0054](0054-photos-asked-for-in-words.md).
- When the file of the active profile has disappeared, a new image fails with `MODEL_FILE_MISSING` before any model
  works. The reason names the profile and the command that downloads it. Lyrveil never switches profile by itself
  (ADR 0024).
- A custom checkpoint uses the `illustrious` prompt preset. Its file name follows the one rule of registration
  (`model_files.py`); the workflow builder had a slightly different one, which would have refused some registered files.

## Alternatives
- Fixing the profile when the job is queued. A user who changes profile while a photo waits expects the new one, and a
  file removed meanwhile would fail more often.
- Regenerating with the active profile. The stored prompt has the quality tags and the negative of the other family,
  and the user who presses **Rigenera** wants the same picture with another seed.
- A quality of its own for avatars. One more control for a difference that nobody asked for.
- Asking for a prompt preset when a checkpoint is registered. Possible later; today only text files ask for a format.

## Consequences
- `illustrious-xl-v2.0` looked younger than the character's age band in 5 of 18 comparison images
  ([evidence](../verification/2026-12-09-image-quality-tags.md#noobai-xl-11-against-the-default)). The `adult` tag, the
  age band and the safety negative are the same for every profile, and no choice removes them.
- `generated_images.checkpoint_sha256`, empty until now, holds the catalog's hash, or the one computed at the
  registration.
- An active custom checkpoint cannot be removed from the list, as an active text profile cannot.
- A photo that fails in a chat shows only the general failure text; the avatar tools show the reason.
- The portrait of the Forgia personaggi app ([ADR 0073](0073-the-character-picture-replaces-character-cards.md)) always
  uses the default profile at **Alta**, because the app cannot read the choice. With another choice, an avatar drawn by
  Lyrveil differs from it in model or size too, not only in the scene.
- Not measured: two checkpoints one after the other in the same ComfyUI session. Each profile was measured in a session
  of its own ([evidence](../verification/2026-11-25-gpu-image-profiles.md)).
- Tests: T-MOD-06 and the unit tests of the screen were written and have not run.
