"""The record of how a reply was made, the `generation_params_json` of its variant (docs/data-model.md,
`message_variants`): the loaded model, the sampler values sent, the window, the tokens and the times.

Names of settings and numbers only: never a word of a message, of the prompt or of a persona, so the stop sequences,
which name the user, are left out. The one exception is the direction the user gave a new version of the reply (ADR
0101): it is written when the version is queued, the run reads it from there, and the finished record keeps it. A run
that writes a voice message says so there before it begins (ADR 0095), and a reply of a group that no text of the user
called says there why it is written (ADR 0120). Pure: no database and no runtime.
"""

from collections.abc import Mapping
from enum import StrEnum

from lyrveil.catalog import TextTemplate
from lyrveil.domain.messages import Direction
from lyrveil.ports.text_runtime import TextRequest

# The sampler fields of a TextRequest whose value is a number.
SAMPLER_FIELDS = (
    "temperature",
    "top_p",
    "top_k",
    "min_p",
    "rep_pen",
    "rep_pen_range",
    "dry_multiplier",
    "dry_base",
    "dry_allowed_length",
    "dry_penalty_last_n",
)
# The key of the direction, `{"choice": ...}` or `{"text": ...}`.
DIRECTION = "direction"
# The key that a reply meant to be spoken has, always true.
VOICE = "voice"
# The key that says why a member writes, one of Turn, when it is not because a text of the user called it.
TURN = "turn"
# The key of the number that the user's newest message had when the user chose a member whose reply only waited for a
# voice note. It is there until the transcript is: the words of a note sent before the choice did not find that member
# waiting for anything.
CHOSEN_AFTER = "chosen_after"


class Turn(StrEnum):
    """Why a member of a group writes, when it is not only because a text of the user called it (ADR 0120): the `user`
    made it speak, which is written also on a reply that a text had called and that still waits, another `member` asked
    it something, or a voice `note` without its transcript calls everybody for now. The last one is a state of the wait:
    whoever stays when the transcript is there loses it (lyrveil.services.rounds)."""

    USER = "user"
    MEMBER = "member"
    NOTE = "note"


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def direction_record(direction: Direction | None) -> dict[str, object]:
    """Returns the part of the record that holds `direction`, empty when there is none."""
    if direction is None:
        return {}
    return {DIRECTION: {"text": direction.text} if direction.choice is None else {"choice": direction.choice}}


def recorded_direction(record: Mapping[str, object]) -> Direction | None:
    """Returns the direction that `direction_record` wrote in `record`, or None when it holds none."""
    kept = record.get(DIRECTION)
    return Direction(**kept) if isinstance(kept, dict) else None


def voice_record(spoken: bool) -> dict[str, object]:
    """Returns the part of the record that says that the reply is a voice message, empty for a written one."""
    return {VOICE: True} if spoken else {}


def recorded_voice(record: Mapping[str, object]) -> bool:
    """Tells whether `voice_record` marked `record` as a voice message."""
    return record.get(VOICE) is True


def turn_record(turn: Turn | None, chosen_after: int = 0) -> dict[str, object]:
    """Returns the part of the record that says why the member writes, empty when a text of the user called it.
    `chosen_after` is the number of the user's newest message when the user chose a member that only waited for a voice
    note, and 0 in any other case."""
    if turn is None:
        return {}
    return {TURN: turn.value, CHOSEN_AFTER: chosen_after} if chosen_after else {TURN: turn.value}


def recorded_turn(record: Mapping[str, object]) -> Turn | None:
    """Returns what `turn_record` wrote in `record`, or None when it holds nothing."""
    kept = record.get(TURN)
    return Turn(kept) if isinstance(kept, str) else None


def recorded_choice(record: Mapping[str, object]) -> int:
    """Returns the `chosen_after` that `turn_record` wrote in `record`, or 0 when it holds none."""
    kept = record.get(CHOSEN_AFTER)
    return kept if isinstance(kept, int) else 0


def generation_record(
    request: TextRequest,
    *,
    model: str,
    template: TextTemplate,
    prompt_tokens: int,
    reply_tokens: int | None,
    generations: int,
    wait_s: float,
    prompt_s: float,
    writing_s: float,
    total_s: float,
    direction: Direction | None = None,
    spoken: bool = False,
    turn: Turn | None = None,
) -> dict[str, object]:
    """Returns the record of the delivered generation of `request`.

    `model` is the name the runtime reports of the model it has loaded, not of the one chosen for the next start.
    `reply_tokens` counts what the model wrote, before the normalizer, None when the runtime did not count it.
    `generations` counts this one and those that a reply check discarded in the same run.

    The times are written in milliseconds: `wait_s` from the job's queuing to the run, with the queue, the change of
    mode, the load of the model and any failed run; `prompt_s` from the request to the first token, in which the
    runtime reads the prompt; `writing_s` from there to the end; `total_s` the whole run, discarded generations
    included. A sampler value that was not sent is left out, and so are a `direction` that was not given, the mark of
    a `spoken` reply when it was written and the `turn` of a member that a text of the user called.
    """
    sent = {name: getattr(request, name) for name in SAMPLER_FIELDS}
    return {
        "model": model,
        "template": template,
        "context_limit": request.max_context_length,
        "max_length": request.max_length,
        "sampler": {name: value for name, value in sent.items() if value is not None},
        "prompt_tokens": prompt_tokens,
        "reply_tokens": reply_tokens,
        "generations": generations,
        "wait_ms": _ms(wait_s),
        "prompt_ms": _ms(prompt_s),
        "writing_ms": _ms(writing_s),
        "total_ms": _ms(total_s),
        **direction_record(direction),
        **voice_record(spoken),
        **turn_record(turn),
    }
