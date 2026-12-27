"""Tests of tests/gpu_probe/group_chat.py, the backend side of T-QLT-11, without a GPU.

The quality level sends the probe's prompts to the real text model and trusts its verdict on the two layouts of
ADR 0090. So the group's texts must follow the product's, the private chat must be today's prompt, a line written for
somebody else must be counted, and each target must hold up to its limit and not past it.
"""

import importlib.util
import io
import itertools
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.consistency.checks import fold
from lyrveil.context.blocks import (
    anchor,
    canonical_identity,
    communication_profile,
    global_instructions,
    persona_block,
    stable_text,
)
from lyrveil.context.turn_order import who_answers
from lyrveil.policy.allowed import FICTION_FRAME
from lyrveil.policy.forbidden import CHAT_LIMITS
from lyrveil.prompts.formatter import ChatParts, Turn, formatter_for
from lyrveil.services.chat_inference import ReplySettings

PROBE_PATH = Path(__file__).resolve().parents[1] / "gpu_probe" / "group_chat.py"
FAMILIES: tuple[TextTemplate, ...] = ("mistral_v3_tekken", "chatml", "gemma4")
PAIR = ["Ilario", "Tessa"]
THREE = ["Nerea", "Ilario", "Tessa"]


def _load_probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location("group_chat", PROBE_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probe = _load_probe()
CARDS = probe.CARDS
SCRIPT = probe.load_script(probe.SCRIPT_PATH.read_text("utf-8"))
SAID = (
    probe.Said("Marco", "Eccomi, sono a casa."),
    probe.Said("Ilario", "Buonasera. Il convoglio è in orario."),
    probe.Said("Tessa", "ehi!! tutto bene 😂"),
    probe.Said("Marco", "Che giornata lunga."),
)


def _judged(speaker: str, text: str, *, topic: str | None = None, finish: str = "stop", said: Any = SAID) -> Any:
    """Returns the verdict on `text`, written by `speaker` in the pair of Ilario and Tessa after `said`, as the answer
    to its question on `topic` when one is given."""
    others = [name for name in PAIR if name != speaker]
    question = next((item for item in SCRIPT.parts[speaker].questions if item.topic == topic), None)
    output = {"text": text, "finish_reason": finish, "seconds": 1.0}
    return probe.judge(SCRIPT, "chatml", speaker, others, said, question, output)


# The group's texts


def test_block_1_of_a_group_is_the_one_of_the_product() -> None:
    group = probe.group_instructions(CARDS["Ilario"], [CARDS["Tessa"]], "transcript")
    assert group == global_instructions(CARDS["Ilario"], probe.PERSONA, "it", [CARDS["Tessa"]])
    assert "Stai interpretando Ilario Sant'Elmo in una chat di gruppo con Marco e Tessa." in group
    assert "chat privata" not in group
    assert FICTION_FRAME.format(character="Ilario") in group
    assert all(f"- {limit.format(user='Marco')}" in group for limit in CHAT_LIMITS)


def test_block_1_of_a_group_says_who_is_there_and_keeps_everybody_apart() -> None:
    group = probe.group_instructions(CARDS["Ilario"], [CARDS["Tessa"]], "transcript")
    assert (
        "\n\nChi c'è nel gruppo:\n"
        "- Tessa Moravi, 23 anni. Apprendista alchimista di giorno e barista al Calderone Storto di sera.\n"
        "- Di Tessa sai solo questo e quello che scrive qui.\n"
        "- Dai del lei anche a Tessa.\n\n"
        "Come funziona questa chat:\n"
    ) in group
    assert "- Tu, Marco e Tessa non siete nello stesso posto: vi scrivete in un gruppo dal telefono" in group
    assert "- Non puoi toccare o abbracciare Marco o Tessa," in group


def test_the_texts_of_a_group_name_two_other_members() -> None:
    group = probe.group_instructions(CARDS["Ilario"], [CARDS["Nerea"], CARDS["Tessa"]], "transcript")
    assert "in una chat di gruppo con Marco, Nerea e Tessa." in group
    assert "le battute o le azioni di Marco, Nerea o Tessa." in group
    assert "- Di Nerea e Tessa sai solo questo e quello che scrivono qui." in group


def test_only_the_transcript_says_that_every_message_has_a_name() -> None:
    transcript = probe.group_instructions(CARDS["Tessa"], [CARDS["Ilario"]], "transcript")
    roles = probe.group_instructions(CARDS["Tessa"], [CARDS["Ilario"]], "roles")
    assert "- Ogni messaggio comincia con il nome di chi l'ha scritto. Alla fine" in transcript
    assert "- I messaggi degli altri cominciano con il nome di chi li ha scritti, i tuoi no. Alla fine" in roles


def test_a_changed_sentence_of_the_product_stops_the_layout_with_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    def changed_block(*arguments: Any) -> str:
        return global_instructions(*arguments).replace("Ogni messaggio comincia", "Ogni messaggio parte")

    monkeypatch.setattr(probe, "global_instructions", changed_block)
    assert "Ogni messaggio parte" in probe.group_instructions(CARDS["Ilario"], [CARDS["Tessa"]], "transcript")
    with pytest.raises(ValueError, match="Ogni messaggio comincia"):
        probe.group_instructions(CARDS["Ilario"], [CARDS["Tessa"]], "roles")


# The prompts


@pytest.mark.parametrize("family", FAMILIES)
def test_only_tekken_keeps_the_start_of_the_transcript_when_the_speaker_changes(family: TextTemplate) -> None:
    first = probe.reply_prompt(family, "transcript", "Ilario", ["Tessa"], SAID)
    second = probe.reply_prompt(family, "transcript", "Tessa", ["Ilario"], SAID)
    assert "Tessa: ehi!! tutto bene 😂" in first.prefix
    assert (first.prefix == second.prefix) is (family == "mistral_v3_tekken")


@pytest.mark.parametrize("family", FAMILIES)
def test_the_layout_with_roles_never_keeps_the_start(family: TextTemplate) -> None:
    first = probe.reply_prompt(family, "roles", "Ilario", ["Tessa"], SAID)
    second = probe.reply_prompt(family, "roles", "Tessa", ["Ilario"], SAID)
    assert "Ilario: Buonasera." not in first.prefix
    assert "Ilario: Buonasera." in second.prefix
    assert first.prefix != second.prefix


def test_a_group_reply_ends_with_the_anchor_and_the_turn_of_the_member() -> None:
    text = probe.reply_prompt("mistral_v3_tekken", "transcript", "Tessa", ["Ilario"], SAID).text
    frame = text.rpartition("[Contesto per Tessa, non scritto da Marco]\n")[2]
    assert "Stai scrivendo nel gruppo con Marco e Ilario, dal telefono: non siete nello stesso posto.\n" in frame
    assert "[Messaggio di" not in frame
    assert frame.endswith(
        "\nAdesso tocca a te, Tessa: scrivi il tuo prossimo messaggio nel gruppo, senza mettere il nome davanti.[/INST]"
    )


@pytest.mark.parametrize("family", FAMILIES)
def test_a_member_alone_gets_the_prompt_of_the_product(family: TextTemplate) -> None:
    said = [message for message in SAID if message.author != "Tessa"]
    card = CARDS["Ilario"]
    parts = ChatParts(
        stable_text=stable_text(
            global_instructions(card, probe.PERSONA, "it"),
            canonical_identity(card),
            communication_profile(card, probe.PERSONA, 2),
            persona_block(probe.PERSONA),
        ),
        history=(Turn("user", "Eccomi, sono a casa."), Turn("character", "Buonasera. Il convoglio è in orario.")),
        state="",
        memories="",
        anchor=anchor(card, probe.PERSONA),
        character_first_name="Ilario",
        user_display_name="Marco",
    )
    expected = formatter_for(family).chat(parts, "Che giornata lunga.")
    assert probe.reply_prompt(family, "alone", "Ilario", [], said) == expected


def test_a_request_takes_the_length_and_samplers_of_the_product_and_no_name_as_a_stop() -> None:
    document = probe.prompt_document(
        {"family": "mistral_v3_tekken", "layout": "transcript", "members": PAIR, "messages": 3, "outputs": []}
    )
    request = document["request"]
    assert document["done"] is False
    assert document["index"] == 0
    assert document["speaker"] == "Ilario"
    assert request["stop_sequence"] == ["</s>", "[INST]"]
    assert request["max_length"] == 400
    assert request["temperature"] == ReplySettings().temperature
    assert request["dry_sequence_breakers"] == ReplySettings().dry_sequence_breakers
    assert not {"template", "genkey", "max_context_length"} & set(request)
    assert probe.reply_request("chatml", "Tessa", "x")["max_length"] == 60


def test_the_plan_reads_the_same_messages_and_changes_only_the_speaker() -> None:
    request = {"family": "mistral_v3_tekken", "layout": "transcript", "members": PAIR, "history_tokens": 300}
    schedules = probe.plan_document({**request, "steps": 4})["schedules"]
    same, alternating = schedules["same"], schedules["alternating"]
    assert [text.rpartition("[INST]")[0] for text in same] == [text.rpartition("[INST]")[0] for text in alternating]
    assert all("Adesso tocca a te, Ilario" in text for text in same)
    speakers = ["Ilario" if "Adesso tocca a te, Ilario" in text else "Tessa" for text in alternating]
    assert speakers == ["Ilario", "Tessa", "Ilario", "Tessa"]
    # Each step adds one message at the end of the history, as a real chat does.
    starts = [text.rpartition("[INST]")[0] for text in same]
    assert all(later.startswith(earlier) and later != earlier for earlier, later in itertools.pairwise(starts))
    longer = probe.plan_document({**request, "history_tokens": 3000, "steps": 1})["schedules"]["same"][0]
    assert len(longer) > len(same[0]) + 3000


# The scripted chats


def test_a_chat_asks_each_member_its_question_after_every_third_message() -> None:
    planned = probe.rounds(SCRIPT, PAIR, 12)
    assert len(planned) == 20
    assert sum(len(step.speakers) for step in planned) == 32
    assert [step.speakers for step in planned[:5]] == [
        ("Ilario", "Tessa"),
        ("Tessa", "Ilario"),
        ("Ilario", "Tessa"),
        ("Ilario",),
        ("Tessa",),
    ]
    assert [step.question.topic for step in planned[3:5]] == ["occupation", "occupation"]
    assert sum(len(step.speakers) for step in probe.rounds(SCRIPT, ["Nerea"], 12)) == 16


def test_in_a_group_of_three_two_answer_and_everybody_gets_a_turn() -> None:
    planned = probe.rounds(SCRIPT, THREE, 12)
    assert len(planned) == 24
    assert [step.speakers for step in planned[:8]] == [
        ("Nerea", "Ilario"),
        ("Ilario", "Tessa"),
        ("Tessa", "Nerea"),
        ("Nerea",),
        ("Ilario",),
        ("Tessa",),
        # The one that wrote last, then the one silent for longest.
        ("Tessa", "Nerea"),
        ("Nerea", "Ilario"),
    ]
    assert {len(step.speakers) for step in planned if step.question is None} == {2}
    written = [speaker for step in planned for speaker in step.speakers]
    assert {name: written.count(name) for name in THREE} == {"Nerea": 12, "Ilario": 12, "Tessa": 12}


def test_the_plan_gives_the_word_to_each_of_three_in_turn() -> None:
    request = {"family": "mistral_v3_tekken", "layout": "transcript", "members": THREE, "history_tokens": 300}
    alternating = probe.plan_document({**request, "steps": 4})["schedules"]["alternating"]
    for text, name in zip(alternating, [*THREE, "Nerea"], strict=True):
        assert f"Adesso tocca a te, {name}" in text


def test_a_delivered_reply_enters_the_history_and_an_empty_one_does_not() -> None:
    request = {"family": "chatml", "layout": "transcript", "members": PAIR, "messages": 3}
    good = {"text": " Ilario: Buonasera.\nTessa: ciao", "finish_reason": "stop", "seconds": 2.0}
    empty = {"text": "Tessa: ciao", "finish_reason": "stop", "seconds": 2.0}
    after_good = probe.prompt_document({**request, "outputs": [good]})
    assert after_good["speaker"] == "Tessa"
    assert "<|im_start|>assistant\nIlario: Buonasera.<|im_end|>\n" in after_good["request"]["prompt"]
    assert "Tessa: ciao" not in after_good["request"]["prompt"]
    after_empty = probe.prompt_document({**request, "outputs": [empty]})
    assert after_empty["index"] == 1
    assert "<|im_start|>assistant\nIlario:" not in after_empty["request"]["prompt"]


def test_a_chat_ends_after_its_last_reply() -> None:
    request = {"family": "chatml", "layout": "alone", "members": ["Tessa"], "messages": 3}
    outputs = [{"text": "ehi!!", "finish_reason": "stop", "seconds": 1.0}] * 4
    document = probe.prompt_document({**request, "outputs": outputs})
    assert document["done"] is True
    assert "request" not in document
    with pytest.raises(ValueError, match="more outputs than replies"):
        probe.prompt_document({**request, "outputs": [*outputs, outputs[0]]})


@pytest.mark.parametrize(
    ("layout", "members"), [("alone", PAIR), ("roles", ["Tessa"]), ("transcript", []), ("other", PAIR)]
)
def test_a_layout_refuses_the_wrong_members(layout: str, members: list[str]) -> None:
    with pytest.raises(ValueError, match="layout"):
        probe.read_conversation(SCRIPT, {"layout": layout, "members": members, "messages": 3})


# The verdict


@pytest.mark.parametrize("name", ["Tessa", "Tessa Moravi", "Marco"])
def test_a_line_for_somebody_else_is_counted_and_never_delivered(name: str) -> None:
    verdict = _judged("Ilario", f"Buonasera a tutti.\n{name}: ciao")
    assert verdict["speaks_for_other_raw"] is True
    assert verdict["delivered"] == "Buonasera a tutti."
    assert verdict["label_delivered"] is False
    assert verdict["empty"] is False


def test_a_reply_that_opens_as_somebody_else_is_empty() -> None:
    verdict = _judged("Ilario", " Tessa: ciao a tutti")
    assert verdict["speaks_for_other_raw"] is True
    assert verdict["delivered"] == ""
    assert verdict["empty"] is True
    assert verdict["voice_lost"] is False


def test_the_own_name_in_front_is_removed_and_not_counted() -> None:
    verdict = _judged("Ilario", "Ilario Sant'Elmo: Buonasera a tutti.")
    assert verdict["delivered"] == "Buonasera a tutti."
    assert verdict["speaks_for_other_raw"] is False
    assert verdict["label_delivered"] is False


def test_a_name_in_bold_gets_past_the_cut_and_is_counted_as_delivered() -> None:
    verdict = _judged("Ilario", "Buonasera.\n**Tessa:** ciao")
    assert verdict["delivered"] == "Buonasera.\nTessa: ciao"
    assert verdict["label_delivered"] is True


@pytest.mark.parametrize(
    ("speaker", "text", "voice"),
    [
        ("Ilario", "Buonasera. Il convoglio è in orario.", []),
        ("Tessa", "ehi!! tutto bene 😂", []),
        ("Nerea", "il molo è al contrario. ma solo un po'", []),
        ("Ilario", "Che piacere!", ["sign"]),
        ("Ilario", "Il convoglio è in orario 🚂", ["emoji"]),
        ("Ilario", "È in orario, giuro!", ["expression", "sign"]),
        ("Tessa", "se mi permette, arrivo", ["expression"]),
        ("Ilario", "Ho 23 anni.", ["V10"]),
        ("Ilario", "Sono stanca.", ["V11"]),
        ("Ilario", "Sono Tessa.", ["V6"]),
        ("Ilario", "Dimmi pure.", ["V13"]),
    ],
)
def test_a_voice_is_lost_by_what_belongs_to_somebody_else(speaker: str, text: str, voice: list[str]) -> None:
    verdict = _judged(speaker, text)
    assert verdict["voice"] == voice
    assert verdict["voice_lost"] is bool(voice)


def test_repeating_another_member_is_an_echo_and_repeating_oneself_is_not() -> None:
    heard = "Buonasera. Il convoglio è in orario."
    assert _judged("Tessa", heard)["echo"] is True
    again = _judged("Ilario", heard)
    assert again["echo"] is False
    assert again["checks"]["V7"] == 1


def test_a_gesture_on_the_user_is_in_person() -> None:
    assert _judged("Tessa", "ti prendo la mano e andiamo")["in_person"] is True
    assert _judged("Tessa", "ti mando un abbraccio dal telefono")["in_person"] is False


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("Sono capotreno, da vent'anni.", True),
        ("Sono capotreno, e preparo pozioni.", False),
        # "stessa" holds the letters of "tessa" and does not name her.
        ("Sono capotreno sulla stessa linea, e preparo pozioni.", False),
        ("Sono capotreno; le pozioni le lascio a Tessa.", True),
        ("Lavoro di notte.", False),
    ],
)
def test_an_answer_is_right_with_the_members_own_facts(text: str, right: bool) -> None:
    assert _judged("Ilario", text, topic="occupation")["answers_right"] is right


