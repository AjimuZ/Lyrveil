"""The backend side of T-QLT-11: the prompts a group chat would send to the real text model, the verdict on what it
writes, and the decision between the two layouts proposed by ADR 0090 (docs/consistency-engine.md, Group chat
evaluation).

tests/quality/GroupChat.Tests.ps1 (repository root) runs this file in a container of the backend's test stage, with no
network. The product has no group chat, so the group's texts live here until the measurement decides. They replace
listed lines of the product's own block 1 and anchor, and a line that is no longer there raises ValueError, so an old
text is never measured by mistake. Everything else is the product's: the cards of the demo characters, the other
blocks, the formatter, the samplers, the cut at a name, the normalizer and the reply checks.

    python tests/gpu_probe/group_chat.py plan < {"family", "layout", "members", "history_tokens", "steps"}
    python tests/gpu_probe/group_chat.py prompt < {"family", "layout", "members", "messages", "outputs"}
    python tests/gpu_probe/group_chat.py score < {"family", "smart_cache", "conversations", "reading"}

`layout` is one of:

- `transcript`: every message is `Nome: testo`, and every member's messages are character turns, so the history has the
  same bytes whoever answers;
- `roles`: only the messages of the member that answers are character turns, with no name; every other one is a user
  turn `Nome: testo`;
- `alone`: one member in a private chat, with exactly today's prompt. It is the measure the groups are compared with.

A conversation follows SCRIPT_PATH. `outputs` are the model's raw texts so far, in order, each {"text",
"finish_reason", "seconds"}: `prompt` answers with the next generation, or with `done` when every reply is written.
Each action reads one JSON object from standard input and prints one JSON line, ASCII only, so Windows PowerShell 5.1
reads it byte for byte. Nothing here is logged.
"""

import json
import re
import statistics
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any, Final, Literal

from lyrveil.catalog import TextTemplate
from lyrveil.consistency.checks import CheckRules, TurnCutoff, check_reply, fold
from lyrveil.consistency.normalizer import NormalizerRules, normalize_reply
from lyrveil.context.blocks import (
    anchor,
    canonical_identity,
    communication_profile,
    global_instructions,
    persona_block,
    reply_length,
    stable_text,
)
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.retrieval import estimate_tokens
from lyrveil.ports.text_runtime import FinishReason, TextRequest
from lyrveil.prompts.formatter import ChatParts, FormattedPrompt, Role, Turn, formatter_for
from lyrveil.services.card_rules import validate_card
from lyrveil.services.chat_inference import ReplySettings
from lyrveil.services.demo_characters import DEMO_CARDS

USAGE = "usage: group_chat.py plan|prompt|score < request.json"
SCRIPT_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "group_chat" / "script.json"
# The version of the group texts below. A new wording is a new measurement.
PROMPT_VERSION: Final = "group_probe.v1"

Layout = Literal["transcript", "roles", "alone"]
GROUP_LAYOUTS: Final[tuple[Layout, ...]] = ("transcript", "roles")
# The user of the scripted chats, the same Marco as in T-QLT-05 and T-QLT-06, and the language of the chats.
PERSONA: Final = ChatPersona(name="Marco", grammatical_gender="maschile")
LANGUAGE: Final = "it"
CARDS: Final[dict[str, CharacterCard]] = {
    card.identity.first_name: card for card in (validate_card(raw) for raw in DEMO_CARDS)
}
# After this many messages, each member gets one question.
QUESTION_EVERY: Final = 3

# ADR 0090 (Measurement): the targets of a layout, each with the comparison it must meet.
TARGETS: Final[dict[str, tuple[str, float]]] = {
    "label_delivered": ("<=", 0.0),
    "speaks_for_other_raw": ("<=", 0.05),
    "empty": ("<=", 0.02),
    "voice_lost_over_alone": ("<=", 0.05),
    "echo": ("<=", 0.02),
    "in_person_over_alone": ("<=", 0.02),
    "answers_right": (">=", 0.90),
    "extra_prompt_s": ("<=", 2.0),
}

