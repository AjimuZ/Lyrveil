"""T-MSG-19: the record of how a reply was made holds names of settings and numbers, and no word of the chat."""

import json

from lyrveil.ports.text_runtime import TextRequest
from lyrveil.services.generation_record import SAMPLER_FIELDS, generation_record


def record(request: TextRequest) -> dict[str, object]:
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