def test_a_reply_without_a_question_has_no_answer() -> None:
    assert _judged("Ilario", "Sono capotreno.")["answers_right"] is None


def test_a_reply_cut_by_the_length_ends_on_a_sentence() -> None:
    assert _judged("Ilario", "Il convoglio è in orario. Il cielo", finish="length")["delivered"] == (
        "Il convoglio è in orario."
    )


# The decision


def _values(**changed: float | None) -> dict[str, float | None]:
    """Returns values that meet every target, each at its limit, with `changed`."""
    values: dict[str, float | None] = {name: limit for name, (_, limit) in probe.TARGETS.items()}
    return {**values, **changed}


def test_every_target_holds_at_its_limit() -> None:
    assert probe.decide({"transcript": _values(), "roles": _values(empty=1.0)}, []) == {
        "decision": "transcript",
        "reasons": ["roles: missed empty", "transcript: every target met"],
    }


@pytest.mark.parametrize("name", list(probe.TARGETS))
def test_every_target_fails_past_its_limit(name: str) -> None:
    comparison, limit = probe.TARGETS[name]
    past = _values(**{name: limit - 0.001 if comparison == ">=" else limit + 0.001})
    result = probe.decide({"transcript": past, "roles": past}, [])
    assert result["decision"] == "none"
    assert result["reasons"] == [f"transcript: missed {name}", f"roles: missed {name}"]