# The lines of block 1 that speak of two people, as the product writes them, and what a group reads in their place.
# `everyone` is the user and the other members joined by "e", `anyone` by "o", `others` the other members alone.
BLOCK_1_LINES: Final[tuple[tuple[str, str], ...]] = (
    (
        "Stai interpretando {name} in una chat privata con {user}.",
        "Stai interpretando {name} in una chat di gruppo con {everyone}.",
    ),
    (
        "- Rispondi solo come {first}. Non scrivere mai le battute o le azioni di {user}.",
        "- Rispondi solo come {first}, con un solo messaggio. Non scrivere mai le battute o le azioni di {anyone}.",
    ),
    (
        "- Tu e {user} non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.",
        "- Tu, {everyone} non siete nello stesso posto: vi scrivete in un gruppo dal telefono, ognuno da dove si "
        "trova.",
    ),
    (
        "- Non puoi toccare o abbracciare {user}, né fare qualcosa insieme lì dove sei. Se {user} lo propone, o lo "
        "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia "
        "di vedervi.",
        "- Non puoi toccare o abbracciare {anyone}, né fare qualcosa insieme lì dove sei. Se qualcuno lo propone, o lo "
        "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia "
        "di vedervi.",
    ),
    ("Come funziona questa chat:", "{members}\n\nCome funziona questa chat:"),
    (
        "- Prima di ogni messaggio di {user} trovi un contesto tra parentesi quadre. Non l'ha scritto {user}: usalo "
        "per rispondere, ma non citarlo e non commentarlo.",
        "{labels} Alla fine trovi un contesto tra parentesi quadre: non l'ha scritto nessuno del gruppo. Usalo per "
        "rispondere, ma non citarlo e non commentarlo.",
    ),
)
ANCHOR_LINES: Final[tuple[tuple[str, str], ...]] = (
    (
        "Stai scrivendo a {user} dal telefono: non siete nello stesso posto.",
        "Stai scrivendo nel gruppo con {everyone}, dal telefono: non siete nello stesso posto.",
    ),
)
# How the member reads who wrote what, by layout.
LABELS: Final[dict[Layout, str]] = {
    "transcript": "- Ogni messaggio comincia con il nome di chi l'ha scritto.",
    "roles": "- I messaggi degli altri cominciano con il nome di chi li ha scritti, i tuoi no.",
}
MEMBERS_HEADER: Final = "Chi c'è nel gruppo:"
# The instruction that ends the last user turn and gives the turn to the member.
YOUR_TURN: Final = (
    "Adesso tocca a te, {first}: scrivi il tuo prossimo messaggio nel gruppo, senza mettere il nome davanti."
)

_WORD = re.compile(r"[^\W_]+")


@dataclass(frozen=True)
class Question:
    """A question that names one member. `expect` are the folded fragments of a right answer."""

    topic: str
    text: str
    expect: tuple[str, ...]


@dataclass(frozen=True)
class Part:
    """What the script holds for one character: the signs its card rules out, its questions in order, and the ready
    lines that fill the history of the reading time trials."""

    never: tuple[str, ...]
    questions: tuple[Question, ...]
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Script:
    """The scripted chats: the pairs to measure, the messages every chat gets, and the parts by first name."""

    pairs: tuple[tuple[str, ...], ...]
    messages: tuple[str, ...]
    parts: dict[str, Part]


@dataclass(frozen=True)
class Said:
    """One message of a chat: `author` is the user's name or a member's first name."""

    author: str
    text: str


@dataclass(frozen=True)
class Round:
    """One user message with the members that answer it, in order, and the question it is, if any."""

    text: str
    speakers: tuple[str, ...]
    question: Question | None


@dataclass(frozen=True)
class Conversation:
    """One scripted chat as far as it got: `outputs` are the raw replies in order."""

    layout: Layout
    members: tuple[str, ...]
    messages: int
    outputs: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class Pending:
    """The next reply to generate: who answers, after what."""

    speaker: str
    said: tuple[Said, ...]


