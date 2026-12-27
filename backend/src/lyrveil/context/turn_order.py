"""Which members of a group answer a message, and in which order, and which one answers another member (ADR 0090 and
ADR 0120, Who answers). Code decides and never the model, with no chance in it, so the same chat always gives the same
answer."""

import re
from collections.abc import Collection, Mapping
from types import MappingProxyType

from lyrveil.consistency.checks import fold, split_sentences
from lyrveil.domain.conversations import GroupReplyMode
from lyrveil.memory.request_words import languages_to_read, phrases, sentences, spans

# How many members answer a message that names nobody, in the mode `some`.
SOME = 2
# The words that call every member, those that do so only by themselves, what may stand before both at the start of a
# clause, and what makes them speak of somebody else, in `prompts/<code>/`.
EVERYONE_FILE = "group_everyone.txt"
EVERYONE_ALONE_FILE = "group_everyone_alone.txt"
EVERYONE_OPENERS_FILE = "group_everyone_openers.txt"
EVERYONE_CANCEL_FILE = "group_everyone_cancel.txt"

_NEVER: Mapping[str, int] = MappingProxyType({})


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


def asked(text: str, members: Mapping[str, str], user: str) -> str | None:
    """Returns the id of the member to whom `text`, which another one wrote, asks something: the first that it names in
    a sentence with a question mark. A sentence that also names `user`, by the whole name or by its first word, is a
    question for the user, and what stands between quotation marks is nobody's question. None when it asks nobody.

    `members` gives the first name of every other member under its id. "Have you heard Tessa?" counts as a question to
    Tessa: only the meaning would tell that it is not."""
    yours = {f"user-{place}": name for place, name in enumerate((user, *user.split()[:1])) if name.strip()}
    for sentence in split_sentences(text):
        if "?" not in sentence.masked:
            continue
        # One search for all the names, so that the longest wins also between the user's and a member's.
        named = called(sentence.masked, {**members, **yours})
        if named and yours.keys().isdisjoint(named):
            return named[0]
    return None


def calls_everyone(text: str, language: str | None) -> bool:
    """Tells whether `text` calls every member of a group with a word such as "ragazzi", "a tutti" or "everyone", in
    `language`, the one of the chat, or in any other that has the lists.

    A phrase of the list counts wherever it stands. A single word counts only where its clause opens or closes, as a
    call does, and not right after a word that makes it speak of somebody else ("ho visto i ragazzi"). Neither counts
    inside a phrase that says something else ("gente che urla"). A greeting or a small word such as "ok" leaves
    what follows it at the start of the clause. The words that also tell of everybody in the world, such as "a tutti"
    and "everyone", count only when nothing else is in their clause ("l'ho detto a tutti" calls nobody).
    """
    for code in languages_to_read(language, EVERYONE_FILE):
        listed, alone = phrases(code, EVERYONE_FILE), phrases(code, EVERYONE_ALONE_FILE)
        cancel, openers = phrases(code, EVERYONE_CANCEL_FILE), phrases(code, EVERYONE_OPENERS_FILE)
        for words, clause_starts in sentences(text):
            cancelled = spans(words, cancel)
            for start, end in spans(words, listed | alone):
                if any(first <= start and end <= last for first, last in cancelled):
                    continue
                opens = _opens(words, clause_starts, start, openers)
                closes = end in clause_starts or end == len(words)
                if tuple(words[start:end]) in alone:
                    calls = opens and closes
                else:
                    calls = end - start > 1 or opens or (closes and (words[start - 1],) not in cancel)
                if calls:
                    return True
    return False


def _opens(words: list[str], clause_starts: set[int], start: int, openers: frozenset[tuple[str, ...]]) -> bool:
    """Tells whether words[start] opens its clause, or only phrases of `openers` stand before it there."""
    reached = max(position for position in clause_starts if position <= start)
    greetings = spans(words[:start], openers)
    while reached < start:
        ends = [end for first, end in greetings if first == reached]
        if not ends:
            return False
        reached = max(ends)
    return True


def in_turn(
    members: Mapping[str, str], opener: str | None, mode: GroupReplyMode, last_wrote: Mapping[str, int] = _NEVER
) -> tuple[str, ...]:
    """Returns the ids of all the members, in the order in which they answer a message that names nobody.

    In the mode `all` they keep the order of the chat and turn, so that `opener`, the member that opened the round
    before, comes last and the first word changes hands. An `opener` that is None or not a member changes nothing.

    In the mode `some` the one that wrote last comes first, because the user most likely answers it, then the others
    from the one silent for longest. `last_wrote` gives the number of the last message of each member; one that is not
    there has never written.
    """
    everybody = tuple(members)
    if mode == "all":
        start = everybody.index(opener) + 1 if opener in everybody else 0
        return (*everybody[start:], *everybody[:start])
    writers = [member for member in everybody if member in last_wrote]
    if not writers:
        return everybody
    latest = max(writers, key=last_wrote.__getitem__)
    others = [member for member in everybody if member != latest]
    return (latest, *sorted(others, key=lambda member: last_wrote.get(member, 0)))


def who_answers(
    text: str,
    members: Mapping[str, str],
    opener: str | None,
    *,
    mode: GroupReplyMode = "all",
    last_wrote: Mapping[str, int] = _NEVER,
    waiting: Collection[str] = (),
    language: str | None = None,
) -> tuple[str, ...]:
    """Returns the ids of the members that answer `text`, in the order in which they write.

    `members` gives the first name of each member under its id, in the order of the chat. Those that the text calls
    answer in the order in which it names them (`called`), in every mode. When it names nobody the rule of the chat
    decides, in the order of `in_turn`: in the mode `all` everybody answers once, and in the mode `some` the first SOME,
    or everybody when the text says so (`calls_everyone`). An empty text is a voice note without its transcript, which
    calls everybody because nobody knows yet whom it names.

    `waiting` are the members whose reply the message joins. In the mode `some` they already answer a text that names
    nobody, so it calls nobody else, and only then can the answer be empty.
    """
    named = called(text, members)
    if named:
        return named
    order = in_turn(members, opener, mode, last_wrote)
    if mode == "all" or not text.strip() or calls_everyone(text, language):
        return order
    return () if waiting else order[:SOME]
