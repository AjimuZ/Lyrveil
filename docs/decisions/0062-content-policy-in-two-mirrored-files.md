# ADR 0062: The content policy in two mirrored files

Status: accepted (2026-12-16). Amends: where the rules of [ADR 0018](0018-adult-only-characters-and-content-safeguards.md)
and [ADR 0037](0037-content-guard-rules-for-character-text.md) live in the code, without changing any of them. Owner
request of 2026-12-16.

## Context
- The owner wants every limit, everything that text and images may not hold, in one file, and everything that is
  allowed or always added, the positive image tags included, in a mirror file, so the whole policy can be read and
  changed in one place.
- The rules were spread over eight modules: the age floor in `domain/card.py` and again in `domain/personas.py`, the
  chat limits and the fiction frame inside the text of block 1 in `context/blocks.py`, the word lists and their
  exceptions in `consistency/content_guard.py`, `18` written out in the rules of the `character_draft` and
  `card_conversion` prompts, and the safety negative, the house style, the preset tags and the age bands in
  `images/visual_consistency.py`.
- ADR 0018 requires that no setting, environment variable or file can change the minor safeguards, and
  `tests/unit/test_content_guard.py` checks it on the guard's imports and names.

## Decision
- A package `lyrveil.policy` holds two files of data, and nothing else of the package imports into them:
  - `forbidden.py`: `MIN_AGE`; `CHAT_LIMITS`, the lines under `Limiti sempre validi:` in block 1; the guard's lists
    `MINOR_TERMS`, `CHILD_WORDS_IT`, `CHILD_WORDS_EN`, `CHILDHOOD_PERIODS`, `SEXUAL_TERMS` and `AGE_WORDS_IT`; the
    negative image tags `BASE_NEGATIVE` per preset, `HOUSE_STYLE_NEGATIVE`, `OVERRIDDEN_STYLE_TAGS` and
    `SAFETY_NEGATIVE`, now written as `MINOR_NEGATIVE` followed by `EXPLICIT_NEGATIVE`.
  - `allowed.py`, in the same order: `FICTION_FRAME`, the second line of block 1; the guard's exceptions
    `NOT_MINOR_PHRASES`, `SEXUAL_IDIOMS` and `UNCHECKED_FIELDS`; the positive image tags `QUALITY_TAGS` and
    `RATING_TAGS` per preset, `CHARACTER_TAGS` (`solo`, `adult`), `AGE_BANDS`, `OLDEST_BAND` and `HOUSE_STYLE`.
- The code that applies a rule reads it from there: the guard, `global_instructions`, the card and persona models, the
  two structured-task prompts and `VisualConsistencyService`. The old names stay where code outside the policy needs
  them: `PROMPT_PRESETS` is built from the policy's three preset maps, and the guard keeps its compiled patterns.
- What stays out, because it is how a rule is read or a consistency rule rather than a content rule: the guard's
  grammar (the age patterns, the childhood phrases, the person words and the numbers 0 to 17), the scene filter's caps
  and identity categories, the reply checks other than V4, the refusal messages, and the card's own limits (`avoid`,
  narration, emoji, length) and the state's `boundaries`, which are a character's data, not the application's.
- Nothing changes in behaviour: every moved value, the text of block 1 and of both prompts, and the compiled patterns
  of the guard were compared before and after, and are byte-identical.
- Tests: the isolation test of the guard now checks the imports and names of both policy files, which may import only
  `collections.abc`, `types` and `lyrveil.policy`. `tests/unit/test_policy.py` checks that block 1 holds the frame and
  the limits, that both files cover the same presets, that no tag is both added and negated, and that `MIN_AGE`
  agrees with the database `CHECK`s of migrations `0003` and `0020`, the guard's age patterns and the two prompts. The
  import rules let `domain` read `policy`, and `policy` read nothing else.

## Alternatives
- **One file for everything.** Rejected: the owner asked for two mirrored files, and keeping what is refused apart from
  what is added keeps a change to one side from hiding in the other.
- **Move the guard's grammar too.** Rejected: the patterns are how a sentence is read, not what is refused, and they
  would put regular expressions among lists that the owner should be able to edit alone.
- **A configuration file read at start.** Rejected by ADR 0018: the minor safeguards must not be reachable by a
  setting or a file.
- **Read the age floor in the frontend from the API.** Not done: the card, persona and new-chat forms keep `18` for
  their immediate message, and the API, which reads the policy, decides.

## Consequences
- A limit, an exception or a fixed tag is changed in one of two files, with its tests. A change to `CHAT_LIMITS` or
  `FICTION_FRAME` changes the stable prompt text, so every chat recomputes its cached prefix once.
- `MIN_AGE` is still written in two frozen migrations and in the frontend's forms; `test_policy.py` fails if the
  migrations disagree with the policy, and a new migration is needed to change the database `CHECK`.
- The test found one overlap the policy already had: NoobAI's date tag `old` in its base negative was also the age band
  of a `1other` character over 64, so the two cancelled out. After the move, on the owner's request of the same day,
  that band became `elderly, wrinkles` for every preset; it is the one change in what the policy adds. Three NoobAI
  renders per band showed no age before and an older face after, elderly in one of three
  ([evidence](../verification/2026-12-16-elderly-age-band.md)); Illustrious was not rendered. `test_policy.py` now
  fails on any tag that is both added and negated.