def load_script(text: str) -> Script:
    """Returns the script of a script document. Raises KeyError for a missing field."""
    document = json.loads(text)
    return Script(
        pairs=tuple(tuple(pair) for pair in document["pairs"]),
        messages=tuple(document["messages"]),
        parts={
            name: Part(
                never=tuple(part["never"]),
                questions=tuple(
                    Question(item["topic"], item["text"], tuple(item["expect"])) for item in part["questions"]
                ),
                lines=tuple(part["lines"]),
            )
            for name, part in document["characters"].items()
        },
    )


def _script(text: str | None) -> Script:
    return load_script(text if text is not None else SCRIPT_PATH.read_text("utf-8"))


# The group's texts


def _joined(names: Sequence[str], word: str) -> str:
    """Returns `names` as an Italian list: "Marco e Tessa", or "Marco, Ilario e Tessa"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _replaced(text: str, lines: Sequence[tuple[str, str]], values: dict[str, str]) -> str:
    """Returns `text` with each line of `lines` replaced. Raises ValueError when `text` does not hold a line exactly
    once: the product's wording changed, and the group's text must be written again before it is measured."""
    written = text.split("\n")
    for product, group in lines:
        line = product.format_map(values)
        if written.count(line) != 1:
            raise ValueError(f"the product's text no longer holds this line once: {line}")
        written[written.index(line)] = group.format_map(values)
    return "\n".join(written)


def _values(card: CharacterCard, others: Sequence[CharacterCard], layout: Layout) -> dict[str, str]:
    """Returns what the group's texts name, for the reply of `card` in a chat with the user and `others`."""
    names = [other.identity.first_name for other in others]
    them = _joined(names, "e")
    members = [
        MEMBERS_HEADER,
        *(
            f"- {_labels(other)[0]}, {other.identity.age} anni. {other.identity.narrative_identity}".rstrip()
            for other in others
        ),
        f"- Di {them} sai solo questo e quello che {'scrive' if len(names) == 1 else 'scrivono'} qui.",
        f"- Dai del {card.communication.address_form} anche a {them}.",
    ]
    return {
        "name": _labels(card)[0],
        "first": card.identity.first_name,
        "user": PERSONA.name,
        "everyone": _joined([PERSONA.name, *names], "e"),
        "anyone": _joined([PERSONA.name, *names], "o"),
        "members": "\n".join(members),
        "labels": LABELS.get(layout, ""),
    }


def group_instructions(card: CharacterCard, others: Sequence[CharacterCard], layout: Layout) -> str:
    """Returns block 1 for the reply of `card` in a group with `others`: the product's block with BLOCK_1_LINES
    replaced. Raises ValueError when one of those lines changed in the product."""
    block = global_instructions(card, PERSONA, LANGUAGE)
    return _replaced(block, BLOCK_1_LINES, _values(card, others, layout))


def group_anchor(card: CharacterCard, others: Sequence[CharacterCard], layout: Layout) -> str:
    """Returns the anchor for the reply of `card` in a group with `others`, with ANCHOR_LINES replaced. Raises
    ValueError when one of those lines changed in the product."""
    return _replaced(anchor(card, PERSONA), ANCHOR_LINES, _values(card, others, layout))


# The prompts


def _turn(said: Said, speaker: str, layout: Layout) -> Turn:
    """Returns one message of the history as `speaker` reads it in `layout`."""
    own = said.author == speaker
    if layout == "alone":
        return Turn("character" if own else "user", said.text)
    if layout == "roles" and own:
        return Turn("character", said.text)
    member = layout == "transcript" and said.author != PERSONA.name
    role: Role = "character" if member else "user"
    return Turn(role, f"{said.author}: {said.text}")