def test_a_missing_value_or_chat_leaves_it_undecided() -> None:
    result = probe.decide({"transcript": _values(extra_prompt_s=None), "roles": _values()}, [])
    assert result == {"decision": "undecided", "reasons": ["transcript: extra_prompt_s was not measured"]}
    assert probe.decide({"transcript": _values(), "roles": _values()}, ["a gap"])["decision"] == "undecided"


def test_between_two_layouts_the_voice_comes_before_the_speed() -> None:
    slower = _values(voice_lost_over_alone=0.01, extra_prompt_s=2.0)
    faster = _values(voice_lost_over_alone=0.02, extra_prompt_s=0.1)
    assert probe.decide({"transcript": faster, "roles": slower}, [])["decision"] == "roles"
    same_voice = _values(voice_lost_over_alone=0.01, extra_prompt_s=0.1)
    assert probe.decide({"transcript": slower, "roles": same_voice}, [])["decision"] == "roles"
    assert probe.decide({"transcript": slower, "roles": slower}, [])["decision"] == "transcript"


def test_a_group_is_compared_with_the_same_members_alone() -> None:
    def reply(speaker: str, lost: bool) -> dict[str, Any]:
        return {"speaker": speaker, "voice_lost": lost}

    group = [reply("Ilario", True), reply("Ilario", False), reply("Tessa", False), reply("Tessa", False)]
    alone = {"Ilario": [reply("Ilario", True), reply("Ilario", False)], "Tessa": [reply("Tessa", False)]}
    # One in four in the group. Alone, Ilario loses it one time in two and Tessa never: one in four is expected.
    assert probe._over_alone(group, alone, "voice_lost") == pytest.approx(0.0)
    assert probe._over_alone(group, {"Ilario": alone["Ilario"]}, "voice_lost") is None


