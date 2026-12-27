"""The backend side of T-QLT-11: the prompts a group chat would send to the real text model, the verdict on what it
writes, and the decision between the two layouts proposed by ADR 0090, or on a group of three (ADR 0120)
(docs/consistency-engine.md, Group chat evaluation).

tests/quality/GroupChat.Tests.ps1 (repository root) runs this file in a container of the backend's test stage, with no
network. What a group reads is the product's: its block 1 and anchor, the cards of the demo characters, the other
blocks, the formatter, the samplers, the cut at a name, the normalizer and the reply checks. Only the layout `roles`,
which the product does not have, changes one sentence of it, and a sentence that is no longer there raises ValueError,
so an old text is never measured by mistake.

    python tests/gpu_probe/group_chat.py plan < {"family", "layout", "members", "history_tokens", "steps"}
    python tests/gpu_probe/group_chat.py prompt < {"family", "layout", "members", "messages", "outputs"}
    python tests/gpu_probe/group_chat.py score < {"family", "smart_cache", "conversations", "reading", "run"}

`layout` is one of:

- `transcript`: every message is `Nome: testo`, and every member's messages are character turns, so the history has the
  same bytes whoever answers;
- `roles`: only the messages of the member that answers are character turns, with no name; every other one is a user
  turn `Nome: testo`;
- `alone`: one member in a private chat, with exactly today's prompt. It is the measure the groups are compared with.

`run` is `pairs`, the default, which compares the first two layouts on groups of two, or `three`, which measures groups
of three in the layout of the product alone.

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
from lyrveil.context.chat_words import labelled, speakers, your_turn
from lyrveil.context.turn_order import who_answers
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.conversations import GroupReplyMode
from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.retrieval import estimate_tokens
from lyrveil.ports.text_runtime import FinishReason, TextRequest
from lyrveil.prompts.formatter import ChatParts, FormattedPrompt, Role, Turn, formatter_for
from lyrveil.services.card_rules import validate_card
from lyrveil.services.chat_inference import ReplySettings
from lyrveil.services.demo_characters import DEMO_CARDS

USAGE = "usage: group_chat.py plan|prompt|score < request.json"
SCRIPT_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "group_chat" / "script.json"
# The version of the group's texts. A new wording in lyrveil.context.chat_words is a new measurement.
PROMPT_VERSION: Final = "group_probe.v1"

Layout = Literal["transcript", "roles", "alone"]
GROUP_LAYOUTS: Final[tuple[Layout, ...]] = ("transcript", "roles")
Run = Literal["pairs", "three"]
# The layouts that each run measures. Larger groups came after the choice of the layout, so `three` asks only whether
# the one of the product still holds.
RUN_LAYOUTS: Final[dict[Run, tuple[Layout, ...]]] = {"pairs": GROUP_LAYOUTS, "three": ("transcript",)}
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

# The sentence of the product's block 1 that tells the member how to read the transcript, and what the layout `roles`
# says in its place. Every other text of a group is the product's (lyrveil.context.chat_words).
TRANSCRIPT_SENTENCE: Final = "- Ogni messaggio comincia con il nome di chi l'ha scritto. "
ROLES_SENTENCE: Final = "- I messaggi degli altri cominciano con il nome di chi li ha scritti, i tuoi no. "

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
    """The scripted chats: the groups of two and of three to measure, the messages every chat gets, and the parts by
    first name."""

    pairs: tuple[tuple[str, ...], ...]
    threes: tuple[tuple[str, ...], ...]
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
        threes=tuple(tuple(three) for three in document["threes"]),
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


def group_instructions(card: CharacterCard, others: Sequence[CharacterCard], layout: Layout) -> str:
    """Returns block 1 for the reply of `card` in a group with `others`: the product's, where the layout `roles` changes
    TRANSCRIPT_SENTENCE. Raises ValueError when the product no longer holds that sentence once: its wording changed, and
    the other layout's must be written again before it is measured."""
    block = global_instructions(card, PERSONA, LANGUAGE, others)
    if layout != "roles":
        return block
    if block.count(TRANSCRIPT_SENTENCE) != 1:
        raise ValueError(f"the product's text no longer holds this sentence once: {TRANSCRIPT_SENTENCE}")
    return block.replace(TRANSCRIPT_SENTENCE, ROLES_SENTENCE)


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
    return Turn(role, labelled(said.author, said.text))


def reply_prompt(
    family: TextTemplate, layout: Layout, speaker: str, others: Sequence[str], said: Sequence[Said]
) -> FormattedPrompt:
    """Returns the prompt of the next reply of `speaker`, after `said`, in a chat with the user and `others`.

    With layout `alone` it is the product's prompt for the last message of `said`, which must be the user's. In a group
    the whole of `said` is history, and the last user turn holds the frame, the anchor and the turn of the member."""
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
        anchor=anchor(card, PERSONA, company=company),
        character_first_name=speaker,
        user_display_name=PERSONA.name,
    )
    if alone:
        return formatter.chat(parts, said[-1].text)
    return formatter.proactive(parts, your_turn(speaker))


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