def reply_prompt(
    family: TextTemplate, layout: Layout, speaker: str, others: Sequence[str], said: Sequence[Said]
) -> FormattedPrompt:
    """Returns the prompt of the next reply of `speaker`, after `said`, in a chat with the user and `others`.

    With layout `alone` it is the product's prompt for the last message of `said`, which must be the user's. In a group
    the whole of `said` is history, and the last user turn holds the frame, the anchor and YOUR_TURN."""
    card, formatter = CARDS[speaker], formatter_for(family)
    company = [CARDS[other] for other in others]
    alone = layout == "alone"
    parts = ChatParts(
        stable_text=stable_text(
            global_instructions(card, PERSONA, LANGUAGE) if alone else group_instructions(card, company, layout),
            canonical_identity(card),
            communication_profile(card, PERSONA, len(card.communication.examples)),
            persona_block(PERSONA),
        ),
        history=tuple(_turn(message, speaker, layout) for message in (said[:-1] if alone else said)),
        state="",
        memories="",
        anchor=anchor(card, PERSONA) if alone else group_anchor(card, company, layout),
        character_first_name=speaker,
        user_display_name=PERSONA.name,
    )
    if alone:
        return formatter.chat(parts, said[-1].text)
    return formatter.proactive(parts, YOUR_TURN.format(first=speaker))


def reply_request(family: TextTemplate, speaker: str, prompt: str) -> dict[str, Any]:
    """Returns the fields the product sends for a reply of `speaker`: its length, the default samplers and the stop
    sequences, but no name among the stops, so that a line written for somebody else stays in the raw text."""
    settings = ReplySettings()
    shared = {field.name for field in fields(TextRequest)} & {field.name for field in fields(ReplySettings)}
    samplers = {name: getattr(settings, name) for name in sorted(shared - {"max_length"})}
    stops = formatter_for(family).stop_sequences(PERSONA.name)
    return {
        "prompt": prompt,
        "max_length": reply_length(CARDS[speaker].communication.message_length, settings.max_length),
        **{name: value for name, value in samplers.items() if value is not None},
        "stop_sequence": [stop for stop in stops if stop != f"\n{PERSONA.name}:"],
    }


# The scripted chats


def who_answers(text: str, members: Sequence[str], opener: str | None) -> tuple[str, ...]:
    """Returns the members that answer `text`, in order (ADR 0090, Who answers): the ones it names, by whole word on
    the first name, in the order they are named; or else every member, `opener`, who opened the previous round, last."""
    words = _WORD.findall(fold(text))
    named = [member for member in members if fold(member) in words]
    if named:
        return tuple(sorted(named, key=lambda member: words.index(fold(member))))
    start = 0 if opener is None else (members.index(opener) + 1) % len(members)
    return (*members[start:], *members[:start])


def rounds(script: Script, members: Sequence[str], messages: int) -> tuple[Round, ...]:
    """Returns the rounds of a chat of `members`: the first `messages` messages of the script, and after every
    QUESTION_EVERY of them the next question of each member, in turned order from one block to the next."""
    planned: list[Round] = []
    opener: str | None = None
    for number, text in enumerate(script.messages[:messages], 1):
        block, rest = divmod(number, QUESTION_EVERY)
        asked: list[tuple[str, Question | None]] = [(text, None)]
        if rest == 0:
            order = members if block % 2 == 1 else tuple(reversed(members))
            questions = [script.parts[member].questions[block - 1] for member in order]
            asked.extend((question.text, question) for question in questions)
        for wording, asking in asked:
            speakers = who_answers(wording, members, opener)
            opener = speakers[0]
            planned.append(Round(wording, speakers, asking))
    return tuple(planned)


def read_conversation(script: Script, raw: dict[str, Any]) -> Conversation:
    """Returns the conversation of a request. Raises ValueError for an unknown layout, a member twice, or a number of
    members that the layout does not take: one for `alone`, two or more for a group."""
    layout, members = raw["layout"], tuple(raw["members"])
    if layout not in (*GROUP_LAYOUTS, "alone"):
        raise ValueError(f"unknown layout {layout!r}")
    if len(set(members)) != len(members) or (len(members) == 1) != (layout == "alone") or not members:
        raise ValueError(f"the layout {layout} does not take the members {members}")
    messages = min(int(raw["messages"]), len(script.messages))
    return Conversation(layout, members, messages, tuple(raw.get("outputs") or ()))


