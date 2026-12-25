"""The direction of one new version of a reply (ADR 0101; docs/prompting.md, Direction): the line that closes the anchor
of that generation, and the length band it is written in.

The line stands after everything else the anchor says, and only in the prompt of that version: no later prompt, memory
or summary reads it. It is never reduced. The lines are Italian, like every block of the reply prompt, and give the
character no grammatical gender. Pure and deterministic.
"""

from lyrveil.context.blocks import LENGTH_BANDS
from lyrveil.domain.card import MessageLength
from lyrveil.domain.messages import Direction, DirectionChoice

DIRECTION_LINES: dict[DirectionChoice, str] = {
    "shorter": "Questa volta scrivi un messaggio più breve del solito.",
    "longer": "Questa volta scrivi un messaggio più lungo del solito, con qualche dettaglio in più.",
    "sweeter": "Questa volta usa un tono più dolce e affettuoso del solito.",
    "ironic": "Questa volta usa un tono più ironico e scherzoso del solito.",
    "new_topic": "Questa volta cambia argomento: porta il discorso su altro, con naturalezza.",
}
# The user's own words, quoted. `{user}` is the persona's name. The line follows the anchor's reminder of the phone, so
# it repeats that the two write to each other: a request such as "abbracciami" is still answered by message (ADR 0068).
OWN_LINE = (
    "Per questo messaggio {user} ti chiede: «{text}». Segui la richiesta senza nominarla e resta nel personaggio: vi "
    "state scrivendo dal telefono."
)
# The same line for a reply that will be spoken (ADR 0095): the character is not writing then, and the rule is the same.
OWN_SPOKEN_LINE = (
    "Per questo vocale {user} ti chiede: «{text}». Segui la richiesta senza nominarla e resta nel personaggio: lo "
    "mandi dal telefono, e non siete nello stesso posto."
)
# How many bands a choice moves along LENGTH_BANDS, which go from the shortest to the longest.
_BAND_STEPS: dict[DirectionChoice, int] = {"shorter": -1, "longer": 1}


def direction_line(direction: Direction, user: str, *, spoken: bool = False) -> str:
    """Returns the anchor's line for `direction`, naming the persona called `user` in the line of a text. `spoken` tells
    that the version will be a voice message."""
    if direction.choice is not None:
        return DIRECTION_LINES[direction.choice]
    return (OWN_SPOKEN_LINE if spoken else OWN_LINE).format(user=user, text=direction.text)


def directed_length(band: MessageLength, direction: Direction) -> MessageLength:
    """Returns the length band of a version written with `direction`: the one before or after the character's `band` for
    a shorter or a longer reply, `band` itself at either end and for any other direction."""
    step = 0 if direction.choice is None else _BAND_STEPS.get(direction.choice, 0)
    bands = list(LENGTH_BANDS)
    return bands[min(max(bands.index(band) + step, 0), len(bands) - 1)]
