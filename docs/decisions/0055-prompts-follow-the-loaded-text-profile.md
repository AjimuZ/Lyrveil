# ADR 0055: Prompts follow the format of the loaded text profile

Status: accepted (2026-12-10). Supersedes, in part: [ADR 0045](0045-drop-gemma-4-rocinante-x-default.md) (the rule
that every prompt uses the `mistral_v3_tekken` format of the default profile).

## Context
- Since ADR 0045 the backend wrote every prompt in the `mistral_v3_tekken` format, whatever text profile the runtime
  loaded. [Prompting](../prompting.md#sampler-presets) listed this as a gap until prompts follow the active profile.
- A custom profile of another family, such as a Gemma 4 file registered with `gemma4` in **Aggiungi file locale**,
  then got prompts in a format it was not trained on.
- The text runtime loads the profile that its launch file names (`MODEL_PROFILE`). **Applica ora** and a profile
  change rewrite that file.

## Decision
- `ActivePrompting` (`lyrveil.services.active_prompting`) reads the launch file at each job and maps `MODEL_PROFILE`
  to its template family: the catalog's for a catalog profile, the registered family for a custom one. It caches the
  last mapping by profile id.
- Replies, regenerations, proactive messages, image scenes and captions, character drafts, card conversions, memory
  extraction and summaries take their template from it. The services still accept a fixed value, which the tests use.
- A missing launch file or an unknown profile keeps `mistral_v3_tekken`, so a reply never fails for this.
- The sampler values do not change with the profile: the `nemo` and `generic` presets hold the same values.

## Alternatives
- Rebuild the services when a profile is applied: more code in the reload path, and a restart would still be needed
  for profiles changed outside it.
- Read the stored `llm.profile_id` instead of the launch file: between a profile change and **Applica ora** the
  runtime still runs the old model, so the prompts would be in the wrong format for that time.

## Consequences
- A Gemma 4 custom profile gets the `gemma4` format with thinking off, the format its own template uses.
- One small file read per job.
- Every catalog profile keeps its format, so Rocinante replies do not change.