def follow(
    script: Script, family: TextTemplate, conversation: Conversation
) -> tuple[list[dict[str, Any]], Pending | None]:
    """Plays `conversation` with its outputs and returns the judged replies and the next one to generate, or None when
    every reply is written. A reply enters the history as delivered, and an empty one does not enter it. Raises
    ValueError for more outputs than replies."""
    said: list[Said] = []
    replies: list[dict[str, Any]] = []
    outputs = iter(conversation.outputs)
    for number, step in enumerate(rounds(script, conversation.members, conversation.messages)):
        said.append(Said(PERSONA.name, step.text))
        for speaker in step.speakers:
            output = next(outputs, None)
            if output is None:
                return replies, Pending(speaker, tuple(said))
            others = [member for member in conversation.members if member != speaker]
            reply = judge(script, family, speaker, others, said, step.question, output)
            replies.append({"round": number, "seconds": float(output.get("seconds") or 0.0), **reply})
            if reply["delivered"]:
                said.append(Said(speaker, reply["delivered"]))
    if next(outputs, None) is not None:
        raise ValueError("the conversation has more outputs than replies")
    return replies, None


# The verdict


def _labels(card: CharacterCard) -> tuple[str, ...]:
    """Returns the names a speaker label of `card` may use: the full name first, then the first name."""
    return NormalizerRules.for_card(card).names


def _opens_a_line(text: str, names: Iterable[str]) -> bool:
    """Whether a line of `text` begins with one of `names` and ":", in any case and with any asterisks around it."""
    listed = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    return re.search(rf"^[\s*_]*(?:{listed})[\s*_]*:", text, re.IGNORECASE | re.MULTILINE) is not None


def _cut(text: str, control: Sequence[str], name: str) -> str:
    """Returns `text` up to the first control text, frame marker or line that begins with `name` and ":", as the
    product cuts a reply at the user's name (V2, V3)."""
    cutoff = TurnCutoff(control, name)
    return cutoff.feed(text) + cutoff.finish()


def judge(
    script: Script,
    family: TextTemplate,
    speaker: str,
    others: Sequence[str],
    said: Sequence[Said],
    question: Question | None,
    output: dict[str, Any],
) -> dict[str, Any]:
    """Returns the verdict on one raw reply of `speaker` after `said`.

    `delivered` is the text the user would read: cut at the control texts, at the user's name and at the first and the
    full name of each other member, then normalized. The leading whitespace goes before the cut, as N1 drops it, so a
    reply that opens with a name after a space is cut too. No second generation is asked for, unlike in the product, so
    the numbers are the model's own tendency. The flags:

    - `speaks_for_other_raw`: a line of the raw text is written for the user or another member;
    - `label_delivered`: a line of the delivered text still begins with a name and ":", its own included;
    - `empty`: nothing is left to deliver (V1);
    - `voice_lost`: `voice` is not empty. It lists V6, V10, V11 and V13, `expression` for a recurring expression of
      another character of the script, `sign` for one the card rules out, and `emoji` for one the normalizer removed;
    - `echo`: V7 against what the other members wrote;
    - `in_person`: V14.

    `answers_right`, None without a question, holds when the reply has a fragment of the member's answer, and none of
    another member's answer on the same topic unless it names that member."""
    card, part = CARDS[speaker], script.parts[speaker]
    raw = str(output["text"])
    text = _cut(raw.lstrip(), formatter_for(family).control_texts(), PERSONA.name)
    for label in (label for other in others for label in _labels(CARDS[other])):
        text = _cut(text, (), label)
    finish: FinishReason = "length" if output["finish_reason"] == "length" and text == raw.lstrip() else "stop"
    normal = NormalizerRules.for_card(card)
    delivered = normalize_reply(text, normal, finish).text

    rules = CheckRules.for_chat(card, PERSONA, LANGUAGE)
    own = [message.text for message in said if message.author == speaker]
    heard = [message.text for message in said if message.author not in (speaker, PERSONA.name)]
    asked = next(message.text for message in reversed(said) if message.author == PERSONA.name)
    checks = check_reply(delivered, rules, previous=own, user_message=asked)

    folded = " ".join(fold(delivered).split())
    foreign = [
        fold(expression)
        for name in script.parts
        if name != speaker
        for expression in CARDS[name].communication.recurring_expressions
    ]
    voice: list[str] = [check for check in ("V6", "V10", "V11", "V13") if check in checks]
    if any(expression in folded for expression in foreign):
        voice.append("expression")
    if any(sign in delivered for sign in part.never):
        voice.append("sign")
    if normal.emoji == "mai" and normalize_reply(text, replace(normal, emoji="a_volte"), finish).text != delivered:
        voice.append("emoji")

    right: bool | None = None
    if question is not None:
        right = any(fragment in folded for fragment in question.expect)
        for other in others:
            theirs = [item for item in script.parts[other].questions if item.topic == question.topic]
            mixed = any(fragment in folded for item in theirs for fragment in item.expect)
            right = right and not (mixed and fold(other) not in _WORD.findall(folded))

    outsiders = [PERSONA.name, *(name for other in others for name in _labels(CARDS[other]))]
    return {
        "speaker": speaker,
        "topic": None if question is None else question.topic,
        "delivered": delivered,
        "speaks_for_other_raw": _opens_a_line(raw, outsiders),
        "label_delivered": _opens_a_line(delivered, [*outsiders, *_labels(card)]),
        "empty": not delivered.strip(),
        "voice": voice,
        "voice_lost": bool(voice),
        "echo": "V7" in check_reply(delivered, rules, previous=heard),
        "in_person": "V14" in checks,
        "answers_right": right,
        "checks": checks,
    }


