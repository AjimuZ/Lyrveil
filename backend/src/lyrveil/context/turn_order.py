"""Which members of a group answer a message, and in which order (ADR 0090, Who answers). Code decides and never the
model, with no chance in it, so the same chat always gives the same answer."""

import re
from collections.abc import Mapping

from lyrveil.consistency.checks import fold


def called(text: str, members: Mapping[str, str]) -> tuple[str, ...]:
    """Returns the ids of the members that `text` names, once each and in the order in which it names them: whole words,
    in any case and with or without accents. `members` gives the first name of each under its id."""
    by_name = {fold(name): member_id for member_id, name in members.items()}
    if not by_name:
        return ()
    # The longest name first: "Maria Grazia" does not call Maria.
    listed = "|".join(re.escape(name) for name in sorted(by_name, key=len, reverse=True))
    found = re.findall(rf"(?<!\w)(?:{listed})(?!\w)", fold(text))
    return tuple(dict.fromkeys(by_name[name] for name in found))


def who_answers(text: str, members: Mapping[str, str], opener: str | None) -> tuple[str, ...]:
    """Returns the ids of the members that answer `text`, in the order in which they write.

    `members` gives the first name of each member under its id, in the order of the chat. Those that the text calls
    answer in the order in which it names them (`called`). When it names nobody everybody answers once: the members keep
    their order and turn, so that `opener`, the member that opened the round before, comes last and the first word
    changes hands. An `opener` that is None or not a member changes nothing.
    """
    named = called(text, members)
    if named:
        return named
    everybody = tuple(members)
    start = everybody.index(opener) + 1 if opener in everybody else 0
    return (*everybody[start:], *everybody[:start])
