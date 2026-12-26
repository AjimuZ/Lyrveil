"""The prompt of an image caption (T-IMG-18) without a database. The caption of a photo that the character offered
(T-IMG-29, ADR 0117) has no message to answer: the line about the photo takes its place, after the whole chat.

The requests, the retriever and the counts are those of test_context_builder and test_group_prompt.
"""

from collections.abc import AsyncIterator
from dataclasses import replace

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.context.builder import ContextRequest
from lyrveil.context.chat_words import your_turn
from lyrveil.domain.messages import Author
from lyrveil.ports.text_runtime import TextChunk, TextRequest
from lyrveil.services.chat_inference import ReplySettings
from lyrveil.services.image_prompt import Caption, ImagePromptStage
from unit.test_context_builder import FAMILIES, Retriever, WordRuntime, card, chat, message, request
from unit.test_group_prompt import ELIO, GIULIA, ROUND
from unit.test_group_prompt import request as group_request

SCENE = "il sole che cala dietro le barche"
LINE = f"Stai per mandare a Utente un'immagine: {SCENE}. Scrivi solo il messaggio che la accompagna."
GROUP_LINE = f"Stai per mandare nel gruppo un'immagine: {SCENE}. Scrivi solo il messaggio che la accompagna."
ASKED = "Che fai di bello, stasera?"
TOLD = "Sono sul molo, il sole cala dietro le barche."
MARKER = "\n[Messaggio di Utente]\n"
# What closes the last user turn and opens the reply, by template family.
CLOSINGS: dict[TextTemplate, str] = {
    "gemma4": "<turn|>\n<|turn>model\n<|channel>thought\n<channel|>",
    "mistral_v3_tekken": "[/INST]",
    "chatml": "<|im_end|>\n<|im_start|>assistant\n",
}


class Writer(WordRuntime):
    """A text runtime that writes `caption` and keeps the prompts it was given."""

    def __init__(self, caption: str) -> None:
        super().__init__()
        self.caption = caption
        self.prompts: list[str] = []

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        self.prompts.append(request.prompt)
        yield TextChunk(self.caption)
        yield TextChunk("", "stop", self.caption)


async def caption_of(
    wanted: ContextRequest, *, family: TextTemplate = "mistral_v3_tekken", written: str = "Eccolo."
) -> tuple[Caption, str]:
    """Returns the caption of a photo of SCENE in the chat `wanted`, which the model writes as `written`, and its
    prompt."""
    runtime = Writer(written)
    stage = ImagePromptStage(runtime, Retriever(), ReplySettings(template=family))
    caption = await stage.write_caption(wanted, SCENE, "job-1")
    [prompt] = runtime.prompts
    return caption, prompt


def asked() -> ContextRequest:
    """A chat in which the user's last message, ASKED, asks for the photo."""
    return request(card(), [*chat(2), message(3, Author.USER, ASKED)], photo=("Nella foto di prima.",))


def offered() -> ContextRequest:
    """The same chat once the character has answered with TOLD and offered the photo."""
    wanted = asked()
    told = message(4, Author.CHARACTER, TOLD)
    return replace(wanted, history=(*wanted.messages, told), current=None, hint=SCENE)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_line_about_an_offered_photo_closes_the_prompt_after_the_whole_chat(family: TextTemplate) -> None:
    """T-IMG-29: the user's last message has its answer, so nothing asks the character to answer it again."""
    _, prompt = await caption_of(offered(), family=family)

    assert prompt.endswith(f"\n{LINE}{CLOSINGS[family]}")
    assert prompt.count(LINE) == 1
    assert prompt.index(ASKED) < prompt.index(TOLD) < prompt.index(LINE)
    assert MARKER not in prompt
    assert "Nella foto di prima." not in prompt


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_a_photo_that_was_asked_for_still_answers_its_message(family: TextTemplate) -> None:
    """T-IMG-18: the line stands right before the message."""
    _, prompt = await caption_of(asked(), family=family)

    assert prompt.endswith(f"\n{LINE}{MARKER}{ASKED}{CLOSINGS[family]}")
    assert prompt.count(LINE) == 1
    assert "Nella foto di prima." not in prompt


@pytest.mark.anyio
async def test_a_photo_in_a_group_still_ends_with_the_turn_of_the_member() -> None:
    """T-IMG-18: a group has no current message either, but its photo answers one."""
    _, prompt = await caption_of(group_request(GIULIA, ROUND, [ELIO]))

    assert prompt.count(GROUP_LINE) == 1
    assert prompt.endswith(f"\n{GROUP_LINE}\n{your_turn('Giulia')}[/INST]")


@pytest.mark.anyio
async def test_a_caption_that_repeats_what_the_photo_was_offered_after_is_seen() -> None:
    """T-IMG-29: that message is one of the character's earlier replies, so the reply checks compare with it."""
    caption, _ = await caption_of(offered(), written=TOLD)

    assert caption.text == TOLD
    assert caption.checks["checks"] == {"V7": 1}