def rounds(script: Script, members: Sequence[str], messages: int) -> tuple[Round, ...]:
    """Returns the rounds of a chat of `members`: the first `messages` messages of the script, and after every
    QUESTION_EVERY of them the next question of each member, in turned order from one block to the next.

    Who answers follows the rule that the product takes by itself: everybody in a group of two, and two at a time in a
    larger one. The plan does not depend on the outputs, so a reply that comes out empty counts as written, and no
    member answers another one."""
    planned: list[Round] = []
    opener: str | None = None
    mode: GroupReplyMode = "all" if len(members) <= 2 else "some"
    last_wrote: dict[str, int] = {}
    written = 0
    for number, text in enumerate(script.messages[:messages], 1):
        block, rest = divmod(number, QUESTION_EVERY)
        asked: list[tuple[str, Question | None]] = [(text, None)]
        if rest == 0:
            order = members if block % 2 == 1 else tuple(reversed(members))
            questions = [script.parts[member].questions[block - 1] for member in order]
            asked.extend((question.text, question) for question in questions)
        for wording, asking in asked:
            called = who_answers(
                wording,
                {member: member for member in members},
                opener,
                mode=mode,
                last_wrote=last_wrote,
                language=LANGUAGE,
            )
            opener = called[0]
            for speaker in called:
                written += 1
                last_wrote[speaker] = written
            planned.append(Round(wording, called, asking))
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

    `delivered` is the text the user would read, cut and normalized as the product does it: at the control texts (V2)
    and at the names of the user and of every other member (V3). No second generation is asked for, unlike in the
    product, so the numbers are the model's own tendency. The flags:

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
    outsiders = speakers(PERSONA.name, [CARDS[other] for other in others])
    cutoff = TurnCutoff(formatter_for(family).control_texts(), outsiders)
    text = cutoff.feed(raw) + cutoff.finish()
    finish: FinishReason = "length" if output["finish_reason"] == "length" and cutoff.cut is None else "stop"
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


def decide(
    values: dict[Layout, dict[str, float | None]], gaps: Sequence[str], layouts: Sequence[Layout] = GROUP_LAYOUTS
) -> dict[str, Any]:
    """Returns the `decision` of ADR 0090 between `layouts` and its `reasons`.

    `undecided` when something of the full run is missing (`gaps`, or a value nobody measured), so a verdict is never
    guessed. Otherwise the layout that meets every target, `none` when no one does, and between two that do the one
    that loses the voice less, then the faster, then the first of `layouts`."""
    missing = [
        *gaps,
        *(
            f"{layout}: {name} was not measured"
            for layout in layouts
            for name in TARGETS
            if values[layout][name] is None
        ),
    ]
    if missing:
        return {"decision": "undecided", "reasons": missing}
    missed = {layout: [name for name in TARGETS if not meets(name, values[layout][name])] for layout in layouts}
    reasons = [f"{layout}: missed {', '.join(names)}" for layout, names in missed.items() if names]
    passing = [layout for layout in layouts if not missed[layout]]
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
    """Returns every judged reply, the values of each layout of the `run` against TARGETS, and the decision.

    `conversations` are the chats that ran, `reading` the reading time trials, each {"layout", "smart_cache",
    "history_tokens", "same", "alternating"} in seconds without the first request of a schedule. Only the trials at
    `smart_cache`, the value the profile launches with, count for the target; the others are listed with their extra
    time. The decision asks for every group of the run in each of its layouts and every member alone, each over the
    whole script, so a short run is always `undecided`."""
    script, family = _script(script_text), request["family"]
    run: Run = request.get("run", "pairs")
    measured, groups = RUN_LAYOUTS[run], script.pairs if run == "pairs" else script.threes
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
    wanted: list[tuple[str, tuple[str, ...]]] = [(layout, group) for layout in measured for group in groups]
    wanted += [("alone", (member,)) for member in dict.fromkeys(name for group in groups for name in group)]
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
    for layout in measured:
        played = [chat for chat in chats if chat["layout"] == layout]
        replies = [reply for chat in played for reply in chat["replies"]]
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
            "median_round_s": _median_round(played),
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
        **decide(values, gaps, measured),
    }


def _median_round(chats: Sequence[dict[str, Any]]) -> float | None:
    """Returns the median time in seconds of a round that more than one member answered, its replies added up, or None
    without one. Rounds of a question, which one member answers, do not count."""
    totals: list[float] = []
    for chat in chats:
        for number in dict.fromkeys(reply["round"] for reply in chat["replies"]):
            answers = [reply for reply in chat["replies"] if reply["round"] == number]
            if len(answers) > 1:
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