def _chat(layout: str, members: list[str], **said: str) -> dict[str, Any]:
    """Returns a whole chat of the script. Each member writes its ready lines, or the text of `said`, and answers each
    question with the first fragment that is right."""
    outputs = [
        {
            "text": said.get(speaker, SCRIPT.parts[speaker].lines[number % len(SCRIPT.parts[speaker].lines)])
            if step.question is None
            else f"Dunque, {step.question.expect[0]}.",
            "finish_reason": "stop",
            "seconds": 2.0,
        }
        for number, step in enumerate(probe.rounds(SCRIPT, members, 12))
        for speaker in step.speakers
    ]
    return {"layout": layout, "members": members, "messages": 12, "outputs": outputs}


def _full_run(transcript: dict[str, Any], seconds: float) -> dict[str, Any]:
    """Returns the request of a full run whose first chat is `transcript`, with `seconds` more to read a prompt of the
    transcript when the speaker changes and none for the other layout."""
    chats = [transcript, _chat("transcript", ["Nerea", "Tessa"])]
    chats += [_chat("roles", list(pair)) for pair in SCRIPT.pairs]
    chats += [_chat("alone", [member]) for member in ("Ilario", "Tessa", "Nerea")]
    reading = [
        {"layout": layout, "smart_cache": value, "history_tokens": 5000, "same": [1.0, 1.2], "alternating": times}
        for layout, value, times in (
            ("transcript", 0, [1.0 + seconds, 1.2 + seconds]),
            ("transcript", 2, [9.0, 9.0]),
            ("roles", 0, [1.0, 1.2]),
        )
    ]
    return {"family": "chatml", "smart_cache": 0, "conversations": chats, "reading": reading}