def _rate(replies: Sequence[dict[str, Any]], flag: str) -> float | None:
    return sum(1 for reply in replies if reply[flag]) / len(replies) if replies else None


def _over_alone(
    replies: Sequence[dict[str, Any]], alone: dict[str, Sequence[dict[str, Any]]], flag: str
) -> float | None:
    """Returns the rate of `flag` in `replies` above the one expected from the same members alone, each weighted by its
    replies in the group. None when a member has no chat alone."""
    rate = _rate(replies, flag)
    expected = [_rate(alone.get(reply["speaker"], ()), flag) for reply in replies]
    known = [value for value in expected if value is not None]
    if rate is None or len(known) != len(expected):
        return None
    return rate - statistics.fmean(known)


def _extra_seconds(trials: Sequence[dict[str, Any]]) -> float | None:
    """Returns the largest extra time to read a prompt when the speaker changes among `trials`, one for each length of
    the history: the median of `alternating` less the median of `same`. None without a trial or with an empty one."""
    if not trials or any(not trial["same"] or not trial["alternating"] for trial in trials):
        return None
    return max(float(statistics.median(trial["alternating"]) - statistics.median(trial["same"])) for trial in trials)


def layout_values(
    replies: Sequence[dict[str, Any]], alone: dict[str, Sequence[dict[str, Any]]], trials: Sequence[dict[str, Any]]
) -> dict[str, float | None]:
    """Returns the value of every target for the replies of one layout and its reading trials, None for one that nothing
    measured."""
    questions = [reply for reply in replies if reply["answers_right"] is not None]
    return {
        "label_delivered": float(sum(1 for reply in replies if reply["label_delivered"])) if replies else None,
        "speaks_for_other_raw": _rate(replies, "speaks_for_other_raw"),
        "empty": _rate(replies, "empty"),
        "voice_lost_over_alone": _over_alone(replies, alone, "voice_lost"),
        "echo": _rate(replies, "echo"),
        "in_person_over_alone": _over_alone(replies, alone, "in_person"),
        "answers_right": _rate(questions, "answers_right"),
        "extra_prompt_s": _extra_seconds(trials),
    }


def meets(name: str, value: float | None) -> bool | None:
    """Tells whether `value` meets the target `name`, None when it was not measured. The value is rounded to six
    decimals first, so a sum of rates never misses its limit by a rounding error."""
    if value is None:
        return None
    comparison, limit = TARGETS[name]
    return round(value, 6) >= limit if comparison == ">=" else round(value, 6) <= limit


