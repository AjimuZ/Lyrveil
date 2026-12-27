"""T-CRD-06: the `{{char}}` and `{{user}}` placeholders of a card's texts render at prompt time, with the character's
first name and the user's name, in the reply and proactive prompts, while the stored card keeps them
(lyrveil/domain/card_placeholders.py through lyrveil/context/builder.py). Also T-MOD-05 with placeholders in the card,
and the words of T-CHR-28 that stand for the placeholders in the draft from a card of another application.

The prompt tests use a fake runtime whose tokenizer counts whitespace-separated words, as
tests/unit/test_context_builder.py does.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest

from lyrveil.context.builder import Assembly, ContextBuilder, ContextRequest
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import DraftLanguage
from lyrveil.domain.card_placeholders import (
    render_card,
    render_text,
    says_nothing,
    with_the_user,
    with_you,
    without_name,
)
from lyrveil.domain.messages import Author, Message, MessageStatus
from lyrveil.domain.personas import ChatPersona
from lyrveil.ports.memory_retriever import RetrievalQuery, RetrievalResult
from lyrveil.ports.text_runtime import TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.prompts.formatter import formatter_for

NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
ANNA = ChatPersona(name="Anna")
# A card written with the placeholders in its biography, a trait and an example, as a card may store them.
CARD = CharacterCard.model_validate(
    {
        "identity": {
            "first_name": "Livia",
            "last_name": "Sarno",
            "age": 31,
            "biography": "{{char}} is a lighthouse keeper on a windy island. She logs every passing ship.",
        },
        "traits": [
            {"category": "main_trait", "description": "Dry humour, generous with tea, distrustful of calm seas."},
            {"category": "main_trait", "description": "{{char}} hums old sea songs when {{USER}} looks nervous."},
        ],
        "communication": {
            "examples": [
                {"user": "Does the light ever go out?", "character": "Not while I am awake, {{ user }}."},
                {"character": "Ship on the horizon. Grab the binoculars."},
            ]
        },
    }
)
SCENARIO = "A storm strands {{user}} at the lighthouse for the night."


class _WordRuntime:
    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split()) + int(special)

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        yield TextChunk("", "stop", "")

    async def generate(self, request: TextRequest) -> str:
        return ""

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(model="fake-model.gguf", version="1.124.2", max_context_length=8192)


class _NoMemories:
    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        return RetrievalResult(items=(), token_cost=0, candidate_count=0)


def _message(seq: int, author: Author, content: str) -> Message:
    return Message(
        id=f"message-{seq}",
        conversation_id="chat",
        seq=seq,
        client_message_id=None,
        author=author,
        kind="text",
        status=MessageStatus.COMPLETE,
        read_state=None,
        active_variant_id=f"variant-{seq}",
        content=content,
        variant_count=1,
        edited_at=None,
        deleted_at=None,
        created_at="2026-11-27T10:00:00.000Z",
    )


async def _build(card: CharacterCard, scenario: dict[str, object], count: int, *, proactive: bool = False) -> Assembly:
    messages = [
        _message(seq, Author.USER if seq % 2 else Author.CHARACTER, f"Messaggio {seq}.") for seq in range(1, count + 1)
    ]
    history, current = (messages, None) if proactive else (messages[:-1], messages[-1])
    request = ContextRequest(
        character_id="character",
        conversation_id="chat",
        card=card,
        persona=ANNA,
        language="it",
        shares_memory=False,
        history=history,
        current=current,
        summaries=(),
        now=NOW,
        scenario=scenario,
        instruction="Scrivi tu per primo." if proactive else "",
    )
    return await ContextBuilder(_WordRuntime(), _NoMemories()).build(request, formatter_for("gemma4"), 400)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_render_text_replaces_the_two_placeholders_in_any_case() -> None:
    assert render_text("{{char}} saluta {{USER}}; {{ Char }}.", "Livia", "Anna") == "Livia saluta Anna; Livia."
    assert render_text("Nessun segnaposto.", "Livia", "Anna") == "Nessun segnaposto."
    # Only the two placeholders are read: any other pair of braces stays as written.
    assert render_text("{{random: a, b}} e {{char}", "Livia", "Anna") == "{{random: a, b}} e {{char}"


@pytest.mark.parametrize(
    ("language", "text", "spoken", "told"),
    [
        ("it", "La prima sera con {{user}}", "La prima sera con te", "La prima sera con l'utente"),
        ("it", "Un messaggio a {{ User }}", "Un messaggio a te", "Un messaggio all'utente"),
        ("it", "{{user}} e la pioggia", "Tu e la pioggia", "L'utente e la pioggia"),
        ("it", "Piove. Di {{user}} si fida", "Piove. Di te si fida", "Piove. Dell'utente si fida"),
        ("it", "Livia, {{user}} e il mare", "Livia, te e il mare", "Livia, l'utente e il mare"),
        ("en", "{{user}}'s first night", "Your first night", "The user's first night"),
        ("en", "In {{user}}'s room", "In your room", "In the user's room"),
        ("en", "Livia and {{user}}", "Livia and you", "Livia and the user"),
        ("en", "Nobody is here.", "Nobody is here.", "Nobody is here."),
    ],
)
def test_words_take_the_place_of_the_user(language: DraftLanguage, text: str, spoken: str, told: str) -> None:
    assert (with_you(text, language), with_the_user(text, language)) == (spoken, told)


def test_a_text_that_only_calls_the_user_by_name_loses_the_name() -> None:
    for text, expected in (
        ("{{user}}? Ci sei?", "Ci sei?"),
        ("{{user}}: ciao", "ciao"),
        ("Il faro è acceso, {{user}}", "Il faro è acceso"),
        ("ciao {{user}}! piove, {{user}}. dormi?", "ciao! piove. dormi?"),
        ("Buonanotte {{user}}", "Buonanotte"),
    ):
        assert with_you(text, "it") == expected
    assert with_you("Hey {{user}}, awake?", "en") == "Hey, awake?"


def test_the_placeholder_takes_the_place_of_the_name() -> None:
    text = "Livia Sarno scrive. Il faro di Livia è acceso, e l'amica di Liviana dorme. {{char}} no."
    expected = "{{char}} scrive. Il faro di {{char}} è acceso, e l'amica di Liviana dorme. {{char}} no."
    assert without_name(text, "Livia", "Sarno") == expected
    assert render_text(expected, "Livia", "Anna") == text.replace("Livia Sarno", "Livia").replace("{{char}}", "Livia")
    assert without_name("Livia's light, by Livia Sarno.", "Livia", None) == "{{char}}'s light, by {{char}} Sarno."
    # A name in lower case can be an ordinary word, and the word of a placeholder is no name.
    assert without_name("la luna è alta, char. {{char}}", "Luna", None) == "la luna è alta, char. {{char}}"
    assert without_name("{{char}}", "char", None) == "{{char}}"
    assert without_name("Livia", "", None) == "Livia"


def test_a_text_of_placeholders_and_signs_says_nothing() -> None:
    assert [says_nothing(text) for text in ("{{user}}?", " {{Char}}, {{user}}…", "", "👋", "{{user}}, ci sei?")] == [
        True,
        True,
        True,
        False,
        False,
    ]


def test_render_card_renders_every_text_with_the_first_name_and_leaves_the_card_unchanged() -> None:
    rendered = render_card(CARD, "Anna")

    assert rendered.identity.biography.startswith("Livia is a lighthouse keeper")
    assert rendered.traits[1].description == "Livia hums old sea songs when Anna looks nervous."
    assert rendered.communication.examples[0].character == "Not while I am awake, Anna."
    assert rendered.traits[0] == CARD.traits[0]
    assert CARD.identity.biography.startswith("{{char}}"), "the card keeps its placeholders"
    assert CARD.traits[1].description.startswith("{{char}}")


@pytest.mark.anyio
@pytest.mark.parametrize("proactive", [False, True])
async def test_reply_and_proactive_prompts_render_the_placeholders(proactive: bool) -> None:
    scenario: dict[str, object] = {"title": "Livia Sarno", "description": SCENARIO, "opening_message": ""}

    assembly = await _build(CARD, scenario, 5, proactive=proactive)
    text = assembly.prompt.text

    assert "{{" not in text
    assert "Livia is a lighthouse keeper on a windy island." in text
    assert "A storm strands Anna at the lighthouse for the night." in text
    assert "Anna: Does the light ever go out?\nLivia: Not while I am awake, Anna." in text
    assert CARD.identity.biography.startswith("{{char}}"), "the card keeps its placeholders"


@pytest.mark.anyio
async def test_rendered_placeholders_keep_the_stable_prefix() -> None:
    """T-MOD-05 with placeholders in the card: two consecutive replies share the stable text and the history."""
    scenario: dict[str, object] = {"title": "Livia Sarno", "description": SCENARIO}

    first = await _build(CARD, scenario, 5)
    second = await _build(CARD, scenario, 7)

    assert second.prompt.text.startswith(first.prompt.prefix)
    assert "Anna" in first.prompt.prefix