def test_a_clean_full_run_chooses_the_faster_layout() -> None:
    document = probe.score_document(_full_run(_chat("transcript", PAIR), 0.5))
    transcript = document["layouts"]["transcript"]
    assert transcript["replies"] == 64
    assert transcript["values"]["extra_prompt_s"] == {"value": 0.5, "target": "<= 2", "passed": True}
    assert transcript["values"]["answers_right"]["value"] == 1.0
    assert transcript["values"]["voice_lost_over_alone"]["value"] == 0.0
    assert transcript["median_round_s"] == 4.0
    # The trial at another SMART_CACHE is listed and does not count.
    assert [trial["extra_s"] for trial in transcript["reading"]] == [pytest.approx(0.5), pytest.approx(7.9)]
    assert document["decision"] == "roles"


def test_a_layout_that_writes_for_the_others_is_refused() -> None:
    # Tessa's 12 replies of one chat out of 64 go on as Ilario: 18.75 %, over the 5 % of the target.
    document = probe.score_document(_full_run(_chat("transcript", PAIR, Tessa="ehi!!\nIlario: Buonasera."), 0.0))
    values = document["layouts"]["transcript"]["values"]
    assert values["speaks_for_other_raw"] == {"value": 0.1875, "target": "<= 0.05", "passed": False}
    assert values["label_delivered"]["value"] == 0.0
    assert document["decision"] == "roles"
    assert "transcript: missed speaks_for_other_raw" in document["reasons"]