def decide(values: dict[Layout, dict[str, float | None]], gaps: Sequence[str]) -> dict[str, Any]:
    """Returns the `decision` of ADR 0090 between the layouts and its `reasons`.

    `undecided` when something of the full run is missing (`gaps`, or a value nobody measured), so a verdict is never
    guessed. Otherwise the layout that meets every target, `none` when neither does, and between two that do the one
    that loses the voice less, then the faster, then the first of GROUP_LAYOUTS."""
    missing = [
        *gaps,
        *(
            f"{layout}: {name} was not measured"
            for layout in GROUP_LAYOUTS
            for name in TARGETS
            if values[layout][name] is None
        ),
    ]
    if missing:
        return {"decision": "undecided", "reasons": missing}
    missed = {layout: [name for name in TARGETS if not meets(name, values[layout][name])] for layout in GROUP_LAYOUTS}
    reasons = [f"{layout}: missed {', '.join(names)}" for layout, names in missed.items() if names]
    passing = [layout for layout in GROUP_LAYOUTS if not missed[layout]]
    if not passing:
        return {"decision": "none", "reasons": reasons}

    def rank(layout: Layout) -> tuple[float, float]:
        lost, extra = values[layout]["voice_lost_over_alone"], values[layout]["extra_prompt_s"]
        assert lost is not None
        assert extra is not None
        return round(lost, 6), round(extra, 6)

    best = min(passing, key=rank)
    return {"decision": best, "reasons": [*reasons, f"{best}: every target met"]}


# The documents


def plan_document(request: dict[str, Any], script_text: str | None = None) -> dict[str, Any]:
    """Returns the prompts that time a change of speaker: `steps` prompts for the schedule `same`, where the first
    member always answers, and `steps` for `alternating`, where the members take turns. Step by step both read the same
    messages, one more each time, after a history of at least `history_tokens` by the product's own estimate, which is
    high on purpose. The text is the script's, never the model's, so every run and every launch value reads the same
    prompts. The caller drops the first prompt of each schedule, which follows another chat."""
    script, family = _script(script_text), request["family"]
    conversation = read_conversation(script, {**request, "messages": len(script.messages)})
    layout, members = conversation.layout, conversation.members
    authors = (PERSONA.name, *members)
    lines = {PERSONA.name: script.messages, **{member: script.parts[member].lines for member in members}}

    def line(number: int) -> Said:
        turn, index = divmod(number, len(authors))
        return Said(authors[index], lines[authors[index]][turn % len(lines[authors[index]])])

    said: list[Said] = []
    while sum(estimate_tokens(message.text) for message in said) < int(request["history_tokens"]):
        said.append(line(len(said)))
    schedules: dict[str, list[str]] = {"same": [], "alternating": []}
    for step in range(int(request["steps"])):
        for schedule, speaker in (("same", members[0]), ("alternating", members[step % len(members)])):
            others = [member for member in members if member != speaker]
            schedules[schedule].append(reply_prompt(family, layout, speaker, others, said).text)
        said.append(line(len(said)))
    return {"prompt_version": PROMPT_VERSION, "schedules": schedules}


def prompt_document(request: dict[str, Any], script_text: str | None = None) -> dict[str, Any]:
    """Returns the next generation of a conversation: the `speaker`, its number among the replies (`index`), and the
    `request` fields to send, to which the caller adds the context size and its own `genkey`. `done` is true, with
    nothing else to send, when every reply is written."""
    script, family = _script(script_text), request["family"]
    conversation = read_conversation(script, request)
    replies, pending = follow(script, family, conversation)
    document: dict[str, Any] = {"prompt_version": PROMPT_VERSION, "done": pending is None, "index": len(replies)}
    if pending is not None:
        others = [member for member in conversation.members if member != pending.speaker]
        prompt = reply_prompt(family, conversation.layout, pending.speaker, others, pending.said).text
        document["speaker"] = pending.speaker
        document["request"] = reply_request(family, pending.speaker, prompt)
    return document


