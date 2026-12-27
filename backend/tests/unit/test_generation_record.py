"""T-MSG-19: the record of how a reply was made holds names of settings and numbers, and no word of the chat."""

import json

from lyrveil.ports.text_runtime import TextRequest
from lyrveil.services.generation_record import (
    SAMPLER_FIELDS,
    Turn,
    generation_record,
    recorded_choice,
    recorded_turn,
    turn_record,
)


def record(request: TextRequest, turn: Turn | None = None) -> dict[str, object]:
    return generation_record(
        request,
        model="Rocinante-X",
        template="mistral_v3_tekken",
        prompt_tokens=2310,
        reply_tokens=None,
        generations=2,
        wait_s=0.0004,
        prompt_s=0.6126,
        writing_s=2.0,
        total_s=3.25,
        turn=turn,
    )


def test_the_record_keeps_the_sampler_values_that_were_sent_and_no_text_of_the_request() -> None:
    request = TextRequest(
        prompt="Il segreto di Marta",
        max_context_length=8192,
        max_length=120,
        genkey="genkey-1",
        temperature=0.8,
        top_k=0,
        dry_sequence_breakers=("\n", ":"),
        stop_sequence=("</s>", "\nMarta:"),
    )
    made = record(request)
    assert made == {
        "model": "Rocinante-X",
        "template": "mistral_v3_tekken",
        "context_limit": 8192,
        "max_length": 120,
        "sampler": {"temperature": 0.8, "top_k": 0},
        "prompt_tokens": 2310,
        "reply_tokens": None,
        "generations": 2,
        "wait_ms": 0,
        "prompt_ms": 613,
        "writing_ms": 2000,
        "total_ms": 3250,
    }
    assert "Marta" not in json.dumps(made), "neither the prompt nor the stop sequence that names the user"


def test_every_sampler_field_is_a_field_of_the_request() -> None:
    values = dict.fromkeys(SAMPLER_FIELDS, 1)
    request = TextRequest(prompt="", max_context_length=1, max_length=1, genkey="", **values)  # type: ignore[arg-type]
    assert record(request)["sampler"] == values


def test_a_reply_that_no_text_of_the_user_called_keeps_why_it_was_written() -> None:
    """T-GRP-14: a later message and the answer to another member read there who asked for the reply."""
    request = TextRequest(prompt="", max_context_length=1, max_length=1, genkey="")
    assert "turn" not in record(request)
    assert record(request, Turn.MEMBER)["turn"] == "member"
    for turn in (None, *Turn):
        assert recorded_turn(turn_record(turn)) is turn
        assert recorded_turn(json.loads(json.dumps(record(request, turn)))) is turn


def test_a_choice_made_while_a_note_waits_says_after_which_message() -> None:
    """T-GRP-15: only while the reply waits, so the finished record has nothing of it."""
    chosen = turn_record(Turn.USER, 7)
    assert (recorded_turn(chosen), recorded_choice(chosen)) == (Turn.USER, 7)
    assert recorded_choice(turn_record(Turn.USER)) == 0
    assert turn_record(None, 7) == {}
    request = TextRequest(prompt="", max_context_length=1, max_length=1, genkey="")
    assert record(request, Turn.USER)["turn"] == "user"
    assert "chosen_after" not in record(request, Turn.USER)