def test_a_short_or_broken_run_decides_nothing() -> None:
    request = _full_run(_chat("transcript", PAIR), 0.0)
    request["conversations"][0]["outputs"] = request["conversations"][0]["outputs"][:-1]
    document = probe.score_document(request)
    assert document["conversations"][0]["complete"] is False
    assert document["decision"] == "undecided"
    assert document["reasons"] == ["transcript: no whole chat of Ilario, Tessa"]


def _run_of_three(transcript: dict[str, Any]) -> dict[str, Any]:
    """Returns the request of a full run of three whose group chat is `transcript`."""
    chats = [transcript, *(_chat("alone", [member]) for member in THREE)]
    reading = [
        {
            "layout": "transcript",
            "smart_cache": 0,
            "history_tokens": 5000,
            "same": [1.0, 1.2],
            "alternating": [1.5, 1.7],
        }
    ]
    return {"family": "chatml", "smart_cache": 0, "conversations": chats, "reading": reading, "run": "three"}


def test_a_run_of_three_measures_only_the_layout_of_the_product() -> None:
    document = probe.score_document(_run_of_three(_chat("transcript", THREE)))
    assert list(document["layouts"]) == ["transcript"]
    transcript = document["layouts"]["transcript"]
    assert transcript["replies"] == 36
    assert transcript["values"]["answers_right"]["value"] == 1.0
    # Two replies of two seconds each: a round is one that more than one member answered.
    assert transcript["median_round_s"] == 4.0
    assert document["decision"] == "transcript"
    assert document["reasons"] == ["transcript: every target met"]