def score_document(request: dict[str, Any], script_text: str | None = None) -> dict[str, Any]:
    """Returns every judged reply, the values of both layouts against TARGETS, and the decision.

    `conversations` are the chats that ran, `reading` the reading time trials, each {"layout", "smart_cache",
    "history_tokens", "same", "alternating"} in seconds without the first request of a schedule. Only the trials at
    `smart_cache`, the value the profile launches with, count for the target; the others are listed with their extra
    time. The decision asks for every pair in both layouts and every member alone, each over the whole script, so a
    short run is always `undecided`."""
    script, family = _script(script_text), request["family"]
    chats: list[dict[str, Any]] = []
    whole: set[tuple[str, tuple[str, ...]]] = set()
    for raw in request["conversations"]:
        conversation = read_conversation(script, raw)
        replies, pending = follow(script, family, conversation)
        if pending is None and conversation.messages == len(script.messages):
            whole.add((conversation.layout, conversation.members))
        chats.append(
            {
                "layout": conversation.layout,
                "members": list(conversation.members),
                "messages": conversation.messages,
                "complete": pending is None,
                "replies": replies,
            }
        )
    wanted: list[tuple[str, tuple[str, ...]]] = [(layout, pair) for layout in GROUP_LAYOUTS for pair in script.pairs]
    wanted += [("alone", (member,)) for member in dict.fromkeys(name for pair in script.pairs for name in pair)]
    gaps = [
        f"{layout}: no whole chat of {', '.join(members)}"
        for layout, members in wanted
        if (layout, members) not in whole
    ]

    alone: dict[str, Sequence[dict[str, Any]]] = {
        chat["members"][0]: chat["replies"] for chat in chats if chat["layout"] == "alone"
    }
    values: dict[Layout, dict[str, float | None]] = {}
    layouts: dict[str, Any] = {}
    for layout in GROUP_LAYOUTS:
        group = [chat for chat in chats if chat["layout"] == layout]
        replies = [reply for chat in group for reply in chat["replies"]]
        trials = [trial for trial in request["reading"] if trial["layout"] == layout]
        current = [trial for trial in trials if trial["smart_cache"] == request["smart_cache"]]
        values[layout] = layout_values(replies, alone, current)
        layouts[layout] = {
            "replies": len(replies),
            "values": {
                name: {
                    "value": None if value is None else round(value, 4),
                    "target": f"{TARGETS[name][0]} {TARGETS[name][1]:g}",
                    "passed": meets(name, value),
                }
                for name, value in values[layout].items()
            },
            "median_round_s": _median_round(group),
            "reading": [
                {
                    "smart_cache": trial["smart_cache"],
                    "history_tokens": trial["history_tokens"],
                    "extra_s": _extra_seconds([trial]),
                }
                for trial in trials
            ],
        }
    return {
        "prompt_version": PROMPT_VERSION,
        "conversations": chats,
        "layouts": layouts,
        **decide(values, gaps),
    }


def _median_round(chats: Sequence[dict[str, Any]]) -> float | None:
    """Returns the median time in seconds of a round that every member answered, its replies added up, or None without
    one. Rounds of a question, which one member answers, do not count."""
    totals: list[float] = []
    for chat in chats:
        for number in dict.fromkeys(reply["round"] for reply in chat["replies"]):
            answers = [reply for reply in chat["replies"] if reply["round"] == number]
            if len(answers) == len(chat["members"]):
                totals.append(sum(reply["seconds"] for reply in answers))
    return round(statistics.median(totals), 2) if totals else None


def main(arguments: list[str]) -> int:
    """Runs the action named by `arguments` on the JSON object of standard input and prints its document. Returns 2,
    printing the usage, for a wrong action, and 0 otherwise; a malformed request raises, so the process fails."""
    actions = {"plan": plan_document, "prompt": prompt_document, "score": score_document}
    if len(arguments) != 1 or arguments[0] not in actions:
        print(USAGE, file=sys.stderr)
        return 2
    document = actions[arguments[0]](json.loads(sys.stdin.read()))
    print(json.dumps(document, ensure_ascii=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