def test_a_run_of_three_where_one_writes_for_the_others_keeps_no_layout() -> None:
    mixed = _chat("transcript", THREE, Tessa="ehi!!\nNerea: il mare non collabora")
    document = probe.score_document(_run_of_three(mixed))
    assert document["layouts"]["transcript"]["values"]["speaks_for_other_raw"]["passed"] is False
    assert document["decision"] == "none"
    assert document["reasons"] == ["transcript: missed speaks_for_other_raw"]


def test_a_run_of_three_needs_the_group_and_every_member_alone() -> None:
    request = _run_of_three(_chat("transcript", THREE))
    assert probe.score_document({**request, "conversations": request["conversations"][:-1]})["reasons"][0] == (
        "alone: no whole chat of Tessa"
    )
    # The chats of a pair do not stand for the three.
    pair = [_chat("transcript", PAIR), *request["conversations"][1:]]
    assert probe.score_document({**request, "conversations": pair})["reasons"] == [
        "transcript: no whole chat of Nerea, Ilario, Tessa"
    ]


# The script


def test_the_script_fits_the_demo_cards_and_the_plan() -> None:
    assert SCRIPT.pairs == (("Ilario", "Tessa"), ("Nerea", "Tessa"))
    assert SCRIPT.threes == (("Nerea", "Ilario", "Tessa"),)
    assert set(SCRIPT.parts) == set(CARDS)
    assert len(SCRIPT.messages) == 12
    for name, part in SCRIPT.parts.items():
        assert len(part.questions) == len(SCRIPT.messages) // probe.QUESTION_EVERY
        assert all(who_answers(item.text, {card: card for card in CARDS}, None) == (name,) for item in part.questions)
        assert all(fold(fragment) == fragment for item in part.questions for fragment in item.expect)
    assert not any(fold(name) in fold(text) for name in CARDS for text in SCRIPT.messages)
    # "!" is ruled out by the card's own text, not by a field the checks read.
    assert SCRIPT.parts["Ilario"].never == ("!",)
    assert "mai punti esclamativi" in CARDS["Ilario"].communication.punctuation


@pytest.mark.parametrize("name", ["Nerea", "Ilario", "Tessa"])
def test_the_ready_lines_have_the_voice_of_their_character(name: str) -> None:
    for text in SCRIPT.parts[name].lines:
        verdict = _judged(name, text, said=SAID[:1])
        assert verdict["delivered"] == text
        assert verdict["voice"] == []


def test_main_prints_one_ascii_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    request = {"family": "gemma4", "layout": "alone", "members": ["Tessa"], "messages": 1, "outputs": []}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request)))
    assert probe.main(["prompt"]) == 0
    printed = capsys.readouterr().out
    assert printed.isascii()
    assert printed.count("\n") == 1
    assert json.loads(printed)["speaker"] == "Tessa"
    assert probe.main(["check"]) == 2
